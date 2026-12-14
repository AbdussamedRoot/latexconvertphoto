"""Korrekturen speichern und daraus lernen.

Jede Korrektur in der App (vorher → nachher, mit Bildausschnitt) wird gespeichert. Daraus
entstehen eine Verwechslungsliste (z. B. „v statt \\nu: 3×“) und Beispiele aus der eigenen
Schrift, die künftigen Erkennungen als Hinweis mitgegeben werden.
"""
from __future__ import annotations

import json
import time
import uuid
from collections import Counter
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Optional

import cv2
import numpy as np

from ..latex import align, norm_tokens

_PRETTY = {
    "^": "Index oben", "_": "Index unten", ",": "Komma", ";": "Semikolon",
}


@dataclass
class Correction:
    id: str
    zeit: float
    projekt: str
    item_id: str
    art: str            # 'formel' | 'text'
    vorher: str
    nachher: str
    bild: Optional[str] = None   # Dateiname des Ausschnitts im Profilordner


def _pretty(tok: Optional[str]) -> str:
    if tok is None:
        return "–"
    return _PRETTY.get(tok, tok)


class CorrectionStore:
    def __init__(self, profile_dir: Path):
        self.dir = Path(profile_dir)
        self.dir.mkdir(parents=True, exist_ok=True)
        (self.dir / "korrekturen").mkdir(exist_ok=True)
        self.file = self.dir / "korrekturen.jsonl"

    # -- speichern
    def add(self, vorher: str, nachher: str, *, art: str = "formel", projekt: str = "",
            item_id: str = "", crop: Optional[np.ndarray] = None) -> Correction:
        cid = uuid.uuid4().hex[:12]
        bild = None
        if crop is not None:
            bild = f"korrekturen/{cid}.png"
            cv2.imwrite(str(self.dir / bild), crop)
        c = Correction(cid, time.time(), projekt, item_id, art, vorher, nachher, bild)
        with self.file.open("a", encoding="utf-8") as f:
            f.write(json.dumps(asdict(c), ensure_ascii=False) + "\n")
        return c

    def all(self) -> list[Correction]:
        if not self.file.exists():
            return []
        out = []
        for line in self.file.read_text("utf-8").splitlines():
            line = line.strip()
            if line:
                try:
                    out.append(Correction(**json.loads(line)))
                except (TypeError, json.JSONDecodeError):
                    continue
        return out

    # -- lernen
    def confusions(self) -> list[tuple[str, str, int]]:
        """(gelesen, richtig, Anzahl) – Substitutionen auf Token-Ebene."""
        cnt: Counter[tuple[str, str]] = Counter()
        for c in self.all():
            mode = "text" if c.art == "text" else "math"
            a = norm_tokens(c.vorher, mode)
            b = norm_tokens(c.nachher, mode)
            for i, j in align(a, b):
                ta = a[i] if i is not None else None
                tb = b[j] if j is not None else None
                if ta != tb and ta is not None and tb is not None and ta not in "{}" and tb not in "{}":
                    cnt[(ta, tb)] += 1
        return [(x, y, n) for (x, y), n in cnt.most_common()]

    def hints(self, max_n: int = 8) -> list[str]:
        out = []
        for wrong, right, n in self.confusions()[:max_n]:
            out.append(f"„{_pretty(wrong)}“ war {n}× in Wirklichkeit „{_pretty(right)}“")
        return out

    def examples(self, n: int = 3) -> list[tuple[np.ndarray, str]]:
        """Die neuesten Korrekturen mit Bildausschnitt (für Beispiele im Prompt)."""
        out = []
        for c in reversed(self.all()):
            if c.bild and (self.dir / c.bild).exists():
                img = cv2.imread(str(self.dir / c.bild))
                if img is not None:
                    out.append((img, c.nachher))
            if len(out) >= n:
                break
        return out
