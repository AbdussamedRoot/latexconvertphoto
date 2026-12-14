import pytest

from notiz2paper.latex import check_document, check_formula

# Korrekte Formeln (ART nach Wald u. a.) – hier darf KEINE Warnung kommen.
GOOD = [
    r"\nabla_a \xi_b + \nabla_b \xi_a = 0",
    r"G_{ab} = R_{ab} - \frac{1}{2} R g_{ab} = 8\pi T_{ab}",
    r"\nabla_a\nabla_b\xi_c = -R_{bca}{}^d\xi_d",
    r"R_{abcd} = -R_{bacd} = R_{cdab}",
    r"R_{a[bcd]} = 0",
    r"\nabla_{[e}R_{ab]cd} = 0",
    r"R_{abcd} + R_{acdb} + R_{adbc} = 0",
    r"R_{ac} = R_{abc}{}^b",
    r"R = g^{ab}R_{ab}",
    r"g_{ab} = \eta_{ab} + \phi k_a k_b",
    r"g^{ab}k_a k_b = 0",
    r"\nabla^a F_{ab} = -4\pi j_b",
    r"\nabla_{[a}F_{bc]} = 0",
    r"F_{ab} = \nabla_a A_b - \nabla_b A_a = 2\nabla_{[a}A_{b]}",
    r"F_{ab} = A_{b,a} - A_{a,b}",
    r"\xi_{a;b} + \xi_{b;a} = 0",
    r"\xi_{(a;b)} = 0",
    r"T^{\mu\nu}{}_{;\nu} = 0",
    r"M = -\frac{1}{8\pi}\int_S \epsilon_{abcd}\nabla^c\xi^d",
    r"J = \frac{1}{16\pi}\int_S \epsilon_{abcd}\nabla^c\psi^d",
    r"M = 2\Omega_H J + \frac{\kappa A}{4\pi}",
    r"de^a + \omega^a{}_b \wedge e^b = 0",
    r"R^a{}_b = d\omega^a{}_b + \omega^a{}_c\wedge\omega^c{}_b",
    r"\omega_{ab} = -\omega_{ba}",
    r"g_{tt} = -f(r)",
    r"g_{t\phi} = -\omega h(r)",
    r"\partial_r f = \frac{2M}{r^2}",
    r"f'(r) = \frac{2M}{r^2}",
    r"ds^2 = -f(r)\,dt^2 + \frac{dr^2}{h(r)} + r^2 d\Omega^2",
    r"\xi^a = (\partial/\partial t)^a",
    r"\xi^a = \left(\frac{\partial}{\partial t}\right)^a",
    r"\chi^a = \xi^a + \Omega_H \psi^a",
    r"\kappa^2 = -\frac{1}{2}(\nabla^a\chi^b)(\nabla_a\chi_b)",
    r"\chi^a\nabla_a\chi^b = \kappa\chi^b",
    r"\nabla_a(\xi^b\xi_b) = -2\kappa\xi_a",
    r"\Omega_H = \left.\frac{d\phi}{dt}\right|_{r=r_+}",
    r"A = 4\pi r_+^2",
    r"r_\pm = M \pm \sqrt{M^2 - a^2}",
    r"\phi_t^* g_{ab} = g_{ab}",
    r"\Sigma_t \cap \Sigma_{t'} = \emptyset",
    r"\Gamma^a_{bc} = \frac{1}{2}g^{ad}(\partial_b g_{dc} + \partial_c g_{bd} - \partial_d g_{bc})",
    r"R^\rho{}_{\sigma\mu\nu} = \partial_\mu\Gamma^\rho_{\nu\sigma} - \partial_\nu\Gamma^\rho_{\mu\sigma}"
    r" + \Gamma^\rho_{\mu\lambda}\Gamma^\lambda_{\nu\sigma} - \Gamma^\rho_{\nu\lambda}\Gamma^\lambda_{\mu\sigma}",
    r"R_{ab} - \frac{1}{2}Rg_{ab} + \Lambda g_{ab} = 8\pi T_{ab}",
    r"T_{ab} = \frac{1}{4\pi}\left(F_{ac}F_b{}^c - \frac{1}{4}g_{ab}F_{de}F^{de}\right)",
    r"T_{ab} = (\rho + p)u_a u_b + p g_{ab}",
    r"T^a{}_b = \mathrm{diag}(-\rho, p, p, p)",
    r"x^\mu = (t, r, \theta, \phi)",
    r"g_{tt} = -e^{2\nu}",
    r"\psi = e^{-i\omega t}",
    r"\frac{d^2 x^a}{d\tau^2} + \Gamma^a_{bc}\frac{dx^b}{d\tau}\frac{dx^c}{d\tau} = 0",
    r"v = v^a \frac{\partial}{\partial x^a}",
    r"\frac{\partial x^a}{\partial x^b} = \delta^a_b",
    r"ds^2 = g_{\mu\nu}dx^\mu dx^\nu",
    r"\delta_{ij} x^i x^j = r^2",
    r"(\nabla\times B)_i = \epsilon_{ijk}\partial_j B_k",
    r"g_{ab} = \eta_{\mu\nu} e^\mu{}_a e^\nu{}_b",
    r"[\nabla_a, \nabla_b]\omega_c = R_{abc}{}^d\omega_d",
    r"\mathcal{L}_\xi g_{ab} = 2\nabla_{(a}\xi_{b)}",
    r"K_{ab} = -\frac{1}{2}\mathcal{L}_n h_{ab}",
    r"h_{ab} = g_{ab} + n_a n_b",
    r"K = h^{ab}K_{ab}",
    r"E = m_e c^2",
    r"\sum_{n=0}^\infty a_n r^n = f(r)",
    r"\delta^a{}_b \xi^b = \xi^a",
    r"u^a u_a = -1",
    r"\epsilon_{abcd}\epsilon^{abcd} = -24",
    r"\Box\phi = 0",
    r"\nabla_a\nabla^a\phi = 0",
    r"\xi^a{}_{;b}\xi^b = 0, \quad R = 0",
    r"F = dA, \quad dF = 0",
    r"d{*F} = 4\pi {*j}",
    r"\nabla_a T^{ab} = 0 \text{ für alle } b",
    r"\Lambda^{a'}{}_b x^b = x^{a'}",
    r"g_{ab} = -f(r)(dt)_a(dt)_b + h(r)^{-1}(dr)_a(dr)_b",
    r"\nabla^a\xi_a = 0 \Rightarrow \xi^a = 0",
    r"\xi^a \nabla_a \xi^b = \kappa \xi^b \quad \text{auf dem Horizont}",
    r"\kappa = \lim (V a), \quad a = \sqrt{a^b a_b}",
    r"\int_a^b f(x)\,dx = F(b) - F(a)",
    r"\int d^4x \sqrt{-g}\, R",
    r"R_{abcd} = R_{cdab} = \ldots",
    r"\begin{pmatrix} a & b \\ c & d \end{pmatrix}",
    r"f(x) = \begin{cases} 1 & x > 0 \\ 0 & \text{sonst} \end{cases}",
    r"\nabla_a \xi_b = \nabla_{[a}\xi_{b]}",
    r"\xi^a = \unsicher{\delta}{\partial}^a_b \xi^b",
    r"T_{\mathrm{eff}} = 2 T_{max}",
    r"\rho_c = \frac{3H^2}{8\pi G}",
    r"\mathcal{O}(r^{-2})",
    r"\Delta = r^2 - 2Mr + a^2",
    r"\rho^2 = r^2 + a^2\cos^2\theta",
    r"\frac{dx^\mu}{d\lambda} = k^\mu",
    r"j^a = \rho u^a",
    r"[0, 2\pi)",
    r"x \in [0, 1)",
    r"\Big( \frac{a}{b} \Big]",
]


