"""Index-Analyse (Einstein-Summenkonvention, abstrakte Indizes) für die Plausibilitätsprüfung.

Grundsatz: lieber keine Warnung als eine falsche. Jeder Buchstabe, der irgendwo in der
Formel *zweideutig* steht (Exponent, Summationsvariable, Integralgrenze, e^{…}), wird für
die ganze Formel aus der Prüfung genommen.
"""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field

from . import _tables as T
from .normalize import normalize
from .tokenize import Token, is_control_word, tokenize

LATIN_SURE = set("abcdefgh")
GREEK_INDEX = {"\\mu", "\\nu", "\\rho", "\\sigma", "\\lambda", "\\alpha", "\\beta", "\\gamma", "\\delta"}
WEAK = set("ijklmn")
DEFAULT_COORDS = {"t", "r", "\\theta", "\\phi", "\\varphi", "x", "y", "z"}
DEFAULT_LABELS = {"m_e", "m_p", "m_n", "\\rho_c", "\\Omega_b", "\\Omega_c", "\\Omega_m", "v_g",
                  "\\lambda_e", "\\Omega_H", "\\Sigma_t", "\\phi_t", "r_+", "r_-"}
LABEL_WORDS = {"min", "max", "eff", "tot", "kin", "pot", "ext", "int", "obs", "crit", "rad", "vac",
               "ret", "adv", "in", "out", "em", "el", "ph", "th", "dm", "gw", "ges", "end",
               "anf", "neu", "alt", "rel", "abs", "mag", "grav", "lin", "eq"}
TENSOR_CMDS = {"\\nabla", "\\partial", "\\Box", "\\ell", "\\hbar"} | T.GREEK
LABEL_BASES = {"\\pounds", "\\iota"}
INTEGRALS = {"\\int", "\\iint", "\\iiint", "\\oint"}
BIGOPS = {"\\sum", "\\prod", "\\coprod", "\\lim", "\\limsup", "\\liminf", "\\sup", "\\inf", "\\max",
          "\\min", "\\bigcup", "\\bigcap", "\\bigoplus", "\\bigotimes", "\\det", "\\exp", "\\ln",
          "\\log", "\\sin", "\\cos", "\\tan", "\\cot", "\\sinh", "\\cosh", "\\tanh", "\\arctan",
          "\\arcsin", "\\arccos", "\\sec", "\\csc", "\\coth", "\\arg", "\\dim", "\\ker", "\\deg"}
WILD = {"\\ldots", "\\cdots", "\\vdots", "\\ddots", "\\unleserlich", "\\todo"}
TEXTLIKE = {"\\text", "\\mathrm", "\\operatorname", "\\textit", "\\textbf", "\\emph", "\\textsf",
            "\\texttt", "\\mathit"}
WILD_WORDS = {"diag", "const", "tr", "Tr", "sign", "sgn"}
ONE_ARG = T.ARGS1 - TEXTLIKE - {"\\sqrt", "\\todo"}
RELATIONS = {"=", "\\equiv", "\\approx", "\\neq", "<", ">", "\\leq", "\\geq", "\\sim", "\\simeq",
             "\\cong", "\\propto", "\\rightarrow", "\\mapsto", "\\longrightarrow", "\\ll", "\\gg",
             "\\doteq", "\\leftrightarrow", "\\leftarrow", "\\stackrel", "\\overset"}
SEPARATORS = {",", ";", "\\quad", "\\qquad", "\\Rightarrow", "\\Leftarrow", "\\Leftrightarrow",
              "\\Longrightarrow", "\\Longleftarrow", "\\Longleftrightarrow", "\\forall", "\\exists",
              "\\in", "\\notin", "\\subset", "\\subseteq"}
TERMSEP = {"+", "-", "\\pm", "\\mp"}
OPENERS = {"(", "[", "\\{", "\\langle"}
LPRE, RPRE = "\x00L", "\x00R"   # Pseudo-Tokens für \left X / \right Y
CLOSERS = {")", "]", "\\}", "\\rangle"}


# ------------------------------------------------------------------ Knoten
@dataclass
class Tok:
    text: str
    start: int
    end: int


@dataclass
class Grp:
    children: list
    start: int
    end: int


@dataclass
class Par:
    open: str
    close: str
    children: list
    start: int
    end: int


