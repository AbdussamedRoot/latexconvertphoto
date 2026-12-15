"""Gegner-Testfälle (Teilaufgabe 1F): Generator-Erweiterungen für harte Seiten.

``make_page`` deckt den Normalfall ab. Hier kommt dazu, was echte Notizfotos schwer macht
und der Generator allein nicht kann:

* ``make_page_ext`` – wie ``make_page``, zusätzlich Papier-/Stift-Überschreibungen
  (dichtes, dunkles Raster; dünner, blasser Stift), Platz unten freihalten und Haken nach dem
  Layout (Blöcke ändern), auf dem flachen Blatt und auf dem fertigen Foto.
* Blöcke: ``strike_glyphs`` (einzelne Symbole durchstreichen; GT ohne sie),
  ``insertion`` (vergessene Zeile unten mit „hier einfügen“ und Pfeil zur Lücke weiter oben),
  ``margin_note`` (kleine Nebenrechnung am Rand).
* Flaches Blatt: ``smudge`` (verschmierter Bleistift).
* Foto: ``hard_shadow`` (harter Schlagschatten), ``finger`` (Daumen am Bildrand).
* ``gt_to_tex_ext``/``write_sample_ext``: Ground Truth mit den neuen Blocktypen
  ``rand`` (Randnotiz, im LaTeX als Formel nach der Nachbarzeile) und ``notiz``/``pfeil``
  (Anweisungen an den Leser, nicht im LaTeX). Eingefügte Zeilen stehen in ``bloecke`` an der
  Zielstelle (Lesereihenfolge des fertigen Textes) mit ``"einfuegen": true``.

Erzeugen des Gegner-Satzes::

    python3 -m notiz2paper.synth.gegner --out ../testdaten/gegner
"""
from __future__ import annotations

import argparse
import json
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Callable, Optional, Sequence

import cv2
import numpy as np

from .compose import compose_formula
from .page import (GENERATOR, LIZENZ, Block, PageSpec, _arrow, _bbox_of, _ibox, _plan_contents, _translate,
                   gt_to_tex, layout_page, render_blocks, write_sample)
from .paper import PaperSpec, make_paper
from .photo import simulate_photo
from .render import catmull_rom, make_pen
from .symbols import get_bank
from .text import compose_text_line
from .writer import Writer, hand_line


@dataclass
class Ctx:
    """Zustand für die Haken; eigener Zufallsgenerator, damit Layout und Foto reproduzierbar bleiben."""
    paper: object
    writer: Writer
    pen: object
    xh: float
    tight: float
    rng: np.random.Generator


