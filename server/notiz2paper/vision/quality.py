"""Bildqualität: Schärfe, Helligkeit, Kontrast, Schatten, Auflösung -> deutsche Warnungen.

Schärfe-Maß: An Tintenkanten (starke Gradienten, etwas aufgeweitet) wird in
nativer Auflösung das Energieverhältnis q = sqrt(Σ|∇I|² / Σ(∇²I)²) bestimmt.
Für eine gaußförmig verwischte Kante ist q proportional zur Unschärfe σ
(Stufe: q = σ·√2, dünne Linie: q = σ·√(2/3)); damit ist q unabhängig von
Kontrast und Tintenmenge ("normierte Laplace-Varianz"). Physikalisch in mm
umgerechnet (q/px_per_mm) wird es auflösungsunabhängig.
``QualityReport.sharpness`` = 1/q_mm (1/mm, höher = schärfer).
"""
from __future__ import annotations

import cv2
import numpy as np

from ..types import QualityReport
from ._common import A4_MM, odd, to_gray

# --- kalibrierte Schwellen (synthetische Testseiten, 10 px/mm, siehe tests/test_vision_quality.py) ---
#: Schärfe (1/mm). Gemessen an Testseiten 10 px/mm: scharf ~11.7, Gauß σ=1 px 8.7,
#: σ=1.5 7.1, σ=2 5.8, σ=2.5 4.7, σ=3.5 3.7; 12-MP-Testfoto scharf 10.5, σ=2.5 5.2.
#: Warnung unterhalb (≈ σ > 1.7 px bei 10 px/mm).
MIN_SHARPNESS = 6.5
#: Papierhelligkeit (0..255, Median des geschätzten Hintergrunds). Normal 180-245,
#: "sehr dunkel" (Belichtung x0.3) ~70.
MIN_PAPER_BRIGHTNESS = 95.0
#: Signal/Rauschen (Papier-Tinte)/σ_Rauschen; darunter gilt das Bild als zu dunkel/verrauscht.
MIN_SNR = 6.0
#: Kontrast (1 - Tinte/Papier). Kugelschreiber ~0.7-0.85, Bleistift ~0.35-0.55.
MIN_CONTRAST = 0.18
#: Schatten: Verhältnis 5%-/95%-Quantil der Papierhelligkeit auf dem Blatt
#: (Testfoto mit 50 % Abdunklung zur Ecke: 0.65, 35 %: 0.76, ohne: 1.0).
MIN_SHADOW_RATIO = 0.7
#: Auflösung (native px/mm) für kleine Indizes (~1.5 mm hoch).
MIN_PX_PER_MM = 7.5
#: Überbelichtung: Anteil gesättigter Pixel.
MAX_CLIPPED_FRAC = 0.35

W_BLUR = "Foto ist unscharf – Handy ruhig halten, scharfstellen lassen und neu aufnehmen."
W_DARK = "Foto ist zu dunkel – mehr Licht oder Blitz verwenden."
W_NOISY = "Foto ist dunkel und verrauscht – mehr Licht verwenden."
W_BRIGHT = "Foto ist überbelichtet – Blitz ausschalten und Spiegelungen vermeiden."
W_CONTRAST = "Schrift ist sehr blass – mehr Licht verwenden, Bleistift ggf. nachziehen."
W_SHADOW = "Starker Schatten auf dem Blatt – Licht von oben/vorne, Hand und Handy nicht zwischen Lampe und Blatt."
W_CUT = "Blatt ist am Bildrand abgeschnitten – ganzes Blatt mit etwas Rand fotografieren."
W_NOPAGE = "Blattränder nicht erkannt – Blatt vollständig und auf dunklem Untergrund fotografieren."


def w_resolution(ppm: float) -> str:
    return (f"Auflösung zu gering für kleine Indizes (≈{ppm:.0f} px/mm) – näher herangehen "
            f"oder Nahaufnahme ergänzen.")


