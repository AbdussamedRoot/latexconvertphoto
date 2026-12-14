"""Formel-Komposition: LaTeX -> Glyph-Layout (matplotlib.mathtext) -> Handschrift.

Ablauf:
1. ``mathtext_layout``: matplotlib setzt die Formel (Fontset STIX); wir lesen je Glyph
   Zeichen, Schriftgröße (-> Index-Ebene) und Tinten-Bounding-Box sowie die Rechtecke
   (Bruchstriche, Wurzelbalken, Überstriche). Einheiten: x-Höhe = 1, y nach unten,
   Grundlinie y = 0.
2. ``compose_formula``: jedes Glyph wird durch eine handgeschriebene Instanz desselben
   Symbols ersetzt (Neigung/Größe/Lage leicht variiert, pro Schreiber konsistent),
   Hoch-/Tiefstellungen verkleinert (``index_tightness``), Überlappungen durch einen
   Nachfluss-Schritt beseitigt, Rechtecke als handgezogene Linien gezeichnet.
3. ``render_formula_ink``: Striche mit Stift-Simulation rendern -> ``InkImage``.

Fehlt ein Symbol in der Bank -> ``MissingSymbolError`` (Formel dann nicht verwenden).
"""
from __future__ import annotations

import functools
import math
import re
from dataclasses import dataclass, field
from typing import Optional, Sequence

import numpy as np

from .render import InkImage, Pen, make_pen, render_ink
from .symbols import SYNTHETIC_SYMBOLS, Glyph, MissingSymbolError, SymbolBank, get_bank
from .writer import Writer, deform_glyph, dot_stroke, hand_line, map_strokes

FONTSET = "stix"
_FS = 100.0  # Schriftgröße beim Setzen (pt == px bei 72 dpi)

# ---------------------------------------------------------------------------
# Zeichen -> Symbolbank-Label
# ---------------------------------------------------------------------------

_SPECIAL = {
    "\u2212": "-", "\u2217": "*", "\u2032": "\\prime", "'": "\\prime",
    "\u0307": "\\dot", "\u02d9": "\\dot", "\u0302": "\\hat", "\u005e": "\\hat", "\u02c6": "\\hat",
    "\u20d7": "\\vec", "\u0303": "\\tilde", "\u02dc": "\\tilde", "\u0304": "\\bar", "\u00af": "\\bar",
    "\u03b5": "\\epsilon", "\u03f5": "\\epsilon", "\u22c5": "\\cdot", "\u00b7": "\\cdot",
    "\u2219": "\\cdot", "\u2026": "\\ldots", "{": "\\{", "}": "\\}", "\u2016": "\\|",
    "\u2225": "\\|", "\u2223": "|", "\u27e8": "\\langle", "\u27e9": "\\rangle", "\u2329": "\\langle",
    "\u232a": "\\rangle", "\u2192": "\\rightarrow", "\u2190": "\\leftarrow",
    "\u2194": "\\leftrightarrow", "\u21d2": "\\Rightarrow", "\u21d4": "\\Leftrightarrow",
    "\u27f6": "\\longrightarrow", "\u21a6": "\\mapsto", "\u2264": "\\le", "\u2265": "\\ge",
    "\u2260": "\\ne", "\u2248": "\\approx", "\u2261": "\\equiv", "\u223c": "\\sim", "\u2243": "\\simeq",
    "\u2245": "\\cong", "\u221d": "\\propto", "\u2202": "\\partial", "\u2207": "\\nabla",
    "\u221e": "\\infty", "\u210f": "\\hbar", "\u2208": "\\in", "\u2209": "\\notin", "\u220b": "\\ni",
    "\u00d7": "\\times", "\u00b1": "\\pm", "\u2213": "\\mp", "\u2297": "\\otimes", "\u2295": "\\oplus",
    "\u2299": "\\odot", "\u2296": "\\ominus", "\u2227": "\\wedge", "\u2228": "\\vee",
    "\u2020": "\\dagger", "\u2218": "\\circ", "\u2022": "\\bullet", "\u22a5": "\\perp",
    "\u222b": "\\int", "\u222c": "\\iint", "\u222e": "\\oint", "\u2211": "\\sum", "\u220f": "\\prod",
    "\u221a": "\\sqrt", "\u00f7": "\\div", "\u2200": "\\forall", "\u2203": "\\exists",
    "\u2205": "\\emptyset", "\u2229": "\\cap", "\u222a": "\\cup", "\u2282": "\\subset",
    "\u2286": "\\subseteq", "\u2283": "\\supset", "\u226a": "\\ll", "\u226b": "\\gg",
    "\u2220": "\\angle", "\u22a4": "\\top", "\u22a2": "\\vdash", "\u00ac": "\\neg",
    "\u2135": "\\aleph", "\u2216": "\\backslash", "\u22ee": "\\vdots", "\u2195": "\\updownarrow",
    "\u03d5": "\\phi", "\u03c6": "\\varphi", "\u03d1": "\\vartheta", "\u03c2": "\\varsigma",
    "\u03d6": "\\varpi", "\u2113": "\\ell", "\u22c6": "\\star", "\u2605": "\\star",
}


