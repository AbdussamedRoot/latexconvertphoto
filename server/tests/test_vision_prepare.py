"""Bildvorbereitung: Laden, Blatt finden/entzerren, Orientierung, Schräglage, Papiertyp."""
from __future__ import annotations

import functools
import math
import sys
from pathlib import Path

import cv2
import numpy as np
import pytest
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
from vision_synth import make_page, make_photo  # noqa: E402

from notiz2paper import vision  # noqa: E402
from notiz2paper.vision._common import apply_h  # noqa: E402


@functools.lru_cache(maxsize=None)
def _page(kind="kariert", fmt="A4", ppm=8.0, **kw):
    return make_page(kind, fmt, ppm, **dict(kw))


def _corner_error(pp, Hm, page):
    """Relativer Fehler: Seitenecken (Ground Truth) -> rectified-Ecken."""
    Hp = (pp.homography if pp.homography is not None else np.eye(3)) @ Hm
    h, w = page.image.shape[:2]
    c = apply_h(Hp, np.array([[0, 0], [w, 0], [w, h], [0, h]], float))
    rh, rw = pp.rectified.shape[:2]
    exp = np.array([[0, 0], [rw, 0], [rw, rh], [0, rh]], float)
    return float(np.max(np.linalg.norm(c - exp, axis=1)) / max(rw, rh))


def test_load_image_exif_and_formats(tmp_path):
    rgb = np.zeros((40, 60, 3), np.uint8)
    rgb[0, 0] = (255, 0, 0)                                   # rot oben links
    im = Image.fromarray(rgb)
    exif = Image.Exif()
    exif[0x0112] = 6                                           # 90° im Uhrzeigersinn anzeigen
    p = tmp_path / "ümlaut foto.jpg"
    im.save(p, quality=95, exif=exif.tobytes())
    a = vision.load_image(p)
    assert a.dtype == np.uint8 and a.shape == (60, 40, 3)     # gedreht
    im.save(tmp_path / "a.png")
    b = vision.load_image(str(tmp_path / "a.png"))
    assert b.shape == (40, 60, 3) and tuple(b[0, 0]) == (0, 0, 255)   # BGR
    Image.fromarray(np.dstack([rgb, np.full((40, 60), 255, np.uint8)])).save(tmp_path / "a.webp", lossless=True)
    c = vision.load_image(tmp_path / "a.webp")
    assert c.shape == (40, 60, 3)


def test_photo_page_found_rectified_and_paper():
    page = _page("kariert", "A4", 8.0, holes=True, seed=1)
    photo, Hm, _ = make_photo(page, canvas=(2400, 3200), rot_deg=6, persp=0.06, shadow=0.2, seed=2, jpeg_quality=90)
    pp = vision.prepare_page(photo)
    assert pp.page_found
    rh, rw = pp.rectified.shape[:2]
    assert rh > rw and abs(rh / rw - math.sqrt(2)) < 0.03          # Hochformat, 1:sqrt(2)
    assert _corner_error(pp, Hm, page) < 0.01
    assert pp.paper.kind == "kariert" and pp.paper.fmt == "A4"
    assert pp.paper.has_punch_holes
    ppm = pp.quality.px_per_mm
    assert abs(pp.paper.grid_spacing_px / ppm - 5.0) < 0.3
    assert 15 * ppm <= pp.paper.left_cut_px <= 26 * ppm            # Lochrand links abgeschnitten
    for arr in (pp.enhanced, pp.clean, pp.ink):
        assert arr.shape == (rh, rw) and arr.dtype == np.uint8
    assert set(np.unique(pp.ink)) <= {0, 255}


def test_scan_is_not_warped():
    page = _page("kariert", "A4", 8.0, seed=3)
    pp = vision.prepare_page(page.image)
    assert not pp.page_found and pp.homography is None and pp.rotation_deg == 0.0
    assert pp.rectified.shape == page.image.shape
    assert pp.paper.kind == "kariert" and pp.paper.fmt == "A4"
    assert not any("Blattränder" in w for w in pp.quality.warnings)


def test_scan_deskew():
    page = _page("liniert", "A4", 8.0, seed=4)
    h, w = page.image.shape[:2]
    M = cv2.getRotationMatrix2D((w / 2, h / 2), 3.0, 1.0)
    img = cv2.warpAffine(page.image, M, (w, h), borderMode=cv2.BORDER_REPLICATE)
    pp = vision.prepare_page(img)
    assert not pp.page_found
    assert abs(pp.rotation_deg + 3.0) < 0.3                       # Korrektur gegen die Drehung
    assert pp.homography is not None
    assert pp.paper.kind == "liniert" and pp.paper.has_margin_line


@pytest.mark.parametrize("rot", [92, 268])
def test_landscape_photo_is_turned_upright(rot):
    page = _page("kariert", "A4", 8.0, holes=True, seed=5)
    photo, Hm, _ = make_photo(page, canvas=(3200, 2400), rot_deg=rot, seed=6)
    pp = vision.prepare_page(photo)
    assert pp.page_found
    assert _corner_error(pp, Hm, page) < 0.02                      # Lochrand -> links, aufrecht


@pytest.mark.parametrize("kind,fmt,kw,exp_kind,exp_fmt", [
    ("kariert", "A5", {}, "kariert", "A5"),
    ("blanko", "A4", {}, "blanko", "unbekannt"),
    ("liniert", "A4", {}, "liniert", None),
])
def test_paper_kind(kind, fmt, kw, exp_kind, exp_fmt):
    pp = vision.prepare_page(_page(kind, fmt, 8.0, seed=7, **kw).image)
    assert pp.paper.kind == exp_kind
    if exp_fmt:
        assert pp.paper.fmt == exp_fmt


def test_detect_page_false_keeps_image():
    page = _page("blanko", "A4", 6.0, seed=8)
    photo, _, _ = make_photo(page, canvas=(1200, 1600), seed=9)
    pp = vision.prepare_page(photo, detect_page=False)
    assert not pp.page_found and pp.rectified.shape == photo.shape