@dataclass
class Env:
    name: str
    children: list
    start: int
    end: int


def sem_tokens(latex: str) -> list[Tok]:
    """Tokens mit vereinheitlichter Bedeutung (Unicode/Synonyme), Positionen wie im Original."""
    out: list[Tok] = []
    raw = tokenize(latex)
    i = 0
    while i < len(raw):
        t = raw[i]
        if t.text == "\\not" and i + 1 < len(raw) and raw[i + 1].text in ("=", "\\in"):
            out.append(Tok("\\neq" if raw[i + 1].text == "=" else "\\notin", t.start, raw[i + 1].end))
            i += 2
            continue
        for m in T.map_token(t.text):
            out.append(Tok(m, t.start, t.end))
        i += 1
    return out


def _filter(toks: list[Tok]) -> list[Tok]:
    out: list[Tok] = []
    i = 0
    while i < len(toks):
        t = toks[i]
        x = t.text
        if x in ("\\quad", "\\qquad"):
            out.append(Tok(",", t.start, t.end))
        elif x in ("\\left", "\\right") and i + 1 < len(toks):
            d = toks[i + 1]
            out.append(Tok((LPRE if x == "\\left" else RPRE) + d.text, t.start, d.end))
            i += 2
            continue
        elif x == "\\middle":
            i += 2
            continue
        elif x in T.SPACING or x in T.SIZE or x in T.DROP:
            pass
        else:
            out.append(t)
        i += 1
    return out


def _braces(toks: list[Tok]) -> list:
    root: list = []
    stack: list = [(None, root)]
    for t in toks:
        if t.text == "{":
            g = Grp([], t.start, t.end)
            stack[-1][1].append(g)
            stack.append((g, g.children))
        elif t.text == "}":
            if len(stack) > 1:
                g, _ = stack.pop()
                g.end = t.end
        else:
            stack[-1][1].append(t)
            if len(stack) > 1:
                stack[-1][0].end = max(stack[-1][0].end, t.end)
    return root


def _is_tok(n, *texts) -> bool:
    return isinstance(n, Tok) and (not texts or n.text in texts)


def _post(nodes: list) -> list:
    """Marker/Hüllen auflösen, Umgebungen und Klammerpaare bilden (rekursiv)."""
    out: list = []
    i = 0
    while i < len(nodes):
        n = nodes[i]
        if isinstance(n, Grp):
            out.append(Grp(_post(n.children), n.start, n.end))
            i += 1
            continue
        x = n.text
        nxt = nodes[i + 1] if i + 1 < len(nodes) else None
        if x in ("\\unsicher", "\\textcolor", "\\colorbox") and isinstance(nxt, Grp):
            second = nodes[i + 2] if i + 2 < len(nodes) and isinstance(nodes[i + 2], Grp) else None
            keep = nxt if x == "\\unsicher" else second
            if keep is not None:
                out.extend(_post(keep.children))
            i += 3 if second is not None else 2
            continue
        if x in T.SPLICE1 and isinstance(nxt, Grp):
            out.extend(_post(nxt.children))
            i += 2
            continue
        if x in T.DROP_ARG1:
            i += 1
            if i < len(nodes) and _is_tok(nodes[i], "*"):
                i += 1
            if i < len(nodes) and isinstance(nodes[i], Grp):
                i += 1
            continue
        if x == "\\begin" and isinstance(nxt, Grp):
            name = "".join(c.text for c in nxt.children if isinstance(c, Tok))
            depth, j = 0, i + 2
            while j < len(nodes):
                if _is_tok(nodes[j], "\\begin"):
                    depth += 1
                elif _is_tok(nodes[j], "\\end"):
                    if depth == 0:
                        break
                    depth -= 1
                j += 1
            inner = nodes[i + 2:j]
            end = nodes[j + 1].end if j + 1 < len(nodes) else (nodes[j].end if j < len(nodes) else n.end)
            if name in T.WRAPPER_ENVS:
                out.extend(_post(inner))
            else:
                out.append(Env(name, _post(inner), n.start, end))
            i = j + 2
            continue
        out.append(n)
        i += 1
    return _pair(out)