@pytest.mark.parametrize("f", GOOD)
def test_no_false_alarm(f):
    assert [w.message for w in check_formula(f)] == []


@pytest.mark.parametrize("f,expected", [
    (r"\nabla_a \xi_b + \nabla_b \xi_c = 0", "Freie Indizes der Summanden stimmen nicht überein"),
    (r"T_{ab} = \xi_a", "Freie Indizes stimmen nicht überein: links {a, b}, rechts {a}"),
    (r"\nabla_b \xi_b = 0", "Summenindex b steht in ∇_b ξ_b zweimal unten"),
    (r"\nabla^b \xi^b = 0", "zweimal oben"),
    (r"\xi_a = \eta^a", "Freier Index a steht links unten, rechts oben"),
    (r"\nabla_a\xi_a\eta^a = 0", "Index a kommt in ∇_a ξ_a η^a dreimal vor"),
    (r"f(r = 2", "Klammer ( wird nicht geschlossen"),
    (r"x)", "Klammer ) wird nicht geöffnet"),
    (r"{a", "Klammer { wird nicht geschlossen"),
    (r"a}", "Klammer } wird nicht geöffnet"),
    (r"\left( x", "\\left( wird nicht durch \\right geschlossen"),
    (r"x \right)", "\\right) ohne passendes \\left"),
    (r"\begin{cases} x \end{array}", "\\begin{cases} wird mit \\end{array} geschlossen"),
    (r"\begin{pmatrix} x", "Umgebung pmatrix wird nicht geschlossen"),
    (r"\nabla_{[a}\xi_{b} = 0", "Antisymmetrisierung [a… wird nicht geschlossen"),
    (r"T_{(ab} = 0", "Symmetrisierung (a… wird nicht geschlossen"),
    (r"\nabla_{a}\xi_{b]} = 0", "Antisymmetrisierung …b] wird nicht geöffnet"),
    (r"T_{[a]} = 0", "Antisymmetrisierung [a] umfasst nur einen Index"),
    (r"R_{ab} - \frac{1}{2} R g_{a} = 8\pi T_{ab}", "Freie Indizes der Summanden"),
    (r"(\nabla_a \xi_b + \nabla_c \xi_b)\eta^b = 0", "Freie Indizes der Summanden"),
    (r"\nabla_\mu F^{\mu\nu} = J^\mu", "links {ν}, rechts {μ}"),
])
def test_detects(f, expected):
    msgs = [w.message for w in check_formula(f)]
    assert any(expected in m for m in msgs), msgs


