"""Ausschnitte für die Erkennung und die Prüfansicht."""
from __future__ import annotations

import cv2
import numpy as np

from ..types import BBox, PreparedPage, Region
from ._common import to_bgr
from .segment import char_height

VARIANTS = ("tight", "context", "binar", "original")
#: Skalierung relativ zu 'tight'.
VARIANT_SCALE = {"tight": 1.0, "context": 0.8, "binar": 1.25, "original": 1.0}
#: Markierungsfarbe (BGR) und Deckkraft für 'context'.
HIGHLIGHT_BGR = (40, 120, 255)
HIGHLIGHT_ALPHA = 0.55
PALETTE = [(40, 40, 230), (200, 90, 20), (30, 150, 30), (170, 40, 170), (0, 140, 230),
           (150, 120, 0), (90, 60, 200), (60, 160, 160), (180, 30, 90), (20, 100, 160)]


def estimate_x_height(ink: np.ndarray, bbox: BBox) -> float:
    """Typische Zeichenhöhe der Tinte in der bbox (Median der Komponentenhöhen)."""
    x0, y0, x1, y1 = bbox
    sub = ink[max(0, y0):y1, max(0, x0):x1]
    if sub.size == 0:
        return max(8.0, 0.35 * (y1 - y0))
    n, _, st, _ = cv2.connectedComponentsWithStats((sub > 0).astype(np.uint8), connectivity=8)
    if n <= 1:
        return max(8.0, 0.35 * (y1 - y0))
    return max(4.0, char_height(st[1:, 3], st[1:, 4]))


def _norm_bbox(page_shape, bbox) -> tuple[int, int, int, int]:
    H, W = page_shape[:2]
    x0, y0, x1, y1 = (int(round(float(v))) for v in bbox)
    x0, x1 = sorted((x0, x1))
    y0, y1 = sorted((y0, y1))
    x0, y0 = max(0, min(W - 1, x0)), max(0, min(H - 1, y0))
    x1, y1 = max(x0 + 1, min(W, x1)), max(y0 + 1, min(H, y1))
    return x0, y0, x1, y1


def crop_window(page_shape, bbox: BBox, variant: str, xh: float) -> tuple[int, int, int, int]:
    """Ausschnittfenster (rectified-Koordinaten) je Variante."""
    H, W = page_shape[:2]
    x0, y0, x1, y1 = bbox
    if variant == "context":
        line_h = min(float(y1 - y0), 3.0 * xh)
        py = 1.2 * max(line_h, 1.5 * xh)
        px = 1.0 * xh + 0.03 * (x1 - x0)
    else:
        py = px = 0.6 * xh
    return (int(max(0, np.floor(x0 - px))), int(max(0, np.floor(y0 - py))),
            int(min(W, np.ceil(x1 + px))), int(min(H, np.ceil(y1 + py))))


def _resize(img: np.ndarray, s: float, binary: bool = False) -> np.ndarray:
    h, w = img.shape[:2]
    size = (max(1, int(round(w * s))), max(1, int(round(h * s))))
    if binary:
        out = cv2.resize(img, size, interpolation=cv2.INTER_AREA if s < 1 else cv2.INTER_LINEAR)
        return np.where(out >= 128, 255, 0).astype(np.uint8)
    return cv2.resize(img, size, interpolation=cv2.INTER_AREA if s < 1 else cv2.INTER_CUBIC)


def _highlight(img: np.ndarray, ink_mask: np.ndarray, rect, thickness: int) -> np.ndarray:
    """Halbtransparenter Rahmen um rect; Tintenpixel bleiben unverdeckt."""
    over = np.zeros(img.shape[:2], np.uint8)
    cv2.rectangle(over, (int(rect[0]), int(rect[1])), (int(rect[2]), int(rect[3])), 255, thickness)
    if ink_mask is not None:
        over[ink_mask > 0] = 0
    sel = over > 0
    out = img.copy()
    col = np.array(HIGHLIGHT_BGR, np.float32)
    out[sel] = (out[sel].astype(np.float32) * (1 - HIGHLIGHT_ALPHA) + col * HIGHLIGHT_ALPHA).astype(np.uint8)
    return out


def crop_region(page: PreparedPage, bbox: BBox, variant: str, *, target_x_height: float = 40.0,
                x_height: float | None = None, max_long_edge: int = 2400, highlight: bool = True) -> np.ndarray:
    """Ausschnitt einer Region.

    'tight' (clean, grau), 'context' (rectified farbig, ±1.2 Zeilen, Markierung),
    'binar' (Tinte schwarz auf weiß, grau 0/255), 'original' (rectified farbig).
    Skaliert auf Zeichenhöhe ≈ target_x_height (context x0.8, binar x1.25),
    lange Kante <= max_long_edge.
    """
    if variant not in VARIANTS:
        raise ValueError(f"unbekannte Variante {variant!r}; erlaubt: {VARIANTS}")
    bb = _norm_bbox(page.rectified.shape, bbox)
    xh = float(x_height) if x_height and x_height > 0 else estimate_x_height(page.ink, bb)
    win = crop_window(page.rectified.shape, bb, variant, xh)
    wx0, wy0, wx1, wy1 = win
    s = VARIANT_SCALE[variant] * float(target_x_height) / max(xh, 1.0)
    long_edge = max(wx1 - wx0, wy1 - wy0)
    if long_edge * s > max_long_edge:
        s = max_long_edge / float(long_edge)
    if variant == "tight":
        return _resize(page.clean[wy0:wy1, wx0:wx1], s)
    if variant == "binar":
        return 255 - _resize(page.ink[wy0:wy1, wx0:wx1], s, binary=True)
    img = _resize(to_bgr(page.rectified[wy0:wy1, wx0:wx1]), s)
    if variant == "context" and highlight:
        pad = 0.3 * xh
        rect = ((bb[0] - pad - wx0) * s, (bb[1] - pad - wy0) * s, (bb[2] + pad - wx0) * s, (bb[3] + pad - wy0) * s)
        ink = _resize(page.ink[wy0:wy1, wx0:wx1], s, binary=True)
        ink = cv2.dilate(ink, np.ones((3, 3), np.uint8))
        img = _highlight(img, ink, rect, max(2, int(round(0.08 * target_x_height))))
    return img