def _pairs_ok(o: str, c: str) -> bool:
    if o.startswith(LPRE) or c.startswith(RPRE):
        return o.startswith(LPRE) and c.startswith(RPRE)
    if o == "\\{" or c == "\\}":
        return o == "\\{" and c == "\\}"
    if o == "\\langle" or c == "\\rangle":
        return o == "\\langle" and c == "\\rangle"
    return o in ("(", "[") and c in (")", "]")


def _pair(nodes: list) -> list:
    stack: list[tuple[int, list]] = []
    cur: list = []
    for n in nodes:
        if isinstance(n, Tok) and (n.text in OPENERS or n.text.startswith(LPRE)):
            stack.append((len(cur), cur))
            cur = [n]
            continue
        if isinstance(n, Tok) and stack and (n.text in CLOSERS or n.text.startswith(RPRE)):
            opener = cur[0]
            if _pairs_ok(opener.text, n.text):
                p = Par(opener.text, n.text, cur[1:], opener.start, n.end)
                _, cur = stack.pop()
                cur.append(p)
                continue
        cur.append(n)
    while stack:   # nicht geschlossen: als einfache Tokens stehen lassen
        _, prev = stack.pop()
        prev.extend(cur)
        cur = prev
    return cur


def build(latex: str) -> list:
    return _post(_braces(_filter(sem_tokens(latex))))


# ------------------------------------------------------------------ Analyse-Strukturen
@dataclass
class Occ:
    letter: str
    up: bool
    status: str          # 'sure' | 'amb'
    span: tuple[int, int]
    labelish: bool = False


@dataclass
class SubItem:
    parts: list          # list[list[TermA]]
    flip: bool = False


@dataclass
class TermA:
    items: list = field(default_factory=list)
    wild: bool = False
    span: tuple[int, int] = (0, 0)
    zero: bool = False


@dataclass
class Ctx:
    sure: set
    weak: set
    coords: set
    labels: set
    latex: str


def _flat(n) -> list[Tok]:
    if isinstance(n, Tok):
        return [n]
    out: list[Tok] = []
    kids = n.children
    if isinstance(n, Par):
        out.append(Tok(n.open, n.start, n.start + 1))
    i = 0
    while i < len(kids):
        k = kids[i]
        if _is_tok(k) and k.text in TEXTLIKE and i + 1 < len(kids) and isinstance(kids[i + 1], Grp):
            out.append(Tok("\\TEXT", k.start, kids[i + 1].end))
            i += 2
            continue
        out.extend(_flat(k))
        i += 1
    if isinstance(n, Par):
        out.append(Tok(n.close, n.end - 1, n.end))
    return out


def _is_letter(x: str) -> bool:
    return (len(x) == 1 and x.isascii() and x.isalpha()) or x in T.GREEK


def _classify(op: str, arg, base_kind: str, name: str | None, nscripts: int, ctx: Ctx) -> list[Occ]:
    if arg is None:
        return []
    if name and isinstance(arg, (Tok, Grp)):
        key = normalize(f"{name}{op}{{{ctx.latex[arg.start:arg.end].strip('{}')}}}")
        if key in ctx.labels:
            return []
    up = op == "^"
    toks = _flat(arg)
    letters: list[tuple[str, Tok]] = []
    has_digit = has_op = False
    for k, t in enumerate(toks):
        x = t.text
        if x in ("'", "\\prime"):
            if letters and letters[-1][1].end <= t.start:
                letters[-1] = (letters[-1][0] + "'", letters[-1][1])
            continue
        if x in ("[", "]", "(", ")", "|", ",", ";", "+", "-", "*", "\\pm", "\\mp", "\\TEXT") \
                or x.startswith(LPRE) or x.startswith(RPRE):
            continue
        if _is_letter(x):
            letters.append((x, t))
        elif x.isdigit() or x == ".":
            has_digit = True
        else:
            has_op = True
    expression = has_op or (has_digit and bool(letters))
    word = "".join(x for x, _ in letters)
    is_word = len(letters) >= 2 and all(len(x) == 1 for x, _ in letters) and word.lower() in LABEL_WORDS
    any_latin_sure = any(x in LATIN_SURE for x, _ in letters)
    single = len(toks) == 1
    out = []
    for x, t in letters:
        base_letter = x.rstrip("'")
        if base_letter in ctx.coords or (len(base_letter) == 1 and base_letter.isupper()) or is_word:
            continue
        if base_letter in ctx.sure:
            status = "sure"
            if expression or base_kind in ("number", "bigop", "other", "labelbase"):
                status = "amb"
            elif base_kind == "e" and up and not any_latin_sure:
                status = "amb"
            elif base_kind == "paren" and base_letter.startswith("\\"):
                status = "amb"
        elif base_letter in ctx.weak:
            status = "sure" if (base_kind == "tensor" and not expression) else "amb"
        else:
            continue
        labelish = (not up and single and nscripts == 1 and base_kind == "tensor"
                    and name not in TENSOR_CMDS - T.GREEK and name not in ("\\delta", "\\epsilon", "\\Gamma"))
        out.append(Occ(x, up, status, (t.start, t.end), labelish))
    return out


