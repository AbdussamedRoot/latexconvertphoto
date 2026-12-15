"""Erkennung der Fotos eines Projekts (läuft als Hintergrund-Auftrag).

Ablauf: Fotos in Dokument-Reihenfolge an die Pipeline geben (Nahaufnahmen gehören zu ihrem
Hauptfoto; Formeln über zwei Seiten werden zusammengeführt) → Ergebnis je Foto speichern
(``erkennung/<foto>.json``, für die Prüfansicht) → Blöcke in den Foto-Eintrag schreiben.
Es wird nichts erfunden: die Blöcke enthalten genau das, was die Pipeline gelesen hat.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Callable, Optional

from ..dokument.aus_erkennung import bloecke_aus_items
from ..profile.calibration import make_sample_image
from ..profile.corrections import CorrectionStore
from ..profile.glossary import Glossary
from ..recognize.backend import Backend, CallStats, VisionJob
from ..recognize.pipeline import PageInput, Pipeline, PipelineConfig
from .auftraege import Auftrag
from .speicher import Speicher, block_pruefen, ids_vergeben


class _Zaehler(Backend):
    """Leitet Aufträge weiter und meldet den Fortschritt an die App."""

    def __init__(self, inner: Backend, auftrag: Auftrag, erwartet: int) -> None:
        self.inner, self.auftrag, self.erwartet, self.fertig = inner, auftrag, max(1, erwartet), 0

    @property
    def stats(self) -> CallStats:  # type: ignore[override]
        return self.inner.stats

    def run_many(self, jobs: list[VisionJob]) -> list[Optional[dict]]:
        arten = {"layout": "Seitenaufbau wird erkannt", "transkription": "Zeilen werden gelesen",
                 "pruefung": "Ergebnis wird gegengeprüft", "ganzseite": "Seite wird gelesen"}
        if jobs:
            self.auftrag.schritt = arten.get(jobs[0].kind, "Erkennung läuft")
        res = self.inner.run_many(jobs)
        self.fertig += len(jobs)
        self.erwartet = max(self.erwartet, self.fertig + 1)
        self.auftrag.fortschritt = max(self.auftrag.fortschritt, min(0.95, 0.1 + 0.85 * self.fertig / self.erwartet))
        return res


def profil_einstellungen(home: Path, projekt: dict) -> dict:
    """Glossar (Profil + Projekt), gelernte Verwechslungen und Schriftprobe für die Pipeline."""
    profil = Path(home) / "profil"
    gl = Glossary.load(profil / "glossar.json")
    for e in projekt.get("glossar") or []:
        if e.get("latex"):
            gl.add(e["latex"], e.get("beschreibung", ""))
    hints = CorrectionStore(profil).hints() if profil.exists() else []
    probe = None
    if (profil / "glyphs" / "manifest.json").exists():
        try:
            probe = make_sample_image(profil)
        except Exception:                              # Schriftprobe ist nur eine Hilfe
            probe = None
    return {"glossary": gl.for_prompt(30), "confusion_hints": hints, "sample_image": probe}


def foto_reihenfolge(p: dict) -> list[str]:
    return [e["foto"] for a in p["abschnitte"] for e in a["eintraege"] if e.get("typ") == "foto"]


def erkennen(speicher: Speicher, home: Path, pid: str, fotos: Optional[list[str]], auftrag: Auftrag,
             backend_fabrik: Callable[[], Backend], *, modell: str = "opus") -> dict:
    p = speicher.laden(pid)
    d = speicher.pfad(pid)
    reihenfolge = foto_reihenfolge(p)
    if fotos:
        unbekannt = [f for f in fotos if f not in reihenfolge]
        if unbekannt:
            raise ValueError(f"Unbekannte Fotos: {', '.join(unbekannt)}")
        ziel = [f for f in reihenfolge if f in set(fotos)]
    else:
        status = {e["foto"]: e.get("status") for a in p["abschnitte"] for e in a["eintraege"]
                  if e.get("typ") == "foto"}
        ziel = [f for f in reihenfolge if status.get(f) != "erkannt"]
    if not ziel:
        return {"fotos": [], "bloecke": 0, "hinweis": "Keine neuen Fotos zu erkennen."}

    from ..vision import load_image
    seiten: list[PageInput] = []
    nr_zu_foto: dict[int, str] = {}
    for fid in ziel:
        info = p["fotos"][fid]
        nr = int(fid[1:])
        nah = [load_image(d / p["fotos"][n]["datei"]) for n in info.get("nahaufnahmen", []) if n in p["fotos"]]
        seiten.append(PageInput(page_no=nr, path=d / info["datei"], closeups=nah, label=f"Foto {nr}"))
        nr_zu_foto[nr] = fid
    auftrag.melden(f"{len(seiten)} Foto(s) werden erkannt …", 0.05, "Fotos werden vorbereitet")

    cfg = PipelineConfig(model=modell, work_dir=d / "ausschnitte", **profil_einstellungen(home, p))
    erwartet = len(seiten) * (1 + 3 + 2)                  # Layout, 3 Durchläufe, Prüfung (grob)
    backend = _Zaehler(backend_fabrik(), auftrag, erwartet)
    ergebnisse = Pipeline(cfg, backend, log=lambda m: auftrag.melden(m)).run(seiten)

    neue: dict[str, list[dict]] = {}
    zusammenfassung = []
    for r in ergebnisse:
        fid = nr_zu_foto.get(r.page_no)
        if fid is None:
            continue
        for it in r.items:                                 # Pfade relativ zum Projekt speichern
            if it.crop_path:
                try:
                    it.crop_path = os.path.relpath(it.crop_path, d).replace(os.sep, "/")
                except ValueError:
                    pass
        (d / "erkennung" / f"{fid}.json").write_text(json.dumps(
            {"foto": fid, "seite": r.page_no, "qualitaet": r.quality.__dict__ if r.quality else None,
             "papier": r.paper.__dict__ if r.paper else None, "fehlend": r.missing_areas,
             "weiter_auf_naechster_seite": r.continues_next_page,
             "items": [it.to_dict() for it in r.items]}, ensure_ascii=False, indent=1, default=str), "utf-8")
        bloecke = []
        for b in bloecke_aus_items(r.items):
            bd = block_pruefen(b.__dict__ | {"kinder": []})
            bd["quelle"] = dict(bd.get("quelle") or {}, foto=fid)
            if bd["art"] == "bild" and bd.get("pfad"):
                bd["unterschrift"] = bd.get("unterschrift") or ""
            bloecke.append(bd)
        neue[fid] = bloecke
        zaehlen = {f: sum(1 for it in r.items if it.confidence == f) for f in ("gruen", "gelb", "rot")}
        zusammenfassung.append({"foto": fid, "zeilen": len(r.items), **zaehlen,
                                "warnungen": r.quality.warnings if r.quality else []})

    def eintragen(pp: dict) -> int:
        n = 0
        for a in pp["abschnitte"]:
            for e in a["eintraege"]:
                if e.get("typ") == "foto" and e["foto"] in neue:
                    bl = neue[e["foto"]]
                    ids_vergeben(pp, bl)
                    e["bloecke"] = bl
                    e["status"] = "erkannt"
                    n += len(bl)
        return n
    n, _ = speicher.aendern(pid, eintragen, "Erkennung")
    auftrag.melden(f"Fertig: {n} Blöcke aus {len(neue)} Foto(s).", 1.0, "Fertig")
    return {"fotos": zusammenfassung, "bloecke": n}
