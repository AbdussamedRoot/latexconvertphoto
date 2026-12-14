"""Nahaufnahmen auf das entzerrte Blatt registrieren und als bessere Quelle nutzen."""
from __future__ import annotations

import cv2
import numpy as np

from ..types import BBox, PreparedPage
from ._common import apply_h, polygon_area, resize_long, scale_matrix, to_gray, translate_matrix
from .binarize import ink_from_clean
from .crops import VARIANTS, _norm_bbox, crop_region, crop_window, estimate_x_height
from .gridremove import GridParams, remove_grid
from .normalize import choose_contrast, contrast_lut, divide_background, estimate_background

MATCH_LONG = 2000
RATIO = 0.75
MIN_INLIERS = 15
MIN_INLIER_FRAC = 0.2
#: Nahaufnahme muss mindestens so viel feiner auflösen, um bevorzugt zu werden.
MIN_GAIN = 1.15


def _norm_for_matching(gray: np.ndarray) -> np.ndarray:
    k = max(15, (min(gray.shape) // 40) | 1)
    bg = cv2.morphologyEx(gray, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k, k)))
    bg = cv2.GaussianBlur(bg, (0, 0), k / 2.0)
    return cv2.divide(gray, np.maximum(bg, 1), scale=255)


def register_closeup(page: PreparedPage, closeup_bgr: np.ndarray) -> np.ndarray | None:
    """3x3-Homographie Nahaufnahme -> rectified, oder None (zu wenig/unplausible Übereinstimmung)."""
    if closeup_bgr is None or closeup_bgr.size == 0:
        return None
    pg, fp = resize_long(page.enhanced, MATCH_LONG)
    sift = cv2.SIFT_create(nfeatures=8000)
    kp2, d2 = sift.detectAndCompute(pg, None)
    if d2 is None or len(kp2) < 10:
        return None
    matcher = cv2.BFMatcher(cv2.NORM_L2)
    gray = to_gray(closeup_bgr)
    best = None
    # mehrere Maßstäbe: die Nahaufnahme ist typischerweise 1.5-5x feiner als die Seite
    for long_side in (MATCH_LONG, MATCH_LONG // 2, MATCH_LONG // 4):
        cg, fc = resize_long(gray, long_side)
        if max(cg.shape) < 250:
            break
        kp1, d1 = sift.detectAndCompute(_norm_for_matching(cg), None)
        if d1 is None or len(kp1) < 10:
            continue
        knn = matcher.knnMatch(d1, d2, k=2)
        good = [p[0] for p in knn if len(p) == 2 and p[0].distance < RATIO * p[1].distance]
        if len(good) < MIN_INLIERS:
            continue
        src = np.float32([kp1[m.queryIdx].pt for m in good]).reshape(-1, 1, 2)
        dst = np.float32([kp2[m.trainIdx].pt for m in good]).reshape(-1, 1, 2)
        Hs, inl = cv2.findHomography(src, dst, cv2.RANSAC, 4.0, maxIters=5000, confidence=0.995)
        if Hs is None or inl is None:
            continue
        n_in = int(inl.sum())
        if n_in < MIN_INLIERS or n_in < MIN_INLIER_FRAC * len(good):
            continue
        if best is None or n_in > best[0]:
            best = (n_in, Hs, fc)
        if n_in >= 60:
            break
    if best is None:
        return None
    _, Hs, fc = best
    H = scale_matrix(1.0 / fp) @ Hs @ scale_matrix(fc)
    H = H / H[2, 2]
    # Plausibilität
    ch, cw = closeup_bgr.shape[:2]
    quad = apply_h(H, np.array([[0, 0], [cw, 0], [cw, ch], [0, ch]], np.float64))
    if not np.all(np.isfinite(quad)):
        return None
    if not cv2.isContourConvex(quad.astype(np.float32).reshape(-1, 1, 2)):
        return None
    PH, PW = page.rectified.shape[:2]
    area = polygon_area(quad)
    if not (0.002 * PH * PW <= area <= 1.5 * PH * PW):
        return None
    if np.linalg.det(H[:2, :2]) <= 0:
        return None
    c = quad.mean(axis=0)
    if not (-0.1 * PW <= c[0] <= 1.1 * PW and -0.1 * PH <= c[1] <= 1.1 * PH):
        return None
    return H


def _local_resolution(Hinv: np.ndarray, x: float, y: float) -> float:
    """Quell-Pixel pro rectified-Pixel (Wurzel der Jacobi-Determinante) bei (x, y)."""
    p = apply_h(Hinv, np.array([[x, y], [x + 1, y], [x, y + 1]], np.float64))
    J = np.column_stack([p[1] - p[0], p[2] - p[0]])
    return float(np.sqrt(abs(np.linalg.det(J))))


def _patch_page(page: PreparedPage, patch: np.ndarray, valid: np.ndarray, k: float, origin) -> PreparedPage:
    """Mini-PreparedPage für eine aus der Nahaufnahme gewarpte Kachel (k-fache Auflösung)."""
    from ..types import PreparedPage as PP
    vis = dict(getattr(page.paper, "__dict__", {}).get("_vision", {}) or {})
    ppm = float(vis.get("ppm") or page.quality.px_per_mm or (page.rectified.shape[1] / 210.0)) * k
    ox, oy = origin
    v8 = valid.astype(np.uint8) * 255
    bg = estimate_background(patch, ppm, valid=v8)
    nb = divide_background(patch, bg)
    nb[~valid] = 255
    ng = cv2.cvtColor(nb, cv2.COLOR_BGR2GRAY)
    lo, hi = choose_contrast(ng, v8)
    enhanced = cv2.LUT(ng, contrast_lut(lo, hi, 1.15))
    kind = page.paper.kind
    hp, vp = vis.get("h_period"), vis.get("v_period")
    gp = GridParams(kind=kind,
                    h_positions=[(y - oy) * k for y in vis.get("h_positions", [])],
                    v_positions=[(x - ox) * k for x in vis.get("v_positions", [])],
                    h_period=hp * k if hp else None, v_period=vp * k if vp else None,
                    line_width=float(vis.get("line_width", 2.5)) * k,
                    margin_x=[(x - ox) * k for x in vis.get("margin_x", [])],
                    margin_red=bool(vis.get("margin_red", False)),
                    holes=[((cx - ox) * k, (cy - oy) * k, r * k) for (cx, cy, r) in vis.get("holes", [])],
                    left_cut=int(max(0, (page.paper.left_cut_px - ox) * k)) if page.paper.left_cut_px else 0,
                    ppm=ppm, noise=float(vis.get("noise", 3.0)))
    h, w = ng.shape
    gp.h_positions = [y for y in gp.h_positions if -5 <= y <= h + 5]
    gp.v_positions = [x for x in gp.v_positions if -5 <= x <= w + 5]
    removal = remove_grid(nb, ng, gp)
    clean = enhanced.copy()
    clean[removal > 0] = 255
    clean[~valid] = 255
    ink = ink_from_clean(clean, ppm, v8)
    return PP(original=patch, rectified=patch, homography=None, page_found=True, enhanced=enhanced, clean=clean,
              ink=ink, paper=page.paper, quality=page.quality, rotation_deg=0.0, source_path=None)


def best_source_crop(page: PreparedPage, closeups: list[tuple[np.ndarray, np.ndarray]], bbox: BBox, variant: str,
                     **kw) -> np.ndarray:
    """Wie ``crop_region``, aber aus der Quelle mit der höchsten effektiven Auflösung, die den
    Ausschnitt ganz enthält (Nahaufnahme per Warp), sonst aus der Seite.

    ``closeups``: Liste (bild_bgr, H) mit H aus ``register_closeup``. ``kw`` wie ``crop_region``.
    """
    if variant not in VARIANTS:
        raise ValueError(f"unbekannte Variante {variant!r}; erlaubt: {VARIANTS}")
    target = float(kw.get("target_x_height", 40.0))
    max_long = int(kw.get("max_long_edge", 2400))
    highlight = bool(kw.get("highlight", True))
    bb = _norm_bbox(page.rectified.shape, bbox)
    xh = kw.get("x_height")
    xh = float(xh) if xh and xh > 0 else estimate_x_height(page.ink, bb)
    win = crop_window(page.rectified.shape, bb, variant, xh)
    wx0, wy0, wx1, wy1 = win
    best = None
    for item in closeups or []:
        if item is None or len(item) != 2 or item[1] is None:
            continue
        img, H = item
        try:
            Hinv = np.linalg.inv(np.asarray(H, np.float64))
        except np.linalg.LinAlgError:
            continue
        ch, cw = img.shape[:2]
        c = apply_h(Hinv, np.array([[wx0, wy0], [wx1, wy0], [wx1, wy1], [wx0, wy1]], np.float64))
        if not np.all(np.isfinite(c)) or c[:, 0].min() < 1 or c[:, 1].min() < 1 or c[:, 0].max() > cw - 2 or c[:, 1].max() > ch - 2:
            continue
        res = _local_resolution(Hinv, 0.5 * (wx0 + wx1), 0.5 * (wy0 + wy1))
        if res >= MIN_GAIN and (best is None or res > best[2]):
            best = (img, np.asarray(H, np.float64), res)
    if best is None:
        return crop_region(page, bb, variant, target_x_height=target, x_height=xh, max_long_edge=max_long,
                           highlight=highlight)
    img, H, res = best
    k = float(min(res, 4.0))
    PH, PW = page.rectified.shape[:2]
    ppm = float(page.quality.px_per_mm or PW / 210.0)
    m = 8.0 * ppm
    px0, py0 = max(0.0, wx0 - m), max(0.0, wy0 - m)
    px1, py1 = min(float(PW), wx1 + m), min(float(PH), wy1 + m)
    pw, ph = max(4, int(round((px1 - px0) * k))), max(4, int(round((py1 - py0) * k)))
    M = scale_matrix(k) @ translate_matrix(-px0, -py0) @ H
    src = img
    if res / k > 1.6:   # Nahaufnahme deutlich feiner als Ziel: vorher glätten (Aliasing)
        src = cv2.GaussianBlur(img, (0, 0), 0.5 * res / k)
    patch = cv2.warpPerspective(src, M, (pw, ph), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
    valid = cv2.warpPerspective(np.full(img.shape[:2], 255, np.uint8), M, (pw, ph), flags=cv2.INTER_NEAREST) > 0
    sub = _patch_page(page, patch, valid, k, (px0, py0))
    bbp = tuple(int(round(v)) for v in ((bb[0] - px0) * k, (bb[1] - py0) * k, (bb[2] - px0) * k, (bb[3] - py0) * k))
    return crop_region(sub, bbp, variant, target_x_height=target, x_height=xh * k, max_long_edge=max_long,
                       highlight=highlight)