@functools.lru_cache(maxsize=1)
def _greek_map() -> dict[str, str]:
    from matplotlib._mathtext_data import tex2uni

    names: dict[str, list[str]] = {}
    for name, cp in tex2uni.items():
        names.setdefault(chr(cp), []).append(name)
    out: dict[str, str] = {}
    for ch, nm in names.items():
        o = ord(ch)
        if 0x391 <= o <= 0x3c9:  # griechische Buchstaben
            nm = sorted(nm, key=lambda s: (s.startswith("var"), len(s)))
            out[ch] = "\\" + nm[0]
    return out


def char_to_label(ch: str) -> str:
    """Unicode-Zeichen aus dem mathtext-Layout -> LaTeX-Label der Symbolbank."""
    if ch in _SPECIAL:
        return _SPECIAL[ch]
    g = _greek_map()
    if ch in g:
        return g[ch]
    return ch


# ---------------------------------------------------------------------------
# Layout über matplotlib.mathtext
# ---------------------------------------------------------------------------

@dataclass
class LGlyph:
    label: str
    char: str
    box: tuple[float, float, float, float]   # Tinten-BBox (x0, y0, x1, y1), y nach unten
    origin: tuple[float, float]              # Glyph-Ursprung (auf seiner Grundlinie)
    scale: float                             # Schriftgröße relativ zur Grundgröße
    level: int                               # 0 = Grundgröße, 1 = Index, 2 = Index im Index


@dataclass
class LRect:
    box: tuple[float, float, float, float]
    kind: str = "linie"                      # 'linie' (Bruch/Überstrich) | 'wurzel'


@dataclass
class Layout:
    latex: str
    glyphs: list[LGlyph]
    rects: list[LRect]
    width: float
    ascent: float                            # über der Grundlinie (positiv)
    descent: float                           # unter der Grundlinie (positiv)


def prepare_for_mathtext(latex: str) -> str:
    """Normalisiertes LaTeX -> mathtext-taugliches LaTeX (Brüche im Display-Stil)."""
    s = latex.strip()
    s = re.sub(r"\\boxed\s*", "", s)
    s = re.sub(r"\\(d|t)?frac(?![a-zA-Z])", r"\\dfrac", s)
    s = s.replace("\\varepsilon", "\\epsilon")
    s = s.replace("\\lbrace", "\\{").replace("\\rbrace", "\\}")
    s = s.replace("\\to ", "\\rightarrow ").replace("\\to}", "\\rightarrow}")
    s = re.sub(r"\\to(?![a-zA-Z])", r"\\rightarrow", s)
    return s


