"""Klassenverwaltung: Versionen prüfen und offizielle Klassen laden (CTAN bzw. TeX Live, Verlage).

* Klassen aus TeX Live (REVTeX, elsarticle, KOMA-Script, Beamer, …): Die installierte Version wird
  aus ``\\ProvidesClass``/``\\ProvidesPackage`` gelesen und mit der CTAN-Datenbank verglichen
  (``https://www.ctan.org/json/2.0/pkg/<paket>``). Aktualisiert wird über TeX Live selbst
  (``tlmgr update``), damit alle Abhängigkeiten zusammenpassen.
* Verlagsklassen, die nicht in TeX Live sind (JHEP, IOP, Springer Nature): Notiz2Paper lädt sie
  direkt von der offiziellen Verlagsseite nach ``~/Notiz2Paper/klassen/<name>/`` und merkt sich
  Quelle, Datum und Prüfsumme. Ändert sich die Datei beim Verlag, meldet ``pruefen`` ein Update.

Es wird nur heruntergeladen und entpackt, nie etwas ausgeführt.
"""
from __future__ import annotations

import hashlib
import io
import json
import re
import shutil
import subprocess
import urllib.request
import zipfile
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from ..orte import home

USER_AGENT = "Notiz2Paper-Klassenverwaltung/0.1"
_PROVIDES = re.compile(r"\\Provides(?:Class|Package|File)\s*\{([^}]+)\}\s*(?:%[^\n]*\n\s*)*\[\s*([^\]]*)\]")
_DATUM = re.compile(r"(\d{4})[/-](\d{2})[/-](\d{2})")


@dataclass
class Klasse:
    name: str
    dateien: list[str]                       # müssen am Ende vorhanden sein (erste = Hauptdatei)
    art: str                                 # "texlive" | "verlag"
    beschreibung: str = ""
    ctan: Optional[str] = None               # CTAN-Paketname (Versionsabfrage)
    seite: Optional[str] = None              # offizielle Infoseite
    urls: list[str] = field(default_factory=list)      # direkte Downloads (Datei oder ZIP)
    link_muster: Optional[str] = None        # Regex, um Download-Links auf der Infoseite zu finden
    zip_muster: str = r"\.(cls|sty|bst|clo|bbx|cbx|cfg|eps)$"


REGISTER: dict[str, Klasse] = {k.name: k for k in [
    Klasse("revtex", ["revtex4-2.cls", "aps4-2.rtx", "aip4-2.rtx"], "texlive", "REVTeX 4.2 (APS, AIP)",
           ctan="revtex", seite="https://journals.aps.org/revtex"),
    Klasse("elsarticle", ["elsarticle.cls"], "texlive", "Elsevier elsarticle", ctan="elsarticle",
           seite="https://ctan.org/pkg/elsarticle"),
    Klasse("koma-script", ["scrartcl.cls", "scrlayer-scrpage.sty"], "texlive", "KOMA-Script", ctan="koma-script"),
    Klasse("tcolorbox", ["tcolorbox.sty"], "texlive", "tcolorbox (farbige Kästen)", ctan="tcolorbox"),
    Klasse("biblatex", ["biblatex.sty"], "texlive", "biblatex (Literatur)", ctan="biblatex"),
    Klasse("beamer", ["beamer.cls"], "texlive", "Beamer (Präsentationen)", ctan="beamer"),
    Klasse("tikzposter", ["tikzposter.cls"], "texlive", "tikzposter (Poster)", ctan="tikzposter"),
    Klasse("jheppub", ["jheppub.sty", "JHEP.bst"], "verlag", "JHEP (SISSA/Springer)",
           seite="https://jhep.sissa.it/jhep/help/JHEP_TeXclass.jsp",
           urls=["https://jhep.sissa.it/jhep/help/JHEP/TeXclass/DOCS/jheppub.sty",
                 "https://jhep.sissa.it/jhep/help/JHEP/TeXclass/DOCS/JHEP.bst"],
           link_muster=r"""href=["']([^"']*(?:jheppub\.sty|JHEP\.bst))["']"""),
    Klasse("iop", ["iopjournal.cls"], "verlag", "IOP Publishing (CQG u. a.)",
           seite="https://publishingsupport.iopscience.iop.org/questions/latex-template/",
           urls=["https://publishingsupport.iopscience.iop.org/wp-content/uploads/2025/07/ioplatextemplate.zip"],
           link_muster=r"""href=["']([^"']+\.zip)["']""",
           zip_muster=r"\.(cls|sty|bst|clo|cfg)$|^orcid\.pdf$"),
    Klasse("sn-jnl", ["sn-jnl.cls", "sn-mathphys-num.bst"], "verlag", "Springer Nature (GRG, EPJC u. a.)",
           seite="https://www.springernature.com/gp/authors/campaigns/latex-author-support",
           link_muster=r"""href=["']([^"']*(?:\.zip|springer-cms/rest/v1/content/[^"']+))["']"""),
]}


