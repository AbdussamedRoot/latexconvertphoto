"""Vorschaubilder für die Vorlagen-Galerie: jede Variante mit Beispielinhalt setzen und rastern.

* ``*_klein.png``: erste Seite, schmal (Kachel in der Galerie, wird mit der App ausgeliefert)
* ``*_seiteN.png``: alle Seiten in Lesegröße (ganzseitige Vorschau nach Antippen; auf Wunsch)
"""
from __future__ import annotations

import json
import shutil
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Iterable, Optional

import cv2
import numpy as np

from ..dokument import Layout
from ..recognize.render import _PDFIUM_LOCK
from .beispiel import beispiel_dokument
from .katalog import Vorlage, alle_vorlagen
from .kompilieren import kompilieren
from .rendern import rendern

VORSCHAU_DIR = Path(__file__).resolve().parent / "vorschau"


def pdf_seiten(pdf: Path, breite: int, seiten: Optional[Iterable[int]] = None) -> list[np.ndarray]:
    """PDF-Seiten als BGR-Bilder mit fester Breite (Pixel)."""
    import pypdfium2 as pdfium
    out = []
    with _PDFIUM_LOCK:
        doc = pdfium.PdfDocument(str(pdf))
        try:
            nummern = list(seiten) if seiten is not None else range(len(doc))
            for i in nummern:
                if i >= len(doc):
                    break
                page = doc[i]
                w_pt = page.get_width()
                bmp = page.render(scale=breite / w_pt)
                arr = bmp.to_numpy()
                # PDFium liefert BGR(A) – für OpenCV nur den Alphakanal entfernen
                out.append(np.ascontiguousarray(arr[..., :3]) if arr.ndim == 3 else cv2.cvtColor(arr, cv2.COLOR_GRAY2BGR))
        finally:
            doc.close()
    return out


def _eine(v: Vorlage, var: dict, ziel: Path, breite_klein: int, breite_gross: int, gross: bool) -> dict:
    with tempfile.TemporaryDirectory(prefix="n2p-vorschau-") as td:
        dok = beispiel_dokument(v.manifest.get("beispiel_sprache", "de"), v.beispiel)
        p = rendern(dok, Layout(v.id, var["id"]), Path(td))
        erg = kompilieren(Path(td), engine=p.engine)
        info = {"vorlage": v.id, "variante": var["id"], "ok": erg.ok, "seiten": erg.seiten,
                "fehler": [m.erklaerung for m in erg.fehler][:3]}
        if not erg.pdf:
            return info
        (ziel / v.id).mkdir(parents=True, exist_ok=True)
        klein = pdf_seiten(erg.pdf, breite_klein, [0])[0]
        cv2.imwrite(str(ziel / v.id / f"{var['id']}_klein.png"), klein, [cv2.IMWRITE_PNG_COMPRESSION, 9])
        if gross:
            for n, img in enumerate(pdf_seiten(erg.pdf, breite_gross), 1):
                cv2.imwrite(str(ziel / v.id / f"{var['id']}_seite{n}.png"), img, [cv2.IMWRITE_PNG_COMPRESSION, 9])
            shutil.copyfile(erg.pdf, ziel / v.id / f"{var['id']}.pdf")
        return info


def vorschau_pdf(vid: str, variante: str, ziel: Path) -> Optional[Path]:
    """Beispiel-PDF einer Variante für die Ganzseiten-Vorschau (wird in ``ziel`` zwischengespeichert)."""
    from .katalog import vorlage
    pdf = Path(ziel) / vid / f"{variante}.pdf"
    if pdf.is_file():
        return pdf
    v = vorlage(vid)
    var = next((x for x in v.varianten() if x["id"] == variante), None)
    if var is None:
        raise KeyError(f"Unbekannte Variante: {variante!r}")
    _eine(v, var, Path(ziel), 360, 1100, True)
    return pdf if pdf.is_file() else None


def vorschau_erzeugen(ziel: Path = VORSCHAU_DIR, *, nur: Optional[set[str]] = None, breite_klein: int = 360,
                      breite_gross: int = 1100, gross: bool = False, parallel: int = 4) -> list[dict]:
    ziel = Path(ziel)
    jobs = [(v, var) for v in alle_vorlagen() for var in v.varianten() if not nur or v.id in nur]
    with ThreadPoolExecutor(max(1, parallel)) as ex:
        res = list(ex.map(lambda j: _eine(j[0], j[1], ziel, breite_klein, breite_gross, gross), jobs))
    (ziel / "index.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), "utf-8")
    return res


def kontaktbogen(bilder: list[Path], spalten: int = 8, breite: int = 240) -> np.ndarray:
    """Alle Kacheln auf einem Bild (zur Durchsicht)."""
    kacheln = []
    for p in bilder:
        img = cv2.imread(str(p))
        if img is None:
            continue
        h = int(img.shape[0] * breite / img.shape[1])
        kacheln.append(cv2.resize(img, (breite, h), interpolation=cv2.INTER_AREA))
    if not kacheln:
        return np.full((10, 10, 3), 255, np.uint8)
    hmax = max(k.shape[0] for k in kacheln)
    zeilen = []
    for i in range(0, len(kacheln), spalten):
        reihe = [cv2.copyMakeBorder(k, 4, 4 + hmax - k.shape[0], 4, 4, cv2.BORDER_CONSTANT, value=(200, 200, 200))
                 for k in kacheln[i:i + spalten]]
        while len(reihe) < spalten:
            reihe.append(np.full_like(reihe[0], 255))
        zeilen.append(np.hstack(reihe))
    return np.vstack(zeilen)