def test_warning_has_span_and_code():
    w = check_formula(r"f(r = 2")[0]
    assert w.code == "klammer" and w.span == (1, 2)


def test_options_label_symbols_and_coordinates():
    assert check_formula(r"\nabla_a \xi^a = \rho_b")            # b als Index: Fehler
    assert not check_formula(r"\nabla_a \xi^a = \rho_b", label_symbols={r"\rho_b"})
    assert not check_formula(r"g_{uv} = -1")                      # u, v keine Index-Buchstaben
    assert check_formula(r"T_{ab} = \xi_a", coordinate_names=set())
    assert not check_formula(r"T_{ab} = \xi_a", index_letters={"x"})


def test_never_raises_on_garbage():
    for s in ["", "}}}{{{", r"\frac{", "^_^_", r"\left", r"\begin{", "$$", r"\unsicher{a}"]:
        assert isinstance(check_formula(s), list)


def test_document_confusion_pairs():
    docs = [r"\xi^a\nabla_a\xi^b = 0", r"\nabla_a\xi^a = 0", r"\xi^a \xi_a = -V^2", r"\zeta^a k_a = 0"]
    res = check_document(docs)
    assert [w.message for w in res[3]] == ["ζ^a taucht nur hier auf – sonst steht überall ξ^a. Verlesen?"]
    assert all(not r for r in res[:3])


def test_document_no_warning_when_balanced_usage():
    docs = [r"\xi^a k_a = 0", r"\zeta^a k_a = 1", r"\xi^b = \zeta^b", r"\xi^c"]
    assert all(not r for r in check_document(docs))


def test_document_glossary():
    docs = [r"M = 2\Omega_H J", r"\Omega_h = 0", r"x = \omega_H J", r"\Omega_H = 1"]
    res = check_document(docs, glossary=[r"\Omega_H", r"\Sigma_t"])
    assert res[0] == [] and res[3] == []
    assert "Ω_h weicht vom Glossar ab (dort Ω_H). Verlesen?" in [w.message for w in res[1]]
    assert any("ω_H weicht vom Glossar ab" in w.message for w in res[2])
