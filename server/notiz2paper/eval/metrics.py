"""Genauigkeit einer Seite: Token-Fehlerrate der Formeln, exakt richtige Formeln, Text-Fehlerrate,
Ampel-Kalibrierung (wie gut zeigen gelb/rot die falschen Formeln an?)."""
from __future__ import annotations

from dataclasses import dataclass, field

from ..latex.align import edit_distance
from ..latex.normalize import join_tokens, norm_spans
from ..latex.texparse import Block, _split_lines

COLORS = ("gruen", "gelb", "rot", "ohne")


@dataclass
class PageScore:
    formula_errors: int = 0
    formula_tokens: int = 0
    formula_cer: float = 0.0
    n_gt_formulas: int = 0
    n_pred_formulas: int = 0
    n_exact: int = 0
    exact_rate: float = 0.0
    text_errors: int = 0
    text_chars: int = 0
    text_cer: float = 0.0
    total_errors: int = 0
    total_len: int = 0
    total_cer: float = 0.0
    pairs: list[dict] = field(default_factory=list)


def _get(b, key, default=None):
    if isinstance(b, dict):
        return b.get(key, default)
    return getattr(b, key, default)


def _rate(err: int, n: int) -> float:
    if n:
        return err / n
    return 0.0 if err == 0 else 1.0


# Aufrecht (\\mathrm{tr}) oder kursiv (tr) ist auf einem Handschriftfoto nicht zu sehen. Mit True
# zählt die Messung das nicht als Fehler (Standard). ``run_eval --streng`` schaltet das ab.
UPRIGHT_TOLERANT = True


def _drop_upright(toks: list[str]) -> list[str]:
    """``\\mathrm{tr}`` -> ``tr``, wenn in der Klammer nur lateinische Einzelbuchstaben stehen."""
    out: list[str] = []
    i, n = 0, len(toks)
    while i < n:
        if toks[i] == "\\mathrm" and i + 1 < n and toks[i + 1] == "{":
            j = i + 2
            while j < n and len(toks[j]) == 1 and toks[j].isascii() and toks[j].isalpha():
                j += 1
            if j < n and toks[j] == "}" and j > i + 2:
                out.extend(toks[i + 2:j])
                i = j + 1
                continue
        out.append(toks[i])
        i += 1
    return out


def _toks(latex: str, mode: str) -> list[str]:
    """Normalisierte Tokens; ``\\unsicher{a}{b}`` zählt als ``a``, ``\\unleserlich`` bleibt (Fehler)."""
    toks = [t.text for t in norm_spans(latex or "", mode, resolve=True)]
    return _drop_upright(toks) if UPRIGHT_TOLERANT else toks


def _formula_lines(blocks) -> list[dict]:
    out = []
    for b in blocks:
        if _get(b, "kind") != "formel":
            continue
        latex = _get(b, "latex", "") or ""
        lines = _split_lines(latex) if "\\\\" in latex else [latex]
        for ln in lines:
            toks = _toks(ln, "math")
            if not toks and not ln.strip():
                continue
            out.append({"latex": ln, "toks": toks, "key": join_tokens(toks),
                        "confidence": _get(b, "confidence"),
                        "marked": "\\unsicher" in ln or "\\unleserlich" in ln,
                        "illegible": "\\unleserlich" in ln})
    return out


