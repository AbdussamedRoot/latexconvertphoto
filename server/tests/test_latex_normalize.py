import pytest

from notiz2paper.latex import align, edit_distance, multi_align, norm_tokens, normalize, tokenize


def test_tokenize_positions():
    s = r"\nabla_{a} \xi^b\,\\ x"
    toks = tokenize(s)
    assert [t.text for t in toks] == ["\\nabla", "_", "{", "a", "}", "\\xi", "^", "b", "\\,", "\\\\", "x"]
    for t in toks:
        assert s[t.start:t.end] == t.text


@pytest.mark.parametrize("a,b", [
    (r"\xi^{a}", r"\xi^a"),
    (r"x^a_b", r"x_b^a"),
    (r"\left( x + y \right)", "(x+y)"),
    (r"\bigl[ A, B \bigr]", "[A,B]"),
    (r"a \, b \; c \! d \quad e~f", "abcdef"),
    (r"\dfrac{1}{2}", r"\tfrac12"),
    (r"\displaystyle \int f", r"\int f"),
    ("α + ∇_a ξ^b ≤ ∞", r"\alpha+\nabla_a\xi^b\le\infty"),
    (r"x \to 0", r"x \rightarrow 0"),
    (r"a \ne b \ge c", r"a \neq b \geq c"),
    (r"\star F", r"\ast F"),
    (r"\star F", "*F"),
    (r"f^{\prime}(r)", "f'(r)"),
    (r"f^\prime", "f'"),
    (r"\lbrace x \rbrace", r"\{x\}"),
    (r"\mathrm{d}x", "dx"),
    (r"\text{d}x", "dx"),
    (r"\operatorname{d} x", "dx"),
    (r"\mathrm{e}^{i\pi}", "e^{i\\pi}"),
    (r"\operatorname{tr} A", r"\text{tr} A"),
    (r"\boxed{E = mc^2}", "E=mc^2"),
    (r"E = mc^2 \tag{1}\label{eq:e}", "E=mc^2"),
    (r"a &= b \\", "a=b"),
    (r"R_{ab} = 0,", "R_{ab}=0"),
    (r"R_{ab} = 0 .", "R_{ab}=0"),
    (r"{\nabla}_a \xi_b", r"\nabla_a\xi_b"),
    (r"{\rm d}s", "ds"),
    (r"\vec v", r"\vec{v}"),
    ("x²", "x^2"),
    ("−1", "-1"),
])
def test_equivalent(a, b):
    assert normalize(a) == normalize(b)


@pytest.mark.parametrize("a,b", [
    (r"T^a{}_b", r"T^a_b"),
    (r"x^{ab}", r"x^a b"),
    (r"\epsilon", r"\varepsilon"),
    (r"\epsilon", r"\in"),
    (r"\varepsilon", r"\in"),
    (r"\phi", r"\varphi"),
    ("ϕ", "φ"),
    ("ϵ", "ε"),
    (r"\xi_{a,b}", r"\xi_{ab}"),
    (r"\xi_{a;b}", r"\xi_{a,b}"),
    (r"\nabla_{[a}\xi_{b]}", r"\nabla_a\xi_b"),
    (r"\xi^a", r"\zeta^a"),
])
def test_different(a, b):
    assert normalize(a) != normalize(b)


def test_unicode_greek_variants():
    assert normalize("ε") == r"\varepsilon"
    assert normalize("ϵ") == r"\epsilon"
    assert normalize("φ") == r"\varphi"
    assert normalize("ϕ") == r"\phi"
    assert normalize("∈") == r"\in"


def test_comma_inside_index_kept_and_trailing_removed():
    assert normalize(r"\xi_{a,b},") == r"\xi_{a,b}"
    assert normalize(r"A_{b,a}") == r"A_{b,a}"


def test_control_word_spacing_in_output():
    assert normalize(r"\alpha b") == r"\alpha b"
    assert normalize(r"\alpha b") != normalize(r"\alphab")


def test_text_mode():
    a = "Die  Metrik $g_{ab}$ ist „schön“ – oder?"
    b = 'Die Metrik $g_{a b}$ ist "schön" - oder?'
    assert normalize(a, "text") == normalize(b, "text")
    assert normalize(r"Sei \(\xi^{a}\) gegeben", "text") == normalize(r"Sei $\xi^a$ gegeben", "text")
    assert normalize("z.~B. ``so''", "text") == normalize('z. B. "so"', "text")


def test_norm_tokens_text_has_math_tokens():
    toks = norm_tokens(r"Sei $\xi^{a}$.", "text")
    assert toks == ["S", "e", "i", " ", "$", "\\xi", "^", "a", "$", "."]


def test_edit_distance_and_align():
    assert edit_distance("kitten", "sitting") == 3
    assert edit_distance(["\\xi", "^", "a"], ["\\zeta", "^", "a"]) == 1
    al = align(list("abc"), list("axc"))
    assert al == [(0, 0), (1, 1), (2, 2)]
    al = align(list("abc"), list("ac"))
    assert (1, None) in al and len(al) == 3
    al = align([], list("ab"))
    assert al == [(None, 0), (None, 1)]


def test_multi_align_columns():
    cols = multi_align([list("abc"), list("abc"), list("axc"), list("abxc")])
    assert all(len(c) == 4 for c in cols)
    rows = [[c[k] for c in cols if c[k] is not None] for k in range(4)]
    assert rows == [list("abc"), list("abc"), list("axc"), list("abxc")]
    assert sum(1 for c in cols if None not in c and len(set(c)) == 1) == 2
