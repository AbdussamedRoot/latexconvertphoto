"""Papier-Simulation: A4/A5, kariert/liniert/blanko, Collegeblock, A5-Heft.

Das Papier wird „flach“ (Draufsicht) bei ``px_per_mm`` (Standard 12) erzeugt und
liefert neben dem Bild die Geometrie für das Seitenlayout (Schreibbereich,
Linien-/Kästchenraster).
"""
from __future__ import annotations

import math
from dataclasses import asdict, dataclass, field
from typing import Optional

import cv2
import numpy as np

FORMATE_MM = {"A4": (210.0, 297.0), "A5": (148.0, 210.0)}


@dataclass
class PaperSpec:
    kind: str = "kariert"            # 'kariert' | 'liniert' | 'blanko'
    fmt: str = "A4"                  # 'A4' | 'A5'
    px_per_mm: float = 12.0
    grid_mm: float = 5.0             # Kästchengröße
    line_mm: float = 8.5             # Linienabstand (liniert)
    margin_line: bool = False        # rote Randlinie
    margin_mm: float = 20.0          # Abstand der Randlinie vom linken Rand
    holes: bool = False              # Collegeblock: 4 Löcher + Perforation links
    heft: bool = False               # A5-Heft: Falz-/Heftklammerschatten links
    grid_color: Optional[tuple[int, int, int]] = None   # BGR, None = zufällig
    paper_color: Optional[tuple[int, int, int]] = None  # BGR, None = zufällig
    line_width_mm: Optional[float] = None               # Rasterstrichstärke


@dataclass
class Paper:
    image: np.ndarray                # (H, W, 3) float32 BGR 0..255
    spec: PaperSpec
    writable: tuple[int, int, int, int]  # Schreibbereich (x0, y0, x1, y1) px
    rows: list[float] = field(default_factory=list)   # y der Linien (liniert) bzw. Rasterlinien (kariert)
    cols: list[float] = field(default_factory=list)   # x der Rasterlinien (kariert)
    pitch: float = 0.0               # Zeilen-/Kästchenabstand px (0 = blanko)
    info: dict = field(default_factory=dict)
    alpha: Optional[np.ndarray] = None   # Blatt-Deckung (Löcher = 0), None = überall 1

    @property
    def size(self) -> tuple[int, int]:
        return self.image.shape[1], self.image.shape[0]


def _draw_hline(img: np.ndarray, y: float, x0: float, x1: float, width: float, strength: float,
                color: tuple[float, float, float]) -> None:
    """Antialiaste horizontale Linie (multiplikativ) bei Subpixel-Lage y."""
    H, W = img.shape[:2]
    r = width / 2 + 1.5
    ya, yb = max(0, int(math.floor(y - r))), min(H, int(math.ceil(y + r)) + 1)
    xa, xb = max(0, int(round(x0))), min(W, int(round(x1)))
    if yb <= ya or xb <= xa:
        return
    yy = np.arange(ya, yb, dtype=np.float32) + 0.5
    cov = np.clip(width / 2 + 0.5 - np.abs(yy - y), 0, 1)[:, None, None] * strength
    c = np.asarray(color, np.float32)[None, None, :] / 255.0
    img[ya:yb, xa:xb] *= 1.0 - cov * (1.0 - c)


def _draw_vline(img: np.ndarray, x: float, y0: float, y1: float, width: float, strength: float,
                color: tuple[float, float, float]) -> None:
    H, W = img.shape[:2]
    r = width / 2 + 1.5
    xa, xb = max(0, int(math.floor(x - r))), min(W, int(math.ceil(x + r)) + 1)
    ya, yb = max(0, int(round(y0))), min(H, int(round(y1)))
    if yb <= ya or xb <= xa:
        return
    xx = np.arange(xa, xb, dtype=np.float32) + 0.5
    cov = np.clip(width / 2 + 0.5 - np.abs(xx - x), 0, 1)[None, :, None] * strength
    c = np.asarray(color, np.float32)[None, None, :] / 255.0
    img[ya:yb, xa:xb] *= 1.0 - cov * (1.0 - c)


