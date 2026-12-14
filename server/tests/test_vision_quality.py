"""Qualitätswarnungen (Schwellen kalibriert an synthetischen Seiten, 10 px/mm)."""
from __future__ import annotations

import functools
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from vision_synth import degrade, make_page, make_photo  # noqa: E402

from notiz2paper import vision  # noqa: E402


@functools.lru_cache(maxsize=None)
def _page(ink="blue"):
    return make_page("kariert", "A4", 10.0, ink=ink, seed=21, n_lines=10)


def _has(rep, word):
    return any(word in w for w in rep.warnings)


def test_sharp_vs_blurred():
    for ink in ("blue", "pencil"):
        sharp = vision.assess_quality(degrade(_page(ink).image, noise=2, seed=1), px_per_mm=10.0)
        blurred = vision.assess_quality(degrade(_page(ink).image, blur=2.5, noise=2, seed=1), px_per_mm=10.0)
        assert not _has(sharp, "unscharf") and _has(blurred, "unscharf")
        assert sharp.sharpness > blurred.sharpness
        assert sharp.ok


def test_dark_and_resolution():
    dark = vision.assess_quality(degrade(_page().image, gain=0.3, noise=3, seed=2), px_per_mm=10.0)
    assert _has(dark, "zu dunkel") and dark.brightness < 95
    normal = vision.assess_quality(_page().image, px_per_mm=10.0)
    assert not _has(normal, "dunkel") and normal.brightness > 200 and normal.contrast > 0.5
    low = vision.assess_quality(_page().image, px_per_mm=5.0)
    assert _has(low, "≈5 px/mm")


def test_shadow_and_cut_off_warnings():
    page = make_page("blanko", "A4", 8.0, seed=22, n_lines=6)
    shadow, _, _ = make_photo(page, canvas=(2400, 3200), shadow=0.55, seed=3)
    assert _has(vision.prepare_page(shadow).quality, "Schatten")
    cut, _, _ = make_photo(page, canvas=(2400, 3200), page_frac=0.9, center=(0.72, 0.5), seed=4)
    pp = vision.prepare_page(cut)
    assert pp.page_found and _has(pp.quality, "abgeschnitten")
