"""Beleuchtungsausgleich: Papierhintergrund schätzen, durch ihn teilen, Kontrast anheben."""
from __future__ import annotations

import cv2
import numpy as np

from ._common import odd

#: Auflösung (px/mm) der Hintergrundschätzung.
BG_PX_PER_MM = 2.0
#: Schließen (Tinte entfernen) mit Durchmesser in mm: größer als dickste Striche.
BG_CLOSE_MM = 3.5
#: Glättung des Hintergrunds (Gauß-Sigma in mm).
BG_SMOOTH_MM = 1.5


def estimate_background(img: np.ndarray, px_per_mm: float, *, valid: np.ndarray | None = None) -> np.ndarray:
    """Schätzt den hellen Papierhintergrund (gleiche Größe/Kanäle wie ``img``, uint8).

    Verkleinern -> morphologisches Schließen (entfernt dunkle Tinte) -> Median ->
    Gauß -> zurückskalieren. ``valid`` (uint8/bool, optional): Pixel außerhalb
    werden vorher mit dem Median des Papiers gefüllt (Ränder nach Drehung).
    """
    h, w = img.shape[:2]
    f = min(1.0, BG_PX_PER_MM / max(px_per_mm, 1e-3))
    sw, sh = max(8, int(round(w * f))), max(8, int(round(h * f)))
    small = cv2.resize(img, (sw, sh), interpolation=cv2.INTER_AREA)
    if valid is not None:
        vs = cv2.resize(valid.astype(np.uint8) * 255, (sw, sh), interpolation=cv2.INTER_AREA) > 250
        if vs.any() and not vs.all():
            med = np.median(small[vs], axis=0)
            small = small.copy()
            small[~vs] = med.astype(np.uint8)
    fx = sw / float(w)
    k = odd(BG_CLOSE_MM * px_per_mm * fx, 3)
    se = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k, k))
    bg = cv2.morphologyEx(small, cv2.MORPH_CLOSE, se)
    bg = cv2.medianBlur(bg, 5)
    sig = max(0.8, BG_SMOOTH_MM * px_per_mm * fx)
    bg = cv2.GaussianBlur(bg, (0, 0), sig)
    bg = cv2.resize(bg, (w, h), interpolation=cv2.INTER_LINEAR)
    return np.maximum(bg, 1)


def divide_background(img: np.ndarray, bg: np.ndarray) -> np.ndarray:
    """img / bg * 255 (uint8, gesättigt). Papier -> ~255."""
    return cv2.divide(img, bg, scale=255.0)


def paper_noise(norm_gray: np.ndarray, valid: np.ndarray | None = None) -> float:
    """Rauschen (Sigma) des Papiers im normierten Bild, robust über MAD der hellen Pixel."""
    v = norm_gray if valid is None else norm_gray[valid > 0]
    if v.size > 400_000:
        v = v.ravel()[:: max(1, v.size // 400_000)]
    v = v[v > 200].astype(np.float32)
    if v.size < 100:
        return 6.0
    med = float(np.median(v))
    mad = float(np.median(np.abs(v - med)))
    return max(1.0, 1.4826 * mad)


def contrast_lut(lo: float, hi: float, gamma: float = 1.15) -> np.ndarray:
    """LUT: lo -> 0, hi -> 255, dazwischen Potenzkurve (gamma > 1 dunkelt Mitteltöne)."""
    x = np.arange(256, dtype=np.float32)
    t = np.clip((x - lo) / max(1.0, hi - lo), 0.0, 1.0)
    return np.clip(255.0 * t ** gamma + 0.5, 0, 255).astype(np.uint8)


def choose_contrast(norm_gray: np.ndarray, valid: np.ndarray | None = None) -> tuple[float, float]:
    """Wählt (lo, hi) für die Kontrastkurve: hi knapp unter dem Papier (Rauschen weg),
    lo bei dunkler Tinte (robust), aber nie so hoch, dass Bleistift verloren geht."""
    sigma = paper_noise(norm_gray, valid)
    hi = float(np.clip(255.0 - 3.0 * sigma, 205.0, 242.0))
    v = norm_gray if valid is None else norm_gray[valid > 0]
    if v.size > 400_000:
        v = v.ravel()[:: max(1, v.size // 400_000)]
    dark = v[v < hi - 25]
    if dark.size < 50:
        lo = 40.0
    else:
        lo = float(np.percentile(dark, 3))
    lo = float(np.clip(lo, 0.0, 110.0))
    return lo, hi