@functools.lru_cache(maxsize=1)
def _parser_and_fonts():
    from matplotlib import _mathtext
    from matplotlib.font_manager import FontProperties

    try:
        from matplotlib.ft2font import LoadFlags
        flags = LoadFlags.NO_HINTING
    except Exception:  # ältere matplotlib-Versionen
        from matplotlib.ft2font import LOAD_NO_HINTING as flags  # type: ignore
    prop = FontProperties(size=_FS, math_fontfamily=FONTSET)
    fonts = {"stix": _mathtext.StixFonts, "dejavusans": _mathtext.DejaVuSansFonts,
             "cm": _mathtext.BakomaFonts}[FONTSET](prop, flags)
    return _mathtext, _mathtext.Parser(), fonts


def _raw_layout(latex_mt: str):
    _mt, parser, fonts = _parser_and_fonts()
    box = parser.parse("$" + latex_mt + "$", fonts, _FS, 72)
    out = _mt.ship(box)
    return out, box


@functools.lru_cache(maxsize=1)
def _xheight_units() -> float:
    out, box = _raw_layout("x")
    ox, oy, info = out.glyphs[0]
    return float(info.metrics.ymax - info.metrics.ymin)


@functools.lru_cache(maxsize=4096)
def mathtext_layout(latex: str) -> Layout:
    """Formel setzen; Einheiten: x-Höhe = 1, Grundlinie y = 0, y nach unten."""
    s = prepare_for_mathtext(latex)
    out, box = _raw_layout(s)
    xh = _xheight_units()
    base_y = float(box.height)
    glyphs: list[LGlyph] = []
    for ox, oy, info in out.glyphs:
        num = info.num
        ch = chr(num) if isinstance(num, int) else str(num)
        m = info.metrics
        x0 = (ox + m.xmin) / xh
        x1 = (ox + m.xmax) / xh
        y0 = (oy - m.ymax - base_y) / xh
        y1 = (oy - m.ymin - base_y) / xh
        scale = float(info.fontsize) / _FS
        level = int(round(math.log(max(scale, 1e-3)) / math.log(0.7))) if scale < 0.95 else 0
        level = max(0, min(2, level))
        lab = char_to_label(ch)
        if ch == "0" and "Cmsy" in str(getattr(info, "postscript_name", "")):
            lab = "\\prime"
        glyphs.append(LGlyph(label=lab, char=ch, box=(x0, y0, x1, y1),
                             origin=(ox / xh, (oy - base_y) / xh), scale=scale, level=level))
    rects: list[LRect] = []
    for r in out.rects:
        x, y, w, h = r
        rects.append(LRect(box=(x / xh, (y - base_y) / xh, (x + w) / xh, (y + h - base_y) / xh)))
    # Wurzelbalken erkennen: Rechteck beginnt am rechten oberen Ende eines Wurzelzeichens
    for rc in rects:
        for g in glyphs:
            if g.label == "\\sqrt":
                gx0, gy0, gx1, gy1 = g.box
                if abs(rc.box[0] - gx1) < 0.6 and abs(rc.box[1] - gy0) < 0.6:
                    rc.kind = "wurzel"
    if glyphs or rects:
        all_y0 = [g.box[1] for g in glyphs] + [r.box[1] for r in rects]
        all_y1 = [g.box[3] for g in glyphs] + [r.box[3] for r in rects]
        all_x1 = [g.box[2] for g in glyphs] + [r.box[2] for r in rects]
        ascent = max(0.0, -min(all_y0))
        descent = max(0.0, max(all_y1))
        width = max(all_x1)
    else:
        ascent = descent = width = 0.0
    return Layout(latex=latex, glyphs=glyphs, rects=rects, width=width, ascent=ascent, descent=descent)


def layout_metrics(latex: str) -> dict:
    """Breite/Höhe des gesetzten Ausdrucks in x-Höhen (für die Auswahl echter Ausdrücke)."""
    lay = mathtext_layout(latex)
    return {"width": lay.width, "height": lay.ascent + lay.descent, "ascent": lay.ascent,
            "descent": lay.descent}


