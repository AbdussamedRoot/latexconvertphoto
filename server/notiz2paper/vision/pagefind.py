"""Blatt im Foto finden: größtes helles, papierartiges Viereck.

Arbeitet auf einer verkleinerten Kopie (lange Kante ``DETECT_LONG``). Kandidaten
kommen aus mehreren Quellen (Schwellen auf einem "Papier-Score" = hell und
unbunt, sowie Kantenbild) und werden einheitlich bewertet: Kontrast entlang der
vier Seiten (innen hell / außen dunkler oder bunter), Füllgrad mit Papier,
plausible Winkel. Seiten, die auf dem Bildrand liegen, zählen als "abgeschnitten".
"""
from __future__ import annotations

import itertools
import math
from dataclasses import dataclass

import cv2
import numpy as np

from ._common import polygon_area, resize_long

DETECT_LONG = 800

#: Mindestkontrast (Papier-Score-Einheiten ~ L*2.55) einer echten Blattkante.
MIN_SIDE_CONTRAST = 7.0
#: Blatt muss mindestens diesen Bildanteil haben.
MIN_AREA_FRAC = 0.08
#: Ab diesem Bildanteil (oder >=3 Seiten auf dem Rand) gilt das Bild als "Scan".
SCAN_AREA_FRAC = 0.90


@dataclass
class PageDetection:
    quad: np.ndarray          # 4x2 float64 im Originalbild, Reihenfolge TL, TR, BR, BL (zyklisch, im Uhrzeigersinn)
    score: float
    cut_off: bool             # mindestens eine Seite liegt auf dem Bildrand
    scan_like: bool           # Blatt füllt das Bild (kein Warp nötig)
    area_frac: float
    border_sides: tuple       # je Seite (top, right, bottom, left): liegt auf dem Bildrand


def paper_score(small_bgr: np.ndarray) -> np.ndarray:
    """Papier-Score: hell und unbunt -> hoch. float32."""
    lab = cv2.cvtColor(small_bgr, cv2.COLOR_BGR2Lab).astype(np.float32)
    L = lab[..., 0]
    a = lab[..., 1] - 128.0
    b = lab[..., 2] - 128.0
    C = np.sqrt(a * a + b * b)
    return L - 2.0 * C


def _order_cyclic(q: np.ndarray) -> np.ndarray:
    """Sortiert 4 Punkte im Uhrzeigersinn (Bildkoordinaten), beginnend oben links."""
    q = np.asarray(q, np.float64).reshape(4, 2)
    c = q.mean(axis=0)
    ang = np.arctan2(q[:, 1] - c[1], q[:, 0] - c[0])
    q = q[np.argsort(ang)]          # aufsteigender Winkel = im Uhrzeigersinn (y nach unten)
    start = int(np.argmin(q[:, 0] + q[:, 1]))
    return np.roll(q, -start, axis=0)


def _max_area_quad(hull_pts: np.ndarray) -> np.ndarray | None:
    pts = hull_pts.reshape(-1, 2).astype(np.float64)
    if len(pts) < 4:
        return None
    if len(pts) > 14:
        peri = cv2.arcLength(pts.astype(np.float32).reshape(-1, 1, 2), True)
        for eps in (0.005, 0.01, 0.015, 0.02, 0.03, 0.04):
            ap = cv2.approxPolyDP(pts.astype(np.float32).reshape(-1, 1, 2), eps * peri, True).reshape(-1, 2)
            if len(ap) <= 14:
                pts = ap.astype(np.float64)
                break
        else:
            pts = ap.astype(np.float64)
        if len(pts) < 4:
            return None
    best, best_a = None, -1.0
    for idx in itertools.combinations(range(len(pts)), 4):
        a = polygon_area(pts[list(idx)])
        if a > best_a:
            best_a, best = a, pts[list(idx)]
    return best


