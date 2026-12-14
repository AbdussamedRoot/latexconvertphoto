"""Schreiber-Modell: pro Seite konsistente Handschrift-Eigenschaften.

Ein ``Writer`` legt Neigung, Größen-/Lage-Streuung, Abstände und – pro Symbol –
eine bevorzugte Glyph-Instanz fest. Dieselbe Instanz wird für ein Symbol auf
einer Seite bevorzugt wiederverwendet (mit kleiner Verformung, damit Wiederholungen
nicht pixelgleich aussehen).
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Optional, Sequence

import numpy as np

from .symbols import Glyph, SymbolBank, get_bank


@dataclass
class Writer:
    lean: float = 0.08              # Neigung dx/dy (positiv = Oberlänge nach rechts)
    lean_correction: float = 0.75   # Anteil der Eigenneigung einer Instanz, der entfernt wird
    size_jitter: float = 0.05       # relative Größenstreuung je Glyph
    rot_jitter_deg: float = 1.6     # Drehstreuung je Glyph
    baseline_jitter: float = 0.035  # Grundlinienstreuung (x-Höhen)
    elastic: float = 0.018          # elastische Verformung (relativ)
    spread: float = 1.12            # horizontale Spreizung des Formel-Layouts
    glyph_gap: float = 0.16         # Mindestabstand benachbarter Glyphen (x-Höhen)
    script_scale: float = 0.95      # Zusatzfaktor für Hoch-/Tiefstellungen
    script_gap: float = 0.07        # Abstand Index <-> Basis (x-Höhen)
    script_drop: float = 0.0        # zusätzliche Absenkung/Anhebung von Indizes (x-Höhen)
    prefer_same: float = 0.85       # Wahrscheinlichkeit: bevorzugte Instanz je Symbol
    letter_gap: float = 0.20        # Text: Buchstabenabstand (x-Höhen)
    word_gap: float = 0.95          # Text: Wortabstand (x-Höhen)
    asc: float = 1.75               # Text: Oberlänge (x-Höhen)
    desc: float = 0.70              # Text: Unterlänge (x-Höhen)
    cap: float = 1.60               # Text: Großbuchstaben-/Ziffernhöhe (x-Höhen)
    wobble_amp: float = 0.06        # Grundlinien-Welle (x-Höhen)
    wobble_period: float = 9.0      # Periode der Welle (x-Höhen)
    line_slope: float = 0.0         # leichte Steigung der Zeilen (dy/dx)
    seed: int = 0
    choices: dict = field(default_factory=dict)
    _rng: Optional[np.random.Generator] = field(default=None, repr=False)

    @classmethod
    def random(cls, rng: np.random.Generator) -> "Writer":
        seed = int(rng.integers(0, 2**31 - 1))
        return cls(
            lean=float(rng.uniform(-0.04, 0.20)),
            lean_correction=float(rng.uniform(0.6, 0.85)),
            size_jitter=float(rng.uniform(0.035, 0.065)),
            rot_jitter_deg=float(rng.uniform(1.0, 2.4)),
            baseline_jitter=float(rng.uniform(0.02, 0.05)),
            elastic=float(rng.uniform(0.012, 0.025)),
            spread=float(rng.uniform(1.06, 1.2)),
            glyph_gap=float(rng.uniform(0.12, 0.22)),
            script_scale=float(rng.uniform(0.88, 1.0)),
            script_gap=float(rng.uniform(0.04, 0.10)),
            prefer_same=float(rng.uniform(0.75, 0.92)),
            letter_gap=float(rng.uniform(0.14, 0.28)),
            word_gap=float(rng.uniform(0.8, 1.15)),
            asc=float(rng.uniform(1.6, 1.9)),
            desc=float(rng.uniform(0.6, 0.8)),
            cap=float(rng.uniform(1.5, 1.75)),
            wobble_amp=float(rng.uniform(0.03, 0.08)),
            wobble_period=float(rng.uniform(7.0, 14.0)),
            line_slope=float(rng.normal(0.0, 0.006)),
            seed=seed,
        )

    @property
    def rng(self) -> np.random.Generator:
        if self._rng is None:
            self._rng = np.random.default_rng(self.seed)
        return self._rng

    def pick(self, label: str, rng: np.random.Generator, bank: Optional[SymbolBank] = None) -> Glyph:
        """Glyph-Instanz für ``label`` (bevorzugt dieselbe je Seite)."""
        bank = bank or get_bank()
        good = bank.good_instances(label, frac=0.38, minimum=5)
        if label not in self.choices:
            # rangbasiert gewichtet: typische Instanzen häufiger
            wts = np.linspace(1.0, 0.25, len(good))
            self.choices[label] = int(self.rng.choice(len(good), p=wts / wts.sum()))
        if rng.random() < self.prefer_same:
            return good[self.choices[label] % len(good)]
        return good[int(rng.integers(len(good)))]


# ---------------------------------------------------------------------------
# Glyph-Transformation
# ---------------------------------------------------------------------------

def deform_glyph(g: Glyph, writer: Writer, rng: np.random.Generator, shear: bool = True,
                 extra_lean: float = 0.0) -> tuple[list[np.ndarray], tuple[float, float, float, float]]:
    """Neigung angleichen, leicht verformen und drehen. -> (strokes, bbox) in Glyph-Einheiten."""
    strokes = [np.asarray(s, np.float64).copy() for s in g.strokes]
    cx, cy = g.w / 2.0, g.h / 2.0
    k = 0.0
    if shear:
        k = writer.lean - writer.lean_correction * g.lean + extra_lean + rng.normal(0, 0.025)
    amp = writer.elastic * max(g.w, g.h)
    f1, f2 = rng.uniform(0.5, 1.3, 2)
    p1, p2 = rng.uniform(0, 2 * math.pi, 2)
    ang = math.radians(rng.normal(0.0, writer.rot_jitter_deg))
    ca, sa = math.cos(ang), math.sin(ang)
    out = []
    for s in strokes:
        x = s[:, 0].copy()
        y = s[:, 1].copy()
        if k:
            x = x + k * (cy - y)
        x2 = x + amp * np.sin(2 * math.pi * f1 * y / max(g.h, 1e-3) + p1)
        y2 = y + amp * np.sin(2 * math.pi * f2 * x / max(g.w, 1e-3) + p2)
        xr = cx + (x2 - cx) * ca - (y2 - cy) * sa
        yr = cy + (x2 - cx) * sa + (y2 - cy) * ca
        out.append(np.stack([xr, yr], axis=1))
    allp = np.vstack(out)
    bb = (float(allp[:, 0].min()), float(allp[:, 1].min()), float(allp[:, 0].max()), float(allp[:, 1].max()))
    return out, bb


def map_strokes(strokes: Sequence[np.ndarray], src_bb: tuple[float, float, float, float],
                dst: tuple[float, float, float, float]) -> list[np.ndarray]:
    """Affine Abbildung Quell-BBox -> Ziel-BBox (getrennte x/y-Skalierung)."""
    sx0, sy0, sx1, sy1 = src_bb
    dx0, dy0, dx1, dy1 = dst
    sw, sh = max(sx1 - sx0, 1e-9), max(sy1 - sy0, 1e-9)
    ax = (dx1 - dx0) / sw
    ay = (dy1 - dy0) / sh
    res = []
    for s in strokes:
        q = np.empty_like(s)
        q[:, 0] = dx0 + (s[:, 0] - sx0) * ax
        q[:, 1] = dy0 + (s[:, 1] - sy0) * ay
        res.append(q)
    return res


def hand_line(x0: float, y0: float, x1: float, y1: float, rng: np.random.Generator,
              wobble: float = 0.6, overshoot: float = 0.0) -> np.ndarray:
    """Handgezogene (leicht gebogene, zittrige) Linie von (x0,y0) nach (x1,y1), Pixel."""
    p0 = np.array([x0, y0], float)
    p1 = np.array([x1, y1], float)
    d = p1 - p0
    L = float(np.hypot(*d))
    if L < 1e-6:
        return np.array([p0])
    u = d / L
    nrm = np.array([-u[1], u[0]])
    if overshoot:
        p0 = p0 - u * overshoot * rng.uniform(0.3, 1.0)
        p1 = p1 + u * overshoot * rng.uniform(0.3, 1.0)
        d = p1 - p0
        L = float(np.hypot(*d))
    n = max(6, int(L / 4))
    t = np.linspace(0, 1, n)
    bow = rng.normal(0, 0.012) * L * 4 * t * (1 - t)
    # niederfrequentes Zittern
    k = rng.normal(0, 1, 4)
    jit = wobble * (k[0] * np.sin(math.pi * t * 2 + k[1]) * 0.6 + k[2] * np.sin(math.pi * t * 5 + k[3]) * 0.3)
    pts = p0[None, :] + d[None, :] * t[:, None] + nrm[None, :] * (bow + jit)[:, None]
    # kleiner Ansatzhaken am Anfang (selten)
    if rng.random() < 0.25 and L > 30:
        hook = pts[0] + nrm * rng.uniform(-2.0, 2.0) - u * rng.uniform(0.5, 2.0)
        pts = np.vstack([hook[None, :], pts])
    return pts


def dot_stroke(cx: float, cy: float, size: float, rng: np.random.Generator) -> np.ndarray:
    """Ein Punkt als winziger Strich (Klecks), ``size`` ~ Strichbreite."""
    a = rng.uniform(0, 2 * math.pi)
    r = size * rng.uniform(0.15, 0.35)
    return np.array([[cx - r * math.cos(a), cy - r * math.sin(a)], [cx + r * math.cos(a), cy + r * math.sin(a)]])
