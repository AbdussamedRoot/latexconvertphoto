"""Beispielinhalt für Galerie, Vorschau und den automatischen Kompiliertest.

Inhalt: eine Herleitung der Schwarzschild-Lösung in Walds Notation, auf Deutsch und Englisch.
Dazu gibt es eigene Fassungen für Lernskript (Kästen, Ergänzung [E]), Übungsblatt (Aufgaben
mit Lösungen) und Formelsammlung. Das ist ausdrücklich Beispielinhalt der App, keine Nutzerdaten.
"""
from __future__ import annotations

from pathlib import Path

from ..dokument import Abschnitt, Autor, Block, Dokument, Metadaten

BEISPIEL_DIR = Path(__file__).resolve().parent / "daten" / "_beispiel"
POTENTIAL = str(BEISPIEL_DIR / "potential.png")

LITERATUR = r"""@article{schwarzschild1916,
  author  = {Schwarzschild, Karl},
  title   = {{\"U}ber das Gravitationsfeld eines Massenpunktes nach der {E}insteinschen Theorie},
  journal = {Sitzungsberichte der K{\"o}niglich Preussischen Akademie der Wissenschaften},
  year    = {1916},
  pages   = {189--196}
}

@book{wald1984,
  author    = {Wald, Robert M.},
  title     = {General Relativity},
  publisher = {University of Chicago Press},
  address   = {Chicago},
  year      = {1984}
}

@article{smarr1973,
  author  = {Smarr, Larry},
  title   = {Mass Formula for {K}err Black Holes},
  journal = {Phys. Rev. Lett.},
  volume  = {30},
  pages   = {71--73},
  year    = {1973},
  doi     = {10.1103/PhysRevLett.30.71}
}
"""

ANSATZ = r"ds^2 = -e^{2\alpha(r)}\,dt^2 + e^{2\beta(r)}\,dr^2 + r^2\,d\Omega^2"
CHRISTOFFEL = [
    r"\Gamma^{t}{}_{tr} = \alpha'",
    r"\Gamma^{r}{}_{tt} = e^{2(\alpha-\beta)}\,\alpha'",
    r"\Gamma^{r}{}_{rr} = \beta'",
    r"\Gamma^{\theta}{}_{r\theta} = \Gamma^{\phi}{}_{r\phi} = \frac{1}{r}",
]
RICCI = [
    r"R_{tt} = e^{2(\alpha-\beta)}\bigl(\alpha'' + \alpha'^2 - \alpha'\beta' + 2\alpha'/r\bigr)",
    r"R_{rr} = -\alpha'' - \alpha'^2 + \alpha'\beta' + 2\beta'/r",
]
LOESUNG = r"\left(r\,e^{-2\beta}\right)' = 1 \quad\Rightarrow\quad e^{-2\beta} = 1 - \frac{2M}{r}"
METRIK = r"ds^2 = -\Bigl(1-\frac{2M}{r}\Bigr)dt^2 + \frac{dr^2}{1-2M/r} + r^2\,d\Omega^2"
KAPPA = (r"\kappa^2 = -\frac{1}{2}\left(\nabla^a\xi^b\right)\left(\nabla_a\xi_b\right)\Big|_{r=2M}"
         r" = \frac{1}{16M^2}")
SMARR = r"M = 2\,\Omega_H J + \frac{\kappa A}{4\pi} = \frac{1}{4M}\cdot\frac{16\pi M^2}{4\pi} = M"