def _line_from_points(p: np.ndarray):
    if len(p) < 2:
        return None
    vx, vy, x0, y0 = cv2.fitLine(p.astype(np.float32).reshape(-1, 1, 2), cv2.DIST_HUBER, 0, 0.01, 0.01).ravel()
    return np.array([x0, y0], np.float64), np.array([vx, vy], np.float64)


def _intersect(l1, l2):
    (p, r), (q, s) = l1, l2
    den = r[0] * s[1] - r[1] * s[0]
    if abs(den) < 1e-9:
        return None
    t = ((q[0] - p[0]) * s[1] - (q[1] - p[1]) * s[0]) / den
    return p + t * r


def _refine_quad(quad: np.ndarray, contour: np.ndarray) -> np.ndarray:
    """Verfeinert die Ecken durch Geradenanpassung an die Konturpunkte nahe jeder Seite."""
    pts = contour.reshape(-1, 2).astype(np.float64)
    q = _order_cyclic(quad)
    lines = []
    diag = float(np.linalg.norm(q[2] - q[0]))
    for i in range(4):
        a, b = q[i], q[(i + 1) % 4]
        d = b - a
        L = float(np.linalg.norm(d))
        if L < 1:
            return q
        u = d / L
        n = np.array([-u[1], u[0]])
        rel = pts - a
        t = rel @ u
        dist = np.abs(rel @ n)
        sel = (t > 0.12 * L) & (t < 0.88 * L) & (dist < max(2.0, 0.012 * diag))
        p = pts[sel]
        if len(p) < 8:
            lines.append((a, u))
            continue
        ln = _line_from_points(p)
        lines.append(ln if ln is not None else (a, u))
    out = []
    for i in range(4):
        x = _intersect(lines[(i - 1) % 4], lines[i])
        if x is None:
            return q
        out.append(x)
    out = np.array(out)
    if np.max(np.linalg.norm(out - q, axis=1)) > 0.06 * diag:
        return q
    return out


def _quad_from_mask(mask: np.ndarray) -> np.ndarray | None:
    cnts, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    if not cnts:
        return None
    c = max(cnts, key=cv2.contourArea)
    if cv2.contourArea(c) < 100:
        return None
    hull = cv2.convexHull(c)
    q = _max_area_quad(hull)
    if q is None:
        return None
    return _refine_quad(q, c)


def _interior_angles_ok(q: np.ndarray, lo=40.0, hi=140.0) -> bool:
    for i in range(4):
        a, b, c = q[(i - 1) % 4], q[i], q[(i + 1) % 4]
        v1, v2 = a - b, c - b
        cosang = float(np.dot(v1, v2) / (np.linalg.norm(v1) * np.linalg.norm(v2) + 1e-9))
        ang = math.degrees(math.acos(max(-1.0, min(1.0, cosang))))
        if not (lo <= ang <= hi):
            return False
    return True


def _is_convex(q: np.ndarray) -> bool:
    return bool(cv2.isContourConvex(q.astype(np.float32).reshape(-1, 1, 2)))


def _side_on_border(a, b, w, h, tol) -> bool:
    for coord, lim in ((0, 0), (0, w - 1), (1, 0), (1, h - 1)):
        if abs(a[coord] - lim) <= tol and abs(b[coord] - lim) <= tol:
            return True
    # Seite teilweise außerhalb / nahe am Rand (Mittelpunkt und ein Ende)
    m = (a + b) / 2
    for coord, lim in ((0, 0), (0, w - 1), (1, 0), (1, h - 1)):
        if abs(m[coord] - lim) <= tol and (abs(a[coord] - lim) <= 3 * tol or abs(b[coord] - lim) <= 3 * tol):
            return True
    return False