def klassen_ordner() -> Path:
    return home() / "klassen"


# ----------------------------------------------------------------------------------------- Versionen

def version_aus_datei(pfad: Path) -> Optional[dict]:
    """Datum/Version aus ``\\ProvidesClass{…}[2022/06/05 4.2f …]``."""
    try:
        kopf = Path(pfad).read_text("utf-8", errors="replace")[:20000]
    except OSError:
        return None
    m = _PROVIDES.search(kopf)
    if not m:
        return None
    # Manche Klassen setzen Datum/Version über Makros (elsarticle: \\RCSdate, biblatex: \\abx@date)
    defs = dict(re.findall(r"\\def\\([A-Za-z@]+)\{([^{}]*)\}", kopf))
    info = m.group(2)
    for _ in range(3):
        info = re.sub(r"\\([A-Za-z@]+)",
                      lambda mm: " " if mm.group(1) == "space" else defs.get(mm.group(1), mm.group(0)), info)
    info = info.strip()
    d = _DATUM.search(info)
    ver = re.search(r"\bv?(\d+(?:\.\d+)*[a-z]?)\b", info[d.end():] if d else info)
    return {"datum": f"{d.group(1)}-{d.group(2)}-{d.group(3)}" if d else None,
            "version": ver.group(1) if ver else None, "info": info}


def kpsewhich(datei: str) -> Optional[Path]:
    exe = shutil.which("kpsewhich")
    if not exe:
        return None
    try:
        out = subprocess.run([exe, datei], capture_output=True, text=True, timeout=20).stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        return None
    return Path(out) if out else None


def _lokal(k: Klasse) -> Optional[Path]:
    eigen = klassen_ordner() / k.name / k.dateien[0]
    if eigen.exists():
        return eigen
    return kpsewhich(k.dateien[0])


def ctan_version(paket: str, *, timeout: float = 15) -> Optional[dict]:
    """``{"number": "4.2f", "date": "2022-06-05"}`` laut CTAN, oder None (offline/unbekannt)."""
    url = f"https://www.ctan.org/json/2.0/pkg/{paket}"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            data = json.loads(r.read().decode("utf-8"))
    except Exception:
        return None
    v = data.get("version") or {}
    return {"number": v.get("number"), "date": v.get("date")} if v else None


def pruefen(namen: Optional[list[str]] = None, *, online: bool = True) -> list[dict]:
    """Status je Klasse: fehlt | installiert | veraltet | aktuell | update (Verlag) – mit deutschem Hinweis."""
    out = []
    for name in namen or list(REGISTER):
        k = REGISTER[name]
        pfad = _lokal(k)
        lokal = version_aus_datei(pfad) if pfad else None
        eintrag = {"name": k.name, "beschreibung": k.beschreibung, "art": k.art, "pfad": str(pfad) if pfad else None,
                   "lokal": lokal, "online": None, "status": "fehlt" if not pfad else "installiert", "hinweis": ""}
        if not pfad:
            eintrag["hinweis"] = (f"Fehlt. Mit „n2p klassen holen {k.name}“ vom Verlag laden."
                                  if k.art == "verlag" else
                                  f"Fehlt in TeX Live. Installieren mit „tlmgr install {k.ctan or k.name}“.")
        elif online and k.ctan:
            ct = ctan_version(k.ctan)
            eintrag["online"] = ct
            if ct and ct.get("date") and lokal and lokal.get("datum"):
                if ct["date"] > lokal["datum"]:
                    eintrag["status"] = "veraltet"
                    eintrag["hinweis"] = (f"CTAN hat {ct.get('number') or ''} vom {ct['date']}, installiert ist "
                                          f"{lokal['datum']}. Aktualisieren mit „tlmgr update {k.ctan}“.")
                else:
                    eintrag["status"] = "aktuell"
        elif online and k.art == "verlag":
            q = _quelle(k)
            if q:
                neu = _kopf(q.get("url"))
                eintrag["online"] = neu
                if neu and (neu.get("etag") or neu.get("last_modified")) and \
                        (neu.get("etag"), neu.get("last_modified")) != (q.get("etag"), q.get("last_modified")):
                    eintrag["status"] = "update"
                    eintrag["hinweis"] = "Der Verlag hat die Datei geändert. Mit „n2p klassen holen " + k.name + "“ neu laden."
                elif neu:
                    eintrag["status"] = "aktuell"
        out.append(eintrag)
    return out


# ----------------------------------------------------------------------------------------- Laden