def make_page_ext(spec: PageSpec, *, paper_kw: Optional[dict] = None, pen_kw: Optional[dict] = None,
                  reserve_bottom_mm: float = 0.0, edit: Optional[Callable] = None,
                  flat_post: Optional[Callable] = None,
                  photo_post: Optional[Callable] = None) -> tuple[np.ndarray, dict]:
    """Wie ``make_page``; ``edit(blocks, ctx) -> blocks``, ``flat_post(flat, paper, ctx) -> flat``,
    ``photo_post(foto, gt, ctx) -> foto`` (uint8 BGR)."""
    rng = np.random.default_rng(spec.seed)
    get_bank()
    pspec = PaperSpec(kind=spec.paper, fmt=spec.fmt, px_per_mm=spec.px_per_mm, margin_line=spec.margin_line,
                      holes=spec.holes, heft=spec.heft, line_mm=float(rng.uniform(8.0, 9.0)))
    if paper_kw:
        pspec = replace(pspec, **paper_kw)
    paper = make_paper(pspec, rng)
    writer = Writer.random(rng)
    pen = make_pen(spec.ink, spec.px_per_mm, rng)
    if pen_kw:   # 'feld_scale': Faktor auf das Feld, sonst Wert setzen
        upd = {}
        for k, v in pen_kw.items():
            if k.endswith("_scale"):
                upd[k[:-len("_scale")]] = getattr(pen, k[:-len("_scale")]) * v
            else:
                upd[k] = v
        pen = replace(pen, **upd)
    xh_mm = spec.x_height_mm if spec.x_height_mm is not None else float(rng.uniform(2.6, 3.2))
    xh = xh_mm * spec.px_per_mm
    plan = _plan_contents(spec, rng)
    state = rng.bit_generator.state
    blocks = layout_page(paper, plan, writer, pen, xh, rng, spec.index_tightness)
    if len(blocks) > 1:
        free = paper.writable[3] - reserve_bottom_mm * spec.px_per_mm - max(b.bbox[3] for b in blocks)
        n_gaps = sum(1 for b in blocks if not (b.extra.get("zeile") == 2))
        extra = float(min(max(0.0, free) * 0.7 / max(1, n_gaps), 3.0 * xh))
        if extra > 0.3 * xh:
            rng.bit_generator.state = state
            blocks2 = layout_page(paper, plan, writer, pen, xh, rng, spec.index_tightness, extra_gap=extra)
            if len(blocks2) == len(blocks):
                blocks = blocks2
    ctx = Ctx(paper, writer, pen, xh, spec.index_tightness, np.random.default_rng(spec.seed + 7919))
    if edit is not None:
        blocks = edit(blocks, ctx)
    flat = render_blocks(paper, blocks, pen, rng)
    if flat_post is not None:
        flat = flat_post(flat, paper, ctx)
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
        "id": spec.sample_id, "quelle": "gegner", "papier": spec.paper, "format": spec.fmt, "stift": spec.ink,
        "collegeblock": bool(spec.holes), "heft": bool(spec.heft), "randlinie": bool(spec.margin_line),
        "effekte": eff_d, "bloecke": bl, "blatt_ecken_foto": ph.sheet_corners,
        "foto_groesse": [int(ph.image.shape[1]), int(ph.image.shape[0])],
        "blatt_groesse_px": [int(paper.image.shape[1]), int(paper.image.shape[0])],
        "px_pro_mm": spec.px_per_mm, "x_hoehe_px": round(xh, 2),
        "homographie_flach_zu_foto": np.asarray(ph.homography).round(8).tolist(),
        "seed": spec.seed, "generator": GENERATOR + " + gegner", "lizenz": LIZENZ,
        "papier_extra": dict(paper_kw or {}), "stift_extra": dict(pen_kw or {}),
    }
    img = ph.image
    if photo_post is not None:
        img = photo_post(img, gt, ctx)
    return img, gt


# ---------------------------------------------------------------------------
# Blöcke: Symbole durchstreichen, Einfügung mit Pfeil, Randnotiz
# ---------------------------------------------------------------------------

def _strike(x0, y0, x1, y1, art: str, ctx: Ctx) -> list[np.ndarray]:
    rng, xh = ctx.rng, ctx.xh
    w, h = x1 - x0, y1 - y0
    if art in ("schraeg", "kreuz"):
        out = [hand_line(x0 - 0.2 * w - 0.1 * xh, y1 + 0.15 * h, x1 + 0.2 * w + 0.1 * xh, y0 - 0.15 * h, rng,
                         wobble=0.6)]
        if art == "kreuz":
            out.append(hand_line(x0 - 0.2 * w - 0.1 * xh, y0 - 0.15 * h, x1 + 0.2 * w + 0.1 * xh, y1 + 0.15 * h,
                                 rng, wobble=0.6))
        return out
    if art == "linie":
        ym = y0 + h * rng.uniform(0.45, 0.6)
        return [hand_line(x0 - 0.3 * xh, ym, x1 + 0.3 * xh, ym + rng.normal(0, 0.05 * xh), rng, wobble=0.8)]
    if art == "kritzel":     # dichtes Zickzack, Symbol unleserlich
        n = 2 * max(4, int(w / (0.22 * xh)))
        xs = np.linspace(x0 - 0.15 * xh, x1 + 0.15 * xh, n) + rng.normal(0, 0.05 * xh, n)
        ys = np.where(np.arange(n) % 2 == 0, y0 + 0.05 * h, y1 - 0.05 * h) + rng.normal(0, 0.05 * h, n)
        return [catmull_rom(np.stack([xs, ys], axis=1), spacing=3.0)]
    raise ValueError(f"unbekannte Streichart: {art!r}")


def _find_glyph(glyphs, label: str, occ: int) -> int:
    idx = [i for i, g in enumerate(glyphs) if g.label == label]
    if not idx:
        raise ValueError(f"Glyphe {label!r} nicht gefunden")
    return idx[occ]


