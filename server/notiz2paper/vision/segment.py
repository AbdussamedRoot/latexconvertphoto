"""Zeilen-Regionen aus der Tintenmaske.

1. Zeichenhöhe Hc = Median der Komponentenhöhen (robust) – wird als ``x_height`` benutzt.
2. Arbeitsmaßstab mit Hc ~ 12 px; Tinte horizontal leicht verschmieren -> "Stücke"
   (Wörter/Formelteile). Sehr hohe Stücke an klaren Lücken im Zeilenprofil teilen
   (berührende Zeilen), nie direkt an einem Bruchstrich.
3. Stücke klassifizieren: groß (Zeilenkern), klein (Indizes, Punkte, Akzente),
   flach (Bruch-/Minusstriche), riesig (Skizze, hohe Klammer, Rahmen).
4. Union-Find: große Stücke mit überlappendem Kernband und Lücke <= 4 Hc;
   Bruchstrich verbindet Zähler/Nenner direkt darüber/darunter und die Zeile auf
   seiner Höhe; kleine Stücke hängen am nächsten großen (Indizes werden keine
   eigene Zeile); hohe dünne/hohle Gebilde (Klammern, Rahmen, <= 4 Zeilen)
   verbinden die Zeilen daneben/darin zu einer mehrzeiligen Formel.
5. Art: 'skizze' (großes, nicht textartiges Gebilde), 'rand' (links einer linken
   Randlinie / rechts einer rechten, bzw. weit abgesetzt ganz rechts) – Randstücke
   untereinander werden zusammengefasst –, sonst 'zeile'.
6. Lesereihenfolge: oben -> unten, bei überlappender Höhe links vor rechts.
"""
from __future__ import annotations

import cv2
import numpy as np
from scipy import ndimage

from ..types import PreparedPage, Region
from ._common import odd

#: Horizontale Lücke (in Zeichenhöhen), ab der Blöcke getrennte Regionen werden.
BLOCK_GAP = 4.0
WORK_CHAR_PX = 12.0


def _wmedian(v: np.ndarray, w: np.ndarray) -> float:
    o = np.argsort(v)
    cw = np.cumsum(w[o])
    return float(v[o][np.searchsorted(cw, 0.5 * cw[-1])])


def char_height(hs: np.ndarray, areas: np.ndarray) -> float:
    """Typische Zeichenhöhe: mit sqrt(Fläche) gewichteter Median der Komponentenhöhen
    (Punkte, Perforation, Rasterreste zählen wenig; große Skizzen nicht übermäßig)."""
    hs = np.asarray(hs, np.float64)
    areas = np.asarray(areas, np.float64)
    sel = (areas >= 8) & (hs >= 4)
    if not sel.any():
        return float(max(4.0, np.median(hs))) if hs.size else 20.0
    h, a = hs[sel], areas[sel]
    hi = np.percentile(h, 95)
    keep = h <= hi
    h0 = _wmedian(h[keep], np.sqrt(a[keep]))
    sel2 = (h >= 0.5 * h0) & (h <= 3.0 * h0)
    return _wmedian(h[sel2], np.sqrt(a[sel2])) if sel2.any() else h0


class _UF:
    def __init__(self, n):
        self.p = list(range(n))

    def find(self, a):
        while self.p[a] != a:
            self.p[a] = self.p[self.p[a]]
            a = self.p[a]
        return a

    def union(self, a, b):
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.p[rb] = ra


def _split_tall(pm: np.ndarray, small: np.ndarray, Hs: float) -> np.ndarray:
    n, lab, st, _ = cv2.connectedComponentsWithStats(pm, connectivity=8)
    for i in range(1, n):
        x, y, w, h = st[i, 0], st[i, 1], st[i, 2], st[i, 3]
        if h < 2.3 * Hs:
            continue
        sub_l = lab[y:y + h, x:x + w] == i
        prof = (small[y:y + h, x:x + w].astype(bool) & sub_l).sum(axis=1)
        nz = prof > 0
        # Nullläufe >= 0.3 Hs mit Tinte auf beiden Seiten
        cuts = []
        r = 0
        while r < h:
            if not nz[r]:
                s = r
                while r < h and not nz[r]:
                    r += 1
                if s > 0 and r < h and (r - s) >= 0.3 * Hs:
                    cuts.append((s, r))
            else:
                r += 1
        if not cuts and h > 3.0 * Hs:
            # berührende Zeilen: tiefes Minimum im mittleren Bereich, nicht an einem Strich
            a, b = int(0.7 * Hs), int(h - 0.7 * Hs)
            if b > a + 1:
                med = float(np.median(prof[nz])) if nz.any() else 0.0
                j = a + int(np.argmin(prof[a:b]))
                row = small[y + j, x:x + w].astype(bool) & sub_l[j]
                longest = _longest_run(row)
                if prof[j] <= 0.12 * med and longest < 0.8 * Hs:
                    cuts.append((j, j + 1))
        for (s, e) in cuts:
            blk = pm[y + s:y + e, x:x + w]
            blk[sub_l[s:e]] = 0
    return pm