def _quelle(k: Klasse) -> Optional[dict]:
    p = klassen_ordner() / k.name / "quelle.json"
    try:
        return json.loads(p.read_text("utf-8"))
    except (OSError, ValueError):
        return None


def _kopf(url: Optional[str], timeout: float = 15) -> Optional[dict]:
    if not url:
        return None
    try:
        req = urllib.request.Request(url, method="HEAD", headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return {"etag": r.headers.get("ETag"), "last_modified": r.headers.get("Last-Modified")}
    except Exception:
        return None


def _laden(url: str, timeout: float = 60) -> tuple[bytes, dict]:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        daten = r.read(64 * 1024 * 1024 + 1)
        if len(daten) > 64 * 1024 * 1024:
            raise ValueError("Download zu groß")
        return daten, {"etag": r.headers.get("ETag"), "last_modified": r.headers.get("Last-Modified"),
                       "url_endgueltig": r.geturl()}


def _links_von_seite(k: Klasse) -> list[str]:
    if not (k.seite and k.link_muster):
        return []
    try:
        html, _ = _laden(k.seite)
    except Exception:
        return []
    links = []
    for m in re.finditer(k.link_muster, html.decode("utf-8", errors="replace")):
        links.append(urllib.request.urljoin(k.seite, m.group(1).replace("&amp;", "&")))
    return list(dict.fromkeys(links))


def _sicherer_name(name: str) -> Optional[str]:
    base = Path(name).name
    return base if base and not base.startswith(".") and re.fullmatch(r"[A-Za-z0-9._+-]+", base) else None


def holen(name: str, *, ziel: Optional[Path] = None) -> dict:
    """Lädt eine Verlagsklasse. Ergebnis: {"ok", "ordner", "dateien", "quelle", "fehler"}."""
    k = REGISTER[name]
    if k.art != "verlag":
        return {"ok": False, "fehler": f"{k.beschreibung} kommt aus TeX Live: „tlmgr install {k.ctan or k.name}“."}
    ordner = (ziel or klassen_ordner()) / k.name
    tmp = ordner.with_name(ordner.name + ".neu")
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir(parents=True)
    geladen, quellen, fehler = [], [], []
    for url in k.urls + [u for u in _links_von_seite(k) if u not in k.urls]:
        if all((tmp / d).exists() for d in k.dateien):
            break
        try:
            daten, kopf = _laden(url)
        except Exception as e:
            fehler.append(f"{url}: {e}")
            continue
        if daten[:2] == b"PK":                      # ZIP: nur TeX-Dateien flach übernehmen
            with zipfile.ZipFile(io.BytesIO(daten)) as z:
                for info in z.infolist():
                    n = _sicherer_name(info.filename)
                    if info.is_dir() or not n or not re.search(k.zip_muster, n):
                        continue
                    if info.file_size > 8 * 1024 * 1024:
                        continue
                    (tmp / n).write_bytes(z.read(info))
                    geladen.append(n)
        else:
            n = _sicherer_name(urllib.request.urlparse(kopf.get("url_endgueltig") or url).path)
            if not n or not re.search(k.zip_muster, n):
                fehler.append(f"{url}: keine TeX-Datei")
                continue
            (tmp / n).write_bytes(daten)
            geladen.append(n)
        quellen.append({"url": url, "sha256": hashlib.sha256(daten).hexdigest(), **kopf})
    fehlend = [d for d in k.dateien if not (tmp / d).exists()]
    if fehlend:
        shutil.rmtree(tmp, ignore_errors=True)
        return {"ok": False, "fehler": "Nicht gefunden: " + ", ".join(fehlend) + ". Lade die Dateien von "
                f"{k.seite} und lege sie in {ordner} ab.", "details": fehler}
    q = {"name": k.name, "seite": k.seite, "geladen_am": datetime.now(timezone.utc).isoformat(timespec="seconds"),
         "url": quellen[0]["url"] if quellen else None, "etag": quellen[0].get("etag") if quellen else None,
         "last_modified": quellen[0].get("last_modified") if quellen else None, "quellen": quellen,
         "version": version_aus_datei(tmp / k.dateien[0])}
    (tmp / "quelle.json").write_text(json.dumps(q, ensure_ascii=False, indent=1), "utf-8")
    shutil.rmtree(ordner, ignore_errors=True)
    tmp.rename(ordner)
    return {"ok": True, "ordner": str(ordner), "dateien": sorted(set(geladen)), "quelle": q}


def suchpfade(namen: list[str]) -> list[Path]:
    """Ordner nachgeladener Klassen (für TEXINPUTS beim Kompilieren)."""
    return [klassen_ordner() / n for n in namen if (klassen_ordner() / n).is_dir()]
