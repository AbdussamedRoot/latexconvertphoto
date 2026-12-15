"""Kompilierdienst: latexmk (pdfLaTeX/LuaLaTeX/XeLaTeX) mit SyncTeX, ohne Shell-Escape, mit Zeitlimit.

Liefert PDF, Seitenzahl und deutsche Meldungen (siehe :mod:`fehler`). Die SyncTeX-Datei
(``main.synctex.gz``) erlaubt später im Editor den Sprung PDF -> Code -> Foto.
"""
from __future__ import annotations

import os
import re
import shutil
import signal
import subprocess
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable, Optional

from .fehler import Meldung, meldungen

ENGINES = {"pdflatex": "-pdf", "lualatex": "-lualatex", "xelatex": "-xelatex"}


@dataclass
class Ergebnis:
    ok: bool
    pdf: Optional[Path]
    seiten: int = 0
    meldungen: list[Meldung] = field(default_factory=list)
    dauer_s: float = 0.0
    log_ende: str = ""

    @property
    def fehler(self) -> list[Meldung]:
        return [m for m in self.meldungen if m.art == "fehler"]

    @property
    def warnungen(self) -> list[Meldung]:
        return [m for m in self.meldungen if m.art == "warnung"]


def latexmk_verfuegbar() -> bool:
    return shutil.which("latexmk") is not None


def kompilieren(ordner: Path, hauptdatei: str = "main.tex", *, engine: str = "pdflatex", timeout_s: int = 240,
                suchpfade: Iterable[Path] = ()) -> Ergebnis:
    ordner = Path(ordner)
    stamm = Path(hauptdatei).stem
    if not latexmk_verfuegbar():
        return Ergebnis(False, None, meldungen=[Meldung("fehler", "latexmk fehlt",
                                                        "latexmk wurde nicht gefunden. Bitte TeX Live installieren "
                                                        "(siehe README).")])
    extra = os.pathsep.join(str(Path(p).resolve()) for p in suchpfade)
    env = dict(os.environ, openout_any="p", shell_escape="f")
    if extra:
        for var in ("TEXINPUTS", "BSTINPUTS", "BIBINPUTS"):
            env[var] = "." + os.pathsep + extra + os.pathsep + env.get(var, "")
    cmd = ["latexmk", ENGINES.get(engine, "-pdf"), "-interaction=nonstopmode", "-file-line-error", "-synctex=1",
           "-no-shell-escape", "-f", hauptdatei]
    t0 = time.monotonic()
    try:
        proc = subprocess.Popen(cmd, cwd=ordner, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                text=True, encoding="utf-8", errors="replace", start_new_session=True)
        try:
            out, _ = proc.communicate(timeout=timeout_s)
        except subprocess.TimeoutExpired:
            os.killpg(proc.pid, signal.SIGKILL)
            proc.communicate()
            return Ergebnis(False, None, dauer_s=time.monotonic() - t0, meldungen=[Meldung(
                "fehler", "Zeitüberschreitung", f"Das Kompilieren hat länger als {timeout_s} s gedauert und wurde "
                "abgebrochen. Meist liegt eine Endlosschleife in einem Befehl vor.")])
    except OSError as e:
        return Ergebnis(False, None, meldungen=[Meldung("fehler", str(e), "latexmk konnte nicht gestartet werden.")])
    dauer = time.monotonic() - t0

    def lies(endung: str) -> str:
        p = ordner / f"{stamm}{endung}"
        return p.read_text("utf-8", errors="replace") if p.exists() else ""
    log, tex, blg = lies(".log"), lies(".tex"), lies(".blg")
    ms = meldungen(log, tex, blg)
    pdf = ordner / f"{stamm}.pdf"
    m = re.search(r"Output written on .*?\((\d+) pages?", log)
    seiten = int(m.group(1)) if m else 0
    ok = proc.returncode == 0 and pdf.exists() and not any(x.art == "fehler" for x in ms)
    if proc.returncode != 0 and not any(x.art == "fehler" for x in ms):
        ms.insert(0, Meldung("fehler", "latexmk-Fehler", "Das Kompilieren ist fehlgeschlagen. Die Einzelheiten stehen "
                                                       "im Protokoll (main.log)."))
    return Ergebnis(ok, pdf if pdf.exists() else None, seiten, ms, dauer, (out or "")[-3000:])


def aufraeumen(ordner: Path, hauptdatei: str = "main.tex") -> None:
    """Hilfsdateien löschen (PDF, .tex, .bib, Bilder und SyncTeX bleiben)."""
    stamm = Path(hauptdatei).stem
    for endung in (".aux", ".fls", ".fdb_latexmk", ".out", ".toc", ".bbl", ".blg", ".nav", ".snm", ".vrb",
                   ".lof", ".lot", ".run.xml", ".bcf", "Notes.bib"):
        p = Path(ordner) / f"{stamm}{endung}"
        if p.exists():
            p.unlink()
