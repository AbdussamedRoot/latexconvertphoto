"""Inhalt eines Dokuments, getrennt vom Layout.

Der **Inhalt** (Metadaten, Abschnitte mit Blöcken, Literatur) hängt nicht von einer Vorlage ab
und wird als JSON gespeichert. Das **Layout** (Vorlage, Variante, Optionen) liegt getrennt
daneben. Die Vorlage lässt sich jederzeit wechseln, ohne dass sich am Inhalt etwas ändert.

Blöcke enthalten LaTeX so, wie es erkannt oder eingegeben wurde. Die Vorlage bestimmt nur das
Aussehen, zum Beispiel wie ein eingerahmtes Ergebnis oder ein Definitionskasten dargestellt wird.
"""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path
from typing import Any, Optional

BLOCKARTEN = ("text", "formel", "herleitung", "bild", "kasten", "todo", "roh", "randnotiz")
KASTENTYPEN = ("definition", "satz", "beweis", "merke", "beispiel", "bemerkung", "aufgabe", "loesung")
ABSCHNITTSARTEN = ("einleitung", "setup", "rechnung", "ergebnisse", "diskussion", "anhang", "frei")


@dataclass
class Block:
    """Ein Inhaltsbaustein.

    art:
      text        Fließtext mit Inline-Mathe ``$...$`` (``inhalt``)
      formel      abgesetzte Formel (``inhalt`` = Mathe ohne Umgebung)
      herleitung  mehrzeilige Rechnung (``zeilen``), wird als ``align`` gesetzt
      bild        Abbildung (``pfad``, ``unterschrift``, ``breite`` als Anteil der Zeilenbreite)
      kasten      Definition, Satz, Beweis, Merke, Beispiel, Bemerkung, Aufgabe, Lösung (``typ``, ``titel``, ``kinder``)
      todo        Hinweis an dich, z. B. ``unleserlich``
      roh         unverändertes LaTeX (selbst eingegeben)
      randnotiz   Randnotiz aus dem Foto
    """
    art: str
    inhalt: str = ""
    zeilen: list[str] = field(default_factory=list)
    eingerahmt: bool = False           # wichtiges, eingerahmtes Ergebnis
    nummeriert: bool = True
    label: Optional[str] = None
    ergaenzung: bool = False           # nicht aus einem Foto, sondern von dir ergänzt (Lernskript: [E])
    typ: Optional[str] = None
    titel: str = ""
    kinder: list["Block"] = field(default_factory=list)
    pfad: Optional[str] = None
    unterschrift: str = ""
    breite: float = 0.6
    quelle: Optional[dict] = None      # Herkunft im Foto: {"seite": 1, "items": [...], "bbox": [...]}
    ampel: Optional[str] = None        # gruen | gelb | rot (Erkennungssicherheit)
    id: str = ""

    def __post_init__(self) -> None:
        if self.art not in BLOCKARTEN:
            raise ValueError(f"Unbekannte Blockart: {self.art!r}")
        if self.art == "kasten" and self.typ not in KASTENTYPEN:
            raise ValueError(f"Unbekannter Kastentyp: {self.typ!r}")


@dataclass
class Abschnitt:
    titel: str = ""                    # leer: Standardtitel der Abschnittsart in der Dokumentsprache
    art: str = "frei"
    bloecke: list[Block] = field(default_factory=list)
    label: Optional[str] = None
    id: str = ""

    def __post_init__(self) -> None:
        if self.art not in ABSCHNITTSARTEN:
            raise ValueError(f"Unbekannte Abschnittsart: {self.art!r}")


@dataclass
class Autor:
    name: str
    affiliationen: list[int] = field(default_factory=list)   # Indizes in Metadaten.affiliationen
    email: str = ""
    orcid: str = ""
    korrespondierend: bool = False
    vorname: str = ""
    nachname: str = ""

    def teile(self) -> tuple[str, str]:
        """(Vorname, Nachname), notfalls am letzten Leerzeichen getrennt."""
        if self.vorname or self.nachname:
            return self.vorname, self.nachname
        parts = self.name.strip().rsplit(" ", 1)
        return (parts[0], parts[1]) if len(parts) == 2 else ("", parts[0])


@dataclass
class Metadaten:
    titel: str = ""
    kurztitel: str = ""
    untertitel: str = ""
    autoren: list[Autor] = field(default_factory=list)
    affiliationen: list[str] = field(default_factory=list)
    abstract: str = ""
    schluesselwoerter: list[str] = field(default_factory=list)
    danksagung: str = ""
    foerderung: str = ""
    datenverfuegbarkeit: str = ""
    ki_erklaerung: str = ""
    # Schule
    schule: str = ""
    fach: str = ""
    kurs: str = ""
    lehrkraft: str = ""
    schuljahr: str = ""
    datum: str = ""
    ort: str = ""
    sprache: str = "de"                # de | en


@dataclass
class Dokument:
    metadaten: Metadaten = field(default_factory=Metadaten)
    abschnitte: list[Abschnitt] = field(default_factory=list)
    literatur: str = ""                # BibTeX-Einträge
    version: int = 1

    # ------------------------------------------------------------------ IDs
    def alle_bloecke(self):
        def rec(bs):
            for b in bs:
                yield b
                yield from rec(b.kinder)
        for a in self.abschnitte:
            yield from rec(a.bloecke)

    def ids_vergeben(self) -> "Dokument":
        """Vergibt fehlende IDs (a1, a2 … für Abschnitte, b1, b2 … für Blöcke); vorhandene bleiben."""
        used = {a.id for a in self.abschnitte if a.id} | {b.id for b in self.alle_bloecke() if b.id}
        n = 0
        for a in self.abschnitte:
            if not a.id:
                n += 1
                while f"a{n}" in used:
                    n += 1
                a.id = f"a{n}"
                used.add(a.id)
        n = 0
        for b in self.alle_bloecke():
            if not b.id:
                n += 1
                while f"b{n}" in used:
                    n += 1
                b.id = f"b{n}"
                used.add(b.id)
        return self

    # ------------------------------------------------------------------ JSON
    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict) -> "Dokument":
        m = dict(d.get("metadaten") or {})
        m["autoren"] = [_mk(Autor, a) for a in m.get("autoren", [])]
        return cls(metadaten=_mk(Metadaten, m),
                   abschnitte=[_abschnitt(a) for a in d.get("abschnitte", [])],
                   literatur=d.get("literatur", ""), version=d.get("version", 1))

    def speichern(self, pfad: Path) -> None:
        Path(pfad).write_text(json.dumps(self.to_dict(), ensure_ascii=False, indent=1), "utf-8")

    @classmethod
    def laden(cls, pfad: Path) -> "Dokument":
        return cls.from_dict(json.loads(Path(pfad).read_text("utf-8")))


@dataclass
class Layout:
    """Aussehen: welche Vorlage (und Variante) mit welchen Optionen. Getrennt vom Inhalt gespeichert."""
    vorlage: str
    variante: Optional[str] = None
    optionen: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict) -> "Layout":
        return _mk(cls, d)


def _mk(cls, d: dict):
    names = {f.name for f in fields(cls)}
    return cls(**{k: v for k, v in d.items() if k in names})


def _block(d: dict) -> Block:
    d = dict(d)
    d["kinder"] = [_block(k) for k in d.get("kinder", [])]
    return _mk(Block, d)


def _abschnitt(d: dict) -> Abschnitt:
    d = dict(d)
    d["bloecke"] = [_block(b) for b in d.get("bloecke", [])]
    return _mk(Abschnitt, d)