def _arg_after(nodes: list, i: int):
    return nodes[i] if i < len(nodes) else None


def _term(nodes: list, ctx: Ctx) -> TermA:
    term = TermA()
    if nodes:
        term.span = (_start(nodes[0]), _end(nodes[-1]))
        term.zero = len(nodes) == 1 and _is_tok(nodes[0], "0")
    i = 0
    flip_pending = False
    prev_name: str | None = None
    while i < len(nodes):
        nd = nodes[i]
        base_kind, name, subs = "other", None, []
        flip_now = flip_pending
        plain_d = False
        if isinstance(nd, Grp):
            if nd.children:
                subs.append(_subexpr(nd.children, ctx))
                base_kind = "paren"
            else:
                base_kind, name = "tensor", prev_name
            i += 1
        elif isinstance(nd, Par):
            subs.append(_subexpr(nd.children, ctx, commas=True))
            base_kind = "paren"
            i += 1
        elif isinstance(nd, Env):
            term.wild = True
            i += 1
        else:
            x = nd.text
            if x in WILD:
                term.wild = True
                i += 2 if x == "\\todo" and isinstance(_arg_after(nodes, i + 1), Grp) else 1
            elif x in INTEGRALS:
                term.wild, base_kind = True, "bigop"
                i += 1
            elif x in BIGOPS:
                base_kind = "bigop"
                i += 1
            elif x in ("\\frac", "\\binom", "\\overset", "\\underset", "\\stackrel"):
                a, b = _arg_after(nodes, i + 1), _arg_after(nodes, i + 2)
                for k, arg in enumerate((a, b)):
                    if arg is not None:
                        kids = arg.children if isinstance(arg, Grp) else [arg]
                        sx = _subexpr(kids, ctx)
                        sx.flip = (k == 1 and x == "\\frac")
                        if x in ("\\overset", "\\underset", "\\stackrel") and k == 0:
                            continue
                        subs.append(sx)
                base_kind = "paren"
                i += 3
            elif x == "\\sqrt":
                i += 1
                if i < len(nodes) and _is_tok(nodes[i], "["):
                    while i < len(nodes) and not _is_tok(nodes[i], "]"):
                        i += 1
                    i += 1
                arg = _arg_after(nodes, i)
                if arg is not None:
                    subs.append(_subexpr(arg.children if isinstance(arg, Grp) else [arg], ctx))
                    i += 1
                base_kind = "paren"
            elif x in TEXTLIKE:
                arg = _arg_after(nodes, i + 1)
                word = ""
                if isinstance(arg, Grp):
                    word = "".join(c.text for c in arg.children if isinstance(c, Tok))
                    i += 2
                else:
                    i += 1
                if word in ("d", "e", "i"):
                    base_kind, name = ("e" if word == "e" else "tensor"), word
                    plain_d = word == "d"
                elif word in WILD_WORDS:
                    term.wild = True
            elif x in ONE_ARG:
                arg = _arg_after(nodes, i + 1)
                i += 2 if arg is not None else 1
                inner = (arg.children if isinstance(arg, Grp) else [arg]) if arg is not None else []
                if len(inner) == 1 and isinstance(inner[0], Tok) and _is_letter(inner[0].text):
                    s = inner[0].text
                    name = f"{x}{{{s}}}"
                    if x == "\\mathcal" and s == "L":
                        base_kind = "labelbase"
                    else:
                        base_kind = "coord" if s in ctx.coords else ("e" if s == "e" else "tensor")
                elif inner:
                    subs.append(_subexpr(inner, ctx))
                    base_kind = "paren"
            elif x in ("^", "_", "'"):
                base_kind = "other"
            elif _is_letter(x) or x in TENSOR_CMDS:
                name = x
                base_kind = "coord" if x in ctx.coords else ("e" if x == "e" else "tensor")
                plain_d = x in ("d", "\\partial", "\\delta")
                i += 1
            elif x in LABEL_BASES:
                base_kind, name = "labelbase", x
                i += 1
            elif x.isdigit() or x == ".":
                base_kind = "number"
                i += 1
            elif x == "/":
                flip_pending = True
                i += 1
                continue
            else:
                i += 1
        scripts = []
        while i < len(nodes):
            m = nodes[i]
            if _is_tok(m, "'"):
                i += 1
                continue
            if _is_tok(m, "^", "_"):
                scripts.append((m.text, _arg_after(nodes, i + 1)))
                i += 2
                continue
            if isinstance(m, Grp) and not m.children and i + 1 < len(nodes) and _is_tok(nodes[i + 1], "^", "_"):
                i += 1
                continue
            break
        occs: list[Occ] = []
        for op, arg in scripts:
            occs.extend(_classify(op, arg, base_kind, name, len(scripts), ctx))
        if flip_now:
            for o in occs:
                o.up = not o.up
            for sx in subs:
                sx.flip = not sx.flip
            if not (plain_d and not scripts):
                flip_pending = False
        term.items.extend(subs)
        term.items.extend(occs)
        if name:
            prev_name = name
    return term