def strike_glyphs(block: Block, written: str, gt_latex: str,
                  groups: Sequence[tuple[Sequence[tuple[str, int]], str]], ctx: Ctx) -> Block:
    """Formelblock als ``written`` neu schreiben und Glyphengruppen durchstreichen.

    ``groups``: [([(label, vorkommen), ...], art)], art in schraeg | kreuz | linie | kritzel.
    Der Block behält seine Stelle (linksbündig, vertikal zentriert); die GT ist ``gt_latex``.
    """
    fi = compose_formula(written, ctx.xh * 1.04, ctx.rng, writer=ctx.writer, index_tightness=ctx.tight,
                         pen_width_px=ctx.pen.width_px)
    strokes = list(fi.strokes)
    labels = []
    for sel, art in groups:
        ids = [_find_glyph(fi.glyphs, lab, occ) for lab, occ in sel]
        bx = [fi.glyphs[i].box for i in ids]
        labels.append(" ".join(fi.glyphs[i].label for i in ids))
        strokes += _strike(min(b[0] for b in bx), min(b[1] for b in bx), max(b[2] for b in bx),
                           max(b[3] for b in bx), art, ctx)
    bb = _bbox_of(strokes)
    ox0, oy0, ox1, oy1 = block.bbox
    st = _translate(strokes, ox0 - bb[0], 0.5 * (oy0 + oy1) - 0.5 * (bb[1] + bb[3]))
    ex = dict(block.extra)
    ex.update({"geschrieben": written, "gestrichene_symbole": labels})
    return Block(block.typ, gt_latex, block.herkunft, st, _bbox_of(st), ex)


def insertion(blocks: list[Block], after: int, latex: str, ctx: Ctx, note: str = "hier einfügen") -> list[Block]:
    """Vergessene Zeile unter dem letzten Block nachtragen, mit Notiz und Pfeil zur Lücke nach
    ``blocks[after]``. In der GT steht die Formel direkt nach ``blocks[after]``; Notiz und Pfeil
    sind Anweisungen (Typ 'notiz'/'pfeil')."""
    P, xh, rng = ctx.paper, ctx.xh, ctx.rng
    wx0, wy0, wx1, wy1 = P.writable
    fi = compose_formula(latex, xh, rng, writer=ctx.writer, index_tightness=ctx.tight, pen_width_px=ctx.pen.width_px)
    ti = compose_text_line(note, xh * 0.85, rng, writer=ctx.writer, pen_width_px=ctx.pen.width_px)
    y_last = max(b.bbox[3] for b in blocks)
    x_note = wx0 + 0.45 * (wx1 - wx0)
    note_st = _translate(ti.strokes, x_note - ti.bbox[0], y_last + 2.4 * xh - ti.bbox[1])
    nbb = _bbox_of(note_st)
    f_st = _translate(fi.strokes, x_note + 1.5 * xh - fi.bbox[0], nbb[3] + 1.4 * xh - fi.bbox[1])
    fbb = _bbox_of(f_st)
    if fbb[3] > wy1 or fbb[2] > wx1:
        raise ValueError("kein Platz für die Einfügung")
    a, b = blocks[after], blocks[after + 1]
    tip = (min(a.bbox[2], b.bbox[2]) + 0.8 * xh, 0.5 * (a.bbox[3] + b.bbox[1]))
    start = (nbb[0] - 0.6 * xh, 0.5 * (nbb[1] + nbb[3]))
    arrow = _arrow(start, tip, 0.9 * xh, rng)
    out = list(blocks)
    out.insert(after + 1, Block("formel", latex, "gegner", f_st, fbb, {"einfuegen": True}))
    out.append(Block("notiz", note, "text", note_st, nbb))
    out.append(Block("pfeil", "", "pfeil", arrow, _bbox_of(arrow)))
    return out


def margin_note(blocks: list[Block], near: int, latex: str, ctx: Ctx, side: str = "links",
                scale: float = 0.72) -> list[Block]:
    """Kleine Nebenrechnung am Rand neben ``blocks[near]`` (Typ 'rand'; im LaTeX nach ihm).
    ``side='links'``: zwischen Blattkante und Randlinie; ``'rechts'``: an der rechten Kante."""
    P, xh = ctx.paper, ctx.xh
    s = P.spec.px_per_mm
    W = P.image.shape[1]
    fi = compose_formula(latex, xh * scale, ctx.rng, writer=ctx.writer, pen_width_px=ctx.pen.width_px)
    w = fi.bbox[2] - fi.bbox[0]
    b = blocks[near]
    if side == "links":
        x0 = 0.5 * (P.spec.margin_mm * s - w)
        if x0 < 2.5 * s:
            raise ValueError("Randnotiz zu breit für den linken Rand")
    else:
        x0 = W - 6.0 * s - w
        if x0 < b.bbox[2] + 10 * s:
            raise ValueError("kein Platz rechts neben dem Block")
    yc = 0.5 * (b.bbox[1] + b.bbox[3])
    st = _translate(fi.strokes, x0 - fi.bbox[0], yc - 0.5 * (fi.bbox[1] + fi.bbox[3]))
    out = list(blocks)
    out.insert(near + 1, Block("rand", latex, "gegner", st, _bbox_of(st), {"seite": side}))
    return out


