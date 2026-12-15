"""Die Server-API für die App (FastAPI).

Offen sind nur ``GET /api/hallo`` und ``POST /api/koppeln``; alles andere braucht das Geräte-Token
(``Authorization: Bearer …``). Die Verbindung läuft über TLS mit dem eigenen Zertifikat des PCs
(siehe :mod:`.sicherheit`). Fehlermeldungen sind deutsch und für die App bestimmt.
"""
from __future__ import annotations

import difflib
import hashlib
import io
import json
import os
import shutil
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Callable, Optional

import cv2
import numpy as np
from fastapi import APIRouter, Body, Depends, FastAPI, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse, Response

from .. import __version__
from ..dokument.modell import ABSCHNITTSARTEN, Layout, Metadaten
from ..profile import calibration
from ..profile import kalibrierung_frei as frei
from ..profile.corrections import CorrectionStore
from ..profile.glossary import Glossary
from . import literatur as lit
from . import synctex
from .auftraege import Auftraege
from .erkennung import erkennen
from .sicherheit import Geraete, Kopplung
from .speicher import (Konflikt, NichtGefunden, Speicher, block_pruefen, finde_abschnitt, finde_block,
                       finde_eintrag, ids_vergeben, neue_id, text_fassung, zu_dokument)

MAX_FOTO = 40 * 1024 * 1024
BLOCK_FELDER = ("art", "inhalt", "zeilen", "eingerahmt", "nummeriert", "label", "ergaenzung", "typ", "titel",
                "kinder", "pfad", "unterschrift", "breite")

# Felder des Assistenten: Anzeigename, Art, Hilfe (die Vorlagen sagen, welche Pflicht sind)
FELDER: dict[str, dict] = {
    "titel": {"name": "Titel", "art": "text"},
    "kurztitel": {"name": "Kurztitel (für die Kopfzeile)", "art": "text"},
    "untertitel": {"name": "Untertitel", "art": "text"},
    "autoren": {"name": "Autorinnen und Autoren", "art": "autoren",
                "hilfe": "Reihenfolge wie im Paper. Mit den Pfeilen verschieben."},
    "affiliationen": {"name": "Institutionen", "art": "liste",
                      "hilfe": "Ohne Institution: „Independent researcher“."},
    "abstract": {"name": "Abstract", "art": "mehrzeilig", "zaehler": True},
    "schluesselwoerter": {"name": "Schlüsselwörter", "art": "liste"},
    "danksagung": {"name": "Danksagung", "art": "mehrzeilig"},
    "foerderung": {"name": "Förderung", "art": "mehrzeilig"},
    "datenverfuegbarkeit": {"name": "Datenverfügbarkeit", "art": "mehrzeilig"},
    "ki_erklaerung": {"name": "Erklärung zur KI-Nutzung", "art": "mehrzeilig",
                      "vorschlag_de": "Die handschriftlichen Notizen wurden mit Notiz2Paper (Claude, Anthropic) "
                                      "nach LaTeX übertragen. Inhalt, Herleitungen und Ergebnisse stammen "
                                      "vollständig von mir; die Übertragung habe ich selbst geprüft.",
                      "vorschlag_en": "The handwritten notes were transcribed into LaTeX with Notiz2Paper "
                                      "(Claude, Anthropic). All content, derivations and results are the "
                                      "author's own; the transcription was checked by the author."},
    "schule": {"name": "Schule", "art": "text"},
    "fach": {"name": "Fach", "art": "text"},
    "kurs": {"name": "Kurs", "art": "text"},
    "lehrkraft": {"name": "Betreuende Lehrkraft", "art": "text"},
    "schuljahr": {"name": "Schuljahr", "art": "text"},
    "datum": {"name": "Datum (Abgabe)", "art": "datum"},
    "ort": {"name": "Ort", "art": "text"},
}
AUTORFELDER: dict[str, dict] = {
    "name": {"name": "Name", "art": "text"},
    "email": {"name": "E-Mail", "art": "email"},
    "orcid": {"name": "ORCID", "art": "text", "hilfe": "Format 0000-0002-1825-0097 (optional)"},
    "affiliationen": {"name": "Institution(en)", "art": "auswahl"},
    "korrespondierend": {"name": "Korrespondierende(r) Autor(in)", "art": "schalter"},
}
ABSCHNITT_NAMEN = {"einleitung": "Einleitung", "setup": "Setup", "rechnung": "Rechnung",
                   "ergebnisse": "Ergebnisse", "diskussion": "Diskussion", "anhang": "Anhang", "frei": "Abschnitt"}


def _pc_name() -> str:
    return (socket.gethostname() or "PC").split(".")[0][:40]


def _bild_antwort(img: np.ndarray, *, jpeg: bool = False, qualitaet: int = 88) -> Response:
    if jpeg:
        ok, buf = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, qualitaet])
        return Response(buf.tobytes(), media_type="image/jpeg")
    ok, buf = cv2.imencode(".png", img)
    return Response(buf.tobytes(), media_type="image/png")


def _innerhalb(basis: Path, rel: str) -> Path:
    p = (basis / rel).resolve()
    if not str(p).startswith(str(basis.resolve()) + os.sep) or not p.is_file():
        raise NichtGefunden("Datei nicht gefunden")
    return p


