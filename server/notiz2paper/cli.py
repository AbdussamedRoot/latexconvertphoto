"""Kommandozeile des PC-Servers: ``n2p <befehl>``.

Befehle:
  n2p doctor                 prüft Claude Code, LaTeX und Python-Pakete
  n2p erkennen FOTO...       erkennt Fotos und schreibt LaTeX + Prüfbericht (HTML)
  n2p auswerten …            misst die Genauigkeit auf einem Testsatz (siehe eval/run_eval.py)
  n2p kalibrierung blatt     erzeugt das Kalibrierungsblatt (PDF zum Ausdrucken)
  n2p kalibrierung foto F    wertet ein Foto des ausgefüllten Blattes aus
"""
from __future__ import annotations

import argparse
import html
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Optional

from . import __version__


def default_home() -> Path:
    env = os.environ.get("N2P_HOME")
    if env:
        return Path(env)
    return Path.home() / "Notiz2Paper"


# --------------------------------------------------------------------------- doctor

def cmd_doctor(args: argparse.Namespace) -> int:
    ok = True
    print(f"Notiz2Paper {__version__} – Systemprüfung\n")
    # Python-Pakete
    for mod in ("numpy", "cv2", "skimage", "scipy", "PIL", "pypdfium2", "fastapi", "qrcode"):
        try:
            __import__(mod)
            print(f"  ✔ Python-Paket {mod}")
        except ImportError:
            ok = False
            print(f"  ✘ Python-Paket {mod} fehlt – `pip install -e .` im Ordner server ausführen")
    # LaTeX
    for exe in ("pdflatex", "latexmk"):
        p = shutil.which(exe)
        print(f"  {'✔' if p else '✘'} {exe}: {p or 'nicht gefunden – TeX Live oder MiKTeX installieren'}")
        ok &= bool(p) or exe == "latexmk"
    # Claude Code
    from .recognize.backend import find_claude_executable
    exe = find_claude_executable()
    if not exe:
        ok = False
        print("  ✘ Claude Code nicht gefunden – siehe README „Claude Code einrichten“")
    else:
        try:
            v = subprocess.run([exe, "--version"], capture_output=True, text=True, timeout=60).stdout.strip()
        except Exception as e:  # pragma: no cover
            v = f"Fehler: {e}"
        print(f"  ✔ Claude Code: {exe} ({v})")
    if os.environ.get("ANTHROPIC_API_KEY"):
        print("  ⚠ ANTHROPIC_API_KEY ist gesetzt. Notiz2Paper entfernt ihn für die Erkennung, damit dein "
              "Abo genutzt wird und keine API-Kosten entstehen.")
    if args.test_aufruf and exe:
        print("\n  Test-Aufruf an Claude (kleines Testbild) …")
        try:
            _test_call()
            print("  ✔ Erkennung über dein Claude-Abo funktioniert.")
        except Exception as e:
            ok = False
            print(f"  ✘ {e}")
    print("\nAlles bereit." if ok else "\nBitte die markierten Punkte beheben.")
    return 0 if ok else 1


def _test_call() -> None:
    import cv2
    import numpy as np

    from .recognize import prompts
    from .recognize.backend import ClaudeCodeBackend, VisionImage, VisionJob
    img = np.full((90, 360), 255, np.uint8)
    cv2.putText(img, "E = mc^2", (12, 60), cv2.FONT_HERSHEY_SIMPLEX, 1.4, 0, 3, cv2.LINE_AA)
    ok, buf = cv2.imencode(".png", img)
    job = VisionJob(kind="test", name="doctor-test", system=prompts.SYSTEM_TRANSKRIPTION,
                    text=prompts.transkription_text("Testbild", "A", 1),
                    images=[VisionImage("Nummer 1:", buf.tobytes())], schema=prompts.SCHEMA_TRANSKRIPTION,
                    model="sonnet")
    res = ClaudeCodeBackend(max_parallel=1, retries=0).run_one(job)
    if not res or not res.get("zeilen"):
        raise RuntimeError("Antwort leer")


# --------------------------------------------------------------------------- erkennen

def cmd_erkennen(args: argparse.Namespace) -> int:
    from .profile.calibration import make_sample_image
    from .profile.corrections import CorrectionStore
    from .profile.glossary import Glossary
    from .recognize.assemble import page_to_tex, standalone_document
    from .recognize.backend import CachedBackend, ClaudeCodeBackend
    from .recognize.pipeline import PageInput, Pipeline, PipelineConfig

    home = Path(args.home) if args.home else default_home()
    out = Path(args.aus) if args.aus else Path.cwd() / "notiz2paper_ergebnis"
    out.mkdir(parents=True, exist_ok=True)
    profile = home / "profil"
    glossary = Glossary.load(profile / "glossar.json")
    hints = CorrectionStore(profile).hints() if profile.exists() else []
    sample = make_sample_image(profile) if (profile / "glyphs" / "manifest.json").exists() else None
    backend = CachedBackend(ClaudeCodeBackend(max_parallel=args.parallel, log=print), home / "cache")
    cfg = PipelineConfig(model=args.modell, passes=tuple(p.strip() for p in args.durchlaeufe.split(",") if p.strip()),
                         verify=not args.ohne_pruefung, glossary=glossary.for_prompt(), confusion_hints=hints,
                         sample_image=sample, work_dir=out / "ausschnitte")
    pages = [PageInput(page_no=i + 1, path=Path(p)) for i, p in enumerate(args.fotos)]
    results = Pipeline(cfg, backend, log=print).run(pages)
    body = "\n\n".join(page_to_tex(r.items, label=r.label) for r in results)
    (out / "notizen.tex").write_text(standalone_document(body), "utf-8")
    (out / "ergebnis.json").write_text(json.dumps(
        [{"seite": r.label, "qualitaet": r.quality.__dict__ if r.quality else None,
          "items": [it.to_dict() for it in r.items]} for r in results], ensure_ascii=False, indent=1,
        default=str), "utf-8")
    (out / "pruefbericht.html").write_text(review_html(results), "utf-8")
    n_red = sum(it.confidence == "rot" for r in results for it in r.items)
    n_yel = sum(it.confidence == "gelb" for r in results for it in r.items)
    print(f"\nFertig: {out / 'notizen.tex'}  ({n_red} rot, {n_yel} gelb – siehe pruefbericht.html)")
    return 0


