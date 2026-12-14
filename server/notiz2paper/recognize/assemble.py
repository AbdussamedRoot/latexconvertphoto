"""Erkannte Elemente → LaTeX-Quelltext.

Unsicherheiten bleiben sichtbar: ``\\unleserlich`` wird zu ``\\nzpunleserlich`` (+ ``\\todo``),
``\\unsicher{a}{b}`` zu ``\\nzpunsicher{a}{b}`` (beide Lesarten farbig). Nichts wird
„geglättet“ oder ergänzt.
"""
from __future__ import annotations

import re
from typing import Iterable, Optional

from ..types import Item
from .pipeline import order_items

N2P_PREAMBLE = r"""% --- Notiz2Paper: Markierungen für unsichere Stellen ---
\usepackage{xcolor}
\usepackage[colorinlistoftodos,german]{todonotes}
\newcommand{\nzpunleserlich}{\ifmmode\boxed{\textcolor{red}{?}}\else\fbox{\textcolor{red}{?}}\fi}
\newcommand{\nzpunsicher}[2]{\textcolor{orange}{#1}\textcolor{gray}{\,[#2]}}
\newcommand{\nzppruefen}[1]{}% Ampel-Kommentar (unsichtbar im PDF)
"""

_REL = re.compile(r"(?<![\\{])(=|\\leq|\\geq|\\approx|\\equiv|<|>)")


def _brace_arg(s: str, i: int) -> tuple[str, int] | None:
    """Liest ein {…}-Argument ab Position i (Leerzeichen davor erlaubt); (Inhalt, Ende) oder None."""
    while i < len(s) and s[i] == " ":
        i += 1
    if i >= len(s) or s[i] != "{":
        return None
    depth = 0
    for j in range(i, len(s)):
        if s[j] == "{" and (j == 0 or s[j - 1] != "\\"):
            depth += 1
        elif s[j] == "}" and s[j - 1] != "\\":
            depth -= 1
            if depth == 0:
                return s[i + 1:j], j + 1
    return None


_MATHY = re.compile(r"\\[A-Za-z]+|[\^_]")


def convert_markers(latex: str, *, text_mode: bool = False) -> str:
    """\\unleserlich → \\nzpunleserlich, \\unsicher{a}{b} → \\nzpunsicher{a}{b}.

    Im Text-Modus werden Lesarten mit Mathe-Befehlen (außerhalb von $…$) in $…$ gesetzt,
    damit das Dokument auch dann kompiliert, wenn eine Lesart z. B. ``\\nu`` ist.
    """
    out: list[str] = []
    i, in_math = 0, False
    s = latex
    while i < len(s):
        if s[i] == "$" and (i == 0 or s[i - 1] != "\\"):
            in_math = not in_math
            out.append("$")
            i += 1
            continue
        if s.startswith("\\unleserlich", i):
            out.append("\\nzpunleserlich ")
            i += len("\\unleserlich")
            continue
        if s.startswith("\\unsicher", i) and not s[i + len("\\unsicher"):i + len("\\unsicher") + 1].isalpha():
            a = _brace_arg(s, i + len("\\unsicher"))
            b = _brace_arg(s, a[1]) if a else None
            if a and b:
                x, y = convert_markers(a[0], text_mode=False), convert_markers(b[0], text_mode=False)
                if text_mode and not in_math:
                    x = f"${x}$" if _MATHY.search(x) else x
                    y = f"${y}$" if _MATHY.search(y) else y
                out.append("\\nzpunsicher{" + x + "}{" + y + "}")
                i = b[1]
                continue
            out.append("\\nzpunsicher")
            i += len("\\unsicher")
            continue
        out.append(s[i])
        i += 1
    return "".join(out)