# ---------------------------------------------------------------------------
# Flaches Blatt und Foto
# ---------------------------------------------------------------------------

def smudge(flat: np.ndarray, paper_img: np.ndarray, ctx: Ctx, strength: float = 0.45,
           y_from: float = 0.45) -> np.ndarray:
    """Verschmierter Bleistift: die Hand zieht Grafit nach rechts (ab ``y_from`` der Blatthöhe),
    die Striche selbst werden dort weicher."""
    s = ctx.paper.spec.px_per_mm
    H = flat.shape[0]
    d = np.clip(1.0 - flat.mean(axis=2) / np.maximum(paper_img.mean(axis=2), 1.0), 0, 1).astype(np.float32)
    L = max(3, int(3.0 * s))
    k = np.zeros((3, L), np.float32)
    k[1, :] = 1.0 / L
    smear = cv2.filter2D(d, -1, k, anchor=(L - 1, 1), borderType=cv2.BORDER_CONSTANT)
    smear = cv2.GaussianBlur(smear, (0, 0), 0.3 * s)
    soft = cv2.GaussianBlur(d, (0, 0), 0.08 * s)
    wy = np.clip((np.arange(H, dtype=np.float32) / H - y_from) / 0.08, 0, 1)[:, None]
    d2 = d * (1 - 0.5 * wy) + soft * 0.5 * wy
    tot = 1 - (1 - d2) * (1 - strength * smear * wy)
    return paper_img * (1 - tot[..., None])


def hard_shadow(img: np.ndarray, poly_frac, factor: float = 0.45, edge_px: float = 3.0,
                noise: float = 2.0, seed: int = 0) -> np.ndarray:
    """Harter Schlagschatten (Polygon in Bildanteilen), leicht bläulich, mit eigenem Rauschen."""
    H, W = img.shape[:2]
    m = np.zeros((H, W), np.float32)
    cv2.fillPoly(m, [np.round(np.asarray(poly_frac) * [W, H]).astype(np.int32)], 1.0)
    m = cv2.GaussianBlur(m, (0, 0), edge_px)
    f = np.array([factor * 1.10, factor * 1.0, factor * 0.9], np.float32)
    out = img.astype(np.float32) * (1 - m[..., None] * (1 - f))
    out += m[..., None] * np.random.default_rng(seed).normal(0, noise, (H, W, 1)).astype(np.float32)
    return np.clip(out + 0.5, 0, 255).astype(np.uint8)


def finger(img: np.ndarray, edge: str = "unten", pos: float = 0.3, width_frac: float = 0.075,
           length_frac: float = 0.11, angle_deg: float = 12.0) -> np.ndarray:
    """Daumen, der vom Bildrand aufs Blatt ragt (Hautton, Schattierung, Nagel, Schatten)."""
    H, W = img.shape[:2]
    w = width_frac * W
    L = length_frac * H
    a = np.deg2rad(angle_deg)
    if edge == "unten":
        base, d = np.array([pos * W, H + 0.3 * w]), np.array([np.sin(a), -np.cos(a)])
    elif edge == "oben":
        base, d = np.array([pos * W, -0.3 * w]), np.array([np.sin(a), np.cos(a)])
    elif edge == "links":
        base, d = np.array([-0.3 * w, pos * H]), np.array([np.cos(a), np.sin(a)])
    else:
        base, d = np.array([W + 0.3 * w, pos * H]), np.array([-np.cos(a), np.sin(a)])
    tip = base + d * L
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    # Abstand zur Achse (Kapsel)
    v = np.stack([xx - base[0], yy - base[1]], -1)
    t = np.clip((v @ d) / L, 0, 1)
    px = base[0] + t * L * d[0]
    py = base[1] + t * L * d[1]
    dist = np.hypot(xx - px, yy - py)
    r = 0.5 * w
    inside = np.clip((r - dist) / 2.0 + 0.5, 0, 1)
    shade = 0.72 + 0.28 * np.sqrt(np.clip(1 - (dist / r) ** 2, 0, 1))
    skin = np.array([112, 148, 206], np.float32)
    col = skin[None, None, :] * shade[..., None]
    # Nagel
    nc = tip - d * 0.45 * r
    nail = (((xx - nc[0]) * d[1] - (yy - nc[1]) * d[0]) ** 2 / (0.62 * r) ** 2
            + ((xx - nc[0]) * d[0] + (yy - nc[1]) * d[1]) ** 2 / (0.8 * r) ** 2) < 1
    col[nail] = col[nail] * 0.55 + np.array([180, 190, 228], np.float32) * 0.45
    # Schatten des Daumens aufs Papier
    sh = cv2.GaussianBlur(inside, (0, 0), 0.35 * w)
    sh = cv2.warpAffine(sh, np.float32([[1, 0, 0.25 * w], [0, 1, -0.05 * w]]), (W, H))
    out = img.astype(np.float32) * (1 - 0.4 * sh[..., None])
    out = out * (1 - inside[..., None]) + col * inside[..., None]
    return np.clip(out + 0.5, 0, 255).astype(np.uint8)


