"""Zeilen-Regionen: Lesereihenfolge, Indizes/Brüche bleiben in ihrer Zeile, Skizze, Randnotiz."""
from __future__ import annotations

import functools
import sys
import time
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from vision_synth import box_iou, make_page, make_photo  # noqa: E402

from notiz2paper import vision  # noqa: E402
from notiz2paper.vision._common import apply_h  # noqa: E402

KINDS = ["text", "formula", "indices", "fraction", "skizze", "text", "indices", "formula"]


@functools.lru_cache(maxsize=None)
def _prepared(photo: bool):
    page = make_page("kariert", "A4", 8.0, side_note=True, line_kinds=KINDS, seed=31)
    if photo:
        img, Hm, _ = make_photo(page, canvas=(2400, 3200), rot_deg=3, shadow=0.2, seed=5, jpeg_quality=90)
    else:
        img, Hm = page.image, np.eye(3)
    pp = vision.prepare_page(img)
    H = (pp.homography if pp.homography is not None else np.eye(3)) @ Hm
    gt = []
    for b in page.line_boxes:
        c = apply_h(H, np.array([[b[0], b[1]], [b[2], b[3]]], float))
        gt.append((c[0, 0], c[0, 1], c[1, 0], c[1, 1]))
    return page, pp, gt, vision.segment_regions(pp)


def _check(page, gt, regs):
    assert [r.id for r in regs] == list(range(1, len(regs) + 1))
    assert len(regs) == len(gt), [(r.kind_hint, r.bbox) for r in regs]
    order = []
    for g, kind in zip(gt, page.line_kinds):
        best = max(regs, key=lambda r: box_iou(r.bbox, g))
        assert box_iou(best.bbox, g) >= 0.5, (kind, g, best)
        assert best.kind_hint == kind
        assert best.x_height > 0
        order.append(best.id)
    main = [i for i, k in zip(order, page.line_kinds) if k != "rand"]
    assert main == sorted(main)                       # oben -> unten
    assert len(set(order)) == len(order)              # jede Zeile genau eine Region


def test_regions_flat_page():
    page, pp, gt, regs = _prepared(False)
    _check(page, gt, regs)


def test_regions_photo():
    page, pp, gt, regs = _prepared(True)
    _check(page, gt, regs)


def test_two_blocks_side_by_side_and_empty_page():
    page = make_page("blanko", "A4", 8.0, n_lines=0, seed=32)
    img = page.image.copy()
    for x in (150, 1150):   # Lücke >> 4 Zeichenhöhen
        cv2.putText(img, "Vektor", (x, 600), cv2.FONT_HERSHEY_SIMPLEX, 1.0, (150, 60, 30), 3, cv2.LINE_AA)
    pp = vision.prepare_page(img)
    regs = vision.segment_regions(pp)
    assert len(regs) == 2 and regs[0].bbox[0] < regs[1].bbox[0]
    empty = vision.prepare_page(page.image)
    assert vision.segment_regions(empty) == []


def test_performance_12mp():
    page = make_page("kariert", "A4", 11.0, holes=True, line_kinds=KINDS, seed=33)
    photo, _, _ = make_photo(page, canvas=(3000, 4000), rot_deg=4, shadow=0.3, seed=6, jpeg_quality=90)
    t = time.perf_counter()
    pp = vision.prepare_page(photo)
    regs = vision.segment_regions(pp)
    dt = time.perf_counter() - t
    assert regs
    assert dt < 6.0, f"{dt:.2f} s (Ziel < 4 s)"