def _background_lowres(gray: np.ndarray, ppm: float):
    f = min(1.0, 2.0 / max(ppm, 1e-3))
    small = cv2.resize(gray, None, fx=f, fy=f, interpolation=cv2.INTER_AREA) if f < 1 else gray
    k = odd(3.5 * ppm * f, 3)
    bg = cv2.morphologyEx(small, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k, k)))
    bg = cv2.medianBlur(bg, 5)
    return small, bg, f


def _sharpness_q(tile: np.ndarray) -> float | None:
    """q in px (siehe Moduldoku) für eine Kachel (normiert, float32 0..1)."""
    g = cv2.GaussianBlur(tile, (0, 0), 0.7)
    gx = cv2.Sobel(g, cv2.CV_32F, 1, 0, ksize=3) / 8.0
    gy = cv2.Sobel(g, cv2.CV_32F, 0, 1, ksize=3) / 8.0
    g2 = gx * gx + gy * gy
    lap = cv2.Laplacian(g, cv2.CV_32F, ksize=1)
    mag = np.sqrt(g2)
    p95 = float(np.percentile(mag, 99.0))
    if p95 < 0.02:
        return None
    edges = (mag >= 0.35 * p95).astype(np.uint8)
    if edges.sum() < 30:
        return None
    E = cv2.dilate(edges, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (9, 9))) > 0
    num = float(g2[E].sum())
    den = float((lap[E] ** 2).sum())
    if den <= 1e-12:
        return None
    return float(np.sqrt(num / den))


def _pick_tiles(norm_small: np.ndarray, valid_small: np.ndarray | None, f: float, shape, tile: int, n: int = 8):
    """Kacheln (in voller Auflösung) mit viel, aber nicht zu viel Tinte."""
    H, W = shape
    vals = norm_small[valid_small > 0] if valid_small is not None else norm_small.ravel()
    p_lo = float(np.percentile(vals, 0.5)) if vals.size else 0.5
    thr = float(np.clip(p_lo + 0.15, 0.55, 0.88))     # relativ: auch blasser/unscharfer Bleistift
    dark = (norm_small < thr).astype(np.float32)
    if valid_small is not None:
        dark *= valid_small
    ts = max(2, int(round(tile * f)))
    hs, ws = dark.shape
    cells = []
    for y in range(0, hs - ts + 1, ts):
        for x in range(0, ws - ts + 1, ts):
            if valid_small is not None and valid_small[y:y + ts, x:x + ts].mean() < 0.95:
                continue
            d = float(dark[y:y + ts, x:x + ts].mean())
            if 0.01 <= d <= 0.35:
                cells.append((d, x, y))
    cells.sort(reverse=True)
    out = []
    for d, x, y in cells[:n]:
        X, Y = int(x / f), int(y / f)
        out.append((X, Y, min(W, X + tile), min(H, Y + tile)))
    return out