def paper_texture(h: int, w: int, rng: np.random.Generator, strength: float = 1.0) -> np.ndarray:
    """Multiplikative Papierstruktur (Fasern + leichte Wolkigkeit), Mittel 1."""
    small = rng.standard_normal((max(2, h // 48), max(2, w // 48))).astype(np.float32)
    cloud = cv2.resize(small, (w, h), interpolation=cv2.INTER_CUBIC)
    cloud = cv2.GaussianBlur(cloud, (0, 0), 12)
    fine = rng.standard_normal((h, w)).astype(np.float32)
    fine = cv2.GaussianBlur(fine, (0, 0), 0.8)
    # leichte Faserrichtung
    fib = rng.standard_normal((max(2, h // 3), max(2, w // 12))).astype(np.float32)
    fib = cv2.resize(fib, (w, h), interpolation=cv2.INTER_LINEAR)
    t = 1.0 + strength * (0.010 * cloud / (cloud.std() + 1e-6) + 0.008 * fine / (fine.std() + 1e-6)
                          + 0.004 * fib / (fib.std() + 1e-6))
    return t.astype(np.float32)


def make_paper(spec: PaperSpec, rng: np.random.Generator) -> Paper:
    """Papierbild + Geometrie erzeugen."""
    wmm, hmm = FORMATE_MM[spec.fmt]
    s = float(spec.px_per_mm)
    W, H = int(round(wmm * s)), int(round(hmm * s))
    pc = spec.paper_color or (int(rng.integers(236, 248)), int(rng.integers(240, 250)), int(rng.integers(243, 252)))
    img = np.empty((H, W, 3), np.float32)
    img[:] = pc
    img *= paper_texture(H, W, rng)[..., None]

    info: dict = {"papierfarbe_bgr": list(pc)}
    rows: list[float] = []
    cols: list[float] = []
    pitch = 0.0
    left_zone = 0.0
    if spec.holes:
        left_zone = 18.0 * s
    if spec.heft:
        left_zone = max(left_zone, 8.0 * s)

    lw = (spec.line_width_mm if spec.line_width_mm is not None else rng.uniform(0.10, 0.18)) * s
    if spec.kind == "kariert":
        if spec.grid_color is not None:
            gc = spec.grid_color
        elif rng.random() < 0.55:   # hellblau-grau
            gc = (int(rng.integers(190, 215)), int(rng.integers(160, 185)), int(rng.integers(120, 150)))
        else:                       # grau
            g = int(rng.integers(140, 170))
            gc = (g + 4, g + 2, g)
        strength = rng.uniform(0.45, 0.7)
        pitch = spec.grid_mm * s
        mt = rng.uniform(8, 14) * s if spec.fmt == "A4" else rng.uniform(6, 10) * s
        mb = rng.uniform(6, 12) * s
        ml = max(rng.uniform(4, 9) * s, left_zone + 2 * s)
        mr = rng.uniform(3, 8) * s
        # Raster an Kästchengröße ausrichten
        nx = int((W - ml - mr) // pitch)
        ny = int((H - mt - mb) // pitch)
        gx0 = ml + ((W - ml - mr) - nx * pitch) / 2
        gy0 = mt
        cols = [gx0 + i * pitch for i in range(nx + 1)]
        rows = [gy0 + j * pitch for j in range(ny + 1)]
        for y in rows:
            _draw_hline(img, y, cols[0] - lw / 2, cols[-1] + lw / 2, lw, strength, gc)
        for x in cols:
            _draw_vline(img, x, rows[0] - lw / 2, rows[-1] + lw / 2, lw, strength, gc)
        if spec.margin_line:
            mx = cols[min(len(cols) - 1, max(1, int(round(spec.margin_mm * s / pitch))))]
            _draw_vline(img, mx, 0, H, lw * 1.6, 0.75, (70, 80, 215))
            info["randlinie_x"] = mx
        writable = (int(cols[0] + pitch * 0.6), int(rows[0] + pitch * 0.3), int(cols[-1] - pitch * 0.3),
                    int(rows[-1]))
        info.update({"rasterfarbe_bgr": list(gc), "raster_px": pitch})
    elif spec.kind == "liniert":
        if spec.grid_color is not None:
            gc = spec.grid_color
        else:
            g = int(rng.integers(125, 165))
            gc = (g + int(rng.integers(10, 30)), g + int(rng.integers(0, 12)), g)
        strength = rng.uniform(0.5, 0.75)
        pitch = spec.line_mm * s
        top = (rng.uniform(28, 38) if spec.fmt == "A4" else rng.uniform(20, 28)) * s
        bot = rng.uniform(10, 16) * s
        n = int((H - top - bot) // pitch)
        rows = [top + j * pitch for j in range(n + 1)]
        lx0 = max(left_zone, 0.0)
        for y in rows:
            _draw_hline(img, y, lx0, W, lw, strength, gc)
        x_start = max(left_zone + 4 * s, 10 * s)
        if spec.margin_line:
            mx = spec.margin_mm * s + rng.uniform(-1.5, 1.5) * s
            if spec.holes:
                mx = max(mx, left_zone + 8 * s)
            _draw_vline(img, mx, 0, H, lw * 1.6, 0.8, (70, 80, 215))
            info["randlinie_x"] = mx
            x_start = mx + rng.uniform(2.5, 4.0) * s
        writable = (int(x_start), int(rows[0] - pitch), int(W - rng.uniform(10, 16) * s), int(rows[-1]))
        info.update({"linienfarbe_bgr": list(gc), "linienabstand_px": pitch})
    else:  # blanko
        x0 = max(left_zone + 6 * s, rng.uniform(14, 22) * s)
        writable = (int(x0), int(rng.uniform(14, 22) * s), int(W - rng.uniform(12, 18) * s),
                    int(H - rng.uniform(14, 20) * s))

    alpha = None
    if spec.holes:
        alpha = _punch_holes(img, s, rng, info)
    if spec.heft:
        _heft_fold(img, s, rng, info)
    return Paper(image=img, spec=spec, writable=writable, rows=rows, cols=cols, pitch=pitch, info=info,
                 alpha=alpha)


def _punch_holes(img: np.ndarray, s: float, rng: np.random.Generator, info: dict) -> np.ndarray:
    """Collegeblock: 4-fach-Lochung (Ø 6 mm, Abstand 80 mm) + Mikroperforation links."""
    H, W = img.shape[:2]
    hmm = H / s
    cx = rng.uniform(10.0, 12.0) * s
    r = 3.0 * s
    centers = [hmm / 2 + d for d in (-120.0, -40.0, 40.0, 120.0)]
    centers = [c for c in centers if 8 < c < hmm - 8]
    under = np.array([rng.uniform(0.84, 0.9)] * 3, np.float32)  # darunterliegendes Blatt (im Schatten)
    yy, xx = np.mgrid[0:H, 0:int(cx + r + 6)].astype(np.float32)
    sub = img[:, :int(cx + r + 6)]
    alpha = np.ones((H, W), np.float32)
    asub = alpha[:, :int(cx + r + 6)]
    for cmm in centers:
        cy = cmm * s
        d = np.sqrt((xx - cx) ** 2 + (yy - cy) ** 2)
        inside = np.clip(r - d + 0.5, 0, 1)
        # Schattensichel oben links im Loch, dunkler Rand
        ang = np.arctan2(yy - cy, xx - cx)
        crescent = np.clip((r - d) / (0.35 * r), 0, 1)
        shade = 1.0 - 0.28 * (1 - crescent) * (0.5 + 0.5 * np.cos(ang + 2.3))
        hole_col = under[None, None, :] * shade[..., None] * sub.mean(axis=(0, 1))[None, None, :]
        rim = np.clip(1.0 - np.abs(d - r) / 1.2, 0, 1) * 0.25
        sub[:] = sub * (1 - inside[..., None]) + hole_col * inside[..., None]
        sub *= (1 - rim[..., None])
        np.minimum(asub, 1.0 - inside, out=asub)
    # Perforation: feine Schlitze
    px = rng.uniform(4.0, 5.5) * s
    step = rng.uniform(1.0, 1.4) * s
    y = rng.uniform(0, step)
    while y < H:
        L = step * rng.uniform(0.45, 0.6)
        _draw_vline(img, px, y, y + L, max(1.0, 0.12 * s), 0.35, (120, 120, 120))
        y += step
    # leicht ausgefranster Abrissrand links vom Perforationsrand (heller Streifen)
    img[:, :int(px)] *= 0.985
    info["loecher_mm"] = [round(c, 1) for c in centers]
    info["perforation_x"] = px
    return alpha


def _heft_fold(img: np.ndarray, s: float, rng: np.random.Generator, info: dict) -> None:
    """A5-Heft: Falzschatten links + zwei Heftklammern."""
    H, W = img.shape[:2]
    width = rng.uniform(9, 16) * s
    x = np.arange(W, dtype=np.float32)
    prof = np.exp(-x / (width / 2.5))
    depth = rng.uniform(0.22, 0.38)
    shade = 1.0 - depth * prof
    img *= shade[None, :, None]
    # Klammern (metallisch) bei 1/4 und 3/4 der Höhe, auf dem Falz
    for frac in (0.25, 0.75):
        cy = H * frac + rng.uniform(-3, 3) * s
        L = rng.uniform(10, 13) * s
        x0 = rng.uniform(0.8, 1.6) * s
        wpx = max(2.0, 0.9 * s)
        y0, y1 = int(cy - L / 2), int(cy + L / 2)
        xa, xb = int(x0), int(x0 + wpx)
        reg = img[y0:y1, xa:xb]
        grad = np.linspace(0.55, 0.85, reg.shape[1], dtype=np.float32)[None, :, None]
        metal = np.array([150, 150, 145], np.float32)[None, None, :] * grad / 0.7
        reg[:] = metal
        # Schatten rechts der Klammer
        img[y0:y1, xb:xb + int(0.8 * s)] *= 0.8
    info["falz_breite_px"] = width


def make_paper_patch(kind: str, width: int, height: int, px_per_mm: float, rng: np.random.Generator,
                     baseline: Optional[float] = None) -> np.ndarray:
    """Kleines Papierstück (float32 BGR) mit Karo/Linien; eine Linie liegt ggf. auf ``baseline``."""
    W, H = int(width), int(height)
    pc = (int(rng.integers(232, 248)), int(rng.integers(236, 250)), int(rng.integers(240, 252)))
    img = np.empty((H, W, 3), np.float32)
    img[:] = pc
    img *= paper_texture(H, W, rng)[..., None]
    s = float(px_per_mm)
    lw = rng.uniform(0.10, 0.18) * s
    strength = rng.uniform(0.45, 0.7)
    if kind == "kariert":
        pitch = 5.0 * s
        gc = (int(rng.integers(185, 215)), int(rng.integers(160, 185)), int(rng.integers(120, 150)))
        y0 = (baseline if baseline is not None else rng.uniform(0, pitch)) % pitch
        for y in np.arange(y0, H, pitch):
            _draw_hline(img, float(y), 0, W, lw, strength, gc)
        for x in np.arange(rng.uniform(0, pitch), W, pitch):
            _draw_vline(img, float(x), 0, H, lw, strength, gc)
    elif kind == "liniert":
        pitch = rng.uniform(8.0, 9.0) * s
        g = int(rng.integers(125, 165))
        gc = (g + 20, g + 6, g)
        y0 = (baseline if baseline is not None else rng.uniform(0, pitch)) % pitch
        for y in np.arange(y0, H, pitch):
            _draw_hline(img, float(y), 0, W, lw, strength, gc)
    return img