def _qualitaet_dict(seite) -> dict:
    q = seite.quality
    return {"ok": bool(q.ok), "warnungen": list(q.warnings), "schaerfe": round(float(q.sharpness), 2),
            "helligkeit": round(float(q.brightness), 1), "kontrast": round(float(q.contrast), 3),
            "px_pro_mm": round(float(q.px_per_mm), 2) if q.px_per_mm else None, "blatt_gefunden": bool(seite.page_found),
            "papier": seite.paper.kind, "format": seite.paper.fmt}


def _bild_lesen(daten: bytes) -> np.ndarray:
    from ..vision.io import load_image
    import tempfile
    with tempfile.NamedTemporaryFile(suffix=".jpg", delete=False) as f:
        f.write(daten)
        tmp = f.name
    try:
        img = load_image(tmp)                       # beachtet die EXIF-Drehung
    finally:
        os.unlink(tmp)
    if img is None or img.size == 0:
        raise ValueError("Das Bild konnte nicht gelesen werden.")
    return img


def _oeffnen(pfad: Path) -> None:
    if sys.platform.startswith("win"):
        os.startfile(str(pfad))                      # type: ignore[attr-defined]
    elif sys.platform == "darwin":
        subprocess.Popen(["open", str(pfad)])
    else:
        subprocess.Popen(["xdg-open", str(pfad)])


