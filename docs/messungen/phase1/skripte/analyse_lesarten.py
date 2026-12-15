"""Wie viele Formeln wären exakt, wenn man in jedem Unsicher-Kasten die richtige Lesart antippt?"""
import json, itertools, sys
from notiz2paper.eval import metrics as M
from notiz2paper.latex.align import edit_distance

def _brace(s, i):
    if i >= len(s) or s[i] != "{": return None
    d = 0
    for j in range(i, len(s)):
        d += (s[j] == "{") - (s[j] == "}")
        if d == 0: return s[i + 1:j], j + 1
    return None

def variants(s):
    k = s.find("\\unsicher")
    if k < 0:
        yield s; return
    a = _brace(s, k + 9)
    b = _brace(s, a[1]) if a else None
    if not b:
        yield s; return
    for opt in (a[0], b[0]):
        for rest in variants(s[b[1]:]):
            for head in variants(opt):
                yield s[:k] + head + rest

for v in sys.argv[2:]:
    det = json.load(open(f"{sys.argv[1]}/details_{v}.json"))
    n = ex = ex_alt = 0
    for pg in det:
        for p in pg["score"]["pairs"]:
            if p["gt"] is None: continue
            n += 1; ex += p["exact"]
            if p["pred"] is None: continue
            g = M._toks(p["gt"], "math")
            best = min(edit_distance(M._toks(x, "math"), g) for x in itertools.islice(variants(p["pred"]), 64))
            ex_alt += best == 0
    print(f"{v}: exakt {ex}/{n}; mit richtiger Lesart in den Kästen: {ex_alt}/{n} = {ex_alt/n:.3f}")
