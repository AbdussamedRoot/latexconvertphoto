"""Inhalt + Layout -> LaTeX-Projektordner (main.tex, literatur.bib, bilder/, Klassen der Vorlage).

Vorlagen sind Jinja2-Dateien mit LaTeX-freundlichen Begrenzern:
``((* if … *))`` für Anweisungen, ``((( wert )))`` für Ausgaben, ``((= Kommentar =))``.
"""
from __future__ import annotations

import re
import shutil
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

import jinja2

from ..dokument import TEXTE, Dokument, Koerper, Layout, tex_text
from .katalog import GEMEINSAM, Vorlage, vorlage as _vorlage

FARBEN = {  # Hauptfarbe, Akzent, heller Hintergrund
    "blau": ("1F4E79", "2E75B6", "E8F1FA"),
    "gruen": ("2E6B30", "4E9A4F", "E9F4E4"),
    "rot": ("7B1E3A", "C0504D", "FBEAEA"),
    "lila": ("4B2C6F", "7E57C2", "F0EBF8"),
    "petrol": ("0B5563", "1E8C93", "E3F4F4"),
    "grau": ("333333", "666666", "F0F0F0"),
}


@dataclass
class Projekt:
    ordner: Path
    hauptdatei: str
    engine: str
    vorlage: Vorlage
    optionen: dict
    warnungen: list[str] = field(default_factory=list)

    @property
    def tex(self) -> Path:
        return self.ordner / self.hauptdatei


def _env(v: Vorlage) -> jinja2.Environment:
    env = jinja2.Environment(
        loader=jinja2.FileSystemLoader([str(v.ordner), str(GEMEINSAM)]),
        block_start_string="((*", block_end_string="*))",
        variable_start_string="(((", variable_end_string=")))",
        comment_start_string="((=", comment_end_string="=))",
        trim_blocks=True, lstrip_blocks=True, autoescape=False, keep_trailing_newline=True,
        undefined=jinja2.StrictUndefined)
    env.filters["tex"] = tex_text
    return env


_NAME_WEG = re.compile(r"[^A-Za-z0-9_-]+")


class _Bilder:
    def __init__(self, ziel: Path, basis: Optional[Path]) -> None:
        self.ziel, self.basis = ziel, basis
        self.namen: dict[str, str] = {}
        self.warnungen: list[str] = []

    def __call__(self, pfad: str) -> str:
        if pfad in self.namen:
            return self.namen[pfad]
        src = Path(pfad)
        if not src.is_absolute() and self.basis:
            src = self.basis / src
        stamm = _NAME_WEG.sub("-", src.stem).strip("-") or "bild"
        name = f"{stamm}{src.suffix.lower()}"
        n = 2
        while f"bilder/{name}" in self.namen.values():
            name = f"{stamm}-{n}{src.suffix.lower()}"
            n += 1
        rel = f"bilder/{name}"
        (self.ziel / "bilder").mkdir(exist_ok=True)
        if src.is_file():
            shutil.copyfile(src, self.ziel / rel)
        else:
            self.warnungen.append(f"Bild fehlt: {pfad}")
        self.namen[pfad] = rel
        return rel


def rendern(dok: Dokument, layout: Layout, ziel: Path, *, bildbasis: Optional[Path] = None,
            vorlage: Optional[Vorlage] = None, klassenordner: Optional[Path] = None) -> Projekt:
    """Schreibt das LaTeX-Projekt nach ``ziel`` und gibt die Projektdaten zurück."""
    v = vorlage or _vorlage(layout.vorlage)
    opt = v.aufloesen(layout.optionen, layout.variante)
    sprache = opt.get("sprache") or dok.metadaten.sprache or "de"
    ziel = Path(ziel)
    ziel.mkdir(parents=True, exist_ok=True)
    dok.ids_vergeben()
    bilder = _Bilder(ziel, bildbasis)
    k = Koerper(sprache, v.stil, bildpfad=bilder, nummerieren=bool(opt.get("nummerieren", True)),
                ohne_kasten=("loesung",) if opt.get("loesungen") is False else (),
                bilder_fest=bool(v.manifest.get("bilder_fest", False)))
    anhang = ""
    if v.stil == "folien":
        koerper = k.folien(dok.abschnitte)
    elif v.stil == "poster":
        koerper = k.poster(dok.abschnitte, spalten=int(opt.get("spalten", 2)))
    else:
        koerper, anhang = k.artikel(dok.abschnitte)
    literatur = dok.literatur.strip()
    if literatur:
        (ziel / "literatur.bib").write_text(literatur + "\n", "utf-8")
    # Dateien, die zur Vorlage gehören (z. B. eigene .cls/.sty), und nachgeladene Verlagsklassen
    for name in v.manifest.get("dateien", []):
        src = v.ordner / name
        if src.is_file():
            shutil.copyfile(src, ziel / src.name)
    if klassenordner is None:
        from .klassen import klassen_ordner
        klassenordner = klassen_ordner()
    if Path(klassenordner).is_dir():
        for kname in v.klassen():
            d = Path(klassenordner) / kname
            if d.is_dir():
                for f in d.iterdir():
                    if f.is_file() and f.suffix in (".cls", ".sty", ".bst", ".clo", ".bbx", ".cbx", ".tex", ".eps",
                                                    ".pdf", ".png"):
                        shutil.copyfile(f, ziel / f.name)
    farben = FARBEN.get(str(opt.get("farben", "blau")), FARBEN["blau"])
    ctx = dict(dok=dok, m=dok.metadaten, opt=opt, sprache=sprache, t=TEXTE[sprache], koerper=koerper,
               anhang=anhang, literatur=bool(literatur), manifest=v.manifest, farben=farben,
               babel="ngerman" if sprache == "de" else "english")
    tex = _env(v).get_template("main.tex.j2").render(**ctx)
    (ziel / "main.tex").write_text(tex, "utf-8")
    return Projekt(ziel, "main.tex", v.engine, v, opt, warnungen=k.warnungen + bilder.warnungen)
