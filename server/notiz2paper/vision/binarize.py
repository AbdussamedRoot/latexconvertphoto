"""Tintenmaske aus dem bereinigten Bild (Sauvola + Hysterese + Fleckenfilter)."""
from __future__ import annotations

import cv2
import numpy as np

from ._common import odd

#: Sauvola-Parameter (k, R). Fenster ~3 mm.
SAUVOLA_K = 0.25
SAUVOLA_R = 128.0
SAUVOLA_WINDOW_MM = 3.0
#: Komponenten brauchen mindestens einen Pixel dunkler als dies (Hysterese).
STRONG_THRESHOLD = 192
#: Kleinste Tintenfläche in mm^2 (Punkte über i/ä und \dot{x} sind ~0.2-0.5 mm^2).
MIN_INK_AREA_MM2 = 0.05


def sauvola(gray: np.ndarray, window: int, k: float = SAUVOLA_K, R: float = SAUVOLA_R) -> np.ndarray:
    g = gray.astype(np.float32)
    w = odd(window, 3)
    m = cv2.boxFilter(g, cv2.CV_32F, (w, w), borderType=cv2.BORDER_REFLECT)
    m2 = cv2.boxFilter(g * g, cv2.CV_32F, (w, w), borderType=cv2.BORDER_REFLECT)
    s = cv2.sqrt(cv2.max(m2 - m * m, 0))
    T = m * (1.0 + k * (s / R - 1.0))
    return g < T


def ink_from_clean(clean: np.ndarray, ppm: float, valid: np.ndarray | None = None) -> np.ndarray:
    """Binärmaske (uint8 0/255, 255 = Tinte)."""
    ppm = max(ppm, 1.0)
    weak = sauvola(clean, int(round(SAUVOLA_WINDOW_MM * ppm))) & (clean < 235)
    if valid is not None:
        weak &= valid > 0
    weak8 = weak.astype(np.uint8)
    n, lab, st, _ = cv2.connectedComponentsWithStats(weak8, connectivity=8)
    if n <= 1:
        return weak8 * 255
    strong = (clean < STRONG_THRESHOLD) & weak
    has_strong = np.zeros(n, bool)
    has_strong[np.unique(lab[strong])] = True
    area = st[:, cv2.CC_STAT_AREA]
    keep = has_strong & (area >= max(3, MIN_INK_AREA_MM2 * ppm * ppm))
    keep[0] = False
    # Randartefakte: lange dünne Streifen am Bildrand, große dunkle Randflächen
    H, W = clean.shape
    x, y = st[:, cv2.CC_STAT_LEFT], st[:, cv2.CC_STAT_TOP]
    bw, bh = st[:, cv2.CC_STAT_WIDTH], st[:, cv2.CC_STAT_HEIGHT]
    tol = max(2, int(0.5 * ppm))
    touch_lr = (x <= tol) | (x + bw >= W - tol)
    touch_tb = (y <= tol) | (y + bh >= H - tol)
    strip_lr = touch_lr & (bh >= 15 * ppm) & (bw <= 3 * ppm)
    strip_tb = touch_tb & (bw >= 15 * ppm) & (bh <= 3 * ppm)
    blob = (touch_lr | touch_tb) & (area >= 0.01 * H * W) & (area >= 0.35 * bw * bh)
    keep &= ~(strip_lr | strip_tb | blob)
    return (keep[lab].astype(np.uint8)) * 255
