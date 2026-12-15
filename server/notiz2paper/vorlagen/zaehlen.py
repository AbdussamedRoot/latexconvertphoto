"""Wörter, Zeichen und Journal-Längen zählen und gegen die Grenzen der Vorlage prüfen.

Die APS-Längenberechnung (PRL & Co.) folgt dem offiziellen „Length Guide“ von APS:
Wörter im Text + Gleichungszeilen + Abbildungen nach Seitenverhältnis. Die Umrechnungsfaktoren
stehen in den Konstanten unten.
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Optional

from ..dokument import Dokument

# APS Length Guide (siehe docs/VORLAGEN.md, Quelle dort)
APS_WOERTER_PRO_GLEICHUNGSZEILE = 16
APS_BILD_EINSPALTIG = (150.0, 20.0)      # Wörter = a / Seitenverhältnis + b
APS_BILD_ZWEISPALTIG = (300.0, 40.0)     # Wörter = a / (0,5 · Seitenverhältnis) + b
APS_BILD_PAUSCHAL = (170, 340)           # PRX, RMP u. a.: pauschal je Abbildung (ein-/zweispaltig)

_KOMMENTAR = re.compile(r"(?<!\\)%.*")
_MATHE_INLINE = re.compile(r"(?<!\\)\$[^$]+\$")
_BEFEHL_MIT_ARG_WEG = re.compile(r"\\(cite[tp]?|label|nocite)\*?\{[^}]*\}")
_VERWEIS = re.compile(r"\\(eqref|ref|autoref|cref|Cref)\{[^}]*\}")
_BEFEHL = re.compile(r"\\[A-Za-z@]+\*?")
_WORT = re.compile(r"[0-9A-Za-zÄÖÜäöüßÀ-ÿ]+(?:[-'’][0-9A-Za-zÄÖÜäöüßÀ-ÿ]+)*")


def woerter(latex: str) -> int:
    """Wörter in LaTeX-Text: Inline-Mathe zählt als ein Wort, Verweise als ein Wort, Zitate gar nicht."""
    s = _KOMMENTAR.sub("", latex or "")
    s = _MATHE_INLINE.sub(" MATHE ", s)
    s = _BEFEHL_MIT_ARG_WEG.sub(" ", s)
    s = _VERWEIS.sub(" VERWEIS ", s)
    s = _BEFEHL.sub(" ", s)
    s = s.replace("~", " ")
    return len(_WORT.findall(s))


def _text_bloecke(bloecke):
    for b in bloecke:
        if b.art in ("text", "randnotiz"):
            yield b.inhalt
        if b.art == "kasten":
            if b.inhalt:
                yield b.inhalt
            yield from _text_bloecke(b.kinder)


def _formelzeilen(bloecke) -> int:
    n = 0
    for b in bloecke:
        if b.art == "formel":
            n += 1 + b.inhalt.count("\\\\")
        elif b.art == "herleitung":
            n += max(1, len([z for z in b.zeilen if z.strip()]))
        elif b.art == "kasten":
            n += _formelzeilen(b.kinder)
    return n


def _bilder(bloecke):
    for b in bloecke:
        if b.art == "bild":
            yield b
        if b.art == "kasten":
            yield from _bilder(b.kinder)


def _seitenverhaeltnis(pfad: Optional[str], basis: Optional[Path]) -> float:
    """Breite/Höhe des Bildes (1,5 falls unbekannt)."""
    if not pfad:
        return 1.5
    p = Path(pfad)
    if not p.is_absolute() and basis:
        p = basis / p
    try:
        from PIL import Image
        with Image.open(p) as im:
            w, h = im.size
        return w / h if h else 1.5
    except Exception:
        return 1.5


def statistik(dok: Dokument, *, bildbasis: Optional[Path] = None) -> dict:
    alle = [b for a in dok.abschnitte for b in a.bloecke]
    text_w = sum(woerter(t) for t in _text_bloecke(alle))
    unterschriften = sum(woerter(b.unterschrift) for b in _bilder(alle))
    m = dok.metadaten
    return {
        "woerter_text": text_w,
        "woerter_bildunterschriften": unterschriften,
        "abstract_woerter": woerter(m.abstract),
        "abstract_zeichen": len(m.abstract.strip()),
        "titel_zeichen": len(m.titel.strip()),
        "formelzeilen": _formelzeilen(alle),
        "bilder": [round(_seitenverhaeltnis(b.pfad, bildbasis), 3) for b in _bilder(alle)],
        "abschnitte": len(dok.abschnitte),
    }


def aps_laenge(st: dict, *, zweispaltig_bilder: bool = False, pauschal: bool = False) -> int:
    """Länge in „Wörtern“ nach dem APS Length Guide (Text + Gleichungen + Abbildungen)."""
    w = st["woerter_text"] + st["woerter_bildunterschriften"]
    w += APS_WOERTER_PRO_GLEICHUNGSZEILE * st["formelzeilen"]
    for asp in st["bilder"]:
        if pauschal:
            w += APS_BILD_PAUSCHAL[1 if zweispaltig_bilder else 0]
        elif zweispaltig_bilder:
            a, b = APS_BILD_ZWEISPALTIG
            w += a / (0.5 * asp) + b
        else:
            a, b = APS_BILD_EINSPALTIG
            w += a / asp + b
    return int(round(w))


def pruefen(st: dict, limits: dict, *, sprache: str = "de") -> list[str]:
    """Deutsche Hinweise, wenn eine Grenze der Vorlage überschritten ist (es wird nie etwas gekürzt)."""
    out = []
    erlaubt = "empfohlen sind" if limits.get("richtwert") else "erlaubt sind"
    if "abstract_woerter" in limits and st["abstract_woerter"] > limits["abstract_woerter"]:
        out.append(f"Abstract: {st['abstract_woerter']} Wörter, {erlaubt} höchstens {limits['abstract_woerter']}.")
    if "abstract_zeichen" in limits and st["abstract_zeichen"] > limits["abstract_zeichen"]:
        out.append(f"Abstract: {st['abstract_zeichen']} Zeichen, {erlaubt} höchstens {limits['abstract_zeichen']}.")
    if "titel_zeichen" in limits and st["titel_zeichen"] > limits["titel_zeichen"]:
        out.append(f"Titel: {st['titel_zeichen']} Zeichen, erlaubt sind höchstens {limits['titel_zeichen']}.")
    if "aps_woerter" in limits:
        n = aps_laenge(st, pauschal=bool(limits.get("aps_bild_pauschal")))
        if n > limits["aps_woerter"]:
            out.append(f"Länge nach APS-Rechnung: etwa {n} Wörter, erlaubt sind {limits['aps_woerter']} "
                       "(Text, Gleichungszeilen und Abbildungen zusammen).")
    if "woerter" in limits and st["woerter_text"] > limits["woerter"]:
        out.append(f"Text: {st['woerter_text']} Wörter, empfohlen sind höchstens {limits['woerter']}.")
    return out