def tile_crop(img: np.ndarray, *, max_width: int = 2400, overlap: float = 0.15) -> list[np.ndarray]:
    """Teilt sehr breite Ausschnitte in überlappende Kacheln (Schnitte bevorzugt in Lücken)."""
    h, w = img.shape[:2]
    max_width = max(16, int(max_width))
    if w <= max_width:
        return [img]
    overlap = float(np.clip(overlap, 0.0, 0.9))
    step = max_width * (1.0 - overlap)
    n = int(np.ceil((w - max_width) / step)) + 1
    starts = np.linspace(0, w - max_width, n)
    g = img if img.ndim == 2 else cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    col_dark = (255 - g.astype(np.int32)).sum(axis=0)
    tiles = []
    win = int(0.25 * overlap * max_width)
    prev_end = 0
    for i, s0 in enumerate(starts):
        a = int(round(s0))
        if 0 < i < n - 1 and win > 2:
            lo, hi = max(prev_end - int(overlap * max_width), a - win), min(w - max_width, a + win)
            if hi > lo:
                a = lo + int(np.argmin(col_dark[lo:hi + 1]))
        b = min(w, a + max_width)
        if i == n - 1:
            a, b = w - max_width, w
        tiles.append(img[:, a:b].copy())
        prev_end = b
    return tiles


def draw_marks(page: PreparedPage, regions: list[Region], *, max_long_edge: int = 2400) -> tuple[np.ndarray, float]:
    """Verkleinerte Seite mit nummerierten Rahmen. Rückgabe (bild, skalierung rectified->bild)."""
    H, W = page.rectified.shape[:2]
    f = min(1.0, float(max_long_edge) / max(H, W))
    img = cv2.resize(to_bgr(page.rectified), (max(1, int(round(W * f))), max(1, int(round(H * f)))),
                     interpolation=cv2.INTER_AREA if f < 1 else cv2.INTER_LINEAR)
    h, w = img.shape[:2]
    ink = cv2.resize(page.ink, (w, h), interpolation=cv2.INTER_AREA) > 0
    integ = cv2.integral(ink.astype(np.uint8))
    long_side = max(h, w)
    th = max(1, int(round(long_side / 1200)))
    font = cv2.FONT_HERSHEY_SIMPLEX
    fs = max(0.45, long_side / 2600.0)
    ft = max(1, int(round(fs * 2)))
    placed = []
    occ = np.zeros((h, w), np.uint8)
    for r in regions:
        x0, y0, x1, y1 = (int(round(v * f)) for v in r.bbox)
        col = PALETTE[(r.id - 1) % len(PALETTE)]
        cv2.rectangle(img, (x0, y0), (x1, y1), col, th, cv2.LINE_AA)
        txt = str(r.id)
        (tw, tht), base = cv2.getTextSize(txt, font, fs, ft)
        lw, lh = tw + 8, tht + base + 6
        cands = [(x0 - lw - 2, y0), (x0, y0 - lh - 2), (x1 + 2, y0), (x0 + 2, y0 + 2), (x0 - lw - 2, y1 - lh)]
        best, best_cost = None, None
        for (lx, ly) in cands:
            lx2, ly2 = lx + lw, ly + lh
            if lx < 0 or ly < 0 or lx2 > w or ly2 > h:
                continue
            ink_cnt = int(integ[ly2, lx2] - integ[ly, lx2] - integ[ly2, lx] + integ[ly, lx])
            clash = int(occ[ly:ly2, lx:lx2].any())
            cost = ink_cnt + 10000 * clash
            if best_cost is None or cost < best_cost:
                best, best_cost = (lx, ly), cost
        if best is None:
            best = (max(0, min(w - lw, x0)), max(0, min(h - lh, y0)))
        lx, ly = best
        cv2.rectangle(img, (lx, ly), (lx + lw, ly + lh), col, -1)
        lum = 0.114 * col[0] + 0.587 * col[1] + 0.299 * col[2]
        tc = (0, 0, 0) if lum > 150 else (255, 255, 255)
        cv2.putText(img, txt, (lx + 4, ly + tht + 3), font, fs, tc, ft, cv2.LINE_AA)
        occ[ly:ly + lh, lx:lx + lw] = 1
        placed.append((lx, ly))
    return img, f
