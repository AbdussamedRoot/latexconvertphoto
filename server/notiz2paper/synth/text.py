"""Deutscher Handschrift-Text („Druckschrift-Handschrift“) aus der Symbolbank.

Buchstaben kommen aus den lateinischen Glyphen der Symbolbank (MathWriting),
Umlaute = Grundbuchstabe + zwei Punkte, ß = handgeschriebenes β mit kleiner
Unterlänge. Inline-Mathe (``$\\xi^{a}$``) wird über ``compose`` gesetzt.

Ground Truth einer Zeile ist der Text selbst, z. B.
``Wir betrachten den Killing-Vektor $\\xi^{a}$.``
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from typing import Optional, Sequence

import numpy as np

from .compose import FormulaInk, compose_formula, missing_symbols
from .render import InkImage, make_pen, render_ink
from .symbols import MissingSymbolError, SymbolBank, get_bank
from .writer import Writer, deform_glyph, dot_stroke, hand_line, map_strokes

UMLAUT = {"ä": "a", "ö": "o", "ü": "u", "Ä": "A", "Ö": "O", "Ü": "U"}
X_LETTERS = set("acemnorsuvwxz")
ASC_LETTERS = set("bdhkl")
DESC_LETTERS = set("gpqy")
PUNCT_LABEL = {".": ".", ",": ",", ":": ":", ";": ";", "!": "!", "?": "?", "(": "(", ")": ")",
               "-": "-", "–": "-", "/": "/", "+": "+", "=": "=", "'": "\\prime", "[": "[", "]": "]"}


@dataclass
class TextInk:
    """Vektor-Ergebnis einer Textzeile (Pixel, Grundlinie bei y = 0)."""

    text: str
    strokes: list[np.ndarray]
    bbox: tuple[float, float, float, float]
    x_height: float
    word_boxes: list[tuple[float, float, float, float]] = field(default_factory=list)

    def translated(self, dx: float, dy: float) -> "TextInk":
        return TextInk(self.text, [s + [dx, dy] for s in self.strokes],
                       (self.bbox[0] + dx, self.bbox[1] + dy, self.bbox[2] + dx, self.bbox[3] + dy),
                       self.x_height, [(b[0] + dx, b[1] + dy, b[2] + dx, b[3] + dy) for b in self.word_boxes])


def split_inline(text: str) -> list[tuple[str, str]]:
    """Text in ('text', ...) und ('math', ...) zerlegen ($...$)."""
    parts: list[tuple[str, str]] = []
    pos = 0
    for m in re.finditer(r"\$([^$]+)\$", text):
        if m.start() > pos:
            parts.append(("text", text[pos:m.start()]))
        parts.append(("math", m.group(1)))
        pos = m.end()
    if pos < len(text):
        parts.append(("text", text[pos:]))
    return parts


def tokens(text: str) -> list[tuple[str, str]]:
    """Wörter (inkl. Satzzeichen) und Mathe-Stücke; Leerzeichen trennen Tokens.

    Rückgabe: Liste (art, inhalt, ) mit art in {'wort', 'math', 'space'}.
    """
    out: list[tuple[str, str]] = []
    for kind, s in split_inline(text):
        if kind == "math":
            out.append(("math", s))
            continue
        buf = ""
        for ch in s:
            if ch.isspace():
                if buf:
                    out.append(("wort", buf))
                    buf = ""
                if not out or out[-1][0] != "space":
                    out.append(("space", " "))
            else:
                buf += ch
        if buf:
            out.append(("wort", buf))
    return out


def char_label(ch: str) -> Optional[str]:
    """Symbolbank-Label für ein Textzeichen (None = Sonderbehandlung)."""
    if ch in UMLAUT:
        return UMLAUT[ch]
    if ch == "ß":
        return "\\beta"
    if ch.isascii() and ch.isalnum():
        return ch
    return PUNCT_LABEL.get(ch)


def text_symbols(text: str) -> set[str]:
    """Benötigte Symbolbank-Labels einer Textzeile (ohne Inline-Mathe)."""
    req: set[str] = set()
    for kind, s in split_inline(text):
        if kind != "text":
            continue
        for ch in s:
            if ch.isspace():
                continue
            lab = char_label(ch)
            if lab is None:
                raise MissingSymbolError([ch], text)
            if lab != ".":
                req.add(lab)
    return req


def check_text(text: str, bank: Optional[SymbolBank] = None) -> None:
    """Wirft ``MissingSymbolError``, wenn die Zeile nicht gesetzt werden kann."""
    bank = bank or get_bank()
    miss = {s for s in text_symbols(text) if s not in bank}
    for kind, s in split_inline(text):
        if kind == "math":
            miss |= missing_symbols(s, bank)
    if miss:
        raise MissingSymbolError(miss, text)


def _vmetrics(ch: str, w: Writer) -> tuple[float, float]:
    """(unten, oben) in x-Höhen, y nach oben, Grundlinie 0."""
    base = UMLAUT.get(ch, ch)
    if base in X_LETTERS:
        return 0.0, 1.0
    if base in ASC_LETTERS:
        return 0.0, w.asc
    if base == "f":
        return 0.0, w.asc
    if base == "t":
        return 0.0, 0.7 * w.asc + 0.3
    if base == "i":
        return 0.0, 1.45
    if base == "j":
        return -w.desc, 1.45
    if base in DESC_LETTERS:
        return -w.desc, 1.0
    if ch == "ß":
        return -0.3 * w.desc, w.asc
    if base.isupper() or base.isdigit():
        return 0.0, w.cap
    return {
        ",": (-0.38, 0.22), ":": (0.0, 0.85), ";": (-0.38, 0.85), "!": (0.0, w.cap),
        "?": (0.0, w.cap), "(": (-0.45, w.cap + 0.1), ")": (-0.45, w.cap + 0.1),
        "[": (-0.4, w.cap + 0.1), "]": (-0.4, w.cap + 0.1), "/": (-0.25, w.cap),
        "+": (0.1, 0.95), "=": (0.28, 0.78), "'": (w.cap - 0.45, w.cap + 0.05),
    }.get(ch, (0.0, 1.0))


def compose_text_line(text: str, x_height_px: float, rng: np.random.Generator,
                      writer: Optional[Writer] = None, index_tightness: float = 0.0,
                      bank: Optional[SymbolBank] = None, pen_width_px: float = 4.0,
                      wobble_phase: Optional[float] = None) -> TextInk:
    """Eine Textzeile (mit Inline-Mathe) als Vektor-Handschrift komponieren."""
    bank = bank or get_bank()
    writer = writer or Writer.random(rng)
    check_text(text, bank)
    xh = float(x_height_px)
    phase = rng.uniform(0, 2 * math.pi) if wobble_phase is None else wobble_phase
    period = writer.wobble_period * xh
    amp = writer.wobble_amp * xh

    def base_y(x: float) -> float:
        return amp * math.sin(2 * math.pi * x / period + phase) + writer.line_slope * x

    strokes: list[np.ndarray] = []
    word_boxes: list[tuple[float, float, float, float]] = []
    x = 0.0
    prev_kind = None
    for kind, s in tokens(text):
        if kind == "space":
            x += writer.word_gap * xh * (1.0 + rng.normal(0, 0.12))
            prev_kind = "space"
            continue
        if kind == "math":
            if prev_kind == "wort":
                x += 0.25 * xh
            fi = compose_formula(s, xh * rng.uniform(0.98, 1.06), rng, writer=writer,
                                 index_tightness=index_tightness, bank=bank, pen_width_px=pen_width_px)
            dx = x - fi.bbox[0]
            dy = base_y(x + (fi.bbox[2] - fi.bbox[0]) / 2)
            ft = fi.translated(dx, dy)
            strokes.extend(ft.strokes)
            word_boxes.append(ft.bbox)
            x = ft.bbox[2] + 0.12 * xh
            prev_kind = "math"
            continue
        # Wort
        if prev_kind == "math":
            x += 0.1 * xh
        wx0 = x
        wst: list[np.ndarray] = []
        for ci, ch in enumerate(s):
            lab = char_label(ch)
            lo, hi = _vmetrics(ch, writer)
            if ch in ".,:;!?)" and ci > 0:
                x -= writer.letter_gap * xh * 0.45
            yb = base_y(x) + rng.normal(0, writer.baseline_jitter) * xh
            sj = 1.0 + rng.normal(0, writer.size_jitter)
            if ch == ".":
                cx = x + 0.12 * xh
                wst.append(dot_stroke(cx, yb - 0.08 * xh, pen_width_px, rng))
                x = cx + 0.12 * xh + writer.letter_gap * xh * 0.6
                continue
            if ch in "-–":
                wl = (0.55 if ch == "-" else 0.9) * xh * rng.uniform(0.9, 1.15)
                yl = yb - 0.5 * xh
                wst.append(hand_line(x, yl, x + wl, yl - rng.normal(0, 0.03) * xh, rng, wobble=0.3))
                x += wl + writer.letter_gap * xh * 0.8
                continue
            g = writer.pick(lab, rng, bank)
            st, bb = deform_glyph(g, writer, rng, shear=lab not in ("-", "="))
            gw, gh = bb[2] - bb[0], bb[3] - bb[1]
            hpx = (hi - lo) * xh * sj
            if lab == "=":
                wpx = 0.7 * xh
            else:
                wpx = gw / max(gh, 1e-6) * hpx
                if ch in UMLAUT or ch.isalpha():
                    # sehr schmale/breite Instanzen etwas angleichen
                    ref = (0.75 if ch.islower() else 0.95) * xh * (hi - lo) / max(hi - lo, 1e-6)
                    wpx = float(np.clip(wpx, 0.45 * ref, 2.1 * ref)) if ch not in "iljtf" else wpx
            top = yb - hi * xh * sj
            bot = yb - lo * xh * sj
            tb = (x, top, x + wpx, bot)
            wst.extend(map_strokes(st, bb, tb))
            if ch in UMLAUT:
                cy = top - (0.32 if ch.islower() else 0.28) * xh
                for k in (-1, 1):
                    cx = x + wpx / 2 + k * max(0.17 * xh, 0.22 * wpx) + rng.normal(0, 0.03) * xh
                    wst.append(dot_stroke(cx, cy + rng.normal(0, 0.04) * xh, pen_width_px, rng))
            x += wpx + writer.letter_gap * xh * max(0.15, 1.0 + rng.normal(0, 0.22))
        strokes.extend(wst)
        if wst:
            allp = np.vstack(wst)
            word_boxes.append((wx0, float(allp[:, 1].min()), float(allp[:, 0].max()), float(allp[:, 1].max())))
        prev_kind = "wort"
    if strokes:
        allp = np.vstack(strokes)
        bbox = (float(allp[:, 0].min()), float(allp[:, 1].min()), float(allp[:, 0].max()), float(allp[:, 1].max()))
    else:
        bbox = (0.0, 0.0, 0.0, 0.0)
    return TextInk(text=text, strokes=strokes, bbox=bbox, x_height=xh, word_boxes=word_boxes)


def estimate_width(text: str, x_height_px: float, writer: Writer) -> float:
    """Grobe Breitenschätzung (für den Zeilenumbruch vor dem Komponieren)."""
    w = 0.0
    for kind, s in tokens(text):
        if kind == "space":
            w += writer.word_gap
        elif kind == "math":
            try:
                from .compose import mathtext_layout
                w += mathtext_layout(s).width * writer.spread + 0.4
            except Exception:
                w += len(s) * 0.6
        else:
            for ch in s:
                w += (0.55 if ch in "iljtf.,:;!'" else 0.95 if ch.isupper() else 0.8) + writer.letter_gap
    return w * x_height_px


def wrap_text(text: str, max_width_px: float, x_height_px: float, writer: Writer) -> list[str]:
    """Text an Wortgrenzen in Zeilen aufteilen (Inline-Mathe wird nie getrennt)."""
    toks = [t for t in tokens(text)]
    words: list[str] = []
    cur = ""
    for kind, s in toks:
        if kind == "space":
            if cur:
                words.append(cur)
                cur = ""
            continue
        cur += f"${s}$" if kind == "math" else s
    if cur:
        words.append(cur)
    lines: list[str] = []
    line = ""
    for wd in words:
        cand = (line + " " + wd) if line else wd
        if line and estimate_width(cand, x_height_px, writer) > max_width_px:
            lines.append(line)
            line = wd
        else:
            line = cand
    if line:
        lines.append(line)
    return lines


def render_text_ink(text: str, x_height_px: float, rng: np.random.Generator, **style) -> InkImage:
    """Textzeile -> gerenderte Handschrift (Deckkraft-Maske + Farbe)."""
    writer = style.get("writer") or Writer.random(rng)
    pen = style.get("pen") or make_pen(style.get("ink", "blau"), float(style.get("px_per_mm", 12.0)), rng)
    ti = compose_text_line(text, x_height_px, rng, writer=writer,
                           index_tightness=float(style.get("index_tightness", 0.0)), pen_width_px=pen.width_px)
    img = render_ink(ti.strokes, pen, rng)
    img.meta = {"text": text, "x_height": x_height_px}
    return img
