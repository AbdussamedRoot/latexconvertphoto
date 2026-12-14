"""Symbolbank: handgeschriebene Einzelglyphen aus MathWriting.

Quelle: ``symbols.jsonl`` (Verweise ``sourceSampleId`` + ``strokeIndices`` + ``label``)
und die referenzierten Quell-InkMLs in ``train/`` des MathWriting-Datensatzes
(Google 2024, CC BY-NC-SA 4.0).

Für den Betrieb ohne den 600-MB-Datensatz wird ein kleiner, *abgeleiteter* Cache
(``data/glyphen.npz``) gelesen: normierte, vereinfachte Strichzüge aller Glyph-Instanzen
(Ursprung = linke obere Ecke der Bounding-Box, größere Kantenlänge = 1, y nach unten)
plus eine kleine Auswahl kompletter Ausdrücke aus ``test/`` (``data/mathwriting_auswahl.npz``).
Neu bauen: ``python3 -m notiz2paper.synth.symbols --cache-bauen [--mathwriting DIR]``.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable, Optional, Sequence

import numpy as np

from .inkml import Ink, load_inkml, strokes_bbox

DATA_DIR = Path(__file__).resolve().parent / "data"
GLYPH_CACHE = DATA_DIR / "glyphen.npz"
EXPR_CACHE = DATA_DIR / "mathwriting_auswahl.npz"

#: Standardpfad des entpackten Datensatzes (überschreibbar per Umgebungsvariable).
_DEFAULT_MW = "/tmp/claude-0/s/551244110333/scratchpad/data/mathwriting/mathwriting-2024"

#: Symbole, die nicht aus der Bank kommen, sondern synthetisch gezeichnet werden
#: (die MathWriting-Instanzen von Punkten sind oft fehlsegmentiert).
SYNTHETIC_SYMBOLS = {".", "\\cdot", "\\dot", "\\ldotp"}

_Q = 16384.0  # Quantisierung der normierten Koordinaten (int16)


def mathwriting_dir() -> Optional[Path]:
    """Pfad zum entpackten MathWriting-Datensatz oder ``None``."""
    cand = os.environ.get("N2P_MATHWRITING") or _DEFAULT_MW
    p = Path(cand)
    if (p / "symbols.jsonl").is_file():
        return p
    return None


# ---------------------------------------------------------------------------
# Geometrie-Helfer
# ---------------------------------------------------------------------------

def rdp(points: np.ndarray, eps: float) -> np.ndarray:
    """Ramer-Douglas-Peucker-Vereinfachung einer Polylinie (N, 2)."""
    n = len(points)
    if n < 3:
        return points
    keep = np.zeros(n, dtype=bool)
    keep[0] = keep[-1] = True
    stack = [(0, n - 1)]
    while stack:
        i0, i1 = stack.pop()
        if i1 <= i0 + 1:
            continue
        a, b = points[i0], points[i1]
        seg = points[i0 + 1:i1]
        ab = b - a
        L = float(np.hypot(*ab))
        if L < 1e-12:
            d = np.hypot(*(seg - a).T)
        else:
            d = np.abs(ab[0] * (seg[:, 1] - a[1]) - ab[1] * (seg[:, 0] - a[0])) / L
        k = int(np.argmax(d))
        if d[k] > eps:
            j = i0 + 1 + k
            keep[j] = True
            stack.append((i0, j))
            stack.append((j, i1))
    return points[keep]


def _dedupe(p: np.ndarray) -> np.ndarray:
    if len(p) < 2:
        return p
    d = np.hypot(*np.diff(p, axis=0).T)
    keep = np.concatenate([[True], d > 1e-9])
    return p[keep]


def _smooth(p: np.ndarray) -> np.ndarray:
    """Leichte Glättung (Fenster 3), Endpunkte bleiben."""
    if len(p) < 4:
        return p
    q = p.copy()
    q[1:-1] = (p[:-2] + 2 * p[1:-1] + p[2:]) / 4.0
    return q


def estimate_lean(strokes: Sequence[np.ndarray]) -> float:
    """Neigung (dx/dy, positiv = oben nach rechts geneigt) steiler Segmente; 0 = unbekannt."""
    num = 0.0
    den = 0.0
    for s in strokes:
        if len(s) < 2:
            continue
        d = np.diff(s, axis=0)
        dx, dy = d[:, 0], d[:, 1]
        L = np.hypot(dx, dy)
        steep = np.abs(dy) > 1.7 * np.abs(dx)
        if not np.any(steep):
            continue
        sgn = np.sign(dy[steep])
        # y nach unten: Strich von oben nach unten (dy>0) mit dx<0 ist nach rechts geneigt
        lean = -(dx[steep] * sgn) / np.abs(dy[steep])
        num += float(np.sum(lean * L[steep]))
        den += float(np.sum(L[steep]))
    if den < 0.35:  # zu wenig steile Anteile
        return 0.0
    return float(np.clip(num / den, -0.45, 0.45))


def normalize_strokes(strokes: Sequence[np.ndarray]) -> tuple[list[np.ndarray], float, float]:
    """Auf Bounding-Box-Ursprung verschieben, größere Kante = 1. -> (strokes, w, h)."""
    x0, y0, x1, y1 = strokes_bbox(list(strokes))
    m = max(x1 - x0, y1 - y0, 1e-9)
    out = [((s - [x0, y0]) / m).astype(np.float64) for s in strokes]
    return out, (x1 - x0) / m, (y1 - y0) / m


def raster_feature(strokes: Sequence[np.ndarray], w: float, h: float, size: int = 32) -> np.ndarray:
    """Kleines, weichgezeichnetes Rasterbild (für Typikalitäts-Bewertung)."""
    import cv2

    S = 4
    canvas = np.zeros((size * S, size * S), np.uint8)
    pad = 0.08
    scale = (1 - 2 * pad) * size * S
    offx = (size * S - w * scale) / 2
    offy = (size * S - h * scale) / 2
    for s in strokes:
        q = np.round((s * scale + [offx, offy]) * 4).astype(np.int32)  # shift=2
        if len(q) == 1:
            cv2.circle(canvas, tuple(int(v) for v in q[0]), 2 * 4, 255, -1, cv2.LINE_AA, 2)
        else:
            cv2.polylines(canvas, [q], False, 255, 2 * S, cv2.LINE_AA, 2)
    img = cv2.resize(canvas, (size, size), interpolation=cv2.INTER_AREA).astype(np.float32) / 255
    img = cv2.GaussianBlur(img, (0, 0), 1.2)
    n = float(np.linalg.norm(img))
    return (img / n).ravel() if n > 0 else img.ravel()


# ---------------------------------------------------------------------------
# Datentypen
# ---------------------------------------------------------------------------

@dataclass
class Glyph:
    """Eine handgeschriebene Glyph-Instanz (normiert)."""

    label: str
    strokes: list[np.ndarray]     # je (N, 2) float64, y nach unten, in [0, w] x [0, h]
    w: float                      # Breite (größere Kante = 1)
    h: float
    lean: float = 0.0             # geschätzte Neigung (dx/dy)
    score: float = 0.0            # Typikalität 0..1 (1 = sehr typisch)
    source: str = ""              # sourceSampleId


@dataclass
class Expression:
    """Ein kompletter, echt handgeschriebener Ausdruck (MathWriting ``test/``)."""

    label: str                    # normalizedLabel (Ground Truth)
    strokes: list[np.ndarray]     # normiert wie Glyph (größere Kante = 1)
    w: float
    h: float
    sample_id: str = ""
    x_height: float = 0.0         # geschätzte x-Höhe in normierten Einheiten


class MissingSymbolError(KeyError):
    """Ein benötigtes Symbol fehlt in der Symbolbank."""

    def __init__(self, symbols: Iterable[str], latex: str = ""):
        self.symbols = sorted(set(symbols))
        self.latex = latex
        super().__init__(f"Symbol(e) fehlen in der Symbolbank: {', '.join(self.symbols)}"
                         + (f" (in {latex!r})" if latex else ""))


class SymbolBank:
    """Alle Glyph-Instanzen je Label."""

    def __init__(self, glyphs: dict[str, list[Glyph]]):
        self._g = {k: sorted(v, key=lambda g: -g.score) for k, v in glyphs.items() if v}

    # -- Abfragen ------------------------------------------------------------
    def labels(self) -> set[str]:
        return set(self._g)

    def __contains__(self, label: str) -> bool:
        return label in self._g

    def instances(self, label: str) -> list[Glyph]:
        try:
            return self._g[label]
        except KeyError:
            raise MissingSymbolError([label]) from None

    def good_instances(self, label: str, frac: float = 0.6, minimum: int = 6) -> list[Glyph]:
        """Die typischsten Instanzen (sortiert nach Typikalität)."""
        inst = self.instances(label)
        k = max(minimum, int(round(len(inst) * frac)))
        return inst[:k]

    def sample(self, label: str, rng: np.random.Generator, frac: float = 0.6) -> Glyph:
        inst = self.good_instances(label, frac)
        return inst[int(rng.integers(len(inst)))]

    def __len__(self) -> int:
        return sum(len(v) for v in self._g.values())

    # -- Cache ---------------------------------------------------------------
    def save(self, path: Path) -> None:
        labels = sorted(self._g)
        inst_label, inst_w, inst_h, inst_lean, inst_score, inst_src = [], [], [], [], [], []
        inst_s0, inst_ns, st_p0, st_np = [], [], [], []
        pts: list[np.ndarray] = []
        npts = 0
        nst = 0
        for li, lab in enumerate(labels):
            for g in self._g[lab]:
                inst_label.append(li)
                inst_w.append(g.w)
                inst_h.append(g.h)
                inst_lean.append(g.lean)
                inst_score.append(g.score)
                inst_src.append(g.source)
                inst_s0.append(nst)
                inst_ns.append(len(g.strokes))
                for s in g.strokes:
                    q = np.round(np.asarray(s) * _Q).astype(np.int16)
                    pts.append(q)
                    st_p0.append(npts)
                    st_np.append(len(q))
                    npts += len(q)
                    nst += 1
        path.parent.mkdir(parents=True, exist_ok=True)
        np.savez_compressed(
            path,
            labels=np.array(labels),
            inst_label=np.array(inst_label, np.int16),
            inst_w=np.array(inst_w, np.float32), inst_h=np.array(inst_h, np.float32),
            inst_lean=np.array(inst_lean, np.float32), inst_score=np.array(inst_score, np.float32),
            inst_src=np.array(inst_src), inst_s0=np.array(inst_s0, np.int32),
            inst_ns=np.array(inst_ns, np.int16), st_p0=np.array(st_p0, np.int32),
            st_np=np.array(st_np, np.int32),
            points=np.concatenate(pts) if pts else np.zeros((0, 2), np.int16),
        )

    @classmethod
    def load(cls, path: Path) -> "SymbolBank":
        with np.load(path, allow_pickle=False) as zf:
            z = {k: zf[k] for k in zf.files}
        labels = [str(s) for s in z["labels"]]
        points = z["points"].astype(np.float64) / _Q
        st_p0, st_np = z["st_p0"].tolist(), z["st_np"].tolist()
        inst_label = z["inst_label"].tolist()
        inst_s0, inst_ns = z["inst_s0"].tolist(), z["inst_ns"].tolist()
        inst_w, inst_h = z["inst_w"].tolist(), z["inst_h"].tolist()
        inst_lean, inst_score = z["inst_lean"].tolist(), z["inst_score"].tolist()
        inst_src = [str(v) for v in z["inst_src"]]
        glyphs: dict[str, list[Glyph]] = {}
        for i in range(len(inst_label)):
            lab = labels[inst_label[i]]
            s0, ns = inst_s0[i], inst_ns[i]
            strokes = [points[st_p0[j]:st_p0[j] + st_np[j]] for j in range(s0, s0 + ns)]
            glyphs.setdefault(lab, []).append(Glyph(
                label=lab, strokes=strokes, w=inst_w[i], h=inst_h[i], lean=inst_lean[i],
                score=inst_score[i], source=inst_src[i]))
        return cls(glyphs)


# ---------------------------------------------------------------------------
# Aufbau aus dem Datensatz
# ---------------------------------------------------------------------------

def _prepare_strokes(raw: Sequence[np.ndarray], eps: float = 0.0035) -> tuple[list[np.ndarray], float, float, float]:
    strokes = [_smooth(_dedupe(np.asarray(s, np.float64))) for s in raw if len(s)]
    norm, w, h = normalize_strokes(strokes)
    lean = estimate_lean(norm)
    simp = [rdp(s, eps) for s in norm]
    return simp, w, h, lean


#: Labels, die sich nur in Größe/Lage unterscheiden (Verwechslung innerhalb der Gruppe
#: ist bei der Qualitätsbewertung erlaubt).
SHAPE_GROUPS = [
    {"o", "O", "0", "\\circ"}, {"c", "C"}, {"s", "S"}, {"u", "U"}, {"v", "V"}, {"w", "W"},
    {"x", "X", "\\times"}, {"z", "Z"}, {"p", "P"}, {"k", "K"}, {"1", "l", "|", "I"},
    {",", "\\prime"}, {"-", "\\frac", "\\overline", "\\underline"},
    {".", "\\cdot", "\\dot", "\\bullet"}, {"\\Sigma", "\\sum"}, {"\\Pi", "\\prod"},
    {"\\wedge", "\\Lambda", "\\bigwedge"}, {"\\vee", "\\bigvee"}, {"\\cup", "\\bigcup"},
    {"\\cap", "\\bigcap"}, {"\\oplus", "\\bigoplus"}, {"\\phi", "\\emptyset"},
    {"\\Delta", "\\triangle"}, {"<", "\\langle"}, {">", "\\rangle"},
    {"\\rightarrow", "\\longrightarrow"}, {"\\iff", "\\Leftrightarrow"},
]


def _group_of(label: str) -> str:
    for i, g in enumerate(SHAPE_GROUPS):
        if label in g:
            return f"#g{i}"
    if label.startswith("\\mathbb{"):
        return label[8:9]
    return label


def _score_glyphs(glyphs: dict[str, list[Glyph]], feats: dict[str, list[np.ndarray]], k: int = 8) -> None:
    """Qualität je Instanz: Typikalität (Nähe zum Mittelbild des Labels) und
    kNN-Reinheit (die ähnlichsten Glyphen aller Labels gehören zur selben Formgruppe)."""
    labs = sorted(glyphs)
    F = np.concatenate([np.stack(feats[l]) for l in labs]).astype(np.float32)
    grp = np.array([_group_of(l) for l in labs for _ in glyphs[l]])
    purity = np.zeros(len(F), np.float32)
    for a in range(0, len(F), 1024):
        sim = F[a:a + 1024] @ F.T
        for r in range(sim.shape[0]):
            sim[r, a + r] = -1.0
        nn = np.argpartition(-sim, k, axis=1)[:, :k]
        purity[a:a + 1024] = (grp[nn] == grp[a:a + 1024, None]).mean(axis=1)
    pos = 0
    for lab in labs:
        gl = glyphs[lab]
        Fl = np.stack(feats[lab])
        d = np.linalg.norm(Fl - Fl.mean(axis=0), axis=1)
        rank = np.argsort(np.argsort(d))
        typ = 1.0 - rank / max(1, len(gl) - 1)
        pur = purity[pos:pos + len(gl)]
        pos += len(gl)
        comb = 0.55 * typ + 0.45 * pur
        if lab == "\\epsilon":
            # ε (einzügig) bevorzugen, damit es nicht wie ∈ aussieht
            comb = comb + np.array([0.5 if len(g.strokes) == 1 else 0.0 for g in gl])
        r2 = np.argsort(np.argsort(-comb))
        for g, rr in zip(gl, r2):
            g.score = float(1.0 - rr / max(1, len(gl) - 1))


def build_bank(mw_dir: Path, labels: Optional[set[str]] = None, verbose: bool = False) -> SymbolBank:
    """Symbolbank aus ``symbols.jsonl`` + Quell-InkMLs (``train/``) aufbauen."""
    entries = []
    with open(mw_dir / "symbols.jsonl", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            d = json.loads(line)
            if labels is not None and d.get("label") not in labels:
                continue
            entries.append(d)
    inks: dict[str, Ink] = {}
    glyphs: dict[str, list[Glyph]] = {}
    feats: dict[str, list[np.ndarray]] = {}
    for n, d in enumerate(entries):
        sid = str(d["sourceSampleId"])
        if not re.fullmatch(r"[0-9a-f]{16}", sid):
            continue
        if sid not in inks:
            p = mw_dir / "train" / f"{sid}.inkml"
            if not p.is_file():
                continue
            inks[sid] = load_inkml(p)
        ink = inks[sid]
        idx = [int(i) for i in d.get("strokeIndices", []) if 0 <= int(i) < len(ink.strokes)]
        raw = [ink.strokes[i] for i in idx if len(ink.strokes[i])]
        if not raw:
            continue
        strokes, w, h, lean = _prepare_strokes(raw)
        lab = str(d["label"])
        g = Glyph(label=lab, strokes=strokes, w=w, h=h, lean=lean, source=sid)
        glyphs.setdefault(lab, []).append(g)
        feats.setdefault(lab, []).append(raster_feature(strokes, w, h))
        if verbose and n % 1000 == 0:
            print(f"  {n}/{len(entries)} Glyphen", file=sys.stderr)
    _score_glyphs(glyphs, feats)
    return SymbolBank(glyphs)


# ---------------------------------------------------------------------------
# Auswahl echter Ausdrücke aus test/
# ---------------------------------------------------------------------------

_GREEK = ("alpha|beta|gamma|delta|epsilon|zeta|eta|theta|vartheta|iota|kappa|lambda|mu|nu|xi|pi|rho|"
          "sigma|tau|upsilon|phi|varphi|chi|psi|omega|Gamma|Delta|Theta|Lambda|Xi|Pi|Sigma|Phi|Psi|Omega")
_BAD = re.compile(r"\\(begin|end|mathbb|text|left|right|operatorname|bigcup|bigcap|bigoplus|bigwedge|"
                  r"aleph|models|Vdash|vdash|sqsubseteq|not|neg|exists|forall|subset|supset|cap|cup|"
                  r"emptyset|lceil|rceil|lfloor|rfloor|\\\\)|\\\\|&|\|\||sqrt\(|/\w+\(")


def _expression_candidate(label: str) -> bool:
    if not label or len(label) < 9 or len(label) > 48:
        return False
    if _BAD.search(label):
        return False
    has_greek = re.search(r"\\(" + _GREEK + r")(?![a-zA-Z])", label) is not None
    has_op = ("\\partial" in label) or ("\\nabla" in label)
    has_idx = ("_" in label) or ("^" in label)
    return has_idx and (has_greek or has_op)


def select_expressions(mw_dir: Path, max_count: int = 260, seed: int = 7,
                       verbose: bool = False) -> list[Expression]:
    """Geeignete echte Ausdrücke aus ``test/`` wählen (bevorzugt Griechisch, Indizes, ∂, ∇)."""
    from .compose import layout_metrics  # spät importieren (matplotlib)

    test_dir = mw_dir / "test"
    files = sorted(p for p in test_dir.glob("*.inkml") if re.fullmatch(r"[0-9a-f]{16}\.inkml", p.name))
    cands: list[tuple[float, Expression]] = []
    seen: set[str] = set()
    rng = np.random.default_rng(seed)
    for n, p in enumerate(files):
        ink = load_inkml(p)
        lab = ink.label
        if lab in seen or not _expression_candidate(lab):
            continue
        if ink.annotations.get("inkCreationMethod", "human") != "human":
            continue
        raw = [s for s in ink.strokes if len(s)]
        if len(raw) < 3 or len(raw) > 60:
            continue
        try:
            lm = layout_metrics(lab)
        except Exception:
            continue
        strokes, w, h, _ = _prepare_strokes(raw, eps=0.0025)
        if h <= 0 or w <= 0:
            continue
        # Konsistenz Ink <-> Layout: Seitenverhältnis darf nicht völlig abweichen
        ar_ink = w / h
        ar_lay = lm["width"] / max(lm["height"], 1e-6)
        ratio = ar_ink / ar_lay
        if not (0.55 < ratio < 1.9):
            continue
        # x-Höhe der Tinte aus dem Layout (Gesamthöhe in x-Höhen-Einheiten)
        xh = h / max(lm["height"], 1e-6)
        score = 0.0
        score += 2.0 * len(re.findall(r"\\(" + _GREEK + r")(?![a-zA-Z])", lab))
        score += 2.5 * (lab.count("\\partial") + lab.count("\\nabla"))
        score += 1.0 * (lab.count("_") + lab.count("^"))
        score -= 0.8 * abs(np.log(ratio))
        score += float(rng.uniform(0, 1.5))
        seen.add(lab)
        cands.append((score, Expression(label=lab, strokes=strokes, w=w, h=h,
                                        sample_id=ink.sample_id, x_height=float(xh))))
        if verbose and n % 1000 == 0:
            print(f"  {n}/{len(files)} Testausdrücke, {len(cands)} Kandidaten", file=sys.stderr)
    cands.sort(key=lambda t: -t[0])
    return [e for _, e in cands[:max_count]]


def save_expressions(exprs: Sequence[Expression], path: Path) -> None:
    pts, st_p0, st_np, e_s0, e_ns = [], [], [], [], []
    npts = nst = 0
    for e in exprs:
        e_s0.append(nst)
        e_ns.append(len(e.strokes))
        for s in e.strokes:
            q = np.round(np.asarray(s) * _Q).astype(np.int16)
            pts.append(q)
            st_p0.append(npts)
            st_np.append(len(q))
            npts += len(q)
            nst += 1
    path.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(
        path,
        labels=np.array([e.label for e in exprs]),
        sample_ids=np.array([e.sample_id for e in exprs]),
        w=np.array([e.w for e in exprs], np.float32), h=np.array([e.h for e in exprs], np.float32),
        x_height=np.array([e.x_height for e in exprs], np.float32),
        e_s0=np.array(e_s0, np.int32), e_ns=np.array(e_ns, np.int32),
        st_p0=np.array(st_p0, np.int32), st_np=np.array(st_np, np.int32),
        points=np.concatenate(pts) if pts else np.zeros((0, 2), np.int16),
    )


def load_expressions(path: Path = EXPR_CACHE) -> list[Expression]:
    with np.load(path, allow_pickle=False) as zf:
        z = {k: zf[k] for k in zf.files}
    points = z["points"].astype(np.float64) / _Q
    st_p0, st_np = z["st_p0"].tolist(), z["st_np"].tolist()
    e_s0, e_ns = z["e_s0"].tolist(), z["e_ns"].tolist()
    out = []
    for i in range(len(z["labels"])):
        s0, ns = e_s0[i], e_ns[i]
        strokes = [points[st_p0[j]:st_p0[j] + st_np[j]] for j in range(s0, s0 + ns)]
        out.append(Expression(label=str(z["labels"][i]), strokes=strokes, w=float(z["w"][i]),
                              h=float(z["h"][i]), sample_id=str(z["sample_ids"][i]),
                              x_height=float(z["x_height"][i])))
    return out


# ---------------------------------------------------------------------------
# Globale Instanz
# ---------------------------------------------------------------------------

_BANK: Optional[SymbolBank] = None
_EXPRS: Optional[list[Expression]] = None


def get_bank() -> SymbolBank:
    """Symbolbank laden (Cache, sonst aus dem Datensatz bauen)."""
    global _BANK
    if _BANK is None:
        if GLYPH_CACHE.is_file():
            _BANK = SymbolBank.load(GLYPH_CACHE)
        else:
            mw = mathwriting_dir()
            if mw is None:
                raise FileNotFoundError(
                    "Symbolbank fehlt: weder Cache (synth/data/glyphen.npz) noch MathWriting-Daten "
                    "gefunden (Umgebungsvariable N2P_MATHWRITING setzen).")
            _BANK = build_bank(mw)
    return _BANK


def get_expressions() -> list[Expression]:
    """Ausgewählte echte MathWriting-Ausdrücke (Cache, sonst aus dem Datensatz)."""
    global _EXPRS
    if _EXPRS is None:
        if EXPR_CACHE.is_file():
            _EXPRS = load_expressions(EXPR_CACHE)
        else:
            mw = mathwriting_dir()
            _EXPRS = select_expressions(mw) if mw is not None else []
    return _EXPRS


def available_symbols() -> set[str]:
    """Alle Symbole (LaTeX-Labels), die die Komposition rendern kann."""
    return get_bank().labels() | SYNTHETIC_SYMBOLS


def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="Symbolbank-Cache aus MathWriting bauen")
    ap.add_argument("--cache-bauen", action="store_true", help="Cache neu erzeugen")
    ap.add_argument("--mathwriting", default=None, help="Pfad zu mathwriting-2024/")
    ap.add_argument("--max-ausdruecke", type=int, default=260)
    args = ap.parse_args(argv)
    if not args.cache_bauen:
        bank = get_bank()
        print(f"{len(bank)} Glyphen, {len(bank.labels())} Labels")
        return 0
    mw = Path(args.mathwriting) if args.mathwriting else mathwriting_dir()
    if mw is None or not (mw / "symbols.jsonl").is_file():
        print("MathWriting-Daten nicht gefunden", file=sys.stderr)
        return 2
    bank = build_bank(mw, verbose=True)
    bank.save(GLYPH_CACHE)
    print(f"Glyphen: {len(bank)} in {len(bank.labels())} Labels -> {GLYPH_CACHE} "
          f"({GLYPH_CACHE.stat().st_size / 1e6:.2f} MB)")
    exprs = select_expressions(mw, max_count=args.max_ausdruecke, verbose=True)
    save_expressions(exprs, EXPR_CACHE)
    print(f"Ausdrücke: {len(exprs)} -> {EXPR_CACHE} ({EXPR_CACHE.stat().st_size / 1e6:.2f} MB)")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
