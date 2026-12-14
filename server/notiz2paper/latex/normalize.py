"""Kanonische Form von LaTeX zum Vergleichen (Mathe- und Text-Modus).

Jedes normalisierte Token behält die Zeichenposition seiner Quelle im Original
(:func:`norm_spans`), damit Abweichungen auf das Original zurückgerechnet werden können.
"""
from __future__ import annotations

import re

from . import _tables as T
from .tokenize import Token, is_control_word, tokenize

_DIM = re.compile(r"^-?[\d.]+(pt|em|ex|mm|cm|in|bp|mu)$")
_PUNCT_END = {",", ".", ";"}


class _G:
    """Gruppe ``{…}`` im Token-Baum."""

    __slots__ = ("open", "children", "close")

    def __init__(self, open_tok: Token):
        self.open = open_tok
        self.children: list = []
        self.close: Token | None = None

    @property
    def start(self) -> int:
        return self.open.start

    @property
    def end(self) -> int:
        if self.close is not None:
            return self.close.end
        return self.children[-1].end if self.children else self.open.end


def _prep(toks: list[Token]) -> list[Token]:
    """Tokenweise: Unicode/Synonyme abbilden, Abstände, Größen, Ausrichtung entfernen."""
    mapped = [Token(m, t.start, t.end) for t in toks for m in T.map_token(t.text)]
    res: list[Token] = []
    i, n = 0, len(mapped)
    while i < n:
        t = mapped[i]
        x = t.text
        if x in T.SPACING or x in T.DROP:
            if x == "\\\\" and i + 1 < n and mapped[i + 1].text == "[":
                j = i + 1
                while j < n and mapped[j].text != "]" and j - i < 12:
                    j += 1
                if j < n and _DIM.match("".join(m.text for m in mapped[i + 2:j])):
                    i = j + 1
                    continue
            i += 1
            continue
        if x in T.SIZE:
            i += 2 if (i + 1 < n and mapped[i + 1].text == "." and x in ("\\left", "\\right", "\\middle")) else 1
            continue
        if x == "\\not" and i + 1 < n and mapped[i + 1].text in ("=", "\\in"):
            res.append(Token("\\neq" if mapped[i + 1].text == "=" else "\\notin", t.start, mapped[i + 1].end))
            i += 2
            continue
        res.append(t)
        i += 1
    return res


def _tree(toks: list[Token]) -> list:
    root: list = []
    stack: list = [root]
    groups: list[_G] = []
    for t in toks:
        if t.text == "{":
            g = _G(t)
            stack[-1].append(g)
            stack.append(g.children)
            groups.append(g)
        elif t.text == "}":
            if len(stack) > 1:
                stack.pop()
                groups.pop().close = t
            else:
                stack[-1].append(t)
        else:
            stack[-1].append(t)
    return root


def _brace(inner: list[Token], start: int, end: int) -> list[Token]:
    return [Token("{", start, min(start + 1, end)), *inner, Token("}", max(end - 1, start), end)]


def _arity(cmd: str) -> int:
    if cmd in T.ARGS2:
        return 2
    if cmd in T.ARGS1:
        return 1
    return 0


def _single_atom(toks: list[Token]) -> bool:
    """Genau ein Atom: ein Token oder ``\\cmd{…}{…}`` mit passender Argumentzahl."""
    if len(toks) == 1:
        return True
    first = toks[0].text
    if not is_control_word(first):
        return False
    want = _arity(first) or (0 if first in T.KNOWN0 else 1)
    depth, groups = 0, 0
    for t in toks[1:]:
        if t.text == "{":
            if depth == 0:
                groups += 1
            depth += 1
        elif t.text == "}":
            depth -= 1
        elif depth == 0:
            return False
    return depth == 0 and groups == want and want > 0


def _arg(nodes: list, i: int):
    """Argument an Position i: (Kinderliste, Start, Ende, nächster Index) oder None."""
    if i < len(nodes):
        a = nodes[i]
        if isinstance(a, _G):
            return a.children, a.start, a.end, i + 1
        if a.text not in ("^", "_", "}", "'", "&"):
            return [a], a.start, a.end, i + 1
    return None


