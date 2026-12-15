"""Server-API Ende-zu-Ende (ohne Netz und ohne Claude: Erkennung über ein Ersatz-Backend)."""
from __future__ import annotations

import io
import json
import shutil

import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient

from notiz2paper.api import literatur as lit
from notiz2paper.api.app import app_erstellen
from notiz2paper.api.sicherheit import Kopplung, fingerabdruck, qr_inhalt, zertifikat
from notiz2paper.profile.corrections import CorrectionStore
from notiz2paper.recognize.backend import ReplayBackend

LATEX = shutil.which("latexmk") and shutil.which("pdflatex")
ZEILEN = ["a = b + c", "x^2 - y = 0", "E = m c^2", "F = m a"]


def _foto() -> bytes:
    page = np.full((1400, 1000, 3), 250, np.uint8)
    for i, t in enumerate(ZEILEN):
        cv2.putText(page, t, (120, 220 + i * 220), cv2.FONT_HERSHEY_SCRIPT_SIMPLEX, 2.2, (30, 30, 30), 4, cv2.LINE_AA)
    photo = np.full((1700, 1300, 3), (60, 70, 80), np.uint8)
    photo[150:1550, 150:1150] = page
    return cv2.imencode(".jpg", photo, [cv2.IMWRITE_JPEG_QUALITY, 92])[1].tobytes()


def _antwort(pass_name: str, uid: int) -> str:
    if uid == 1:
        return "a = b + c" if pass_name in ("A", "B") else "a = b + e"
    if uid == 2:
        return {"A": "x^{2} - y = 0", "B": "x^{2} - g = 0", "C": "x_{2} - q = 0"}[pass_name]
    return f"z_{{{uid}}} = 1"


def _responder(job):
    if job.kind == "layout":
        return {"bereiche": [{"nr": i, "typ": "formel", "eingerahmt": False} for i in range(1, 60)],
                "fortsetzung_folgeseite": False, "fehlende_bereiche": []}
    if job.kind == "transkription":
        p = job.name.split("transkription-")[1][0]
        return {"zeilen": [{"nr": u, "typ": "formel", "eingerahmt": False, "latex": _antwort(p, u),
                            "unsicher": False} for u in job.meta["uids"]]}
    if job.kind == "pruefung":
        return {"paare": [{"nr": u, "stimmt": True, "abweichungen": []} for u in job.meta["uids"]]}
    return None


@pytest.fixture()
def umgebung(tmp_path):
    app = app_erstellen(tmp_path / "home", backend_fabrik=lambda: ReplayBackend(_responder), name="TestPC")
    c = TestClient(app)
    code = app.state.n2p.kopplung.neu()
    r = c.post("/api/koppeln", json={"code": code.lower().replace("-", " "), "geraet": "Redmi 13C"})
    assert r.status_code == 200, r.text
    c.headers["Authorization"] = f"Bearer {r.json()['token']}"
    return app, c, tmp_path / "home"


# --------------------------------------------------------------------------- Sicherheit

def test_kopplung_und_token(tmp_path):
    app = app_erstellen(tmp_path, name="PC")
    c = TestClient(app)
    assert c.get("/api/hallo").json()["name"] == "PC"
    assert c.get("/api/projekte").status_code == 401
    assert c.post("/api/koppeln", json={"code": "AAAA-BBBB"}).status_code == 403      # kein Code aktiv
    code = app.state.n2p.kopplung.neu()
    for _ in range(4):
        assert c.post("/api/koppeln", json={"code": "ZZZZ-ZZZZ"}).status_code == 403
    r = c.post("/api/koppeln", json={"code": "ZZZZ-ZZZZ"})                            # 5. Fehlversuch: gesperrt
    assert r.status_code == 403 and "gesperrt" in r.json()["detail"]
    assert c.post("/api/koppeln", json={"code": code}).status_code == 403
    code = app.state.n2p.kopplung.neu()
    tok = c.post("/api/koppeln", json={"code": code, "geraet": "Handy"}).json()["token"]
    assert c.post("/api/koppeln", json={"code": code}).status_code == 403              # nur einmal gültig
    assert c.get("/api/projekte", headers={"Authorization": "Bearer falsch"}).status_code == 401
    assert c.get("/api/projekte", headers={"Authorization": f"Bearer {tok}"}).status_code == 200
    gespeichert = (tmp_path / "server" / "geraete.json").read_text()
    assert tok not in gespeichert                                                      # nur der Hash


