"""Anbindung an Claude für die Bilderkennung.

Produktiv: :class:`ClaudeCodeBackend` startet das *unveränderte* Claude-Code-Programm
im Headless-Modus (``claude -p``) mit deinem eigenen Abo-Login. Notiz2Paper liest,
speichert oder übermittelt dabei niemals Zugangsdaten – die Anmeldung erfolgt
ausschließlich über Claude Code selbst (``claude`` → ``/login`` oder
``claude setup-token``). Ein gesetzter ``ANTHROPIC_API_KEY`` wird für den
Unterprozess entfernt, damit nie über einen kostenpflichtigen API-Schlüssel
abgerechnet wird (im ``-p``-Modus hätte ein API-Key sonst Vorrang).

Für Tests/Auswertung gibt es außerdem:

* :class:`QueueBackend` – schreibt Aufträge als Dateien (``auftrag.md`` + PNGs) und
  liest ``antwort.json``; damit lässt sich die Pipeline Schritt für Schritt von
  außen bedienen (z. B. durch unabhängige Claude-Agenten bei der Messung).
* :class:`CachedBackend` – Ergebnis-Cache auf der Festplatte (gleicher Auftrag →
  gleiche Antwort, spart Kontingent bei erneutem Lauf).
* :class:`ReplayBackend` – liefert vorgegebene Antworten (Unit-Tests).
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
import threading
import time
from abc import ABC, abstractmethod
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Optional

# Umgebungsvariablen, die Claude Code auf eine kostenpflichtige Abrechnung oder einen
# fremden Anbieter umstellen würden – werden für den Unterprozess entfernt.
_STRIP_ENV = (
    "ANTHROPIC_API_KEY",
    "ANTHROPIC_AUTH_TOKEN",
    "ANTHROPIC_BASE_URL",
    "CLAUDE_CODE_USE_BEDROCK",
    "CLAUDE_CODE_USE_VERTEX",
    "CLAUDE_CODE_USE_FOUNDRY",
)


class BackendError(RuntimeError):
    """Fehler bei der Erkennung (Meldung ist deutsch und für die App gedacht)."""


@dataclass
class VisionImage:
    label: str          # Text, der direkt vor dem Bild steht (z. B. "Zeile 3:")
    png: bytes          # PNG-kodiertes Bild

    def sha(self) -> str:
        return hashlib.sha256(self.png).hexdigest()


@dataclass
class VisionJob:
    kind: str                       # 'layout' | 'transkription' | 'pruefung' | 'ganzseite' | ...
    name: str                       # lesbarer Name, z. B. "s01-transkription-A"
    system: str                     # Systemanweisung
    text: str                       # Nachricht (Anweisung + Kontext)
    images: list[VisionImage]
    schema: dict                    # JSON-Schema der erwarteten Antwort
    model: str = "opus"
    effort: Optional[str] = None
    meta: dict = field(default_factory=dict)   # nicht Teil des Schlüssels (z. B. Zuordnung Bild -> Region)

    def key(self) -> str:
        h = hashlib.sha256()
        for part in (self.kind, self.system, self.text, json.dumps(self.schema, sort_keys=True),
                     self.model, self.effort or ""):
            h.update(part.encode("utf-8"))
            h.update(b"\x00")
        for img in self.images:
            h.update(img.label.encode("utf-8"))
            h.update(img.sha().encode())
        return h.hexdigest()


@dataclass
class CallStats:
    calls: int = 0
    seconds: float = 0.0
    input_tokens: int = 0
    output_tokens: int = 0
    images: int = 0

    def add(self, other: "CallStats") -> None:
        self.calls += other.calls
        self.seconds += other.seconds
        self.input_tokens += other.input_tokens
        self.output_tokens += other.output_tokens
        self.images += other.images


class Backend(ABC):
    """Führt Bild-Aufträge aus. ``None`` im Ergebnis heißt: (noch) keine Antwort."""

    stats: CallStats

    @abstractmethod
    def run_many(self, jobs: list[VisionJob]) -> list[Optional[dict]]:
        ...

    def run_one(self, job: VisionJob) -> Optional[dict]:
        return self.run_many([job])[0]


# --------------------------------------------------------------------------- JSON-Helfer

def extract_json_object(text: str) -> Optional[dict]:
    """Holt das erste vollständige JSON-Objekt aus einem Text (auch aus ```json-Blöcken)."""
    if not text:
        return None
    fence = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.S)
    candidates = [fence.group(1)] if fence else []
    start = text.find("{")
    while start != -1:
        depth = 0
        in_str = False
        esc = False
        for i in range(start, len(text)):
            c = text[i]
            if in_str:
                if esc:
                    esc = False
                elif c == "\\":
                    esc = True
                elif c == '"':
                    in_str = False
            elif c == '"':
                in_str = True
            elif c == "{":
                depth += 1
            elif c == "}":
                depth -= 1
                if depth == 0:
                    candidates.append(text[start:i + 1])
                    break
        start = text.find("{", start + 1) if not candidates else -1
    for cand in candidates:
        try:
            obj = json.loads(cand)
            if isinstance(obj, dict):
                return obj
        except json.JSONDecodeError:
            continue
    return None


def check_schema(obj: object, schema: dict, path: str = "$") -> list[str]:
    """Kleine, nachsichtige Schema-Prüfung (Typen + Pflichtfelder + enum)."""
    errs: list[str] = []
    t = schema.get("type")
    py = {"object": dict, "array": list, "string": str, "integer": int, "number": (int, float), "boolean": bool}
    if t in py:
        if t == "integer" and isinstance(obj, bool):
            errs.append(f"{path}: integer erwartet")
            return errs
        if not isinstance(obj, py[t]):
            errs.append(f"{path}: {t} erwartet, {type(obj).__name__} erhalten")
            return errs
    if "enum" in schema and obj not in schema["enum"]:
        errs.append(f"{path}: Wert {obj!r} nicht erlaubt")
    if t == "object":
        for req in schema.get("required", []):
            if req not in obj:  # type: ignore[operator]
                errs.append(f"{path}: Feld '{req}' fehlt")
        for k, sub in schema.get("properties", {}).items():
            if k in obj:  # type: ignore[operator]
                errs.extend(check_schema(obj[k], sub, f"{path}.{k}"))  # type: ignore[index]
    if t == "array" and "items" in schema:
        for i, it in enumerate(obj):  # type: ignore[arg-type]
            errs.extend(check_schema(it, schema["items"], f"{path}[{i}]"))
    return errs


# --------------------------------------------------------------------------- Claude Code

_AUTH_HINTS = ("not logged in", "please run /login", "invalid api key", "authentication",
               "oauth", "unauthorized", "401", "login")
_LIMIT_HINTS = ("usage limit", "rate limit", "limit reached", "429", "overloaded")


def find_claude_executable(explicit: Optional[str] = None) -> Optional[str]:
    """Sucht das Claude-Code-Programm (bevorzugt die native Version)."""
    if explicit:
        return explicit if Path(explicit).exists() or shutil.which(explicit) else None
    env = os.environ.get("N2P_CLAUDE")
    if env and (Path(env).exists() or shutil.which(env)):
        return env
    for name in ("claude", "claude.exe", "claude.cmd"):
        p = shutil.which(name)
        if p:
            return p
    home = Path.home()
    for cand in (home / ".local" / "bin" / "claude", home / ".local" / "bin" / "claude.exe",
                 home / ".claude" / "local" / "claude"):
        if cand.exists():
            return str(cand)
    return None


class ClaudeCodeBackend(Backend):
    """Führt Aufträge über ``claude -p`` (Claude-Code-Headless-Modus) aus."""

    def __init__(self, claude_path: Optional[str] = None, *, max_parallel: int = 3,
                 timeout_s: float = 600.0, workdir: Optional[Path] = None,
                 log: Optional[Callable[[str], None]] = None, retries: int = 1):
        exe = find_claude_executable(claude_path)
        if not exe:
            raise BackendError(
                "Claude Code wurde nicht gefunden. Bitte installieren (siehe README, Abschnitt "
                "„Claude Code einrichten“) und einmal `claude` starten, um dich anzumelden.")
        self.exe = exe
        self.max_parallel = max(1, int(max_parallel))
        self.timeout_s = timeout_s
        self.retries = retries
        self.workdir = Path(workdir) if workdir else Path(tempfile.gettempdir()) / "notiz2paper-claude"
        self.workdir.mkdir(parents=True, exist_ok=True)
        self.log = log or (lambda msg: None)
        self.stats = CallStats()
        self._lock = threading.Lock()
        self._flags = self._detect_flags()

    # -- Fähigkeiten der installierten Version erkennen
    def _detect_flags(self) -> set[str]:
        try:
            out = subprocess.run([self.exe, "--help"], capture_output=True, text=True, timeout=60,
                                 env=self._env(), cwd=self.workdir, encoding="utf-8", errors="replace")
            text = out.stdout + out.stderr
        except Exception:  # pragma: no cover - nur bei kaputter Installation
            text = ""
        return set(re.findall(r"--[a-z][a-z0-9-]+", text))

    def _env(self) -> dict:
        env = dict(os.environ)
        for k in _STRIP_ENV:
            env.pop(k, None)
        env.setdefault("DISABLE_TELEMETRY", "1")
        env.setdefault("DISABLE_ERROR_REPORTING", "1")
        env.setdefault("CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC", "1")
        return env

    def build_args(self, job: VisionJob, system_file: Optional[Path] = None) -> list[str]:
        f = self._flags
        args = [self.exe, "-p", "--input-format", "stream-json", "--output-format", "stream-json",
                "--verbose", "--model", job.model]
        if system_file is not None and "--system-prompt-file" in f:
            args += ["--system-prompt-file", str(system_file)]
        else:
            args += ["--system-prompt", job.system]
        if "--tools" in f:
            args += ["--tools", ""]                      # keine Werkzeuge: nur Bilder ansehen
        if "--json-schema" in f:
            args += ["--json-schema", json.dumps(job.schema, ensure_ascii=False)]
        if "--no-session-persistence" in f:
            args.append("--no-session-persistence")      # Fotos nicht in Verläufen speichern
        if "--safe-mode" in f:
            args.append("--safe-mode")                   # keine Hooks/Plugins/CLAUDE.md – Login bleibt
        elif "--setting-sources" in f:
            args += ["--setting-sources", "user"]
        if "--strict-mcp-config" in f:
            args.append("--strict-mcp-config")           # keine MCP-Server laden
        if "--permission-prompts" in f:
            args += ["--permission-prompts", "none"]
        if "--max-turns" in f:
            args += ["--max-turns", "4"]
        if job.effort and "--effort" in f:
            args += ["--effort", job.effort]
        return args

    @staticmethod
    def build_message(job: VisionJob) -> dict:
        content: list[dict] = [{"type": "text", "text": job.text}]
        for img in job.images:
            content.append({"type": "text", "text": img.label})
            content.append({"type": "image", "source": {
                "type": "base64", "media_type": "image/png",
                "data": base64.b64encode(img.png).decode("ascii")}})
        return {"type": "user", "message": {"role": "user", "content": content}}

    def _call(self, job: VisionJob) -> dict:
        last_err: Optional[Exception] = None
        for attempt in range(self.retries + 1):
            try:
                return self._call_once(job)
            except BackendError as e:
                last_err = e
                msg = str(e).lower()
                if "angemeldet" in msg or "nicht gefunden" in msg:
                    raise
                self.log(f"Wiederhole {job.name} ({attempt + 1}): {e}")
                time.sleep(2.0 * (attempt + 1))
        assert last_err is not None
        raise last_err

    def _call_once(self, job: VisionJob) -> dict:
        t0 = time.time()
        with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False, dir=self.workdir,
                                         encoding="utf-8") as sf:
            sf.write(job.system)
            system_file = Path(sf.name)
        try:
            args = self.build_args(job, system_file)
            payload = json.dumps(self.build_message(job), ensure_ascii=False) + "\n"
            try:
                proc = subprocess.run(args, input=payload, capture_output=True, text=True,
                                      timeout=self.timeout_s, env=self._env(), cwd=self.workdir,
                                      encoding="utf-8", errors="replace")
            except subprocess.TimeoutExpired as e:
                raise BackendError(f"Zeitüberschreitung bei der Erkennung ({job.name}).") from e
        finally:
            try:
                system_file.unlink()
            except OSError:
                pass
        result_msg = None
        assistant_texts: list[str] = []
        for line in proc.stdout.splitlines():
            line = line.strip()
            if not line.startswith("{"):
                continue
            try:
                ev = json.loads(line)
            except json.JSONDecodeError:
                continue
            if ev.get("type") == "result":
                result_msg = ev
            elif ev.get("type") == "assistant":
                for block in (ev.get("message") or {}).get("content") or []:
                    if isinstance(block, dict) and block.get("type") == "text":
                        assistant_texts.append(block.get("text", ""))
        combined = (proc.stderr or "") + "\n" + (proc.stdout[-2000:] if proc.stdout else "")
        if result_msg is None:
            self._raise_for_text(combined, job, proc.returncode)
        assert result_msg is not None
        usage = result_msg.get("usage") or {}
        with self._lock:
            self.stats.add(CallStats(1, time.time() - t0, int(usage.get("input_tokens", 0) or 0)
                                     + int(usage.get("cache_read_input_tokens", 0) or 0)
                                     + int(usage.get("cache_creation_input_tokens", 0) or 0),
                                     int(usage.get("output_tokens", 0) or 0), len(job.images)))
        if result_msg.get("is_error"):
            self._raise_for_text(json.dumps(result_msg, ensure_ascii=False) + combined, job,
                                 proc.returncode)
        obj = result_msg.get("structured_output")
        if not isinstance(obj, dict):
            obj = extract_json_object(result_msg.get("result") or "") or \
                extract_json_object("\n".join(assistant_texts))
        if not isinstance(obj, dict):
            raise BackendError(f"Antwort von Claude war kein gültiges JSON ({job.name}).")
        errs = check_schema(obj, job.schema)
        if errs:
            raise BackendError(f"Antwort passt nicht zum Format ({job.name}): {errs[:3]}")
        return obj

    @staticmethod
    def _raise_for_text(text: str, job: VisionJob, code: int) -> None:
        low = text.lower()
        if any(h in low for h in _LIMIT_HINTS):
            raise BackendError("Dein Claude-Nutzungslimit ist gerade erreicht. Bitte später erneut "
                               "versuchen – bereits erkannte Seiten bleiben gespeichert.")
        if any(h in low for h in _AUTH_HINTS):
            raise BackendError("Claude Code ist nicht angemeldet. Bitte im Terminal einmal `claude` "
                               "starten und mit /login dein Claude-Konto verbinden (kein API-Key nötig).")
        raise BackendError(f"Claude Code hat keinen Ergebnis geliefert ({job.name}, Code {code}): "
                           f"{text.strip()[:300]}")

    def run_many(self, jobs: list[VisionJob]) -> list[Optional[dict]]:
        if not jobs:
            return []
        if len(jobs) == 1 or self.max_parallel == 1:
            return [self._call(j) for j in jobs]
        with ThreadPoolExecutor(max_workers=self.max_parallel) as ex:
            return list(ex.map(self._call, jobs))


# --------------------------------------------------------------------------- Warteschlange

class QueueBackend(Backend):
    """Legt Aufträge als Dateien ab; Antworten werden als ``antwort.json`` erwartet.

    Ordner je Auftrag: ``<queue>/<name>__<key8>/`` mit ``auftrag.md``, ``schema.json``,
    ``bild_01.png`` …; die Antwort (ein JSON-Objekt nach Schema) kommt nach ``antwort.json``.
    """

    def __init__(self, queue_dir: Path):
        self.queue_dir = Path(queue_dir)
        self.queue_dir.mkdir(parents=True, exist_ok=True)
        self.stats = CallStats()
        self.invalid: dict[str, list[str]] = {}

    def job_dir(self, job: VisionJob) -> Path:
        safe = re.sub(r"[^A-Za-z0-9_.-]+", "_", job.name)[:80]
        return self.queue_dir / f"{safe}__{job.key()[:8]}"

    def write_job(self, job: VisionJob) -> Path:
        d = self.job_dir(job)
        d.mkdir(parents=True, exist_ok=True)
        if (d / "auftrag.md").exists():
            return d
        lines = [f"# Auftrag {job.name}", "", f"Art: {job.kind} · Modell: {job.model}", "",
                 "## Systemanweisung", "", job.system.strip(), "", "## Nachricht", "",
                 job.text.strip(), ""]
        if job.images:
            lines += ["## Bilder (in dieser Reihenfolge, jedes Bild ansehen)", ""]
            for i, img in enumerate(job.images, 1):
                fn = f"bild_{i:02d}.png"
                (d / fn).write_bytes(img.png)
                lines.append(f"{i}. {img.label} → `{fn}`")
            lines.append("")
        lines += ["## Antwortformat", "",
                  "Antworte mit genau einem JSON-Objekt nach diesem Schema und speichere es als "
                  "`antwort.json` in diesem Ordner:", "", "```json",
                  json.dumps(job.schema, ensure_ascii=False, indent=1), "```", ""]
        (d / "schema.json").write_text(json.dumps(job.schema, ensure_ascii=False, indent=1), "utf-8")
        (d / "auftrag.md").write_text("\n".join(lines), "utf-8")
        return d

    def run_many(self, jobs: list[VisionJob]) -> list[Optional[dict]]:
        out: list[Optional[dict]] = []
        for job in jobs:
            d = self.write_job(job)
            ans = d / "antwort.json"
            if not ans.exists():
                out.append(None)
                continue
            raw = ans.read_text("utf-8", errors="replace")
            obj = None
            try:
                obj = json.loads(raw)
            except json.JSONDecodeError:
                obj = extract_json_object(raw)
            errs = check_schema(obj, job.schema) if isinstance(obj, dict) else ["kein JSON-Objekt"]
            if errs:
                self.invalid[str(d)] = errs
                out.append(None)
                continue
            self.stats.add(CallStats(1, 0.0, 0, 0, len(job.images)))
            out.append(obj)
        return out

    def pending_dirs(self) -> list[Path]:
        return sorted(p.parent for p in self.queue_dir.glob("*/auftrag.md")
                      if not (p.parent / "antwort.json").exists())


