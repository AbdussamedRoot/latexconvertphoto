"""Ausschnitte, Kacheln, Markierungen, Nahaufnahmen."""
from __future__ import annotations

import functools
import sys
from pathlib import Path

import cv2
import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from vision_synth import make_page  # noqa: E402

from notiz2paper import vision  # noqa: E402
from notiz2paper.vision._common import apply_h  # noqa: E402


@functools.lru_cache(maxsize=None)
def _setup():
    page = make_page("kariert", "A4", 8.0, line_kinds=["text", "formula", "indices", "fraction", "text"], seed=41)
    pp = vision.prepare_page(page.image)
    regs = vision.segment_regions(pp)
    return page, pp, regs


def test_crop_variants():
    _, pp, regs = _setup()
    r = regs[1]
    tight = vision.crop_region(pp, r.bbox, "tight", x_height=r.x_height)
    binar = vision.crop_region(pp, r.bbox, "binar", x_height=r.x_height)
    ctx = vision.crop_region(pp, r.bbox, "context", x_height=r.x_height)
    orig = vision.crop_region(pp, r.bbox, "original", x_height=0.0)     # 0.0 -> selbst schätzen
    assert tight.ndim == 2 and binar.ndim == 2 and ctx.shape[2] == 3 and orig.shape[2] == 3
    assert all(a.dtype == np.uint8 for a in (tight, binar, ctx, orig))
    assert set(np.unique(binar)) <= {0, 255}
    assert abs(binar.shape[1] / tight.shape[1] - 1.25) < 0.05            # binar 1.25 x tight
    assert ctx.shape[0] > tight.shape[0]                                  # mehr Zeilen-Kontext
    # Zeichenhöhe im tight-Ausschnitt ~ 40 px
    n, _, st, _ = cv2.connectedComponentsWithStats((tight < 128).astype(np.uint8))
    from notiz2paper.vision.segment import char_height
    assert 28 <= char_height(st[1:, 3], st[1:, 4]) <= 56
    small = vision.crop_region(pp, r.bbox, "tight", x_height=r.x_height, max_long_edge=200)
    assert max(small.shape) <= 200
    with pytest.raises(ValueError):
        vision.crop_region(pp, r.bbox, "foo")


def test_highlight_does_not_cover_ink():
    _, pp, regs = _setup()
    r = regs[2]
    a = vision.crop_region(pp, r.bbox, "context", x_height=r.x_height, highlight=True)
    b = vision.crop_region(pp, r.bbox, "context", x_height=r.x_height, highlight=False)
    diff = np.abs(a.astype(int) - b.astype(int)).sum(axis=2) > 0
    assert diff.sum() > 50
    dark = cv2.cvtColor(b, cv2.COLOR_BGR2GRAY) < 110
    assert (diff & dark).sum() <= 0.02 * diff.sum()


def test_tile_crop():
    img = np.full((80, 5000), 255, np.uint8)
    img[:, ::97] = 0
    tiles = vision.tile_crop(img, max_width=2000, overlap=0.15)
    assert len(tiles) >= 3 and all(t.shape[1] <= 2000 for t in tiles)
    assert sum(t.shape[1] for t in tiles) >= 5000
    assert vision.tile_crop(img[:, :1500], max_width=2000)[0].shape == (80, 1500)


def test_draw_marks():
    _, pp, regs = _setup()
    img, f = vision.draw_marks(pp, regs, max_long_edge=1200)
    assert max(img.shape[:2]) <= 1200 and abs(f - 1200 / max(pp.rectified.shape[:2])) < 1e-3
    sat = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)[..., 1]
    assert (sat > 150).sum() > 100                      # farbige Rahmen/Labels


def test_register_closeup_and_best_source():
    page, pp, regs = _setup()
    r = regs[1]
    x0, y0, x1, y1 = r.bbox
    m = 120
    src = np.float32([[x0 - m, y0 - m], [x1 + m, y0 - m], [x1 + m, y1 + m], [x0 - m, y1 + m]])
    w, h = int((x1 - x0 + 2 * m) * 2.5), int((y1 - y0 + 2 * m) * 2.5)
    dst = np.float32([[30, 20], [w - 10, 0], [w, h], [0, h - 25]])
    Hc = cv2.getPerspectiveTransform(src, dst)                 # rectified (= Seite) -> Nahaufnahme
    close = cv2.warpPerspective(page.image, Hc, (w, h), flags=cv2.INTER_CUBIC)
    H = vision.register_closeup(pp, close)
    assert H is not None
    pts = np.array([[0, 0], [w, 0], [w, h], [0, h], [w / 2, h / 2]], float)
    err = np.abs(apply_h(H, pts) - apply_h(np.linalg.inv(Hc), pts)).max()
    assert err < 3.0
    for v in ("tight", "binar", "context", "original"):
        a = vision.best_source_crop(pp, [(close, H)], r.bbox, v, target_x_height=40.0, x_height=r.x_height)
        b = vision.crop_region(pp, r.bbox, v, target_x_height=40.0, x_height=r.x_height)
        assert a.dtype == np.uint8 and a.ndim == b.ndim
        assert abs(a.shape[0] - b.shape[0]) <= 6 and abs(a.shape[1] - b.shape[1]) <= 6
    rng = np.random.default_rng(0)
    assert vision.register_closeup(pp, (rng.random((600, 800, 3)) * 255).astype(np.uint8)) is None
    same = vision.best_source_crop(pp, [], r.bbox, "tight", x_height=r.x_height)
    assert np.array_equal(same, vision.crop_region(pp, r.bbox, "tight", x_height=r.x_height))
