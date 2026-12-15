"""Projekte auf dem PC (``~/Notiz2Paper/projekte/<id>/``).

Ein Projekt besteht aus

* ``projekt.json``: Metadaten, Layout (Vorlage), Abschnitte mit **Einträgen** und Literatur.
  Ein Eintrag ist entweder ein Foto (mit den daraus erkannten Blöcken) oder selbst getippter
  bzw. diktierter Text. Die Reihenfolge der Einträge ist die Reihenfolge im Dokument.
* ``fotos/``: die Originalfotos, so wie sie vom Handy kamen,
* ``erkennung/<foto>.json``: alle erkannten Zeilen mit Ampel, Lesarten und Gründen (Prüfansicht),
* ``ausschnitte/``: Bildausschnitte für Prüfansicht und Skizzen,
* ``versionen/``: jede gespeicherte Fassung (Versionsverlauf mit Unterschieden),
* ``latex/``: das zuletzt gesetzte LaTeX-Projekt mit PDF.

Aus Abschnitten und Einträgen entsteht bei Bedarf ein :class:`Dokument`; leere Abschnitte fallen weg.
"""
from __future__ import annotations

import copy
import datetime as dt
import json
import os
import re
import secrets
import shutil
import threading
import time
from pathlib import Path
from typing import Any, Callable, Optional, TypeVar

from ..dokument.modell import ABSCHNITTSARTEN, BLOCKARTEN, Block, Dokument, Layout, Metadaten, _block

FORMAT = 1
ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]{2,40}$")
STANDARD_ABSCHNITTE = ["einleitung", "setup", "rechnung", "ergebnisse", "diskussion", "anhang"]
ZUSAMMENFASSEN_S = 120          # Bearbeitungen innerhalb von 2 Minuten bilden eine Version
T = TypeVar("T")


class NichtGefunden(KeyError):
    pass


class Konflikt(ValueError):
    pass


def _jetzt() -> float:
    return time.time()


def _atomar(pfad: Path, daten: Any) -> None:
    pfad.parent.mkdir(parents=True, exist_ok=True)
    tmp = pfad.with_suffix(pfad.suffix + ".tmp")
    tmp.write_text(json.dumps(daten, ensure_ascii=False, indent=1), "utf-8")
    os.replace(tmp, pfad)


def neue_id(p: dict, art: str) -> str:
    """Fortlaufende IDs je Art: a (Abschnitt), e (Eintrag), b (Block), f (Foto)."""
    z = p.setdefault("zaehler", {})
    z[art] = int(z.get(art, 0)) + 1
    return f"{art}{z[art]}"


def block_pruefen(d: dict) -> dict:
    """Prüft einen Block (als dict) über das Datenmodell und gibt ihn normalisiert zurück."""
    if not isinstance(d, dict) or d.get("art") not in BLOCKARTEN:
        raise ValueError(f"Unbekannte Blockart: {d.get('art') if isinstance(d, dict) else d!r}")
    b = _block(d)
    out = b.__dict__.copy()
    out["kinder"] = [block_pruefen(k.__dict__ if isinstance(k, Block) else k) for k in d.get("kinder", [])]
    return out


def ids_vergeben(p: dict, bloecke: list[dict]) -> None:
    vorhanden = {b["id"] for b in alle_bloecke(p)}
    for b in bloecke:
        if not b.get("id") or b["id"] in vorhanden:
            b["id"] = neue_id(p, "b")
        vorhanden.add(b["id"])
        ids_vergeben(p, b.get("kinder", []))


def alle_bloecke(p: dict):
    def rec(bs):
        for b in bs:
            yield b
            yield from rec(b.get("kinder", []))
    for a in p.get("abschnitte", []):
        for e in a.get("eintraege", []):
            yield from rec(e.get("bloecke", []))


def finde_block(p: dict, bid: str) -> tuple[dict, dict, dict]:
    """(Abschnitt, Eintrag, Block) zu einer Block-ID."""
    def rec(bs):
        for b in bs:
            if b.get("id") == bid:
                return b
            k = rec(b.get("kinder", []))
            if k is not None:
                return k
        return None
    for a in p.get("abschnitte", []):
        for e in a.get("eintraege", []):
            b = rec(e.get("bloecke", []))
            if b is not None:
                return a, e, b
    raise NichtGefunden(f"Block {bid} nicht gefunden")


def finde_eintrag(p: dict, eid: str) -> tuple[dict, dict]:
    for a in p.get("abschnitte", []):
        for e in a.get("eintraege", []):
            if e.get("id") == eid:
                return a, e
    raise NichtGefunden(f"Eintrag {eid} nicht gefunden")


