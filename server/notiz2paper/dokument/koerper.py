"""Setzt den Inhalt (Abschnitte und Blöcke) als LaTeX, unabhängig von der Vorlage.

Das Aussehen steckt in semantischen Befehlen, die jede Vorlage selbst definieren kann:
``\\nzpbox`` (eingerahmtes Ergebnis), ``\\nzpergaenzung`` (Ergänzung, im Lernskript [E]),
``\\nzprandnotiz``, die Kästen ``nzpdefinition`` … ``nzploesung`` sowie die Markierungen
``\\nzpunsicher``/``\\nzpunleserlich``. Vor jedem Block steht ``%% nzp:block <id>``, damit
Fehlermeldungen und Klicks im PDF dem Block (und damit der Stelle im Foto) zugeordnet werden.

Drei Satzarten: ``artikel`` (Fließtext), ``folien`` (Beamer-Frames) und ``poster`` (tikzposter-Blöcke).
"""
from __future__ import annotations

import re
from typing import Callable, Optional

from ..recognize.assemble import _align_line, convert_markers
from ..recognize.render import is_safe_latex
from .modell import Abschnitt, Block

TEXTE = {
    "de": {
        "definition": "Definition", "satz": "Satz", "beweis": "Beweis", "merke": "Merke", "beispiel": "Beispiel",
        "bemerkung": "Bemerkung", "aufgabe": "Aufgabe", "loesung": "Lösung",
        "einleitung": "Einleitung", "setup": "Setup", "rechnung": "Rechnung", "ergebnisse": "Ergebnisse",
        "diskussion": "Diskussion", "anhang": "Anhang", "frei": "Abschnitt", "forts": "Forts.",
        "abstract": "Zusammenfassung", "schluesselwoerter": "Schlüsselwörter", "danksagung": "Danksagung",
        "foerderung": "Förderung", "daten": "Verfügbarkeit der Daten", "ki": "Erklärung zur Nutzung von KI",
        "literatur": "Literatur", "unleserlich": "unleserlich", "entfernt": "Inhalt entfernt: nicht erlaubter LaTeX-Befehl",
    },
    "en": {
        "definition": "Definition", "satz": "Theorem", "beweis": "Proof", "merke": "Note", "beispiel": "Example",
        "bemerkung": "Remark", "aufgabe": "Exercise", "loesung": "Solution",
        "einleitung": "Introduction", "setup": "Setup", "rechnung": "Calculation", "ergebnisse": "Results",
        "diskussion": "Discussion", "anhang": "Appendix", "frei": "Section", "forts": "cont.",
        "abstract": "Abstract", "schluesselwoerter": "Keywords", "danksagung": "Acknowledgments",
        "foerderung": "Funding", "daten": "Data availability", "ki": "Statement on the use of AI",
        "literatur": "References", "unleserlich": "illegible", "entfernt": "content removed: LaTeX command not allowed",
    },
}

_SPEZIAL = {"\\": r"\textbackslash{}", "&": r"\&", "%": r"\%", "#": r"\#", "_": r"\_", "{": r"\{",
            "}": r"\}", "~": r"\textasciitilde{}", "^": r"\textasciicircum{}"}
_MATHE = re.compile(r"(?<!\\)(\$[^$]+\$)")
_LABEL_WEG = re.compile(r"[^A-Za-z0-9:._-]")


def tex_text(s: Optional[str]) -> str:
    """Freitext (Titel, Namen, Abstract …) für LaTeX: Sonderzeichen maskieren, ``$...$`` bleibt Mathe."""
    if not s:
        return ""
    out = []
    for i, t in enumerate(_MATHE.split(s)):
        if i % 2 == 1 and is_safe_latex(t):
            out.append(t)
        else:
            out.append("".join(_SPEZIAL.get(c, c) for c in t).replace("$", r"\$"))
    return "".join(out)


def label_tex(label: Optional[str]) -> str:
    return "\\label{" + _LABEL_WEG.sub("", label) + "}" if label else ""


def _gewicht(b: Block) -> float:
    """Ungefährer Platzbedarf (für Folien- und Posteraufteilung)."""
    if b.art == "text":
        return 0.8 + len(b.inhalt) / 260
    if b.art == "formel":
        return 1.2
    if b.art == "herleitung":
        return 0.4 + 0.8 * max(1, len(b.zeilen))
    if b.art == "bild":
        return 3.5
    if b.art == "kasten":
        return 0.8 + sum(_gewicht(k) for k in b.kinder) + (len(b.inhalt) / 260 if b.inhalt else 0)
    return 0.4