def required_symbols(latex: str) -> set[str]:
    """Alle Symbolbank-Labels, die eine Formel braucht."""
    lay = mathtext_layout(latex)
    return {g.label for g in lay.glyphs}


def missing_symbols(latex: str, bank: Optional[SymbolBank] = None) -> set[str]:
    bank = bank or get_bank()
    req = required_symbols(latex)
    return {s for s in req if s not in bank and s not in SYNTHETIC_SYMBOLS and s != "\\bar"
            and s != "\\ldots"}


# ---------------------------------------------------------------------------
# Komposition
# ---------------------------------------------------------------------------

FLAT = {"-", "=", "\\rightarrow", "\\leftarrow", "\\leftrightarrow", "\\Rightarrow", "\\Leftrightarrow",
        "\\mapsto", "\\longrightarrow", "\\sim", "\\approx", "\\equiv", "\\simeq", "\\cong",
        "\\hat", "\\tilde", "\\vec", "\\iff"}
DOTS = {".", "\\cdot", "\\dot", "\\ldotp"}
BIG = {"\\int", "\\oint", "\\iint", "\\sum", "\\prod"}


@dataclass
class PlacedGlyph:
    label: str
    box: tuple[float, float, float, float]   # px, y nach unten, Grundlinie y = 0
    level: int
    n_strokes: int = 0


@dataclass
class FormulaInk:
    """Vektor-Ergebnis einer komponierten Formel (Pixel, Grundlinie bei y = 0)."""

    latex: str
    strokes: list[np.ndarray]
    glyphs: list[PlacedGlyph]
    bbox: tuple[float, float, float, float]
    x_height: float
    equals_x: list[float] = field(default_factory=list)   # x-Mitte der '=' auf Ebene 0

    def translated(self, dx: float, dy: float) -> "FormulaInk":
        return FormulaInk(
            latex=self.latex,
            strokes=[s + [dx, dy] for s in self.strokes],
            glyphs=[PlacedGlyph(g.label, (g.box[0] + dx, g.box[1] + dy, g.box[2] + dx, g.box[3] + dy),
                                g.level, g.n_strokes) for g in self.glyphs],
            bbox=(self.bbox[0] + dx, self.bbox[1] + dy, self.bbox[2] + dx, self.bbox[3] + dy),
            x_height=self.x_height,
            equals_x=[x + dx for x in self.equals_x],
        )


def _vert_overlap(a, b) -> float:
    return min(a[3], b[3]) - max(a[1], b[1])


def _nucleus_index(glyphs: Sequence[LGlyph], i: int) -> Optional[int]:
    """Basis-Glyph eines Index: nächstes Glyph links mit kleinerer Ebene."""
    g = glyphs[i]
    best, bestd = None, 1e9
    for j, h in enumerate(glyphs):
        if h.level >= g.level or j == i:
            continue
        if h.box[0] > g.box[0] + 0.05:
            continue
        d = g.box[0] - h.box[2]
        if -1.0 < d < 1.6 and abs(d) < bestd:
            best, bestd = j, abs(d)
    return best


def _fit_sqrt(strokes, bb, hook_box, bar_x1, bar_y) -> list[np.ndarray]:
    """Handgeschriebenes Wurzelzeichen (mit Balken) auf Haken-Box + Balken strecken."""
    sx0, sy0, sx1, sy1 = bb
    w = max(sx1 - sx0, 1e-6)
    h = max(sy1 - sy0, 1e-6)
    allp = np.vstack(strokes)
    top = allp[:, 1] <= sy0 + 0.18 * h
    # Ecke: linkester Punkt nahe der Oberkante (Beginn des Balkens)
    cand = allp[top]
    xc = float(cand[:, 0].min()) if len(cand) else sx0 + 0.3 * w
    xc = min(max(xc, sx0 + 0.15 * w), sx0 + 0.75 * w)
    hx0, hy0, hx1, hy1 = hook_box
    hook_w = max(hx1 - hx0, 1e-6)
    tx_c = hx0 + hook_w * 0.92          # Ecke im Ziel
    bar_end = max(bar_x1, tx_c + hook_w * 0.5)
    ay = (hy1 - bar_y) / h
    out = []
    for s in strokes:
        q = np.empty_like(s)
        x = s[:, 0]
        left = x <= xc
        q[:, 0] = np.where(left, hx0 + (x - sx0) / max(xc - sx0, 1e-6) * (tx_c - hx0),
                           tx_c + (x - xc) / max(sx1 - xc, 1e-6) * (bar_end - tx_c))
        q[:, 1] = bar_y + (s[:, 1] - sy0) * ay
        out.append(q)
    return out


