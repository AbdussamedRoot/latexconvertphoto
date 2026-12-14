"""Raster-/Linienentfernung: Raster weg, Tinte (auch blau auf blau, Bleistift) bleibt."""
from __future__ import annotations

import sys
from pathlib import Path

import cv2
import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from vision_synth import make_page  # noqa: E402

from notiz2paper import vision  # noqa: E402

K3 = np.ones((3, 3), np.uint8)


@pytest.mark.parametrize("ink,grid", [("blue", "lightblue"), ("pencil", "gray"), ("black", "lightblue"),
                                      ("pencil", "lightblue")])
def test_grid_removed_ink_kept(ink, grid):
    page = make_page("kariert", "A4", 8.0, ink=ink, grid_color=grid, seed=11, n_lines=8)
    pp = vision.prepare_page(page.image)
    gt_ink = page.ink_mask.astype(np.uint8)
    near_ink = cv2.dilate(gt_ink, K3, iterations=3) > 0
    grid_only = page.grid_mask & ~near_ink
    white = (pp.clean[grid_only] >= 225).mean()
    assert white >= 0.9, f"Raster nur zu {white:.2f} entfernt"
    core = cv2.erode(gt_ink, K3) > 0
    recall = (pp.ink[core] > 0).mean()
    assert recall >= 0.93, f"Tinte verloren: recall {recall:.3f}"
    det = pp.ink > 0
    false_pos = (det & ~near_ink).sum() / max(1, det.sum())
    assert false_pos <= 0.05, f"Rasterreste als Tinte: {false_pos:.3f}"


def test_margin_line_removed_and_pencil_visible():
    page = make_page("liniert", "A4", 8.0, ink="pencil", seed=12, n_lines=8)
    pp = vision.prepare_page(page.image)
    assert pp.paper.has_margin_line
    mx = int(round(page.margin_x))
    near_ink = cv2.dilate(page.ink_mask.astype(np.uint8), K3, iterations=3) > 0
    band = np.zeros_like(near_ink)
    band[:, mx - 2:mx + 3] = True
    band &= ~near_ink
    assert (pp.clean[band] >= 225).mean() >= 0.9
    core = cv2.erode(page.ink_mask.astype(np.uint8), K3) > 0
    assert np.median(pp.enhanced[core]) <= 170          # Bleistift klar sichtbar
    assert (pp.ink[core] > 0).mean() >= 0.9