def _nw(gf: list[dict], pf: list[dict]) -> list[tuple[int | None, int | None, int]]:
    """Needleman-Wunsch über Formelzeilen (Ersetzen = normierte Token-Distanz, Lücke = 1)."""
    n, m = len(gf), len(pf)
    ed = [[edit_distance(g["toks"], p["toks"]) for p in pf] for g in gf]
    cost = [[ed[i][j] / max(len(gf[i]["toks"]), len(pf[j]["toks"]), 1) for j in range(m)] for i in range(n)]
    D = [[0.0] * (m + 1) for _ in range(n + 1)]
    for i in range(1, n + 1):
        D[i][0] = float(i)
    for j in range(1, m + 1):
        D[0][j] = float(j)
    for i in range(1, n + 1):
        for j in range(1, m + 1):
            D[i][j] = min(D[i - 1][j - 1] + cost[i - 1][j - 1], D[i - 1][j] + 1, D[i][j - 1] + 1)
    out = []
    i, j = n, m
    while i > 0 or j > 0:
        if i > 0 and j > 0 and abs(D[i][j] - (D[i - 1][j - 1] + cost[i - 1][j - 1])) < 1e-9:
            out.append((i - 1, j - 1, ed[i - 1][j - 1]))
            i, j = i - 1, j - 1
        elif i > 0 and abs(D[i][j] - (D[i - 1][j] + 1)) < 1e-9:
            out.append((i - 1, None, len(gf[i - 1]["toks"])))
            i -= 1
        else:
            out.append((None, j - 1, len(pf[j - 1]["toks"])))
            j -= 1
    out.reverse()
    return out


def _page_units(blocks) -> list[str]:
    units: list[str] = []
    for b in blocks:
        kind = _get(b, "kind")
        if kind == "skizze":
            continue
        latex = _get(b, "latex", "") or ""
        if kind == "text":
            toks = _toks(latex, "text")
        else:
            lines = _split_lines(latex) if "\\\\" in latex else [latex]
            toks = [t for ln in lines for t in _toks(ln, "math")]
        if toks:
            if units:
                units.append("\n")
            units.extend(toks)
    return units


def score_page(pred: list[Block | dict], gt: list[Block]) -> PageScore:
    """Vergleicht vorhergesagte Blöcke einer Seite mit der Grundwahrheit."""
    gf, pf = _formula_lines(gt), _formula_lines(pred)
    sc = PageScore(n_gt_formulas=len(gf), n_pred_formulas=len(pf))
    for gi, pj, err in _nw(gf, pf):
        g = gf[gi] if gi is not None else None
        p = pf[pj] if pj is not None else None
        exact = bool(g and p and g["key"] == p["key"] and not p["illegible"])
        sc.formula_errors += err
        sc.n_exact += exact
        sc.pairs.append({
            "gt": g["latex"] if g else None, "pred": p["latex"] if p else None, "errors": err,
            "exact": exact, "confidence": p["confidence"] if p else None,
            "marked": bool(p and p["marked"]), "gt_tokens": len(g["toks"]) if g else 0,
        })
    sc.formula_tokens = sum(len(g["toks"]) for g in gf)
    sc.formula_cer = _rate(sc.formula_errors, sc.formula_tokens)
    sc.exact_rate = sc.n_exact / len(gf) if gf else (1.0 if not pf else 0.0)

    def text_of(blocks):
        return " ".join((_get(b, "latex", "") or "").strip() for b in blocks if _get(b, "kind") == "text")
    gt_text, pr_text = _toks(text_of(gt), "text"), _toks(text_of(pred), "text")
    sc.text_errors = edit_distance(pr_text, gt_text)
    sc.text_chars = len(gt_text)
    sc.text_cer = _rate(sc.text_errors, sc.text_chars)

    gu, pu = _page_units(gt), _page_units(pred)
    sc.total_errors = edit_distance(pu, gu)
    sc.total_len = len(gu)
    sc.total_cer = _rate(sc.total_errors, sc.total_len)
    return sc


