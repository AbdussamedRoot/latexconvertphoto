"""Schnelle Tests des Testsatz-Generators (notiz2paper.synth)."""
from __future__ import annotations

import json

import numpy as np
import pytest

from notiz2paper.synth import inkml


def _bank_or_skip():
    from notiz2paper.synth import symbols
    try:
        return symbols.get_bank()
    except FileNotFoundError:
        pytest.skip("Symbolbank (Cache oder MathWriting-Daten) nicht verfügbar")


INK = """<ink xmlns="http://www.w3.org/2003/InkML">
  <annotation type="label">x^{2}</annotation><annotation type="normalizedLabel">x^{2}</annotation>
  <annotation type="sampleId">00000000000000ab</annotation>
  <trace id="0">0 0 0.0,10 10 5.0,20 20 9.0</trace><trace id="1">0 20 12.0, 20 0 15.0</trace>
</ink>"""


def test_inkml_parse():
    ink = inkml.parse_inkml_string(INK)
    assert ink.label == "x^{2}" and ink.sample_id == "00000000000000ab"
    assert len(ink.strokes) == 2 and ink.strokes[0].shape == (3, 2)
    assert ink.bbox() == (0.0, 0.0, 20.0, 20.0)


def test_symbols_available():
    _bank_or_skip()
    from notiz2paper.synth import available_symbols
    syms = available_symbols()
    for s in ["a", "k", "\\xi", "\\nabla", "\\partial", "\\kappa", "\\Omega", "\\wedge", "\\int", "\\oint",
              "\\epsilon", "\\in", "\\sqrt", "=", "+", "(", "\\cdot"]:
        assert s in syms, s


def test_compose_scripts_smaller_and_missing_symbol():
    _bank_or_skip()
    from notiz2paper.synth import MissingSymbolError, compose_formula, render_formula_ink
    rng = np.random.default_rng(0)
    fi = compose_formula(r"R_{bca}{}^{d}\xi_{d}=\frac{\kappa A}{4\pi}", 30, rng)
    base = [g for g in fi.glyphs if g.label == "R"][0]
    sub = [g for g in fi.glyphs if g.label == "b"][0]
    hb = base.box[3] - base.box[1]
    hs = sub.box[3] - sub.box[1]
    assert hs < 0.85 * hb                      # Index sichtbar kleiner
    assert sub.box[3] > base.box[3] - 2        # und tiefer gesetzt
    assert any(g.label == "\\frac" for g in fi.glyphs)
    tight = compose_formula(r"R_{bca}{}^{d}", 30, np.random.default_rng(0), index_tightness=1.0)
    st = [g for g in tight.glyphs if g.label == "b"][0]
    assert st.box[3] - st.box[1] < hs * 1.05
    img = render_formula_ink(r"\nabla_{a}\xi_{b}=0", 30, rng, ink="bleistift")
    assert img.alpha.max() > 0.3 and img.alpha.shape[1] > img.alpha.shape[0]
    with pytest.raises(MissingSymbolError):
        compose_formula(r"\ell+\star", 30, rng)


def test_text_line():
    _bank_or_skip()
    from notiz2paper.synth import compose_text_line
    ti = compose_text_line("Größe des Horizonts für $\\xi^{a}$:", 30, np.random.default_rng(1))
    assert len(ti.strokes) > 20
    assert ti.bbox[2] - ti.bbox[0] > 10 * 30


def test_content_bank_renders():
    _bank_or_skip()
    from notiz2paper.synth.content import PHYSIK_FORMELN, SAETZE, get_pools
    pools = get_pools()
    assert len(PHYSIK_FORMELN) >= 60 and len(pools.formeln) == len(PHYSIK_FORMELN)
    assert len(SAETZE) >= 30 and len(pools.saetze) == len(SAETZE)


def test_make_page_and_write(tmp_path):
    _bank_or_skip()
    from notiz2paper.synth import PageSpec, gt_to_tex, make_page, write_sample
    spec = PageSpec(paper="kariert", fmt="A5", ink="schwarz", seed=3, px_per_mm=5, photo_size=(600, 800),
                    n_text=1, n_formel=3, n_eingerahmt=1, n_durchgestrichen=1, anteil_physik=1.0,
                    holes=True, rotation_deg=3.0)
    photo, gt = make_page(spec)
    assert photo.shape == (800, 600, 3) and photo.dtype == np.uint8
    assert gt["quelle"] == "synthetisch" and len(gt["blatt_ecken_foto"]) == 4
    typen = [b["typ"] for b in gt["bloecke"]]
    assert "eingerahmt" in typen and "durchgestrichen" in typen
    for b in gt["bloecke"]:
        assert len(b["quad_foto"]) == 4 and b["bbox_flach"][2] > b["bbox_flach"][0]
        for x, y in b["quad_foto"]:
            assert 0 <= x <= 600 and 0 <= y <= 800
    tex = gt_to_tex(gt)
    assert "\\boxed{" in tex and "% DURCHGESTRICHEN:" in tex and "\\[" in tex
    write_sample(tmp_path, "t01", photo, gt)
    assert (tmp_path / "t01.jpg").stat().st_size > 1000
    d = json.loads((tmp_path / "t01.json").read_text(encoding="utf-8"))
    assert d["id"] == "t01" and d["bloecke"]


def test_line_dataset(tmp_path):
    _bank_or_skip()
    from notiz2paper.synth import make_line_dataset
    recs = make_line_dataset(tmp_path, 3, seed=2, px_per_mm=6)
    lines = (tmp_path / "labels.jsonl").read_text(encoding="utf-8").strip().splitlines()
    assert len(recs) == 3 == len(lines)
    assert all((tmp_path / r["datei"]).exists() for r in recs)
