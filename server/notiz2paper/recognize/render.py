"""Erkanntes LaTeX wieder rendern (für den Prüf-Agenten und die Prüfansicht).

Benötigt eine LaTeX-Installation (TeX Live oder MiKTeX) mit ``pdflatex``. Gerendert wird
jedes Element einzeln (parallel), damit ein Fehler in einer Zeile die anderen nicht
blockiert. Shell-Escape ist aus, gefährliche Primitive werden abgelehnt.
"""
from __future__ import annotations

import hashlib
import os
import re
import shutil
import subprocess
import tempfile
import threading
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

import numpy as np

PREAMBLE = r"""\documentclass{article}
\usepackage[T1]{fontenc}
\usepackage{lmodern}
\usepackage{amsmath,amssymb}
\usepackage[active,tightpage]{preview}
\setlength\PreviewBorder{4pt}
\newcommand{\unleserlich}{\fbox{\textbf{?}}}
\newcommand{\unsicher}[2]{\relax\ifmmode\boxed{#1\,|\,#2}\else\fbox{#1\,|\,#2}\fi}
\pagestyle{empty}
\begin{document}
"""

# Primitive/Befehle, die in erkannten Notizen nichts zu suchen haben (Schutz vor Dateizugriff etc.)
_FORBIDDEN = re.compile(
    r"\\(input|include|openin|openout|read|write|immediate|csname|catcode|def|edef|gdef|xdef|let|"
    r"usepackage|documentclass|special|newcommand|renewcommand|loop|everyjob|jobname|pdfprimitive|"
    r"directlua|ShellEscape|includegraphics)\b")


@dataclass
class RenderResult:
    image: Optional[np.ndarray]   # Graustufen uint8 (weiß = 255) oder None
    error: Optional[str] = None   # deutsche Kurzmeldung bei Fehler


def find_pdflatex() -> Optional[str]:
    exe = os.environ.get("N2P_PDFLATEX") or shutil.which("pdflatex")
    if exe:
        return exe
    for cand in (r"C:\Program Files\MiKTeX\miktex\bin\x64\pdflatex.exe",):
        if Path(cand).exists():
            return cand
    return None


def is_safe_latex(src: str) -> bool:
    return not _FORBIDDEN.search(src)


def _body(kind: str, latex: str) -> str:
    s = latex.strip()
    if kind == "formel":
        s = s.strip("$")
        if s.startswith(r"\[") and s.endswith(r"\]"):
            s = s[2:-2]
        if "\\\\" in s or "&" in s:
            return "\\begin{preview}$\\begin{aligned}" + s + "\\end{aligned}$\\end{preview}\n"
        return "\\begin{preview}$\\displaystyle " + s + "$\\end{preview}\n"
    # Text: Sonderzeichen außerhalb von Mathe entschärfen
    out = []
    in_math = False
    for i, ch in enumerate(s):
        if ch == "$" and (i == 0 or s[i - 1] != "\\"):
            in_math = not in_math
            out.append(ch)
        elif not in_math and ch in "%#&_^~":
            out.append({"%": r"\%", "#": r"\#", "&": r"\&", "_": r"\_", "^": r"\^{}", "~": r"\~{}"}[ch])
        else:
            out.append(ch)
    return "\\begin{preview}\\mbox{" + "".join(out) + "}\\end{preview}\n"


class LatexRenderer:
    def __init__(self, cache_dir: Optional[Path] = None, *, dpi: int = 220, max_parallel: int = 4,
                 timeout_s: float = 30.0):
        self.exe = find_pdflatex()
        self.dpi = dpi
        self.max_parallel = max_parallel
        self.timeout_s = timeout_s
        self.cache_dir = Path(cache_dir) if cache_dir else Path(tempfile.gettempdir()) / "notiz2paper-render"
        self.cache_dir.mkdir(parents=True, exist_ok=True)

    @property
    def available(self) -> bool:
        return self.exe is not None

    def _key(self, kind: str, latex: str) -> str:
        return hashlib.sha256(f"{kind}\x00{latex}\x00{self.dpi}\x00v1".encode()).hexdigest()[:32]

    def render_one(self, kind: str, latex: str) -> RenderResult:
        if not latex.strip():
            return RenderResult(None, "leer")
        if not is_safe_latex(latex):
            return RenderResult(None, "enthält nicht erlaubte LaTeX-Befehle")
        if not self.exe:
            return RenderResult(None, "kein pdflatex gefunden")
        key = self._key(kind, latex)
        png = self.cache_dir / f"{key}.png"
        err = self.cache_dir / f"{key}.err"
        if png.exists():
            import cv2
            img = cv2.imread(str(png), cv2.IMREAD_GRAYSCALE)
            if img is not None:
                return RenderResult(img)
        if err.exists():
            return RenderResult(None, err.read_text("utf-8"))
        with tempfile.TemporaryDirectory(prefix="n2p-tex-") as td:
            tex = Path(td) / "z.tex"
            tex.write_text(PREAMBLE + _body(kind, latex) + "\\end{document}\n", "utf-8")
            env = dict(os.environ, openin_any="p", openout_any="p", shell_escape="f")
            try:
                proc = subprocess.run(
                    [self.exe, "-interaction=nonstopmode", "-halt-on-error", "-no-shell-escape", "z.tex"],
                    cwd=td, capture_output=True, text=True, timeout=self.timeout_s, env=env,
                    encoding="utf-8", errors="replace")
            except subprocess.TimeoutExpired:
                err.write_text("Zeitüberschreitung beim Rendern", "utf-8")
                return RenderResult(None, "Zeitüberschreitung beim Rendern")
            pdf = Path(td) / "z.pdf"
            if proc.returncode != 0 or not pdf.exists():
                msg = _first_tex_error(proc.stdout)
                err.write_text(msg, "utf-8")
                return RenderResult(None, msg)
            img = _pdf_to_gray(pdf, self.dpi)
        if img is None:
            return RenderResult(None, "PDF konnte nicht gerendert werden")
        import cv2
        cv2.imwrite(str(png), img)
        return RenderResult(img)

    def render_many(self, items: list[tuple[str, str]]) -> list[RenderResult]:
        if not items:
            return []
        with ThreadPoolExecutor(max_workers=self.max_parallel) as ex:
            return list(ex.map(lambda kl: self.render_one(*kl), items))


def _first_tex_error(log: str) -> str:
    for line in log.splitlines():
        if line.startswith("!"):
            return "LaTeX-Fehler: " + line[1:].strip()[:160]
    return "LaTeX-Fehler (unbekannt)"


# PDFium ist nicht threadsicher: pdflatex läuft parallel, das Rastern der PDFs nacheinander.
_PDFIUM_LOCK = threading.Lock()


def _pdf_to_gray(pdf: Path, dpi: int) -> Optional[np.ndarray]:
    try:
        import pypdfium2 as pdfium
    except ImportError:  # pragma: no cover
        return None
    with _PDFIUM_LOCK:
        try:
            doc = pdfium.PdfDocument(str(pdf))
        except Exception:  # beschädigtes/leeres PDF -> als Renderfehler melden, nicht abstürzen
            return None
        try:
            page = doc[0]
            bmp = page.render(scale=dpi / 72.0, grayscale=True)
            arr = bmp.to_numpy()
            if arr.ndim == 3:
                arr = arr[..., 0]
            return np.ascontiguousarray(arr.astype(np.uint8))
        finally:
            doc.close()
