"""Vorlagen-Katalog: eingebaute Vorlagen (``daten/<id>/vorlage.json`` + ``main.tex.j2``) und eigene.

Ein Manifest beschreibt alles, was App und Assistent über eine Vorlage wissen müssen: Name,
Kategorie, Satzart (artikel/folien/poster), benötigte Klassen, Optionen mit erlaubten Werten,
Varianten für die Galerie, Pflicht- und Zusatzfelder für den Assistenten und Längengrenzen.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional

from ..orte import home

DATEN = Path(__file__).resolve().parent / "daten"
GEMEINSAM = DATEN / "_gemeinsam"

KATEGORIEN = {"journal": "Fachzeitschriften", "schule": "Schule und Lernen", "praesentation": "Präsentieren",
              "eigen": "Eigene Vorlagen"}


def eigene_ordner() -> Path:
    return home() / "vorlagen"


@dataclass
class Vorlage:
    id: str
    ordner: Path
    manifest: dict
    eigene: bool = False

    @property
    def name(self) -> str:
        return self.manifest.get("name", self.id)

    @property
    def kategorie(self) -> str:
        return self.manifest.get("kategorie", "eigen" if self.eigene else "journal")

    @property
    def beschreibung(self) -> str:
        return self.manifest.get("beschreibung", "")

    @property
    def engine(self) -> str:
        return self.manifest.get("engine", "pdflatex")

    @property
    def stil(self) -> str:
        return self.manifest.get("stil", "artikel")

    @property
    def beispiel(self) -> str:
        return self.manifest.get("beispiel", "artikel")

    def optionen(self) -> dict[str, dict]:
        return self.manifest.get("optionen", {})

    def varianten(self) -> list[dict]:
        return self.manifest.get("varianten") or [{"id": "standard", "name": self.name, "optionen": {}}]

    def variante(self, vid: Optional[str]) -> dict:
        for v in self.varianten():
            if v["id"] == vid:
                return v
        raise KeyError(f"Variante {vid!r} gibt es bei der Vorlage {self.id!r} nicht")

    def aufloesen(self, optionen: Optional[dict] = None, variante: Optional[str] = None) -> dict[str, Any]:
        """Standardwerte, dann Variante, dann eigene Optionen; unbekannte oder unerlaubte Werte -> Fehler."""
        spec = self.optionen()
        res = {k: s.get("standard") for k, s in spec.items()}
        if variante:
            res.update(self.variante(variante).get("optionen", {}))
        for k, v in (optionen or {}).items():
            if k not in spec:
                raise ValueError(f"Die Vorlage {self.name} hat keine Option {k!r}")
            if "werte" in spec[k] and v not in spec[k]["werte"]:
                raise ValueError(f"{k}={v!r} ist bei {self.name} nicht erlaubt (erlaubt: {spec[k]['werte']})")
            res[k] = v
        return res

    def felder(self) -> dict[str, list[str]]:
        f = self.manifest.get("felder", {})
        return {"pflicht": list(f.get("pflicht", [])), "optional": list(f.get("optional", []))}

    def limits(self, optionen: dict) -> dict:
        """Längengrenzen; ``{"_nach": "journal", "prl": {...}}`` wählt nach einer Option aus."""
        lim = dict(self.manifest.get("limits", {}))
        nach = lim.pop("_nach", None)
        if not nach:
            return lim
        namen = [nach] if isinstance(nach, str) else list(nach)
        werte = [str(optionen.get(n)) for n in namen]
        for k in range(len(werte), 0, -1):       # genauester Schlüssel zuerst: "prd/letter", dann "prd"
            key = "/".join(werte[:k])
            if key in lim:
                return dict(lim[key])
        return {}

    def klassen(self) -> list[str]:
        return list(self.manifest.get("klassen", []))

    def info(self) -> dict:
        return {"id": self.id, "name": self.name, "kategorie": self.kategorie, "beschreibung": self.beschreibung,
                "optionen": self.optionen(), "varianten": self.varianten(), "felder": self.felder(),
                "klassen": self.klassen(), "eigene": self.eigene}


def _lade(ordner: Path, eigene: bool) -> Optional[Vorlage]:
    m = ordner / "vorlage.json"
    if not m.is_file() or not (ordner / "main.tex.j2").is_file():
        return None
    manifest = json.loads(m.read_text("utf-8"))
    return Vorlage(manifest.get("id", ordner.name), ordner, manifest, eigene)


def alle_vorlagen(mit_eigenen: bool = True) -> list[Vorlage]:
    out = []
    for d in sorted(DATEN.iterdir()):
        if d.is_dir() and not d.name.startswith("_"):
            v = _lade(d, False)
            if v:
                out.append(v)
    if mit_eigenen and eigene_ordner().is_dir():
        for d in sorted(eigene_ordner().iterdir()):
            if d.is_dir():
                v = _lade(d, True)
                if v:
                    out.append(v)
    reihenfolge = list(KATEGORIEN)
    out.sort(key=lambda v: (reihenfolge.index(v.kategorie) if v.kategorie in reihenfolge else 99,
                            v.manifest.get("rang", 50), v.name))
    return out


def vorlage(vid: str) -> Vorlage:
    for v in alle_vorlagen():
        if v.id == vid:
            return v
    raise KeyError(f"Unbekannte Vorlage: {vid!r}")


def galerie(vorschau_ordner: Optional[Path] = None) -> list[dict]:
    """Eine Kachel pro Variante (für die Galerie der App)."""
    out = []
    for v in alle_vorlagen():
        for var in v.varianten():
            kid = f"{v.id}/{var['id']}"
            bild = None
            if vorschau_ordner:
                p = Path(vorschau_ordner) / v.id / f"{var['id']}_klein.png"
                bild = str(p) if p.exists() else None
            out.append({"id": kid, "vorlage": v.id, "variante": var["id"], "name": var.get("name", v.name),
                        "kategorie": v.kategorie, "kategorie_name": KATEGORIEN.get(v.kategorie, v.kategorie),
                        "beschreibung": var.get("beschreibung", v.beschreibung), "vorschau": bild})
    return out
