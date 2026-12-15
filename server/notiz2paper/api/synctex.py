"""PDF ⇄ Block über SyncTeX und die ``%% nzp:block <id>``-Marken in ``main.tex``.

* Tippen ins PDF: ``synctex edit`` liefert die Zeile in ``main.tex``; der letzte Block-Marker
  davor ist der gesuchte Block.
* Block anzeigen: die erste Zeile nach dem Marker geht an ``synctex view`` und liefert Seite
  und Rechteck im PDF (Punkte, Ursprung oben links).
"""
from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path
from typing import Optional

_MARKE = re.compile(r"^%% nzp:(block|abschnitt) (\S+)")


def verfuegbar() -> bool:
    return shutil.which("synctex") is not None


def _marken(tex: Path) -> list[tuple[int, str, str]]:
    out = []
    for i, zeile in enumerate(tex.read_text("utf-8", errors="replace").splitlines(), 1):
        m = _MARKE.match(zeile)
        if m:
            out.append((i, m.group(1), m.group(2)))
    return out


def _felder(text: str) -> list[dict]:
    """Zerlegt die Ausgabe von ``synctex`` in Datensätze."""
    recs, cur = [], {}
    for zeile in text.splitlines():
        if ":" not in zeile:
            continue
        k, v = zeile.split(":", 1)
        if k in cur and k in ("Page", "Input", "Output"):
            recs.append(cur)
            cur = {}
        cur[k] = v.strip()
    if cur:
        recs.append(cur)
    return recs


def pdf_zu_block(ordner: Path, seite: int, x: float, y: float) -> Optional[dict]:
    """Seite (ab 1) und Punkt im PDF (pt, oben links) -> {"block"| "abschnitt": id, "zeile": n}."""
    pdf, tex = Path(ordner) / "main.pdf", Path(ordner) / "main.tex"
    if not (pdf.is_file() and tex.is_file() and verfuegbar()):
        return None
    r = subprocess.run(["synctex", "edit", "-o", f"{int(seite)}:{x:.2f}:{y:.2f}:{pdf}"], cwd=ordner,
                       capture_output=True, text=True, timeout=20)
    zeilen = [int(rec["Line"]) for rec in _felder(r.stdout) if rec.get("Line", "").lstrip("-").isdigit()
              and Path(rec.get("Input", "")).name == "main.tex"]
    if not zeilen:
        return None
    ziel = zeilen[0]
    treffer = None
    for nr, art, mid in _marken(tex):
        if nr > ziel:
            break
        treffer = (art, mid)
    if treffer is None:
        return {"zeile": ziel}
    return {treffer[0]: treffer[1], "zeile": ziel}


def block_zu_pdf(ordner: Path, block_id: str) -> Optional[dict]:
    """Block -> {"seite", "x", "y", "b", "h"} (pt, oben links) oder None."""
    pdf, tex = Path(ordner) / "main.pdf", Path(ordner) / "main.tex"
    if not (pdf.is_file() and tex.is_file() and verfuegbar()):
        return None
    zeilen = tex.read_text("utf-8", errors="replace").splitlines()
    start = None
    for i, z in enumerate(zeilen, 1):
        m = _MARKE.match(z)
        if m and m.group(1) == "block" and m.group(2) == block_id:
            start = i
            break
    if start is None:
        return None
    for nr in range(start + 1, min(start + 12, len(zeilen) + 1)):
        z = zeilen[nr - 1].strip()
        if not z or z.startswith("%"):
            continue
        r = subprocess.run(["synctex", "view", "-i", f"{nr}:1:{tex}", "-o", str(pdf)], cwd=ordner,
                           capture_output=True, text=True, timeout=20)
        recs = [rec for rec in _felder(r.stdout) if "Page" in rec]
        if recs:
            rec = recs[0]
            try:
                return {"seite": int(rec["Page"]), "x": float(rec.get("h", rec.get("x", 0))),
                        "y": float(rec.get("v", rec.get("y", 0))) - float(rec.get("H", 0)),
                        "b": float(rec.get("W", 0)), "h": float(rec.get("H", 0)) + float(rec.get("D", 0) or 0)}
            except (KeyError, ValueError):
                return None
    return None