def _align_line(latex: str) -> str:
    """Setzt das Ausrichtungszeichen & vor das erste Relationszeichen auf oberster Ebene."""
    depth = 0
    i = 0
    while i < len(latex):
        c = latex[i]
        if c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
        elif depth == 0:
            m = _REL.match(latex, i)
            if m and (i == 0 or latex[i - 1] != "\\"):
                return latex[:i] + "&" + latex[i:]
        i += 1
    return "&" + latex


def _has_illegible(items: Iterable[Item]) -> bool:
    return any("\\unleserlich" in it.latex for it in items)


def page_to_tex(items: list[Item], *, label: Optional[str] = None, numbered: bool = True,
                comments: bool = True) -> str:
    ordered = order_items(items)
    out: list[str] = []
    if label:
        out.append(f"% ---------------- {label} ----------------")
    i = 0
    text_buf: list[str] = []

    def flush_text() -> None:
        if text_buf:
            out.append("\n".join(text_buf))
            out.append("")
            text_buf.clear()

    while i < len(ordered):
        it = ordered[i]
        tag = f"\\nzppruefen{{{it.confidence}}}" if comments and it.confidence != "gruen" else ""
        if it.kind == "durchgestrichen":
            if comments:
                flush_text()
                out.append("% durchgestrichen (ignoriert): " + " ".join(it.latex.split()))
            i += 1
            continue
        if it.kind == "skizze":
            flush_text()
            if it.crop_path:
                path = it.crop_path.replace("\\", "/")
                out += ["\\begin{center}", f"  \\includegraphics[width=0.6\\linewidth]{{{path}}}", "\\end{center}", ""]
            else:
                out.append("% SKIZZE")
            i += 1
            continue
        if it.kind in ("text",):
            line = convert_markers(it.latex, text_mode=True)
            text_buf.append(line + (f" {tag}" if tag else ""))
            if _has_illegible([it]):
                text_buf.append("\\todo{unleserlich}")
            i += 1
            continue
        if it.kind == "randnotiz":
            flush_text()
            out.append(f"\\marginpar{{\\footnotesize {convert_markers(it.latex, text_mode=True)}}}{tag}")
            i += 1
            continue
        # Formeln (inkl. Nebenrechnung/Einschub): Gruppen als align
        flush_text()
        group = [it]
        if it.group:
            j = i + 1
            while j < len(ordered) and ordered[j].group == it.group and ordered[j].kind not in ("text", "skizze",
                                                                                                  "durchgestrichen"):
                group.append(ordered[j])
                j += 1
        if len(group) > 1:
            env = "align" if numbered else "align*"
            lines = []
            for g in group:
                body = convert_markers(g.latex.strip())
                if g.boxed:
                    body = "\\boxed{" + body + "}"
                gtag = ("\\nzppruefen{" + g.confidence + "}") if comments and g.confidence != "gruen" else ""
                lines.append("  " + _align_line(body) + (" " + gtag if gtag else ""))
            out += [f"\\begin{{{env}}}", " \\\\\n".join(lines), f"\\end{{{env}}}"]
            if _has_illegible(group):
                out.append("\\todo{unleserlich}")
            out.append("")
            i += len(group)
            continue
        body = convert_markers(it.latex.strip())
        if it.boxed:
            body = f"\\boxed{{{body}}}"
        env = "equation" if numbered else "equation*"
        out += [f"\\begin{{{env}}}", f"  {body}{(' ' + tag) if tag else ''}", f"\\end{{{env}}}"]
        if _has_illegible([it]):
            out.append("\\todo{unleserlich}")
        out.append("")
        i += 1
    flush_text()
    return "\n".join(out).rstrip() + "\n"


def standalone_document(body: str, *, lang: str = "ngerman") -> str:
    return ("\\documentclass[11pt]{article}\n\\usepackage[T1]{fontenc}\n\\usepackage{lmodern}\n"
            f"\\usepackage[{lang}]{{babel}}\n\\usepackage{{amsmath,amssymb,graphicx}}\n" + N2P_PREAMBLE +
            "\\begin{document}\n" + body + "\\end{document}\n")
