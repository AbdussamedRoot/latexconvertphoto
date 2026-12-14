"""Raster/Linien/Randlinie/Lochrand entfernen, ohne Tinte zu zerschneiden.

Vorgehen (volle Auflösung, normiertes Bild: Papier = 255):

1. Linienlagen lokal verfolgen: Die globale Periode/Lage aus der Papieranalyse
   wird je senkrechtem Streifen (bzw. waagrechtem für senkrechte Linien) mit dem
   Grat-Profil nachgeführt -> leichte Krümmung/Verzug bleibt abgedeckt.
2. Rastersignatur: Farbe (Dunkelheit je Kanal B, G, R) sicherer Linienpixel
   abseits von Tinte. Ein Pixel gilt als "rasterartig", wenn er in *jedem*
   Kanal höchstens so dunkel ist wie die Rasterlinien (+ Toleranz). Blaue Tinte
   ist im B-Kanal viel dunkler als hellblaues Karo, Bleistift ist unbunt -> beide
   bleiben erhalten (der schwierige Fall "blau auf blau").
3. Entfernt werden nur Pixel im Linienband, die (a) ein Grat senkrecht zur Linie
   sind bzw. dessen Randsaum, (b) rasterartig sind und (c) nicht an einer
   Kreuzung mit einem Strich liegen (oberhalb UND unterhalb des Bandes dunkel).
   Im Zweifel bleibt ein Rasterrest stehen.
4. Rote Randlinie: im Band um die Linie alles "Rötliche" (im R-Kanal hell,
   in G/B dunkel) -> weiß; dunkle Tinte ist im R-Kanal dunkel und bleibt.
5. Lochrand links von ``left_cut_px`` und Löcher -> weiß.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import cv2
import numpy as np

from .paper import ridge_multi

#: Toleranzfaktor auf das 90%-Quantil der Raster-Dunkelheit je Kanal.
GRID_BOUND_FACTOR = 1.4
#: additive Toleranz (Grauwerte) auf die Rasterschranke, zusätzlich zu 2.5 * Rauschen.
GRID_BOUND_ADD = 8.0


@dataclass
class GridParams:
    kind: str = "blanko"
    h_positions: list = field(default_factory=list)    # y (volle Auflösung) waagrechter Linien
    v_positions: list = field(default_factory=list)    # x senkrechter Rasterlinien
    h_period: float | None = None
    v_period: float | None = None
    line_width: float = 2.0
    margin_x: list = field(default_factory=list)
    margin_red: bool = False
    holes: list = field(default_factory=list)
    left_cut: int = 0
    ppm: float = 10.0
    noise: float = 3.0


def _shift(a: np.ndarray, dy: int, dx: int, fill=0) -> np.ndarray:
    """out[y, x] = a[y - dy, x - dx] (mit Füllwert)."""
    out = np.full_like(a, fill)
    h, w = a.shape[:2]
    ys0, ys1 = max(0, dy), min(h, h + dy)
    xs0, xs1 = max(0, dx), min(w, w + dx)
    out[ys0:ys1, xs0:xs1] = a[ys0 - dy:ys1 - dy, xs0 - dx:xs1 - dx]
    return out


def _track(R: np.ndarray, positions, period: float, strip: int, horizontal: bool):
    """Lokale Linienlagen je Streifen. Rückgabe (n_lines x n_strips) float, NaN = nicht gefunden."""
    A = R if horizontal else R.T
    H, W = A.shape
    ns = max(1, int(round(W / float(strip))))
    M = cv2.resize(A.astype(np.float32), (ns, H), interpolation=cv2.INTER_AREA)   # Mittel je Streifen
    r = max(2, int(round(0.3 * period)))
    out = np.full((len(positions), ns), np.nan, np.float32)
    for k, y in enumerate(positions):
        a, b = int(round(y)) - r, int(round(y)) + r + 1
        a, b = max(0, a), min(H, b)
        if b - a < 3:
            continue
        win = M[a:b]
        j = np.argmax(win, axis=0)
        v = win[j, np.arange(ns)]
        yy = (a + j).astype(np.float32)
        ok = v > 1.5
        yy[~ok] = np.nan
        if np.isfinite(yy).sum() == 0:
            continue
        # Ausreißer gegen gleitenden Median ersetzen
        med = np.copy(yy)
        for s in range(ns):
            lo, hi = max(0, s - 3), min(ns, s + 4)
            seg = yy[lo:hi]
            seg = seg[np.isfinite(seg)]
            med[s] = np.median(seg) if seg.size else np.nan
        bad = ~np.isfinite(yy) | (np.abs(yy - med) > 2.5)
        yy[bad] = med[bad]
        out[k] = yy
    return out, ns


def _band_mask(shape, tracks: np.ndarray, ns: int, hw: int, horizontal: bool) -> np.ndarray:
    H, W = shape if horizontal else (shape[1], shape[0])
    m = np.zeros((H, W), np.uint8)
    bounds = np.linspace(0, W, ns + 1).astype(int)
    for k in range(tracks.shape[0]):
        for s in range(ns):
            y = tracks[k, s]
            if not np.isfinite(y):
                continue
            y = int(round(y))
            m[max(0, y - hw):min(H, y + hw + 1), bounds[s]:bounds[s + 1]] = 1
    return m if horizontal else np.ascontiguousarray(m.T)


def _grid_signature(dark_bgr: np.ndarray, sample_mask: np.ndarray, max_n: int = 40000):
    ys, xs = np.nonzero(sample_mask)
    if len(xs) < 50:
        return None
    if len(xs) > max_n:
        idx = np.random.default_rng(0).choice(len(xs), max_n, replace=False)
        ys, xs = ys[idx], xs[idx]
    v = dark_bgr[ys, xs].astype(np.float32)
    return np.percentile(v, 50, axis=0), np.percentile(v, 90, axis=0)


def remove_grid(norm_bgr: np.ndarray, norm_gray: np.ndarray, p: GridParams) -> np.ndarray:
    """Maske (uint8 0/1) der zu weißenden Pixel."""
    H, W = norm_gray.shape
    dark = cv2.subtract(np.full_like(norm_gray, 255), norm_gray)
    dark_bgr = cv2.subtract(np.full_like(norm_bgr, 255), norm_bgr)
    remove = np.zeros((H, W), np.uint8)
    ppm = max(p.ppm, 1.0)
    lw = max(1.0, p.line_width)
    hw = int(np.ceil(lw / 2.0 + 1.0))
    d1 = max(2, int(np.ceil(lw / 2.0 + 0.5)))
    deltas = (d1, d1 + 1)
    t_r = max(5.0, 2.5 * p.noise)
    t_c = max(18.0, 4.0 * p.noise)
    strong_ink = cv2.dilate((dark > 110).astype(np.uint8), cv2.getStructuringElement(cv2.MORPH_RECT, (5, 5)))

    dirs = []
    if p.kind in ("kariert", "liniert") and p.h_positions and p.h_period:
        dirs.append(True)
    if p.kind == "kariert" and p.v_positions and p.v_period:
        dirs.append(False)

    bands, ridges = {}, {}
    for horizontal in dirs:
        R = ridge_multi(dark, deltas, horizontal)
        pos = p.h_positions if horizontal else p.v_positions
        per = p.h_period if horizontal else p.v_period
        strip = max(32, int(round(1.6 * per)))
        tracks, ns = _track(R, pos, per, strip, horizontal)
        bands[horizontal] = _band_mask((H, W), tracks, ns, hw, horizontal)
        ridges[horizontal] = R

    if dirs:
        # Rastersignatur aus sicheren Linienpixeln
        sample = np.zeros((H, W), np.uint8)
        for horizontal in dirs:
            sample |= (bands[horizontal] > 0) & (ridges[horizontal] >= max(t_r, 10)) & (strong_ink == 0)
        sig = _grid_signature(dark_bgr, sample)
        if sig is not None:
            g50, g90 = sig
            add = GRID_BOUND_ADD + 2.5 * p.noise
            bound = np.maximum(g90 * GRID_BOUND_FACTOR, g50 * 1.8) + add
            bound = np.minimum(bound, 150.0)
            gridlike = np.ones((H, W), bool)
            for c in range(3):
                gridlike &= dark_bgr[..., c] <= bound[c]
            lum_bound = float(np.clip(np.mean(bound) * 1.05, 0, 150))
            gridlike &= dark <= lum_bound
            gl8 = gridlike.astype(np.uint8)
            for horizontal in dirs:
                band = bands[horizontal]
                other = bands.get(not horizontal)
                R = ridges[horizontal]
                core = (band > 0) & (R >= t_r) & gridlike
                # Randsaum: senkrecht zur Linie erweitern, nur rasterartig und im Band
                k = np.ones((2 * hw + 1, 1), np.uint8) if horizontal else np.ones((1, 2 * hw + 1), np.uint8)
                fringe = cv2.dilate(core.astype(np.uint8), k) & band & gl8
                rem = fringe.astype(bool) | core
                # Kreuzungsschutz: Strich läuft oberhalb UND unterhalb des Bandes weiter
                off = hw + 2
                if horizontal:
                    up, dn = _shift(dark, off, 0), _shift(dark, -off, 0)
                else:
                    up, dn = _shift(dark, 0, off), _shift(dark, 0, -off)
                cross = (up > t_c) & (dn > t_c)
                if other is not None:
                    cross &= other == 0          # Rasterkreuzungen sind keine Striche
                kc = np.ones((1, 3), np.uint8) if horizontal else np.ones((3, 1), np.uint8)
                cross = cv2.dilate(cross.astype(np.uint8), kc) > 0
                rem &= ~cross
                remove |= rem.astype(np.uint8)

    # Randlinien
    for mx in p.margin_x:
        _remove_margin(dark, dark_bgr, remove, float(mx), p, t_c)

    # Lochrand
    if p.left_cut > 0:
        remove[:, :min(W, int(p.left_cut))] = 1
    for (cx, cy, r) in p.holes:
        cv2.circle(remove, (int(round(cx)), int(round(cy))), int(round(r + 1.0 * ppm)), 1, -1)
    return remove


def _remove_margin(dark, dark_bgr, remove, mx, p: GridParams, t_c):
    H, W = dark.shape
    ppm = p.ppm
    half = int(round(1.5 * ppm))
    x0, x1 = max(0, int(mx) - half), min(W, int(mx) + half + 1)
    if x1 - x0 < 3:
        return
    roi = dark_bgr[:, x0:x1].astype(np.int16)
    if p.margin_red:
        score = np.clip((roi[..., 0] + roi[..., 1]) // 2 - roi[..., 2], 0, 255).astype(np.float32)
    else:
        score = dark[:, x0:x1].astype(np.float32)
    # Lage je Zeilenblock verfolgen
    blk = max(16, int(round(8 * ppm)))
    lw = max(2, int(round(0.25 * ppm)) + 2)
    for y0 in range(0, H, blk):
        y1 = min(H, y0 + blk)
        prof = score[y0:y1].mean(axis=0)
        if prof.max() < 6:
            continue
        j = int(np.argmax(prof))
        a, b = max(0, j - lw), min(x1 - x0, j + lw + 1)
        sub = roi[y0:y1, a:b]
        if p.margin_red:
            redness = (sub[..., 0] + sub[..., 1]) // 2 - sub[..., 2]
            m = (redness > 10) & (sub[..., 2] < 70)
        else:
            sig = np.percentile(dark[y0:y1, x0 + a:x0 + b], 90)
            m = dark[y0:y1, x0 + a:x0 + b] <= sig + 10
            # Kreuzungsschutz links/rechts
            lft = dark[y0:y1, max(0, x0 + a - 3)][:, None] > t_c
            rgt = dark[y0:y1, min(W - 1, x0 + b + 2)][:, None] > t_c
            m &= ~(lft & rgt)
        remove[y0:y1, x0 + a:x0 + b] |= m.astype(np.uint8)