def _start(n) -> int:
    return n.start


def _end(n) -> int:
    return n.end


def _split(nodes: list, seps: set) -> list[list]:
    parts: list[list] = [[]]
    for n in nodes:
        if isinstance(n, Tok) and n.text in seps:
            parts.append([])
        else:
            parts[-1].append(n)
    return parts


def _terms(nodes: list, ctx: Ctx) -> list[TermA]:
    return [_term(p, ctx) for p in _split(nodes, TERMSEP | RELATIONS) if p]


def _subexpr(nodes: list, ctx: Ctx, commas: bool = False) -> SubItem:
    parts = _split(nodes, {",", ";"}) if commas else [nodes]
    return SubItem([_terms(p, ctx) for p in parts if p])


@dataclass
class Formula:
    sides: list          # list[list[TermA]]
    zero: list           # je Seite: reine 0?


def analyze(latex: str, ctx: Ctx) -> list[Formula]:
    nodes = build(latex)
    pieces: list[list] = [[]]
    i = 0
    while i < len(nodes):
        n = nodes[i]
        if isinstance(n, Tok) and n.text in TEXTLIKE - {"\\mathrm", "\\mathit"} and \
                i + 1 < len(nodes) and isinstance(nodes[i + 1], Grp):
            pieces.append([])
            i += 2
            continue
        if isinstance(n, Tok) and (n.text in SEPARATORS or (n.text == ":" and not (
                i + 1 < len(nodes) and _is_tok(nodes[i + 1], "=")) and not (i > 0 and _is_tok(nodes[i - 1], "=")))):
            pieces.append([])
        elif _is_tok(n, ":"):
            pass
        else:
            pieces[-1].append(n)
        i += 1
    out = []
    for p in pieces:
        if not p:
            continue
        sides = [s for s in _split(p, RELATIONS)]
        sides_terms = [[_term(t, ctx) for t in _split(s, TERMSEP) if t] for s in sides]
        zero = [len(s) == 1 and _is_tok(s[0], "0") for s in sides]
        out.append(Formula(sides_terms, zero))
    return out


def iter_occs(items) -> list[Occ]:
    res: list[Occ] = []
    for it in items:
        if isinstance(it, Occ):
            res.append(it)
        elif isinstance(it, SubItem):
            for part in it.parts:
                for t in part:
                    res.extend(iter_occs(t.items))
        elif isinstance(it, TermA):
            res.extend(iter_occs(it.items))
    return res


def all_occs(formulas: list[Formula]) -> list[Occ]:
    res: list[Occ] = []
    for f in formulas:
        for side in f.sides:
            for t in side:
                res.extend(iter_occs(t.items))
    return res


Free = Counter
