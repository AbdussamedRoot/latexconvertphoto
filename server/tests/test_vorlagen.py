"""Phase 2: Inhaltsmodell, Vorlagen, Kompilierdienst – und der Pflichttest:
jede Vorlage (jede Variante) muss mit Beispielinhalt fehlerfrei kompilieren."""
from __future__ import annotations

import shutil
from concurrent.futures import ThreadPoolExecutor

import pytest

from notiz2paper.dokument import Block, Dokument, Koerper, Layout, bloecke_aus_items, tex_text
from notiz2paper.types import Item
from notiz2paper.vorlagen import alle_vorlagen, galerie, kompilieren, rendern, vorlage, zaehlen
from notiz2paper.vorlagen.beispiel import beispiel_dokument
from notiz2paper.vorlagen.fehler import meldungen
from notiz2paper.vorlagen.klassen import REGISTER, klassen_ordner, kpsewhich, version_aus_datei

LATEXMK = shutil.which("latexmk") is not None


# ----------------------------------------------------------------------------- Inhaltsmodell

def test_tex_text_maskiert_und_laesst_mathe():
    assert tex_text("A & B_1 $x_1$ 50%") == r"A \& B\_1 $x_1$ 50\%"
    assert tex_text("") == ""


def test_dokument_json_rundreise(tmp_path):
    d = beispiel_dokument("de", "lernskript")
    p = tmp_path / "dok.json"
    d.speichern(p)
    assert Dokument.laden(p) == d


def test_ids_eindeutig():
    d = beispiel_dokument("en", "artikel")
    ids = [b.id for b in d.alle_bloecke()]
    assert all(ids) and len(ids) == len(set(ids))


def test_bloecke_aus_items_uebernimmt_ohne_aenderung():
    items = [
        Item("s1-z01", 1, "text", "Hallo $x$", (0, 0, 10, 10), "gruen"),
        Item("s1-z02", 1, "formel", "a=b", (0, 20, 10, 30), "gelb", group="g1"),
        Item("s1-z03", 1, "formel", "c=d", (0, 40, 10, 50), "gruen", group="g1", boxed=True),
        Item("s1-z04", 1, "durchgestrichen", "x=1", (0, 60, 10, 70), "gruen"),
        Item("s1-z05", 1, "skizze", "", (0, 80, 10, 90), "gruen", crop_path="skizze.png"),
    ]
    bl = bloecke_aus_items(items)
    assert [b.art for b in bl] == ["text", "herleitung", "bild"]
    assert bl[0].inhalt == "Hallo $x$"
    assert bl[1].zeilen == ["a=b", "c=d"] and bl[1].eingerahmt and bl[1].ampel == "gelb"
    assert bl[1].quelle["items"] == ["s1-z02", "s1-z03"]


def test_herleitung_nummeriert_nur_letzte_zeile():
    tex = Koerper("de").block(Block("herleitung", zeilen=["a=b", "c=d"], label="eq:x", id="b1"))
    assert tex.count("\\notag") == 1 and "\\label{eq:x}" in tex and tex.startswith("%% nzp:block b1")


def test_unsicher_und_unleserlich_bleiben_sichtbar():
    tex = Koerper("de").block(Block("formel", inhalt=r"\unsicher{\nu}{v}+\unleserlich", id="b1"))
    assert "\\nzpunsicher{\\nu}{v}" in tex and "\\nzpunleserlich" in tex and "\\todo{unleserlich}" in tex


def test_nicht_erlaubter_befehl_wird_entfernt():
    k = Koerper("de")
    tex = k.block(Block("roh", inhalt=r"\input{/etc/passwd}", id="b9"))
    assert "\\input" not in tex and k.warnungen


def test_loesungen_ausblenden():
    d = beispiel_dokument("de", "uebung")
    mit = Koerper("de").artikel(d.abschnitte)[0]
    ohne = Koerper("de", ohne_kasten=("loesung",)).artikel(d.abschnitte)[0]
    assert "nzploesung" in mit and "nzploesung" not in ohne and "nzpaufgabe" in ohne


# ----------------------------------------------------------------------------- Katalog, Optionen, Grenzen

def test_katalog_und_galerie():
    ids = {v.id for v in alle_vorlagen(mit_eigenen=False)}
    assert {"aps", "jmp", "plb", "arxiv", "lernskript", "mitschrift", "uebungsblatt", "formelsammlung",
            "facharbeit", "beamer", "poster"} <= ids
    aps = vorlage("aps")
    assert len(aps.varianten()) == 18          # 9 Journale × Preprint/Reprint
    g = galerie()
    assert len(g) >= 37 and all(k["name"] and k["kategorie_name"] for k in g)