def _longest_run(row: np.ndarray) -> int:
    best = cur = 0
    for v in row:
        cur = cur + 1 if v else 0
        best = max(best, cur)
    return best


def _longest_run_span(row: np.ndarray) -> tuple[int, int, int]:
    """(Länge, Start, Ende) des längsten Tintenlaufs einer Zeile."""
    best, bs, cur, cs = 0, 0, 0, 0
    for i, v in enumerate(row):
        if v:
            if cur == 0:
                cs = i
            cur += 1
            if cur > best:
                best, bs = cur, cs
        else:
            cur = 0
    return best, bs, bs + best


def _find_bar(sub_ink: np.ndarray, Hs: float) -> tuple[int, int, int] | None:
    """Bruchstrich innerhalb eines Stücks: langer, dünner waagrechter Lauf (>= 1.5 Hs).
    Rückgabe (Zeile, x0, x1) relativ zum Stück oder None."""
    if sub_ink.shape[1] < 1.5 * Hs:
        return None
    best = None
    for r in range(sub_ink.shape[0]):
        n, a, b = _longest_run_span(sub_ink[r])
        if n >= 1.5 * Hs and (best is None or n > best[0]):
            best = (n, r, a, b)
    if best is None:
        return None
    n, r, a, b = best
    # dünn: wenige Nachbarzeilen mit fast ebenso langem Lauf (sonst Fläche/Rahmen)
    thick = sum(1 for rr in range(max(0, r - 3), min(sub_ink.shape[0], r + 4))
                if _longest_run_span(sub_ink[rr])[0] >= 0.8 * n)
    if thick > max(2, int(0.35 * Hs)):
        return None
    return r, a, b


def _absorb_weak_groups(uf: _UF, N, x0, y0, x1, y1, is_major, Hs: float) -> None:
    """Kleinere Gruppen direkt über/unter einer größeren (Index-Reihen, Akzente, Exponenten)
    werden Teil der größeren – Indizes dürfen keine eigene Zeile werden."""
    for _ in range(3):
        groups: dict[int, list[int]] = {}
        for a in range(N):
            groups.setdefault(uf.find(a), []).append(a)
        info = []
        for r, mem in groups.items():
            hs_ = [y1[m] - y0[m] for m in mem if is_major[m]] or [y1[m] - y0[m] for m in mem]
            area = sum((x1[m] - x0[m]) * (y1[m] - y0[m]) for m in mem)
            info.append((r, min(x0[m] for m in mem), min(y0[m] for m in mem), max(x1[m] for m in mem),
                         max(y1[m] for m in mem), float(np.median(hs_)), area))
        info.sort(key=lambda t: t[6])
        changed = False
        for i, A in enumerate(info):
            best, best_gap = None, None
            for B in info[i + 1:]:
                if uf.find(A[0]) == uf.find(B[0]):
                    continue
                if not (A[1] >= B[1] - 1.0 * Hs and A[3] <= B[3] + 1.0 * Hs):
                    continue
                gap = max(A[2] - B[4], B[2] - A[4])
                if gap > 0.6 * Hs:
                    continue
                if not (A[5] <= 0.85 * B[5] or A[6] <= 0.35 * B[6]):
                    continue
                if best_gap is None or gap < best_gap:
                    best, best_gap = B, gap
            if best is not None:
                uf.union(best[0], A[0])
                changed = True
        if not changed:
            break


