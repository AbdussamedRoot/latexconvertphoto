import shutil
import subprocess

import pytest

from notiz2paper.recognize.assemble import _align_line, convert_markers, page_to_tex, standalone_document
from notiz2paper.types import Item


def _it(i, kind, latex, **kw):
    return Item(id=f"p1-{i:03d}", page=1, kind=kind, latex=latex, bbox=(0, i * 10, 100, 8), **kw)


def test_convert_markers():
    s = convert_markers(r"a + \unsicher{\nu}{v} = \unleserlich")
    assert r"\nzpunsicher{\nu}{v}" in s and r"\nzpunleserlich" in s
    assert r"\unsicher" not in s and r"\unleserlich" not in s


@pytest.mark.parametrize("src,exp", [
    (r"a = b", r"a &= b"),
    (r"\frac{a=b}{c} = d", r"\frac{a=b}{c} &= d"),
    (r"x \leq y", r"x &\leq y"),
    (r"\boxed{a = b}", r"&\boxed{a = b}"),
    (r"a + b", r"&a + b"),
])
def test_align_line(src, exp):
    assert _align_line(src) == exp


def test_page_to_tex_keeps_content_and_marks_uncertainty():
    items = [
        _it(1, "text", "Wir betrachten den Killingvektor $\\xi^{a}$.", confidence="gruen"),
        _it(2, "formel", r"\nabla_{(a}\xi_{b)} = 0", confidence="gruen"),
        _it(3, "durchgestrichen", r"x = 5", confidence="gruen"),
        _it(4, "formel", r"\kappa^{2} = -\tfrac{1}{2} \nabla^{a}\xi^{b}\nabla_{a}\xi_{b}", confidence="gelb", group="g1"),
        _it(5, "formel", r"= \unleserlich", confidence="rot", group="g1"),
        _it(6, "formel", r"M = 2 \Omega_{H} J + \frac{\kappa A}{4\pi}", confidence="gruen", boxed=True),
    ]
    tex = page_to_tex(items, label="Seite 1")
    assert "Killingvektor" in tex
    assert r"\nabla_{(a}\xi_{b)} = 0" in tex
    # Durchgestrichenes nur als Kommentar
    assert "% durchgestrichen (ignoriert): x = 5" in tex
    assert "\nx = 5" not in tex
    # Gruppe als align, unleserlich mit \todo
    assert r"\begin{align}" in tex and r"\todo{unleserlich}" in tex
    assert r"\nzppruefen{rot}" in tex and r"\nzppruefen{gelb}" in tex
    assert r"\boxed{M = 2 \Omega_{H} J + \frac{\kappa A}{4\pi}}" in tex


@pytest.mark.skipif(shutil.which("pdflatex") is None, reason="pdflatex nicht installiert")
def test_standalone_document_compiles(tmp_path):
    items = [
        _it(1, "text", r"Text mit \unsicher{v}{\nu} und \unleserlich.", confidence="rot"),
        _it(2, "formel", r"a = \unsicher{\nu}{v}", confidence="gelb", group="g"),
        _it(3, "formel", r"= b", confidence="gelb", group="g"),
        _it(4, "formel", r"E = mc^{2}", boxed=True, confidence="gruen"),
        _it(5, "randnotiz", r"Vorzeichen prüfen", confidence="gruen"),
    ]
    doc = standalone_document(page_to_tex(items))
    (tmp_path / "t.tex").write_text(doc, "utf-8")
    p = subprocess.run(["pdflatex", "-interaction=nonstopmode", "-halt-on-error", "t.tex"],
                       cwd=tmp_path, capture_output=True, text=True, timeout=120)
    assert p.returncode == 0, p.stdout[-2000:]
    assert (tmp_path / "t.pdf").exists()


def test_convert_markers_text_mode_wraps_math_readings():
    s = convert_markers(r"Der Vektor \unsicher{v}{\nu} ist $\unsicher{\xi}{\zeta}^{a}$.", text_mode=True)
    assert r"\nzpunsicher{v}{$\nu$}" in s
    assert r"$\nzpunsicher{\xi}{\zeta}^{a}$" in s
    nested = convert_markers(r"a \unsicher{\unleserlich}{x}", text_mode=False)
    assert r"\nzpunsicher{\nzpunleserlich }{x}" in nested
