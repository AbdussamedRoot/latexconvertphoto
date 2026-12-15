"""prepare_page: Foto -> entzerrte, ausgerichtete, bereinigte Seite.

Ablauf: Blatt finden (verkleinert) -> Vorschau entzerren (~1200 px) ->
Textrichtung, 180°-Hinweise (Lochrand, Oberlängen, linksbündig), Schräglage ->
EINE Homographie original->rectified (Perspektive o Drehung) -> ein Warp in
voller Auflösung -> Beleuchtung normieren -> Papieranalyse -> Raster entfernen ->
Tinte binarisieren -> Qualität.

Konventionen:
* ``rotation_deg``: nur die Rest-Schräglage (±10°), OpenCV-Sinn (positiv =
  gegen den Uhrzeigersinn). 90°/180°-Korrekturen stecken in ``homography``.
* Ohne gefundenes Blatt (Scan/ML-Kit, Nahaufnahme) wird nicht perspektivisch
  entzerrt; eine erkannte 90°/180°-Drehung oder Schräglage wird aber angewendet
  (dann ist ``rectified`` != ``original`` und ``homography`` die Drehung).
* ``quality.px_per_mm`` bezieht sich auf ``rectified``; die Auflösungswarnung
  nutzt die native Auflösung des Fotos.
* Zusatzinfos für segment/crop/register: ``page.paper._vision`` (dict).
"""
from __future__ import annotations

import math
from pathlib import Path

import cv2
import numpy as np

from ..types import PaperInfo, PreparedPage
from . import orientation as ori
from ._common import (A4_MM, A5_MM, SQRT2, TARGET_PX_PER_MM, apply_h, resize_long, rot90_matrix,
                      rotation_matrix_deg, scale_matrix, to_bgr, translate_matrix)
from .binarize import ink_from_clean
from .gridremove import GridParams, remove_grid
from .io import load_image
from .normalize import choose_contrast, contrast_lut, divide_background, estimate_background, paper_noise
from .pagefind import _order_cyclic, estimate_aspect, find_page
from .paper import (classify_paper, find_margin_lines, find_perforation, find_punch_holes, line_structure)
from .quality import W_CUT, W_NOPAGE, _assess

PREVIEW_LONG = 1200
#: Mindestgüte der Schräglagenschätzung, damit gedreht wird.
SKEW_MIN_CONF = 0.25
#: Kleinere Schräglagen werden nicht korrigiert (Interpolation lohnt nicht).
SKEW_MIN_DEG = 0.15


def _as_bgr(img: np.ndarray) -> np.ndarray:
    a = np.asarray(img)
    if a.dtype != np.uint8:
        a = np.clip(a, 0, 255).astype(np.uint8)
    if a.ndim == 2:
        return cv2.cvtColor(a, cv2.COLOR_GRAY2BGR)
    if a.shape[2] == 4:
        return cv2.cvtColor(a, cv2.COLOR_BGRA2BGR)
    return np.ascontiguousarray(a)


def _portrait_order(q: np.ndarray) -> np.ndarray:
    """Zyklische Ecken (im Uhrzeigersinn) so drehen, dass links/rechts die langen Seiten sind und
    die obere Kante möglichst wenig gegenüber der Bild-x-Achse gedreht ist."""
    q = _order_cyclic(q)
    best, best_cost = q, 1e9
    for s in range(4):
        r = np.roll(q, -s, axis=0)
        top = (np.linalg.norm(r[1] - r[0]) + np.linalg.norm(r[2] - r[3])) / 2
        side = (np.linalg.norm(r[3] - r[0]) + np.linalg.norm(r[2] - r[1])) / 2
        if side < top:
            continue
        d = r[1] - r[0]
        ang = abs(math.degrees(math.atan2(d[1], d[0])))
        if ang < best_cost:
            best, best_cost = r, ang
    return best


def _expand_canvas(H: np.ndarray, w: int, h: int, rect_w: float, rect_h: float):
    """Translation, damit das abgebildete Rechteck [0,rect_w]x[0,rect_h] ganz ins Bild passt."""
    pts = apply_h(H, np.array([[0, 0], [rect_w, 0], [rect_w, rect_h], [0, rect_h]], np.float64))
    x0, y0 = np.floor(pts.min(axis=0))
    x1, y1 = np.ceil(pts.max(axis=0))
    T = translate_matrix(-x0, -y0)
    return T @ H, int(x1 - x0), int(y1 - y0)