# ---------------------------------------------------------------------------
# Ground Truth
# ---------------------------------------------------------------------------

def gt_to_tex_ext(gt: dict) -> str:
    """Wie ``gt_to_tex``; 'rand' zählt als Formel, 'notiz'/'pfeil' fehlen im LaTeX."""
    bl = []
    for b in gt.get("bloecke", []):
        if b["typ"] in ("notiz", "pfeil"):
            continue
        if b["typ"] == "rand":
            b = dict(b, typ="formel")
        bl.append(b)
    return gt_to_tex(dict(gt, bloecke=bl))


def write_sample_ext(out_dir, sample_id: str, photo: np.ndarray, gt: dict, max_bytes: Optional[int] = None) -> dict:
    info = write_sample(out_dir, sample_id, photo, gt, max_bytes=max_bytes)
    g = dict(gt, id=sample_id)
    (Path(out_dir) / f"{sample_id}.tex").write_text(gt_to_tex_ext(g), encoding="utf-8")
    return info


# ---------------------------------------------------------------------------
# Der Gegner-Satz
# ---------------------------------------------------------------------------

def _f(latex, typ="formel"):
    return {"typ": typ, "latex": latex, "herkunft": "physikbank"}


def _t(s):
    return {"typ": "text", "latex": s, "herkunft": "text"}


def _x(latex, inhalt="formel"):
    return {"typ": "durchgestrichen", "latex": latex, "inhalt": inhalt,
            "herkunft": "physikbank" if inhalt == "formel" else "text"}


def _edit_g03(blocks, ctx):
    fix = {  # geschrieben -> (GT, Streichgruppen)
        r"2\xi_{a;b}=-\xi_{b;a}": (r"\xi_{a;b}=-\xi_{b;a}", [([("2", 0)], "schraeg")]),
        r"\nabla^{a}\nabla_{a}\xi_{b}=-R_{bc}\xi^{c}+\xi_{b}": (
            r"\nabla^{a}\nabla_{a}\xi_{b}=-R_{bc}\xi^{c}", [([("+", 0), ("\\xi", -1), ("b", -1)], "linie")]),
        r"\kappa^{2}=-\frac{1}{32}\nabla^{a}\xi^{b}\nabla_{a}\xi_{b}": (
            r"\kappa^{2}=-\frac{1}{2}\nabla^{a}\xi^{b}\nabla_{a}\xi_{b}", [([("3", 0)], "kritzel")]),
        r"\Omega_{H}=\frac{a}{r_{+}^{2}+a^{2}+M}": (
            r"\Omega_{H}=\frac{a}{r_{+}^{2}+a^{2}}", [([("+", -1), ("M", 0)], "kreuz")]),
    }
    return [strike_glyphs(b, b.latex, fix[b.latex][0], fix[b.latex][1], ctx) if b.latex in fix else b
            for b in blocks]


def _edit_g06(blocks, ctx):
    cands = [i for i, b in enumerate(blocks) if b.typ in ("formel", "text")]
    i = min(cands, key=lambda k: blocks[k].bbox[2])
    return margin_note(blocks, i, r"\kappa=\frac{1}{4M}", ctx, side="rechts", scale=0.8)