def aggregate(scores: list[PageScore]) -> dict:
    """Mikro-Mittel über alle Seiten + Ampel-Kalibrierung."""
    agg: dict = {"n_seiten": len(scores)}
    for k in ("formula_errors", "formula_tokens", "n_gt_formulas", "n_pred_formulas", "n_exact",
              "text_errors", "text_chars", "total_errors", "total_len"):
        agg[k] = sum(getattr(s, k) for s in scores)
    agg["formula_cer"] = _rate(agg["formula_errors"], agg["formula_tokens"])
    agg["text_cer"] = _rate(agg["text_errors"], agg["text_chars"])
    agg["total_cer"] = _rate(agg["total_errors"], agg["total_len"])
    agg["exact_rate"] = agg["n_exact"] / agg["n_gt_formulas"] if agg["n_gt_formulas"] else 0.0
    amp = {c: {"n": 0, "exakt": 0, "anteil_exakt": None} for c in COLORS}
    n_wrong = n_wrong_flag = n_right = n_right_flag = 0
    for s in scores:
        for p in s.pairs:
            if p["pred"] is None:
                continue
            c = p["confidence"] if p["confidence"] in amp else "ohne"
            amp[c]["n"] += 1
            amp[c]["exakt"] += bool(p["exact"])
            flagged = c in ("gelb", "rot") or p.get("marked", False)
            if p["exact"]:
                n_right += 1
                n_right_flag += flagged
            else:
                n_wrong += 1
                n_wrong_flag += flagged
    for c in COLORS:
        if amp[c]["n"]:
            amp[c]["anteil_exakt"] = amp[c]["exakt"] / amp[c]["n"]
    agg["ampel"] = amp
    agg["n_falsch"] = n_wrong
    agg["n_falsch_markiert"] = n_wrong_flag
    agg["fehler_erkennungsrate"] = n_wrong_flag / n_wrong if n_wrong else None
    agg["n_richtig"] = n_right
    agg["n_richtig_markiert"] = n_right_flag
    agg["fehlalarm_quote"] = n_right_flag / n_right if n_right else None
    return agg


def _pct(x) -> str:
    return "–" if x is None else f"{100 * x:.1f} %"


def format_report(agg: dict, *, title: str) -> str:
    """Markdown-Bericht (deutsch)."""
    rows = [
        ("Seiten", str(agg.get("n_seiten", 0))),
        ("Zeichenfehlerrate Formeln (Token)",
         f"{_pct(agg['formula_cer'])} ({agg['formula_errors']}/{agg['formula_tokens']})"),
        ("Komplett richtige Formeln", f"{_pct(agg['exact_rate'])} ({agg['n_exact']}/{agg['n_gt_formulas']})"),
        ("Formelzeilen erkannt / erwartet", f"{agg['n_pred_formulas']} / {agg['n_gt_formulas']}"),
        ("Zeichenfehlerrate Text", f"{_pct(agg['text_cer'])} ({agg['text_errors']}/{agg['text_chars']})"),
        ("Zeichenfehlerrate gesamt", f"{_pct(agg['total_cer'])} ({agg['total_errors']}/{agg['total_len']})"),
    ]
    out = [f"# {title}", "", "| Kennzahl | Wert |", "|---|---|"]
    out += [f"| {a} | {b} |" for a, b in rows]
    out += ["", "## Ampel-Kalibrierung", "", "| Ampel | Formeln | davon exakt richtig | Anteil exakt |",
            "|---|---|---|---|"]
    names = {"gruen": "grün", "gelb": "gelb", "rot": "rot", "ohne": "ohne Angabe"}
    for c in COLORS:
        a = agg["ampel"][c]
        if a["n"] or c != "ohne":
            out.append(f"| {names[c]} | {a['n']} | {a['exakt']} | {_pct(a['anteil_exakt'])} |")
    out += ["", f"- Fehler-Erkennungsrate (falsche Formeln gelb/rot oder markiert): "
                f"{_pct(agg['fehler_erkennungsrate'])} ({agg['n_falsch_markiert']}/{agg['n_falsch']})",
            f"- Fehlalarm-Quote (richtige Formeln gelb/rot oder markiert): "
            f"{_pct(agg['fehlalarm_quote'])} ({agg['n_richtig_markiert']}/{agg['n_richtig']})", ""]
    return "\n".join(out)