# --------------------------------------------------------------------------- Cache / Replay

class CachedBackend(Backend):
    def __init__(self, inner: Backend, cache_dir: Path):
        self.inner = inner
        self.cache_dir = Path(cache_dir)
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.hits = 0

    @property
    def stats(self) -> CallStats:  # type: ignore[override]
        return self.inner.stats

    def _path(self, job: VisionJob) -> Path:
        return self.cache_dir / f"{job.key()}.json"

    def run_many(self, jobs: list[VisionJob]) -> list[Optional[dict]]:
        results: list[Optional[dict]] = [None] * len(jobs)
        missing: list[int] = []
        for i, job in enumerate(jobs):
            p = self._path(job)
            if p.exists():
                try:
                    results[i] = json.loads(p.read_text("utf-8"))
                    self.hits += 1
                    continue
                except json.JSONDecodeError:
                    pass
            missing.append(i)
        if missing:
            fresh = self.inner.run_many([jobs[i] for i in missing])
            for i, res in zip(missing, fresh):
                results[i] = res
                if res is not None:
                    self._path(jobs[i]).write_text(json.dumps(res, ensure_ascii=False), "utf-8")
        return results


class ReplayBackend(Backend):
    """Für Unit-Tests: ``responder(job) -> dict | None``."""

    def __init__(self, responder: Callable[[VisionJob], Optional[dict]]):
        self.responder = responder
        self.stats = CallStats()
        self.seen: list[VisionJob] = []

    def run_many(self, jobs: list[VisionJob]) -> list[Optional[dict]]:
        self.seen.extend(jobs)
        return [self.responder(j) for j in jobs]