def _edit_g10(blocks, ctx):
    forms = [i for i, b in enumerate(blocks) if b.typ == "formel"]
    out = insertion(blocks, forms[1], r"\nabla^{a}\xi_{a}=0", ctx)
    box = [i for i, b in enumerate(out) if b.typ == "eingerahmt"][0]
    return margin_note(out, box, r"A=4\pi r^{2}", ctx, side="links", scale=0.62)


def _g01_post(img, gt, ctx):
    return finger(img, "unten", pos=0.22, angle_deg=-14.0)


def _g02_post(img, gt, ctx):
    return hard_shadow(img, [(0.0, 0.30), (0.62, 1.0), (0.0, 1.0)], factor=0.42, edge_px=3.0, seed=102)


def _g05_flat(flat, paper, ctx):
    return smudge(flat, paper.image, ctx, strength=0.5, y_from=0.5)


S_KILLING = r"Wir betrachten den Killing-Vektor $\xi^{a}$."
CASES: dict[str, dict] = {
    "g01": dict(beschreibung="stark schräg/perspektivisch, Blatt rechts unten angeschnitten, Daumen am unteren Rand",
                spec=dict(paper="kariert", ink="blau", n_text=2, n_formel=5, n_eingerahmt=1, anteil_physik=1.0,
                          perspective=0.16, rotation_deg=13.0, sheet_scale=0.99, offset=(0.06, 0.05), shadow=0.3,
                          background="holz_hell"),
                photo_post=_g01_post),
    "g02": dict(beschreibung="harter diagonaler Schlagschatten (42 % Licht) über der unteren Blatthälfte, "
                             "starker Lichtverlauf",
                spec=dict(paper="liniert", ink="schwarz", margin_line=True, n_text=3, n_formel=6, n_herleitung=1,
                          anteil_physik=1.0, light_gradient=0.5, shadow=0.0, background="holz_dunkel"),
                photo_post=_g02_post),
    "g03": dict(beschreibung="durchgestrichene Zeilen (Formel, Text) und einzeln durchgestrichene Symbole "
                             "(Schrägstrich, Linie, Gekritzel, Kreuz); GT ohne Gestrichenes",
                spec=dict(paper="liniert", ink="blau", margin_line=True, inhalte=[
                    _t(S_KILLING), _f(r"\nabla_{a}\xi_{b}+\nabla_{b}\xi_{a}=0"), _f(r"2\xi_{a;b}=-\xi_{b;a}"),
                    _x(r"\nabla_{a}\nabla_{b}\xi_{c}=-R_{bca}{}^{d}\xi_{d}"),
                    _t("Mit der Killing-Gleichung folgt"),
                    _f(r"\nabla^{a}\nabla_{a}\xi_{b}=-R_{bc}\xi^{c}+\xi_{b}"),
                    _f(r"\kappa^{2}=-\frac{1}{32}\nabla^{a}\xi^{b}\nabla_{a}\xi_{b}"),
                    _x("Das stimmt so nicht", inhalt="text"),
                    _f(r"\Omega_{H}=\frac{a}{r_{+}^{2}+a^{2}+M}")]),
                edit=_edit_g03),
    "g04": dict(beschreibung="eng gesetzte Indizes (T^{a}{}_{b}, Γ^a_bc, ξ_{a;b}, R_abc^d, ∇_[a ξ_b], f', A_{b,a}), "
                             "kleine Schrift 2,3 mm, sonst gutes Foto",
                spec=dict(paper="kariert", ink="blau", x_height_mm=2.3, index_tightness=1.0, inhalte=[
                    _t("Christoffel-Symbole und Krümmung:"),
                    _f(r"\Gamma^{a}_{bc}=\frac{1}{2}g^{ad}(g_{db,c}+g_{dc,b}-g_{bc,d})"),
                    _f(r"T^{a}{}_{b}u^{b}=\rho u^{a}"), _f(r"\xi_{a;b}+\xi_{b;a}=0"),
                    _f(r"R_{abc}{}^{d}\omega_{d}=\nabla_{a}\nabla_{b}\omega_{c}-\nabla_{b}\nabla_{a}\omega_{c}"),
                    _f(r"\nabla_{[a}\xi_{b]}=\partial_{[a}\xi_{b]}"), _f(r"f^{\prime}(r)=\frac{2M}{r^{2}}"),
                    _f(r"F_{ab}=A_{b,a}-A_{a,b}")])),
    "g05": dict(beschreibung="Bleistift dünn und blass auf Karo, untere Hälfte verschmiert",
                spec=dict(paper="kariert", ink="bleistift", n_text=2, n_formel=6, anteil_physik=1.0,
                          light_gradient=0.3),
                pen_kw=dict(width_px_scale=0.7, opacity_scale=0.6), flat_post=_g05_flat),
    "g06": dict(beschreibung="Collegeblock mit dichtem, dunklem 4-mm-Karo (dicke Linien) und Lochrand, "
                             "Randnotiz rechts",
                spec=dict(paper="kariert", ink="blau", holes=True, n_text=2, n_formel=6, anteil_physik=1.0),
                paper_kw=dict(grid_mm=4.0, line_width_mm=0.32, grid_color=(150, 128, 105)), edit=_edit_g06),
    "g07": dict(beschreibung="verwackelt (Bewegungsunschärfe 11 px) und leicht defokussiert – Warnung erwartet",
                spec=dict(paper="kariert", ink="schwarz", n_text=2, n_formel=6, anteil_physik=1.0,
                          motion_blur=11.0, blur_sigma=1.0)),
    "g08": dict(beschreibung="sehr dunkel (Belichtung 0,3), verrauscht, Kunstlicht-Farbstich – Warnung erwartet",
                spec=dict(paper="liniert", ink="blau", n_text=2, n_formel=6, anteil_physik=1.0, brightness=0.3,
                          noise=7.0, color_cast=0.12, vignette=0.5, jpeg_quality=80)),
    "g09": dict(beschreibung="gehäufte Verwechsler ν/v, ξ/ζ, ω/w, α/a, ∂/δ/d, 1/l/I, ε/∈, κ/k; gutes Foto",
                spec=dict(paper="blanko", ink="schwarz", inhalte=[
                    _t(r"Frequenz $\nu$ und Geschwindigkeit $v^{a}$:"), _f(r"\nu=-k_{a}v^{a}"),
                    _f(r"\zeta^{a}=\xi^{a}+\Omega_{H}\psi^{a}"), _f(r"\omega_{ab}=\partial_{[a}w_{b]}"),
                    _f(r"\partial_{a}\alpha=\delta_{a}^{b}d_{b}"), _f(r"I_{l}=1+\epsilon l"),
                    _t(r"Für kleine $\epsilon$ gilt $\kappa=k$."), _f(r"\epsilon\in(0,1)")])),
    "g10": dict(beschreibung="eingerahmtes Ergebnis, vergessene Zeile unten mit „hier einfügen“ und Pfeil, "
                             "Nebenrechnung am linken Rand",
                spec=dict(paper="liniert", ink="blau", margin_line=True, inhalte=[
                    _t(S_KILLING), _f(r"\nabla_{a}\xi_{b}+\nabla_{b}\xi_{a}=0"),
                    _f(r"\nabla_{a}\nabla_{b}\xi_{c}=-R_{bca}{}^{d}\xi_{d}"),
                    _f(r"\nabla^{a}\nabla_{a}\xi_{b}=-R_{bc}\xi^{c}"),
                    _f(r"M=2\Omega_{H}J+\frac{\kappa A}{4\pi}", typ="eingerahmt")]),
                reserve_bottom_mm=45.0, edit=_edit_g10),
}


def make_case(cid: str) -> tuple[np.ndarray, dict]:
    c = CASES[cid]
    spec = PageSpec(seed=100 + int(cid[1:]), sample_id=cid, **c["spec"])
    img, gt = make_page_ext(spec, paper_kw=c.get("paper_kw"), pen_kw=c.get("pen_kw"),
                            reserve_bottom_mm=c.get("reserve_bottom_mm", 0.0), edit=c.get("edit"),
                            flat_post=c.get("flat_post"), photo_post=c.get("photo_post"))
    gt["schwerpunkt"] = c["beschreibung"]
    return img, gt


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", required=True)
    ap.add_argument("--nur", nargs="*", default=None)
    a = ap.parse_args(argv)
    out = Path(a.out)
    for cid in (a.nur or sorted(CASES)):
        img, gt = make_case(cid)
        info = write_sample_ext(out, cid, img, gt, max_bytes=1_200_000)
        print(json.dumps(info, ensure_ascii=False))


if __name__ == "__main__":
    main()
