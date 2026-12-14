"""Editierdistanz, optimale Zuordnung zweier Folgen und Mehrfach-Alignment (Center-Star)."""
from __future__ import annotations

from typing import Hashable, Sequence

try:  # schnell und exakt; Fallback: reine Python-DP
    from rapidfuzz.distance import Levenshtein as _Lev
except Exception:  # pragma: no cover
    _Lev = None


def _hashable(seq: Sequence) -> list[Hashable]:
    return [x if isinstance(x, Hashable) else repr(x) for x in seq]


def edit_distance(a: Sequence, b: Sequence) -> int:
    """Levenshtein-Distanz (Einfügen, Löschen, Ersetzen je 1) über beliebige Folgen."""
    if _Lev is not None:
        return int(_Lev.distance(_hashable(a), _hashable(b)))
    prev = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        cur = [i] + [0] * len(b)
        for j, y in enumerate(b, 1):
            cur[j] = min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (x != y))
        prev = cur
    return prev[-1]


def _align_dp(a: Sequence, b: Sequence) -> list[tuple[int | None, int | None]]:
    n, m = len(a), len(b)
    d = [[0] * (m + 1) for _ in range(n + 1)]
    for i in range(n + 1):
        d[i][0] = i
    for j in range(m + 1):
        d[0][j] = j
    for i in range(1, n + 1):
        ai = a[i - 1]
        row, prow = d[i], d[i - 1]
        for j in range(1, m + 1):
            row[j] = min(prow[j] + 1, row[j - 1] + 1, prow[j - 1] + (ai != b[j - 1]))
    out = []
    i, j = n, m
    while i > 0 or j > 0:
        if i > 0 and j > 0 and d[i][j] == d[i - 1][j - 1] + (a[i - 1] != b[j - 1]):
            out.append((i - 1, j - 1))
            i, j = i - 1, j - 1
        elif i > 0 and d[i][j] == d[i - 1][j] + 1:
            out.append((i - 1, None))
            i -= 1
        else:
            out.append((None, j - 1))
            j -= 1
    out.reverse()
    return out


def align(a: Sequence, b: Sequence) -> list[tuple[int | None, int | None]]:
    """Optimale Levenshtein-Zuordnung: Paare (i, j), (i, None) = gelöscht, (None, j) = eingefügt."""
    if _Lev is None:
        return _align_dp(a, b)
    ops = _Lev.editops(_hashable(a), _hashable(b))
    out: list[tuple[int | None, int | None]] = []
    i = j = 0
    for op in ops:
        if op.src_pos - i != op.dest_pos - j:   # sollte nie passieren
            return _align_dp(a, b)
        while i < op.src_pos:
            out.append((i, j))
            i += 1
            j += 1
        if op.tag == "replace":
            out.append((i, j))
            i += 1
            j += 1
        elif op.tag == "delete":
            out.append((i, None))
            i += 1
        else:
            out.append((None, j))
            j += 1
    if len(a) - i != len(b) - j:
        return _align_dp(a, b)
    while i < len(a):
        out.append((i, j))
        i += 1
        j += 1
    return out


def multi_align(seqs: list[list[str]]) -> list[list[str | None]]:
    """Mehrfach-Alignment (Center-Star). Ergebnis: Liste von **Spalten**;
    jede Spalte hat einen Eintrag je Eingabefolge (``None`` = Lücke)."""
    k = len(seqs)
    if k == 0:
        return []
    if k == 1:
        return [[t] for t in seqs[0]]
    sums = [sum(edit_distance(seqs[c], seqs[o]) for o in range(k) if o != c) for c in range(k)]
    c = min(range(k), key=lambda x: (sums[x], x))
    center = seqs[c]
    n = len(center)
    ins: list[list[list[str]]] = [[[] for _ in range(n + 1)] for _ in range(k)]
    sub: list[list[str | None]] = [[None] * n for _ in range(k)]
    for o in range(k):
        if o == c:
            sub[o] = list(center)
            continue
        gap = 0
        for i, j in align(center, seqs[o]):
            if i is None:
                ins[o][gap].append(seqs[o][j])
            else:
                sub[o][i] = seqs[o][j] if j is not None else None
                gap = i + 1
    cols: list[list[str | None]] = []
    for g in range(n + 1):
        width = max(len(ins[o][g]) for o in range(k))
        for w in range(width):
            cols.append([ins[o][g][w] if w < len(ins[o][g]) else None for o in range(k)])
        if g < n:
            cols.append([sub[o][g] for o in range(k)])
    return cols