def test_zertifikat_und_qr(tmp_path):
    cert, key, fp = zertifikat(tmp_path)
    assert len(fp) == 64 and fingerabdruck(cert.read_bytes()) == fp
    assert zertifikat(tmp_path)[2] == fp                                               # bleibt gleich
    q = json.loads(qr_inhalt(name="PC", port=8443, hosts=["192.168.1.5", "100.101.102.103"], fp=fp, code="ABCD-EFGH"))
    assert q["n2p"] == 1 and q["fp"] == fp and q["hosts"][1].startswith("100.")
    assert Kopplung.normieren("abcd efgh") == "ABCD-EFGH"


# --------------------------------------------------------------------------- Vorlagen

def test_vorlagen_fuer_galerie_und_assistent(umgebung):
    _, c, _ = umgebung
    d = c.get("/api/vorlagen").json()
    ids = {v["id"] for v in d["vorlagen"]}
    assert {"aps", "arxiv", "lernskript", "facharbeit", "beamer", "jhep"} <= ids
    aps = next(v for v in d["vorlagen"] if v["id"] == "aps")
    prl = next(x for x in aps["varianten"] if x["id"].startswith("prl"))
    assert prl["grenzen"].get("aps_woerter") == 3750 and prl["vorschau"]
    assert "abstract" in aps["felder"]["pflicht"] and d["felder"]["abstract"]["zaehler"]
    assert "orcid" in aps["autorfelder"]
    r = c.post("/api/vorlagen/aps/aufloesen", json={"optionen": {"journal": "prd", "artikeltyp": "letter"}})
    assert r.json()["grenzen"]["aps_woerter"] == 4500
    assert c.post("/api/vorlagen/aps/aufloesen", json={"optionen": {"journal": "xyz"}}).status_code == 422
    bild = c.get(f"/api/vorlagen/aps/{prl['id']}/klein.png")
    assert bild.status_code == 200 and bild.content[:4] == b"\x89PNG"
    assert c.get("/api/vorlagen/aps/../../geheim/klein.png").status_code == 404


def test_profil_wird_gemerkt(umgebung):
    _, c, _ = umgebung
    assert c.get("/api/profil").json() == {}
    c.put("/api/profil", json={"autoren": [{"name": "Max Mustermann"}], "affiliationen": ["Independent researcher"]})
    assert c.get("/api/profil").json()["affiliationen"] == ["Independent researcher"]


# --------------------------------------------------------------------------- Projekt-Ablauf

def _projekt(c, vorlage="arxiv"):
    v = next(v for v in c.get("/api/vorlagen").json()["vorlagen"] if v["id"] == vorlage)
    r = c.post("/api/projekte", json={"layout": {"vorlage": vorlage, "variante": v["varianten"][0]["id"]},
                                      "metadaten": {"titel": "Smarr-Formel", "sprache": "de",
                                                    "autoren": [{"name": "Max Mustermann"}]}})
    assert r.status_code == 200, r.text
    return r.json()


