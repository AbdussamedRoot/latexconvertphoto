import pytest

from notiz2paper.recognize.render import LatexRenderer, find_pdflatex, is_safe_latex

pytestmark = pytest.mark.skipif(find_pdflatex() is None, reason="pdflatex nicht installiert")


def test_render_formula_and_text(tmp_path):
    r = LatexRenderer(cache_dir=tmp_path)
    res = r.render_many([("formel", r"\nabla_{a}\xi_{b} = -\nabla_{b}\xi_{a}"),
                         ("text", "Hier 50 % und $x_1$ mit # und &"),
                         ("formel", r"\unsicher{\nu}{v} + \unleserlich")])
    for x in res:
        assert x.error is None, x.error
        assert x.image is not None and x.image.ndim == 2
        assert x.image.shape[0] > 10 and x.image.shape[1] > 10
        assert x.image.min() < 128  # es wurde Tinte gesetzt


def test_render_error_is_reported(tmp_path):
    res = LatexRenderer(cache_dir=tmp_path).render_one("formel", r"\frac{a}{")
    assert res.image is None and res.error


def test_dangerous_commands_are_rejected(tmp_path):
    assert not is_safe_latex(r"\input{/etc/passwd}")
    assert not is_safe_latex(r"\immediate\write18{rm -rf /}")
    res = LatexRenderer(cache_dir=tmp_path).render_one("formel", r"\input{/etc/passwd}")
    assert res.image is None and "nicht erlaubt" in res.error


def test_cache_is_used(tmp_path):
    r = LatexRenderer(cache_dir=tmp_path)
    a = r.render_one("formel", "E = mc^{2}")
    b = r.render_one("formel", "E = mc^{2}")
    assert a.error is None and b.error is None
    assert (a.image == b.image).all()