_T = {
    "de": {
        "titel": "Die Schwarzschild-Lösung: eine Herleitung in Walds Notation",
        "kurztitel": "Schwarzschild-Lösung",
        "abstract": (r"Wir leiten die statische, kugelsymmetrische Vakuumlösung der Einsteingleichungen her. "
                     r"Aus dem Ansatz $ds^2=-e^{2\alpha}dt^2+e^{2\beta}dr^2+r^2d\Omega^2$ folgen die "
                     r"Christoffel-Symbole und der Ricci-Tensor; die Bedingung $R_{ab}=0$ liefert die "
                     r"Schwarzschild-Metrik. Zum Schluss bestimmen wir die Oberflächengravitation "
                     r"$\kappa=1/(4M)$ und prüfen die Smarr-Formel."),
        "keys": ["Allgemeine Relativitätstheorie", "Schwarzschild-Metrik", "Killing-Vektor", "Smarr-Formel"],
        "danke": "Ich danke meiner Physiklehrkraft für hilfreiche Hinweise.",
        "foerderung": "Diese Arbeit wurde nicht gefördert.",
        "daten": "Für diese Arbeit wurden keine Daten erzeugt oder ausgewertet.",
        "ki": ("Die handschriftlichen Notizen wurden mit Notiz2Paper (Claude) in LaTeX übertragen. "
               "Inhalt, Rechnungen und Schlussfolgerungen stammen vom Autor."),
        "datum": "15. Dezember 2026",
        "einl": (r"Gesucht ist die allgemeinste statische, kugelsymmetrische Lösung der "
                 r"Vakuum-Einsteingleichungen $R_{ab}=0$~\cite{schwarzschild1916}. Wir verwenden die "
                 r"abstrakte Indexnotation nach Wald~\cite{wald1984}."),
        "setup1": "Für die Metrik machen wir den Ansatz",
        "setup2": (r"mit $d\Omega^2 = d\theta^2 + \sin^2\theta\,d\phi^2$. Der Killing-Vektor "
                   r"$\xi^a = (\partial_t)^a$ beschreibt die Zeitunabhängigkeit."),
        "rech1": "Die nichtverschwindenden Christoffel-Symbole sind unter anderem",
        "rech2": "Damit ergeben sich die Komponenten des Ricci-Tensors",
        "rech3": (r"Aus $e^{2(\beta-\alpha)}R_{tt} + R_{rr} = \frac{2}{r}(\alpha'+\beta') = 0$ folgt "
                  r"$\alpha = -\beta$ (nach Umskalierung von $t$). Die $\theta\theta$-Komponente liefert dann"),
        "erg1": "Damit ist die Metrik bestimmt:",
        "erg2": (r"Gleichung~\eqref{eq:schwarzschild} ist die Schwarzschild-Metrik. Bei $r = 2M$ liegt der "
                 r"Ereignishorizont; Abbildung~\ref{fig:potential} zeigt das effektive Potential für Lichtstrahlen."),
        "bild": (r"Effektives Potential $V(r) = \left(1-\frac{2M}{r}\right)\frac{L^2}{r^2}$ für Lichtstrahlen; "
                 r"das Maximum liegt bei $r = 3M$."),
        "disk": (r"Für $r > 2M$ ist $\xi^a$ zeitartig, auf dem Horizont lichtartig. Die Oberflächengravitation "
                 r"folgt aus"),
        "anh_titel": "Kontrolle mit der Smarr-Formel",
        "anh": (r"Für Kerr gilt die Smarr-Formel~\cite{smarr1973}. Mit $J = 0$ und $A = 16\pi M^2$ folgt"),
        # Lernskript
        "def_titel": "Schwarzschild-Radius",
        "def_text": r"Der Schwarzschild-Radius einer Masse $M$ ist",
        "erg_text": r"Für die Sonne ist $r_s \approx 2{,}95\,\mathrm{km}$.",
        "satz_titel": "Birkhoff",
        "satz": ("Jede kugelsymmetrische Lösung der Vakuum-Einsteingleichungen ist statisch und stimmt lokal "
                 "mit der Schwarzschild-Lösung überein."),
        "beweis_titel": "Skizze",
        "beweis1": r"Aus $R_{tr} = 0$ folgt, dass $\beta$ nicht von $t$ abhängt. Die Kombination",
        "beweis2": (r"liefert $\alpha = -\beta$, und $R_{\theta\theta} = 0$ ergibt "
                    r"$e^{-2\beta} = 1 - 2M/r$."),
        "merke_titel": "Schwarzschild-Metrik",
        "horizont": r"Bei $r = 2M$ liegt der Ereignishorizont.",
        "bsp_titel": "Oberflächengravitation",
        "bsp": (r"Für Schwarzschild ist $\kappa = \frac{1}{4M}$; die Hawking-Temperatur ist "
                r"$T_H = \frac{\kappa}{2\pi}$."),
        "bem": r"Die Koordinatensingularität bei $r = 2M$ verschwindet in Kruskal-Koordinaten.",
        # Übungsblatt
        "aufgaben": "Aufgaben",
        "a1_titel": "Christoffel-Symbole",
        "a1": (r"Berechne für die Metrik $ds^2 = -e^{2\alpha(r)}dt^2 + e^{2\beta(r)}dr^2 + r^2 d\Omega^2$ die "
               r"Christoffel-Symbole $\Gamma^{t}{}_{tr}$ und $\Gamma^{r}{}_{tt}$."),
        "a2_titel": "Oberflächengravitation",
        "a2": r"Zeige, dass die Oberflächengravitation des Schwarzschild-Horizonts $\kappa = 1/(4M)$ ist.",
        "l2": (r"Für $ds^2 = -f\,dt^2 + f^{-1}dr^2 + r^2 d\Omega^2$ mit $f = 1 - 2M/r$ ist "
               r"$\kappa = \frac{1}{2}f'(r_h)$:"),
        # Formelsammlung
        "f_metrik": "Metrik und Ableitung", "f_kruemmung": "Krümmung", "f_killing": "Killing-Vektoren",
        "f_schw": "Schwarzschild", "f_kerr": "Kerr und Smarr", "f_formen": "Differentialformen",
    },
    "en": {
        "titel": "The Schwarzschild solution: a derivation in Wald's notation",
        "kurztitel": "Schwarzschild solution",
        "abstract": (r"We derive the static, spherically symmetric vacuum solution of Einstein's equations. "
                     r"From the ansatz $ds^2=-e^{2\alpha}dt^2+e^{2\beta}dr^2+r^2d\Omega^2$ we obtain the "
                     r"Christoffel symbols and the Ricci tensor; the condition $R_{ab}=0$ yields the "
                     r"Schwarzschild metric. Finally we compute the surface gravity $\kappa=1/(4M)$ and check "
                     r"the Smarr formula."),
        "keys": ["General relativity", "Schwarzschild metric", "Killing vector", "Smarr formula"],
        "danke": "I thank my physics teacher for helpful comments.",
        "foerderung": "This work received no funding.",
        "daten": "No data were created or analysed in this work.",
        "ki": ("The handwritten notes were transcribed to LaTeX with Notiz2Paper (Claude). "
               "Content, calculations and conclusions are the author's own."),
        "datum": "15 December 2026",
        "einl": (r"We look for the most general static, spherically symmetric solution of the vacuum Einstein "
                 r"equations $R_{ab}=0$~\cite{schwarzschild1916}. We use the abstract index notation of "
                 r"Wald~\cite{wald1984}."),
        "setup1": "For the metric we make the ansatz",
        "setup2": (r"with $d\Omega^2 = d\theta^2 + \sin^2\theta\,d\phi^2$. The Killing vector "
                   r"$\xi^a = (\partial_t)^a$ expresses time independence."),
        "rech1": "Among the non-vanishing Christoffel symbols are",
        "rech2": "The components of the Ricci tensor are then",
        "rech3": (r"From $e^{2(\beta-\alpha)}R_{tt} + R_{rr} = \frac{2}{r}(\alpha'+\beta') = 0$ we get "
                  r"$\alpha = -\beta$ (after rescaling $t$). The $\theta\theta$ component then gives"),
        "erg1": "This determines the metric:",
        "erg2": (r"Equation~\eqref{eq:schwarzschild} is the Schwarzschild metric. The event horizon is at "
                 r"$r = 2M$; Figure~\ref{fig:potential} shows the effective potential for light rays."),
        "bild": (r"Effective potential $V(r) = \left(1-\frac{2M}{r}\right)\frac{L^2}{r^2}$ for light rays; "
                 r"the maximum is at $r = 3M$."),
        "disk": (r"For $r > 2M$ the vector $\xi^a$ is timelike; on the horizon it is null. The surface gravity "
                 r"follows from"),
        "anh_titel": "Check with the Smarr formula",
        "anh": r"For Kerr the Smarr formula~\cite{smarr1973} holds. With $J = 0$ and $A = 16\pi M^2$ we get",
        "def_titel": "Schwarzschild radius",
        "def_text": r"The Schwarzschild radius of a mass $M$ is",
        "erg_text": r"For the Sun, $r_s \approx 2.95\,\mathrm{km}$.",
        "satz_titel": "Birkhoff",
        "satz": ("Every spherically symmetric solution of the vacuum Einstein equations is static and locally "
                 "isometric to the Schwarzschild solution."),
        "beweis_titel": "Sketch",
        "beweis1": r"From $R_{tr} = 0$ it follows that $\beta$ does not depend on $t$. The combination",
        "beweis2": r"gives $\alpha = -\beta$, and $R_{\theta\theta} = 0$ yields $e^{-2\beta} = 1 - 2M/r$.",
        "merke_titel": "Schwarzschild metric",
        "horizont": r"The event horizon is at $r = 2M$.",
        "bsp_titel": "Surface gravity",
        "bsp": (r"For Schwarzschild, $\kappa = \frac{1}{4M}$; the Hawking temperature is "
                r"$T_H = \frac{\kappa}{2\pi}$."),
        "bem": r"The coordinate singularity at $r = 2M$ disappears in Kruskal coordinates.",
        "aufgaben": "Exercises",
        "a1_titel": "Christoffel symbols",
        "a1": (r"For the metric $ds^2 = -e^{2\alpha(r)}dt^2 + e^{2\beta(r)}dr^2 + r^2 d\Omega^2$, compute the "
               r"Christoffel symbols $\Gamma^{t}{}_{tr}$ and $\Gamma^{r}{}_{tt}$."),
        "a2_titel": "Surface gravity",
        "a2": r"Show that the surface gravity of the Schwarzschild horizon is $\kappa = 1/(4M)$.",
        "l2": (r"For $ds^2 = -f\,dt^2 + f^{-1}dr^2 + r^2 d\Omega^2$ with $f = 1 - 2M/r$ we have "
               r"$\kappa = \frac{1}{2}f'(r_h)$:"),
        "f_metrik": "Metric and derivative", "f_kruemmung": "Curvature", "f_killing": "Killing vectors",
        "f_schw": "Schwarzschild", "f_kerr": "Kerr and Smarr", "f_formen": "Differential forms",
    },
}