def prepare_page(img_or_path, *, detect_page: bool = True, max_side: int = 4000,
                 aufrecht: bool = False) -> PreparedPage:
    """Bereitet ein Foto vor (siehe Moduldoku). ``aufrecht=True``: das Foto ist schon richtig herum
    (keine 90°/180°-Drehung, nur Schräglage) – z. B. für Kalibrierungsblätter mit gleichmäßigem
    Zeichenraster, deren Schreibrichtung sich nicht erkennen lässt."""
    src_path = None
    if isinstance(img_or_path, (str, Path)):
        src_path = str(img_or_path)
        original = load_image(img_or_path)
    else:
        original = _as_bgr(img_or_path)
    H0, W0 = original.shape[:2]
    max_side = int(max(256, max_side))

    det = find_page(original) if detect_page else None
    page_found = det is not None and not det.scan_like
    cut_off = bool(page_found and det.cut_off)
    scan_like = det is not None and det.scan_like

    # ---------------- Grundabbildung (ohne Orientierung/Schräglage)
    if page_found:
        q = _portrait_order(det.quad)
        aspect = estimate_aspect(q, original.shape)            # Breite/Höhe
        if not cut_off and 0.6 <= aspect <= 0.82:
            aspect = 1.0 / SQRT2
        native_h = max(np.linalg.norm(q[3] - q[0]), np.linalg.norm(q[2] - q[1]))
        out_h = float(np.clip(native_h, min(TARGET_PX_PER_MM * A4_MM[1], max_side), max_side))
        if out_h * aspect > max_side:
            out_h = max_side / aspect
        out_w = max(8, int(round(out_h * aspect)))
        out_h = max(8, int(round(out_h)))
        dst = np.array([[0, 0], [out_w - 1, 0], [out_w - 1, out_h - 1], [0, out_h - 1]], np.float32)
        H_base = cv2.getPerspectiveTransform(q.astype(np.float32), dst).astype(np.float64)
        native_scale = native_h / out_h                          # native px pro rectified px
    else:
        s = min(1.0, max_side / float(max(H0, W0)))
        H_base = scale_matrix(s)
        out_w, out_h = max(1, int(round(W0 * s))), max(1, int(round(H0 * s)))
        native_scale = 1.0 / s

    # ---------------- Vorschau
    fp = min(1.0, PREVIEW_LONG / float(max(out_w, out_h)))
    pre_f = float(np.clip(fp / max(native_scale, 1e-6), 0.02, 1.0))   # Original ~1:1 zur Vorschau
    small_orig = cv2.resize(original, None, fx=pre_f, fy=pre_f, interpolation=cv2.INTER_AREA) if pre_f < 1 else original
    pw, ph = max(8, int(round(out_w * fp))), max(8, int(round(out_h * fp)))
    H_prev = scale_matrix(fp) @ H_base @ scale_matrix(1.0 / pre_f)
    preview = cv2.warpPerspective(small_orig, H_prev, (pw, ph), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
    ppm_prev = max(ph, pw) / A4_MM[1] if page_found else max(1.0, min(ph, pw) / A4_MM[0])
    bgp = estimate_background(preview, ppm_prev)
    ng = cv2.cvtColor(divide_background(preview, bgp), cv2.COLOR_BGR2GRAY)
    hv, vv, fa, _, _ = line_structure(ng, pw, ppm_prev)
    from .paper import _has_lines
    ng_ink = ng
    if _has_lines(hv) or _has_lines(vv):
        # Raster auch in der Vorschau entfernen, damit blasse Schrift (Bleistift) erfasst wird
        nb_prev = divide_background(preview, bgp)
        gpp = GridParams(kind="kariert" if (_has_lines(hv) and _has_lines(vv)) else "liniert",
                         h_positions=[y / fa for y in hv.positions] if _has_lines(hv) else [],
                         v_positions=[x / fa for x in vv.positions] if _has_lines(vv) else [],
                         h_period=(hv.period / fa if hv.period else None),
                         v_period=(vv.period / fa if vv.period else None),
                         line_width=1.5, ppm=ppm_prev, noise=paper_noise(ng))
        if not _has_lines(hv):   # nur senkrechte Linien: als waagrechte behandeln (transponiert)
            gpp.kind = "kariert"
        rem = remove_grid(nb_prev, ng, gpp)
        ng_ink = ng.copy()
        ng_ink[rem > 0] = 255
    ink_p = ori.ink_map(ng_ink, ppm_prev)
    direction, _ratio = ori.text_direction(ink_p)
    if aufrecht:
        direction = "h"
    if direction is None and _has_lines(hv) != _has_lines(vv):
        direction = "h" if _has_lines(hv) else "v"
    k0 = 1 if direction == "v" else 0
    holes_prev = find_punch_holes(preview, ppm_prev, sides=("left", "right", "top", "bottom")) if page_found else {}

    # Schräglage auf der (90°-gedrehten) Vorschau
    ng_k = np.ascontiguousarray(np.rot90(ng, k0))
    ink_k = np.ascontiguousarray(np.rot90(ink_p, k0))
    thin_k = ori.thin_line_map(ng_k, ppm_prev)
    has_grid = _has_lines(hv) or _has_lines(vv)
    skew, conf = ori.estimate_skew(thin_k, ink_k, has_grid)
    if conf < SKEW_MIN_CONF or abs(skew) < SKEW_MIN_DEG:
        skew = 0.0
    if skew:
        hk, wk = ink_k.shape
        M = cv2.getRotationMatrix2D((wk / 2.0, hk / 2.0), skew, 1.0)
        ink_k = cv2.warpAffine(ink_k, M, (wk, hk), flags=cv2.INTER_NEAREST)
    ev, n_lines = ori.upside_down_evidence(ink_k)
    # Lochrand-Seite nach Drehung um k0 (np.rot90 gegen den Uhrzeigersinn)
    side_after = {0: {"left": "left", "right": "right", "top": "top", "bottom": "bottom"},
                  1: {"left": "bottom", "right": "top", "top": "left", "bottom": "right"}}[k0]
    hole_sides = {side_after[s] for s in holes_prev}
    flip = False
    if "right" in hole_sides and "left" not in hole_sides:
        flip = True
    elif "left" in hole_sides:
        flip = False
    elif k0 == 1:
        flip = ev < 0          # kein Kamera-Vorwissen: bessere Lesart nehmen
    elif n_lines >= 3 and ev < ori.FLIP_EVIDENCE:
        flip = True
    if aufrecht:
        flip = False
    k = (k0 + (2 if flip else 0)) % 4

    # ---------------- Gesamt-Homographie original -> rectified
    R90 = rot90_matrix(k, out_w, out_h)
    w2, h2 = (out_w, out_h) if k % 2 == 0 else (out_h, out_w)
    if skew:
        Hrot, W, H = _expand_canvas(rotation_matrix_deg(skew, w2 / 2.0, h2 / 2.0), w2, h2, w2, h2)
        Hf = Hrot @ R90 @ H_base
    else:
        Hf = R90 @ H_base
        W, H = w2, h2
    identity = (not page_found and k == 0 and not skew and abs(native_scale - 1.0) < 1e-9)
    paper_bgr = np.median(preview.reshape(-1, 3)[ng.reshape(-1) > 200], axis=0) if (ng > 200).any() else np.array([255, 255, 255])
    paper_bgr = tuple(float(c) for c in paper_bgr)
    if identity:
        rectified = original.copy()
        homography = None
        valid = np.full((H, W), 255, np.uint8)
    else:
        upscale = native_scale < 0.98
        flags = cv2.INTER_CUBIC if upscale else cv2.INTER_LINEAR
        if not page_found and native_scale > 1.02:
            # nur verkleinern: vorher glätten gegen Aliasing
            src = cv2.resize(original, (out_w, out_h), interpolation=cv2.INTER_AREA)
            Hs = Hf @ np.linalg.inv(H_base)
            rectified = cv2.warpPerspective(src, Hs, (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT,
                                            borderValue=paper_bgr)
        else:
            rectified = cv2.warpPerspective(original, Hf, (W, H), flags=flags, borderMode=cv2.BORDER_CONSTANT,
                                            borderValue=paper_bgr)
        homography = Hf
        valid = np.zeros((H, W), np.uint8)
        if page_found:
            rect_corners = np.array([[0, 0], [out_w, 0], [out_w, out_h], [0, out_h]], np.float64)
            poly = apply_h(Hf @ np.linalg.inv(H_base), rect_corners)
        else:
            poly = apply_h(Hf, np.array([[0, 0], [W0, 0], [W0, H0], [0, H0]], np.float64))
        cv2.fillConvexPoly(valid, np.round(poly).astype(np.int32), 255)
        if page_found and det is not None:
            # Teile des Vierecks außerhalb des Originalbilds (abgeschnitten) ausschließen
            img_poly = apply_h(Hf, np.array([[0, 0], [W0 - 1, 0], [W0 - 1, H0 - 1], [0, H0 - 1]], np.float64))
            m2 = np.zeros_like(valid)
            cv2.fillPoly(m2, [np.round(img_poly).astype(np.int32)], 255)
            valid &= m2
        # Blattkante/Tischreste: Rand von ~1 mm (Blatt gefunden) bzw. ~0.5 mm ausblenden
        er = 2 * max(1, int(round((1.2 if page_found else 0.5) * max(out_h, out_w) / A4_MM[1]))) + 1
        valid = cv2.erode(valid, cv2.getStructuringElement(cv2.MORPH_RECT, (er, er)),
                          borderType=cv2.BORDER_CONSTANT, borderValue=0)

    return _finish(original, rectified, homography, page_found, valid, skew, src_path,
                   page_w=(out_w if k % 2 == 0 else out_h), page_h=(out_h if k % 2 == 0 else out_w),
                   native_scale=native_scale, cut_off=cut_off,
                   not_found_warning=(detect_page and not page_found and not scan_like))


def _finish(original, rectified, homography, page_found, valid, skew, src_path, *, page_w, page_h,
            native_scale, cut_off, not_found_warning) -> PreparedPage:
    H, W = rectified.shape[:2]
    full_page = page_found and not cut_off
    if page_found:
        ppm0 = page_h / A4_MM[1] if page_h >= page_w else page_w / A4_MM[1]
    else:
        ppm0 = max(1.0, min(H, W) / A4_MM[0])
    vmask = valid > 0
    bg = estimate_background(rectified, ppm0, valid=valid)
    norm_bgr = divide_background(rectified, bg)
    norm_bgr[~vmask] = 255
    norm_gray = cv2.cvtColor(norm_bgr, cv2.COLOR_BGR2GRAY)

    # ---------------- Papier
    hl, vl, fa, Rh, Rv = line_structure(norm_gray, W, ppm0)
    kind, fmt, spacing, ppm = classify_paper(hl, vl, page_w, page_h, fa, full_page)
    if kind == "blanko" and page_found:
        ppm = (page_w / A4_MM[0]) if page_w <= page_h else (page_h / A4_MM[0])
    ppm = float(max(1.0, ppm or ppm0))
    small_bgr = cv2.resize(norm_bgr, (Rv.shape[1], Rv.shape[0]), interpolation=cv2.INTER_AREA)
    margin_x, margin_red = find_margin_lines(small_bgr, fa, ppm, Rv, kind)
    raw_small = cv2.resize(rectified, (Rv.shape[1], Rv.shape[0]), interpolation=cv2.INTER_AREA)
    holes = find_punch_holes(raw_small, ppm * fa, sides=("left",)).get("left", []) if page_found else []
    holes = [(cx / fa, cy / fa, r / fa) for (cx, cy, r) in holes]
    left_cut = 0
    perf = None
    if holes:
        # Lochrand: bis 6 mm rechts der Löcher (Perforation liegt typischerweise dort)
        left_cut = int(max(cx + r for cx, cy, r in holes) + 6.0 * ppm)
        perf = find_perforation(Rv, fa, ppm, "left")
        if perf is not None and perf < 30 * ppm:
            left_cut = int(max(left_cut, perf + 1.5 * ppm))
        # Randlinien im Lochrand ignorieren
        margin_x = [x for x in margin_x if x > left_cut]
    noise = paper_noise(norm_gray, valid)
    lw = float(np.clip(0.25 * ppm, 2.0, 6.0))
    gp = GridParams(kind=kind, h_positions=[y / fa for y in hl.positions] if kind in ("kariert", "liniert") else [],
                    v_positions=[x / fa for x in vl.positions] if kind == "kariert" else [],
                    h_period=(hl.period / fa if hl.period else None), v_period=(vl.period / fa if vl.period else None),
                    line_width=lw, margin_x=margin_x, margin_red=margin_red, holes=holes, left_cut=left_cut,
                    ppm=ppm, noise=noise)
    removal = remove_grid(norm_bgr, norm_gray, gp)

    # ---------------- enhanced / clean / ink
    lo, hi = choose_contrast(norm_gray, valid)
    enhanced = cv2.LUT(norm_gray, contrast_lut(lo, hi, 1.15))
    enhanced[~vmask] = 255
    clean = enhanced.copy()
    clean[removal > 0] = 255
    ink = ink_from_clean(clean, ppm, valid)

    paper = PaperInfo(kind=kind, fmt=fmt, grid_spacing_px=(float(spacing) if spacing else None),
                      has_margin_line=bool(margin_x), has_punch_holes=bool(holes), left_cut_px=int(left_cut))
    paper.__dict__["_vision"] = dict(margin_x=[float(x) for x in margin_x], margin_red=bool(margin_red),
                                     holes=holes, perforation_x=perf, line_width=lw, noise=noise, ppm=ppm,
                                     h_positions=list(gp.h_positions), v_positions=list(gp.v_positions),
                                     h_period=gp.h_period, v_period=gp.v_period, contrast=(lo, hi),
                                     native_scale=float(native_scale))
    native_ppm = ppm * native_scale if native_scale > 0 else ppm
    quality = _assess(rectified, page_mask=valid, px_per_mm=ppm, native_px_per_mm=native_ppm)
    if cut_off:
        quality.warnings.append(W_CUT)
    if not_found_warning:
        quality.warnings.append(W_NOPAGE)
    return PreparedPage(original=original, rectified=rectified, homography=homography, page_found=page_found,
                        enhanced=enhanced, clean=clean, ink=ink, paper=paper, quality=quality,
                        rotation_deg=float(skew), source_path=src_path)