def finde_abschnitt(p: dict, aid: str) -> dict:
    for a in p.get("abschnitte", []):
        if a.get("id") == aid:
            return a
    raise NichtGefunden(f"Abschnitt {aid} nicht gefunden")


def zu_dokument(p: dict) -> Dokument:
    """Projekt -> Dokument für die Vorlage (leere Abschnitte fallen weg)."""
    abschnitte = []
    for a in p.get("abschnitte", []):
        bloecke = [copy.deepcopy(b) for e in a.get("eintraege", []) for b in e.get("bloecke", [])]
        if bloecke:
            abschnitte.append({"titel": a.get("titel", ""), "art": a.get("art", "frei"), "label": a.get("label"),
                               "id": a["id"], "bloecke": bloecke})
    return Dokument.from_dict({"metadaten": p.get("metadaten") or {}, "abschnitte": abschnitte,
                               "literatur": p.get("literatur", ""), "version": p.get("version", 1)})


def text_fassung(p: dict) -> list[str]:
    """Zeilen für den Versionsvergleich: je Block eine lesbare Zeile."""
    out = []
    m = p.get("metadaten") or {}
    if m.get("titel"):
        out.append(f"Titel: {m['titel']}")
    lay = p.get("layout") or {}
    out.append(f"Vorlage: {lay.get('vorlage')} {lay.get('variante') or ''}".rstrip())
    for a in p.get("abschnitte", []):
        out.append(f"## {a.get('titel') or a.get('art')}")
        for e in a.get("eintraege", []):
            for b in e.get("bloecke", []):
                inhalt = b.get("inhalt") or " \\\\ ".join(b.get("zeilen") or []) or b.get("pfad") or ""
                out.append(f"[{b.get('id')}|{b.get('art')}] {inhalt}")
    return out


