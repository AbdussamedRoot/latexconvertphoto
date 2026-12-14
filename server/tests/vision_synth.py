"""Synthetische Testbilder für die Bildvorbereitung (nur für die Tests).

Erzeugt flache Notizseiten (kariert/liniert/blanko, A4/A5, optional Lochrand,
Randlinie, Bleistift, Skizze, Randnotiz) mit Ground-Truth (Tintenmaske,
Zeilen-Boxen) und simuliert daraus Handyfotos (Hintergrund, Perspektive,
Drehung, Schatten, Unschärfe, Dunkelheit, Rauschen, JPEG).

Keine externen Daten: Schrift über ``cv2.putText`` (Hershey-Fonts) und Striche.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

import cv2
import numpy as np

A4_MM = (210.0, 297.0)
A5_MM = (148.0, 210.0)

# BGR-Farben
INK_COLORS = {
    "blue": (150, 60, 30),     # Kugelschreiber blau
    "black": (40, 38, 42),
    "pencil": (105, 105, 110),  # Bleistift (zusätzlich geringere Deckkraft)
}
GRID_COLORS = {
    "lightblue": (232, 208, 178),
    "gray": (196, 196, 196),
}
PAPER_BGR = (236, 240, 242)

WORDS = ["Die", "Kruemmung", "ist", "der", "Tensor", "mit", "Indizes", "und", "Vektor",
         "Ableitung", "kovariante", "Metrik", "gilt", "also", "folgt", "damit", "fuer",
         "alle", "Felder", "Raumzeit", "Geodaete", "Form", "Basis", "dual", "Killing"]


@dataclass
class SynthPage:
    image: np.ndarray                 # BGR uint8
    ink_mask: np.ndarray              # bool, Ground-Truth-Tinte
    grid_mask: np.ndarray             # bool, Raster/Linien/Randlinie
    hole_mask: np.ndarray             # bool, Löcher (durchsichtig)
    line_boxes: list = field(default_factory=list)   # (x0,y0,x1,y1) je Zeile
    line_kinds: list = field(default_factory=list)   # 'zeile' | 'skizze' | 'rand'
    ppm: float = 10.0
    kind: str = "kariert"
    fmt: str = "A4"
    holes: list = field(default_factory=list)        # (cx, cy, r)
    margin_x: float | None = None
    char_h: float = 30.0


class _Canvas:
    """Zeichenfläche: Tinte als Alpha-Maske, getrennt nach Farbe."""

    def __init__(self, h: int, w: int):
        self.h, self.w = h, w
        self.layers: list[tuple[np.ndarray, tuple, float]] = []

    def new_layer(self, color, opacity=1.0) -> np.ndarray:
        m = np.zeros((self.h, self.w), np.uint8)
        self.layers.append((m, color, opacity))
        return m


def _text_w(text, font, scale, th):
    (w, h), base = cv2.getTextSize(text, font, scale, th)
    return w, h, base


class _LineWriter:
    """Setzt eine 'Formelzeile' aus Tokens: Text, Index, Exponent, Bruch."""

    def __init__(self, mask, font, scale, th, rng):
        self.mask, self.font, self.scale, self.th, self.rng = mask, font, scale, th, rng
        _, self.cap_h, _ = _text_w("H", font, scale, th)

    def put(self, text, x, base_y, scale_f=1.0):
        s = self.scale * scale_f
        th = max(1, int(round(self.th * (0.75 if scale_f < 1 else 1.0))))
        cv2.putText(self.mask, text, (int(x), int(base_y)), self.font, s, 255, th, cv2.LINE_AA)
        w, _, _ = _text_w(text, self.font, s, th)
        return w

    def write(self, tokens, x, base_y):
        h = self.cap_h
        gap = int(0.35 * h)
        for tok in tokens:
            kind = tok[0]
            jitter = int(self.rng.integers(-max(1, h // 12), max(1, h // 12) + 1))
            if kind == "t":
                x += self.put(tok[1], x, base_y + jitter) + gap
            elif kind == "sub":   # Index deutlich unter der Grundlinie
                x -= gap // 2
                x += self.put(tok[1], x, base_y + int(0.45 * h), 0.6) + gap
            elif kind == "sup":   # Exponent deutlich darüber
                x -= gap // 2
                x += self.put(tok[1], x, base_y - int(0.75 * h), 0.6) + gap
            elif kind == "frac":
                num, den = tok[1], tok[2]
                wn, _, _ = _text_w(num, self.font, self.scale * 0.85, self.th)
                wd, _, _ = _text_w(den, self.font, self.scale * 0.85, self.th)
                wb = max(wn, wd) + int(0.4 * h)
                axis = base_y - int(0.45 * h)
                cv2.line(self.mask, (int(x), axis), (int(x + wb), axis), 255, max(2, self.th), cv2.LINE_AA)
                self.put(num, x + (wb - wn) // 2, axis - int(0.3 * h), 0.85)
                self.put(den, x + (wb - wd) // 2, axis + int(0.3 * h) + int(0.85 * h), 0.85)
                x += wb + gap
            elif kind == "sp":
                x += int(tok[1] * h)
        return x


def _random_tokens(rng, kind):
    if kind == "text":
        n = int(rng.integers(4, 8))
        return [("t", str(rng.choice(WORDS))) for _ in range(n)]
    if kind == "formula":
        toks = [("t", "R"), ("sub", "ab"), ("t", "-"), ("frac", "1", "2"), ("t", "g"), ("sub", "ab"),
                ("t", "R"), ("t", "="), ("t", "8"), ("t", "G"), ("t", "T"), ("sub", "ab")]
        return toks
    if kind == "indices":
        return [("t", "x"), ("sup", "a"), ("t", "V"), ("sub", "a"), ("t", "="), ("t", "g"), ("sub", "ab"),
                ("t", "x"), ("sup", "a"), ("t", "y"), ("sup", "b"), ("t", "+"), ("t", "C"), ("sup", "c"), ("sub", "ab")]
    if kind == "fraction":
        return [("t", "E"), ("t", "="), ("frac", "mc2", "1-v2"), ("t", "+"), ("frac", "dx", "dt"), ("t", "y")]
    raise ValueError(kind)


def make_page(kind: str = "kariert", fmt: str = "A4", ppm: float = 10.0, *, ink: str = "blue",
              grid_color: str = "lightblue", n_lines: int | None = None, line_pitch_mm: float | None = None,
              holes: bool = False, margin: bool | None = None, sketch: bool = False, side_note: bool = False,
              line_kinds: list[str] | None = None, seed: int = 0, char_mm: float = 3.2,
              paper_bgr=PAPER_BGR, top_mm: float = 25.0, left_mm: float | None = None,
              text_opacity: float | None = None) -> SynthPage:
    """Erzeugt eine flache (entzerrte) Notizseite mit Ground-Truth."""
    rng = np.random.default_rng(seed)
    wmm, hmm = A4_MM if fmt == "A4" else A5_MM
    W, H = int(round(wmm * ppm)), int(round(hmm * ppm))
    img = np.empty((H, W, 3), np.float32)
    img[:] = paper_bgr
    img += rng.normal(0, 1.5, (H, W, 1)).astype(np.float32)

    grid = np.zeros((H, W), np.uint8)
    lw = max(1, int(round(0.18 * ppm)))
    left_strip = int(round(18 * ppm)) if holes else 0
    gcol = GRID_COLORS[grid_color]
    if kind == "kariert":
        sp = 5.0 * ppm
        off = (W - left_strip) % sp / 2 + left_strip
        x = off
        while x < W:
            cv2.line(grid, (int(round(x)), 0), (int(round(x)), H - 1), 255, lw, cv2.LINE_AA)
            x += sp
        y = (H % sp) / 2
        while y < H:
            cv2.line(grid, (left_strip, int(round(y))), (W - 1, int(round(y))), 255, lw, cv2.LINE_AA)
            y += sp
    elif kind == "liniert":
        sp = (line_pitch_mm or 8.5) * ppm
        y = 30 * ppm
        while y < H - 10 * ppm:
            cv2.line(grid, (left_strip, int(round(y))), (W - 1, int(round(y))), 255, lw + 1, cv2.LINE_AA)
            y += sp
    if margin is None:
        margin = kind == "liniert"
    margin_x = None
    red = np.zeros((H, W), np.uint8)
    if margin:
        margin_x = (left_strip / ppm + 20.0) * ppm
        cv2.line(red, (int(margin_x), 0), (int(margin_x), H - 1), 255, max(2, lw + 1), cv2.LINE_AA)
    a = (grid.astype(np.float32) / 255.0)[..., None] * 0.85
    img = img * (1 - a) + np.array(gcol, np.float32) * a
    ar = (red.astype(np.float32) / 255.0)[..., None] * 0.9
    img = img * (1 - ar) + np.array((70, 60, 225), np.float32) * ar

    # Lochrand: 4 Löcher (80 mm Abstand) + Perforation
    hole_mask = np.zeros((H, W), np.uint8)
    hole_list = []
    if holes:
        r = 2.75 * ppm
        cx = 9.0 * ppm
        for k in (-1.5, -0.5, 0.5, 1.5):
            cy = H / 2 + k * 80 * ppm
            if 0 < cy < H:
                cv2.circle(hole_mask, (int(cx), int(cy)), int(r), 255, -1, cv2.LINE_AA)
                hole_list.append((cx, cy, r))
        px = int(15.5 * ppm)
        y = 0
        perf = np.zeros((H, W), np.uint8)
        while y < H:
            cv2.line(perf, (px, int(y)), (px, int(y + 0.8 * ppm)), 255, max(1, lw), cv2.LINE_AA)
            y += 2.0 * ppm
        ap = (perf.astype(np.float32) / 255.0)[..., None] * 0.6
        img = img * (1 - ap) + np.array((150, 150, 150), np.float32) * ap
        grid = np.maximum(grid, perf)
    grid = np.maximum(grid, red)

    # Text
    font_choices = [cv2.FONT_HERSHEY_SCRIPT_SIMPLEX, cv2.FONT_HERSHEY_SIMPLEX, cv2.FONT_HERSHEY_COMPLEX]
    font = int(font_choices[seed % len(font_choices)])
    target_cap = char_mm * ppm * 0.75
    _, ch1, _ = _text_w("H", font, 1.0, 2)
    scale = target_cap / ch1
    th = max(2, int(round(0.32 * ppm)))
    col = INK_COLORS[ink]
    opacity = text_opacity if text_opacity is not None else (0.75 if ink == "pencil" else 1.0)
    ink_layer = np.zeros((H, W), np.uint8)
    line_boxes, kinds_out = [], []
    if line_pitch_mm is None:
        line_pitch_mm = 8.5 if kind == "liniert" else 10.0
    pitch = line_pitch_mm * ppm
    if left_mm is None:
        left_mm = (left_strip / ppm) + (26.0 if margin else 15.0)
    x_left = int(left_mm * ppm)
    if line_kinds is None:
        n = n_lines if n_lines is not None else 8
        cycle = ["text", "formula", "indices", "fraction"]
        line_kinds = [cycle[i % 4] for i in range(n)]
    y_base = top_mm * ppm
    if kind == "liniert":  # auf die Linien schreiben
        y_base = 30 * ppm + pitch * max(1, round((top_mm * ppm - 30 * ppm) / pitch)) - 0.12 * pitch
    x_right_limit = W - int((60 if side_note else 12) * ppm)
    for lk in line_kinds:
        if y_base > H - 20 * ppm:
            break
        if lk == "skizze":
            sk_h = int(45 * ppm)
            y0 = int(y_base - 0.5 * pitch)
            x0 = x_left + int(10 * ppm)
            band = np.zeros((H, W), np.uint8)
            _draw_sketch(band, x0, y0, int(70 * ppm), sk_h, th, rng)
            ys, xs = np.nonzero(band)
            line_boxes.append((int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1))
            kinds_out.append("skizze")
            ink_layer = np.maximum(ink_layer, band)
            y_base += sk_h + pitch
            if kind == "liniert":
                y_base = 30 * ppm + pitch * math.ceil((y_base - 30 * ppm) / pitch) - 0.12 * pitch
            continue
        toks = _random_tokens(rng, lk)
        band = np.zeros((H, W), np.uint8)
        wr = _LineWriter(band, font, scale, th, rng)
        x_end = wr.write(toks, x_left + int(rng.integers(0, int(3 * ppm) + 1)), int(y_base))
        if x_end > x_right_limit:   # zu lang: abschneiden
            band[:, x_right_limit:] = 0
        ys, xs = np.nonzero(band)
        if len(xs):
            line_boxes.append((int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1))
            kinds_out.append("zeile")
            ink_layer = np.maximum(ink_layer, band)
        y_base += pitch * (1.5 if lk == "fraction" and kind != "liniert" else 1.0)
        if lk == "fraction" and kind == "liniert":
            y_base += pitch
    if side_note:
        band = np.zeros((H, W), np.uint8)
        sx = W - int(42 * ppm)
        sy = int(top_mm * ppm + 2 * pitch)
        wr = _LineWriter(band, font, scale * 0.8, max(2, th - 1), rng)
        wr.write([("t", "Neben"), ("t", "rechnung")], sx, sy)
        wr.write([("t", "a"), ("t", "="), ("t", "2b")], sx, int(sy + 0.8 * pitch))
        ys, xs = np.nonzero(band)
        line_boxes.append((int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1))
        kinds_out.append("rand")
        ink_layer = np.maximum(ink_layer, band)
    if sketch and "skizze" not in kinds_out:
        pass
    ai = (ink_layer.astype(np.float32) / 255.0)[..., None] * opacity
    img = img * (1 - ai) + np.array(col, np.float32) * ai
    img = np.clip(img, 0, 255).astype(np.uint8)
    ink_mask = (ink_layer > 127)
    cap_h = target_cap
    return SynthPage(image=img, ink_mask=ink_mask, grid_mask=grid > 100, hole_mask=hole_mask > 127,
                     line_boxes=line_boxes, line_kinds=kinds_out, ppm=ppm, kind=kind, fmt=fmt,
                     holes=hole_list, margin_x=margin_x, char_h=cap_h)


def _draw_sketch(mask, x0, y0, w, h, th, rng):
    """Raumzeitdiagramm: Achsen mit Pfeilen, Lichtkegel, Weltlinie."""
    ox, oy = x0 + w // 6, y0 + h - h // 8
    cv2.arrowedLine(mask, (ox, oy), (x0 + w, oy), 255, th, cv2.LINE_AA, tipLength=0.04)
    cv2.arrowedLine(mask, (ox, oy), (ox, y0), 255, th, cv2.LINE_AA, tipLength=0.04)
    cx = ox + w // 3
    cv2.line(mask, (cx - h // 2, oy - h // 2 - h // 3), (cx + h // 2, oy + h // 2 - h // 3 - h // 3), 255, th, cv2.LINE_AA)
    cv2.line(mask, (cx + h // 2, oy - h // 2 - h // 3), (cx - h // 2, oy + h // 2 - h // 3 - h // 3), 255, th, cv2.LINE_AA)
    pts = []
    for t in np.linspace(0, 1, 40):
        pts.append((int(ox + 0.3 * w + 0.15 * w * math.sin(3 * t)), int(oy - t * 0.9 * h)))
    cv2.polylines(mask, [np.array(pts, np.int32)], False, 255, th, cv2.LINE_AA)


def _background(kind, shape, rng):
    H, W = shape
    if kind == "wood":
        base = np.array((55, 95, 150), np.float32)
        yy = np.arange(H, dtype=np.float32)[:, None]
        xx = np.arange(W, dtype=np.float32)[None, :]
        stripes = 18 * np.sin(yy / 23.0 + 6 * np.sin(xx / 400.0)) + 8 * np.sin(yy / 7.0)
        bg = base[None, None, :] + stripes[..., None] * np.array((0.5, 0.8, 1.0), np.float32)
    elif kind == "dark":
        bg = np.full((H, W, 3), (42, 40, 45), np.float32)
    elif kind == "gray":
        bg = np.full((H, W, 3), (150, 152, 150), np.float32)
    else:
        raise ValueError(kind)
    bg += rng.normal(0, 4, (H, W, 1)).astype(np.float32)
    return bg


def make_photo(page: SynthPage | np.ndarray, *, canvas=(3000, 4000), page_frac=0.82, persp=0.05,
               rot_deg=0.0, background="wood", shadow=0.0, blur=0.0, gain=1.0, noise=2.0,
               seed=0, jpeg_quality=None, center=(0.5, 0.5), hole_fill=None):
    """Simuliert ein Handyfoto der Seite. Rückgabe: (foto_bgr, H_seite_nach_foto, ecken_im_foto)."""
    rng = np.random.default_rng(seed + 1000)
    src = page.image if isinstance(page, SynthPage) else page
    holes = page.hole_mask if isinstance(page, SynthPage) else np.zeros(src.shape[:2], bool)
    Hp, Wp = src.shape[:2]
    CW, CH = canvas
    a = math.radians(rot_deg)
    R = np.array([[math.cos(a), -math.sin(a)], [math.sin(a), math.cos(a)]])
    # Skalierung so, dass das gedrehte Blatt page_frac der Bildfläche (Bounding-Box) einnimmt
    bw = abs(Wp * math.cos(a)) + abs(Hp * math.sin(a))
    bh = abs(Wp * math.sin(a)) + abs(Hp * math.cos(a))
    s = page_frac * min(CW / bw, CH / bh)
    w, h = Wp * s, Hp * s
    cx, cy = CW * center[0], CH * center[1]
    corners = np.array([[-w / 2, -h / 2], [w / 2, -h / 2], [w / 2, h / 2], [-w / 2, h / 2]], np.float64)
    corners = corners @ R.T
    corners += rng.uniform(-persp, persp, (4, 2)) * w
    corners += (cx, cy)
    src_c = np.array([[0, 0], [Wp, 0], [Wp, Hp], [0, Hp]], np.float32)
    Hm = cv2.getPerspectiveTransform(src_c, corners.astype(np.float32))
    bg = _background(background, (CH, CW), rng)
    warped = cv2.warpPerspective(src, Hm, (CW, CH), flags=cv2.INTER_AREA if s < 0.8 else cv2.INTER_LINEAR)
    pm = np.full((Hp, Wp), 255, np.uint8)
    pm[holes] = 0
    m = cv2.warpPerspective(pm, Hm, (CW, CH), flags=cv2.INTER_LINEAR).astype(np.float32)[..., None] / 255.0
    out = bg * (1 - m) + warped.astype(np.float32) * m
    if hole_fill is not None:
        hm = cv2.warpPerspective(holes.astype(np.uint8) * 255, Hm, (CW, CH)).astype(np.float32)[..., None] / 255
        out = out * (1 - hm) + np.array(hole_fill, np.float32) * hm
    if shadow > 0:
        yy, xx = np.mgrid[0:CH, 0:CW].astype(np.float32)
        ramp = np.clip((xx / CW * 0.9 + yy / CH * 0.4 - 0.25), 0, 1)
        out *= (1 - shadow * ramp)[..., None]
    out *= gain
    if blur > 0:
        out = cv2.GaussianBlur(out, (0, 0), blur)
    if noise > 0:
        out += rng.normal(0, noise, out.shape).astype(np.float32)
    out = np.clip(out, 0, 255).astype(np.uint8)
    if jpeg_quality:
        ok, buf = cv2.imencode(".jpg", out, [cv2.IMWRITE_JPEG_QUALITY, int(jpeg_quality)])
        out = cv2.imdecode(buf, cv2.IMREAD_COLOR)
    return out, Hm, corners


def degrade(img: np.ndarray, *, blur=0.0, gain=1.0, noise=0.0, seed=0) -> np.ndarray:
    """Unschärfe/Dunkelheit/Rauschen auf ein vorhandenes Bild anwenden."""
    rng = np.random.default_rng(seed)
    out = img.astype(np.float32)
    if blur > 0:
        out = cv2.GaussianBlur(out, (0, 0), blur)
    out *= gain
    if noise > 0:
        out += rng.normal(0, noise, out.shape).astype(np.float32)
    return np.clip(out, 0, 255).astype(np.uint8)


def box_iou(a, b) -> float:
    ix0, iy0 = max(a[0], b[0]), max(a[1], b[1])
    ix1, iy1 = min(a[2], b[2]), min(a[3], b[3])
    iw, ih = max(0, ix1 - ix0), max(0, iy1 - iy0)
    inter = iw * ih
    ua = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / ua if ua > 0 else 0.0


def box_contains(outer, inner, tol=0) -> bool:
    return (outer[0] - tol <= inner[0] and outer[1] - tol <= inner[1]
            and outer[2] + tol >= inner[2] and outer[3] + tol >= inner[3])
