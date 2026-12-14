"""Gemeinsame Tabellen: Unicode→LaTeX, Synonyme, Befehle mit Argumenten."""
from __future__ import annotations

_GREEK_LOWER = (
    "alpha beta gamma delta epsilon varepsilon zeta eta theta vartheta iota kappa varkappa "
    "lambda mu nu xi pi varpi rho varrho sigma varsigma tau upsilon phi varphi chi psi omega"
).split()
_GREEK_UPPER = "Gamma Delta Theta Lambda Xi Pi Sigma Upsilon Phi Psi Omega".split()
GREEK = {"\\" + g for g in _GREEK_LOWER + _GREEK_UPPER}

# Unicode-Zeichen -> Folge von LaTeX-Tokens (Konvention wie unicode-math:
# ε = \varepsilon, ϵ = \epsilon, φ = \varphi, ϕ = \phi)
UNICODE: dict[str, tuple[str, ...]] = {}
for _ch, _cmd in {
    "α": "alpha", "β": "beta", "γ": "gamma", "δ": "delta", "ε": "varepsilon", "ϵ": "epsilon",
    "ζ": "zeta", "η": "eta", "θ": "theta", "ϑ": "vartheta", "ι": "iota", "κ": "kappa",
    "ϰ": "varkappa", "λ": "lambda", "μ": "mu", "µ": "mu", "ν": "nu", "ξ": "xi", "π": "pi",
    "ϖ": "varpi", "ρ": "rho", "ϱ": "varrho", "σ": "sigma", "ς": "varsigma", "τ": "tau",
    "υ": "upsilon", "φ": "varphi", "ϕ": "phi", "χ": "chi", "ψ": "psi", "ω": "omega",
    "Γ": "Gamma", "Δ": "Delta", "∆": "Delta", "Θ": "Theta", "Λ": "Lambda", "Ξ": "Xi", "Π": "Pi",
    "Σ": "Sigma", "Υ": "Upsilon", "Φ": "Phi", "Ψ": "Psi", "Ω": "Omega", "Ω": "Omega",
    "∇": "nabla", "∂": "partial", "∧": "wedge", "∨": "vee", "⊗": "otimes", "⊕": "oplus",
    "∫": "int", "∬": "iint", "∮": "oint", "∑": "sum", "∏": "prod", "∞": "infty",
    "≤": "leq", "≦": "leq", "≥": "geq", "≧": "geq", "≠": "neq", "≈": "approx", "≡": "equiv",
    "∼": "sim", "≃": "simeq", "≅": "cong", "∝": "propto", "→": "rightarrow", "←": "leftarrow",
    "↔": "leftrightarrow", "⇒": "Rightarrow", "⇐": "Leftarrow", "⇔": "Leftrightarrow",
    "⟹": "Longrightarrow", "⟸": "Longleftarrow", "⟺": "Longleftrightarrow",
    "⟶": "longrightarrow", "↦": "mapsto", "±": "pm", "∓": "mp", "·": "cdot", "⋅": "cdot",
    "×": "times", "÷": "div", "∈": "in", "∊": "in", "∉": "notin", "∋": "ni", "⊂": "subset",
    "⊆": "subseteq", "⊃": "supset", "⊇": "supseteq", "∪": "cup", "∩": "cap", "∅": "emptyset",
    "∀": "forall", "∃": "exists", "¬": "neg", "√": "sqrt", "∘": "circ", "⟨": "langle",
    "⟩": "rangle", "‖": "|", "□": "Box", "◻": "Box", "†": "dagger", "⊥": "perp",
    "∥": "parallel", "≪": "ll", "≫": "gg", "ℏ": "hbar", "ℓ": "ell", "…": "ldots",
    "⋯": "cdots", "∖": "setminus", "⊙": "odot",
}.items():
    UNICODE[_ch] = ("\\" + _cmd,)
for _ch, _lat in {"Α": "A", "Β": "B", "Ε": "E", "Ζ": "Z", "Η": "H", "Ι": "I", "Κ": "K", "Μ": "M",
                  "Ν": "N", "Ο": "O", "Ρ": "P", "Τ": "T", "Χ": "X", "ο": "o", "∗": "*", "⋆": "*",
                  "−": "-", "–": "-", "′": "'", "∣": "|"}.items():
    UNICODE[_ch] = (_lat,)
UNICODE["″"] = ("'", "'")
UNICODE["‴"] = ("'", "'", "'")
UNICODE["°"] = ("^", "\\circ")
for _i, _ch in enumerate("⁰¹²³⁴⁵⁶⁷⁸⁹"):
    UNICODE[_ch] = ("^", str(_i))
for _i, _ch in enumerate("₀₁₂₃₄₅₆₇₈₉"):
    UNICODE[_ch] = ("_", str(_i))
UNICODE.update({"⁺": ("^", "+"), "⁻": ("^", "-"), "₊": ("_", "+"), "₋": ("_", "-")})

SYNONYMS = {
    "\\to": "\\rightarrow", "\\gets": "\\leftarrow", "\\le": "\\leq", "\\ge": "\\geq",
    "\\ne": "\\neq", "\\leqslant": "\\leq", "\\geqslant": "\\geq", "\\star": "*", "\\ast": "*",
    "\\lbrace": "\\{", "\\rbrace": "\\}", "\\lbrack": "[", "\\rbrack": "]", "\\vert": "|",
    "\\lvert": "|", "\\rvert": "|", "\\Vert": "\\|", "\\lVert": "\\|", "\\rVert": "\\|",
    "\\lt": "<", "\\gt": ">", "\\dots": "\\ldots", "\\dotsc": "\\ldots", "\\dotso": "\\ldots",
    "\\dotsb": "\\cdots", "\\dotsm": "\\cdots", "\\dotsi": "\\cdots",
    "\\implies": "\\Longrightarrow", "\\impliedby": "\\Longleftarrow",
    "\\iff": "\\Longleftrightarrow", "\\land": "\\wedge", "\\lor": "\\vee", "\\lnot": "\\neg",
    "\\square": "\\Box", "\\varnothing": "\\emptyset", "\\bm": "\\boldsymbol",
    "\\dfrac": "\\frac", "\\tfrac": "\\frac", "\\cfrac": "\\frac", "\\dbinom": "\\binom",
    "\\tbinom": "\\binom", "\\colon": ":", "\\owns": "\\ni", "\\cdotp": "\\cdot",
    "\\textrm": "\\text", "\\textup": "\\text", "\\textnormal": "\\text", "\\mbox": "\\text",
}

