"""Gemeinsame Datentypen aller Module von Notiz2Paper (PC-Server).

Koordinaten: Alle Bounding-Boxen sind ``(x0, y0, x1, y1)`` in Pixeln, x1/y1 exklusiv.
Wenn nicht anders angegeben, beziehen sie sich auf das *entzerrte* Seitenbild
(``PreparedPage.rectified``).

Nutzer-sichtbare Texte (Warnungen, Gründe) sind deutsch.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Literal, Optional

import numpy as np

BBox = tuple[int, int, int, int]

PaperKind = Literal["kariert", "liniert", "blanko", "unbekannt"]
PaperFormat = Literal["A4", "A5", "unbekannt"]
Confidence = Literal["gruen", "gelb", "rot"]

# Arten von Elementen, die die Layout-Analyse unterscheidet.
ItemKind = Literal[
    "text",            # Fließtext (deutsch/englisch), darf Inline-Mathe $...$ enthalten
    "formel",          # eine abgesetzte Formelzeile
    "nebenrechnung",   # Nebenrechnung (z. B. am Rand oder klein daneben)
    "randnotiz",       # Randnotiz / Kommentar
    "skizze",          # Zeichnung -> wird als Bildausschnitt übernommen
    "durchgestrichen", # durchgestrichener Inhalt -> wird ignoriert
    "pfeil",           # Pfeil / Verweis-Markierung ohne eigenen Inhalt
    "einfuegung",      # Einschub ("hier einfügen") -> Ziel wird im Layout angegeben
    "leer",            # nichts Relevantes (Raster-Artefakt, Fleck)
]


@dataclass
class QualityReport:
    """Bildqualität eines Fotos (vor der Erkennung)."""

    sharpness: float               # normierte Laplace-Varianz, höher = schärfer
    brightness: float              # mittlere Helligkeit des Papiers 0..255
    contrast: float                # Tinte/Papier-Kontrast 0..1
    px_per_mm: Optional[float]     # geschätzte Auflösung (aus Blattgröße/Raster)
    warnings: list[str] = field(default_factory=list)  # deutsch, für die App

    @property
    def ok(self) -> bool:
        return not self.warnings


@dataclass
class PaperInfo:
    kind: PaperKind = "unbekannt"
    fmt: PaperFormat = "unbekannt"
    grid_spacing_px: Optional[float] = None   # Karo- bzw. Linienabstand im entzerrten Bild
    has_margin_line: bool = False             # (rote) Randlinie gefunden
    has_punch_holes: bool = False             # Lochrand / Lochung gefunden
    left_cut_px: int = 0                      # Spalten links davon gehören zum Lochrand


@dataclass
class PreparedPage:
    """Ergebnis der Bildvorbereitung für ein Foto."""

    original: np.ndarray            # BGR uint8, EXIF-Drehung bereits angewendet
    rectified: np.ndarray           # BGR uint8, Blatt entzerrt (== original, falls kein Blatt gefunden)
    homography: Optional[np.ndarray]  # 3x3, bildet original -> rectified ab (None = Identität)
    page_found: bool
    enhanced: np.ndarray            # Graustufen uint8, Beleuchtung ausgeglichen, Kontrast verstärkt
    clean: np.ndarray               # Graustufen uint8, Raster/Linien/Lochrand entfernt, Hintergrund weiß
    ink: np.ndarray                 # uint8-Maske 0/255 (255 = Tinte), aus ``clean``
    paper: PaperInfo
    quality: QualityReport
    rotation_deg: float = 0.0       # zusätzlich angewendete Drehung (Schräglage), Grad
    source_path: Optional[str] = None


@dataclass
class Region:
    """Ein Bereich der Seite (meist eine Text- oder Formelzeile)."""

    id: int
    bbox: BBox
    kind_hint: str = "zeile"        # 'zeile' | 'skizze' | 'rand'
    x_height: float = 0.0           # geschätzte Schrifthöhe (px) – für Zoom-Stufen

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class UncertainSpan:
    start: int                      # Zeichenposition in ``Item.latex``
    end: int
    alternatives: list[str]         # Lesarten der anderen Durchläufe


@dataclass
class Item:
    """Ein erkanntes Element einer Seite (Ergebnis der Pipeline)."""

    id: str                         # z. B. "s1-z03"
    page: int
    kind: ItemKind
    latex: str                      # Ergebnis (bei Text: Text mit $...$)
    bbox: BBox                      # im entzerrten Bild
    confidence: Confidence = "rot"
    reasons: list[str] = field(default_factory=list)      # warum gelb/rot (deutsch)
    alternatives: list[str] = field(default_factory=list)  # komplette Alternativ-Lesarten
    uncertain_spans: list[UncertainSpan] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)     # Mathe-Plausibilität (nur Hinweise)
    boxed: bool = False             # eingerahmtes Ergebnis
    group: Optional[str] = None     # mehrzeiliger Formelblock (align) -> gleiche Gruppen-ID
    insert_after: Optional[str] = None  # Einschub: nach welchem Item einfügen
    region_ids: list[int] = field(default_factory=list)
    passes: dict[str, str] = field(default_factory=dict)  # Rohergebnisse je Durchlauf
    crop_path: Optional[str] = None  # Bildausschnitt (für Skizzen/Prüfansicht)

    def to_dict(self) -> dict:
        return asdict(self)