def _metadaten(sprache: str) -> Metadaten:
    t = _T[sprache]
    return Metadaten(
        titel=t["titel"], kurztitel=t["kurztitel"], sprache=sprache,
        autoren=[Autor("Max Mustermann", [0], email="max.mustermann@example.org", orcid="0000-0002-1825-0097",
                       korrespondierend=True)],
        affiliationen=["Independent researcher"],
        abstract=t["abstract"], schluesselwoerter=list(t["keys"]), danksagung=t["danke"],
        foerderung=t["foerderung"], datenverfuegbarkeit=t["daten"], ki_erklaerung=t["ki"],
        schule="Muster-Gymnasium", fach="Physik" if sprache == "de" else "Physics", kurs="Q1",
        lehrkraft="Frau Beispiel" if sprache == "de" else "Ms Example", schuljahr="2026/27",
        datum=t["datum"], ort="Musterstadt",
    )


def _artikel(sprache: str) -> list[Abschnitt]:
    t = _T[sprache]
    return [
        Abschnitt(art="einleitung", bloecke=[Block("text", inhalt=t["einl"])]),
        Abschnitt(art="setup", bloecke=[
            Block("text", inhalt=t["setup1"]),
            Block("formel", inhalt=ANSATZ, label="eq:ansatz"),
            Block("text", inhalt=t["setup2"]),
        ]),
        Abschnitt(art="rechnung", bloecke=[
            Block("text", inhalt=t["rech1"]),
            Block("herleitung", zeilen=list(CHRISTOFFEL), label="eq:christoffel"),
            Block("text", inhalt=t["rech2"]),
            Block("herleitung", zeilen=list(RICCI), label="eq:ricci"),
            Block("text", inhalt=t["rech3"]),
            Block("formel", inhalt=LOESUNG, label="eq:loesung"),
        ]),
        Abschnitt(art="ergebnisse", bloecke=[
            Block("text", inhalt=t["erg1"]),
            Block("formel", inhalt=METRIK, eingerahmt=True, label="eq:schwarzschild"),
            Block("text", inhalt=t["erg2"]),
            Block("bild", pfad=POTENTIAL, unterschrift=t["bild"], label="fig:potential", breite=0.8),
        ]),
        Abschnitt(art="diskussion", bloecke=[
            Block("text", inhalt=t["disk"]),
            Block("formel", inhalt=KAPPA, label="eq:kappa"),
        ]),
        Abschnitt(art="anhang", titel=t["anh_titel"], bloecke=[
            Block("text", inhalt=t["anh"]),
            Block("formel", inhalt=SMARR, label="eq:smarr"),
        ]),
    ]


