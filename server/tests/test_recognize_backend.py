"""Tests für die Claude-Anbindung (ohne echten Claude-Aufruf: ein Fake-`claude` emuliert stream-json)."""
from __future__ import annotations

import json
import os
import stat
import sys
import textwrap
from pathlib import Path

import pytest

from notiz2paper.recognize import prompts
from notiz2paper.recognize.backend import (BackendError, CachedBackend, ClaudeCodeBackend, QueueBackend,
                                           ReplayBackend, VisionImage, VisionJob, check_schema,
                                           extract_json_object)

PNG_1PX = bytes.fromhex("89504e470d0a1a0a0000000d4948445200000001000000010806000000"
                        "1f15c4890000000d49444154789c6360000002000154a24f5d0000000049454e44ae426082")


def make_job(name="t", text="hallo") -> VisionJob:
    return VisionJob(kind="transkription", name=name, system=prompts.SYSTEM_TRANSKRIPTION, text=text,
                     images=[VisionImage("Nummer 1:", PNG_1PX)], schema=prompts.SCHEMA_TRANSKRIPTION)


def test_extract_json_object_variants():
    assert extract_json_object('{"a": 1}') == {"a": 1}
    assert extract_json_object('Hier: ```json\n{"a": {"b": "}"}}\n``` fertig') == {"a": {"b": "}"}}
    assert extract_json_object('Text {"x": [1, 2]} Rest') == {"x": [1, 2]}
    assert extract_json_object("kein json") is None


def test_check_schema():
    good = {"zeilen": [{"nr": 1, "typ": "formel", "latex": "x"}]}
    assert check_schema(good, prompts.SCHEMA_TRANSKRIPTION) == []
    bad = {"zeilen": [{"nr": "1", "typ": "quatsch"}]}
    errs = check_schema(bad, prompts.SCHEMA_TRANSKRIPTION)
    assert any("integer" in e for e in errs) and any("nicht erlaubt" in e for e in errs)
    assert any("latex" in e for e in errs)


def test_job_key_stable_and_sensitive():
    a, b = make_job(), make_job()
    assert a.key() == b.key()
    c = make_job(text="anders")
    assert c.key() != a.key()
    d = make_job()
    d.meta["x"] = 1  # meta gehört nicht zum Schlüssel
    assert d.key() == a.key()


def test_queue_backend_roundtrip(tmp_path: Path):
    q = QueueBackend(tmp_path)
    job = make_job()
    assert q.run_many([job]) == [None]
    d = q.job_dir(job)
    assert (d / "auftrag.md").exists() and (d / "bild_01.png").exists()
    text = (d / "auftrag.md").read_text("utf-8")
    assert "Systemanweisung" in text and "antwort.json" in text
    assert q.pending_dirs() == [d]
    (d / "antwort.json").write_text(json.dumps({"zeilen": [{"nr": 1, "typ": "formel", "latex": "a=b"}]}), "utf-8")
    assert q.run_many([job])[0]["zeilen"][0]["latex"] == "a=b"
    assert q.pending_dirs() == []


def test_queue_backend_rejects_invalid_answer(tmp_path: Path):
    q = QueueBackend(tmp_path)
    job = make_job()
    q.run_many([job])
    (q.job_dir(job) / "antwort.json").write_text('{"falsch": 1}', "utf-8")
    assert q.run_many([job]) == [None]
    assert q.invalid


def test_cached_backend(tmp_path: Path):
    calls = []

    def responder(job):
        calls.append(job.name)
        return {"zeilen": []}

    cb = CachedBackend(ReplayBackend(responder), tmp_path)
    j = make_job()
    assert cb.run_many([j]) == [{"zeilen": []}]
    assert cb.run_many([j]) == [{"zeilen": []}]
    assert calls == ["t"] and cb.hits == 1


FAKE_CLAUDE = r'''#!{python}
import json, os, sys
args = sys.argv[1:]
if "--help" in args:
    print("Usage: claude --tools --json-schema --no-session-persistence --safe-mode --strict-mcp-config "
          "--permission-prompts --max-turns --effort --system-prompt-file --input-format --output-format")
    sys.exit(0)
msg = json.loads(sys.stdin.readline())
content = msg["message"]["content"]
n_img = sum(1 for c in content if c.get("type") == "image")
mode = os.environ.get("FAKE_MODE", "ok")
if mode == "auth":
    print(json.dumps({"type": "result", "subtype": "error", "is_error": True,
                      "result": "Not logged in · Please run /login"}))
    sys.exit(1)
info = {"api_key_seen": "ANTHROPIC_API_KEY" in os.environ, "n_img": n_img,
        "has_tools_flag": "--tools" in args, "bare": "--bare" in args,
        "sys_file": args[args.index("--system-prompt-file") + 1] if "--system-prompt-file" in args else None}
print(json.dumps({"type": "system", "subtype": "init"}))
print(json.dumps({"type": "assistant", "message": {"content": [{"type": "text", "text": "..."}]}}))
out = {"zeilen": [{"nr": 1, "typ": "formel", "latex": json.dumps(info)}]}
if mode == "textonly":
    print(json.dumps({"type": "result", "subtype": "success", "is_error": False,
                      "result": "Ergebnis:\n```json\n" + json.dumps(out) + "\n```", "usage": {}}))
else:
    print(json.dumps({"type": "result", "subtype": "success", "is_error": False, "result": "",
                      "structured_output": out, "usage": {"input_tokens": 10, "output_tokens": 5}}))
'''


@pytest.fixture
def fake_claude(tmp_path: Path) -> Path:
    if os.name == "nt":
        pytest.skip("Fake-Skript nur unter POSIX")
    p = tmp_path / "claude"
    p.write_text(FAKE_CLAUDE.replace("{python}", sys.executable), "utf-8")
    p.chmod(p.stat().st_mode | stat.S_IEXEC)
    return p


def test_claude_backend_with_fake(fake_claude: Path, tmp_path: Path, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test-darf-nicht-durch")
    be = ClaudeCodeBackend(str(fake_claude), max_parallel=2, workdir=tmp_path / "w", retries=0)
    args = be.build_args(make_job())
    assert "--bare" not in args            # bare würde den Abo-Login ignorieren
    assert "--no-session-persistence" in args and "--json-schema" in args
    res = be.run_many([make_job("a"), make_job("b", text="x")])
    for r in res:
        info = json.loads(r["zeilen"][0]["latex"])
        assert info["api_key_seen"] is False   # API-Key wird nie weitergereicht
        assert info["n_img"] == 1 and info["has_tools_flag"] and not info["bare"]
    assert be.stats.calls == 2 and be.stats.images == 2


def test_claude_backend_text_fallback(fake_claude: Path, tmp_path: Path, monkeypatch):
    monkeypatch.setenv("FAKE_MODE", "textonly")
    be = ClaudeCodeBackend(str(fake_claude), workdir=tmp_path / "w", retries=0)
    assert be.run_one(make_job())["zeilen"][0]["nr"] == 1


def test_claude_backend_auth_error_is_german(fake_claude: Path, tmp_path: Path, monkeypatch):
    monkeypatch.setenv("FAKE_MODE", "auth")
    be = ClaudeCodeBackend(str(fake_claude), workdir=tmp_path / "w", retries=0)
    with pytest.raises(BackendError, match="nicht angemeldet"):
        be.run_one(make_job())
