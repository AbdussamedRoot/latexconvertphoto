"""Seite komponieren: Inhalte zeilenweise aufs Papier, rendern, Foto simulieren.

Öffentliche API (siehe auch ``synth/__init__.py``):

- ``PageSpec`` – alle Parameter einer Seite (Papier, Stift, Inhalte, Effekte).
- ``make_page(spec) -> (foto_bgr, gt)`` – Foto + Ground-Truth-Dict.
- ``write_sample(out_dir, sample_id, photo, gt)`` – ``.jpg`` + ``.tex`` + ``.json``.
- ``gt_to_tex(gt)`` – natürliches LaTeX aus dem Ground-Truth-Dict.
- ``make_line_dataset(out_dir, n, seed)`` – einzelne Formelzeilen + ``labels.jsonl``.
"""
from __future__ import annotations

import json
import math
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Optional, Sequence, Union

import cv2
import numpy as np

from .compose import FormulaInk, compose_formula, layout_metrics
from .content import get_pools
from .paper import Paper, PaperSpec, make_paper, make_paper_patch
from .photo import PhotoEffects, simulate_photo
from .render import Pen, grain_field, make_pen, render_strokes, strokes_bounds
from .symbols import Expression, MissingSymbolError, get_bank
from .text import TextInk, compose_text_line, wrap_text
from .writer import Writer, hand_line

GENERATOR = "notiz2paper.synth 0.1"
LIZENZ = ("Handschrift abgeleitet aus MathWriting (Google, 2024), CC BY-NC-SA 4.0, "
          "https://github.com/google-research/google-research/tree/master/mathwriting")


# ---------------------------------------------------------------------------
# Spezifikation
# ---------------------------------------------------------------------------

@dataclass
class PageSpec:
    """Parameter einer synthetischen Seite.

    Inhalte entweder explizit (``inhalte``: Liste von Dicts, siehe ``_explicit_plan``)
    oder als Anzahlen je Typ. ``n_formel`` zählt alle Formelzeilen (einfache,
    eingerahmte und Herleitungszeilen); ``anteil_physik`` ist der Mindestanteil
    aus der Physik-Bank, der Rest sind echte MathWriting-Ausdrücke.
    """

    paper: str = "kariert"                 # 'kariert' | 'liniert' | 'blanko'
    fmt: str = "A4"                        # 'A4' | 'A5'
    ink: str = "blau"                      # 'blau' | 'schwarz' | 'bleistift'
    seed: int = 0
    sample_id: str = "seite"
    inhalte: Optional[list[dict]] = None
    n_text: int = 3
    n_formel: int = 6
    n_eingerahmt: int = 0
    n_durchgestrichen: int = 0
    n_skizze: int = 0
    n_herleitung: int = 0
    anteil_physik: float = 0.6
    holes: bool = False                    # Collegeblock (4 Löcher + Perforation)
    margin_line: bool = False              # rote Randlinie
    heft: bool = False                     # A5-Heft (Falz + Klammern)
    px_per_mm: float = 12.0
    x_height_mm: Optional[float] = None    # None = zufällig 2.6..3.2 mm
    index_tightness: float = 0.0
    # Foto-Effekte
    perspective: float = 0.04
    rotation_deg: float = 2.0
    shadow: float = 0.25
    blur_sigma: float = 0.7
    noise: float = 2.5
    jpeg_quality: int = 90
    brightness: float = 1.0
    vignette: float = 0.2
    color_cast: float = 0.04
    light_gradient: float = 0.15
    lens_k1: float = 0.0
    motion_blur: float = 0.0
    sharpen: float = 0.3
    background: str = "zufall"
    photo_size: tuple[int, int] = (2400, 3200)
    sheet_scale: float = 0.88
    offset: tuple[float, float] = (0.0, 0.0)

    def effects(self) -> PhotoEffects:
        return PhotoEffects(
            photo_size=tuple(self.photo_size), sheet_scale=self.sheet_scale, offset=tuple(self.offset),
            perspective=self.perspective, rotation_deg=self.rotation_deg, shadow=self.shadow,
            light_gradient=self.light_gradient, vignette=self.vignette, color_cast=self.color_cast,
            brightness=self.brightness, blur_sigma=self.blur_sigma, motion_blur=self.motion_blur,
            noise=self.noise, sharpen=self.sharpen, jpeg_quality=int(self.jpeg_quality),
            lens_k1=self.lens_k1, background=self.background)


@dataclass
class Block:
    typ: str                               # text | formel | eingerahmt | durchgestrichen | skizze
    latex: str
    herkunft: str                          # physikbank | mathwriting | text | skizze
    strokes: list[np.ndarray]
    bbox: tuple[float, float, float, float]
    extra: dict = field(default_factory=dict)


# ---------------------------------------------------------------------------
# Inhalte planen
# ---------------------------------------------------------------------------

