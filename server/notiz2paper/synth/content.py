"""Inhalte für synthetische Seiten.

(a) ``PHYSIK_FORMELN``: Formeln aus dem Themenfeld (Wald, Smarr-Formel für Kerr,
    Kerr-Schild Single Copy, Differentialformen, Tetraden) in sauberem,
    MathWriting-ähnlich normalisiertem LaTeX (Indizes immer in Klammern,
    ``^{\\prime}``, keine ``\\mathrm``/Leerzeichen). Verwechslungskandidaten
    (ν/v, ξ/ζ, ω/w, α/a, ∂/δ/d, ε/∈, κ/k, 1/l) sind bewusst eingestreut.
(b) ``SAETZE``: kurze deutsche Sätze/Kommentare aus Herleitungen, teils mit Inline-Mathe.
(c) ``mathwriting_auswahl()``: echte, komplett handgeschriebene Ausdrücke aus
    MathWriting ``test/`` (Ground Truth = ``normalizedLabel``).
Dazu ``HERLEITUNGEN`` (zweizeilige „=“-Ketten) und ``ERGEBNISSE`` (für Rahmen).
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

import numpy as np

# ---------------------------------------------------------------------------
# (a) Physik-Formeln
# ---------------------------------------------------------------------------

PHYSIK_FORMELN: list[str] = [
    # Killing-Vektoren, Krümmung
    r"\nabla_{a}\xi_{b}+\nabla_{b}\xi_{a}=0",
    r"\nabla_{(a}\xi_{b)}=0",
    r"\nabla_{[a}\xi_{b]}=\nabla_{a}\xi_{b}",
    r"\xi_{a;b}=-\xi_{b;a}",
    r"\nabla_{a}\nabla_{b}\xi_{c}=-R_{bca}{}^{d}\xi_{d}",
    r"\nabla^{a}\nabla_{a}\xi_{b}=-R_{bc}\xi^{c}",
    r"\nabla_{a}(\nabla^{a}\xi^{b})=-R^{b}{}_{c}\xi^{c}",
    r"\kappa^{2}=-\frac{1}{2}(\nabla^{a}\xi^{b})(\nabla_{a}\xi_{b})",
    r"\chi^{b}\nabla_{b}\chi^{a}=\kappa\chi^{a}",
    r"\chi^{a}=\xi^{a}+\Omega_{H}\psi^{a}",
    r"\xi^{a}=(\frac{\partial}{\partial t})^{a}",
    r"\psi^{a}=(\frac{\partial}{\partial\phi})^{a}",
    r"R_{ab}-\frac{1}{2}Rg_{ab}=8\pi T_{ab}",
    r"R_{ab}=0",
    r"\Gamma^{c}{}_{ab}=\frac{1}{2}g^{cd}(\partial_{a}g_{bd}+\partial_{b}g_{ad}-\partial_{d}g_{ab})",
    r"\nabla_{a}A_{b}=\partial_{a}A_{b}-\Gamma^{c}{}_{ab}A_{c}",
    r"\nabla^{a}T_{ab}=0",
    # Komar-Integrale, Smarr
    r"M=-\frac{1}{8\pi}\int_{S}\epsilon_{abcd}\nabla^{c}\xi^{d}",
    r"J=\frac{1}{16\pi}\int_{S}\epsilon_{abcd}\nabla^{c}\psi^{d}",
    r"M=2\int_{\Sigma_{t}}(T_{ab}-\frac{1}{2}Tg_{ab})n^{a}\xi^{b}dV",
    r"\oint_{S}\epsilon_{abcd}\nabla^{c}\xi^{d}=-8\pi M",
    r"M=2\Omega_{H}J+\frac{\kappa A}{4\pi}",
    r"\delta M=\frac{\kappa}{8\pi}\delta A+\Omega_{H}\delta J",
    r"T=\frac{\kappa}{2\pi}",
    r"\epsilon_{abcd}\epsilon^{abcd}=-24",
    # Kerr
    r"\Delta=r^{2}-2Mr+a^{2}",
    r"\Delta=(r-r_{+})(r-r_{-})",
    r"\Sigma=r^{2}+a^{2}cos^{2}\theta",
    r"r_{\pm}=M\pm\sqrt{M^{2}-a^{2}}",
    r"r_{+}r_{-}=a^{2}",
    r"r_{+}+r_{-}=2M",
    r"\Omega_{H}=\frac{a}{r_{+}^{2}+a^{2}}",
    r"A=4\pi(r_{+}^{2}+a^{2})",
    r"\kappa=\frac{r_{+}-r_{-}}{2(r_{+}^{2}+a^{2})}",
    r"\frac{\kappa A}{4\pi}=\sqrt{M^{2}-a^{2}}",
    r"2\Omega_{H}J=\frac{a^{2}}{r_{+}}",
    r"J=aM",
    r"g_{tt}=-1+\frac{2Mr}{\Sigma}",
    r"\alpha=\frac{a}{M}",
    # Kerr-Schild, Single Copy
    r"g_{ab}=\eta_{ab}+\phi k_{a}k_{b}",
    r"g^{ab}=\eta^{ab}-\phi k^{a}k^{b}",
    r"A_{a}=\phi k_{a}",
    r"k^{a}k_{a}=0",
    r"k^{b}\nabla_{b}k^{a}=0",
    r"k^{b}\partial_{b}k^{a}=\kappa k^{a}",
    r"\phi=\frac{2Mr^{3}}{r^{4}+a^{2}z^{2}}",
    r"\phi=\frac{2M}{r}",
    r"\frac{x^{2}+y^{2}}{r^{2}+a^{2}}+\frac{z^{2}}{r^{2}}=1",
    r"F_{ab}=\partial_{a}A_{b}-\partial_{b}A_{a}",
    r"A_{b,a}-A_{a,b}=F_{ab}",
    r"\nabla^{a}F_{ab}=0",
    r"\partial_{\mu}F^{\mu\nu}=-4\pi j^{\nu}",
    r"T_{ab}=\frac{1}{4\pi}(F_{ac}F_{b}{}^{c}-\frac{1}{4}g_{ab}F_{cd}F^{cd})",
    r"(*F)_{ab}=\frac{1}{2}\epsilon_{abcd}F^{cd}",
    # Differentialformen, Tetraden
    r"F=dA",
    r"dF=0",
    r"d*F=0",
    r"de^{a}+\omega^{a}{}_{b}\wedge e^{b}=0",
    r"R^{a}{}_{b}=d\omega^{a}{}_{b}+\omega^{a}{}_{c}\wedge\omega^{c}{}_{b}",
    r"\omega_{ab}=-\omega_{ba}",
    r"g_{\mu\nu}=\eta_{ab}e^{a}{}_{\mu}e^{b}{}_{\nu}",
    r"e^{a}=e^{a}{}_{\mu}dx^{\mu}",
    r"ds^{2}=-f(r)dt^{2}+\frac{dr^{2}}{h(r)}+r^{2}d\Omega^{2}",
    r"f(r)=1-\frac{2M}{r}",
    r"\kappa=\frac{1}{2}f^{\prime}(r_{+})",
    r"d\phi=\partial_{a}\phi dx^{a}",
    # Verwechslungskandidaten
    r"v^{\mu}\nabla_{\mu}v^{\nu}=0",
    r"\nu=\frac{v}{\lambda}",
    r"\xi^{a}\zeta_{a}=0",
    r"w^{a}=\omega^{a}{}_{b}v^{b}",
    r"\alpha a^{2}+\beta=1",
    r"\delta\phi=\partial_{a}\phi\delta x^{a}",
    r"\epsilon_{abc}\in\Sigma_{t}",
    r"p\in\Sigma_{t}",
    r"l^{a}n_{a}=-1",
    r"l^{a}l_{a}=0",
    r"\kappa k=1",
]

#: Formeln, die sich als (eingerahmtes) Ergebnis eignen
ERGEBNISSE: list[str] = [
    r"M=2\Omega_{H}J+\frac{\kappa A}{4\pi}",
    r"\kappa=\frac{r_{+}-r_{-}}{2(r_{+}^{2}+a^{2})}",
    r"\Omega_{H}=\frac{a}{r_{+}^{2}+a^{2}}",
    r"A_{a}=\phi k_{a}",
    r"\nabla_{a}\nabla_{b}\xi_{c}=-R_{bca}{}^{d}\xi_{d}",
    r"\frac{\kappa A}{4\pi}=\sqrt{M^{2}-a^{2}}",
    r"\delta M=\frac{\kappa}{8\pi}\delta A+\Omega_{H}\delta J",
    r"T=\frac{\kappa}{2\pi}",
    r"de^{a}+\omega^{a}{}_{b}\wedge e^{b}=0",
    r"r_{\pm}=M\pm\sqrt{M^{2}-a^{2}}",
]

#: Zweizeilige Herleitungen: (linke Seite, erste rechte Seite, zweite rechte Seite)
HERLEITUNGEN: list[tuple[str, str, str]] = [
    (r"\kappa A", r"\frac{r_{+}-r_{-}}{2(r_{+}^{2}+a^{2})}4\pi(r_{+}^{2}+a^{2})", r"2\pi(r_{+}-r_{-})"),
    (r"2\Omega_{H}J", r"\frac{2a^{2}M}{r_{+}^{2}+a^{2}}", r"\frac{a^{2}}{r_{+}}"),
    (r"\nabla^{a}F_{ab}", r"\nabla^{a}(\partial_{a}A_{b}-\partial_{b}A_{a})", r"0"),
    (r"\Delta", r"r^{2}-2Mr+a^{2}", r"(r-r_{+})(r-r_{-})"),
    (r"M", r"-\frac{1}{8\pi}\oint_{S}\epsilon_{abcd}\nabla^{c}\xi^{d}", r"2\Omega_{H}J+\frac{\kappa A}{4\pi}"),
    (r"F_{ab}", r"\partial_{a}(\phi k_{b})-\partial_{b}(\phi k_{a})", r"\nabla_{a}A_{b}-\nabla_{b}A_{a}"),
    (r"\nabla_{a}\nabla^{a}\xi_{b}", r"-\nabla_{a}\nabla_{b}\xi^{a}", r"-R_{bc}\xi^{c}"),
]

# ---------------------------------------------------------------------------
# (b) Deutsche Sätze
# ---------------------------------------------------------------------------

SAETZE: list[str] = [
    "Wir setzen den Kerr-Schild-Ansatz ein:",
    "Daraus folgt mit der Killing-Gleichung",
    "Wir betrachten den Killing-Vektor $\\xi^{a}$.",
    "Für einen Killing-Vektor gilt",
    "Integriere über die Fläche $\\Sigma_{t}$:",
    "Mit dem Satz von Stokes folgt",
    "Einsetzen in die Komar-Formel liefert",
    "Am Horizont gilt $\\chi^{a}\\chi_{a}=0$.",
    "Die Oberflächengravitation ist konstant.",
    "Nebenrechnung:",
    "Das ist die Smarr-Formel für Kerr.",
    "Hier ist $k^{a}$ ein Nullvektor.",
    "Antisymmetrie ausnutzen:",
    "Die Single Copy ist das Feld $A_{a}$.",
    "Für Schwarzschild ist $a=0$.",
    "Dann erfüllt $F_{ab}$ die Maxwell-Gleichungen.",
    "Wir benutzen Tetraden $e^{a}$.",
    "Erste Strukturgleichung von Cartan:",
    "Zweite Strukturgleichung:",
    "Hodge-Stern anwenden:",
    "Achtung, Vorzeichen prüfen!",
    "Der Term verschwindet, weil $\\xi^{a}$ Killing ist.",
    "Also ist das Integral unabhängig von $S$.",
    "Für große $r$ geht $f(r)$ gegen 1.",
    "Wir schreiben die Metrik in der Form",
    "Spur bilden ergibt",
    "Dabei ist $\\Omega_{H}$ die Winkelgeschwindigkeit.",
    "Vergleiche Wald, Kapitel 12.",
    "Das Integral über den Horizont gibt",
    "Daraus ergibt sich die Masse",
    "Ricci-Identität für Killing-Vektoren:",
    "Indizes werden mit $g_{ab}$ gezogen.",
    "Das gilt nur im Vakuum, also $R_{ab}=0$.",
    "Ableitung nach $r$ ergibt",
    "Größe des Horizonts:",
    "Schließlich setzen wir alles zusammen.",
    "Äußere Ableitung und Stern vertauschen nicht.",
    "Für die Horizonte muss $\\Delta=0$ gelten.",
    "Ähnlich für den Drehimpuls $J$:",
    "Mit $J=aM$ folgt",
    "Wir wählen die Normale $n^{a}$ auf $\\Sigma_{t}$.",
    "Der Vektor $k^{a}$ ist geodätisch.",
]

# ---------------------------------------------------------------------------
# (c) MathWriting-Auswahl
# ---------------------------------------------------------------------------


def mathwriting_auswahl():
    """Echte Ausdrücke (``Expression``) aus MathWriting ``test/`` (aus dem Cache)."""
    from .symbols import get_expressions

    return get_expressions()


@dataclass
class ContentPools:
    """Gefilterte, renderbare Inhalte (Formeln, die compose setzen kann)."""

    formeln: list[str]
    ergebnisse: list[str]
    herleitungen: list[tuple[str, str, str]]
    saetze: list[str]
    mathwriting: list


_POOLS: Optional[ContentPools] = None


def mw_xheight(e) -> tuple[float, float, bool]:
    """x-Höhe (normierte Ink-Einheiten), Unterlängen-Anteil und Konsistenz eines echten Ausdrucks.

    Drei unabhängige Schätzungen (Gesamthöhe, Breite, Median-Glyphhöhe aus zusammengefassten
    Strichen) gegen das mathtext-Layout des Labels; Ergebnis = Median. ``ok`` = die Schätzungen
    weichen höchstens um Faktor 1,6 voneinander ab.
    """
    from .compose import DOTS, FLAT, layout_metrics, mathtext_layout

    lay = mathtext_layout(e.label)
    lm = layout_metrics(e.label)
    desc = lm["descent"] / max(lm["height"], 1e-6)
    ests = [e.h / max(lm["height"], 1e-6), e.w / max(lm["width"] * 1.12, 1e-6)]
    gh = [g.box[3] - g.box[1] for g in lay.glyphs if g.label not in FLAT and g.label not in DOTS
          and g.box[3] - g.box[1] > 0.3]
    bbs = sorted([[float(st[:, 0].min()), float(st[:, 1].min()), float(st[:, 0].max()), float(st[:, 1].max())]
                  for st in e.strokes if len(st)], key=lambda b: b[0])
    merged: list[list[float]] = []
    for b in bbs:
        if merged:
            m = merged[-1]
            ov = min(m[2], b[2]) - max(m[0], b[0])
            if ov > 0.5 * max(1e-6, min(m[2] - m[0], b[2] - b[0])):
                merged[-1] = [min(m[0], b[0]), min(m[1], b[1]), max(m[2], b[2]), max(m[3], b[3])]
                continue
        merged.append(list(b))
    sh = [m[3] - m[1] for m in merged]
    sh = [v for v in sh if v > 0.15 * max(sh)] if sh else []
    if gh and sh:
        ests.append(float(np.median(sh)) / float(np.median(gh)))
    xh = float(np.median(ests))
    ok = max(ests) / max(min(ests), 1e-9) <= 1.6
    return xh, desc, ok


def renderable(latex: str) -> bool:
    from .compose import missing_symbols

    try:
        return not missing_symbols(latex)
    except Exception:
        return False


def text_ok(text: str) -> bool:
    from .text import check_text

    try:
        check_text(text)
        return True
    except Exception:
        return False


def get_pools() -> ContentPools:
    """Alle Inhalte, die sauber gerendert werden können (einmal geprüft, dann gecacht)."""
    global _POOLS
    if _POOLS is None:
        formeln = [f for f in PHYSIK_FORMELN if renderable(f)]
        ergebnisse = [f for f in ERGEBNISSE if renderable(f)]
        herl = [h for h in HERLEITUNGEN
                if renderable(h[0] + "=" + h[1]) and renderable("=" + h[2])]
        saetze = [s for s in SAETZE if text_ok(s)]
        mw = []
        for e in mathwriting_auswahl():
            try:
                if mw_xheight(e)[2]:
                    mw.append(e)
            except Exception:
                continue
        _POOLS = ContentPools(formeln, ergebnisse, herl, saetze, mw)
    return _POOLS
