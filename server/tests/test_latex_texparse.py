from notiz2paper.latex import Block, blocks_to_tex, parse_page_tex

PAGE = r"""\documentclass{article}
\usepackage{amsmath}
\begin{document}
Killingvektoren erfüllen $\nabla_{(a}\xi_{b)} = 0$. % Randbemerkung wird ignoriert
Daraus folgt
\[ \nabla_a\nabla_b\xi_c = -R_{bca}{}^d\xi_d \]
% SKIZZE: Lichtkegel
\begin{align*}
  \kappa^2 &= -\tfrac12 (\nabla^a\chi^b)(\nabla_a\chi_b) \\
  M &= 2\Omega_H J + \frac{\kappa A}{4\pi} \nonumber
\end{align*}
$$\boxed{E = mc^2}$$
\begin{equation}
  R_{ab} = 0 \label{eq:vak}
\end{equation}
\todo{unleserlich} am Rand, 50\% sicher
\end{document}
"""


def test_parse_page():
    bl = parse_page_tex(PAGE)
    kinds = [b.kind for b in bl]
    assert kinds == ["text", "text", "formel", "skizze", "formel", "formel", "formel", "formel", "text"]
    assert bl[0].latex == r"Killingvektoren erfüllen $\nabla_{(a}\xi_{b)} = 0$."
    assert bl[2].latex == r"\nabla_a\nabla_b\xi_c = -R_{bca}{}^d\xi_d" and bl[2].group is None
    assert bl[4].group == bl[5].group == "g1"
    assert "&" not in bl[4].latex and bl[4].latex.startswith(r"\kappa^2 =")
    assert bl[5].latex == r"M = 2\Omega_H J + \frac{\kappa A}{4\pi}"
    assert bl[6].boxed and bl[6].latex == "E = mc^2"
    assert bl[7].latex == "R_{ab} = 0"
    assert bl[8].latex == r"\todo{unleserlich} am Rand, 50\% sicher"


def test_inner_aligned_is_split():
    bl = parse_page_tex(r"\[ \begin{aligned} a &= b \\ &= c \end{aligned} \]")
    assert [b.latex for b in bl] == ["a = b", "= c"]
    assert bl[0].group == bl[1].group is not None


def test_matrix_rows_not_split():
    bl = parse_page_tex(r"\[ A = \begin{pmatrix} 1 & 0 \\ 0 & 1 \end{pmatrix} \]")
    assert len(bl) == 1 and "&" in bl[0].latex


def test_linebreak_spacing_not_display():
    bl = parse_page_tex("Erste Zeile\\\\[2pt]\nZweite Zeile")
    assert [b.latex for b in bl] == ["Erste Zeile", "Zweite Zeile"]


def test_roundtrip():
    bl = parse_page_tex(PAGE)
    assert parse_page_tex(blocks_to_tex(bl)) == bl
    assert blocks_to_tex([]) == ""
    assert parse_page_tex(blocks_to_tex([Block("formel", "x", True, None)])) == [Block("formel", "x", True, None)]
