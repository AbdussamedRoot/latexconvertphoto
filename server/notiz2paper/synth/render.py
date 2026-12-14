"""Strichrendering mit Stift-Simulation.

Striche sind Polylinien in Pixelkoordinaten (x nach rechts, y nach unten).
Ergebnis ist eine Deckkraft-Maske (float32, 0..1) plus eine Tintenfarbe (BGR),
die multiplikativ auf Papier komponiert wird (Tinte ist subtraktiv: Raster-
linien unter der Tinte bleiben leicht sichtbar).

Stifte:
- ``kugelschreiber`` (blau/schwarz): fast gleichmäßige Strichbreite, leichte
  Druck-/Deckkraftschwankung, sehr selten minimale Tintenaussetzer.
- ``bleistift``: grau, heller, dünner, körnig (Papierstruktur).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional, Sequence

import cv2
import numpy as np

BGR = tuple[int, int, int]


@dataclass
class Pen:
    kind: str = "kugelschreiber"          # 'kugelschreiber' | 'bleistift'
    color: BGR = (130, 55, 35)             # BGR (Standard: blauer Kugelschreiber)
    width_px: float = 4.0                  # mittlere Strichbreite
    width_jitter: float = 0.10             # relative Breitenschwankung entlang des Strichs
    pressure_jitter: float = 0.12          # Deckkraftschwankung
    opacity: float = 0.97                  # maximale Deckkraft
    skip_rate: float = 0.0                 # Aussetzer je 1000 px Strichlänge
    grain: float = 0.0                     # Körnung (Bleistift) 0..1
    taper: float = 0.25                    # Ausdünnen an Strichenden (0..1)

    def to_dict(self) -> dict:
        return {"art": self.kind, "farbe_bgr": list(self.color), "breite_px": round(self.width_px, 2),
                "koernung": self.grain, "deckkraft": self.opacity}


def make_pen(ink: str, px_per_mm: float, rng: np.random.Generator, width_scale: float = 1.0) -> Pen:
    """Stift-Voreinstellung: ``ink`` in {'blau', 'schwarz', 'bleistift'}."""
    if ink == "blau":
        c = (int(rng.integers(120, 165)), int(rng.integers(45, 80)), int(rng.integers(20, 50)))
        return Pen("kugelschreiber", c, width_px=px_per_mm * rng.uniform(0.30, 0.38) * width_scale,
                   width_jitter=0.10, pressure_jitter=0.13, opacity=rng.uniform(0.93, 0.99),
                   skip_rate=rng.uniform(0.15, 0.45), grain=0.0, taper=0.25)
    if ink == "schwarz":
        g = int(rng.integers(22, 45))
        c = (g + int(rng.integers(5, 18)), g + int(rng.integers(0, 6)), g)
        return Pen("kugelschreiber", c, width_px=px_per_mm * rng.uniform(0.29, 0.37) * width_scale,
                   width_jitter=0.10, pressure_jitter=0.12, opacity=rng.uniform(0.92, 0.98),
                   skip_rate=rng.uniform(0.15, 0.45), grain=0.0, taper=0.25)
    if ink == "bleistift":
        g = int(rng.integers(55, 80))
        c = (g + 6, g + 4, g)
        return Pen("bleistift", c, width_px=px_per_mm * rng.uniform(0.27, 0.36) * width_scale,
                   width_jitter=0.16, pressure_jitter=0.22, opacity=rng.uniform(0.62, 0.78),
                   skip_rate=0.0, grain=rng.uniform(0.45, 0.65), taper=0.45)
    raise ValueError(f"unbekannte Tinte: {ink!r} (erlaubt: blau, schwarz, bleistift)")


@dataclass
class InkImage:
    """Gerenderte Tinte: Deckkraft-Maske + Farbe.

    ``x0, y0``: Lage der linken oberen Bildecke im Koordinatensystem der Striche
    (z. B. Formel-Koordinaten mit Grundlinie bei y = 0).
    """

    alpha: np.ndarray                      # (H, W) float32 0..1
    color: BGR
    x0: int = 0
    y0: int = 0
    baseline: float = 0.0                  # y der Grundlinie im Bild (px)
    meta: dict = field(default_factory=dict)

    @property
    def shape(self) -> tuple[int, int]:
        return self.alpha.shape[:2]

    def to_bgr(self, paper: Optional[tuple[int, int, int]] = (255, 255, 255)) -> np.ndarray:
        """Auf einfarbiges Papier komponieren (zum Ansehen/Debuggen)."""
        h, w = self.alpha.shape
        bg = np.empty((h, w, 3), np.float32)
        bg[:] = paper
        composite(bg, self.alpha, self.color, 0, 0)
        return np.clip(bg, 0, 255).astype(np.uint8)


# ---------------------------------------------------------------------------
# Rauschen / Glättung
# ---------------------------------------------------------------------------

def smooth_noise_1d(n: int, rng: np.random.Generator, corr: float) -> np.ndarray:
    """Glattes Rauschen (Mittel 0, Std ~1) der Länge n mit Korrelationslänge ``corr`` Samples."""
    if n <= 0:
        return np.zeros(0)
    k = max(1, int(corr))
    m = n + 4 * k
    raw = rng.standard_normal(m)
    ker = np.exp(-0.5 * (np.arange(-2 * k, 2 * k + 1) / k) ** 2)
    ker = ker / ker.sum()
    sm = np.convolve(raw, ker, mode="same")[2 * k:2 * k + n]
    # theoretische Standardabweichung des gefilterten Rauschens (nicht die Stichprobe!)
    return sm / float(np.sqrt(np.sum(ker ** 2)))


def catmull_rom(points: np.ndarray, spacing: float) -> np.ndarray:
    """Glatte Kurve (Catmull-Rom) durch die Punkte, gleichmäßig ~``spacing`` abgetastet."""
    p = np.asarray(points, np.float64)
    if len(p) < 2:
        return p
    d = np.hypot(*np.diff(p, axis=0).T)
    keep = np.concatenate([[True], d > 1e-6])
    p = p[keep]
    if len(p) < 2:
        return p[:1]
    if len(p) == 2:
        L = float(np.hypot(*(p[1] - p[0])))
        n = max(2, int(np.ceil(L / spacing)) + 1)
        t = np.linspace(0, 1, n)[:, None]
        return p[0] * (1 - t) + p[1] * t
    ext = np.vstack([2 * p[0] - p[1], p, 2 * p[-1] - p[-2]])
    out = []
    for i in range(1, len(ext) - 2):
        p0, p1, p2, p3 = ext[i - 1], ext[i], ext[i + 1], ext[i + 2]
        L = float(np.hypot(*(p2 - p1)))
        n = max(1, int(np.ceil(L / spacing)))
        t = np.linspace(0, 1, n, endpoint=False)[:, None]
        t2, t3 = t * t, t * t * t
        seg = 0.5 * ((2 * p1) + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t2
                     + (-p0 + 3 * p1 - 3 * p2 + p3) * t3)
        out.append(seg)
    out.append(p[-1:])
    return np.vstack(out)


def resample(points: np.ndarray, spacing: float) -> np.ndarray:
    """Lineare Neuabtastung mit gleichem Abstand."""
    p = np.asarray(points, np.float64)
    if len(p) < 2:
        return p
    d = np.hypot(*np.diff(p, axis=0).T)
    s = np.concatenate([[0], np.cumsum(d)])
    if s[-1] < 1e-9:
        return p[:1]
    n = max(2, int(np.ceil(s[-1] / spacing)) + 1)
    t = np.linspace(0, s[-1], n)
    return np.stack([np.interp(t, s, p[:, 0]), np.interp(t, s, p[:, 1])], axis=1)


# ---------------------------------------------------------------------------
# Rendern
# ---------------------------------------------------------------------------

def strokes_bounds(strokes: Sequence[np.ndarray]) -> tuple[float, float, float, float]:
    pts = [np.asarray(s) for s in strokes if len(s)]
    if not pts:
        return (0.0, 0.0, 0.0, 0.0)
    a = np.vstack(pts)
    return float(a[:, 0].min()), float(a[:, 1].min()), float(a[:, 0].max()), float(a[:, 1].max())


def grain_field(shape: tuple[int, int], rng: np.random.Generator, strength: float) -> np.ndarray:
    """Multiplikatives Körnungsfeld (Bleistift auf Papierstruktur), Mittel ~1-0.3*strength."""
    h, w = shape
    n1 = rng.random((h, w)).astype(np.float32)
    n1 = cv2.GaussianBlur(n1, (0, 0), 0.7)
    lo = rng.random((max(2, h // 6), max(2, w // 6))).astype(np.float32)
    lo = cv2.resize(lo, (w, h), interpolation=cv2.INTER_CUBIC)
    g = 0.65 * n1 + 0.35 * lo
    g = (g - g.mean()) / (g.std() + 1e-6)
    f = 1.0 - strength * np.clip(0.38 - 0.42 * g, 0, 1)
    return np.clip(f, 0.15, 1.0).astype(np.float32)


def render_strokes(strokes: Sequence[np.ndarray], pen: Pen, rng: np.random.Generator,
                   shape: Optional[tuple[int, int]] = None, offset: tuple[float, float] = (0.0, 0.0),
                   supersample: int = 3, stroke_scale: Optional[Sequence[float]] = None,
                   apply_grain: bool = True) -> np.ndarray:
    """Striche in eine Deckkraft-Maske rendern.

    ``offset`` wird zu allen Punkten addiert (Punkt (x, y) landet bei Pixel (x+ox, y+oy)).
    ``shape`` (H, W) – sonst wird die Maske so groß wie die Striche (+Rand) und ``offset``
    so gewählt, dass alles hineinpasst (siehe ``render_ink``).
    ``stroke_scale``: optionale Breitenfaktoren je Strich.
    """
    if shape is None:
        raise ValueError("shape erforderlich (oder render_ink benutzen)")
    H, W = shape
    S = int(max(1, supersample))
    acc = np.zeros((H * S, W * S), np.float32)
    ox, oy = offset
    base_w = pen.width_px
    for si, st in enumerate(strokes):
        st = np.asarray(st, np.float64)
        if len(st) == 0:
            continue
        wscale = 1.0 if stroke_scale is None else float(stroke_scale[si])
        pts = st + [ox, oy]
        if len(pts) == 1 or float(np.ptp(pts[:, 0]) + np.ptp(pts[:, 1])) < 0.6:
            # Punkt: kleiner Klecks
            c = pts.mean(axis=0) * S
            r = 0.55 * base_w * wscale * S * rng.uniform(0.9, 1.2)
            x0, y0 = int(c[0] - r - 2), int(c[1] - r - 2)
            x1, y1 = int(c[0] + r + 3), int(c[1] + r + 3)
            if x1 <= 0 or y1 <= 0 or x0 >= W * S or y0 >= H * S:
                continue
            cx0, cy0, cx1, cy1 = max(0, x0), max(0, y0), min(W * S, x1), min(H * S, y1)
            sub = np.zeros((y1 - y0, x1 - x0), np.uint8)
            cv2.circle(sub, (int(round((c[0] - x0) * 16)), int(round((c[1] - y0) * 16))),
                       max(1, int(round(r * 16))), int(255 * pen.opacity), -1, cv2.LINE_AA, 4)
            region = acc[cy0:cy1, cx0:cx1]
            subc = sub[cy0 - y0:cy1 - y0, cx0 - x0:cx1 - x0].astype(np.float32) * (1.0 / 255.0)
            np.copyto(region, np.maximum(region, subc))
            continue
        seglen = 0.6
        dense = catmull_rom(pts, spacing=0.8)
        dense = resample(dense, spacing=seglen)
        n = len(dense)
        L = n * seglen
        # Breite und Deckkraft entlang des Strichs
        wn = smooth_noise_1d(n, rng, corr=max(2, 2.2 * base_w / seglen))
        pn = smooth_noise_1d(n, rng, corr=max(2, 4.0 * base_w / seglen))
        width = base_w * wscale * (1.0 + pen.width_jitter * 0.6 * wn)
        inten = pen.opacity * np.clip(1.0 - pen.pressure_jitter * (0.5 + 0.5 * pn) * 0.9, 0.3, 1.0)
        # Ausdünnen an den Enden
        if pen.taper > 0 and L > 3 * base_w:
            tl = max(1, int(1.6 * base_w / seglen))
            ramp = np.ones(n)
            ramp[:tl] = np.minimum(ramp[:tl], 1 - pen.taper * 0.6 * (1 - np.linspace(0, 1, tl)))
            tl2 = max(1, int(2.2 * base_w / seglen))
            ramp[-tl2:] = np.minimum(ramp[-tl2:], 1 - pen.taper * (np.linspace(0, 1, tl2)) ** 1.5)
            width = width * (0.55 + 0.45 * ramp)
            inten = inten * (0.75 + 0.25 * ramp)
        # Tintenaussetzer (Kugelschreiber)
        if pen.skip_rate > 0 and L > 10:
            k = rng.poisson(pen.skip_rate * L / 1000.0)
            for _ in range(int(k)):
                c = int(rng.integers(0, n))
                ln = int(rng.uniform(1.0, 3.5) * base_w / seglen)
                a, b = max(0, c - ln // 2), min(n, c + ln // 2 + 1)
                prof = np.sin(np.linspace(0, np.pi, b - a)) if b - a > 1 else np.ones(1)
                inten[a:b] *= 1 - rng.uniform(0.35, 0.75) * prof
        # Zeichnen: je Strich eigene Teilfläche (uint8, Antialiasing), dann einblenden
        wmax = float(width.max())
        x0 = int(np.floor((dense[:, 0].min() - wmax) * S)) - 2
        y0 = int(np.floor((dense[:, 1].min() - wmax) * S)) - 2
        x1 = int(np.ceil((dense[:, 0].max() + wmax) * S)) + 3
        y1 = int(np.ceil((dense[:, 1].max() + wmax) * S)) + 3
        cx0, cy0, cx1, cy1 = max(0, x0), max(0, y0), min(W * S, x1), min(H * S, y1)
        if cx1 <= cx0 or cy1 <= cy0:
            continue
        sub = np.zeros((y1 - y0, x1 - x0), np.uint8)
        q = np.round((dense * S - [x0, y0]) * 16).astype(np.int32)
        th = np.maximum(1, np.round(width * S)).astype(int)
        val = np.clip(np.round(inten * 255), 1, 255).astype(int)
        val = (val // 4) * 4 + 2
        i = 0
        while i < n - 1:
            j = i + 1
            while j < n - 1 and th[j] == th[i] and val[j] == val[i]:
                j += 1
            cv2.polylines(sub, [q[i:j + 1]], False, int(val[i]), int(th[i]), cv2.LINE_AA, 4)
            i = j
        region = acc[cy0:cy1, cx0:cx1]
        subc = sub[cy0 - y0:cy1 - y0, cx0 - x0:cx1 - x0].astype(np.float32) * (1.0 / 255.0)
        if pen.kind == "bleistift":
            np.copyto(region, 1 - (1 - region) * (1 - subc))
        else:
            np.copyto(region, np.maximum(region, subc) + 0.18 * np.minimum(region, subc))
    if S > 1:
        out = cv2.resize(acc, (W, H), interpolation=cv2.INTER_AREA)
    else:
        out = acc
    out = np.clip(out, 0, 1)
    if pen.grain > 0 and apply_grain:
        out *= grain_field(out.shape, rng, pen.grain)
    return out


def render_ink(strokes: Sequence[np.ndarray], pen: Pen, rng: np.random.Generator,
               pad: Optional[int] = None, supersample: int = 3,
               stroke_scale: Optional[Sequence[float]] = None) -> InkImage:
    """Striche in ein passend großes ``InkImage`` rendern (Koordinaten bleiben erhalten)."""
    if pad is None:
        pad = int(np.ceil(pen.width_px * 2 + 4))
    x0, y0, x1, y1 = strokes_bounds(strokes)
    ix0, iy0 = int(np.floor(x0)) - pad, int(np.floor(y0)) - pad
    W = int(np.ceil(x1)) + pad - ix0 + 1
    H = int(np.ceil(y1)) + pad - iy0 + 1
    alpha = render_strokes(strokes, pen, rng, shape=(H, W), offset=(-ix0, -iy0),
                           supersample=supersample, stroke_scale=stroke_scale)
    return InkImage(alpha=alpha, color=pen.color, x0=ix0, y0=iy0, baseline=float(-iy0))


def composite(bgr: np.ndarray, alpha: np.ndarray, color: BGR, x: int, y: int) -> None:
    """Tinte multiplikativ (in-place) auf ein float32-BGR-Bild komponieren.

    ``alpha`` wird mit linker oberer Ecke bei (x, y) platziert (wird beschnitten).
    """
    H, W = bgr.shape[:2]
    h, w = alpha.shape
    x0, y0 = max(0, x), max(0, y)
    x1, y1 = min(W, x + w), min(H, y + h)
    if x1 <= x0 or y1 <= y0:
        return
    a = alpha[y0 - y:y1 - y, x0 - x:x1 - x][..., None]
    c = np.asarray(color, np.float32)[None, None, :] / 255.0
    reg = bgr[y0:y1, x0:x1]
    reg *= 1.0 - a * (1.0 - c)