def _score_quad(q: np.ndarray, score_map: np.ndarray, paper_mask: np.ndarray):
    h, w = score_map.shape
    q = _order_cyclic(q)
    area = polygon_area(q)
    area_frac = area / float(w * h)
    if area_frac < MIN_AREA_FRAC or not _is_convex(q) or not _interior_angles_ok(q):
        return None
    tol = max(2.0, 0.006 * max(w, h))
    off = max(3.0, 0.009 * max(w, h))
    border = []
    contrasts = []
    for i in range(4):
        a, b = q[i], q[(i + 1) % 4]
        on_b = _side_on_border(a, b, w, h, tol)
        border.append(on_b)
        if on_b:
            continue
        d = b - a
        L = float(np.linalg.norm(d))
        u = d / L
        n_out = np.array([u[1], -u[0]])    # im Uhrzeigersinn: links der Laufrichtung = außen
        ts = np.linspace(0.12, 0.88, 32)
        p = a[None, :] + ts[:, None] * d[None, :]
        pin = p - off * n_out
        pout = p + off * n_out
        ok = (pout[:, 0] >= 0) & (pout[:, 0] < w) & (pout[:, 1] >= 0) & (pout[:, 1] < h)
        if ok.sum() < 8:
            border[-1] = True
            continue
        vin = score_map[np.clip(pin[ok, 1].astype(int), 0, h - 1), np.clip(pin[ok, 0].astype(int), 0, w - 1)]
        vout = score_map[pout[ok, 1].astype(int), pout[ok, 0].astype(int)]
        diff = vin - vout
        # robust: 30%-Quantil statt Median, damit Kante überall Kontrast haben muss
        contrasts.append(float(np.percentile(diff, 30)))
    n_border = sum(border)
    poly = np.zeros((h, w), np.uint8)
    cv2.fillConvexPoly(poly, np.round(q).astype(np.int32), 1)
    inside = poly > 0
    fill = float(paper_mask[inside].mean()) if inside.any() else 0.0
    if n_border >= 3:
        return dict(quad=q, score=fill, contrast=0.0, border=tuple(border), area_frac=area_frac, fill=fill)
    if not contrasts or min(contrasts) < MIN_SIDE_CONTRAST or fill < 0.55:
        return None
    score = float(np.mean(contrasts)) * (0.4 + 0.6 * fill) * (area_frac ** 0.3) * (1.0 - 0.15 * n_border)
    return dict(quad=q, score=score, contrast=min(contrasts), border=tuple(border), area_frac=area_frac, fill=fill)


def _fill_holes(mask: np.ndarray) -> np.ndarray:
    cnts, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    out = np.zeros_like(mask)
    cv2.drawContours(out, cnts, -1, 1, thickness=-1)
    return out


