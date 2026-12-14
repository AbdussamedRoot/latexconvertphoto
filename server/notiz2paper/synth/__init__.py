"""Testsatz-Generator für Notiz2Paper: synthetische Handyfotos handschriftlicher
Physik-Notizen mit exakt bekanntem LaTeX (Handschrift aus MathWriting, CC BY-NC-SA 4.0).

Wichtigste API::

    from notiz2paper.synth import PageSpec, make_page, write_sample
    foto, gt = make_page(PageSpec(paper="kariert", ink="blau", seed=1, n_eingerahmt=1))
    write_sample("ausgabe", "s01", foto, gt)

Weitere Bausteine: ``render_formula_ink`` (LaTeX -> Handschrift), ``render_text_ink``,
``available_symbols``, ``make_line_dataset``, ``make_paper``, ``simulate_photo``.
"""
from .compose import compose_formula, mathtext_layout, missing_symbols, render_formula_ink
from .inkml import Ink, load_inkml, parse_inkml_string
from .page import (Block, PageSpec, encode_jpeg, gt_to_tex, layout_page, make_line_dataset, make_page,
                   write_sample)
from .paper import Paper, PaperSpec, make_paper, make_paper_patch
from .photo import PhotoEffects, PhotoResult, map_points, simulate_photo
from .render import InkImage, Pen, composite, make_pen, render_ink, render_strokes
from .symbols import (Glyph, MissingSymbolError, SymbolBank, available_symbols, get_bank,
                      get_expressions, mathwriting_dir)
from .text import compose_text_line, render_text_ink
from .writer import Writer

__all__ = [
    "PageSpec", "make_page", "write_sample", "gt_to_tex", "make_line_dataset", "encode_jpeg",
    "render_formula_ink", "compose_formula", "mathtext_layout", "missing_symbols",
    "render_text_ink", "compose_text_line", "available_symbols", "MissingSymbolError",
    "SymbolBank", "Glyph", "get_bank", "get_expressions", "mathwriting_dir",
    "Ink", "load_inkml", "parse_inkml_string", "InkImage", "Pen", "make_pen", "render_ink",
    "render_strokes", "composite", "Paper", "PaperSpec", "make_paper", "make_paper_patch",
    "PhotoEffects", "PhotoResult", "simulate_photo", "map_points", "Writer", "Block", "layout_page",
]