def _merge_same_line_groups(uf: _UF, N, x0, y0, x1, y1, is_huge, Hs: float, gap_max: float,
                            margins: list[float]) -> None:
    """Gruppen derselben Zeile zusammenführen (z. B. ``g_tt =`` links von einem Bruch).

    Bedingung: Die Höhe der kleineren Gruppe liegt zu >= 60 % innerhalb der größeren,
    die horizontale Lücke ist <= ``gap_max`` und keine Randlinie liegt dazwischen.
    Skizzen (riesige Stücke) bleiben eigenständig.
    """
    changed = True
    while changed:
        changed = False
        groups: dict[int, list[int]] = {}
        for a in range(N):
            groups.setdefault(uf.find(a), []).append(a)
        boxes = []
        for r, mem in groups.items():
            if any(is_huge[m] for m in mem):
                continue
            boxes.append((r, min(x0[m] for m in mem), min(y0[m] for m in mem),
                          max(x1[m] for m in mem), max(y1[m] for m in mem)))
        boxes.sort(key=lambda b: b[1])
        for i, A in enumerate(boxes):
            for B in boxes[i + 1:]:
                gap = B[1] - A[3]
                if gap > gap_max:
                    break
                if gap < -0.3 * Hs:          # überlappen horizontal stark: andere Zeile darüber/darunter
                    continue
                ha, hb = A[4] - A[2], B[4] - B[2]
                ov = min(A[4], B[4]) - max(A[2], B[2])
                if ov < 0.6 * min(ha, hb):
                    continue
                if any(A[3] - 0.3 * Hs <= m <= B[1] + 0.3 * Hs for m in margins):
                    continue
                uf.union(int(A[0]), int(B[0]))
                changed = True
                break
            if changed:
                break


