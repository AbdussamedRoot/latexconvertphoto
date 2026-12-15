"""Eigene Vorlagen: .cls-, .sty- oder .tex-Dateien hochladen und wie eingebaute Vorlagen benutzen.

* .tex: Die Präambel (alles vor ``\\begin{document}``) wird übernommen, der Inhalt kommt von dir.
* .cls: ``\\documentclass{<name>}`` mit dieser Klasse.
* .sty: ``article`` mit ``\\usepackage{<name>}``.
Danach wird die Vorlage sofort mit dem Beispielinhalt kompiliert; Fehler kommen auf Deutsch zurück.
"""
from __future__ import annotations

import json
import re
import shutil
import tempfile
from pathlib import Path
from typing import Optional

from ..dokument import Layout
from .beispiel import beispiel_dokument
from .katalog import Vorlage, eigene_ordner
from .kompilieren import kompilieren
from .rendern import rendern

ERLAUBT = {".tex", ".cls", ".sty", ".bst", ".clo", ".cfg", ".png", ".jpg", ".jpeg", ".pdf", ".eps"}

REST = r"""
\usepackage{amsmath,amssymb,graphicx,xcolor}
((* include "befehle.tex.j2" *))
\title{((( m.titel|tex )))}
\author{((( m.autoren|map(attribute='name')|map('tex')|join(' \\and ') )))}
\date{((( m.datum|tex if m.datum else '\\today' )))}

\begin{document}
\maketitle
((* if m.abstract *))
\ifcsname abstract\endcsname
\begin{abstract}
((( m.abstract|tex )))
\end{abstract}
\fi
((* endif *))

((( koerper )))
((* include "schluss.tex.j2" *))

\end{document}
"""


def _slug(name: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", name.lower().replace("ä", "ae").replace("ö", "oe").replace("ü", "ue")
               .replace("ß", "ss")).strip("-")
    return s or "vorlage"


def eigene_vorlage_anlegen(dateien: list[Path], name: str, *, vid: Optional[str] = None) -> dict:
    dateien = [Path(d) for d in dateien]
    unbekannt = [d.name for d in dateien if d.suffix.lower() not in ERLAUBT]
    if unbekannt:
        return {"ok": False, "fehler": "Diese Dateitypen sind nicht erlaubt: " + ", ".join(unbekannt)}
    basis = eigene_ordner()
    vid = vid or "eigen-" + _slug(name)
    ordner = basis / vid
    n = 2
    while ordner.exists():
        ordner = basis / f"{vid}-{n}"
        n += 1
    ordner.mkdir(parents=True)
    kopiert = []
    for d in dateien:
        ziel = ordner / re.sub(r"[^A-Za-z0-9._+-]", "_", d.name)
        shutil.copyfile(d, ziel)
        kopiert.append(ziel.name)
    tex = [d for d in dateien if d.suffix.lower() == ".tex"]
    cls = [d for d in dateien if d.suffix.lower() == ".cls"]
    sty = [d for d in dateien if d.suffix.lower() == ".sty"]
    hinweise = []
    if tex:
        quelle = tex[0].read_text("utf-8", errors="replace")
        i = quelle.find("\\begin{document}")
        praeambel = quelle[:i] if i >= 0 else quelle
        if "\\documentclass" not in praeambel:
            shutil.rmtree(ordner)
            return {"ok": False, "fehler": "In der .tex-Datei fehlt \\documentclass."}
        kopf = "((* raw *))" + praeambel.rstrip() + "\n((* endraw *))"
        hinweise.append("Aus der .tex-Datei wird nur die Präambel benutzt; der Inhalt kommt aus deinen Notizen.")
    elif cls:
        kopf = "\\documentclass{" + cls[0].stem + "}\n\\usepackage[T1]{fontenc}"
    elif sty:
        kopf = ("\\documentclass[11pt,a4paper]{article}\n\\usepackage[T1]{fontenc}\n\\usepackage{" + sty[0].stem + "}")
    else:
        shutil.rmtree(ordner)
        return {"ok": False, "fehler": "Bitte eine .tex-, .cls- oder .sty-Datei hochladen."}
    engine = "lualatex" if re.search(r"\\usepackage(\[[^]]*\])?\{(fontspec|unicode-math)\}", kopf) else "pdflatex"
    (ordner / "main.tex.j2").write_text(kopf + "\n" + REST.lstrip("\n"), "utf-8")
    manifest = {"id": ordner.name, "name": name, "kategorie": "eigen", "beschreibung": "Eigene Vorlage",
                "stil": "artikel", "beispiel": "artikel", "beispiel_sprache": "de", "engine": engine,
                "klassen": [], "dateien": [k for k in kopiert if not k.endswith(".tex")],
                "optionen": {"sprache": {"name": "Sprache", "werte": ["de", "en"], "standard": "de"},
                             "nummerieren": {"name": "Gleichungen nummerieren", "werte": [True, False], "standard": True}},
                "felder": {"pflicht": ["titel"], "optional": ["autoren", "abstract", "datum", "danksagung",
                                                              "ki_erklaerung"], "autor": ["name"]}}
    (ordner / "vorlage.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=1), "utf-8")
    v = Vorlage(ordner.name, ordner, manifest, eigene=True)
    with tempfile.TemporaryDirectory(prefix="n2p-eigen-") as td:
        p = rendern(beispiel_dokument("de", "artikel"), Layout(v.id), Path(td), vorlage=v)
        erg = kompilieren(Path(td), engine=p.engine)
    manifest["geprueft"] = erg.ok
    (ordner / "vorlage.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=1), "utf-8")
    return {"ok": erg.ok, "id": v.id, "ordner": str(ordner), "hinweise": hinweise,
            "meldungen": [{"art": m.art, "zeile": m.zeile, "erklaerung": m.erklaerung, "text": m.text}
                          for m in erg.meldungen[:10]]}