def find_page(img_bgr: np.ndarray) -> PageDetection | None:
    """Sucht das Blatt. ``None``, wenn nichts Plausibles gefunden wurde."""
    small, f = resize_long(img_bgr, DETECT_LONG)
    h, w = small.shape[:2]
    s = paper_score(small)
    s = cv2.medianBlur(np.clip(s, 0, 255).astype(np.uint8), 5)
    k = max(5, int(round(0.015 * max(h, w))) | 1)
    s_closed = cv2.morphologyEx(s, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k, k)))
    score_map = s_closed.astype(np.float32)

    otsu, _ = cv2.threshold(s_closed, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    paper_mask = (s_closed >= otsu).astype(np.float32)

    candidates = []
    kopen = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k, k))
    for thr in (otsu, otsu - 20, otsu + 20, otsu - 40):
        if thr <= 5 or thr >= 250:
            continue
        m = (s_closed >= thr).astype(np.uint8)
        m = cv2.morphologyEx(m, cv2.MORPH_OPEN, kopen)
        n, lab, st, _ = cv2.connectedComponentsWithStats(m, connectivity=4)
        order = np.argsort(-st[1:, cv2.CC_STAT_AREA]) + 1
        for ci in order[:3]:
            if st[ci, cv2.CC_STAT_AREA] < MIN_AREA_FRAC * w * h:
                break
            comp = _fill_holes((lab == ci).astype(np.uint8))
            q = _quad_from_mask(comp)
            if q is not None:
                candidates.append(q)

    # Kanten-basierte Kandidaten (Blatt auf hellem Untergrund)
    blur = cv2.GaussianBlur(s_closed, (5, 5), 0)
    edges = cv2.Canny(blur, 15, 45)
    edges = cv2.dilate(edges, cv2.getStructuringElement(cv2.MORPH_RECT, (3, 3)))
    regions = (edges == 0).astype(np.uint8)
    n, lab, st, _ = cv2.connectedComponentsWithStats(regions, connectivity=4)
    order = np.argsort(-st[1:, cv2.CC_STAT_AREA]) + 1
    for ci in order[:4]:
        if st[ci, cv2.CC_STAT_AREA] < MIN_AREA_FRAC * w * h:
            break
        comp = _fill_holes((lab == ci).astype(np.uint8))
        comp = cv2.dilate(comp, cv2.getStructuringElement(cv2.MORPH_RECT, (3, 3)))
        q = _quad_from_mask(comp)
        if q is not None:
            candidates.append(q)

    scored = [r for r in (_score_quad(q, score_map, paper_mask) for q in candidates) if r is not None]
    if not scored:
        # Scan-Erkennung: fast alles papierartig
        if paper_mask.mean() > 0.85:
            full = np.array([[0, 0], [w - 1, 0], [w - 1, h - 1], [0, h - 1]], np.float64) / f
            return PageDetection(quad=full, score=0.0, cut_off=False, scan_like=True, area_frac=1.0,
                                 border_sides=(True, True, True, True))
        return None
    proper = [r for r in scored if sum(r["border"]) < 3]
    if proper:
        best = max(proper, key=lambda r: r["score"])
    else:
        best = max(scored, key=lambda r: r["area_frac"])
    n_border = sum(best["border"])
    scan_like = n_border >= 3 or (best["area_frac"] > SCAN_AREA_FRAC and n_border >= 2)
    quad = best["quad"] / f
    if not scan_like:
        quad = _refine_edges(img_bgr, quad, best["border"])
    return PageDetection(quad=quad, score=float(best["score"]), cut_off=bool(n_border > 0 and not scan_like),
                         scan_like=bool(scan_like), area_frac=float(best["area_frac"]),
                         border_sides=tuple(bool(b) for b in best["border"]))


REFINE_LONG = 2000


