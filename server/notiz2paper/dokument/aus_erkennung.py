"""Erkannte Seiten (Pipeline-Ergebnis) in Blöcke des Inhaltsmodells übersetzen.

Es wird nichts verändert und nichts ergänzt: Text bleibt Text, Formeln bleiben Formeln,
mehrzeilige Rechnungen werden eine Herleitung, Skizzen ein Bild. Durchgestrichenes fällt weg.
Jeder Block merkt sich, woher er stammt (Seite, Item-IDs, Ausschnitt) und wie sicher die
Erkennung war, damit der Editor vom Code zum Foto springen kann.
"""
from __future__ import annotations

from typing import Iterable, Optional

from ..recognize.pipeline import order_items
from ..types import Item
from .modell import Abschnitt, Block

_ORDER = {"gruen": 0, "gelb": 1, "rot": 2}


def _schlechteste(items: Iterable[Item]) -> str:
    return max((it.confidence for it in items), key=lambda c: _ORDER.get(c, 2), default="rot")


def _quelle(items: list[Item]) -> dict:
    xs = [it.bbox for it in items if it.bbox]
    bbox = [min(b[0] for b in xs), min(b[1] for b in xs), max(b[2] for b in xs), max(b[3] for b in xs)] if xs else None
    return {"seite": items[0].page, "items": [it.id for it in items], "bbox": bbox}


def bloecke_aus_items(items: list[Item]) -> list[Block]:
    ordered = order_items(items)
    out: list[Block] = []
    i = 0
    while i < len(ordered):
        it = ordered[i]
        if it.kind == "durchgestrichen":
            i += 1
            continue
        if it.kind == "text":
            grp = [it]
            j = i + 1
            while j < len(ordered) and ordered[j].kind == "text":
                grp.append(ordered[j])
                j += 1
            out.append(Block("text", inhalt="\n".join(g.latex.strip() for g in grp),
                             quelle=_quelle(grp), ampel=_schlechteste(grp)))
            i = j
            continue
        if it.kind == "skizze":
            out.append(Block("bild", pfad=it.crop_path, quelle=_quelle([it]), ampel=it.confidence))
            i += 1
            continue
        if it.kind == "randnotiz":
            out.append(Block("randnotiz", inhalt=it.latex, quelle=_quelle([it]), ampel=it.confidence))
            i += 1
            continue
        grp = [it]
        if it.group:
            j = i + 1
            while j < len(ordered) and ordered[j].group == it.group and \
                    ordered[j].kind not in ("text", "skizze", "durchgestrichen", "randnotiz"):
                grp.append(ordered[j])
                j += 1
        if len(grp) > 1:
            out.append(Block("herleitung", zeilen=[g.latex for g in grp], eingerahmt=any(g.boxed for g in grp),
                             quelle=_quelle(grp), ampel=_schlechteste(grp)))
        else:
            out.append(Block("formel", inhalt=it.latex, eingerahmt=it.boxed, quelle=_quelle([it]),
                             ampel=it.confidence))
        i += len(grp)
    return out


def abschnitt_aus_items(items: list[Item], *, titel: str = "", art: str = "frei",
                        label: Optional[str] = None) -> Abschnitt:
    return Abschnitt(titel=titel, art=art, bloecke=bloecke_aus_items(items), label=label)
