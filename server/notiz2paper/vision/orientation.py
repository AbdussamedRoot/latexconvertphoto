"""Orientierung (Hoch-/Querformat, 180°) und Rest-Schräglage auf einer kleinen Vorschau.

* Schräglage: Projektionsprofil-Schärfe (Summe der quadrierten Histogrammwerte)
  über Winkel; bevorzugt an dünnen Rasterlinien (sehr genau), sonst an Tinte.
* Textrichtung: dieselbe Profilschärfe für ~0° gegen ~90° auf der Tinte ohne
  lange Linien.
* 180°: schwierig. Hinweise: Lochrand rechts (stark), Oberlängen-Überschuss
  deutscher Schrift (Großbuchstaben, b d f h k l t) gegenüber Unterlängen
  (g j p q y), linksbündige Zeilenanfänge. Gedreht wird nur bei deutlicher
  Evidenz – sonst bleibt die Kamera-Orientierung (häufigster Fall: richtig).
"""
from __future__ import annotations

import math

import cv2
import numpy as np

#: Mindestdifferenz der Leeranteile (quer minus längs), ab der die Textrichtung eindeutig ist.
TEXT_DIR_MARGIN = 0.12
#: Evidenzschwelle für 180°-Drehung (negativ = steht auf dem Kopf).
FLIP_EVIDENCE = -0.20


def thin_line_map(norm_small: np.ndarray, ppm: float) -> np.ndarray:
    """Binärkarte dünner dunkler Strukturen (Raster + Tinte) für die Schräglage."""
    dark = cv2.subtract(np.full_like(norm_small, 255), norm_small)
    k = max(3, int(round(1.2 * ppm)) | 1)
    bh = cv2.morphologyEx(dark, cv2.MORPH_TOPHAT, cv2.getStructuringElement(cv2.MORPH_RECT, (k, k)))
    return _zero_border((bh > 10).astype(np.uint8), ppm)


def _zero_border(m: np.ndarray, ppm: float, mm: float = 3.0) -> np.ndarray:
    """Randstreifen ausblenden (Reste der Blattkante / des Tisches)."""
    b = max(2, int(round(mm * ppm)))
    m[:b] = 0
    m[-b:] = 0
    m[:, :b] = 0
    m[:, -b:] = 0
    return m


