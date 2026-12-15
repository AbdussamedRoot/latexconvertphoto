import pytest

from notiz2paper.eval.metrics import aggregate, format_report, score_page
from notiz2paper.latex import Block, parse_page_tex

GT = [
    Block("text", "Killinggleichung:"),
    Block("formel", r"\nabla_a \xi_b + \nabla_b \xi_a = 0"),
    Block("formel", r"R_{ab} = 0", group="g1"),
    Block("formel", r"G_{ab} = 8\pi T_{ab}", group="g1"),
]


def test_perfect_page_with_equivalent_spelling():
    pred = [{"kind": "text", "latex": "Killinggleichung:", "confidence": "gruen"},
            {"kind": "formel", "latex": r"\nabla_{a}\xi_{b}+\nabla_{b}\xi_{a}=0", "confidence": "gruen"},
            {"kind": "formel", "latex": r"R_{ab}=0,", "confidence": "gruen", "group": "x"},
            {"kind": "formel", "latex": r"G_{ab} = 8 \pi T_{ab}", "confidence": "gelb", "group": "x"}]
    sc = score_page(pred, GT)
    assert sc.formula_errors == 0 and sc.n_exact == 3 and sc.exact_rate == 1.0
    assert sc.text_errors == 0 and sc.total_cer == 0.0
    assert [p["confidence"] for p in sc.pairs] == ["gruen", "gruen", "gelb"]


def test_errors_omission_and_insertion():
    pred = [{"kind": "formel", "latex": r"\nabla_a \zeta_b + \nabla_b \xi_a = 0", "confidence": "gelb"},
            {"kind": "formel", "latex": r"G_{ab} = 8\pi T_{ab}", "confidence": "gruen"}]
    sc = score_page(pred, GT)
    assert sc.n_gt_formulas == 3 and sc.n_pred_formulas == 2 and sc.n_exact == 1
    # 1 Ersetzung (zeta statt xi) + Auslassung von R_{ab}=0 (8 Token: R _ { a b } = 0)
    assert sc.formula_errors == 1 + 8
    assert [p["pred"] is None for p in sc.pairs] == [False, True, False]
    assert sc.formula_cer == pytest.approx(9 / sc.formula_tokens)
    assert sc.text_errors == len("Killinggleichung:") and sc.text_cer == 1.0
    sc = score_page([{"kind": "formel", "latex": "a = b"}, {"kind": "formel", "latex": "x = 1"}],
                    [Block("formel", "a=b")])
    assert sc.formula_errors == 3 and sc.n_exact == 1 and sc.pairs[1]["gt"] is None


def test_markers_in_prediction():
    gt = [Block("formel", r"\xi^a = 0")]
    sc = score_page([{"kind": "formel", "latex": r"\unsicher{\xi}{\zeta}^a = 0", "confidence": "gelb"}], gt)
    assert sc.formula_errors == 0 and sc.n_exact == 1 and sc.pairs[0]["marked"]
    sc = score_page([{"kind": "formel", "latex": r"\unleserlich^a = 0", "confidence": "gruen"}], gt)
    assert sc.formula_errors == 1 and sc.n_exact == 0 and sc.pairs[0]["marked"]


def test_gt_align_block_split_into_lines():
    gt = parse_page_tex(r"\begin{align*} a &= b \\ c &= d \end{align*}")
    sc = score_page([{"kind": "formel", "latex": "a = b"}, {"kind": "formel", "latex": "c = d"}], gt)
    assert sc.n_exact == 2 and sc.formula_errors == 0
    sc = score_page([{"kind": "formel", "latex": r"a = b \\ c = d"}], gt)   # Vorhersage als ein Block
    assert sc.n_exact == 2


def test_aggregate_and_calibration():
    s1 = score_page([{"kind": "formel", "latex": r"\nabla_a \xi_b + \nabla_b \xi_a = 0", "confidence": "gruen"},
                     {"kind": "formel", "latex": r"R_{ab} = 1", "confidence": "rot"},
                     {"kind": "formel", "latex": r"G_{ab} = 8\pi T_{ab}", "confidence": "gelb"}], GT)
    s2 = score_page([{"kind": "formel", "latex": "y = 2", "confidence": "gruen"}], [Block("formel", "y = 3")])
    agg = aggregate([s1, s2])
    assert agg["n_seiten"] == 2 and agg["n_gt_formulas"] == 4 and agg["n_exact"] == 2
    assert agg["formula_errors"] == 2
    assert agg["formula_cer"] == pytest.approx(2 / agg["formula_tokens"])
    assert agg["ampel"]["gruen"] == {"n": 2, "exakt": 1, "anteil_exakt": 0.5}
    assert agg["ampel"]["rot"]["n"] == 1 and agg["ampel"]["rot"]["exakt"] == 0
    assert agg["n_falsch"] == 2 and agg["fehler_erkennungsrate"] == 0.5
    assert agg["fehlalarm_quote"] == 0.5
    rep = format_report(agg, title="V1: Test")
    assert rep.startswith("# V1: Test") and "Ampel-Kalibrierung" in rep and "| grün | 2 | 1 | 50.0 % |" in rep


def test_empty_pages():
    sc = score_page([], [])
    assert sc.formula_cer == 0.0 and sc.exact_rate == 1.0 and sc.total_cer == 0.0
    agg = aggregate([sc])
    assert agg["fehler_erkennungsrate"] is None
    assert "–" in format_report(agg, title="leer")


def test_aufrecht_kursiv_zaehlt_nicht():
    from notiz2paper.eval import metrics as m
    from notiz2paper.latex.texparse import Block
    gt = [Block(kind="formel", latex=r"tr_{B}(\rho)=\sigma")]
    pred = [{"kind": "formel", "latex": r"\mathrm{tr}_{B}(\rho)=\sigma", "confidence": "gruen"}]
    assert m.score_page(pred, gt).n_exact == 1
    # \mathrm{d} bleibt wie bisher gleich d; \mathbf ist sichtbar und zählt weiter
    pred2 = [{"kind": "formel", "latex": r"\mathbf{tr}_{B}(\rho)=\sigma", "confidence": "gruen"}]
    assert m.score_page(pred2, gt).n_exact == 0
    m.UPRIGHT_TOLERANT = False
    try:
        assert m.score_page(pred, gt).n_exact == 0
    finally:
        m.UPRIGHT_TOLERANT = True