class Speicher:
    def __init__(self, home: Path) -> None:
        self.home = Path(home)
        self.ordner = self.home / "projekte"
        self.ordner.mkdir(parents=True, exist_ok=True)
        self._locks: dict[str, threading.RLock] = {}
        self._glock = threading.Lock()

    # ------------------------------------------------------------------ Grundlagen
    def lock(self, pid: str) -> threading.RLock:
        with self._glock:
            return self._locks.setdefault(pid, threading.RLock())

    def pfad(self, pid: str) -> Path:
        if not ID_RE.match(pid or ""):
            raise NichtGefunden(f"Ungültige Projekt-ID {pid!r}")
        d = self.ordner / pid
        if not (d / "projekt.json").is_file():
            raise NichtGefunden(f"Projekt {pid} nicht gefunden")
        return d

    def liste(self) -> list[dict]:
        out = []
        for d in self.ordner.iterdir():
            f = d / "projekt.json"
            if not f.is_file():
                continue
            try:
                p = json.loads(f.read_text("utf-8"))
            except (OSError, ValueError):
                continue
            fotos = sum(1 for a in p.get("abschnitte", []) for e in a.get("eintraege", []) if e.get("typ") == "foto")
            out.append({"id": p["id"], "titel": (p.get("metadaten") or {}).get("titel") or "Ohne Titel",
                        "vorlage": (p.get("layout") or {}).get("vorlage"),
                        "variante": (p.get("layout") or {}).get("variante"),
                        "erstellt": p.get("erstellt"), "geaendert": p.get("geaendert"), "fotos": fotos,
                        "version": p.get("version", 1), "probe": bool(p.get("probe"))})
        out.sort(key=lambda x: x.get("geaendert") or 0, reverse=True)
        return out

    def laden(self, pid: str) -> dict:
        with self.lock(pid):
            return json.loads((self.pfad(pid) / "projekt.json").read_text("utf-8"))

    def anlegen(self, *, layout: dict, metadaten: Optional[dict] = None, abschnitte: Optional[list] = None,
                probe: bool = False) -> dict:
        Layout.from_dict(layout)                                   # Felder prüfen
        meta = Metadaten.__dataclass_fields__
        md = {k: v for k, v in (metadaten or {}).items() if k in meta}
        pid = dt.datetime.now().strftime("%Y%m%d") + "-" + secrets.token_hex(3)
        p: dict = {"format": FORMAT, "id": pid, "erstellt": _jetzt(), "geaendert": _jetzt(), "version": 0,
                   "metadaten": md, "layout": layout, "abschnitte": [], "literatur": "", "glossar": [],
                   "fotos": {}, "zaehler": {}, "probe": probe}
        for a in (abschnitte if abschnitte is not None else [{"art": x} for x in STANDARD_ABSCHNITTE]):
            art = a.get("art", "frei")
            if art not in ABSCHNITTSARTEN:
                raise ValueError(f"Unbekannte Abschnittsart: {art!r}")
            p["abschnitte"].append({"id": neue_id(p, "a"), "titel": a.get("titel", ""), "art": art,
                                    "label": None, "eintraege": []})
        d = self.ordner / pid
        for sub in ("fotos", "erkennung", "ausschnitte", "versionen"):
            (d / sub).mkdir(parents=True, exist_ok=True)
        self._sichern(p, "Projekt angelegt", d)
        return p

    def loeschen(self, pid: str) -> None:
        with self.lock(pid):
            shutil.rmtree(self.pfad(pid))

    # ------------------------------------------------------------------ Speichern mit Versionen
    def _sichern(self, p: dict, grund: str, d: Optional[Path] = None) -> int:
        d = d or self.pfad(p["id"])
        vdir = d / "versionen"
        vdir.mkdir(exist_ok=True)
        index_p = vdir / "index.json"
        try:
            index = json.loads(index_p.read_text("utf-8"))
        except (OSError, ValueError):
            index = []
        jetzt = _jetzt()
        letzte = index[-1] if index else None
        if (letzte and grund == "Bearbeitung" and letzte["grund"] == "Bearbeitung"
                and jetzt - letzte.get("beginn", letzte["zeit"]) < ZUSAMMENFASSEN_S):
            nr = letzte["nr"]
            letzte["zeit"] = jetzt
        else:
            nr = (letzte["nr"] + 1) if letzte else 1
            index.append({"nr": nr, "zeit": jetzt, "beginn": jetzt, "grund": grund})
        p["version"] = nr
        p["geaendert"] = jetzt
        _atomar(vdir / f"{nr:06d}.json", p)
        _atomar(index_p, index)
        _atomar(d / "projekt.json", p)
        return nr

    def aendern(self, pid: str, fn: Callable[[dict], T], grund: str = "Bearbeitung",
                basis: Optional[int] = None) -> tuple[T, dict]:
        """Lädt das Projekt, wendet ``fn`` an und speichert eine Version. ``basis``: erwartete Version
        (Schutz vor Überschreiben, wenn zwei Geräte gleichzeitig ändern)."""
        with self.lock(pid):
            p = self.laden(pid)
            if basis is not None and int(basis) != int(p.get("version", 0)):
                raise Konflikt(f"Das Projekt wurde inzwischen geändert (Version {p.get('version')}).")
            res = fn(p)
            self._sichern(p, grund)
            return res, p

    def versionen(self, pid: str) -> list[dict]:
        d = self.pfad(pid)
        try:
            index = json.loads((d / "versionen" / "index.json").read_text("utf-8"))
        except (OSError, ValueError):
            index = []
        return [{"nr": v["nr"], "zeit": v["zeit"], "grund": v["grund"]} for v in reversed(index)]

    def version(self, pid: str, nr: int) -> dict:
        f = self.pfad(pid) / "versionen" / f"{int(nr):06d}.json"
        if not f.is_file():
            raise NichtGefunden(f"Version {nr} nicht gefunden")
        return json.loads(f.read_text("utf-8"))

    def wiederherstellen(self, pid: str, nr: int) -> dict:
        alt = self.version(pid, nr)

        def fn(p: dict) -> None:
            for k in ("metadaten", "layout", "abschnitte", "literatur", "glossar", "zaehler"):
                if k in alt:
                    p[k] = alt[k]
            # Fotos bleiben erhalten (Dateien werden nie gelöscht, solange eine Version sie braucht)
            p["fotos"] = {**alt.get("fotos", {}), **p.get("fotos", {})}
        return self.aendern(pid, fn, f"Version {nr} wiederhergestellt")[1]

    # ------------------------------------------------------------------ Fotos
    def foto_speichern(self, pid: str, daten: bytes, endung: str = ".jpg") -> tuple[str, Path]:
        """Speichert die Bilddatei und reserviert eine Foto-ID (Eintrag legt der Aufrufer an)."""
        endung = endung.lower() if endung.lower() in (".jpg", ".jpeg", ".png", ".webp", ".heic") else ".jpg"
        with self.lock(pid):
            p = self.laden(pid)
            fid = neue_id(p, "f")
            datei = self.pfad(pid) / "fotos" / f"{fid}{endung}"
            datei.write_bytes(daten)
            _atomar(self.pfad(pid) / "projekt.json", p)            # Zähler sichern, ohne neue Version
        return fid, datei