SPACING = {
    "\\,", "\\;", "\\:", "\\!", "\\>", "\\ ", "~", "\\quad", "\\qquad", "\\enspace", "\\thinspace",
    "\\medspace", "\\thickspace", "\\negthinspace", "\\negmedspace", "\\negthickspace",
    "\\hfill", "\\hfil", "\\allowbreak", "\\space", "\\nobreak", "\\relax",
}
DROP = {
    "\\displaystyle", "\\textstyle", "\\scriptstyle", "\\scriptscriptstyle", "\\nonumber",
    "\\notag", "\\limits", "\\nolimits", "&", "\\\\", "\\cr", "\\newline",
}
SIZE = {"\\left", "\\right", "\\middle", "\\big", "\\Big", "\\bigg", "\\Bigg", "\\bigl", "\\bigr",
        "\\Bigl", "\\Bigr", "\\biggl", "\\biggr", "\\Biggl", "\\Biggr", "\\bigm", "\\Bigm",
        "\\biggm", "\\Biggm"}
DROP_ARG1 = {"\\tag", "\\label", "\\hspace", "\\vspace", "\\color", "\\phantom", "\\hphantom",
             "\\vphantom", "\\mspace", "\\kern"}
SPLICE1 = {"\\boxed", "\\fbox"}
SPLICE2 = {"\\textcolor", "\\colorbox"}           # erstes Argument (Farbe) weg, zweites bleibt
MATHRM = {"\\mathrm", "\\text", "\\operatorname"}
ARGS1 = {
    "\\sqrt", "\\hat", "\\widehat", "\\bar", "\\overline", "\\underline", "\\tilde", "\\widetilde",
    "\\vec", "\\dot", "\\ddot", "\\dddot", "\\check", "\\breve", "\\acute", "\\grave",
    "\\mathring", "\\overrightarrow", "\\overleftarrow", "\\underbrace", "\\overbrace",
    "\\mathbf", "\\mathit", "\\mathsf", "\\mathtt", "\\mathcal", "\\mathbb", "\\mathfrak",
    "\\mathscr", "\\boldsymbol", "\\pmb", "\\textit", "\\textbf", "\\textsf", "\\texttt",
    "\\emph", "\\cancel", "\\todo",
} | MATHRM
ARGS2 = {"\\frac", "\\binom", "\\unsicher", "\\overset", "\\underset", "\\stackrel"}
FONT_SWITCH = {"\\rm": "\\mathrm", "\\bf": "\\mathbf", "\\it": "\\mathit", "\\cal": "\\mathcal",
               "\\sf": "\\mathsf", "\\tt": "\\mathtt"}
WRAPPER_ENVS = {
    "aligned", "align", "align*", "alignat", "alignat*", "alignedat", "gathered", "gather",
    "gather*", "split", "equation", "equation*", "multline", "multline*", "eqnarray",
    "eqnarray*", "displaymath", "math", "flalign", "flalign*",
}

KNOWN0 = GREEK | {
    "\\" + w for w in (
        "nabla partial infty hbar ell prime ldots cdots vdots ddots langle rangle Box circ dagger "
        "perp parallel emptyset forall exists neg in notin ni subset subseteq supset supseteq cup "
        "cap setminus pm mp cdot times div wedge vee otimes oplus odot leq geq neq approx equiv "
        "sim simeq cong propto ll gg rightarrow leftarrow leftrightarrow Rightarrow Leftarrow "
        "Leftrightarrow Longrightarrow Longleftarrow Longleftrightarrow longrightarrow mapsto "
        "int iint iiint oint sum prod coprod bigcup bigcap bigoplus bigotimes lim limsup liminf "
        "sup inf max min det exp ln log lg sin cos tan cot sec csc sinh cosh tanh coth arcsin "
        "arccos arctan arg deg dim ker hom Pr gcd mod bmod pmod unleserlich imath jmath aleph Re "
        "Im wp angle triangle mid uparrow downarrow updownarrow Uparrow Downarrow not"
    ).split()
} | {"\\{", "\\}", "\\|", "\\#", "\\$", "\\%", "\\&", "\\_"}

# Rückrichtung für lesbare Meldungen
PRETTY = {v[0]: k for k, v in UNICODE.items() if len(v) == 1 and v[0].startswith("\\")}
PRETTY.update({"\\varepsilon": "ε", "\\epsilon": "ϵ", "\\phi": "ϕ", "\\varphi": "φ", "\\mu": "μ",
               "\\Delta": "Δ", "\\Omega": "Ω", "\\leq": "≤", "\\geq": "≥", "\\cdot": "·",
               "\\ldots": "…", "\\|": "‖", "\\in": "∈"})


def map_token(text: str) -> tuple[str, ...]:
    """Unicode und Synonyme eines Einzeltokens auf die kanonische Schreibweise abbilden."""
    if text in UNICODE:
        return tuple(SYNONYMS.get(t, t) for t in UNICODE[text])
    return (SYNONYMS.get(text, text),)
