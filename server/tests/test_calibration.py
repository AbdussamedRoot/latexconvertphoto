import shutil

import cv2
import numpy as np
import pytest

from notiz2paper.profile import calibration as cal

pytestmark = pytest.mark.skipif(shutil.which("pdflatex") is None, reason="pdflatex nicht installiert")


def _raster(pdf, px_per_mm=6.0):
    import pypdfium2 as pdfium
    doc = pdfium.PdfDocument(str(pdf))
    img = doc[0].render(scale=px_per_mm * 25.4 / 72).to_numpy()
    return cv2.cvtColor(img[..., :3].copy(), cv2.COLOR_RGB2BGR)


def test_symbol_layout_fits_on_sheets():
    assert len(cal.SYMBOLS) == len(set(cal.SYMBOLS))
    assert cal.n_sheets() * cal.cells_per_sheet() >= len(cal.SYMBOLS)
    for s in [r"\nu", r"\xi", r"\zeta", r"\omega", r"\partial", r"\delta", r"\wedge", r"\nabla", "1", "l", "I"]:
        assert s in cal.SYMBOLS


def test_sheet_roundtrip_with_simulated_photo(tmp_path):
    pdfs = cal.make_sheets(tmp_path / "blatt")
    assert len(pdfs) == cal.n_sheets()
    page = _raster(pdfs[0])
    s = page.shape[1] / cal.PAGE_W
    filled = [0, 1, 7, 20, 33]
    for idx in filled:
        x0, y0, x1, y1 = cal.cell_rect(idx)
        cx, cy = (x0 + x1) / 2 * s, (y0 + cal.HEADER + y1) / 2 * s
        cv2.line(page, (int(cx - 3 * s), int(cy + 3 * s)), (int(cx + 3 * s), int(cy - 3 * s)), (40, 40, 40), 3)
        cv2.circle(page, (int(cx), int(cy)), int(2 * s), (40, 40, 40), 2)
    h, w = page.shape[:2]
    src = np.float32([[0, 0], [w, 0], [w, h], [0, h]])
    dst = np.float32([[60, 40], [w - 30, 90], [w - 10, h - 20], [20, h - 70]])
    big = cv2.warpPerspective(page, cv2.getPerspectiveTransform(src, dst), (w + 40, h + 40),
                              borderValue=(180, 170, 160))
    res = cal.extract_glyphs(big, tmp_path / "profil")
    assert res.sheet == 0 and res.found_markers == 4
    got = {cal.SYMBOLS[i] for i in filled}
    assert set(res.glyphs) == got
    for files in res.glyphs.values():
        for f in files:
            assert (tmp_path / "profil" / f).exists()


def test_missing_markers_gives_german_hint(tmp_path):
    blank = np.full((800, 600, 3), 255, np.uint8)
    res = cal.extract_glyphs(blank, tmp_path / "profil")
    assert res.found_markers == 0 and res.glyphs == {}
    assert "Ecken-Marker" in res.warnings[0]
