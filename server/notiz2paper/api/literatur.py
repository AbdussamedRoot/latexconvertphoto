"""Literatur: arXiv-Nummer, DOI oder INSPIRE-Schlüssel -> BibTeX von INSPIRE-HEP.

Es wird nur die Kennung an INSPIRE geschickt (keine Fotos, keine Texte aus dem Projekt).
"""
from __future__ import annotations

import re
import urllib.error
import urllib.parse
import urllib.request

INSPIRE = "https://inspirehep.net/api/literature"
_ARXIV_NEU = re.compile(r"^(?:arxiv:)?\s*(\d{4}\.\d{4,5})(v\d+)?$", re.I)
_ARXIV_ALT = re.compile(r"^(?:arxiv:)?\s*([a-z\-]+(?:\.[a-z]{2})?/\d{7})(v\d+)?$", re.I)
_DOI = re.compile(r"^(?:doi:\s*|https?://(?:dx\.)?doi\.org/)?(10\.\d{4,9}/\S+)$", re.I)
_TEXKEY = re.compile(r"^[A-Za-z][A-Za-z\-'.]*:\d{4}[a-z]{2,3}$")


class LiteraturFehler(RuntimeError):
    pass


def abfrage(kennung: str) -> tuple[str, str]:
    """(Art, INSPIRE-Suchanfrage) für eine Kennung."""
    k = (kennung or "").strip()
    k = re.sub(r"^https?://arxiv\.org/(?:abs|pdf)/", "", k, flags=re.I).removesuffix(".pdf")
    if m := _ARXIV_NEU.match(k) or _ARXIV_ALT.match(k):
        return "arxiv", f"arxiv:{m.group(1)}"
    if m := _DOI.match(k):
        return "doi", f'doi:"{m.group(1)}"'
    if _TEXKEY.match(k):
        return "texkey", f"texkey {k}"
    raise LiteraturFehler("Unbekanntes Format. Erlaubt sind arXiv-Nummer (z. B. 2101.01234), DOI "
                          "(z. B. 10.1103/PhysRevLett.30.71) oder INSPIRE-Schlüssel (z. B. Smarr:1972kt).")


def bibtex_holen(kennung: str, *, timeout: float = 20.0) -> dict:
    art, q = abfrage(kennung)
    url = f"{INSPIRE}?{urllib.parse.urlencode({'q': q, 'format': 'bibtex', 'size': 1})}"
    req = urllib.request.Request(url, headers={"User-Agent": "Notiz2Paper/0.1 (Literaturabfrage)",
                                               "Accept": "application/x-bibtex"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            text = r.read().decode("utf-8", errors="replace").strip()
    except urllib.error.HTTPError as e:
        raise LiteraturFehler(f"INSPIRE antwortet mit Fehler {e.code}.") from e
    except (urllib.error.URLError, TimeoutError) as e:
        raise LiteraturFehler("INSPIRE ist nicht erreichbar – besteht eine Internetverbindung am PC?") from e
    if not text.startswith("@"):
        raise LiteraturFehler(f"Für „{kennung}“ wurde bei INSPIRE nichts gefunden.")
    m = re.match(r"@\w+\{([^,]+),", text)
    return {"art": art, "schluessel": m.group(1).strip() if m else "", "bibtex": text + "\n"}


def eintrag_einfuegen(literatur: str, bibtex: str) -> tuple[str, bool]:
    """Fügt einen BibTeX-Eintrag hinzu, wenn der Schlüssel noch fehlt. (neuer Text, hinzugefügt?)"""
    m = re.match(r"\s*@\w+\{([^,]+),", bibtex)
    if m and re.search(r"@\w+\{" + re.escape(m.group(1).strip()) + r"\s*,", literatur or ""):
        return literatur, False
    return ((literatur or "").rstrip() + "\n\n" + bibtex.strip() + "\n").lstrip(), True
