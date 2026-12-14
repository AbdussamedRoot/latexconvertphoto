"""Papieranalyse: kariert / liniert / blanko, Format, Rasterabstand, Randlinie, Lochrand.

Grundidee: Raster- und Linienpapier ist *periodisch* und besteht aus *dünnen,
hellen* Linien über die ganze Seite. Ein "Grat"-Filter (Pixel dunkler als die
Nachbarn im Abstand d senkrecht zur Linie) hebt dünne Linien hervor; die
Zeilen-/Spaltenprofile davon werden in Streifen per Autokorrelation auf eine
Periode untersucht. Kariert = beide Richtungen periodisch mit gleichem Abstand,
liniert = nur horizontal. Format über die Kästchen-/Linienzahl.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import cv2
import numpy as np

from ._common import A4_MM, A5_MM

#: Mindest-Periodizität (normierte Autokorrelation) für "Raster vorhanden".
PERIOD_MIN_STRENGTH = 0.18
#: Anteil der Streifen, in denen die Periode sichtbar sein muss (Linien gehen über die ganze Seite).
PERIOD_MIN_STRIP_FRAC = 0.5
#: Analyse-Auflösung (px/mm).
ANALYSIS_PX_PER_MM = 5.0


#: Rasterlinien laufen durch: Anteil der Länge, auf dem eine Linie sichtbar sein muss (Median über Linien).
MIN_LINE_COVERAGE = 0.45


@dataclass
class LineAnalysis:
    period: float | None = None        # px (in Analyse-Auflösung)
    strength: float = 0.0
    strip_frac: float = 0.0
    phase: float = 0.0
    coverage: float = 0.0              # Median-Durchgängigkeit der Linien
    positions: list = field(default_factory=list)   # gefundene Linienlagen (Analyse-px)


@dataclass
class PaperDetails:
    """Interne Zusatzinfos (nicht in ``PaperInfo``)."""

    margin_x: list = field(default_factory=list)        # x-Positionen (volle Auflösung) senkrechter Randlinien
    margin_red: bool = False
    holes: list = field(default_factory=list)           # (cx, cy, r) volle Auflösung
    perforation_x: float | None = None
    line_width_px: float = 2.0                          # Rasterlinienbreite (volle Auflösung)
    h_period: float | None = None                       # volle Auflösung
    v_period: float | None = None
    h_strength: float = 0.0
    v_strength: float = 0.0
    px_per_mm: float | None = None


def ridge(dark: np.ndarray, delta: int, horizontal: bool) -> np.ndarray:
    """Grat-Antwort für dünne Linien: dark - max(dark[y-d], dark[y+d]) (bzw. x für senkrechte Linien)."""
    n = 2 * delta + 1
    if horizontal:
        k = np.zeros((n, 1), np.uint8)
        k[0, 0] = k[-1, 0] = 1
    else:
        k = np.zeros((1, n), np.uint8)
        k[0, 0] = k[0, -1] = 1
    nb = cv2.dilate(dark, k, borderType=cv2.BORDER_REPLICATE)
    return cv2.subtract(dark, nb)


def ridge_multi(dark: np.ndarray, deltas, horizontal: bool) -> np.ndarray:
    out = None
    for d in deltas:
        r = ridge(dark, int(d), horizontal)
        out = r if out is None else cv2.max(out, r)
    return out


def _autocorr(p: np.ndarray) -> np.ndarray:
    p = p - p.mean()
    n = len(p)
    f = np.fft.rfft(p, 2 * n)
    ac = np.fft.irfft(f * np.conj(f))[:n]
    return ac / ac[0] if ac[0] > 1e-9 else np.zeros(n)


def _detrend(p: np.ndarray, win: int) -> np.ndarray:
    win = max(3, win | 1)
    k = np.ones(win, np.float64) / win
    pad = np.pad(p, win // 2, mode="reflect")
    return p - np.convolve(pad, k, mode="valid")[: len(p)]


def periodicity(R: np.ndarray, horizontal: bool, lag_min: float, lag_max: float, n_strips: int = 6) -> LineAnalysis:
    """Periodizität dünner Linien (horizontal: Zeilenprofil je senkrechtem Streifen)."""
    A = R if horizontal else R.T
    H, W = A.shape
    if H < 3 * lag_min or W < 20:
        return LineAnalysis()
    capped = np.minimum(A, 60).astype(np.float32)
    bounds = np.linspace(0, W, n_strips + 1).astype(int)
    lag_max = min(lag_max, H / 3.0)
    lo, hi = max(2, int(np.floor(lag_min))), int(np.ceil(lag_max))
    if hi <= lo + 1:
        return LineAnalysis()
    acs = []
    profiles = []
    for i in range(n_strips):
        p = capped[:, bounds[i]:bounds[i + 1]].mean(axis=1).astype(np.float64)
        p = _detrend(p, int(3 * lag_max))
        profiles.append(p)
        acs.append(_autocorr(p))
    acs = np.array(acs)
    mean_ac = acs.mean(axis=0)
    seg = mean_ac[lo:hi + 1]
    # lokale Maxima
    cand = [i for i in range(1, len(seg) - 1) if seg[i] >= seg[i - 1] and seg[i] >= seg[i + 1]]
    if not cand:
        return LineAnalysis()
    best = max(cand, key=lambda i: seg[i])
    P = lo + best
    strength = float(mean_ac[P])
    # nicht die doppelte Periode wählen
    half = P / 2.0
    if half >= lo:
        hi_ = int(round(half))
        win = mean_ac[max(lo, hi_ - 2): hi_ + 3]
        if win.size and win.max() >= 0.6 * strength:
            P = max(lo, hi_ - 2) + int(np.argmax(win))
            strength = float(mean_ac[P])
    # Verfeinern über Oberschwingung
    m = max(1, int((H / 3.0) // P))
    m = min(m, 8)
    Pm = m * P
    a, b = max(1, int(Pm - 0.15 * P)), min(len(mean_ac) - 2, int(Pm + 0.15 * P) + 1)
    if b > a:
        j = a + int(np.argmax(mean_ac[a:b]))
        y0, y1, y2 = mean_ac[j - 1], mean_ac[j], mean_ac[j + 1]
        den = y0 - 2 * y1 + y2
        off = 0.5 * (y0 - y2) / den if abs(den) > 1e-12 else 0.0
        P_ref = (j + float(np.clip(off, -1, 1))) / m
        if abs(P_ref - P) < 0.1 * P:
            Pf = P_ref
        else:
            Pf = float(P)
    else:
        Pf = float(P)
    Pi = int(round(Pf))
    strip_ok = float(np.mean([ac[Pi] > 0.5 * PERIOD_MIN_STRENGTH if Pi < len(ac) else False for ac in acs]))
    # Phase (Kreismittel über das Gesamtprofil)
    prof = np.sum(profiles, axis=0)
    y = np.arange(len(prof))
    z = np.sum(np.clip(prof, 0, None) * np.exp(-2j * np.pi * y / Pf))
    phase = float(((-np.angle(z)) % (2 * np.pi)) / (2 * np.pi) * Pf) if abs(z) > 0 else 0.0
    # Durchgängigkeit: an jeder erwarteten Linienlage die beste Zeile (+-15 % P) suchen
    on = (A > 8)
    row_mean = capped.mean(axis=1)
    covs, pos = [], []
    yk = phase
    while yk < H:
        a0, b0 = max(0, int(yk - 0.15 * Pf)), min(H, int(yk + 0.15 * Pf) + 1)
        if b0 - a0 >= 1:
            j = a0 + int(np.argmax(row_mean[a0:b0]))
            band = on[max(0, j - 1): j + 2]
            covs.append(float(band.max(axis=0).mean()))
            pos.append(j)
        yk += Pf
    coverage = float(np.median(covs)) if covs else 0.0
    return LineAnalysis(period=Pf, strength=strength, strip_frac=strip_ok, phase=phase,
                        coverage=coverage, positions=pos)


def _has_lines(la: LineAnalysis) -> bool:
    return (la.period is not None and la.strength >= PERIOD_MIN_STRENGTH
            and la.strip_frac >= PERIOD_MIN_STRIP_FRAC and la.coverage >= MIN_LINE_COVERAGE)


def line_structure(norm_gray: np.ndarray, page_w_px: int, px_per_mm_guess: float):
    """Analyse in reduzierter Auflösung. Rückgabe (h, v, faktor) mit Perioden in Analyse-px."""
    f = min(1.0, ANALYSIS_PX_PER_MM / max(px_per_mm_guess, 1e-3))
    small = cv2.resize(norm_gray, None, fx=f, fy=f, interpolation=cv2.INTER_AREA) if f < 1 else norm_gray
    dark = cv2.subtract(np.full_like(small, 255), small)
    ppm = px_per_mm_guess * f
    deltas = sorted({max(1, int(round(0.2 * ppm))), max(2, int(round(0.4 * ppm)))})
    Rh = ridge_multi(dark, deltas, True)
    Rv = ridge_multi(dark, deltas, False)
    # Periodensuche: 3.5 .. 13 mm (A4-Annahme; A5 erscheint größer -> großzügig)
    lag_min, lag_max = 3.3 * ppm, 13.5 * ppm * 1.45
    h = periodicity(Rh, True, lag_min, lag_max)
    v = periodicity(Rv, False, lag_min, lag_max)
    return h, v, f, Rh, Rv


def classify_paper(h: LineAnalysis, v: LineAnalysis, page_w: float, page_h: float, f: float,
                   full_page: bool) -> tuple[str, str, float | None, float | None]:
    """-> (kind, fmt, spacing_px_voll, px_per_mm). page_w/page_h in voller Auflösung."""
    hp = h.period / f if h.period else None
    vp = v.period / f if v.period else None
    has_h, has_v = _has_lines(h), _has_lines(v)
    kind, fmt, spacing, ppm = "blanko", "unbekannt", None, None
    if has_h and has_v and abs(hp - vp) / max(hp, vp) < 0.15:
        kind = "kariert"
        spacing = 0.5 * (hp + vp)
        ppm = spacing / 5.0
        if full_page:
            n = page_w / spacing
            if 35.0 <= n <= 50.0:
                fmt = "A4"
            elif 24.0 <= n < 35.0:
                fmt = "A5"
        else:
            n = page_w / spacing
            if abs(n - 42.0) / 42.0 < 0.08:
                fmt = "A4"
            elif abs(n - 29.6) / 29.6 < 0.08:
                fmt = "A5"
    elif has_h and (not has_v or (vp and abs(hp - vp) / max(hp, vp) >= 0.15)):
        kind = "liniert"
        spacing = hp
        if full_page:
            n_lines = page_h / spacing
            fmt = "A4" if n_lines >= 30.5 else "A5"
            ppm = page_w / (A4_MM[0] if fmt == "A4" else A5_MM[0])
        else:
            ppm = spacing / 8.5
    elif has_v and not has_h:
        # senkrechte Linien ohne waagrechte: liniert, aber gedreht (sollte die Orientierung erkannt haben)
        kind = "liniert"
        spacing = vp
        ppm = spacing / 8.5
    if ppm is None:
        ppm = page_w / A4_MM[0]
    return kind, fmt, spacing, ppm


# ----------------------------------------------------------------------------- Randlinie

def find_margin_lines(norm_bgr_small: np.ndarray, f: float, ppm_full: float, rv_small: np.ndarray | None,
                      kind: str) -> tuple[list, bool]:
    """Senkrechte Randlinien (rot; bei liniertem Papier auch andersfarbig). x in voller Auflösung."""
    h, w = norm_bgr_small.shape[:2]
    d = cv2.subtract(np.full_like(norm_bgr_small, 255), norm_bgr_small).astype(np.int16)
    redness = np.clip((d[..., 0] + d[..., 1]) // 2 - d[..., 2], 0, 255).astype(np.uint8)
    red_on = redness > 25
    out, red = [], False
    ppm_s = ppm_full * f
    # Spaltenanteil roter Pixel in einem kleinen Fenster (Linie kann um 1-2 px wandern)
    col = red_on.mean(axis=0)
    col = np.convolve(col, np.ones(3), mode="same")
    cand = np.where(col > 0.45)[0]
    xs = _group_peaks(cand, col, max(2, int(1.5 * ppm_s)))
    for x in xs:
        if 0.02 * w < x < 0.98 * w:
            out.append(x / f)
            red = True
    if kind == "liniert" and rv_small is not None and not out:
        on = rv_small > 12
        col = on.mean(axis=0)
        col = np.convolve(col, np.ones(3), mode="same")
        cand = np.where(col > 0.55)[0]
        for x in _group_peaks(cand, col, max(2, int(1.5 * ppm_s))):
            if 0.04 * w < x < 0.96 * w:
                out.append(x / f)
    return out, red


def _group_peaks(cand: np.ndarray, score: np.ndarray, gap: int) -> list:
    if len(cand) == 0:
        return []
    groups, cur = [], [cand[0]]
    for c in cand[1:]:
        if c - cur[-1] <= gap:
            cur.append(c)
        else:
            groups.append(cur)
            cur = [c]
    groups.append(cur)
    return [float(g[int(np.argmax(score[g]))]) for g in groups]


# ----------------------------------------------------------------------------- Lochrand

def find_punch_holes(raw_bgr: np.ndarray, px_per_mm: float, sides=("left", "right")) -> dict:
    """Sucht Lochungen (Kreise ~5-6.5 mm, 5-20 mm vom Rand, Abstand 80 mm) an den Seiten.

    ``raw_bgr``: nicht normiertes Bild (Löcher zeigen den Untergrund). Rückgabe
    {seite: [(cx, cy, r), ...]} in den Koordinaten von ``raw_bgr``.
    """
    h, w = raw_bgr.shape[:2]
    res = {}
    lab = cv2.cvtColor(raw_bgr, cv2.COLOR_BGR2Lab).astype(np.float32)
    strip_mm = 26.0
    for side in sides:
        sw = int(min(w * 0.3, strip_mm * px_per_mm)) if side in ("left", "right") else int(min(h * 0.3, strip_mm * px_per_mm))
        if side == "left":
            roi = lab[:, :sw]
        elif side == "right":
            roi = lab[:, w - sw:]
        elif side == "top":
            roi = lab[:sw, :]
        else:
            roi = lab[h - sw:, :]
        if roi.size == 0:
            continue
        med = np.median(roi.reshape(-1, 3), axis=0)
        diff = np.sqrt(((roi - med) ** 2).sum(axis=2))
        m = (diff > 28).astype(np.uint8)
        m = cv2.morphologyEx(m, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3)))
        n, labl, st, cen = cv2.connectedComponentsWithStats(m, connectivity=8)
        holes = []
        for i in range(1, n):
            bw, bh, area = st[i, cv2.CC_STAT_WIDTH], st[i, cv2.CC_STAT_HEIGHT], st[i, cv2.CC_STAT_AREA]
            dmm = 0.5 * (bw + bh) / px_per_mm
            if not (4.0 <= dmm <= 8.0):
                continue
            if not (0.75 < bw / max(1, bh) < 1.33):
                continue
            fill = area / float(bw * bh)
            if not (0.6 < fill < 0.92):
                continue
            cx, cy = cen[i]
            if side == "right":
                cx += w - sw
            elif side == "bottom":
                cy += h - sw
            # Abstand zum Rand: 4..20 mm
            edge_d = {"left": cx, "right": w - cx, "top": cy, "bottom": h - cy}[side] / px_per_mm
            if not (4.0 <= edge_d <= 20.0):
                continue
            holes.append((float(cx), float(cy), float(0.25 * (bw + bh))))
        holes = _consistent_holes(holes, px_per_mm, vertical=side in ("left", "right"))
        if holes:
            res[side] = holes
    return res


def _consistent_holes(holes, ppm, vertical=True):
    """Mindestens 2 Löcher auf einer Linie mit Abständen ~ Vielfache von 80 mm (oder 2-fach-Lochung 80 mm)."""
    if len(holes) < 2:
        return []
    a = 0 if vertical else 1   # Koordinate quer zur Lochreihe
    b = 1 - a
    holes = sorted(holes, key=lambda t: t[b])
    best = []
    for i in range(len(holes)):
        grp = [holes[i]]
        for j in range(len(holes)):
            if j == i:
                continue
            if abs(holes[j][a] - holes[i][a]) > 3.0 * ppm:
                continue
            dist = abs(holes[j][b] - holes[i][b]) / ppm
            k = round(dist / 80.0)
            if k >= 1 and abs(dist - 80.0 * k) < 6.0 * k:
                grp.append(holes[j])
        if len(grp) > len(best):
            best = grp
    return sorted(best, key=lambda t: t[b]) if len(best) >= 2 else []


def find_perforation(rv_small: np.ndarray, f: float, ppm_full: float, side: str = "left") -> float | None:
    """Perforation: senkrechte, gestrichelte Linie 5..28 mm vom Rand. x in voller Auflösung."""
    h, w = rv_small.shape
    ppm = ppm_full * f
    x0, x1 = int(5 * ppm), int(min(28 * ppm, 0.3 * w))
    if x1 <= x0 + 2:
        return None
    on = rv_small > 10
    if side == "left":
        col = on[:, x0:x1].mean(axis=0)
    else:
        col = on[:, w - x1:w - x0].mean(axis=0)[::-1]
    col = np.convolve(col, np.ones(3), mode="same")
    j = int(np.argmax(col))
    if 0.15 <= col[j] <= 0.97 and col[j] > 3.0 * (np.median(col) + 0.01):
        x = x0 + j
        return (x if side == "left" else w - x) / f
    return None