def segment_regions(page: PreparedPage) -> list[Region]:
    """Zeilen-Regionen in Lesereihenfolge (ids 1..N), bbox im ``rectified``-System."""
    ink = page.ink
    H, W = ink.shape[:2]
    binary = (ink > 0).astype(np.uint8)
    lc = int(getattr(page.paper, "left_cut_px", 0) or 0)
    if 0 < lc < W:
        binary[:, :lc] = 0
    n, lab, st, cen = cv2.connectedComponentsWithStats(binary, connectivity=8)
    if n <= 1:
        return []
    hs_all, areas_all = st[1:, 3], st[1:, 4]
    Hc = char_height(hs_all, areas_all)
    f = float(np.clip(WORK_CHAR_PX / max(Hc, 1.0), 0.05, 1.0))
    sw, sh = max(1, int(round(W * f))), max(1, int(round(H * f)))
    small = (cv2.resize(binary * 255, (sw, sh), interpolation=cv2.INTER_AREA) > 40).astype(np.uint8)
    Hs = Hc * f
    kx, ky = odd(1.0 * Hs, 3), 1     # nur horizontal: Bruchstrich bleibt eigenes Stück
    pm = cv2.dilate(small, cv2.getStructuringElement(cv2.MORPH_RECT, (kx, ky)))
    pm = _split_tall(pm, small, Hs)
    pn, plab = cv2.connectedComponents(pm, connectivity=8)
    if pn <= 1:
        return []
    ink_lab = plab * small
    objs = ndimage.find_objects(ink_lab.astype(np.int32), max_label=pn - 1)
    P = []   # (x0, y0, x1, y1, core0, core1, cls, density, border_frac)
    for i, sl in enumerate(objs, start=1):
        if sl is None:
            continue
        sub = ink_lab[sl] == i
        y0, x0 = sl[0].start, sl[1].start
        y1, x1 = sl[0].stop, sl[1].stop
        prof = sub.sum(axis=1)
        thr = 0.35 * prof.max()
        rows = np.nonzero(prof >= thr)[0]
        c0, c1 = y0 + rows[0], y0 + rows[-1] + 1
        w, h = x1 - x0, y1 - y0
        dens = float(sub.mean())
        if h > 5.0 * Hs:
            cls = "huge"
        elif h <= 0.35 * Hs and w >= 1.0 * Hs:
            cls = "flat"
        elif (c1 - c0) >= 0.45 * Hs and w >= 0.6 * Hs and h >= 0.6 * Hs:
            cls = "major"
        else:
            cls = "minor"
        # Anteil der Pixel nahe am Rahmen der Box (Rahmen/Kasten-Erkennung)
        bf = 0.0
        if cls == "huge" or h > 2.5 * Hs:
            m = max(1, int(0.12 * min(w, h)))
            inner = np.zeros_like(sub)
            inner[m:-m, m:-m] = True if (h > 2 * m and w > 2 * m) else False
            tot = sub.sum()
            bf = float((sub & ~inner).sum() / tot) if tot else 0.0
        bar = None
        if cls in ("major", "minor") and h > 0.35 * Hs:
            fb = _find_bar(sub & (small[sl] > 0), Hs)
            if fb is not None:
                bar = (y0 + fb[0], x0 + fb[1], x0 + fb[2])
        P.append([x0, y0, x1, y1, c0, c1, cls, dens, bf, bar])
    if not P:
        return []
    A = np.array([[p[0], p[1], p[2], p[3], p[4], p[5]] for p in P], np.float64)
    cls = [p[6] for p in P]
    N = len(P)
    uf = _UF(N)
    x0, y0, x1, y1, c0, c1 = A.T
    G = BLOCK_GAP * Hs
    is_major = np.array([c == "major" for c in cls])
    is_flat = np.array([c == "flat" for c in cls])
    is_huge = np.array([c == "huge" for c in cls])
    # E1: große Stücke derselben Zeile
    mi = np.nonzero(is_major)[0]
    for a in mi:
        ov = np.minimum(c1[a], c1[mi]) - np.maximum(c0[a], c0[mi])
        minh = np.minimum(c1[a] - c0[a], c1[mi] - c0[mi])
        gap = np.maximum(x0[mi] - x1[a], x0[a] - x1[mi])
        ok = (ov >= 0.4 * minh) & (gap <= G)
        for b in mi[ok]:
            uf.union(int(a), int(b))
    # E2: Bruchstriche
    for a in np.nonzero(is_flat)[0]:
        xc = 0.5 * (x0 + x1)
        inside = (xc >= x0[a] - 0.3 * Hs) & (xc <= x1[a] + 0.3 * Hs) & ((x1 - x0) <= (x1[a] - x0[a]) + 1.5 * Hs)
        gap_above = y0[a] - y1
        gap_below = y0 - y1[a]
        near = inside & (~is_huge) & (((gap_above >= -0.2 * Hs) & (gap_above <= 0.9 * Hs)) |
                                      ((gap_below >= -0.2 * Hs) & (gap_below <= 0.9 * Hs)))
        near[a] = False
        has_num = (near & (0.5 * (y0 + y1) < y0[a])).any()
        has_den = (near & (0.5 * (y0 + y1) > y1[a])).any()
        if has_num or has_den:
            for b in np.nonzero(near)[0]:
                uf.union(int(a), int(b))
        yc = 0.5 * (y0[a] + y1[a])
        gap = np.maximum(x0[mi] - x1[a], x0[a] - x1[mi])
        same = (c0[mi] - 0.3 * Hs <= yc) & (c1[mi] + 0.3 * Hs >= yc) & (gap <= G)
        for b in mi[same]:
            uf.union(int(a), int(b))
    # E2b: Bruchstrich, der mit Nachbartinte (z. B. "=" davor) zu einem Stück verschmolzen ist:
    # Zähler UND Nenner direkt darüber/darunter gehören dazu.
    xcen = 0.5 * (x0 + x1)
    for a in range(N):
        bar = P[a][9]
        if bar is None:
            continue
        by, bx0, bx1 = bar
        inside = ((xcen >= bx0 - 0.3 * Hs) & (xcen <= bx1 + 0.3 * Hs) &
                  ((x1 - x0) <= (bx1 - bx0) + 1.5 * Hs) & (~is_huge))
        above = inside & (y1 <= by + 0.2 * Hs) & (by - y1 <= 0.9 * Hs)
        below = inside & (y0 >= by - 0.2 * Hs) & (y0 - by <= 0.9 * Hs)
        above[a] = below[a] = False
        if above.any() and below.any():
            for b in np.nonzero(above | below)[0]:
                uf.union(int(a), int(b))
    # E_huge: hohe Klammern/Rahmen verbinden Zeilen daneben/darin (max. ~4 Zeilen)
    huge_used = set()
    for a in np.nonzero(is_huge)[0]:
        w, h = x1[a] - x0[a], y1[a] - y0[a]
        thin = w <= 1.5 * Hs
        boxy = P[a][8] >= 0.7 and P[a][7] < 0.25
        if not (thin or boxy) or h > 10.0 * Hs:
            continue
        cc = 0.5 * (c0[mi] + c1[mi])
        within = (cc >= y0[a]) & (cc <= y1[a])
        gap = np.maximum(x0[mi] - x1[a], x0[a] - x1[mi])
        cont = (x0[mi] >= x0[a]) & (x1[mi] <= x1[a])
        sel = mi[within & ((gap <= 1.5 * Hs) | (boxy & cont))]
        if len(sel):
            huge_used.add(int(a))
            for b in sel:
                uf.union(int(a), int(b))
    # E4: kleine (und unverbundene flache) Stücke an das nächste große Stück; ebenso schmale
    # Einzelstücke ohne Zeilenpartner (abgesetzte Indizes wie T_ab am Zeilenende)
    roots_with_major = {uf.find(int(m)) for m in mi}
    sizes: dict[int, int] = {}
    for a in range(N):
        sizes[uf.find(a)] = sizes.get(uf.find(a), 0) + 1
    lone = np.array([is_major[a] and sizes[uf.find(a)] == 1 and (x1[a] - x0[a]) <= 2.5 * Hs for a in range(N)])
    for a in range(N):
        if is_huge[a] or (is_major[a] and not lone[a]):
            continue
        if is_flat[a] and uf.find(a) in roots_with_major:
            continue
        if len(mi) == 0:
            break
        dx = np.maximum(0, np.maximum(x0[mi] - x1[a], x0[a] - x1[mi]))
        dy = np.maximum(0, np.maximum(y0[mi] - y1[a], y0[a] - y1[mi]))
        d = dx + 1.5 * dy
        d[mi == a] = np.inf
        if lone[a]:
            d[np.array([lone[m] for m in mi])] = np.inf
        j = int(np.argmin(d))
        if np.isfinite(d[j]) and d[j] <= 1.5 * Hs:
            uf.union(a, int(mi[j]))
    # Kleine ohne große Nachbarn untereinander
    rest = [a for a in range(N) if uf.find(a) not in {uf.find(int(m)) for m in mi} and not is_huge[a]]
    for i_, a in enumerate(rest):
        for b in rest[i_ + 1:]:
            dx = max(0, max(x0[b] - x1[a], x0[a] - x1[b]))
            dy = max(0, max(y0[b] - y1[a], y0[a] - y1[b]))
            if dx <= 1.2 * Hs and dy <= 0.6 * Hs:
                uf.union(a, b)

    _absorb_weak_groups(uf, N, x0, y0, x1, y1, is_major, Hs)
    vis0 = getattr(page.paper, "__dict__", {}).get("_vision", {}) or {}
    _merge_same_line_groups(uf, N, x0, y0, x1, y1, is_huge, Hs, G,
                            [m * f for m in vis0.get("margin_x", [])])
    groups: dict[int, list[int]] = {}
    for a in range(N):
        groups.setdefault(uf.find(a), []).append(a)
    G_ = []
    for r, mem in groups.items():
        gx0, gy0 = min(x0[m] for m in mem), min(y0[m] for m in mem)
        gx1, gy1 = max(x1[m] for m in mem), max(y1[m] for m in mem)
        area = int(sum((ink_lab[int(y0[m]):int(y1[m]), int(x0[m]):int(x1[m])] > 0).sum() for m in mem))
        n_big = sum(1 for m in mem if is_major[m])
        # Heftklammern, Spiralbindung, Blattkante: schmal, hoch, ganz am Rand
        if (gx1 - gx0) <= 1.2 * Hs and (gy1 - gy0) >= 2.5 * Hs and (gx1 <= 0.08 * sw or gx0 >= 0.92 * sw):
            continue
        # Rauschen/Reste: Gruppe ohne Zeilenkern und klein (Perforation, Punkte, Rasterreste)
        if n_big == 0 and not any(is_huge[m] for m in mem) and (gy1 - gy0) < 1.3 * Hs and (gx1 - gx0) < 1.3 * Hs:
            continue
        kind = "zeile"
        hmax = max(y1[m] - y0[m] for m in mem)
        huge_free = [m for m in mem if is_huge[m] and m not in huge_used]
        if huge_free or ((gy1 - gy0) >= 5.0 * Hs and hmax >= 0.6 * (gy1 - gy0)
                         and not any(P[m][8] >= 0.7 for m in mem if (y1[m] - y0[m]) == hmax)):
            kind = "skizze"
        G_.append(dict(b=[gx0, gy0, gx1, gy1], kind=kind, area=area))

    # Randnotizen
    vis = getattr(page.paper, "__dict__", {}).get("_vision", {}) or {}
    margins = [m * f for m in vis.get("margin_x", [])]
    Ws = float(sw)
    zeilen = [g for g in G_ if g["kind"] == "zeile"]
    wide = [g["b"][2] for g in zeilen if (g["b"][2] - g["b"][0]) >= 0.25 * Ws]
    main_right = float(np.median(wide)) if wide else None
    for g in G_:
        if g["kind"] != "zeile":
            continue
        gx0, gy0, gx1, gy1 = g["b"]
        for m in margins:
            if m < 0.4 * Ws and gx1 <= m + 0.3 * Hs:
                g["kind"] = "rand"
            elif m > 0.6 * Ws and gx0 >= m - 0.3 * Hs:
                g["kind"] = "rand"
        if g["kind"] == "rand":
            continue
        if gx0 >= 0.6 * Ws and (gx1 - gx0) <= 0.32 * Ws:
            left_nb = [h for h in G_ if h is not g and h["kind"] != "rand" and h["b"][2] <= gx0
                       and min(h["b"][3], gy1) - max(h["b"][1], gy0) > 0.3 * min(h["b"][3] - h["b"][1], gy1 - gy0)]
            far = all(gx0 - h["b"][2] > BLOCK_GAP * Hs for h in left_nb)
            if (left_nb and far) or (not left_nb and main_right is not None and gx0 - main_right > 3 * Hs):
                g["kind"] = "rand"
    # Randstücke untereinander zusammenfassen (Lücke bis ~1 Zeilenabstand)
    zc = sorted(0.5 * (g["b"][1] + g["b"][3]) for g in G_ if g["kind"] == "zeile")
    pitch = float(np.median(np.diff(zc))) if len(zc) >= 3 else 3.5 * Hs
    merge_gap = float(np.clip(pitch, 2.5 * Hs, 6.0 * Hs))
    rands = sorted([g for g in G_ if g["kind"] == "rand"], key=lambda g: g["b"][1])
    merged = []
    for g in rands:
        if merged:
            m = merged[-1]
            same_side = (g["b"][0] < 0.5 * Ws) == (m["b"][0] < 0.5 * Ws)
            if same_side and g["b"][1] - m["b"][3] <= merge_gap and min(g["b"][2], m["b"][2]) > max(g["b"][0], m["b"][0]) - 2 * Hs:
                m["b"] = [min(m["b"][0], g["b"][0]), min(m["b"][1], g["b"][1]), max(m["b"][2], g["b"][2]), max(m["b"][3], g["b"][3])]
                continue
        merged.append(dict(g))
    G_ = [g for g in G_ if g["kind"] != "rand"] + merged

    # Lesereihenfolge
    G_.sort(key=lambda g: (g["b"][1] + g["b"][3]) / 2)
    ordered, used = [], [False] * len(G_)
    for i, g in enumerate(G_):
        if used[i]:
            continue
        row = [g]
        used[i] = True
        gy0, gy1 = g["b"][1], g["b"][3]
        for j in range(i + 1, len(G_)):
            if used[j]:
                continue
            h = G_[j]
            ov = min(gy1, h["b"][3]) - max(gy0, h["b"][1])
            if ov >= 0.5 * min(gy1 - gy0, h["b"][3] - h["b"][1]):
                row.append(h)
                used[j] = True
        ordered.extend(sorted(row, key=lambda r: r["b"][0]))

    # volle Auflösung, x_height je Region
    xs_c, ys_c = cen[1:, 0], cen[1:, 1]
    comp_ok = (areas_all >= 6) & (hs_all >= 0.4 * Hc)
    pad = max(2.0, 0.3 * Hc)
    out = []
    for k, g in enumerate(ordered, start=1):
        gx0, gy0, gx1, gy1 = g["b"]
        X0, Y0, X1, Y1 = gx0 / f, gy0 / f, gx1 / f, gy1 / f
        inside = comp_ok & (xs_c >= X0) & (xs_c < X1) & (ys_c >= Y0) & (ys_c < Y1)
        xh = float(np.median(hs_all[inside])) if inside.sum() >= 3 else Hc
        if g["kind"] == "skizze":
            xh = Hc
        bb = (int(max(0, np.floor(X0 - pad))), int(max(0, np.floor(Y0 - pad))),
              int(min(W, np.ceil(X1 + pad))), int(min(H, np.ceil(Y1 + pad))))
        out.append(Region(id=k, bbox=bb, kind_hint=g["kind"], x_height=float(xh)))
    return out