def _refine_edges(img_bgr: np.ndarray, quad: np.ndarray, border) -> np.ndarray:
    """Subpixel-Verfeinerung: entlang der Normalen jeder Seite die stärkste Papier->Hintergrund-Flanke suchen."""
    img, f = resize_long(img_bgr, REFINE_LONG)
    h, w = img.shape[:2]
    s = cv2.GaussianBlur(paper_score(img), (0, 0), 1.2)
    q = _order_cyclic(np.asarray(quad, np.float64) * f)
    R = max(6.0, 0.012 * max(h, w))
    taus = np.arange(-R, R + 0.5, 0.5, dtype=np.float32)
    lines = []
    for i in range(4):
        a, b = q[i], q[(i + 1) % 4]
        d = b - a
        L = float(np.linalg.norm(d))
        u = d / max(L, 1e-6)
        n_out = np.array([u[1], -u[0]])
        if border[i] or L < 20:
            lines.append((a, u))
            continue
        ts = np.linspace(0.06, 0.94, 80)
        p = a[None, :] + ts[:, None] * d[None, :]
        px = (p[:, 0:1] + taus[None, :] * n_out[0]).astype(np.float32)
        py = (p[:, 1:2] + taus[None, :] * n_out[1]).astype(np.float32)
        prof = cv2.remap(s, px, py, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
        der = np.diff(prof, axis=1)                 # innen -> außen: Abfall = negativ
        j = np.argmin(der, axis=1)
        drop = -der[np.arange(len(j)), j]
        # Subpixel (Parabel)
        jj = np.clip(j, 1, der.shape[1] - 2)
        y0, y1, y2 = der[np.arange(len(j)), jj - 1], der[np.arange(len(j)), jj], der[np.arange(len(j)), jj + 1]
        den = (y0 - 2 * y1 + y2)
        off = np.where(np.abs(den) > 1e-6, 0.5 * (y0 - y2) / den, 0.0).clip(-1, 1)
        tau = taus[jj] + 0.25 + 0.5 * off            # Mitte zwischen zwei Abtastpunkten
        good = drop > max(1.0, 0.35 * float(np.median(drop)))
        inside_img = (px[:, -1] >= 0) & (px[:, -1] < w) & (py[:, -1] >= 0) & (py[:, -1] < h)
        good &= inside_img
        if good.sum() < 12:
            lines.append((a, u))
            continue
        e = p[good] + tau[good, None] * n_out[None, :]
        # robuste Gerade: zweimal anpassen, Ausreißer verwerfen
        ln = _line_from_points(e)
        if ln is None:
            lines.append((a, u))
            continue
        p0, v = ln
        nrm = np.array([-v[1], v[0]])
        res = np.abs((e - p0) @ nrm)
        keep = res < max(1.5, 2.5 * float(np.median(res)) + 0.5)
        if keep.sum() >= 10:
            ln = _line_from_points(e[keep]) or ln
        lines.append(ln)
    out = []
    for i in range(4):
        x = _intersect(lines[(i - 1) % 4], lines[i])
        if x is None:
            return np.asarray(quad, np.float64)
        out.append(x)
    out = np.array(out)
    diag = float(np.linalg.norm(q[2] - q[0]))
    if np.max(np.linalg.norm(out - q, axis=1)) > 0.02 * diag:
        return np.asarray(quad, np.float64)
    return out / f


def estimate_aspect(quad: np.ndarray, img_shape, focal: float | None = None) -> float:
    """Seitenverhältnis Breite/Höhe des Rechtecks hinter dem Viereck (Zhang & He 2007).

    ``quad`` im Uhrzeigersinn TL, TR, BR, BL. Brennweite fest geschätzt (Handy:
    ~0.8 x lange Bildkante), weil die Schätzung aus dem Viereck allein instabil ist.
    Fallback: Verhältnis der mittleren Seitenlängen.
    """
    h, w = img_shape[:2]
    q = np.asarray(quad, np.float64)
    top = np.linalg.norm(q[1] - q[0])
    bottom = np.linalg.norm(q[2] - q[3])
    left = np.linalg.norm(q[3] - q[0])
    right = np.linalg.norm(q[2] - q[1])
    naive = (top + bottom) / max(1e-6, (left + right))
    f = focal if focal else 0.8 * max(h, w)
    u0, v0 = w / 2.0, h / 2.0
    # Notation Zhang & He: m1=TL, m2=TR, m3=BL, m4=BR (Hauptpunkt abgezogen)
    m1 = np.array([q[0][0] - u0, q[0][1] - v0, 1.0])
    m2 = np.array([q[1][0] - u0, q[1][1] - v0, 1.0])
    m3 = np.array([q[3][0] - u0, q[3][1] - v0, 1.0])
    m4 = np.array([q[2][0] - u0, q[2][1] - v0, 1.0])
    try:
        k2 = np.dot(np.cross(m1, m4), m3) / np.dot(np.cross(m2, m4), m3)
        k3 = np.dot(np.cross(m1, m4), m2) / np.dot(np.cross(m3, m4), m2)
        n2 = k2 * m2 - m1
        n3 = k3 * m3 - m1
        a2 = (n2[0] ** 2 + n2[1] ** 2) / f ** 2 + n2[2] ** 2
        a3 = (n3[0] ** 2 + n3[1] ** 2) / f ** 2 + n3[2] ** 2
        r = math.sqrt(a2 / a3)
        if not math.isfinite(r) or r <= 0:
            return naive
        # Plausibilitätsprüfung: nicht zu weit vom naiven Wert entfernt
        if r / naive > 1.6 or naive / r > 1.6:
            return naive
        return r
    except (ZeroDivisionError, FloatingPointError, ValueError):
        return naive
