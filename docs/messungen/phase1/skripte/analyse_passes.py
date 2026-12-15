"""Einzel-Durchläufe (A, B, C, M) getrennt bewerten, Stichentscheid-Fälle zählen."""
import json, sys, dataclasses
from pathlib import Path
from notiz2paper.types import Item
from notiz2paper.recognize.pipeline import items_to_blocks
from notiz2paper.latex import parse_page_tex
from notiz2paper.latex.consensus import consensus
from notiz2paper.eval.metrics import score_page, aggregate

aus = Path(sys.argv[1]); daten = Path(sys.argv[2])
det = json.load(open(aus / "details_V3+Mv.json"))
names = {f.name for f in dataclasses.fields(Item)}
FORM = {"formel", "nebenrechnung", "einfuegung", "unbekannt"}

def mk(d, latex=None):
    kw = {k: v for k, v in d.items() if k in names}
    if latex is not None:
        kw["latex"] = latex
    return Item(**kw)

res = {}
for P in ["A", "B", "C", "M"]:
    scores = []
    for pg in det:
        gt = parse_page_tex((daten / f"{pg['seite']}.tex").read_text("utf-8"))
        items = []
        for d in pg["items"]:
            p = (d.get("passes") or {}).get(P)
            items.append(mk(d, p if (p is not None and str(p).strip()) else None))
        scores.append(score_page(items_to_blocks(items), gt))
    a = aggregate(scores)
    res[P] = a
    print(f"{P}: exakt {a['n_exact']}/{a['n_gt_formulas']} = {a['exact_rate']:.3f}  Formel-CER {a['formula_cer']:.4f}  Text-CER {a['text_cer']:.4f}")

# Stichentscheid-Statistik: wie oft A/B/C uneinig, wie oft M mit einem Kandidaten übereinstimmt
from notiz2paper.latex.normalize import normalize
n_form = n_uneinig = n_m_trifft = n_m_any = 0
for pg in det:
    for d in pg["items"]:
        ps = d.get("passes") or {}
        if d.get("kind") not in ("formel",) or not all(k in ps for k in "ABC"):
            continue
        n_form += 1
        c = consensus([ps["A"], ps["B"], ps["C"]])
        keys = [normalize(ps[k]) for k in "ABC"]
        m = ps.get("M")
        if m and normalize(m) in keys:
            n_m_any += 1
        if c.level == "uneinig":
            n_uneinig += 1
            if m and normalize(m) in keys:
                n_m_trifft += 1
print(f"Formel-Einheiten mit A/B/C: {n_form}; davon uneinig: {n_uneinig}; M stimmt dort mit einem Kandidaten überein: {n_m_trifft}; M stimmt insgesamt mit mind. einem Kandidaten überein: {n_m_any}")
json.dump({k: {kk: v[kk] for kk in ('n_exact','n_gt_formulas','exact_rate','formula_cer','text_cer','total_cer')} for k, v in res.items()} | {"stichentscheid": {"formeln": n_form, "uneinig": n_uneinig, "m_trifft_bei_uneinig": n_m_trifft, "m_trifft_gesamt": n_m_any}}, open(aus / "einzeldurchlaeufe.json", "w"), indent=1)