def _assess(img_bgr: np.ndarray, *, page_mask: np.ndarray | None, px_per_mm: float | None,
            native_px_per_mm: float | None = None, check_resolution: bool = True) -> QualityReport:
    gray = to_gray(img_bgr)
    H, W = gray.shape
    if px_per_mm is None or px_per_mm <= 0:
        px_per_mm = min(H, W) / A4_MM[0]
    ppm = float(px_per_mm)
    valid = None if page_mask is None else (page_mask > 0)
    small, bg, f = _background_lowres(gray, ppm)
    if valid is not None:
        vs = cv2.resize(valid.astype(np.uint8), (small.shape[1], small.shape[0]), interpolation=cv2.INTER_NEAREST)
        vs = cv2.erode(vs, cv2.getStructuringElement(cv2.MORPH_RECT, (5, 5)))
        if vs.sum() < 50:
            vs = None
    else:
        vs = None
    sel = (vs > 0) if vs is not None else np.ones(small.shape, bool)
    bgv = bg[sel].astype(np.float32)
    brightness = float(np.median(bgv)) if bgv.size else float(np.median(bg))
    p5, p95 = (np.percentile(bgv, 5), np.percentile(bgv, 95)) if bgv.size else (1.0, 1.0)
    shadow_ratio = float(p5 / max(p95, 1.0))
    norm_small = small.astype(np.float32) / np.maximum(bg.astype(np.float32), 1.0)

    # Rauschen (Papier, Rohwerte) aus hochaufgelöstem Ausschnitt: MAD des Laplace in hellen Bereichen
    tiles = _pick_tiles(norm_small, vs.astype(np.float32) if vs is not None else None, f, (H, W),
                        tile=int(max(96, min(320, 22 * ppm))))
    qs, inks, noises = [], [], []
    for (x0, y0, x1, y1) in tiles:
        t = gray[y0:y1, x0:x1].astype(np.float32)
        # lokaler Hintergrund (hochskaliert aus bg)
        sx0, sy0 = int(x0 * f), int(y0 * f)
        sx1, sy1 = max(sx0 + 1, int(np.ceil(x1 * f))), max(sy0 + 1, int(np.ceil(y1 * f)))
        b = cv2.resize(bg[sy0:sy1, sx0:sx1].astype(np.float32), (x1 - x0, y1 - y0), interpolation=cv2.INTER_LINEAR)
        n = t / np.maximum(b, 1.0)
        q = _sharpness_q(n)
        if q is not None:
            qs.append(q)
        inks.append(float(np.percentile(n, 2)))
        paper = n[n > 0.85]
        if paper.size > 200:
            noises.append(float(1.4826 * np.median(np.abs(paper - np.median(paper)))) * brightness)
    warnings: list[str] = []
    if qs:
        q_px = float(np.median(qs))
        q_mm = q_px / ppm
        sharpness = 1.0 / max(q_mm, 1e-6)
    else:
        sharpness = float("nan")
    ink_level = float(np.median(inks)) if inks else 1.0
    contrast = float(np.clip(1.0 - ink_level, 0.0, 1.0))
    noise = float(np.median(noises)) if noises else 2.0
    snr = (brightness * contrast) / max(noise, 0.5)

    clipped = float(np.mean(gray[valid] >= 253)) if valid is not None and valid.any() else float(np.mean(gray >= 253))

    if brightness < MIN_PAPER_BRIGHTNESS:
        warnings.append(W_DARK)
    elif tiles and snr < MIN_SNR:
        warnings.append(W_NOISY)
    if clipped > MAX_CLIPPED_FRAC and contrast < 0.4:
        warnings.append(W_BRIGHT)
    if qs and sharpness < MIN_SHARPNESS:
        warnings.append(W_BLUR)
    if tiles and contrast < MIN_CONTRAST:
        warnings.append(W_CONTRAST)
    if shadow_ratio < MIN_SHADOW_RATIO and brightness >= MIN_PAPER_BRIGHTNESS:
        warnings.append(W_SHADOW)
    res_ppm = native_px_per_mm if native_px_per_mm else ppm
    if check_resolution and res_ppm < MIN_PX_PER_MM:
        warnings.append(w_resolution(res_ppm))
    rep = QualityReport(sharpness=float(sharpness) if np.isfinite(sharpness) else 0.0,
                        brightness=brightness, contrast=contrast, px_per_mm=ppm, warnings=warnings)
    # Zusatzwerte für Diagnose (keine Felder von QualityReport)
    rep.__dict__["_diag"] = dict(shadow_ratio=shadow_ratio, noise=noise, snr=snr, clipped=clipped,
                                 n_tiles=len(tiles), q_px=(float(np.median(qs)) if qs else None))
    return rep


def assess_quality(img_bgr: np.ndarray, *, page_mask: np.ndarray | None = None,
                   px_per_mm: float | None = None) -> QualityReport:
    """Bewertet die Bildqualität. Ohne ``px_per_mm`` wird angenommen, dass die kurze
    Bildkante der A4-Breite entspricht (Scan/entzerrtes Blatt)."""
    return _assess(img_bgr, page_mask=page_mask, px_per_mm=px_per_mm)