def test_optionen_aufloesen():
    v = vorlage("aps")
    o = v.aufloesen({"journal": "prl"}, "prd-preprint")
    assert o["journal"] == "prl" and o["modus"] == "preprint"
    with pytest.raises(ValueError):
        v.aufloesen({"journal": "nature"})
    with pytest.raises(ValueError):
        v.aufloesen({"gibt_es_nicht": 1})


def test_grenzen_nach_journal_und_artikelart():
    v = vorlage("aps")
    assert v.limits(v.aufloesen(variante="prl-reprint")) == {"aps_woerter": 3750, "abstract_zeichen": 600}
    assert v.limits(v.aufloesen({"journal": "prd", "artikeltyp": "letter"}))["aps_woerter"] == 4500
    assert "aps_woerter" not in v.limits(v.aufloesen({"journal": "prd"}))


def test_zaehlen():
    assert zaehlen.woerter(r"Die Metrik $g_{ab}$ ist~\eqref{eq:x} gut \cite{a}.") == 6
    st = zaehlen.statistik(beispiel_dokument("en"))
    assert st["formelzeilen"] >= 10 and len(st["bilder"]) == 1
    assert zaehlen.aps_laenge(st) > st["woerter_text"] + 16 * st["formelzeilen"]
    w = zaehlen.pruefen({**st, "abstract_zeichen": 700}, {"abstract_zeichen": 600})
    assert w and "600" in w[0]


def test_fehlererklaerung_mit_zeile_und_block():
    log = "./main.tex:4: Undefined control sequence.\nl.4 \\foo\n"
    tex = "a\n%% nzp:block b7\nc\nd\n"
    m = meldungen(log, tex)[0]
    assert m.zeile == 4 and m.block == "b7" and "\\foo" in m.erklaerung and m.art == "fehler"


def test_version_aus_klasse():
    p = kpsewhich("revtex4-2.cls")
    if not p:
        pytest.skip("REVTeX nicht installiert")
    v = version_aus_datei(p)
    assert v["datum"] and v["version"].startswith("4.2")


# ----------------------------------------------------------------------------- Pflichttest: alles kompiliert

_VARIANTEN = [(v.id, var["id"]) for v in alle_vorlagen(mit_eigenen=False) for var in v.varianten()]


def _fehlende_verlagsklassen(v) -> list[str]:
    out = []
    for k in v.klassen():
        reg = REGISTER.get(k)
        if reg and reg.art == "verlag" and not (klassen_ordner() / k).is_dir() and not kpsewhich(reg.dateien[0]):
            out.append(k)
    return out


@pytest.fixture(scope="session")
def kompiliert(tmp_path_factory):
    if not LATEXMK:
        pytest.skip("latexmk fehlt (TeX Live installieren)")
    basis = tmp_path_factory.mktemp("vorlagen")

    def eins(job):
        vid, var = job
        v = vorlage(vid)
        fehlend = _fehlende_verlagsklassen(v)
        if fehlend:
            return job, None, fehlend
        d = basis / f"{vid}_{var}"
        p = rendern(beispiel_dokument(v.manifest.get("beispiel_sprache", "de"), v.beispiel), Layout(vid, var), d)
        return job, kompilieren(d, engine=p.engine), []

    with ThreadPoolExecutor(4) as ex:
        return {job: (e, f) for job, e, f in ex.map(eins, _VARIANTEN)}


@pytest.mark.parametrize("vid,var", _VARIANTEN)
def test_vorlage_kompiliert_fehlerfrei(kompiliert, vid, var):
    e, fehlend = kompiliert[(vid, var)]
    if fehlend:
        pytest.skip("Verlagsklasse fehlt: n2p klassen holen " + " ".join(fehlend))
    assert e.ok, [f"Zeile {m.zeile}: {m.erklaerung}" for m in e.fehler]
    assert e.seiten >= 1
    offen = [m.erklaerung for m in e.warnungen if "Verweis" in m.erklaerung or "Literaturstelle" in m.erklaerung]
    assert not offen, offen


def test_eigene_vorlage_aus_klasse(tmp_path, monkeypatch):
    if not LATEXMK:
        pytest.skip("latexmk fehlt")
    from notiz2paper.vorlagen.eigene import eigene_vorlage_anlegen
    monkeypatch.setenv("N2P_HOME", str(tmp_path))
    cls = tmp_path / "meineklasse.cls"
    cls.write_text("\\NeedsTeXFormat{LaTeX2e}\n\\ProvidesClass{meineklasse}[2026/01/01 v1.0]\n"
                   "\\LoadClass[11pt]{article}\n\\RequirePackage[margin=2cm]{geometry}\n", "utf-8")
    r = eigene_vorlage_anlegen([cls], "Meine Klasse")
    assert r["ok"], r
    assert any(v.id == r["id"] and v.eigene for v in alle_vorlagen())