def _lernskript(sprache: str) -> list[Abschnitt]:
    t = _T[sprache]
    return [
        Abschnitt(art="einleitung", bloecke=[
            Block("kasten", typ="definition", titel=t["def_titel"], kinder=[
                Block("text", inhalt=t["def_text"]),
                Block("formel", inhalt=r"r_s = 2M = \frac{2GM}{c^2}", nummeriert=False),
            ]),
            Block("text", inhalt=t["erg_text"], ergaenzung=True),
        ]),
        Abschnitt(art="rechnung", bloecke=[
            Block("kasten", typ="satz", titel=t["satz_titel"], kinder=[Block("text", inhalt=t["satz"])]),
            Block("kasten", typ="beweis", titel=t["beweis_titel"], kinder=[
                Block("text", inhalt=t["beweis1"]),
                Block("formel", inhalt=r"e^{2(\beta-\alpha)}R_{tt} + R_{rr} = \frac{2}{r}\left(\alpha' + \beta'\right) = 0",
                      nummeriert=False),
                Block("text", inhalt=t["beweis2"]),
            ]),
        ]),
        Abschnitt(art="ergebnisse", bloecke=[
            Block("kasten", typ="merke", titel=t["merke_titel"], kinder=[
                Block("formel", inhalt=METRIK, eingerahmt=True, label="eq:schwarzschild"),
            ]),
            Block("text", inhalt=t["horizont"]),
            Block("bild", pfad=POTENTIAL, unterschrift=t["bild"], label="fig:potential", breite=0.7),
            Block("kasten", typ="beispiel", titel=t["bsp_titel"], kinder=[Block("text", inhalt=t["bsp"])]),
            Block("kasten", typ="bemerkung", kinder=[Block("text", inhalt=t["bem"])]),
        ]),
    ]