def ink_map(norm_small: np.ndarray, ppm: float, *, thr: int = 60, allow_low: bool = True) -> np.ndarray:
    """Binärkarte der Tinte ohne lange gerade Linien (Raster, Randlinie, Unterstreichungen)."""
    dark = cv2.subtract(np.full_like(norm_small, 255), norm_small)
    m = _zero_border((dark > thr).astype(np.uint8), ppm)
    if allow_low and m.mean() < 0.004:      # blasse Schrift (Bleistift) auf Blanko: Schwelle senken
        m = _zero_border((dark > max(25, thr // 2)).astype(np.uint8), ppm)
    L = max(9, int(round(9.0 * ppm)))
    lh = cv2.morphologyEx(m, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (L, 1)))
    lv = cv2.morphologyEx(m, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (1, L)))
    lines = cv2.dilate(cv2.max(lh, lv), cv2.getStructuringElement(cv2.MORPH_RECT, (3, 3)))
    m[lines > 0] = 0
    # sehr große Flecken (Löcher, Schatten am Rand) und lange dünne (auch leicht schräge) Linien entfernen
    n, lab, st, _ = cv2.connectedComponentsWithStats(m, connectivity=8)
    if n > 1:
        area = st[:, cv2.CC_STAT_AREA].astype(np.float64)
        bw = st[:, cv2.CC_STAT_WIDTH].astype(np.float64)
        bh = st[:, cv2.CC_STAT_HEIGHT].astype(np.float64)
        length = np.maximum(bw, bh)
        big = ((area > (8 * ppm) ** 2) & (area > 0.25 * bw * bh)) | ((area > (2.5 * ppm) ** 2) & (area > 0.5 * bw * bh))
        big |= area < max(3.0, 0.3 * ppm * ppm)          # Perforation, Staub
        thin_long = (length >= 10.0 * ppm) & (area / np.maximum(length, 1) <= 0.9 * ppm)
        drop = big | thin_long
        drop[0] = False
        if drop.any():
            m[drop[lab]] = 0
    return m


def _points(mask: np.ndarray, max_pts: int = 60000, rng_seed: int = 0):
    ys, xs = np.nonzero(mask)
    if len(xs) > max_pts:
        idx = np.random.default_rng(rng_seed).choice(len(xs), max_pts, replace=False)
        xs, ys = xs[idx], ys[idx]
    return xs.astype(np.float64), ys.astype(np.float64)


def _sharpness(xs, ys, angles_deg, bin_px: float) -> np.ndarray:
    out = np.empty(len(angles_deg))
    for i, a in enumerate(np.radians(angles_deg)):
        t = ys * math.cos(a) - xs * math.sin(a)
        idx = ((t - t.min()) / bin_px).astype(np.int64)
        c = np.bincount(idx).astype(np.float64)
        out[i] = float(np.dot(c, c))
    return out


def best_angle(mask: np.ndarray, center_deg: float = 0.0, span_deg: float = 10.0, bin_px: float = 1.0):
    """Winkel (Grad, Steigung der Linien: positiv = nach rechts abfallend) mit maximaler Profilschärfe.

    Rückgabe (winkel, schärfe_max, schärfe_median).
    """
    xs, ys = _points(mask)
    if len(xs) < 200:
        return center_deg, 0.0, 0.0
    coarse = np.arange(center_deg - span_deg, center_deg + span_deg + 1e-9, 0.5)
    sc = _sharpness(xs, ys, coarse, bin_px)
    a0 = float(coarse[int(np.argmax(sc))])
    fine = np.arange(a0 - 0.5, a0 + 0.5 + 1e-9, 0.05)
    sf = _sharpness(xs, ys, fine, bin_px)
    j = int(np.argmax(sf))
    a1 = float(fine[j])
    if 0 < j < len(fine) - 1:
        y0, y1, y2 = sf[j - 1], sf[j], sf[j + 1]
        den = y0 - 2 * y1 + y2
        if abs(den) > 1e-12:
            a1 += 0.05 * float(np.clip(0.5 * (y0 - y2) / den, -1, 1))
    return a1, float(sf.max()), float(np.median(sc))


def estimate_skew(thin_map: np.ndarray, ink: np.ndarray, has_grid: bool, max_deg: float = 10.0) -> tuple[float, float]:
    """Rest-Schräglage in Grad (OpenCV-Konvention für die Korrekturdrehung) und Güte 0..1."""
    src = thin_map if has_grid else ink
    if int(src.sum()) < 200:
        src = thin_map
    a, smax, smed = best_angle(src, 0.0, max_deg, 1.0)
    if smax <= 0:
        return 0.0, 0.0
    conf = float(np.clip((smax / max(smed, 1e-9) - 1.0) / 1.5, 0.0, 1.0))
    return a, conf


def _empty_fraction(xs, ys, angle_deg: float, bin_px: float) -> float:
    """Anteil (fast) leerer Bins des Projektionsprofils innerhalb des belegten Bereichs."""
    a = math.radians(angle_deg)
    t = ys * math.cos(a) - xs * math.sin(a)
    lo, hi = np.percentile(t, 1), np.percentile(t, 99)
    t = t[(t >= lo) & (t <= hi)]
    if t.size < 50:
        return 0.0
    c = np.bincount(((t - lo) / bin_px).astype(np.int64)).astype(np.float64)
    if c.size < 4:
        return 0.0
    c = np.convolve(c, np.ones(3) / 3.0, mode="same")
    return float(np.mean(c <= 0.03 * c.max()))


def text_direction(ink: np.ndarray) -> tuple[str | None, float]:
    """'h' (Zeilen waagrecht), 'v' (senkrecht) oder None bei Unklarheit.

    Kriterium: Zeilenzwischenräume erzeugen leere Bereiche im Profil *quer* zur
    Schreibrichtung; entlang der Schreibrichtung gibt es nur kurze Wortlücken.
    Rückgabe zusätzlich die Differenz der Leeranteile (h - v).
    """
    if int(ink.sum()) < 300:
        return None, 0.0
    ah, _, _ = best_angle(ink, 0.0, 12.0, 2.0)
    av, _, _ = best_angle(ink, 90.0, 12.0, 2.0)
    xs, ys = _points(ink)
    eh = _empty_fraction(xs, ys, ah, 2.0)
    ev = _empty_fraction(xs, ys, av, 2.0)
    d = eh - ev
    if d >= TEXT_DIR_MARGIN:
        return "h", d
    if d <= -TEXT_DIR_MARGIN:
        return "v", d
    return None, d


def _line_bands(profile: np.ndarray, char_h: float):
    """Zeilenbänder aus dem Zeilenprofil: Maxima mit Mindestabstand, Grenzen an den Minima."""
    sig = max(1.0, 0.35 * char_h)
    n = len(profile)
    x = np.arange(-int(3 * sig), int(3 * sig) + 1)
    g = np.exp(-0.5 * (x / sig) ** 2)
    sm = np.convolve(profile, g / g.sum(), mode="same")
    peaks = []
    for i in range(1, n - 1):
        if sm[i] > sm[i - 1] and sm[i] >= sm[i + 1] and sm[i] > 0.15 * sm.max():
            if peaks and i - peaks[-1] < 1.1 * char_h:
                if sm[i] > sm[peaks[-1]]:
                    peaks[-1] = i
                continue
            peaks.append(i)
    bands = []
    for k, p in enumerate(peaks):
        lo = peaks[k - 1] if k > 0 else max(0, p - int(2 * char_h))
        hi = peaks[k + 1] if k + 1 < len(peaks) else min(n - 1, p + int(2 * char_h))
        a = lo + int(np.argmin(sm[lo:p + 1])) if p > lo else lo
        b = p + int(np.argmin(sm[p:hi + 1])) if hi > p else hi
        bands.append((a, p, b))
    return bands


def upside_down_evidence(ink: np.ndarray) -> tuple[float, int]:
    """Evidenz > 0: aufrecht, < 0: steht auf dem Kopf. Zweiter Wert: Anzahl Zeilen."""
    n, lab, st, _ = cv2.connectedComponentsWithStats(ink, connectivity=8)
    if n < 15:
        return 0.0, 0
    hs = st[1:, cv2.CC_STAT_HEIGHT]
    areas = st[1:, cv2.CC_STAT_AREA]
    hs = hs[areas >= 4]
    if hs.size < 10:
        return 0.0, 0
    char_h = float(np.median(hs))
    prof = ink.sum(axis=1).astype(np.float64)
    bands = _line_bands(prof, char_h)
    if len(bands) < 3:
        return 0.0, len(bands)
    asyms, weights, starts, ends = [], [], [], []
    W = ink.shape[1]
    for a, p, b in bands:
        seg = prof[a:b + 1]
        if seg.sum() < 20:
            continue
        pk = p - a
        thr = 0.45 * seg[pk]
        top = pk
        while top > 0 and seg[top - 1] >= thr:
            top -= 1
        bot = pk
        while bot < len(seg) - 1 and seg[bot + 1] >= thr:
            bot += 1
        above = seg[:top].sum()
        below = seg[bot + 1:].sum()
        if above + below > 0:
            asyms.append((above - below) / (above + below))
            weights.append(seg.sum())
        cols = np.nonzero(ink[a:b + 1].any(axis=0))[0]
        if len(cols) > 3:
            starts.append(cols[0])
            ends.append(cols[-1])
    if not asyms:
        return 0.0, len(bands)
    asym = float(np.average(asyms, weights=weights))
    align = 0.0
    if len(starts) >= 3:
        align = (float(np.std(ends)) - float(np.std(starts))) / float(W)
    return asym + 3.0 * align, len(bands)