def compose_formula(latex: str, x_height_px: float, rng: np.random.Generator,
                    writer: Optional[Writer] = None, index_tightness: float = 0.0,
                    bank: Optional[SymbolBank] = None, pen_width_px: float = 4.0) -> FormulaInk:
    """Formel aus handgeschriebenen Einzelglyphen komponieren (Vektor, Pixel).

    Wirft ``MissingSymbolError``, wenn ein Symbol in der Bank fehlt.
    """
    bank = bank or get_bank()
    writer = writer or Writer.random(rng)
    lay = mathtext_layout(latex)
    miss = missing_symbols(latex, bank)
    if miss:
        raise MissingSymbolError(miss, latex)
    t = float(np.clip(index_tightness, 0.0, 1.0))
    xh = float(x_height_px)
    gl = list(lay.glyphs)
    n = len(gl)

    # --- 1) Ziel-Boxen in Layout-Einheiten (Spreizung, Index-Verkleinerung) ----------
    sp = writer.spread
    boxes = []
    for g in gl:
        x0, y0, x1, y1 = g.box
        cx = (x0 + x1) / 2 * sp
        hw = (x1 - x0) / 2
        boxes.append([cx - hw, y0, cx + hw, y1])
    nuclei = [(_nucleus_index(gl, i) if gl[i].level > 0 else None) for i in range(n)]
    for i, g in enumerate(gl):
        if g.label == "\\prime":
            # Striche sind im Font winzig; handschriftlich deutlicher und länger
            x0, y0, x1, y1 = boxes[i]
            hh = max(y1 - y0, 0.62)
            boxes[i] = [x0 + 0.04, y0 - 0.12, x1 + 0.04, y0 - 0.12 + hh]
            continue
        if g.level == 0 or g.label in DOTS and g.label != ".":
            continue
        j = nuclei[i]
        x0, y0, x1, y1 = boxes[i]
        m = writer.script_scale * (1.0 - 0.33 * t)
        if g.level >= 2:
            m *= 0.95
        # Grundlinie des Index relativ zur Basis
        oy = g.origin[1]
        base_oy = gl[j].origin[1] if j is not None else 0.0
        dy = oy - base_oy
        dy_new = dy * (1.0 - 0.30 * t) + (writer.script_drop if dy > 0 else -writer.script_drop)
        new_oy = base_oy + dy_new
        # um den linken Grundlinienpunkt skalieren
        ax = x0
        boxes[i] = [ax + (x0 - ax) * m, new_oy + (y0 - oy) * m, ax + (x1 - ax) * m, new_oy + (y1 - oy) * m]

    # --- 2) Glyph-Instanzen wählen, verformen, Breite bestimmen ------------------------
    inst: list[Optional[tuple[list[np.ndarray], tuple]]] = [None] * n
    widths = [0.0] * n
    for i, g in enumerate(gl):
        x0, y0, x1, y1 = boxes[i]
        bw, bh = x1 - x0, y1 - y0
        lab = g.label
        if lab in DOTS or lab in ("\\bar", "\\ldots"):
            widths[i] = bw
            continue
        glyph = writer.pick(lab, rng, bank)
        st, bb = deform_glyph(glyph, writer, rng, shear=lab not in FLAT and lab != "\\sqrt")
        gw, gh = bb[2] - bb[0], bb[3] - bb[1]
        inst[i] = (st, bb)
        if lab in FLAT:
            widths[i] = bw * rng.uniform(0.95, 1.12)
        elif lab == "\\sqrt":
            widths[i] = bw
        else:
            s = bh / max(gh, 1e-6)
            natural = gw * s
            if lab in BIG:
                natural *= 1.05
            f = float(np.clip((bw / max(natural, 1e-6)) ** 0.5, 0.82, 1.22))
            widths[i] = natural * f

    # --- 3) Nachfluss: Überlappungen vermeiden, Indizes ggf. an die Basis ziehen ------
    # Rechtecke (Bruchstriche, Wurzelbalken) nehmen als Hindernisse teil.
    nr = len(lay.rects)
    rinfo = []
    for r in lay.rects:
        rx0, ry0, rx1, ry1 = r.box
        rx0, rx1 = rx0 * sp, rx1 * sp
        yc = (ry0 + ry1) / 2
        cov = {i for i in range(n) if rx0 - 0.05 <= (boxes[i][0] + boxes[i][2]) / 2 <= rx1 + 0.05
               and gl[i].label != "\\sqrt"}
        own = {i for i in range(n) if gl[i].label == "\\sqrt" and abs(boxes[i][2] - rx0) < 0.8}
        rinfo.append({"x0": rx0, "x1": rx1, "yc": yc, "cov": cov, "own": own, "box": None})
    items = [(boxes[i][0], 0, i) for i in range(n)] + [(rinfo[k]["x0"], 1, k) for k in range(nr)]
    items.sort(key=lambda t: (t[0], t[1]))
    newb: list[Optional[list[float]]] = [None] * n
    shift = 0.0
    placed: list[int] = []
    placed_r: list[int] = []
    band = 0.16
    for _, kind, idx in items:
        if kind == 1:
            ri = rinfo[idx]
            x0r = ri["x0"] + shift
            need = -1e9
            for j in placed:
                if j in ri["cov"] or j in ri["own"]:
                    continue
                b = newb[j]
                if min(b[3], ri["yc"] + band) - max(b[1], ri["yc"] - band) > 0:
                    need = max(need, b[2] + writer.glyph_gap + 0.18)
            if need > x0r:
                shift += need - x0r
                x0r = need
            ri["box"] = [x0r, ri["yc"] - band, x0r + 0.01, ri["yc"] + band]
            placed_r.append(idx)
            continue
        i = idx
        x0, y0, x1, y1 = boxes[i]
        cx = (x0 + x1) / 2 + shift
        w = widths[i]
        nb = [cx - w / 2, y0, cx + w / 2, y1]
        lvl = gl[i].level
        need = -1e9
        for j in placed:
            b = newb[j]
            ov = _vert_overlap(b, nb)
            minh = min(b[3] - b[1], nb[3] - nb[1])
            if ov <= 0.12 * max(minh, 0.25):
                continue
            if gl[j].level != lvl:
                gap = writer.script_gap * (1.0 - t) - 0.02 * t
            else:
                gap = writer.glyph_gap * (0.7 if lvl > 0 else 1.0) * (1.0 - 0.35 * t)
            if gl[i].label in DOTS or gl[j].label in DOTS:
                gap *= 0.6
            need = max(need, b[2] + gap)
        for k in placed_r:
            ri = rinfo[k]
            if i in ri["cov"] or i in ri["own"]:
                continue
            b = ri["box"]
            if min(b[3], nb[3]) - max(b[1], nb[1]) > 0:
                need = max(need, b[2] + writer.glyph_gap + 0.18)
        # Indizes bei Enge an die Basis heranziehen
        j = nuclei[i]
        if t > 0 and j is not None and newb[j] is not None:
            target = newb[j][2] + writer.script_gap * (1.0 - t) - 0.02 * t
            if nb[0] > target:
                pull = (nb[0] - target) * t
                nb[0] -= pull
                nb[2] -= pull
                shift -= pull
        if need > nb[0]:
            d = need - nb[0]
            nb[0] += d
            nb[2] += d
            shift += d
        newb[i] = nb
        placed.append(i)
        for k in placed_r:
            ri = rinfo[k]
            if i in ri["cov"]:
                ri["box"][0] = min(ri["box"][0], nb[0])
                ri["box"][2] = max(ri["box"][2], nb[2])

    # --- 4) Rechtecke an neue Glyph-Lagen anpassen -------------------------------------
    rect_specs = []
    for r, ri in zip(lay.rects, rinfo):
        if ri["box"] is None:
            continue
        rect_specs.append((r, ri["box"][0], ri["box"][2], ri["yc"]))

    # --- 5) Striche erzeugen (Pixel) ---------------------------------------------------
    strokes: list[np.ndarray] = []
    placed_glyphs: list[PlacedGlyph] = []
    slope = rng.normal(0.0, 0.006)
    wob_a = writer.wobble_amp * 0.5
    wob_p = writer.wobble_period
    wob_phase = rng.uniform(0, 2 * math.pi)

    def ydrift(xl: float) -> float:
        return slope * xl + wob_a * math.sin(2 * math.pi * xl / wob_p + wob_phase)

    sqrt_rects = [rs for rs in rect_specs if rs[0].kind == "wurzel"]
    equals_x: list[float] = []
    for i, g in enumerate(gl):
        x0, y0, x1, y1 = newb[i]
        lab = g.label
        cxl = (x0 + x1) / 2
        dyl = ydrift(cxl) + rng.normal(0, writer.baseline_jitter) * (0.6 if g.level else 1.0)
        sj = 1.0 + rng.normal(0, writer.size_jitter)
        if lab in DOTS:
            cyl = (y0 + y1) / 2 + dyl
            st = [dot_stroke(cxl * xh, cyl * xh, pen_width_px, rng)]
        elif lab == "\\ldots":
            st = [dot_stroke((x0 + (x1 - x0) * k / 2) * xh, (y1 - 0.05 + dyl) * xh, pen_width_px, rng)
                  for k in range(3)]
        elif lab == "\\bar":
            yl = (y0 + y1) / 2 + dyl
            st = [hand_line(x0 * xh, yl * xh, x1 * xh, yl * xh, rng, wobble=0.4)]
        elif lab == "\\sqrt":
            s0, bb = inst[i]
            # Balken dieses Wurzelzeichens finden
            bar_x1, bar_y = x1 + 1.0, y0
            for (r, nx0, nx1, ycen) in sqrt_rects:
                if abs(r.box[0] * sp - boxes[i][2]) < 1.0:
                    bar_x1 = nx1 + 0.12
                    bar_y = ycen - 0.12
                    break
            hook = (x0 * xh, (y0 + dyl) * xh, x1 * xh, (y1 + dyl) * xh)
            st = _fit_sqrt(s0, bb, hook, bar_x1 * xh, (bar_y + dyl) * xh)
        else:
            s0, bb = inst[i]
            gw, gh = bb[2] - bb[0], bb[3] - bb[1]
            bw, bh = x1 - x0, y1 - y0
            if lab in FLAT:
                if lab in ("-",):
                    h_t = min(gh * (bw / max(gw, 1e-6)), 0.35)
                    h_t = max(h_t, 0.03)
                elif lab in ("\\hat", "\\tilde", "\\vec"):
                    h_t = float(np.clip(gh * (bw / max(gw, 1e-6)), 0.25 * bh, 1.6 * bh))
                else:
                    h_t = float(np.clip(gh * (bw / max(gw, 1e-6)), 0.65 * bh, 1.5 * bh))
                cy = (y0 + y1) / 2 + dyl
                tb = (x0, cy - h_t / 2, x1, cy + h_t / 2)
            else:
                th = bh * sj
                tw = (x1 - x0) * sj
                cx = cxl
                if abs(g.box[3] - g.origin[1]) < 0.12 or lab in BIG:
                    yb = y1 + dyl
                    tb = (cx - tw / 2, yb - th, cx + tw / 2, yb)
                else:
                    cy = (y0 + y1) / 2 + dyl
                    tb = (cx - tw / 2, cy - th / 2, cx + tw / 2, cy + th / 2)
                if lab in BIG:
                    # große Operatoren etwas höher schreiben
                    ext = 0.18 * (tb[3] - tb[1])
                    tb = (tb[0], tb[1] - ext, tb[2], tb[3] + ext * 0.6)
            tbp = (tb[0] * xh, tb[1] * xh, tb[2] * xh, tb[3] * xh)
            st = map_strokes(s0, bb, tbp)
        strokes.extend(st)
        pts = np.vstack(st)
        gb = (float(pts[:, 0].min()), float(pts[:, 1].min()), float(pts[:, 0].max()), float(pts[:, 1].max()))
        placed_glyphs.append(PlacedGlyph(lab, gb, g.level, len(st)))
        if lab == "=" and g.level == 0:
            equals_x.append((gb[0] + gb[2]) / 2)

    for (r, nx0, nx1, ycen) in rect_specs:
        if r.kind == "wurzel":
            continue
        ov = 0.06 + 0.04 * rng.random()
        yl = ycen + ydrift((nx0 + nx1) / 2)
        line = hand_line((nx0 - ov) * xh, yl * xh, (nx1 + ov) * xh, yl * xh, rng, wobble=0.5)
        strokes.append(line)
        placed_glyphs.append(PlacedGlyph("\\frac" if r.kind == "linie" else "\\overline",
                                         (float(line[:, 0].min()), float(line[:, 1].min()),
                                          float(line[:, 0].max()), float(line[:, 1].max())), 0, 1))

    # an x = 0 ausrichten
    if strokes:
        allp = np.vstack(strokes)
        minx = float(allp[:, 0].min())
    else:
        minx = 0.0
    strokes = [s - [minx, 0.0] for s in strokes]
    placed_glyphs = [PlacedGlyph(p.label, (p.box[0] - minx, p.box[1], p.box[2] - minx, p.box[3]), p.level,
                                 p.n_strokes) for p in placed_glyphs]
    equals_x = [x - minx for x in equals_x]
    if strokes:
        allp = np.vstack(strokes)
        bbox = (float(allp[:, 0].min()), float(allp[:, 1].min()), float(allp[:, 0].max()), float(allp[:, 1].max()))
    else:
        bbox = (0.0, 0.0, 0.0, 0.0)
    return FormulaInk(latex=latex, strokes=strokes, glyphs=placed_glyphs, bbox=bbox, x_height=xh,
                      equals_x=equals_x)


def render_formula_ink(latex: str, x_height_px: float, rng: np.random.Generator, **style) -> InkImage:
    """LaTeX -> gerenderte Handschrift (Deckkraft-Maske + Farbe).

    ``style``: ``writer`` (Writer), ``pen`` (Pen) oder ``ink`` ('blau'|'schwarz'|'bleistift'),
    ``px_per_mm`` (für Stiftbreite, Standard 12), ``index_tightness`` (0..1), ``supersample``.
    """
    writer = style.get("writer") or Writer.random(rng)
    pen = style.get("pen")
    if pen is None:
        pen = make_pen(style.get("ink", "blau"), float(style.get("px_per_mm", 12.0)), rng)
    fi = compose_formula(latex, x_height_px, rng, writer=writer,
                         index_tightness=float(style.get("index_tightness", 0.0)),
                         pen_width_px=pen.width_px)
    img = render_ink(fi.strokes, pen, rng, supersample=int(style.get("supersample", 3)))
    img.meta = {"latex": latex, "glyphs": [(g.label, g.box, g.level) for g in fi.glyphs],
                "x_height": x_height_px, "equals_x": fi.equals_x}
    return img