def _uebung(sprache: str) -> list[Abschnitt]:
    t = _T[sprache]
    return [Abschnitt(titel=t["aufgaben"], bloecke=[
        Block("kasten", typ="aufgabe", titel=t["a1_titel"], kinder=[Block("text", inhalt=t["a1"])]),
        Block("kasten", typ="loesung", kinder=[Block("herleitung", nummeriert=False, zeilen=[
            r"\Gamma^{t}{}_{tr} = \frac{1}{2}g^{tt}\partial_r g_{tt} = \alpha'",
            r"\Gamma^{r}{}_{tt} = -\frac{1}{2}g^{rr}\partial_r g_{tt} = e^{2(\alpha-\beta)}\alpha'",
        ])]),
        Block("kasten", typ="aufgabe", titel=t["a2_titel"], kinder=[Block("text", inhalt=t["a2"])]),
        Block("kasten", typ="loesung", kinder=[
            Block("text", inhalt=t["l2"]),
            Block("formel", nummeriert=False, inhalt=(r"\kappa = \frac{1}{2}\,\frac{d}{dr}\left(1-\frac{2M}{r}\right)"
                                                    r"\Big|_{r=2M} = \frac{M}{r^2}\Big|_{r=2M} = \frac{1}{4M}")),
        ]),
    ])]