def _font(cmd: str, inner: list[Token], cmd_tok: Token, s0: int, e0: int) -> list[Token]:
    if cmd == "\\mathrm":
        if not inner:
            return []
        if len(inner) == 1 and inner[0].text in ("d", "e", "i"):
            return inner
    return [Token(cmd, cmd_tok.start, cmd_tok.end), *_brace(inner, s0, e0)]


def _script_cluster(nodes: list, i: int, resolve: bool):
    primes: list[Token] = []
    subs: list = []
    sups: list = []
    n = len(nodes)
    while i < n:
        nd = nodes[i]
        if isinstance(nd, _G) or nd.text not in ("^", "_", "'"):
            break
        if nd.text == "'":
            primes.append(nd)
            i += 1
            continue
        op = nd
        i += 1
        inner: list[Token] = []
        s0 = e0 = op.end
        if i < n and not (isinstance(nodes[i], Token) and nodes[i].text in ("^", "_", "}")):
            a = nodes[i]
            i += 1
            if isinstance(a, _G):
                inner, s0, e0 = _canon(a.children, resolve), a.start, a.end
            else:
                inner, s0, e0 = _canon([a], resolve), a.start, a.end
        if op.text == "^" and inner and all(t.text in ("'", "\\prime") for t in inner):
            primes.extend(Token("'", t.start, t.end) for t in inner)
            continue
        (subs if op.text == "_" else sups).append((op, inner, s0, e0))
    out = list(primes)
    for op, inner, s0, e0 in subs + sups:
        out.append(op)
        out.extend(inner if len(inner) == 1 else _brace(inner, s0, e0))
    return out, i


def _canon(nodes: list, resolve: bool) -> list[Token]:
    out: list[Token] = []
    i, n = 0, len(nodes)
    while i < n:
        nd = nodes[i]
        if isinstance(nd, _G):
            i += 1
            ch = nd.children
            if ch and isinstance(ch[0], Token) and ch[0].text in T.FONT_SWITCH:
                out.extend(_font(T.FONT_SWITCH[ch[0].text], _canon(ch[1:], resolve), ch[0], nd.start, nd.end))
                continue
            inner = _canon(ch, resolve)
            if not inner:
                out.extend(_brace([], nd.start, nd.end))
            elif i < n and isinstance(nodes[i], Token) and nodes[i].text in ("^", "_", "'") \
                    and not _single_atom(inner):
                out.extend(_brace(inner, nd.start, nd.end))
            else:
                out.extend(inner)
            continue
        x = nd.text
        if x in ("^", "_", "'"):
            toks, i = _script_cluster(nodes, i, resolve)
            out.extend(toks)
            continue
        if x in T.FONT_SWITCH:
            rest = nodes[i + 1:]
            if rest:
                out.extend(_font(T.FONT_SWITCH[x], _canon(rest, resolve), nd, rest[0].start, rest[-1].end))
            break
        if x in ("\\begin", "\\end") and i + 1 < n and isinstance(nodes[i + 1], _G):
            g = nodes[i + 1]
            name = "".join(t.text for t in g.children if isinstance(t, Token))
            i += 2
            if name in T.WRAPPER_ENVS:
                continue
            out.append(Token(f"{x}{{{name}}}", nd.start, g.end))
            if x == "\\begin" and name in ("array", "subarray", "tabular", "alignedat") \
                    and i < n and isinstance(nodes[i], _G):
                g2 = nodes[i]
                i += 1
                out.extend(_brace(_canon(g2.children, resolve), g2.start, g2.end))
            continue
        if x in T.DROP_ARG1:
            i += 1
            if i < n and isinstance(nodes[i], Token) and nodes[i].text == "*":
                i += 1
            if i < n and isinstance(nodes[i], _G):
                i += 1
            continue
        if x in T.SPLICE1 or x in T.SPLICE2 or (x == "\\unsicher" and resolve):
            a = _arg(nodes, i + 1)
            if a is None:
                i += 1
                continue
            if x in T.SPLICE1:
                out.extend(_canon(a[0], resolve))
                i = a[3]
                continue
            b = _arg(nodes, a[3])
            keep = a if x == "\\unsicher" else b
            if keep is not None:
                out.extend(_canon(keep[0], resolve))
            i = b[3] if b is not None else a[3]
            continue
        if x in T.MATHRM:
            j = i + 1
            if j < n and isinstance(nodes[j], Token) and nodes[j].text == "*":
                j += 1
            a = _arg(nodes, j)
            if a is None:
                out.append(nd)
                i += 1
                continue
            out.extend(_font("\\mathrm", _canon(a[0], resolve), nd, a[1], a[2]))
            i = a[3]
            continue
        out.append(nd)
        i += 1
        if x == "\\sqrt" and i < n and isinstance(nodes[i], Token) and nodes[i].text == "[":
            j = i + 1
            while j < n and not (isinstance(nodes[j], Token) and nodes[j].text == "]"):
                j += 1
            if j < n:
                out.append(nodes[i])
                out.extend(_canon(nodes[i + 1:j], resolve))
                out.append(nodes[j])
                i = j + 1
        nargs = _arity(x)
        if not nargs and is_control_word(x) and x not in T.KNOWN0 and i < n and isinstance(nodes[i], _G):
            nargs = 1   # unbekannter Befehl mit Argument: Klammern behalten
        for _ in range(nargs):
            a = _arg(nodes, i)
            if a is None:
                break
            out.extend(_brace(_canon(a[0], resolve), a[1], a[2]))
            i = a[3]
    return out