@pytest.mark.skipif(not LATEX, reason="LaTeX fehlt")
def test_foto_erkennung_pruefung_setzen_versionen(umgebung):
    app, c, home = umgebung
    p = _projekt(c)
    pid = p["id"]
    rechnung = next(a for a in p["abschnitte"] if a["art"] == "rechnung")["id"]
    r = c.post(f"/api/projekte/{pid}/fotos", files={"datei": ("seite1.jpg", _foto(), "image/jpeg")},
               data={"abschnitt": rechnung})
    assert r.status_code == 200, r.text
    foto = r.json()
    assert foto["eintrag"]["typ"] == "foto" and "warnungen" in foto["qualitaet"]
    fid = foto["foto"]

    a = c.post(f"/api/projekte/{pid}/erkennen", json={}).json()
    fertig = app.state.n2p.auftraege.warten(a["id"], 120)
    assert fertig.status == "fertig", fertig.fehler + "\n".join(fertig.meldungen[-3:])
    assert c.get(f"/api/auftraege/{a['id']}").json()["fortschritt"] == 1.0
    p = c.get(f"/api/projekte/{pid}").json()
    e = next(e for x in p["abschnitte"] for e in x["eintraege"] if e.get("foto") == fid)
    assert e["status"] == "erkannt" and len(e["bloecke"]) >= 3
    assert all(b["quelle"]["foto"] == fid and b["id"] for b in e["bloecke"])

    # Prüfansicht: Unsicheres zuerst, mit Ausschnitt
    pr = c.get(f"/api/projekte/{pid}/pruefung").json()
    assert pr and pr[0]["ampel"] in ("rot", "gelb")
    assert [x["ampel"] for x in pr] == sorted([x["ampel"] for x in pr], key=["rot", "gelb", "gruen"].index)
    aus = pr[0]["zeilen"][0]["ausschnitt"]
    assert aus.startswith("ausschnitte/") and c.get(f"/api/projekte/{pid}/{aus}").status_code == 200
    assert c.get(f"/api/projekte/{pid}/ausschnitte/../projekt.json").status_code == 404

    # Korrektur: wird gespeichert und gelernt
    b = pr[0]["block"]
    neu = c.put(f"/api/projekte/{pid}/bloecke/{b['id']}", json={"inhalt": "x^{2} - g = 0"}).json()
    assert neu["ampel"] == "gruen" and neu["quelle"]["korrigiert"] and neu["quelle"]["ampel_erkennung"] == "rot"
    korr = CorrectionStore(home / "profil").all()
    assert len(korr) == 1 and korr[0].nachher == "x^{2} - g = 0" and korr[0].bild
    # „Stimmt so“ ohne Änderung: grün, aber keine Korrektur
    b2 = pr[1]["block"]
    ok = c.put(f"/api/projekte/{pid}/bloecke/{b2['id']}", json={"geprueft": True}).json()
    assert ok["ampel"] == "gruen" and ok["inhalt"] == b2["inhalt"] and not ok["quelle"].get("korrigiert")
    assert len(CorrectionStore(home / "profil").all()) == 1
    assert all(x["block"]["id"] != b["id"] for x in c.get(f"/api/projekte/{pid}/pruefung").json())

    # Text zwischen den Fotos, dann per Drag & Drop vor das Foto schieben
    t = c.post(f"/api/projekte/{pid}/eintraege", json={"abschnitt": rechnung, "inhalt": "Wir setzen $r=2M$ ein."}).json()
    assert t["bloecke"][0]["ergaenzung"] is True
    p = c.get(f"/api/projekte/{pid}").json()
    gl = [{"id": x["id"], "titel": x["titel"], "art": x["art"], "eintraege": [y["id"] for y in x["eintraege"]]}
          for x in p["abschnitte"]]
    for x in gl:
        if x["id"] == rechnung:
            x["eintraege"] = [t["id"], e["id"]]
    assert c.put(f"/api/projekte/{pid}/gliederung", json={"abschnitte": gl}).status_code == 200
    gl[0]["eintraege"] = []
    for x in gl:
        if x["id"] == rechnung:
            x["eintraege"] = [t["id"]]                                  # Eintrag fehlt -> Fehler, nichts geht verloren
    assert c.put(f"/api/projekte/{pid}/gliederung", json={"abschnitte": gl}).status_code == 422

    # Setzen, PDF, Quelltext, SyncTeX in beide Richtungen
    k = c.post(f"/api/projekte/{pid}/kompilieren").json()
    assert k["ok"] and k["pdf"] and k["seiten"] >= 1, k["meldungen"]
    assert c.get(f"/api/projekte/{pid}/pdf").content[:4] == b"%PDF"
    tex = c.get(f"/api/projekte/{pid}/tex").text
    assert f"%% nzp:block {b['id']}" in tex and "Wir setzen $r=2M$ ein." in tex
    pos = c.get(f"/api/projekte/{pid}/synctex/block/{b['id']}")
    assert pos.status_code == 200, pos.text
    pos = pos.json()
    zur = c.get(f"/api/projekte/{pid}/synctex", params={"seite": pos["seite"], "x": pos["x"] + 5,
                                                         "y": pos["y"] + pos["h"] / 2}).json()
    assert zur.get("block") == b["id"], (pos, zur)

    # Versionen: Liste, Unterschied, Wiederherstellen
    vs = c.get(f"/api/projekte/{pid}/versionen").json()
    assert vs[-1]["grund"] == "Projekt angelegt" and any(v["grund"] == "Erkennung" for v in vs)
    diff = c.get(f"/api/projekte/{pid}/versionen/1/diff").json()["zeilen"]
    assert any(z["art"] == "+" and "Wir setzen" in z["text"] for z in diff)
    alt = c.post(f"/api/projekte/{pid}/versionen/1/wiederherstellen").json()
    assert all(not x["eintraege"] for x in alt["abschnitte"]) and fid in alt["fotos"]

    # Foto verkleinert und entzerrt (für die Rahmen im Foto-Tab)
    f1 = c.get(f"/api/projekte/{pid}/fotos/{fid}", params={"breite": 400})
    assert f1.status_code == 200 and f1.headers["content-type"] == "image/jpeg"
    f2 = c.get(f"/api/projekte/{pid}/fotos/{fid}", params={"breite": 600, "entzerrt": True})
    assert f2.status_code == 200 and float(f2.headers["x-n2p-faktor"]) <= 1.0


