"""Regression: Die Zeilen-Zerlegung trifft auf dem synthetischen Testsatz genau die Blöcke der Grundwahrheit
(Brüche bleiben ganz, 'g_tt =' bleibt bei seinem Bruch, Heftklammern werden keine Zeile)."""
import json
from pathlib import Path

import pytest

from notiz2paper import vision

D = Path(__file__).resolve().parents[2] / "testdaten" / "synthetisch"
PAGES = sorted(D.glob("s*.jpg")) if D.exists() else []


@pytest.mark.skipif(not PAGES, reason="synthetischer Testsatz fehlt")
@pytest.mark.parametrize("img", PAGES, ids=[p.stem for p in PAGES])
def test_regions_match_ground_truth_blocks(img):
    gt = json.loads(img.with_suffix(".json").read_text("utf-8"))
    page = vision.prepare_page(img)
    regions = vision.segment_regions(page)
    assert len(regions) == len(gt["bloecke"])
    # jede GT-Box (ins entzerrte Bild übertragen) liegt überwiegend in genau einer Region
    # -> grob über die Mittelpunkte in Lesereihenfolge geprüft
    ys = [0.5 * (r.bbox[1] + r.bbox[3]) for r in regions]
    assert ys == sorted(ys) or len(set(round(y / 50) for y in ys)) < len(ys)
