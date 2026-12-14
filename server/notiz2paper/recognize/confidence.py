"""Ampel-Bewertung (grün/gelb/rot) einer erkannten Zeile.

Grün heißt: alle unabhängigen Durchläufe einig, der Prüf-Agent findet keine Abweichung,
keine Plausibilitäts-Warnung, nichts als unsicher markiert. Alles andere wird gelb
(prüfen) oder rot (unsicher). Die Regeln sind bewusst streng: lieber einmal zu viel
prüfen als einen Fehler übersehen.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

from ..types import Confidence

_ORDER = {"gruen": 0, "gelb": 1, "rot": 2}


def worse(a: Confidence, b: Confidence) -> Confidence:
    return a if _ORDER[a] >= _ORDER[b] else b


@dataclass
class Evidence:
    n_passes: int = 1
    level: str = "einig"                  # Konsens: einig | mehrheit | uneinig | leer
    illegible: bool = False               # \unleserlich in irgendeinem Durchlauf
    unsure_markers: int = 0               # \unsicher{…}{…} im Ergebnis
    self_unsure: int = 0                  # Durchläufe mit unsicher=true
    type_disagreement: bool = False       # Durchläufe uneinig über Text/Formel/durchgestrichen
    verify_ok: Optional[bool] = None      # None = nicht geprüft
    verify_sure_diffs: list[str] = field(default_factory=list)
    verify_unsure_diffs: list[str] = field(default_factory=list)
    render_error: Optional[str] = None
    plausibility: list[str] = field(default_factory=list)
    minority_readings: list[str] = field(default_factory=list)


def assess(ev: Evidence, *, use_plausibility: bool = True) -> tuple[Confidence, list[str]]:
    color: Confidence = "gruen"
    reasons: list[str] = []

    def bump(c: Confidence, why: str) -> None:
        nonlocal color
        color = worse(color, c)
        reasons.append(why)

    if ev.illegible:
        bump("rot", "Stelle unleserlich – bitte selbst eintragen")
    if ev.n_passes > 1:
        if ev.level == "uneinig":
            bump("rot", "Die unabhängigen Durchläufe sind sich nicht einig")
        elif ev.level == "mehrheit":
            alt = f" (andere Lesart: {ev.minority_readings[0]})" if ev.minority_readings else ""
            bump("gelb", "Ein Durchlauf liest die markierte Stelle anders" + alt)
    if ev.unsure_markers:
        bump("gelb", "Zwei Lesarten möglich (markiert)")
    if ev.self_unsure:
        bump("gelb", "Erkennung meldet Unsicherheit")
    if ev.type_disagreement:
        bump("gelb", "Unklar, ob Text, Formel oder durchgestrichen")
    if ev.render_error:
        bump("rot", f"Erkanntes LaTeX lässt sich nicht setzen ({ev.render_error})")
    if ev.verify_ok is False:
        if ev.verify_sure_diffs:
            # Prüf-Agent widerspricht: bei vorher sicherer Zeile gelb, sonst rot
            bump("rot" if color != "gruen" else "gelb",
                 "Prüf-Agent sieht Abweichung: " + "; ".join(ev.verify_sure_diffs[:2]))
        else:
            bump("gelb", "Prüf-Agent ist unsicher: " + "; ".join(ev.verify_unsure_diffs[:2] or ["(ohne Angabe)"]))
    if use_plausibility and ev.plausibility:
        bump("gelb", "Plausibilität: " + "; ".join(ev.plausibility[:2]))
    return color, reasons