def test_layout_wechsel_und_fehler(umgebung):
    _, c, _ = umgebung
    p = _projekt(c)
    pid = p["id"]
    assert c.put(f"/api/projekte/{pid}/layout", json={"vorlage": "lernskript"}).json()["layout"]["vorlage"] == "lernskript"
    assert c.put(f"/api/projekte/{pid}/layout", json={"vorlage": "gibtsnicht"}).status_code == 404
    assert c.get("/api/projekte/xx").status_code == 404
    assert c.put(f"/api/projekte/{pid}/bloecke/b999", json={"inhalt": "x"}).status_code == 404
    r = c.put(f"/api/projekte/{pid}/metadaten", json={"metadaten": {"titel": "Neu"}, "basis": 1})
    assert r.status_code == 409                                         # Version passt nicht mehr
    p = c.get(f"/api/projekte/{pid}").json()
    r = c.put(f"/api/projekte/{pid}/metadaten", json={"metadaten": {"titel": "Neu"}, "basis": p["version"]})
    assert r.status_code == 200 and r.json()["metadaten"]["titel"] == "Neu"
    assert any(x["id"] == pid for x in c.get("/api/projekte").json())
    assert c.delete(f"/api/projekte/{pid}").status_code == 200
    assert c.get(f"/api/projekte/{pid}").status_code == 404