def app_erstellen(home: Path, *, backend_fabrik: Optional[Callable[[], Any]] = None,
                  name: Optional[str] = None) -> FastAPI:
    home = Path(home)
    sdir = home / "server"
    sdir.mkdir(parents=True, exist_ok=True)
    profil = home / "profil"
    cache = home / "cache"
    geraete, kopplung = Geraete(sdir), Kopplung(sdir)
    speicher = Speicher(home)
    auftraege = Auftraege(max_parallel=1)
    kompilier_locks: dict[str, threading.Lock] = {}
    pc_name = name or _pc_name()

    if backend_fabrik is None:
        def backend_fabrik():
            from ..recognize.backend import CachedBackend, ClaudeCodeBackend
            return CachedBackend(ClaudeCodeBackend(max_parallel=3), cache / "erkennung")

    app = FastAPI(title="Notiz2Paper", version=__version__, docs_url=None, redoc_url=None, openapi_url=None)
    app.state.n2p = SimpleNamespace(home=home, geraete=geraete, kopplung=kopplung, speicher=speicher,
                                    auftraege=auftraege)

    # ------------------------------------------------------------------ Fehler -> deutsche Meldungen
    @app.exception_handler(NichtGefunden)
    async def _nf(_req, exc):
        return JSONResponse({"detail": str(exc.args[0] if exc.args else exc)}, status_code=404)

    @app.exception_handler(Konflikt)
    async def _kf(_req, exc):
        return JSONResponse({"detail": str(exc)}, status_code=409)

    @app.exception_handler(ValueError)
    async def _ve(_req, exc):
        return JSONResponse({"detail": str(exc)}, status_code=422)

    @app.exception_handler(lit.LiteraturFehler)
    async def _lf(_req, exc):
        return JSONResponse({"detail": str(exc)}, status_code=502)

    def auth(request: Request) -> dict:
        h = request.headers.get("authorization", "")
        if not h.lower().startswith("bearer "):
            raise HTTPException(401, "Dieses Gerät ist nicht gekoppelt.")
        g = geraete.pruefen(h[7:].strip())
        if g is None:
            raise HTTPException(401, "Unbekanntes Gerät – bitte in der App neu koppeln.")
        return g

    offen = APIRouter(prefix="/api")
    api = APIRouter(prefix="/api", dependencies=[Depends(auth)])

    # ================================================================== Kopplung und Status
    @offen.get("/hallo")
    def hallo():
        return {"app": "notiz2paper", "api": 1, "version": __version__, "name": pc_name}

    @offen.post("/koppeln")
    def koppeln(daten: dict = Body(...)):
        ok, meldung = kopplung.einloesen(str(daten.get("code", "")))
        if not ok:
            time.sleep(1.0)                              # bremst Rateversuche
            raise HTTPException(403, meldung)
        gid, token = geraete.neu(str(daten.get("geraet") or "Handy"))
        return {"token": token, "geraet": gid, "name": pc_name}

    @api.get("/status")
    def status():
        from ..recognize.backend import find_claude_executable
        mpfad = profil / "glyphs" / "manifest.json"
        glyphen = len(json.loads(mpfad.read_text("utf-8"))) if mpfad.exists() else 0
        st = profil / "status.json"
        return {"version": __version__, "name": pc_name, "claude": bool(find_claude_executable()),
                "latex": bool(shutil.which("latexmk") or shutil.which("pdflatex")), "synctex": synctex.verfuegbar(),
                "profil": {"symbole": glyphen, "gesamt": len(calibration.SYMBOLS),
                           "bestaetigt": bool(st.exists() and json.loads(st.read_text("utf-8")).get("bestaetigt")),
                           "korrekturen": len(CorrectionStore(profil).all()) if profil.exists() else 0},
                "geraete": len(geraete.liste()), "laufend": [a.als_dict() for a in auftraege.liste()
                                                             if a.status in ("wartet", "laeuft")]}

    @api.get("/geraete")
    def geraete_liste():
        return geraete.liste()

    @api.delete("/geraete/{gid}")
    def geraet_entfernen(gid: str):
        if not geraete.entfernen(gid):
            raise NichtGefunden("Gerät nicht gefunden")
        return {"ok": True}

    # ================================================================== Vorlagen (Galerie, Assistent)
    from ..vorlagen.katalog import KATEGORIEN, alle_vorlagen, vorlage
    from ..vorlagen.vorschau import VORSCHAU_DIR, vorschau_pdf

    @api.get("/vorlagen")
    def vorlagen():
        out = []
        for v in alle_vorlagen():
            varianten = []
            for var in v.varianten():
                opt = v.aufloesen(None, var["id"])
                varianten.append({**var, "optionen": opt, "grenzen": v.limits(opt),
                                  "vorschau": (VORSCHAU_DIR / v.id / f"{var['id']}_klein.png").exists()})
            out.append({**v.info(), "kategorie_name": KATEGORIEN.get(v.kategorie, v.kategorie),
                        "hinweise": v.manifest.get("hinweise", []),
                        "autorfelder": v.manifest.get("felder", {}).get("autor", ["name"]),
                        "varianten": varianten})
        return {"vorlagen": out, "felder": FELDER, "autorfelder": AUTORFELDER, "kategorien": KATEGORIEN}

    @api.post("/vorlagen/{vid}/aufloesen")
    def aufloesen(vid: str, daten: dict = Body(default={})):
        try:
            v = vorlage(vid)
        except KeyError as e:
            raise NichtGefunden(str(e.args[0]))
        opt = v.aufloesen(daten.get("optionen") or {}, daten.get("variante"))
        return {"optionen": opt, "grenzen": v.limits(opt), "felder": v.felder()}

    @api.get("/vorlagen/{vid}/{var}/klein.png")
    def vorschau_klein(vid: str, var: str):
        return FileResponse(_innerhalb(VORSCHAU_DIR, f"{vid}/{var}_klein.png"), media_type="image/png",
                            headers={"Cache-Control": "max-age=86400"})

    @api.get("/vorlagen/{vid}/{var}/beispiel.pdf")
    def vorschau_gross(vid: str, var: str):
        try:
            pdf = vorschau_pdf(vid, var, cache / "vorschau" / __version__)
        except KeyError as e:
            raise NichtGefunden(str(e.args[0]))
        if pdf is None:
            raise HTTPException(500, "Die Beispielseite ließ sich nicht setzen (LaTeX-Fehler).")
        return FileResponse(pdf, media_type="application/pdf")

    # ================================================================== Profil für den Assistenten
    @api.get("/profil")
    def profil_lesen():
        f = profil / "autor.json"
        return json.loads(f.read_text("utf-8")) if f.exists() else {}

    @api.put("/profil")
    def profil_schreiben(daten: dict = Body(...)):
        text = json.dumps(daten, ensure_ascii=False, indent=1)
        if len(text) > 200_000:
            raise ValueError("Profil zu groß.")
        profil.mkdir(parents=True, exist_ok=True)
        (profil / "autor.json").write_text(text, "utf-8")
        return {"ok": True}

    # ================================================================== Projekte
    def _layout_pruefen(lay: dict) -> dict:
        lay = Layout.from_dict(lay or {}).to_dict()
        try:
            v = vorlage(lay["vorlage"])
        except KeyError as e:
            raise NichtGefunden(str(e.args[0]))
        v.aufloesen(lay.get("optionen") or {}, lay.get("variante"))       # wirft bei ungültigen Werten
        return lay

    def _meta_pruefen(md: dict) -> dict:
        md = {k: v for k, v in (md or {}).items() if k in Metadaten.__dataclass_fields__}
        Metadaten(**{k: v for k, v in md.items() if k != "autoren"})        # Typen grob prüfen
        return md

    @api.get("/projekte")
    def projekte():
        return speicher.liste()

    @api.post("/projekte")
    def projekt_anlegen(daten: dict = Body(...)):
        return speicher.anlegen(layout=_layout_pruefen(daten.get("layout")),
                                metadaten=_meta_pruefen(daten.get("metadaten") or {}),
                                abschnitte=daten.get("abschnitte"), probe=bool(daten.get("probe")))

    @api.get("/projekte/{pid}")
    def projekt(pid: str):
        return speicher.laden(pid)

    @api.delete("/projekte/{pid}")
    def projekt_loeschen(pid: str):
        speicher.loeschen(pid)
        return {"ok": True}

    @api.put("/projekte/{pid}/metadaten")
    def metadaten(pid: str, daten: dict = Body(...)):
        md = _meta_pruefen(daten.get("metadaten") or {})
        return speicher.aendern(pid, lambda p: p.__setitem__("metadaten", md), "Angaben geändert",
                                daten.get("basis"))[1]

    @api.put("/projekte/{pid}/layout")
    def layout(pid: str, daten: dict = Body(...)):
        lay = _layout_pruefen(daten)
        return speicher.aendern(pid, lambda p: p.__setitem__("layout", lay), "Vorlage gewechselt")[1]

    @api.put("/projekte/{pid}/gliederung")
    def gliederung(pid: str, daten: dict = Body(...)):
        """Abschnitte umbenennen, umsortieren, hinzufügen; Einträge verschieben (Drag & Drop)."""
        def fn(p: dict) -> None:
            eintraege = {e["id"]: e for a in p["abschnitte"] for e in a["eintraege"]}
            alte = {a["id"]: a for a in p["abschnitte"]}
            gesehen: set[str] = set()
            neu = []
            for ad in daten.get("abschnitte") or []:
                art = ad.get("art") or (alte[ad["id"]]["art"] if ad.get("id") in alte else "frei")
                if art not in ABSCHNITTSARTEN:
                    raise ValueError(f"Unbekannte Abschnittsart: {art!r}")
                a = alte.get(ad.get("id")) or {"id": neue_id(p, "a"), "label": None}
                liste = []
                for eid in ad.get("eintraege") or []:
                    if eid not in eintraege or eid in gesehen:
                        raise ValueError(f"Eintrag {eid} ist unbekannt oder doppelt.")
                    gesehen.add(eid)
                    liste.append(eintraege[eid])
                neu.append({**a, "titel": ad.get("titel", a.get("titel", "")), "art": art, "eintraege": liste})
            fehlend = set(eintraege) - gesehen
            if fehlend:
                raise ValueError("Die neue Gliederung enthält nicht alle Einträge (zum Löschen den Eintrag "
                                 "einzeln entfernen): " + ", ".join(sorted(fehlend)))
            if not neu:
                raise ValueError("Mindestens ein Abschnitt ist nötig.")
            p["abschnitte"] = neu
        return speicher.aendern(pid, fn, "Gliederung geändert")[1]

    @api.post("/projekte/{pid}/eintraege")
    def eintrag_neu(pid: str, daten: dict = Body(...)):
        """Getippter oder diktierter Text (oder eigenes LaTeX) zwischen den Fotos."""
        def fn(p: dict) -> dict:
            a = finde_abschnitt(p, str(daten.get("abschnitt")))
            if daten.get("bloecke"):
                bloecke = [block_pruefen({**b, "ergaenzung": True}) for b in daten["bloecke"]]
            else:
                bloecke = [block_pruefen({"art": "text", "inhalt": str(daten.get("inhalt", "")), "ergaenzung": True})]
            ids_vergeben(p, bloecke)
            e = {"id": neue_id(p, "e"), "typ": "text", "bloecke": bloecke}
            _einfuegen(a, e, daten.get("nach", "__ende__"))
            return e
        return speicher.aendern(pid, fn, "Text eingefügt")[0]

    def _einfuegen(a: dict, e: dict, nach: Any) -> None:
        if nach == "__ende__":
            a["eintraege"].append(e)
        elif nach in (None, ""):
            a["eintraege"].insert(0, e)
        else:
            ids = [x["id"] for x in a["eintraege"]]
            if nach not in ids:
                raise ValueError(f"Eintrag {nach} liegt nicht in diesem Abschnitt.")
            a["eintraege"].insert(ids.index(nach) + 1, e)

    @api.put("/projekte/{pid}/eintraege/{eid}")
    def eintrag_aendern(pid: str, eid: str, daten: dict = Body(...)):
        def fn(p: dict) -> dict:
            _, e = finde_eintrag(p, eid)
            bloecke = [block_pruefen(b) for b in daten.get("bloecke") or []]
            ids_vergeben(p, [b for b in bloecke if b.get("id") not in {x["id"] for x in e["bloecke"]}])
            e["bloecke"] = bloecke
            return e
        return speicher.aendern(pid, fn, "Bearbeitung", daten.get("basis"))[0]

    @api.delete("/projekte/{pid}/eintraege/{eid}")
    def eintrag_loeschen(pid: str, eid: str):
        def fn(p: dict) -> None:
            a, e = finde_eintrag(p, eid)
            a["eintraege"].remove(e)
        speicher.aendern(pid, fn, "Eintrag gelöscht")
        return {"ok": True}

    @api.put("/projekte/{pid}/bloecke/{bid}")
    def block_aendern(pid: str, bid: str, daten: dict = Body(...)):
        """Block bearbeiten. Ist er aus einem Foto erkannt und ändert sich der Inhalt, wird die
        Korrektur im Schriftprofil gespeichert (daraus lernt die Erkennung)."""
        korrektur: dict = {}

        def fn(p: dict) -> dict:
            _, _, b = finde_block(p, bid)
            vorher = {k: b.get(k) for k in ("inhalt", "zeilen")}
            neu = {**b, **{k: v for k, v in daten.items() if k in BLOCK_FELDER}}
            neu = block_pruefen({**neu, "id": b["id"], "quelle": b.get("quelle"), "ampel": b.get("ampel")})
            q = dict(b.get("quelle") or {})
            geaendert = vorher != {k: neu.get(k) for k in ("inhalt", "zeilen")}
            if q.get("items") and geaendert:
                korrektur.update(vorher=vorher, nachher={k: neu.get(k) for k in ("inhalt", "zeilen")},
                                 art=neu["art"], foto=q.get("foto"), items=q.get("items"))
                q["korrigiert"] = True
            if daten.get("geprueft") or (q.get("items") and geaendert):
                q["geprueft"] = True
                q.setdefault("ampel_erkennung", b.get("ampel"))
                neu["ampel"] = "gruen"
            neu["quelle"] = q or None
            b.clear()
            b.update(neu)
            return b
        b = speicher.aendern(pid, fn, "Bearbeitung", daten.get("basis"))[0]
        if korrektur:
            _korrektur_lernen(pid, korrektur)
        return b

    def _korrektur_lernen(pid: str, k: dict) -> None:
        store = CorrectionStore(profil)
        crop = None
        d = speicher.pfad(pid)
        f = d / "erkennung" / f"{k.get('foto')}.json"
        if f.exists():
            items = {it["id"]: it for it in json.loads(f.read_text("utf-8")).get("items", [])}
            for iid in k.get("items") or []:
                cp = (items.get(iid) or {}).get("crop_path")
                if cp and (d / cp).is_file():
                    crop = cv2.imread(str(d / cp), cv2.IMREAD_GRAYSCALE)
                    break
        alt = k["vorher"].get("inhalt") or "\n".join(k["vorher"].get("zeilen") or [])
        neu = k["nachher"].get("inhalt") or "\n".join(k["nachher"].get("zeilen") or [])
        store.add(alt, neu, art=k["art"], projekt=pid, item_id=",".join(k.get("items") or []), crop=crop)
        # Glossar lernt häufige Symbole aus bestätigten Formeln
        p = speicher.laden(pid)
        formeln = [b.get("inhalt") or " ".join(b.get("zeilen") or []) for b in _alle(p)
                   if b.get("art") in ("formel", "herleitung") and (b.get("quelle") or {}).get("geprueft")]
        gl = Glossary.load(profil / "glossar.json")
        gl.learn_from(formeln)
        gl.save(profil / "glossar.json")

    def _alle(p: dict):
        from .speicher import alle_bloecke
        return list(alle_bloecke(p))

    @api.put("/projekte/{pid}/literatur")
    def literatur(pid: str, daten: dict = Body(...)):
        text = str(daten.get("bibtex", ""))
        return speicher.aendern(pid, lambda p: p.__setitem__("literatur", text), "Literatur geändert")[1]

    @api.post("/projekte/{pid}/literatur/hinzufuegen")
    def literatur_hinzufuegen(pid: str, daten: dict = Body(...)):
        eintrag = lit.bibtex_holen(str(daten.get("kennung", "")))

        def fn(p: dict) -> bool:
            p["literatur"], neu = lit.eintrag_einfuegen(p.get("literatur", ""), eintrag["bibtex"])
            return neu
        neu, _ = speicher.aendern(pid, fn, "Literatur hinzugefügt")
        return {**eintrag, "neu": neu, "zitat": f"\\cite{{{eintrag['schluessel']}}}"}

    @api.post("/literatur/suchen")
    def literatur_suchen(daten: dict = Body(...)):
        return lit.bibtex_holen(str(daten.get("kennung", "")))

    @api.put("/projekte/{pid}/glossar")
    def glossar(pid: str, daten: dict = Body(...)):
        eintraege = [{"latex": str(e.get("latex", "")).strip(), "beschreibung": str(e.get("beschreibung", ""))}
                     for e in daten.get("eintraege") or [] if str(e.get("latex", "")).strip()]
        return speicher.aendern(pid, lambda p: p.__setitem__("glossar", eintraege), "Glossar geändert")[1]

    # ------------------------------------------------------------------ Fotos
    @api.post("/qualitaet")
    def qualitaet(datei: UploadFile = File(...)):
        from ..vision.prepare import prepare_page
        return _qualitaet_dict(prepare_page(_bild_lesen(datei.file.read(MAX_FOTO + 1))))

    @api.post("/projekte/{pid}/fotos")
    def foto_hochladen(pid: str, datei: UploadFile = File(...), abschnitt: str = Form(""),
                       nach: Optional[str] = Form(None), nahaufnahme_von: Optional[str] = Form(None)):
        from ..vision.prepare import prepare_page
        daten = datei.file.read(MAX_FOTO + 1)
        if len(daten) > MAX_FOTO:
            raise ValueError("Das Foto ist größer als 40 MB.")
        img = _bild_lesen(daten)
        q = _qualitaet_dict(prepare_page(img))
        endung = Path(datei.filename or "foto.jpg").suffix or ".jpg"
        fid, pfad = speicher.foto_speichern(pid, daten, endung)

        def fn(p: dict) -> Optional[dict]:
            p["fotos"][fid] = {"datei": f"fotos/{pfad.name}", "breite": int(img.shape[1]), "hoehe": int(img.shape[0]),
                               "qualitaet": q, "nahaufnahmen": [], "zeit": time.time(),
                               "name": (datei.filename or "")[:80]}
            if nahaufnahme_von:
                if nahaufnahme_von not in p["fotos"]:
                    raise ValueError(f"Foto {nahaufnahme_von} gibt es nicht.")
                p["fotos"][fid]["nahaufnahme_von"] = nahaufnahme_von
                p["fotos"][nahaufnahme_von].setdefault("nahaufnahmen", []).append(fid)
                return None
            a = finde_abschnitt(p, abschnitt) if abschnitt else p["abschnitte"][0]
            e = {"id": neue_id(p, "e"), "typ": "foto", "foto": fid, "status": "neu", "bloecke": []}
            _einfuegen(a, e, nach if nach is not None else "__ende__")
            return e
        e = speicher.aendern(pid, fn, "Foto hinzugefügt")[0]
        return {"foto": fid, "eintrag": e, "qualitaet": q}

    def _foto_pfad(pid: str, fid: str) -> Path:
        p = speicher.laden(pid)
        if fid not in p.get("fotos", {}):
            raise NichtGefunden(f"Foto {fid} nicht gefunden")
        return speicher.pfad(pid) / p["fotos"][fid]["datei"]

    @api.get("/projekte/{pid}/fotos/{fid}")
    def foto(pid: str, fid: str, breite: int = Query(1600, ge=64, le=4000), entzerrt: bool = False):
        """Foto verkleinert als JPEG. ``entzerrt=1``: das entzerrte Blatt, in dessen Koordinaten die
        Rahmen der erkannten Blöcke (``quelle.bbox``) liegen."""
        quelle = _foto_pfad(pid, fid)
        cdir = speicher.pfad(pid) / "fotos" / "klein"
        cdir.mkdir(exist_ok=True)
        ziel = cdir / f"{fid}_{'e' if entzerrt else 'o'}_{breite}.jpg"
        if not ziel.exists():
            from ..vision.io import load_image
            if entzerrt:
                from ..vision.prepare import prepare_page
                img = prepare_page(quelle).rectified
            else:
                img = load_image(quelle)
            s = min(1.0, breite / img.shape[1])
            if s < 1.0:
                img = cv2.resize(img, (int(img.shape[1] * s), int(img.shape[0] * s)), interpolation=cv2.INTER_AREA)
            cv2.imwrite(str(ziel), img, [cv2.IMWRITE_JPEG_QUALITY, 85])
            (cdir / f"{ziel.stem}.json").write_text(json.dumps({"faktor": s}), "utf-8")
        faktor = json.loads((cdir / f"{ziel.stem}.json").read_text("utf-8"))["faktor"]
        return FileResponse(ziel, media_type="image/jpeg", headers={"X-N2P-Faktor": str(faktor)})

    @api.get("/projekte/{pid}/ausschnitte/{rel:path}")
    def ausschnitt(pid: str, rel: str):
        return FileResponse(_innerhalb(speicher.pfad(pid) / "ausschnitte", rel))

    # ------------------------------------------------------------------ Erkennung und Prüfung
    @api.post("/projekte/{pid}/erkennen")
    def erkennen_starten(pid: str, daten: dict = Body(default={})):
        speicher.pfad(pid)
        laufend = [a for a in auftraege.liste(pid) if a.art == "erkennung" and a.status in ("wartet", "laeuft")]
        if laufend:
            return laufend[0].als_dict()
        fotos = daten.get("fotos") or None
        modell = str(daten.get("modell") or "opus")
        a = auftraege.starten("erkennung", lambda auf: erkennen(speicher, home, pid, fotos, auf, backend_fabrik,
                                                                modell=modell), projekt=pid)
        return a.als_dict()

    @api.get("/auftraege/{aid}")
    def auftrag(aid: str):
        a = auftraege.holen(aid)
        if a is None:
            raise NichtGefunden("Auftrag nicht gefunden (der Server wurde vielleicht neu gestartet).")
        return a.als_dict()

    @api.get("/projekte/{pid}/auftraege")
    def projekt_auftraege(pid: str):
        return [a.als_dict() for a in auftraege.liste(pid)][:10]

    @api.get("/projekte/{pid}/pruefung")
    def pruefung(pid: str, alle: bool = False):
        """Erkannte Blöcke zum Prüfen: rot zuerst, dann gelb (mit ``alle=1`` auch grün)."""
        p = speicher.laden(pid)
        d = speicher.pfad(pid)
        items_je_foto: dict[str, dict] = {}
        out = []
        reihen = {"rot": 0, "gelb": 1, "gruen": 2}
        for a in p["abschnitte"]:
            for e in a["eintraege"]:
                if e.get("typ") != "foto":
                    continue
                fid = e["foto"]
                if fid not in items_je_foto:
                    f = d / "erkennung" / f"{fid}.json"
                    items_je_foto[fid] = ({it["id"]: it for it in json.loads(f.read_text("utf-8")).get("items", [])}
                                          if f.exists() else {})
                for b in e["bloecke"]:
                    q = b.get("quelle") or {}
                    amp = b.get("ampel") or "gruen"
                    if not alle and (amp == "gruen" or q.get("geprueft")):
                        continue
                    items = [items_je_foto[fid].get(i) for i in q.get("items") or []]
                    items = [it for it in items if it]
                    out.append({"block": b, "abschnitt": a["id"], "eintrag": e["id"], "foto": fid, "ampel": amp,
                                "geprueft": bool(q.get("geprueft")),
                                "zeilen": [{"id": it["id"], "latex": it["latex"], "ampel": it["confidence"],
                                            "gruende": it.get("reasons", []), "alternativen": it.get("alternatives", []),
                                            "warnungen": it.get("warnings", []), "ausschnitt": it.get("crop_path"),
                                            "unsicher": it.get("uncertain_spans", [])} for it in items]})
        out.sort(key=lambda x: (x["geprueft"], reihen.get(x["ampel"], 3)))
        return out

    @api.get("/formel.png")
    def formel_bild(latex: str = Query(..., max_length=4000), art: str = "formel"):
        """Setzt eine Formel als Bild (Prüfansicht: Foto und Satz nebeneinander)."""
        from ..recognize.render import LatexRenderer, is_safe_latex
        from ..latex.normalize import resolve_markers
        src = resolve_markers(latex)
        if not is_safe_latex(src):
            raise ValueError("Diese Formel enthält Befehle, die aus Sicherheitsgründen nicht gesetzt werden.")
        r = LatexRenderer(cache_dir=cache / "formeln").render_one("text" if art == "text" else "formel", src)
        if r.image is None:
            raise ValueError("LaTeX-Fehler: " + (getattr(r, "error", "") or "Formel lässt sich nicht setzen.")[:300])
        return _bild_antwort(r.image)

    # ------------------------------------------------------------------ Setzen, PDF, SyncTeX
    def _latex_ordner(pid: str) -> Path:
        return speicher.pfad(pid) / "latex"

    @api.post("/projekte/{pid}/kompilieren")
    def kompilieren_route(pid: str):
        from ..vorlagen.kompilieren import kompilieren
        from ..vorlagen.rendern import rendern
        from ..vorlagen.zaehlen import pruefen, statistik
        lock = kompilier_locks.setdefault(pid, threading.Lock())
        with lock:
            p = speicher.laden(pid)
            d = speicher.pfad(pid)
            ziel = _latex_ordner(pid)
            lay = Layout.from_dict(p["layout"])
            kennung = json.dumps(p["layout"], sort_keys=True)
            mfile = ziel / ".n2p_layout"
            if ziel.exists() and (not mfile.exists() or mfile.read_text("utf-8") != kennung):
                shutil.rmtree(ziel)                       # Vorlage gewechselt: sauber neu setzen
            ziel.mkdir(parents=True, exist_ok=True)
            mfile.write_text(kennung, "utf-8")
            dok = zu_dokument(p)
            v = vorlage(lay.vorlage)
            proj = rendern(dok, lay, ziel, bildbasis=d, vorlage=v)
            erg = kompilieren(ziel, engine=proj.engine)
            opt = v.aufloesen(lay.optionen, lay.variante)
            st = statistik(dok, bildbasis=d)
            grenzen = pruefen(st, v.limits(opt), sprache=opt.get("sprache") or dok.metadaten.sprache or "de")
            return {"ok": erg.ok, "seiten": erg.seiten, "dauer_s": round(erg.dauer_s, 1),
                    "pdf": bool(erg.pdf), "version": p.get("version"),
                    "meldungen": [{"art": m.art, "text": m.text, "erklaerung": m.erklaerung, "zeile": m.zeile,
                                   "block": m.block} for m in erg.meldungen],
                    "statistik": st, "grenzen": grenzen, "limits": v.limits(opt)}

    @api.get("/projekte/{pid}/pdf")
    def pdf(pid: str):
        f = _latex_ordner(pid) / "main.pdf"
        if not f.is_file():
            raise NichtGefunden("Noch kein PDF – bitte zuerst setzen.")
        return FileResponse(f, media_type="application/pdf")

    @api.get("/projekte/{pid}/tex")
    def tex(pid: str):
        f = _latex_ordner(pid) / "main.tex"
        if not f.is_file():
            raise NichtGefunden("Noch kein LaTeX – bitte zuerst setzen.")
        return PlainTextResponse(f.read_text("utf-8"))

    @api.get("/projekte/{pid}/synctex")
    def sync_pdf(pid: str, seite: int, x: float, y: float):
        r = synctex.pdf_zu_block(_latex_ordner(pid), seite, x, y)
        if r is None:
            raise NichtGefunden("An dieser Stelle wurde kein Block gefunden.")
        return r

    @api.get("/projekte/{pid}/synctex/block/{bid}")
    def sync_block(pid: str, bid: str):
        r = synctex.block_zu_pdf(_latex_ordner(pid), bid)
        if r is None:
            raise NichtGefunden("Block ist im PDF nicht zu finden (neu setzen?).")
        return r

    # ------------------------------------------------------------------ Versionen
    @api.get("/projekte/{pid}/versionen")
    def versionen(pid: str):
        return speicher.versionen(pid)

    @api.get("/projekte/{pid}/versionen/{nr}/diff")
    def version_diff(pid: str, nr: int, gegen: Optional[int] = None):
        alt = speicher.version(pid, nr)
        neu = speicher.version(pid, gegen) if gegen else speicher.laden(pid)
        zeilen = []
        for z in difflib.unified_diff(text_fassung(alt), text_fassung(neu), lineterm="", n=1):
            if z.startswith(("---", "+++")):
                continue
            zeilen.append({"art": z[0] if z[:1] in "+-@" else " ", "text": z[1:] if z[:1] in "+- " else z})
        return {"von": nr, "bis": gegen or neu.get("version"), "zeilen": zeilen}

    @api.post("/projekte/{pid}/versionen/{nr}/wiederherstellen")
    def version_zurueck(pid: str, nr: int):
        return speicher.wiederherstellen(pid, nr)

    # ================================================================== Kalibrierung (Schriftprofil)
    @api.get("/kalibrierung")
    def kalibrierung():
        mpfad = profil / "glyphs" / "manifest.json"
        vorhanden = set(json.loads(mpfad.read_text("utf-8"))) if mpfad.exists() else set()
        st = profil / "status.json"
        return {"zeilen": frei.zeilen_info(), "blaetter": calibration.n_sheets(),
                "profil": {"symbole": len(vorhanden), "gesamt": len(calibration.SYMBOLS),
                           "fehlend": [s for s in calibration.SYMBOLS if s not in vorhanden],
                           "bestaetigt": bool(st.exists() and json.loads(st.read_text("utf-8")).get("bestaetigt"))},
                "verwechslungen": calibration.CONFUSION_GROUPS}

    @api.get("/kalibrierung/zeile/{nr}.png")
    def kal_zeile(nr: int):
        f = cache / "kalibrierung" / f"zeile_{nr:02d}.png"
        if not f.exists():
            img = frei.zeile_bild(nr)
            if img is None:
                raise NichtGefunden("Zeile nicht gefunden")
            f.parent.mkdir(parents=True, exist_ok=True)
            cv2.imwrite(str(f), img)
        return FileResponse(f, media_type="image/png")

    def _blatt_pdf() -> Path:
        ziel = cache / "kalibrierung" / "kalibrierungsblatt.pdf"
        if not ziel.exists():
            import pypdfium2 as pdfium
            einzel = calibration.make_sheets(cache / "kalibrierung" / "einzeln")
            gesamt = pdfium.PdfDocument.new()
            for f in einzel:
                gesamt.import_pages(pdfium.PdfDocument(str(f)))
            gesamt.save(str(ziel))
        return ziel

    @api.get("/kalibrierung/blatt.pdf")
    def kal_blatt():
        return FileResponse(_blatt_pdf(), media_type="application/pdf", filename="kalibrierungsblatt.pdf")

    @api.post("/kalibrierung/blatt/oeffnen")
    def kal_blatt_oeffnen():
        f = _blatt_pdf()
        try:
            _oeffnen(f)
        except OSError as e:
            raise HTTPException(500, f"Konnte das PDF am PC nicht öffnen: {e}. Datei: {f}")
        return {"ok": True, "datei": str(f)}

    @api.post("/kalibrierung/foto")
    def kal_foto(datei: UploadFile = File(...), modus: str = Form("drucker"), von: int = Form(1),
                 bis: int = Form(1)):
        img = _bild_lesen(datei.file.read(MAX_FOTO + 1))
        profil.mkdir(parents=True, exist_ok=True)
        if modus == "ohne":
            res = frei.zeilen_auswerten(img, von, bis, profil)
        else:
            res = calibration.extract_glyphs(img, profil)
        gefunden = [{"symbol": s, "anzeige": frei.anzeige(s), "bilder": b} for s, b in res.glyphs.items()]
        for f in (cache / "kalibrierung").glob("schriftprobe*.png"):
            f.unlink(missing_ok=True)
        return {"blatt": res.sheet + 1 if res.sheet >= 0 else None, "marker": res.found_markers,
                "gefunden": gefunden, "fehlend": res.empty_cells, "warnungen": res.warnings}

    @api.get("/kalibrierung/glyphen")
    def kal_glyphen():
        return frei.glyphen_liste(profil)

    @api.get("/kalibrierung/glyphe/{rel:path}")
    def kal_glyphe(rel: str):
        return FileResponse(_innerhalb(profil, rel), media_type="image/png")

    @api.delete("/kalibrierung/glyphe/{rel:path}")
    def kal_glyphe_weg(rel: str):
        if not frei.glyphe_entfernen(profil, rel):
            raise NichtGefunden("Schriftprobe nicht gefunden")
        for f in (cache / "kalibrierung").glob("schriftprobe*.png"):
            f.unlink(missing_ok=True)
        return {"ok": True}

    @api.get("/kalibrierung/schriftprobe.png")
    def kal_schriftprobe():
        f = cache / "kalibrierung" / "schriftprobe.png"
        if not f.exists():
            img = calibration.make_sample_image(profil)
            if img is None:
                raise NichtGefunden("Noch keine Schriftproben – bitte zuerst das Kalibrierungsblatt fotografieren.")
            f.parent.mkdir(parents=True, exist_ok=True)
            cv2.imwrite(str(f), img)
        return FileResponse(f, media_type="image/png")

    @api.post("/kalibrierung/bestaetigen")
    def kal_bestaetigen():
        profil.mkdir(parents=True, exist_ok=True)
        (profil / "status.json").write_text(json.dumps({"bestaetigt": True, "zeit": time.time()}), "utf-8")
        return {"ok": True}

    app.include_router(offen)
    app.include_router(api)
    return app