def _formeln(sprache: str) -> list[Abschnitt]:
    t = _T[sprache]

    def f(x: str) -> Block:
        return Block("formel", inhalt=x, nummeriert=False)
    return [
        Abschnitt(titel=t["f_metrik"], bloecke=[
            f(r"\Gamma^{a}{}_{bc} = \frac{1}{2}g^{ad}\left(\partial_b g_{dc} + \partial_c g_{bd} - \partial_d g_{bc}\right)"),
            f(r"\nabla_a v^b = \partial_a v^b + \Gamma^{b}{}_{ac}v^c")]),
        Abschnitt(titel=t["f_kruemmung"], bloecke=[
            f(r"R_{abc}{}^{d}\omega_d = \left(\nabla_a\nabla_b - \nabla_b\nabla_a\right)\omega_c"),
            f(r"R_{ac} = R_{abc}{}^{b}, \qquad G_{ab} = R_{ab} - \frac{1}{2}R\,g_{ab} = 8\pi T_{ab}")]),
        Abschnitt(titel=t["f_killing"], bloecke=[
            f(r"\nabla_{(a}\xi_{b)} = 0"), f(r"\nabla_a\nabla_b\xi_c = -R_{bca}{}^{d}\xi_d")]),
        Abschnitt(titel=t["f_schw"], bloecke=[
            f(METRIK), f(r"\kappa = \frac{1}{4M}, \qquad A = 16\pi M^2")]),
        Abschnitt(titel=t["f_kerr"], bloecke=[
            f(r"M = 2\,\Omega_H J + \frac{\kappa A}{4\pi}"),
            f(r"r_\pm = M \pm \sqrt{M^2 - a^2}, \qquad \Omega_H = \frac{a}{r_+^2 + a^2}")]),
        Abschnitt(titel=t["f_formen"], bloecke=[
            f(r"d\omega(X,Y) = X\left(\omega(Y)\right) - Y\left(\omega(X)\right) - \omega\left([X,Y]\right)"),
            f(r"\star\star\,\omega = (-1)^{p(n-p)+1}\,\omega \quad \text{(Lorentz)}")]),
    ]


ARTEN = ("artikel", "lernskript", "uebung", "formeln")


def beispiel_dokument(sprache: str = "de", art: str = "artikel") -> Dokument:
    """Beispielinhalt in der gewünschten Sprache (de/en) und Art (artikel, lernskript, uebung, formeln)."""
    sprache = sprache if sprache in _T else "de"
    bau = {"artikel": _artikel, "lernskript": _lernskript, "uebung": _uebung, "formeln": _formeln}[art]
    literatur = LITERATUR if art == "artikel" else ""
    return Dokument(metadaten=_metadaten(sprache), abschnitte=bau(sprache), literatur=literatur).ids_vergeben()