def test_literatur(umgebung, monkeypatch):
    _, c, _ = umgebung
    assert lit.abfrage("arXiv:2101.01234v2") == ("arxiv", "arxiv:2101.01234")
    assert lit.abfrage("gr-qc/9707012")[0] == "arxiv"
    assert lit.abfrage("https://doi.org/10.1103/PhysRevLett.30.71") == ("doi", 'doi:"10.1103/PhysRevLett.30.71"')
    assert lit.abfrage("Smarr:1972kt") == ("texkey", "texkey Smarr:1972kt")
    with pytest.raises(lit.LiteraturFehler):
        lit.abfrage("irgendwas")
    bib = "@article{Smarr:1972kt,\n    author = \"Smarr, Larry\",\n    title = \"{Mass formula for Kerr black holes}\"\n}"

    class Antwort(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False
    gesehen = []
    monkeypatch.setattr(lit.urllib.request, "urlopen",
                        lambda req, timeout=0: gesehen.append(req.full_url) or Antwort(bib.encode()))
    pid = _projekt(c)["id"]
    r = c.post(f"/api/projekte/{pid}/literatur/hinzufuegen", json={"kennung": "Smarr:1972kt"}).json()
    assert r["schluessel"] == "Smarr:1972kt" and r["neu"] and r["zitat"] == "\\cite{Smarr:1972kt}"
    assert "inspirehep.net" in gesehen[0] and "format=bibtex" in gesehen[0]
    assert c.post(f"/api/projekte/{pid}/literatur/hinzufuegen", json={"kennung": "Smarr:1972kt"}).json()["neu"] is False
    assert c.get(f"/api/projekte/{pid}").json()["literatur"].count("@article") == 1


# --------------------------------------------------------------------------- Kalibrierung

def _kalibrierungsfoto(zeilen: list[list[str]]) -> bytes:
    """Kariertes Blatt (5 mm, 8 px/mm), jede Zeile auf eigener Karo-Zeile mit einer Zeile Abstand."""
    h, w = 2376, 1680
    img = np.full((h, w, 3), 248, np.uint8)
    for x in range(0, w, 40):
        cv2.line(img, (x, 0), (x, h), (225, 200, 170), 1)
    for y in range(0, h, 40):
        cv2.line(img, (0, y), (w, y), (225, 200, 170), 1)
    for zi, z in enumerate(zeilen):
        for k, s in enumerate(z):
            cv2.putText(img, s, (160 + k * 120, 240 + zi * 120), cv2.FONT_HERSHEY_SIMPLEX, 1.5, (40, 40, 40), 3,
                        cv2.LINE_AA)
    return cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 92])[1].tobytes()


def test_kalibrierung_ohne_drucker(umgebung):
    _, c, home = umgebung
    info = c.get("/api/kalibrierung").json()
    z1, z2 = info["zeilen"][0]["symbole"], info["zeilen"][1]["symbole"]
    assert z1[0] == "a" and info["profil"]["symbole"] == 0 and info["blaetter"] == 2
    r = c.post("/api/kalibrierung/foto", files={"datei": ("k.jpg", _kalibrierungsfoto([z1, z2]), "image/jpeg")},
               data={"modus": "ohne", "von": 1, "bis": 2}).json()
    assert {g["symbol"] for g in r["gefunden"]} == set(z1 + z2), r
    gl = c.get("/api/kalibrierung/glyphen").json()
    a = next(g for g in gl if g["symbol"] == "a")
    assert c.get(f"/api/kalibrierung/glyphe/{a['bilder'][0]}").status_code == 200
    assert c.delete(f"/api/kalibrierung/glyphe/{a['bilder'][0]}").status_code == 200
    assert all(g["symbol"] != "a" for g in c.get("/api/kalibrierung/glyphen").json())
    # Falsche Zeilenzahl -> verständliche Warnung statt stiller Fehlzuordnung
    r = c.post("/api/kalibrierung/foto", files={"datei": ("k.jpg", _kalibrierungsfoto([z1]), "image/jpeg")},
               data={"modus": "ohne", "von": 1, "bis": 3}).json()
    assert not r["gefunden"] and "Zeilen" in r["warnungen"][-1]
    assert c.post("/api/kalibrierung/bestaetigen").json()["ok"]
    assert c.get("/api/kalibrierung").json()["profil"]["bestaetigt"]
