from notiz2paper.latex import consensus
from notiz2paper.types import UncertainSpan


def _marked(r):
    return [(r.text[s.start:s.end], s.alternatives) for s in r.uncertain_spans]


def test_einig_prefers_most_frequent_original():
    r = consensus([r"\xi^{a}", r"\xi^a", r"\xi^a"])
    assert r.level == "einig" and r.text == r"\xi^a" and r.agreement == 1.0
    assert r.uncertain_spans == [] and r.alternatives == []
    assert r.votes == {r"\xi^a": 3}


def test_mehrheit_marks_minority_position():
    r = consensus([r"\nabla_a \xi_b", r"\nabla_a \zeta_b", r"\nabla_a \xi_b"])
    assert r.level == "mehrheit"
    assert r.text == r"\nabla_a \xi_b"
    assert r.alternatives == [r"\nabla_a \zeta_b"]
    assert _marked(r) == [(r"\xi", [r"\zeta"])]
    assert isinstance(r.uncertain_spans[0], UncertainSpan)


def test_uneinig_medoid_and_spans():
    r = consensus(["a+b", "a+c", "a+d"])
    assert r.level == "uneinig"
    assert r.text == "a+b" and r.chosen_index == 0
    assert _marked(r) == [("b", ["c", "d"])]


def test_spans_expand_to_balanced_braces():
    r = consensus([r"\frac{a}{b} = c", r"\frac{x+y}{d} = c", r"\frac{a}{b} = c"])
    for s in r.uncertain_spans:
        part = r.text[s.start:s.end]
        assert part.count("{") == part.count("}")
    assert r.level == "mehrheit"


def test_spans_stay_inside_arguments():
    r = consensus([r"\frac{a}{b}", r"\frac{c}{d}", r"\frac{a}{b}"])
    assert _marked(r) == [("a", ["c"]), ("b", ["d"])]


def test_expand_span_over_several_arguments_takes_command():
    from notiz2paper.latex.consensus import expand_math_span
    t = r"x + \frac{a}{b} = c"
    s, e = expand_math_span(t, t.index("a"), t.index("b") + 1)
    assert t[s:e] == r"\frac{a}{b}"
    t = r"x^a b"
    s, e = expand_math_span(t, t.index("a"), len(t))
    assert t[s:e] == "x^a b"
    t = r"\left( a + b \right) c"
    s, e = expand_math_span(t, t.index("b"), t.index("c") + 1)
    assert t[s:e] == t


def test_insertion_and_deletion():
    r = consensus([r"R_{ab} = 0", r"R_{ab} + R = 0", r"R_{ab} = 0"])
    assert r.level == "mehrheit" and r.uncertain_spans
    s = r.uncertain_spans[0]
    assert r.text[s.start:s.end].count("{") == r.text[s.start:s.end].count("}")


def test_weights_decide_majority():
    r = consensus(["a", "b"], weights=[1.0, 3.0])
    assert r.level == "mehrheit" and r.text == "b" and r.chosen_index == 1
    r = consensus(["a", "b"])
    assert r.level == "uneinig"


def test_empty_candidates():
    r = consensus(["", "  "])
    assert r.level == "leer" and r.text == "" and r.chosen_index == -1
    r = consensus(["", r"\xi", r"\xi"])
    assert r.level == "einig" and r.chosen_index == 1


def test_unsicher_marker_counts_as_uncertainty():
    r = consensus([r"\xi^{\unsicher{a}{\alpha}}", r"\xi^a", r"\xi^a"])
    assert r.level == "mehrheit"
    assert r.text == r"\xi^a"              # Original ohne Marker bevorzugt
    assert _marked(r) == [("a", [r"\alpha"])]


def test_all_unsicher_keeps_marker_in_text():
    c = r"\xi^{\unsicher{a}{\alpha}}"
    r = consensus([c, c, c])
    assert r.level == "mehrheit" and r.text == c
    assert any(r"\alpha" in s.alternatives for s in r.uncertain_spans)


def test_unleserlich():
    r = consensus([r"x \unleserlich y", "x z y", "x z y"])
    assert r.illegible and r.level == "mehrheit" and r.text == "x z y"
    assert _marked(r) == [("z", [r"\unleserlich"])]
    r = consensus([r"x \unleserlich", r"x \unleserlich", r"x \unleserlich"])
    assert r.level == "einig" and r.illegible


def test_text_mode_marks_words_and_math_segments():
    r = consensus(["Sei $\\xi^a$ ein Feld.", "Sei $\\zeta^a$ ein Feld.", "Sei $\\xi^a$ ein Feld."], mode="text")
    assert r.level == "mehrheit"
    assert _marked(r) == [("$\\xi^a$", ["$\\zeta^a$"])]
    r = consensus(["Die Killinggleichung gilt.", "Die Killinggleichnng gilt.", "Die Killinggleichung gilt."],
                  mode="text")
    assert _marked(r) == [("Killinggleichung", ["Killinggleichnng"])]


def test_agreement_fraction():
    r = consensus(["abcd", "abcd", "abxd"])
    assert 0.7 < r.agreement < 0.8