def _math_spans(s: str, resolve: bool, strip_punct: bool = True) -> list[Token]:
    out = _canon(_tree(_prep(tokenize(s))), resolve)
    while strip_punct and out and out[-1].text in _PUNCT_END:
        out.pop()
    return out


# --------------------------------------------------------------------------- Text-Modus
_TEXT_PATTERNS = [
    ("\\newline", " "), ("\\glqq", '"'), ("\\grqq", '"'), ("\\ldots", "..."), ("\\dots", "..."),
    ("\\glq", "'"), ("\\grq", "'"), ("---", "-"), ("--", "-"), ("``", '"'), ("''", '"'),
    (",,", '"'), ('"`', '"'), ("\"'", '"'), ("\\\\", " "), ("\\,", " "), ("\\ ", " "),
    ("\\-", ""), ("\\&", "&"), ("\\%", "%"), ("\\_", "_"), ("\\#", "#"), ("~", " "),
]
_CHAR_MAP = {"„": '"', "“": '"', "”": '"', "«": '"', "»": '"', "‚": "'", "‘": "'", "’": "'",
             "–": "-", "—": "-", "−": "-", "‐": "-", "‑": "-", "…": "...", " ": " ",
             " ": " ", " ": " "}


def _match_brace(s: str, i: int) -> int:
    """Index der schließenden Klammer zu ``s[i] == '{'`` (oder -1)."""
    depth = 0
    for j in range(i, len(s)):
        c = s[j]
        if c == "\\":
            continue
        if c == "{" and (j == 0 or s[j - 1] != "\\"):
            depth += 1
        elif c == "}" and (j == 0 or s[j - 1] != "\\"):
            depth -= 1
            if depth == 0:
                return j
    return -1


def _find_math_end(s: str, i: int, close: str) -> int:
    j = i
    while True:
        j = s.find(close, j)
        if j < 0:
            return -1
        if close == "$" and j > 0 and s[j - 1] == "\\":
            j += 1
            continue
        return j


