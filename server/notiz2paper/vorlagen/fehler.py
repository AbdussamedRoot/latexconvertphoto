"""LaTeX-Meldungen aus der .log-Datei lesen und auf Deutsch erklären.

Jede Meldung bekommt, wenn möglich, Zeile und Block (über die ``%% nzp:block``-Kommentare in
main.tex). Damit kann die App direkt zur Stelle im Code und im Foto springen.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Optional


@dataclass
class Meldung:
    art: str                    # fehler | warnung
    text: str                   # Originalmeldung von LaTeX
    erklaerung: str             # deutsche Erklärung mit Tipp
    zeile: Optional[int] = None
    datei: Optional[str] = None
    block: Optional[str] = None


# (Muster, Erklärung). In der Erklärung werden {0}, {1} … durch die Gruppen des Musters ersetzt.
FEHLER = [
    (r"Undefined control sequence", "Unbekannter Befehl{cmd}. Meist ist es ein Tippfehler, oder das nötige Paket fehlt."),
    (r"Missing \$ inserted", "Ein Mathe-Zeichen (zum Beispiel ^, _ oder \\alpha) steht im Text statt in einer Formel, "
                             "oder eine Formel wurde nicht geschlossen. Setze es in $…$."),
    (r"Missing \} inserted", "Eine geschweifte Klammer } fehlt. Prüfe, ob jede { geschlossen wird."),
    (r"Missing \{ inserted", "Eine geschweifte Klammer { fehlt."),
    (r"Extra \}, or forgotten (\S+)", "Eine Klammer } ist zu viel, oder {0} fehlt."),
    (r"Too many \}'s", "Es gibt mehr } als {. Eine Klammer ist zu viel."),
    (r"Extra alignment tab has been changed to \\cr", "In einer Zeile stehen zu viele &-Zeichen (in align oder einer Tabelle)."),
    (r"Misplaced alignment tab character &", "Ein &-Zeichen steht außerhalb von align oder einer Tabelle. Im Text schreibt man \\&."),
    (r"LaTeX Error: File `([^']+)' not found", "Die Datei {0} fehlt. Bei einer Klasse oder einem Paket: unter „Klassen“ "
                                               "nachladen oder TeX Live ergänzen. Bei einem Bild: Datei prüfen."),
    (r"LaTeX Error: Environment (\S+) undefined", "Die Umgebung {0} ist unbekannt. Meist ist es ein Tippfehler, oder ein Paket fehlt."),
    (r"LaTeX Error: \\begin\{([^}]+)\} on input line (\d+) ended by \\end\{([^}]+)\}",
     "\\begin{{{0}}} aus Zeile {1} wird mit \\end{{{2}}} geschlossen. Eine Umgebung ist nicht richtig geschlossen."),
    (r"LaTeX Error: \\begin\{document\} ended by \\end\{([^}]+)\}", "Ein \\end{{{0}}} ist zu viel."),
    (r"Double superscript", "Doppelter Exponent: schreibe x^{a^b} oder {x^a}^b."),
    (r"Double subscript", "Doppelter Index: schreibe x_{ab} oder x_{a_b}."),
    (r"Paragraph ended before (\S+) was complete", "Bei {0} fehlt eine schließende Klammer }, oder es steht eine Leerzeile mitten im Befehl."),
    (r"Display math should end with \$\$", "Eine abgesetzte Formel ist falsch beendet."),
    (r"Illegal parameter number in definition", "Ein #-Zeichen steht im Text. Schreibe \\#."),
    (r"Missing \\begin\{document\}", "Vor \\begin{document} steht Text. Der Fehler liegt in der Vorlage."),
    (r"Unicode character (.) \(U\+([0-9A-F]+)\)", "Das Zeichen {0} (U+{1}) kann pdfLaTeX nicht setzen. Schreibe es als "
                                                  "LaTeX-Befehl, zum Beispiel \\alpha statt α."),
    (r"Option clash for package (\S+)", "Das Paket {0} wird zweimal mit verschiedenen Optionen geladen."),
    (r"Dimension too large", "Eine Größe ist zu groß, zum Beispiel ein riesiges Bild oder eine falsche Breite."),
    (r"TeX capacity exceeded", "Der Speicher von TeX ist voll. Meist liegt eine Endlosschleife vor, etwa ein Befehl, der sich selbst aufruft."),
    (r"Emergency stop", "LaTeX hat wegen eines früheren Fehlers abgebrochen. Behebe zuerst den ersten Fehler."),
    (r"Command (\S+) already defined", "Der Befehl {0} ist schon definiert (doppelte Definition)."),
    (r"Can be used only in preamble", "Ein Befehl gehört vor \\begin{document} (in die Präambel)."),
    (r"Lonely \\item", "\\item steht außerhalb einer Liste (itemize/enumerate)."),
    (r"Something's wrong--perhaps a missing \\item", "In einer Liste fehlt \\item, oder eine Umgebung steht falsch."),
    (r"There's no line here to end", "\\\\ steht an einer Stelle, an der keine Zeile zu beenden ist (z. B. am Absatzanfang)."),
    (r"Bad math environment delimiter", "Eine Formel ist falsch begrenzt: \\[ oder \\( ohne Gegenstück."),
    (r"Argument of (\S+) has an extra \}", "Bei {0} ist eine Klammer } zu viel."),
]
WARNUNGEN = [
    (r"Citation [`']([^']+)' on page \d+ undefined", "Die Literaturstelle „{0}“ fehlt im Literaturverzeichnis."),
    (r"Reference [`']([^']+)' on page \d+ undefined", "Der Verweis auf „{0}“ geht ins Leere: das Label gibt es nicht."),
    (r"Label [`']([^']+)' multiply defined", "Das Label „{0}“ kommt doppelt vor."),
    (r"Overfull \\hbox \((\d+)\.?\d*pt too wide\) (?:in paragraph|detected) at lines? (\d+)",
     "Eine Zeile ragt {0} pt über den Rand (Zeile {1}). Bei Formeln hilft ein Umbruch mit align."),
]
BIBTEX = [
    (r"I didn't find a database entry for \"([^\"]+)\"", "Zur Literaturstelle „{0}“ gibt es keinen Eintrag in literatur.bib."),
    (r"I couldn't open database file (\S+)", "Die Literaturdatei {0} fehlt."),
]

_ORT = re.compile(r"^(\.?/?[^:\n]+\.tex):(\d+): (.*)$")
_BLOCK = re.compile(r"^%% nzp:block (\S+)")


def _block_fuer_zeile(tex_zeilen: list[str], zeile: Optional[int]) -> Optional[str]:
    if not zeile:
        return None
    for i in range(min(zeile, len(tex_zeilen)) - 1, -1, -1):
        m = _BLOCK.match(tex_zeilen[i])
        if m:
            return m.group(1)
        if tex_zeilen[i].startswith("%% nzp:abschnitt"):
            return None
    return None


def _erklaere(text: str, tabelle) -> Optional[str]:
    for muster, erkl in tabelle:
        m = re.search(muster, text)
        if m:
            return erkl.format(*m.groups(), cmd="{cmd}")
    return None


def meldungen(log: str, tex: str = "", blg: str = "", *, overfull_ab_pt: float = 8.0) -> list[Meldung]:
    zeilen_tex = tex.splitlines()
    out: list[Meldung] = []
    log_zeilen = log.splitlines()
    gesehen = set()
    for i, z in enumerate(log_zeilen):
        m = _ORT.match(z)
        if m or z.startswith("! "):
            datei, nr, text = (m.group(1), int(m.group(2)), m.group(3)) if m else (None, None, z[2:])
            if nr is None:   # Zeilennummer steht bei „! …“-Meldungen in der Folgezeile „l.123 …“
                for z2 in log_zeilen[i + 1:i + 12]:
                    mm = re.match(r"l\.(\d+)", z2)
                    if mm:
                        nr = int(mm.group(1))
                        break
            erkl = _erklaere(text, FEHLER)
            if erkl is None:
                erkl = "LaTeX meldet einen Fehler. Prüfe die markierte Stelle."
            if "{cmd}" in erkl:
                cmd = ""
                for z2 in log_zeilen[i + 1:i + 6]:
                    mm = re.search(r"(\\[A-Za-z@]+)\s*$", z2)
                    if mm:
                        cmd = " " + mm.group(1)
                        break
                erkl = erkl.replace("{cmd}", cmd)
            key = (text, nr)
            if key in gesehen:
                continue
            gesehen.add(key)
            out.append(Meldung("fehler", text.strip(), erkl, nr, datei, _block_fuer_zeile(zeilen_tex, nr)))
            continue
        if "Warning" in z or z.startswith("Overfull"):
            text = z
            if z.startswith("Overfull"):
                mm = re.search(r"\((\d+\.?\d*)pt too wide", z)
                if not mm or float(mm.group(1)) < overfull_ab_pt:
                    continue
            erkl = _erklaere(text, WARNUNGEN)
            if erkl:
                nr = None
                mm = re.search(r"at lines? (\d+)", z) or re.search(r"input line (\d+)", z)
                if mm:
                    nr = int(mm.group(1))
                key = (erkl, nr)
                if key not in gesehen:
                    gesehen.add(key)
                    out.append(Meldung("warnung", text.strip(), erkl, nr, None, _block_fuer_zeile(zeilen_tex, nr)))
    for z in blg.splitlines():
        erkl = _erklaere(z, BIBTEX)
        if erkl and (z, None) not in gesehen:
            gesehen.add((z, None))
            out.append(Meldung("warnung", z.strip(), erkl))
    return out
