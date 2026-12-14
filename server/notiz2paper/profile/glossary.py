"""Projekt-Glossar: häufige Symbole eines Projekts als Erkennungshilfe.

Das Glossar wird den Erkennungs-Durchläufen nur als *Hilfe bei unklaren Zeichen*
mitgegeben – es ersetzt nie etwas, was anders auf dem Foto steht.
"""
from __future__ import annotations

import json
import re
from collections import Counter
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Iterable

# Startwerte für das Smarr/Kerr-Projekt (aus der Aufgabenbeschreibung)
DEFAULT_GLOSSARY: list[tuple[str, str]] = [
    ("f(r)", "Metrikfunktion"),
    ("h(r)", "Metrikfunktion"),
    (r"\Omega_{H}", "Winkelgeschwindigkeit des Horizonts"),
    ("J", "Drehimpuls"),
    (r"\kappa", "Oberflächengravitation"),
    ("M", "Masse"),
    (r"\Sigma_{t}", "Hyperfläche konstanter Zeit"),
    (r"\phi_{t}", "Fluss / Diffeomorphismus"),
    (r"\xi^{a}", "Killing-Vektor"),
    (r"\nabla_{a}", "kovariante Ableitung"),
]

_SYMBOL_RE = re.compile(r"\\[A-Za-z]+(?:_\{[^{}]*\}|\^\{[^{}]*\})*|[A-Za-z](?:_\{[^{}]*\}|\^\{[^{}]*\})+")


@dataclass
class GlossaryEntry:
    latex: str
    beschreibung: str = ""
    anzahl: int = 0          # wie oft in bestätigten Formeln gesehen
    fest: bool = False       # vom Nutzer angelegt (nie automatisch entfernen)


@dataclass
class Glossary:
    entries: list[GlossaryEntry] = field(default_factory=list)

    @classmethod
    def default(cls) -> "Glossary":
        return cls([GlossaryEntry(l, b, 0, True) for l, b in DEFAULT_GLOSSARY])

    @classmethod
    def load(cls, path: Path) -> "Glossary":
        if not Path(path).exists():
            return cls.default()
        data = json.loads(Path(path).read_text("utf-8"))
        return cls([GlossaryEntry(**e) for e in data.get("eintraege", [])])

    def save(self, path: Path) -> None:
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        Path(path).write_text(json.dumps({"eintraege": [asdict(e) for e in self.entries]},
                                         ensure_ascii=False, indent=1), "utf-8")

    def add(self, latex: str, beschreibung: str = "", fest: bool = True) -> None:
        for e in self.entries:
            if e.latex == latex:
                e.beschreibung = beschreibung or e.beschreibung
                e.fest = e.fest or fest
                return
        self.entries.append(GlossaryEntry(latex, beschreibung, 0, fest))

    def learn_from(self, confirmed_formulas: Iterable[str], *, min_count: int = 3, max_auto: int = 25) -> None:
        """Zählt Symbole (mit Indizes) in bestätigten Formeln; häufige kommen ins Glossar."""
        cnt: Counter[str] = Counter()
        for f in confirmed_formulas:
            cnt.update(m.group(0) for m in _SYMBOL_RE.finditer(f.replace(" ", "")))
        known = {e.latex: e for e in self.entries}
        for sym, n in cnt.items():
            if sym in known:
                known[sym].anzahl += n
            elif n >= min_count:
                self.entries.append(GlossaryEntry(sym, "", n, False))
        auto = sorted((e for e in self.entries if not e.fest), key=lambda e: -e.anzahl)
        keep = {id(e) for e in auto[:max_auto]}
        self.entries = [e for e in self.entries if e.fest or id(e) in keep]

    def for_prompt(self, n: int = 20) -> list[str]:
        ordered = sorted(self.entries, key=lambda e: (not e.fest, -e.anzahl))
        return [e.latex for e in ordered[:n]]