def _plan_contents(spec: PageSpec, rng: np.random.Generator) -> list[dict]:
    """Reihenfolge und Inhalte der Seite festlegen (Lesereihenfolge)."""
    if spec.inhalte:
        return [dict(c) for c in spec.inhalte]
    pools = get_pools()
    n_box = max(0, spec.n_eingerahmt)
    n_der = max(0, spec.n_herleitung)
    n_plain = max(0, spec.n_formel - n_box - 2 * n_der)
    n_phys_min = int(math.ceil(spec.anteil_physik * spec.n_formel)) - n_box - 2 * n_der
    n_phys = min(n_plain, max(0, n_phys_min))
    n_mw = n_plain - n_phys
    if not pools.mathwriting:
        n_phys, n_mw = n_plain, 0
    used: set[str] = set()

    def pick_formula() -> str:
        cands = [f for f in pools.formeln if f not in used]
        f = cands[int(rng.integers(len(cands)))]
        used.add(f)
        return f

    formulas: list[dict] = []
    for _ in range(n_phys):
        formulas.append({"typ": "formel", "latex": pick_formula(), "herkunft": "physikbank"})
    mw_idx = rng.permutation(len(pools.mathwriting))[:n_mw] if n_mw else []
    for k in mw_idx:
        e = pools.mathwriting[int(k)]
        formulas.append({"typ": "formel", "latex": e.label, "herkunft": "mathwriting", "mw_index": int(k)})
    order = rng.permutation(len(formulas))
    formulas = [formulas[i] for i in order]

    sentences = list(pools.saetze)
    rng.shuffle(sentences)
    texts = [{"typ": "text", "latex": s, "herkunft": "text"} for s in sentences[:spec.n_text]]

    plan: list[dict] = []
    # Grundgerüst: Text, Formel(n), Text, Formel(n), ...
    fi = 0
    ti = 0
    n_slots = max(1, len(texts))
    per = [len(formulas) // n_slots + (1 if k < len(formulas) % n_slots else 0) for k in range(n_slots)]
    for k in range(n_slots):
        if ti < len(texts):
            plan.append(texts[ti])
            ti += 1
        for _ in range(per[k]):
            if fi < len(formulas):
                plan.append(formulas[fi])
                fi += 1
    while fi < len(formulas):
        plan.append(formulas[fi])
        fi += 1
    # Herleitung(en) in die Mitte, eingerahmtes Ergebnis ans Ende
    for _ in range(n_der):
        cands = [h for h in pools.herleitungen if h[0] + "=" + h[1] not in used]
        h = cands[int(rng.integers(len(cands)))]
        used.add(h[0] + "=" + h[1])
        pos = int(rng.integers(max(1, len(plan) // 3), len(plan) + 1))
        plan.insert(pos, {"typ": "herleitung", "zeilen": list(h), "herkunft": "physikbank"})
    for _ in range(n_box):
        cands = [f for f in pools.ergebnisse if f not in used] or pools.ergebnisse
        f = cands[int(rng.integers(len(cands)))]
        used.add(f)
        pos = len(plan) if rng.random() < 0.7 else int(rng.integers(len(plan) // 2, len(plan) + 1))
        plan.insert(pos, {"typ": "eingerahmt", "latex": f, "herkunft": "physikbank"})
    for _ in range(spec.n_durchgestrichen):
        if rng.random() < 0.6:
            c = {"typ": "durchgestrichen", "latex": pick_formula(), "inhalt": "formel", "herkunft": "physikbank"}
        else:
            s = sentences[(spec.n_text + int(rng.integers(0, 5))) % len(sentences)]
            c = {"typ": "durchgestrichen", "latex": s, "inhalt": "text", "herkunft": "text"}
        pos = int(rng.integers(1, len(plan) + 1))
        plan.insert(pos, c)
    for _ in range(spec.n_skizze):
        pos = int(rng.integers(1, len(plan)))
        plan.insert(pos, {"typ": "skizze", "art": str(rng.choice(["achsen", "kreis"])), "herkunft": "skizze"})
    return plan


# ---------------------------------------------------------------------------
# Zeichnungen: Rahmen, Durchstreichen, Skizzen
# ---------------------------------------------------------------------------

def frame_strokes(bbox, pad: float, rng: np.random.Generator) -> list[np.ndarray]:
    """Handgezogener Rahmen um ``bbox`` (überstehende Ecken oder ein Zug)."""
    x0, y0, x1, y1 = bbox
    x0 -= pad * rng.uniform(0.9, 1.3)
    x1 += pad * rng.uniform(0.9, 1.3)
    y0 -= pad * rng.uniform(0.8, 1.1)
    y1 += pad * rng.uniform(0.8, 1.1)
    ov = pad * 0.35
    if rng.random() < 0.55:
        return [hand_line(x0, y0, x1, y0 + rng.normal(0, 1.5), rng, wobble=0.8, overshoot=ov),
                hand_line(x1, y0, x1 + rng.normal(0, 1.5), y1, rng, wobble=0.8, overshoot=ov),
                hand_line(x1, y1, x0, y1 + rng.normal(0, 1.5), rng, wobble=0.8, overshoot=ov),
                hand_line(x0, y1, x0 + rng.normal(0, 1.5), y0, rng, wobble=0.8, overshoot=ov)]
    # ein Zug mit leicht gerundeten Ecken, Start oben links, endet überlappend
    pts = []
    for (ax, ay), (bx, by) in [((x0, y0), (x1, y0)), ((x1, y0), (x1, y1)), ((x1, y1), (x0, y1)),
                               ((x0, y1), (x0, y0))]:
        seg = hand_line(ax, ay, bx, by, rng, wobble=0.8)
        pts.append(seg[1:] if pts else seg)
    path = np.vstack(pts)
    tail = hand_line(x0, y0, x0 + (x1 - x0) * rng.uniform(0.05, 0.15), y0 + rng.normal(0, 1.0), rng)
    path = np.vstack([path, tail[1:]])
    return [path]


def strike_strokes(bbox, xh: float, rng: np.random.Generator) -> tuple[list[np.ndarray], str]:
    """Durchstreichen: 1–2 Linien oder Zickzack."""
    x0, y0, x1, y1 = bbox
    mode = rng.choice(["linie", "doppellinie", "zickzack"], p=[0.45, 0.25, 0.30])
    ov = xh * rng.uniform(0.2, 0.8)
    if mode in ("linie", "doppellinie"):
        n = 1 if mode == "linie" else 2
        out = []
        for k in range(n):
            ym = y0 + (y1 - y0) * (rng.uniform(0.42, 0.6) if n == 1 else (0.38 + 0.25 * k))
            slope = rng.normal(0, 0.02) * (x1 - x0)
            out.append(hand_line(x0 - ov, ym + slope / 2, x1 + ov, ym - slope / 2, rng, wobble=1.0))
        return out, str(mode)
    # Zickzack über die ganze Zeile
    n = max(4, int((x1 - x0) / (xh * rng.uniform(0.9, 1.4))))
    xs = np.linspace(x0 - ov, x1 + ov, n)
    ys = np.where(np.arange(n) % 2 == 0, y0 + (y1 - y0) * 0.2, y1 - (y1 - y0) * 0.15)
    ys = ys + rng.normal(0, 0.06 * (y1 - y0), n)
    pts = np.stack([xs + rng.normal(0, 0.1 * xh, n), ys], axis=1)
    from .render import catmull_rom
    return [catmull_rom(pts, spacing=3.0)], "zickzack"


def _arrow(p0, p1, size: float, rng: np.random.Generator) -> list[np.ndarray]:
    p0 = np.asarray(p0, float)
    p1 = np.asarray(p1, float)
    line = hand_line(p0[0], p0[1], p1[0], p1[1], rng, wobble=0.7)
    d = line[-1] - line[-4] if len(line) > 4 else p1 - p0
    d = d / (np.hypot(*d) + 1e-9)
    out = [line]
    for sgn in (-1, 1):
        a = math.radians(150 * sgn + rng.normal(0, 6))
        R = np.array([[math.cos(a), -math.sin(a)], [math.sin(a), math.cos(a)]])
        q = line[-1] + (R @ d) * size * rng.uniform(0.85, 1.15)
        out.append(hand_line(line[-1][0], line[-1][1], q[0], q[1], rng, wobble=0.3))
    return out


def _letter(label: str, x: float, y_base: float, xh: float, writer: Writer, rng: np.random.Generator,
            height: float = 1.0) -> list[np.ndarray]:
    """Einzelner Buchstabe (für Skizzen-Beschriftungen)."""
    from .writer import deform_glyph, map_strokes
    g = writer.pick(label, rng)
    st, bb = deform_glyph(g, writer, rng)
    gw, gh = bb[2] - bb[0], bb[3] - bb[1]
    h = xh * height
    w = gw / max(gh, 1e-6) * h
    return map_strokes(st, bb, (x, y_base - h, x + w, y_base))


def sketch_strokes(kind: str, w: float, h: float, xh: float, writer: Writer,
                   rng: np.random.Generator) -> list[np.ndarray]:
    """Skizze im Rechteck [0, w] x [0, h] (Pixel)."""
    out: list[np.ndarray] = []
    if kind == "achsen":
        ox, oy = 0.12 * w, 0.82 * h
        out += _arrow((ox - 0.04 * w, oy), (w * 0.97, oy + rng.normal(0, 2)), 0.6 * xh, rng)
        out += _arrow((ox, h * 0.98), (ox + rng.normal(0, 2), 0.04 * h), 0.6 * xh, rng)
        # Kurve wie f(r) = 1 - 2M/r (Nullstelle bei r_+, Asymptote 1)
        xs = np.linspace(0.2, 0.95, 40)
        rp = rng.uniform(0.3, 0.45)
        f = 1 - rp / xs
        f = f / max(f.max(), 1e-6)
        px = ox + (xs - 0.12) / (0.95 - 0.12) * (w * 0.93 - ox)
        py = oy - f * (oy - 0.18 * h) * 0.9 + rng.normal(0, 0.6, len(xs))
        keep = py < h * 0.98
        from .render import catmull_rom
        out.append(catmull_rom(np.stack([px[keep], py[keep]], axis=1), spacing=3.0))
        # gestrichelte Asymptote
        ya = oy - (oy - 0.18 * h) * 0.9
        xa = ox + 0.05 * w
        while xa < 0.9 * w:
            out.append(hand_line(xa, ya, xa + 0.04 * w, ya + rng.normal(0, 0.6), rng, wobble=0.2))
            xa += 0.075 * w
        # Beschriftung
        out += _letter("r", w * 0.93, oy + 1.25 * xh, xh * 0.9, writer, rng)
        out += _letter("f", ox - 0.9 * xh, 0.14 * h + xh, xh * 1.6, writer, rng)
    else:  # kreis mit Pfeilen
        cx, cy = w / 2, h / 2
        r = 0.32 * min(w, h)
        a0 = rng.uniform(0, 2 * math.pi)
        t = np.linspace(a0, a0 + 2 * math.pi + rng.uniform(0.15, 0.4), 70)
        rr = r * (1 + 0.03 * np.sin(3 * t + rng.uniform(0, 6)) + rng.normal(0, 0.006, len(t)))
        circ = np.stack([cx + rr * np.cos(t), cy + rr * np.sin(t) * rng.uniform(0.9, 1.05)], axis=1)
        out.append(circ)
        out.append(np.array([[cx, cy], [cx + 0.5, cy + 0.3]]))  # Mittelpunkt
        # Rotationspfeile (Bögen) außen
        for k in range(int(rng.integers(2, 4))):
            ang = a0 + k * 2 * math.pi / 3 + rng.normal(0, 0.2)
            tt = np.linspace(ang, ang + 0.9, 20)
            R2 = r * 1.35
            arc = np.stack([cx + R2 * np.cos(tt), cy + R2 * np.sin(tt)], axis=1)
            out.append(arc)
            d = arc[-1] - arc[-3]
            d = d / (np.hypot(*d) + 1e-9)
            for sgn in (-1, 1):
                a = math.radians(150 * sgn)
                Rm = np.array([[math.cos(a), -math.sin(a)], [math.sin(a), math.cos(a)]])
                q = arc[-1] + (Rm @ d) * 0.55 * xh
                out.append(np.array([arc[-1], q]))
        # Vektorpfeil radial
        a = rng.uniform(0, 2 * math.pi)
        out += _arrow((cx + r * math.cos(a), cy + r * math.sin(a)),
                      (cx + 1.25 * r * math.cos(a) + 0.6 * r * math.cos(a + 1.57),
                       cy + 1.25 * r * math.sin(a) + 0.6 * r * math.sin(a + 1.57)), 0.5 * xh, rng)
        out += _letter("H", cx + r * 0.75, cy - r * 0.95, xh * 1.4, writer, rng)
    return out


# ---------------------------------------------------------------------------
# Inhalte setzen
# ---------------------------------------------------------------------------

def _mw_strokes(e: Expression, xh: float) -> tuple[list[np.ndarray], tuple[float, float, float, float]]:
    """Echter MathWriting-Ausdruck, skaliert auf x-Höhe ``xh``, Grundlinie bei y = 0."""
    from .content import mw_xheight
    try:
        xh_norm, desc, _ = mw_xheight(e)
    except Exception:
        xh_norm, desc = max(e.x_height, 1e-6), 0.25
    s = xh / xh_norm
    hpx = e.h * s
    strokes = [np.asarray(st, np.float64) * s for st in e.strokes]
    base = hpx * (1 - desc)
    strokes = [st - [0.0, base] for st in strokes]
    return strokes, strokes_bounds(strokes)


@dataclass
class _Ink:
    strokes: list[np.ndarray]
    bbox: tuple[float, float, float, float]
    equals_x: list[float] = field(default_factory=list)


def _formula_ink(latex: str, herkunft: str, mw_index: Optional[int], xh: float, rng, writer, tight, pen_w):
    if herkunft == "mathwriting" and mw_index is not None:
        e = get_pools().mathwriting[mw_index]
        st, bb = _mw_strokes(e, xh)
        return _Ink(st, bb), e
    fi = compose_formula(latex, xh, rng, writer=writer, index_tightness=tight, pen_width_px=pen_w)
    return _Ink(fi.strokes, fi.bbox, fi.equals_x), None


class _Layouter:
    """Vertikaler Zeilenfluss auf dem Papier (an Linien/Kästchen ausgerichtet)."""

    def __init__(self, paper: Paper, xh: float, rng: np.random.Generator, extra_gap: float = 0.0):
        self.extra_gap = extra_gap
        self.p = paper
        self.xh = xh
        self.rng = rng
        self.cursor = float(paper.writable[1])
        self.blocks: list[Block] = []

    def baseline_for(self, ascent: float, gap: float) -> float:
        target = self.cursor + gap + ascent
        p = self.p
        if p.spec.kind in ("liniert", "kariert") and p.rows:
            for y in p.rows:
                if y >= target - 0.08 * self.xh:
                    return float(y)
            return float(p.rows[-1] + p.pitch * math.ceil((target - p.rows[-1]) / max(p.pitch, 1)))
        return target + self.rng.uniform(0, 0.3) * self.xh

    def x_start(self, kind: str, width: float) -> Optional[float]:
        x0, _, x1, _ = self.p.writable
        avail = x1 - x0
        if width > avail:
            return None
        s = self.p.spec.px_per_mm
        if kind == "text":
            x = x0 + self.rng.uniform(0, 2.5) * s
        else:
            mode = self.rng.random()
            if mode < 0.55:
                x = x0 + self.rng.uniform(8, 28) * s
            elif mode < 0.8:
                x = x0 + (avail - width) / 2 + self.rng.normal(0, 6) * s
            else:
                x = x0 + self.rng.uniform(2, 8) * s
            if self.p.spec.kind == "kariert" and self.p.cols:
                cols = np.asarray(self.p.cols)
                x = float(cols[np.argmin(np.abs(cols - x))]) + self.rng.uniform(0.15, 0.5) * self.p.pitch
        x = min(x, x1 - width)
        return max(float(x0), float(x))

    def place(self, strokes, bbox, kind: str, gap_factor: float = 1.0,
              x: Optional[float] = None) -> Optional[tuple[float, float]]:
        """Inhalt mit Grundlinie bei y = 0 platzieren; -> (dx, dy) oder None (passt nicht)."""
        bx0, by0, bx1, by1 = bbox
        ascent, descent = -by0, by1
        width = bx1 - bx0
        gap = self.xh * gap_factor * self.rng.uniform(0.8, 1.5) + self.extra_gap * min(gap_factor, 1.0)
        base = self.baseline_for(ascent, gap)
        if base + descent > self.p.writable[3]:
            return None
        if x is None:
            x = self.x_start(kind, width)
            if x is None:
                return None
        dx = x - bx0
        self.cursor = base + descent
        return dx, base


def _translate(strokes, dx, dy):
    return [s + [dx, dy] for s in strokes]


def _bbox_of(strokes) -> tuple[float, float, float, float]:
    return strokes_bounds(strokes)


def layout_page(paper: Paper, plan: list[dict], writer: Writer, pen: Pen, xh: float,
                rng: np.random.Generator, tight: float = 0.0, extra_gap: float = 0.0) -> list[Block]:
    """Plan auf das Papier setzen. Inhalte, die nicht passen, werden ausgelassen."""
    L = _Layouter(paper, xh, rng, extra_gap)
    wx0, wy0, wx1, wy1 = paper.writable
    s = paper.spec.px_per_mm
    pools = get_pools()
    blocks: list[Block] = []
    gid = 0
    for item in plan:
        typ = item["typ"]
        if typ == "text":
            lines = wrap_text(item["latex"], (wx1 - wx0) * 0.97, xh, writer)
            for ln in lines:
                ti = compose_text_line(ln, xh, rng, writer=writer, index_tightness=tight, pen_width_px=pen.width_px)
                pos = L.place(ti.strokes, ti.bbox, "text", gap_factor=0.6)
                if pos is None:
                    break
                st = _translate(ti.strokes, *pos)
                blocks.append(Block("text", ln, "text", st, _bbox_of(st)))
        elif typ in ("formel", "eingerahmt"):
            ink, e = _formula_ink(item["latex"], item.get("herkunft", "physikbank"), item.get("mw_index"),
                                  xh * rng.uniform(1.0, 1.08), rng, writer, tight, pen.width_px)
            strokes, bbox = ink.strokes, ink.bbox
            extra: dict = {}
            if e is not None:
                extra["quelle_id"] = e.sample_id
            if typ == "eingerahmt":
                pad = xh * rng.uniform(0.6, 0.9)
                fr = frame_strokes(bbox, pad, rng)
                strokes = strokes + fr
                bbox = _bbox_of(strokes)
            pos = L.place(strokes, bbox, "formel", gap_factor=1.0 if typ == "formel" else 1.4)
            if pos is None:
                continue
            st = _translate(strokes, *pos)
            blocks.append(Block(typ, item["latex"], item.get("herkunft", "physikbank"), st, _bbox_of(st), extra))
        elif typ == "herleitung":
            lhs, r1, r2 = item["zeilen"]
            l1 = lhs + "=" + r1
            l2 = "=" + r2
            f1 = compose_formula(l1, xh, rng, writer=writer, index_tightness=tight, pen_width_px=pen.width_px)
            f2 = compose_formula(l2, xh, rng, writer=writer, index_tightness=tight, pen_width_px=pen.width_px)
            if not f1.equals_x or not f2.equals_x:
                continue
            shift2 = f1.equals_x[0] - f2.equals_x[0]
            width = max(f1.bbox[2], f2.bbox[2] + shift2) - min(f1.bbox[0], f2.bbox[0] + shift2)
            x = L.x_start("formel", width)
            if x is None:
                continue
            x -= min(0.0, shift2)
            save_cursor = L.cursor
            p1 = L.place(f1.strokes, f1.bbox, "formel", x=x)
            if p1 is None:
                continue
            p2 = L.place(f2.strokes, f2.bbox, "formel", gap_factor=0.35, x=x + shift2 + rng.normal(0, 0.1) * xh)
            if p2 is None:
                L.cursor = save_cursor
                continue
            gid += 1
            st1 = _translate(f1.strokes, *p1)
            st2 = _translate(f2.strokes, *p2)
            blocks.append(Block("formel", l1, "physikbank", st1, _bbox_of(st1),
                                {"gruppe": f"h{gid}", "zeile": 1, "align": lhs + " &= " + r1}))
            blocks.append(Block("formel", l2, "physikbank", st2, _bbox_of(st2),
                                {"gruppe": f"h{gid}", "zeile": 2, "align": "&= " + r2}))
        elif typ == "durchgestrichen":
            if item.get("inhalt") == "text":
                lines = wrap_text(item["latex"], (wx1 - wx0) * 0.97, xh, writer)
                latex = lines[0]
                ti = compose_text_line(latex, xh, rng, writer=writer, pen_width_px=pen.width_px)
                strokes, bbox, kind = ti.strokes, ti.bbox, "text"
            else:
                latex = item["latex"]
                fi = compose_formula(latex, xh, rng, writer=writer, index_tightness=tight, pen_width_px=pen.width_px)
                strokes, bbox, kind = fi.strokes, fi.bbox, "formel"
            sk, mode = strike_strokes(bbox, xh, rng)
            allst = strokes + sk
            pos = L.place(allst, _bbox_of(allst), kind, gap_factor=0.8)
            if pos is None:
                continue
            st = _translate(allst, *pos)
            blocks.append(Block("durchgestrichen", latex, item.get("herkunft", "text"), st, _bbox_of(st),
                                {"inhalt": kind, "art": mode}))
        elif typ == "skizze":
            w = rng.uniform(45, 70) * s
            h = rng.uniform(30, 45) * s
            sk = sketch_strokes(item.get("art", "achsen"), w, h, xh, writer, rng)
            bb = _bbox_of(sk)
            sk = _translate(sk, 0, -bb[3])
            bb = _bbox_of(sk)
            x = wx0 + rng.uniform(10, max(12, (wx1 - wx0) / s - w / s - 10)) * s
            pos = L.place(sk, bb, "skizze", gap_factor=1.2, x=x)
            if pos is None:
                continue
            st = _translate(sk, *pos)
            blocks.append(Block("skizze", "", "skizze", st, _bbox_of(st), {"art": item.get("art", "achsen")}))
        else:
            raise ValueError(f"unbekannter Inhaltstyp: {typ!r}")
    return blocks


# ---------------------------------------------------------------------------
# Rendern + Ground Truth
# ---------------------------------------------------------------------------

def render_blocks(paper: Paper, blocks: Sequence[Block], pen: Pen, rng: np.random.Generator) -> np.ndarray:
    """Alle Blöcke rendern und auf das Papier komponieren -> float32 BGR."""
    H, W = paper.image.shape[:2]
    alpha = np.zeros((H, W), np.float32)
    pad = int(pen.width_px * 3 + 6)
    for b in blocks:
        x0, y0, x1, y1 = b.bbox
        ix0, iy0 = max(0, int(x0) - pad), max(0, int(y0) - pad)
        ix1, iy1 = min(W, int(x1) + pad + 1), min(H, int(y1) + pad + 1)
        if ix1 <= ix0 or iy1 <= iy0:
            continue
        a = render_strokes(b.strokes, pen, rng, shape=(iy1 - iy0, ix1 - ix0), offset=(-ix0, -iy0),
                           apply_grain=False)
        reg = alpha[iy0:iy1, ix0:ix1]
        np.copyto(reg, 1 - (1 - reg) * (1 - a))
    if pen.grain > 0:
        alpha *= grain_field(alpha.shape, rng, pen.grain)
    img = paper.image.copy()
    c = np.asarray(pen.color, np.float32)[None, None, :] / 255.0
    img *= 1.0 - alpha[..., None] * (1.0 - c)
    return img


def _ibox(b) -> list[int]:
    return [int(math.floor(b[0])), int(math.floor(b[1])), int(math.ceil(b[2])) + 1, int(math.ceil(b[3])) + 1]


def make_page(spec: PageSpec) -> tuple[np.ndarray, dict]:
    """Synthetische Seite erzeugen: (Foto BGR uint8, Ground-Truth-Dict)."""
    rng = np.random.default_rng(spec.seed)
    get_bank()
    pspec = PaperSpec(kind=spec.paper, fmt=spec.fmt, px_per_mm=spec.px_per_mm,
                      margin_line=spec.margin_line, holes=spec.holes, heft=spec.heft,
                      line_mm=float(rng.uniform(8.0, 9.0)))
    paper = make_paper(pspec, rng)
    writer = Writer.random(rng)
    pen = make_pen(spec.ink, spec.px_per_mm, rng)
    xh_mm = spec.x_height_mm if spec.x_height_mm is not None else float(rng.uniform(2.6, 3.2))
    xh = xh_mm * spec.px_per_mm
    plan = _plan_contents(spec, rng)
    state = rng.bit_generator.state
    blocks = layout_page(paper, plan, writer, pen, xh, rng, spec.index_tightness)
    if len(blocks) > 1:
        # zweiter Durchgang mit identischen Zufallszahlen: freien Platz auf die Abstände verteilen
        free = paper.writable[3] - max(b.bbox[3] for b in blocks)
        n_gaps = sum(1 for b in blocks if not (b.extra.get("zeile") == 2))
        extra = float(min(max(0.0, free) * 0.7 / max(1, n_gaps), 3.0 * xh))
        if extra > 0.3 * xh:
            rng.bit_generator.state = state
            blocks2 = layout_page(paper, plan, writer, pen, xh, rng, spec.index_tightness, extra_gap=extra)
            if len(blocks2) == len(blocks):
                blocks = blocks2
    flat = render_blocks(paper, blocks, pen, rng)
    eff = spec.effects()
    ph = simulate_photo(flat, rng, eff, sheet_alpha=paper.alpha)
    bl = []
    for b in blocks:
        ib = _ibox(b.bbox)
        quad = ph.map_points([[ib[0], ib[1]], [ib[2], ib[1]], [ib[2], ib[3]], [ib[0], ib[3]]])
        d = {"typ": b.typ, "latex": b.latex, "herkunft": b.herkunft, "bbox_flach": ib,
             "quad_foto": quad.round(1).tolist()}
        d.update(b.extra)
        bl.append(d)
    eff_d = eff.to_dict()
    eff_d["index_tightness"] = spec.index_tightness
    eff_d["hintergrund_gewaehlt"] = ph.background
    gt = {
        "id": spec.sample_id,
        "quelle": "synthetisch",
        "papier": spec.paper,
        "format": spec.fmt,
        "stift": spec.ink,
        "collegeblock": bool(spec.holes),
        "heft": bool(spec.heft),
        "randlinie": bool(spec.margin_line),
        "effekte": eff_d,
        "bloecke": bl,
        "blatt_ecken_foto": ph.sheet_corners,
        "foto_groesse": [int(ph.image.shape[1]), int(ph.image.shape[0])],
        "blatt_groesse_px": [int(paper.image.shape[1]), int(paper.image.shape[0])],
        "px_pro_mm": spec.px_per_mm,
        "x_hoehe_px": round(xh, 2),
        "homographie_flach_zu_foto": np.asarray(ph.homography).round(8).tolist(),
        "seed": spec.seed,
        "generator": GENERATOR,
        "lizenz": LIZENZ,
    }
    return ph.image, gt


# ---------------------------------------------------------------------------
# Ausgabe
# ---------------------------------------------------------------------------

def gt_to_tex(gt: dict) -> str:
    """Ground Truth als natürliches LaTeX (Lesereihenfolge, eine Zeile je Handschriftzeile)."""
    out = [f"% Notiz2Paper – Ground Truth {gt.get('id', '')} ({gt.get('quelle', '')}, "
           f"{gt.get('papier', '')} {gt.get('format', '')}, {gt.get('stift', '')})"]
    blocks = gt.get("bloecke", [])
    i = 0
    prev_text = False
    while i < len(blocks):
        b = blocks[i]
        t = b["typ"]
        if t == "text":
            if not prev_text:
                out.append("")
            out.append(b["latex"])
            prev_text = True
            i += 1
            continue
        prev_text = False
        out.append("")
        if t == "formel" and b.get("gruppe"):
            g = b["gruppe"]
            rows = []
            while i < len(blocks) and blocks[i].get("gruppe") == g:
                rows.append(blocks[i].get("align") or blocks[i]["latex"])
                i += 1
            out.append("\\begin{align*}")
            out.append((" \\\\\n").join(rows))
            out.append("\\end{align*}")
            continue
        if t == "formel":
            out.append(f"\\[ {b['latex']} \\]")
        elif t == "eingerahmt":
            out.append(f"\\[ \\boxed{{{b['latex']}}} \\]")
        elif t == "skizze":
            out.append("% SKIZZE")
        elif t == "durchgestrichen":
            out.append(f"% DURCHGESTRICHEN: {b['latex']}")
        i += 1
    return "\n".join(out).strip() + "\n"


def encode_jpeg(photo: np.ndarray, quality: int = 90, max_bytes: Optional[int] = None) -> tuple[bytes, int]:
    """JPEG kodieren; bei ``max_bytes`` Qualität schrittweise senken."""
    q = int(quality)
    while True:
        ok, buf = cv2.imencode(".jpg", photo, [int(cv2.IMWRITE_JPEG_QUALITY), q])
        if not ok:
            raise RuntimeError("JPEG-Kodierung fehlgeschlagen")
        data = buf.tobytes()
        if max_bytes is None or len(data) <= max_bytes or q <= 50:
            return data, q
        q -= 3


def write_sample(out_dir: Union[str, Path], sample_id: str, photo: np.ndarray, gt: dict,
                 max_bytes: Optional[int] = None) -> dict:
    """``<id>.jpg``, ``<id>.tex``, ``<id>.json`` schreiben. -> Dateiinfos."""
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    gt = dict(gt)
    gt["id"] = sample_id
    q = int(gt.get("effekte", {}).get("jpeg_quality", 90))
    data, q_used = encode_jpeg(photo, q, max_bytes)
    if q_used != q:
        gt.setdefault("effekte", {})["jpeg_quality_datei"] = q_used
    (out / f"{sample_id}.jpg").write_bytes(data)
    (out / f"{sample_id}.tex").write_text(gt_to_tex(gt), encoding="utf-8")
    (out / f"{sample_id}.json").write_text(json.dumps(gt, ensure_ascii=False, indent=1), encoding="utf-8")
    return {"id": sample_id, "jpg_bytes": len(data), "jpeg_quality": q_used}


# ---------------------------------------------------------------------------
# Zeilen-Datensatz (für offene Erkennungsmodelle)
# ---------------------------------------------------------------------------

def make_line_dataset(out_dir: Union[str, Path], n: int, seed: int = 0, px_per_mm: float = 12.0,
                      anteil_physik: float = 0.5) -> list[dict]:
    """``n`` einzelne Formelzeilen-Bilder auf Papierhintergrund + ``labels.jsonl``."""
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(seed)
    pools = get_pools()
    recs = []
    for i in range(n):
        r = np.random.default_rng([seed, i])
        writer = Writer.random(r)
        ink = str(r.choice(["blau", "schwarz", "bleistift"], p=[0.45, 0.35, 0.2]))
        pen = make_pen(ink, px_per_mm, r)
        xh = float(r.uniform(2.6, 3.3)) * px_per_mm
        use_mw = pools.mathwriting and r.random() >= anteil_physik
        tight = float(r.choice([0.0, 0.0, 0.3, 0.6]))
        if use_mw:
            k = int(r.integers(len(pools.mathwriting)))
            e = pools.mathwriting[k]
            strokes, bbox = _mw_strokes(e, xh)
            latex, herkunft, extra = e.label, "mathwriting", {"quelle_id": e.sample_id}
        else:
            latex = pools.formeln[int(r.integers(len(pools.formeln)))]
            fi = compose_formula(latex, xh, r, writer=writer, index_tightness=tight, pen_width_px=pen.width_px)
            strokes, bbox = fi.strokes, fi.bbox
            herkunft, extra = "physikbank", {"index_tightness": tight}
        mx, my = r.uniform(0.6, 1.6) * xh, r.uniform(0.6, 1.4) * xh
        W = int(bbox[2] - bbox[0] + 2 * mx)
        H = int(bbox[3] - bbox[1] + 2 * my)
        kind = str(r.choice(["kariert", "liniert", "blanko"]))
        paper = make_paper_patch(kind, W, H, px_per_mm, r, baseline=float(my - bbox[1]))
        st = _translate(strokes, mx - bbox[0], my - bbox[1])
        a = render_strokes(st, pen, r, shape=(H, W), offset=(0, 0), apply_grain=True)
        c = np.asarray(pen.color, np.float32)[None, None, :] / 255.0
        img = paper * (1.0 - a[..., None] * (1.0 - c))
        # leichte Fotoeffekte
        ang = r.normal(0, 0.8)
        M = cv2.getRotationMatrix2D((W / 2, H / 2), ang, 1.0)
        img = cv2.warpAffine(img, M, (W, H), borderMode=cv2.BORDER_REFLECT)
        yy = np.linspace(-0.5, 0.5, H, dtype=np.float32)[:, None]
        xx = np.linspace(-0.5, 0.5, W, dtype=np.float32)[None, :]
        img *= (r.uniform(0.85, 1.05) * (1 + r.normal(0, 0.06) * xx + r.normal(0, 0.06) * yy))[..., None]
        img = cv2.GaussianBlur(img, (0, 0), r.uniform(0.3, 0.9))
        img += r.normal(0, r.uniform(1.0, 3.0), img.shape).astype(np.float32)
        img8 = np.clip(img, 0, 255).astype(np.uint8)
        name = f"zeile_{i:05d}.jpg"
        ok, buf = cv2.imencode(".jpg", img8, [int(cv2.IMWRITE_JPEG_QUALITY), int(r.integers(82, 96))])
        (out / name).write_bytes(buf.tobytes())
        rec = {"datei": name, "latex": latex, "herkunft": herkunft, "papier": kind, "stift": ink,
               "breite": W, "hoehe": H}
        rec.update(extra)
        recs.append(rec)
    with open(out / "labels.jsonl", "w", encoding="utf-8") as f:
        for rec in recs:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    return recs