class Koerper:
    def __init__(self, sprache: str = "de", stil: str = "artikel", *,
                 bildpfad: Optional[Callable[[str], str]] = None, nummerieren: bool = True,
                 ohne_kasten: tuple[str, ...] = (), bilder_fest: bool = False) -> None:
        self.sprache = sprache if sprache in TEXTE else "de"
        self.t = TEXTE[self.sprache]
        self.stil = stil
        self.bildpfad = bildpfad or (lambda p: p)
        self.nummerieren = nummerieren
        self.ohne_kasten = set(ohne_kasten)
        self.bilder_fest = bilder_fest      # True: Bilder nicht als Gleitobjekt (z. B. in multicols)
        self.warnungen: list[str] = []

    # ------------------------------------------------------------------ Blöcke
    def _pruefe(self, b: Block, *texte: str) -> bool:
        if all(is_safe_latex(t) for t in texte if t):
            return True
        self.warnungen.append(f"Block {b.id or '?'}: {self.t['entfernt']}")
        return False

    def _todo_falls_unleserlich(self, *texte: str) -> str:
        return "\\todo{" + self.t["unleserlich"] + "}\n" if any("\\unleserlich" in (t or "") for t in texte) else ""

    def block(self, b: Block) -> str:
        if b.art == "kasten" and b.typ in self.ohne_kasten:
            return ""
        kopf = f"%% nzp:block {b.id}\n" if b.id else ""
        if not self._pruefe(b, b.inhalt, *b.zeilen, b.unterschrift, b.titel):
            return kopf + "\\todo{" + self.t["entfernt"] + "}\n\n"
        return kopf + self._block(b)

    def _block(self, b: Block) -> str:
        if b.art == "text":
            s = convert_markers(b.inhalt.strip(), text_mode=True)
            if b.ergaenzung:
                s = "\\nzpergaenzung{" + s + "}"
            return s + "\n" + self._todo_falls_unleserlich(b.inhalt) + "\n"
        if b.art == "formel":
            body = convert_markers(b.inhalt.strip())
            if b.eingerahmt:
                body = "\\nzpbox{" + body + "}"
            env = "equation" if (b.nummeriert and self.nummerieren) else "equation*"
            lab = label_tex(b.label) if env == "equation" else ""
            return (f"\\begin{{{env}}}{lab}\n  {body}\n\\end{{{env}}}\n"
                    + self._todo_falls_unleserlich(b.inhalt) + "\n")
        if b.art == "herleitung":
            zeilen = [convert_markers(z.strip()) for z in b.zeilen if z.strip()]
            if not zeilen:
                return ""
            if b.eingerahmt:
                zeilen[-1] = "\\nzpbox{" + zeilen[-1] + "}"
            zeilen = [z if "&" in z else _align_line(z) for z in zeilen]
            num = b.nummeriert and self.nummerieren
            env = "align" if num else "align*"
            if num:   # nur die letzte Zeile bekommt eine Nummer
                zeilen = [z + " \\notag" for z in zeilen[:-1]] + [zeilen[-1] + label_tex(b.label)]
            return (f"\\begin{{{env}}}\n  " + " \\\\\n  ".join(zeilen) + f"\n\\end{{{env}}}\n"
                    + self._todo_falls_unleserlich(*b.zeilen) + "\n")
        if b.art == "bild":
            return self._bild(b)
        if b.art == "kasten":
            innen = "".join(self.block(k) for k in b.kinder)
            if b.inhalt.strip():
                innen = convert_markers(b.inhalt.strip(), text_mode=True) + "\n" + innen
            return (f"\\begin{{nzp{b.typ}}}{{{tex_text(b.titel)}}}\n{innen.rstrip()}\n\\end{{nzp{b.typ}}}\n"
                    + self._todo_falls_unleserlich(b.inhalt) + "\n")
        if b.art == "todo":
            return "\\todo{" + tex_text(b.inhalt or self.t["unleserlich"]) + "}\n\n"
        if b.art == "roh":
            return b.inhalt.rstrip() + "\n\n"
        if b.art == "randnotiz":
            return "\\nzprandnotiz{" + convert_markers(b.inhalt.strip(), text_mode=True) + "}\n\n"
        return ""

    def _bild(self, b: Block) -> str:
        if not b.pfad:
            return "% Skizze ohne Bilddatei\n\n"
        pfad = self.bildpfad(b.pfad)
        cap = convert_markers(b.unterschrift.strip(), text_mode=True)
        breite = min(max(b.breite, 0.1), 1.0)
        if self.stil == "folien":     # Beamer: figure gleitet nicht, Nummer und Label funktionieren
            s = ("\\begin{figure}\n  \\centering\n  \\includegraphics[width=" + f"{breite:.2f}"
                 + "\\linewidth,height=0.5\\textheight,keepaspectratio]{" + pfad + "}\n")
            if cap:
                s += "  \\caption{" + cap + "}" + label_tex(b.label) + "\n"
            return s + "\\end{figure}\n\n"
        if self.bilder_fest:          # z. B. in multicols: kein Gleitobjekt
            s = "\\begin{center}\n  \\includegraphics[width=" + f"{breite:.2f}" + "\\linewidth]{" + pfad + "}\n"
            if cap:
                s += "\n  {\\small " + cap + "}\n"
            return s + "\\end{center}\n\n"
        if self.stil == "poster":
            return ("\\begin{tikzfigure}" + (f"[{cap}]" if cap else "") + "\n  \\includegraphics[width="
                    + f"{breite:.2f}" + "\\linewidth]{" + pfad + "}\n" + label_tex(b.label) + "\n\\end{tikzfigure}\n\n")
        s = "\\begin{figure}[htbp]\n  \\centering\n  \\includegraphics[width=" + f"{breite:.2f}" + "\\linewidth]{" + pfad + "}\n"
        if cap:
            s += "  \\caption{" + cap + "}" + label_tex(b.label) + "\n"
        return s + "\\end{figure}\n\n"

    # ------------------------------------------------------------------ Abschnitte
    def titel(self, a: Abschnitt) -> str:
        return tex_text(a.titel) if a.titel.strip() else self.t.get(a.art, self.t["frei"])

    def artikel(self, abschnitte: list[Abschnitt]) -> tuple[str, str]:
        """(Hauptteil, Anhang) – Anhang-Abschnitte werden getrennt gesetzt (nach ``\\appendix``)."""
        haupt, anhang = [], []
        for a in abschnitte:
            ziel = anhang if a.art == "anhang" else haupt
            kopf = f"%% nzp:abschnitt {a.id}\n" if a.id else ""
            ziel.append(kopf + "\\section{" + self.titel(a) + "}" + label_tex(a.label) + "\n\n"
                        + "".join(self.block(b) for b in a.bloecke))
        return "".join(haupt).rstrip() + "\n", "".join(anhang).rstrip() + "\n" if anhang else ""

    def folien(self, abschnitte: list[Abschnitt], grenze: float = 5.5) -> str:
        out: list[str] = []
        anhang_begonnen = False
        for a in abschnitte:
            if a.art == "anhang" and not anhang_begonnen:
                out.append("\\appendix\n")
                anhang_begonnen = True
            titel = self.titel(a)
            out.append(f"%% nzp:abschnitt {a.id}\n\\section{{{titel}}}\n")
            stuecke: list[list[Block]] = [[]]
            last = 0.0
            for b in a.bloecke:
                g = _gewicht(b)
                if stuecke[-1] and last + g > grenze:
                    stuecke.append([])
                    last = 0.0
                stuecke[-1].append(b)
                last += g
            for k, teil in enumerate(stuecke):
                if not teil:
                    continue
                ft = titel + (f" ({self.t['forts']})" if k else "")
                out.append("\\begin{frame}[t]{" + ft + "}\n" + "".join(self.block(b) for b in teil).rstrip()
                           + "\n\\end{frame}\n\n")
        return "".join(out)

    def poster(self, abschnitte: list[Abschnitt], spalten: int = 2) -> str:
        abschnitte = [a for a in abschnitte if a.bloecke]
        gewichte = [sum(_gewicht(b) for b in a.bloecke) + 1.0 for a in abschnitte]
        ziel = sum(gewichte) / max(1, spalten)
        cols: list[list[Abschnitt]] = [[]]
        acc = 0.0
        for a, g in zip(abschnitte, gewichte):
            if cols[-1] and acc + g / 2 > ziel and len(cols) < spalten:
                cols.append([])
                acc = 0.0
            cols[-1].append(a)
            acc += g
        out = ["\\begin{columns}\n"]
        for col in cols:
            out.append(f"\\column{{{1 / len(cols):.4f}}}\n")
            for a in col:
                inhalt = "".join(self.block(b) for b in a.bloecke).rstrip()
                out.append(f"%% nzp:abschnitt {a.id}\n\\block{{{self.titel(a)}}}{{\n{inhalt}\n}}\n\n")
        out.append("\\end{columns}\n")
        return "".join(out)
