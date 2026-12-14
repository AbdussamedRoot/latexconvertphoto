"""Mehrheitsentscheid über mehrere unabhängige Lesarten einer Zeile.

Nicht raten, sondern markieren: wo sich die Durchläufe (normalisiert, Token für Token)
nicht einig sind, entstehen ``uncertain_spans`` mit den abweichenden Lesarten.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass, field

from ..types import UncertainSpan
from . import _tables as T
from .align import align, edit_distance, multi_align
from .normalize import _match_brace, join_tokens, norm_spans, normalize
from .tokenize import Token, is_control_word, tokenize

MARK_U = "\\unsicher"
MARK_I = "\\unleserlich"


@dataclass
class ConsensusResult:
    text: str                      # gewählte Ausgabe (Original-String, nicht normalisiert)
    level: str                     # 'einig' | 'mehrheit' | 'uneinig' | 'leer'
    agreement: float               # Anteil übereinstimmender Token-Spalten (0..1)
    chosen_index: int
    votes: dict[str, int] = field(default_factory=dict)
    alternatives: list[str] = field(default_factory=list)
    uncertain_spans: list[UncertainSpan] = field(default_factory=list)
    illegible: bool = False


@dataclass
class _Cand:
    idx: int
    orig: str
    weight: float
    toks: list[Token]
    key: str

    @property
    def texts(self) -> list[str]:
        return [t.text for t in self.toks]

    @property
    def marked(self) -> bool:
        return MARK_U in self.orig or MARK_I in self.orig


def find_markers(s: str) -> list[tuple[int, int, int, int, int, int]]:
    """``\\unsicher{a}{b}``-Stellen: (Start, a0, a1, b0, b1, Ende)."""
    res = []
    i = 0
    while True:
        j = s.find(MARK_U, i)
        if j < 0:
            return res
        k = j + len(MARK_U)
        while k < len(s) and s[k].isspace():
            k += 1
        e1 = _match_brace(s, k) if k < len(s) and s[k] == "{" else -1
        if e1 > 0:
            k2 = e1 + 1
            while k2 < len(s) and s[k2].isspace():
                k2 += 1
            e2 = _match_brace(s, k2) if k2 < len(s) and s[k2] == "{" else -1
            if e2 > 0:
                res.append((j, k + 1, e1, k2 + 1, e2, e2 + 1))
                i = e2 + 1
                continue
        i = k


def _variant(s: str, marks: list, pick: int) -> str:
    """Lesart mit Marker ``pick`` → zweite Lesart, alle anderen → erste Lesart."""
    out, pos = [], 0
    for n, (j, a0, a1, b0, b1, e) in enumerate(marks):
        out.append(s[pos:j])
        out.append(s[b0:b1] if n == pick else s[a0:a1])
        pos = e
    out.append(s[pos:])
    return "".join(out)


# ------------------------------------------------------------------ Spans erweitern
def _cmd_args(x: str, following_brace: bool) -> int:
    if x in ("^", "_", "\\begin", "\\end"):
        return 1
    if x in T.ARGS2 or x in T.SPLICE2:
        return 2
    if x in T.ARGS1 or x in T.SPLICE1 or x in T.DROP_ARG1:
        return 1
    if is_control_word(x) and x not in T.KNOWN0 and x not in T.SYNONYMS and following_brace:
        return 1
    return 0


def expand_math_span(text: str, s: int, e: int) -> tuple[int, int]:
    """Bereich auf ausgeglichene Klammergrenzen erweitern (Befehle samt Argumenten,
    \\left/\\right, \\begin/\\end, Hoch-/Tiefstellung samt Basis)."""
    toks = tokenize(text)
    n = len(toks)
    match: dict[int, int] = {}
    stacks: dict[str, list[int]] = {"{": [], "\\left": [], "\\begin": []}
    closer = {"}": "{", "\\right": "\\left", "\\end": "\\begin"}
    for k, t in enumerate(toks):
        if t.text in stacks:
            stacks[t.text].append(k)
        elif t.text in closer and stacks[closer[t.text]]:
            o = stacks[closer[t.text]].pop()
            match[o], match[k] = k, o
    owner_end: dict[int, int] = {}
    argof: dict[int, int] = {}
    for k, t in enumerate(toks):
        x = t.text
        if x in T.SIZE:
            owner_end[k] = min(n, k + 2)
            continue
        na = _cmd_args(x, k + 1 < n and toks[k + 1].text == "{")
        if not na:
            continue
        j = k + 1
        if x == "\\sqrt" and j < n and toks[j].text == "[":
            while j < n and toks[j].text != "]":
                j += 1
            j += 1
        for _ in range(na):
            if j >= n or toks[j].text in ("}", "^", "_", "&"):
                break
            argof[j] = k
            j = match[j] + 1 if toks[j].text == "{" and j in match else j + 1
        owner_end[k] = j

    def base_start(k: int) -> int:
        j = k - 1
        while j >= 0:
            if toks[j].text == "}" and j in match:
                j = match[j]
            if j in argof:
                j = argof[j]
                if toks[j].text in ("^", "_"):
                    j -= 1
                    continue
                return j
            if toks[j].text in ("^", "_"):
                j -= 1
                continue
            return j
        return 0

    idx = [k for k in range(n) if toks[k].end > s and toks[k].start < e]
    if not idx:
        return s, e
    lo, hi = idx[0], idx[-1] + 1
    changed = True
    while changed:
        changed = False
        for k in range(lo, hi):
            m = match.get(k)
            if m is not None and (m >= hi or m < lo):
                lo, hi = min(lo, m), max(hi, m + 1)
                changed = True
            oe = owner_end.get(k)
            if oe is not None and oe > hi:
                hi, changed = oe, True
            a = argof.get(k)
            if a is not None and a < lo:
                arg_end = match[k] + 1 if toks[k].text == "{" and k in match else k + 1
                if lo < k or hi > arg_end:
                    lo = max(0, base_start(a)) if toks[a].text in ("^", "_") else a
                    changed = True
                    break
        if lo > 0 and toks[lo - 1].text in T.SIZE:
            lo -= 1
            changed = True
    return toks[lo].start, toks[hi - 1].end


def _math_segments(text: str) -> list[tuple[int, int]]:
    segs = []
    for t in norm_spans(text, "text"):
        if t.text == "$":
            segs.append(t)
    out = []
    for a, b in zip(segs[0::2], segs[1::2]):
        out.append((a.start, b.end))
    return out


def expand_text_span(text: str, s: int, e: int) -> tuple[int, int]:
    """Text: auf ganze Wörter bzw. ganze Inline-Mathe-Segmente erweitern."""
    segs = _math_segments(text)
    changed = True
    while changed:
        changed = False
        for a, b in segs:
            if a < e and b > s and (a < s or b > e):
                s, e, changed = min(s, a), max(e, b), True
        while s > 0 and not text[s - 1].isspace() and text[s - 1] != "$":
            s -= 1
            changed = True
        while e < len(text) and not text[e].isspace() and text[e] != "$":
            e += 1
            changed = True
    return s, e


# ------------------------------------------------------------------ Abweichungen
def _diff_regions(al: list, a: list[str], b: list[str]) -> list[tuple[int, int]]:
    n = len(a)
    regions = []
    run: list[tuple[int | None, int | None]] = []
    next_i = 0

    def flush():
        if not run:
            return
        iis = [i for i, _ in run if i is not None]
        if iis:
            regions.append((min(iis), max(iis) + 1))
        elif n:
            g = next_i
            regions.append((max(0, g - 1), min(n, g + 1)))
        run.clear()

    for i, j in al:
        same = i is not None and j is not None and a[i] == b[j]
        if same:
            flush()
        else:
            run.append((i, j))
        if i is not None:
            next_i = i + 1
    flush()
    return regions


def _reading(al: list, i0: int, i1: int, n: int, ctexts: list[str], vs: str, vt: list[Token]) -> str | None:
    pos = [p for p, (i, _) in enumerate(al) if i is not None and i0 <= i < i1]
    if not pos:
        return None
    p0, p1 = pos[0], pos[-1]
    if i0 == 0:
        while p0 > 0 and al[p0 - 1][0] is None:
            p0 -= 1
    if i1 == n:
        while p1 + 1 < len(al) and al[p1 + 1][0] is None:
            p1 += 1
    seg = al[p0:p1 + 1]
    if all(i is not None and j is not None and ctexts[i] == vt[j].text for i, j in seg):
        return None
    js = [j for _, j in seg if j is not None]
    if not js:
        return ""
    return vs[min(vt[j].start for j in js):max(vt[j].end for j in js)]


def _spans(chosen: _Cand, others: list[tuple[str, list[Token]]], mode: str) -> list[UncertainSpan]:
    text, ctoks = chosen.orig, chosen.toks
    ctexts = [t.text for t in ctoks]
    n = len(ctoks)
    if not n:
        return []
    expand = expand_text_span if mode == "text" else expand_math_span
    aligns = []
    char_spans = []
    for vs, vt in others:
        al = align(ctexts, [t.text for t in vt])
        aligns.append(al)
        for i0, i1 in _diff_regions(al, ctexts, [t.text for t in vt]):
            s = min(t.start for t in ctoks[i0:i1])
            e = max(t.end for t in ctoks[i0:i1])
            char_spans.append(expand(text, s, e))
    merged: list[list[int]] = []
    while True:
        merged = []
        for s, e in sorted(char_spans):
            if merged and s <= merged[-1][1]:
                merged[-1][1] = max(merged[-1][1], e)
            else:
                merged.append([s, e])
        again = [expand(text, s, e) for s, e in merged]
        if again == [tuple(m) for m in merged]:
            break
        char_spans = again
    out = []
    for s, e in merged:
        idx = [k for k, t in enumerate(ctoks) if t.start < e and t.end > s]
        if not idx:
            continue
        i0, i1 = min(idx), max(idx) + 1
        alts: list[str] = []
        own = normalize(text[s:e], mode) if mode == "math" else None
        for (vs, vt), al in zip(others, aligns):
            r = _reading(al, i0, i1, n, ctexts, vs, vt)
            if r is None or r in alts:
                continue
            if mode == "math" and r and normalize(r, mode) == own:
                continue
            alts.append(r)
        if alts:
            out.append(UncertainSpan(start=s, end=e, alternatives=alts))
    return out


def consensus(candidates: list[str], mode: str = "math", weights: list[float] | None = None) -> ConsensusResult:
    """Mehrheitsentscheid über mehrere Lesarten (siehe Modul-Doku)."""
    cands: list[_Cand] = []
    for idx, c in enumerate(candidates):
        if c is None or not str(c).strip():
            continue
        w = 1.0
        if weights is not None and idx < len(weights) and weights[idx] is not None:
            w = float(weights[idx])
        toks = norm_spans(c, mode, resolve=True)
        cands.append(_Cand(idx, c, w, toks, join_tokens([t.text for t in toks])))
    if not cands:
        return ConsensusResult("", "leer", 0.0, -1, {}, [], [], False)

    votes = Counter(c.key for c in cands)
    wsum: dict[str, float] = defaultdict(float)
    first: dict[str, int] = {}
    for c in cands:
        wsum[c.key] += c.weight
        first.setdefault(c.key, c.idx)
    total = sum(wsum.values())
    top = max(wsum, key=lambda k: (wsum[k], votes[k], -first[k]))
    any_unsure = any(MARK_U in c.orig for c in cands)
    if len(wsum) == 1:
        level = "mehrheit" if any_unsure else "einig"
    elif wsum[top] > total / 2:
        level = "mehrheit"
    else:
        level = "uneinig"

    if level != "uneinig":
        group = [c for c in cands if c.key == top]

        def pick(c: _Cand):
            same = sum(o.weight for o in group if o.orig.strip() == c.orig.strip())
            return (not c.marked, same, c.weight, -c.idx)
        chosen = max(group, key=pick)
    else:
        def cost(c: _Cand):
            d = sum(edit_distance(c.texts, o.texts) * o.weight for o in cands if o is not c)
            return (d, c.marked, -c.weight, c.idx)
        chosen = min(cands, key=cost)

    cols = multi_align([c.texts for c in cands])
    agreement = (sum(1 for col in cols if None not in col and len(set(col)) == 1) / len(cols)) if cols else 1.0

    alternatives: list[str] = []
    seen = {chosen.key}
    for c in cands:
        if c.key not in seen:
            seen.add(c.key)
            alternatives.append(c.orig)

    others: list[tuple[str, list[Token]]] = [(c.orig, c.toks) for c in cands if c is not chosen]
    for c in cands:
        marks = find_markers(c.orig)
        for m in range(len(marks)):
            v = _variant(c.orig, marks, m)
            others.append((v, norm_spans(v, mode, resolve=True)))
    spans = _spans(chosen, others, mode) if (level != "einig" or MARK_I in chosen.orig) else []

    return ConsensusResult(
        text=chosen.orig, level=level, agreement=round(agreement, 4), chosen_index=chosen.idx,
        votes=dict(votes), alternatives=alternatives, uncertain_spans=spans,
        illegible=any(MARK_I in c.orig for c in cands),
    )