def _text_spans(s: str, resolve: bool, lo: int = 0, hi: int | None = None) -> list[Token]:
    hi = len(s) if hi is None else hi
    out: list[Token] = []
    i = lo
    while i < hi:
        # Mathe-Segmente
        for op, cl in (("$$", "$$"), ("\\[", "\\]"), ("\\(", "\\)"), ("$", "$")):
            if s.startswith(op, i) and not (op == "$" and i > 0 and s[i - 1] == "\\"):
                j = _find_math_end(s, i + len(op), cl)
                if 0 <= j < hi:
                    out.append(Token("$", i, i + len(op)))
                    sub = s[i + len(op):j]
                    off = i + len(op)
                    out.extend(Token(t.text, t.start + off, t.end + off)
                               for t in _math_spans(sub, resolve, strip_punct=False))
                    out.append(Token("$", j, j + len(cl)))
                    i = j + len(cl)
                    break
        else:
            c = s[i]
            if c.isspace():
                j = i
                while j < hi and s[j].isspace():
                    j += 1
                out.append(Token(" ", i, j))
                i = j
                continue
            if s.startswith("\\unsicher", i) and resolve:
                k = i + len("\\unsicher")
                if k < hi and s[k] == "{":
                    e1 = _match_brace(s, k)
                    if e1 > 0 and e1 + 1 < hi and s[e1 + 1] == "{":
                        e2 = _match_brace(s, e1 + 1)
                        if e2 > 0:
                            out.extend(_text_spans(s, resolve, k + 1, e1))
                            i = e2 + 1
                            continue
            for pat, rep in _TEXT_PATTERNS:
                if s.startswith(pat, i) and i + len(pat) <= hi:
                    for ch in rep:
                        out.append(Token(ch, i, i + len(pat)))
                    i += len(pat)
                    if pat[0] == "\\" and pat[1:].isalpha() and s.startswith("{}", i):
                        i += 2
                    break
            else:
                if c == "\\" and i + 1 < hi and s[i + 1].isascii() and s[i + 1].isalpha():
                    j = i + 1
                    while j < hi and s[j].isascii() and s[j].isalpha():
                        j += 1
                    out.append(Token(s[i:j], i, j))
                    i = j
                elif c in _CHAR_MAP:
                    for ch in _CHAR_MAP[c]:
                        out.append(Token(ch, i, i + 1))
                    i += 1
                elif c in T.UNICODE and T.UNICODE[c][0].startswith("\\"):
                    out.append(Token("$", i, i))
                    out.extend(Token(m, i, i + 1) for m in T.map_token(c))
                    out.append(Token("$", i + 1, i + 1))
                    i += 1
                else:
                    out.append(Token(c, i, i + 1))
                    i += 1
    if lo == 0 and hi == len(s):
        merged: list[Token] = []
        for t in out:
            if t.text == " " and (not merged or merged[-1].text == " "):
                continue
            merged.append(t)
        while merged and merged[-1].text == " ":
            merged.pop()
        out = merged
    return out


def norm_spans(s: str, mode: str = "math", resolve: bool = False) -> list[Token]:
    """Normalisierte Tokens mit Quellpositionen in ``s``.

    ``resolve=True`` ersetzt ``\\unsicher{a}{b}`` durch die erste Lesart ``a``.
    """
    if not s:
        return []
    if mode == "text":
        return _text_spans(s, resolve)
    return _math_spans(s, resolve)


def join_tokens(toks: list[str]) -> str:
    out: list[str] = []
    prev = ""
    for t in toks:
        if prev and is_control_word(prev) and t[:1].isalpha():
            out.append(" ")
        out.append(t)
        prev = t
    return "".join(out)


def norm_tokens(s: str, mode: str = "math") -> list[str]:
    """Normalisierte Token-Folge (Text-Modus: Zeichen, Inline-Mathe als Mathe-Tokens)."""
    return [t.text for t in norm_spans(s, mode)]


def normalize(s: str, mode: str = "math") -> str:
    """Kanonische Form zum Vergleichen (siehe Modul-Doku / Abschlussbericht)."""
    return join_tokens(norm_tokens(s, mode))


def resolve_markers(s: str) -> str:
    """``\\unsicher{a}{b}`` → ``a`` (Rohtext, ohne Normalisierung)."""
    out = []
    i = 0
    key = "\\unsicher"
    while True:
        j = s.find(key, i)
        if j < 0:
            out.append(s[i:])
            break
        k = j + len(key)
        while k < len(s) and s[k].isspace():
            k += 1
        e1 = _match_brace(s, k) if k < len(s) and s[k] == "{" else -1
        k2 = e1 + 1
        while 0 < k2 < len(s) and s[k2].isspace():
            k2 += 1
        e2 = _match_brace(s, k2) if e1 > 0 and k2 < len(s) and s[k2] == "{" else -1
        if e2 < 0:
            out.append(s[i:k])
            i = k
            continue
        out.append(s[i:j])
        out.append(s[k + 1:e1])
        i = e2 + 1
    return "".join(out)