def review_html(results) -> str:
    """Einfacher Prüfbericht (bis die App fertig ist): rote zuerst, dann gelbe, dann grüne."""
    order = {"rot": 0, "gelb": 1, "gruen": 2}
    rows = []
    items = [(r, it) for r in results for it in r.items]
    items.sort(key=lambda x: (order.get(x[1].confidence, 3), x[1].page, x[1].id))
    for r, it in items:
        img = f'<img src="{html.escape(Path(it.crop_path).resolve().as_uri())}">' if it.crop_path else ""
        reasons = "<br>".join(html.escape(x) for x in it.reasons + it.warnings)
        alts = "<br>".join(html.escape(a) for a in it.alternatives)
        rows.append(f'<tr class="{it.confidence}"><td>{html.escape(r.label)}<br>{it.id}<br>{it.kind}</td>'
                    f'<td>{img}</td><td><code>{html.escape(it.latex)}</code>'
                    f'{"<br><small>Alternativen:<br>" + alts + "</small>" if alts else ""}</td><td>{reasons}</td></tr>')
    warn = "".join(f"<li>{html.escape(r.label)}: {html.escape(w)}</li>" for r in results
                   for w in (r.quality.warnings if r.quality else []))
    return ("<!doctype html><meta charset=utf-8><title>Prüfbericht</title><style>"
            "body{font-family:sans-serif;margin:16px}td{border-bottom:1px solid #ccc;padding:6px;vertical-align:top}"
            "img{max-width:520px}.rot{background:#fde2e2}.gelb{background:#fff6cc}.gruen{background:#e6f6e6}"
            "code{white-space:pre-wrap}</style><h1>Prüfbericht</h1>"
            + (f"<h2>Foto-Hinweise</h2><ul>{warn}</ul>" if warn else "")
            + "<table>" + "".join(rows) + "</table>")


# --------------------------------------------------------------------------- Kalibrierung

def cmd_kalibrierung(args: argparse.Namespace) -> int:
    from .profile import calibration
    home = Path(args.home) if args.home else default_home()
    if args.aktion == "blatt":
        out = Path(args.aus) if args.aus else Path.cwd()
        for p in calibration.make_sheets(out):
            print(f"Erzeugt: {p}")
        print("Ausdrucken, jedes Zeichen zweimal abschreiben, ganzes Blatt fotografieren, dann "
              "`n2p kalibrierung foto <bild>`.")
        return 0
    from .vision import load_image
    res = calibration.extract_glyphs(load_image(args.foto), home / "profil")
    for w in res.warnings:
        print("⚠", w)
    print(f"Blatt {res.sheet + 1}: {sum(len(v) for v in res.glyphs.values())} Schriftproben gespeichert, "
          f"{len(res.empty_cells)} Kästchen leer.")
    return 0 if res.glyphs else 1


# --------------------------------------------------------------------------- main

def main(argv: Optional[list[str]] = None) -> int:
    ap = argparse.ArgumentParser(prog="n2p", description="Notiz2Paper – PC-Server")
    ap.add_argument("--home", default=None, help="Datenordner (Standard: ~/Notiz2Paper)")
    sub = ap.add_subparsers(dest="cmd", required=True)

    d = sub.add_parser("doctor", help="Installation prüfen")
    d.add_argument("--test-aufruf", action="store_true", help="einen echten Test-Aufruf an Claude machen")
    d.set_defaults(func=cmd_doctor)

    e = sub.add_parser("erkennen", help="Fotos erkennen")
    e.add_argument("fotos", nargs="+")
    e.add_argument("--aus", default=None)
    e.add_argument("--modell", default="opus")
    e.add_argument("--durchlaeufe", default="A,B,C")
    e.add_argument("--ohne-pruefung", action="store_true")
    e.add_argument("--parallel", type=int, default=3)
    e.set_defaults(func=cmd_erkennen)

    k = sub.add_parser("kalibrierung", help="Schriftprofil anlegen")
    k.add_argument("aktion", choices=["blatt", "foto"])
    k.add_argument("foto", nargs="?")
    k.add_argument("--aus", default=None)
    k.set_defaults(func=cmd_kalibrierung)

    a = sub.add_parser("auswerten", help="Genauigkeit messen (Optionen: n2p auswerten -h)", add_help=False)
    a.add_argument("rest", nargs=argparse.REMAINDER)
    a.set_defaults(func=lambda ns: __import__("notiz2paper.eval.run_eval", fromlist=["main"]).main(ns.rest))

    from .vorlagen.befehle_cli import registrieren as _vorlagen_befehle
    _vorlagen_befehle(sub)
    from .api.start import registrieren as _server_befehle
    _server_befehle(sub)

    args = ap.parse_args(argv)
    return int(args.func(args) or 0)


if __name__ == "__main__":
    sys.exit(main())
