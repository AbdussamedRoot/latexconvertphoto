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


def convert_markers(latex: str) -> str:
    s = latex.replace("\\unleserlich", "\\nzpunleserlich ")
    s = s.replace("\\unsicher", "\\nzpunsicher")
    return s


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
            line = convert_markers(it.latex)
            text_buf.append(line + (f" {tag}" if tag else ""))
            if _has_illegible([it]):
                text_buf.append("\\todo{unleserlich}")
            i += 1
            continue
        if it.kind == "randnotiz":
            flush_text()
            out.append(f"\\marginpar{{\\footnotesize {convert_markers(it.latex)}}}{tag}")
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
