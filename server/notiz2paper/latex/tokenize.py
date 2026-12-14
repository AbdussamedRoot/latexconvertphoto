"""Zerlegung von LaTeX in Tokens mit Zeichenpositionen im Original."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Token:
    text: str
    start: int   # Zeichenposition im Original (inklusive)
    end: int     # exklusiv


def tokenize(s: str) -> list[Token]:
    """Steuerwörter (``\\alpha``), Steuersymbole (``\\{``, ``\\,``, ``\\\\``), sonst Einzelzeichen.

    Leerraum wird übersprungen; ``start``/``end`` zeigen immer auf das Original.
    """
    out: list[Token] = []
    i, n = 0, len(s)
    while i < n:
        c = s[i]
        if c.isspace():
            i += 1
            continue
        if c == "\\":
            if i + 1 < n and s[i + 1].isascii() and s[i + 1].isalpha():
                j = i + 1
                while j < n and s[j].isascii() and s[j].isalpha():
                    j += 1
                out.append(Token(s[i:j], i, j))
                i = j
            elif i + 1 < n:
                t = s[i:i + 2]
                if t[1].isspace():
                    t = "\\ "
                out.append(Token(t, i, i + 2))
                i += 2
            else:
                out.append(Token("\\", i, i + 1))
                i += 1
            continue
        out.append(Token(c, i, i + 1))
        i += 1
    return out


def is_control_word(t: str) -> bool:
    return len(t) > 1 and t[0] == "\\" and t[1:].isalpha()
