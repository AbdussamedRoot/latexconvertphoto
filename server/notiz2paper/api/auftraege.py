"""Hintergrund-Aufträge (Erkennung, Übersetzung …) mit Fortschritt für die App."""
from __future__ import annotations

import secrets
import threading
import time
import traceback
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from typing import Any, Callable, Optional


@dataclass
class Auftrag:
    id: str
    art: str
    projekt: Optional[str] = None
    status: str = "wartet"             # wartet | laeuft | fertig | fehler
    schritt: str = "In der Warteschlange"
    fortschritt: float = 0.0
    meldungen: list[str] = field(default_factory=list)
    ergebnis: Any = None
    fehler: str = ""
    erstellt: float = field(default_factory=time.time)
    beendet: Optional[float] = None

    def melden(self, text: str, fortschritt: Optional[float] = None, schritt: Optional[str] = None) -> None:
        self.meldungen.append(text)
        del self.meldungen[:-200]
        if fortschritt is not None:
            self.fortschritt = max(self.fortschritt, min(1.0, float(fortschritt)))
        if schritt:
            self.schritt = schritt

    def als_dict(self) -> dict:
        return {"id": self.id, "art": self.art, "projekt": self.projekt, "status": self.status,
                "schritt": self.schritt, "fortschritt": round(self.fortschritt, 3),
                "meldungen": self.meldungen[-30:], "ergebnis": self.ergebnis, "fehler": self.fehler,
                "erstellt": self.erstellt, "beendet": self.beendet}


class Auftraege:
    def __init__(self, max_parallel: int = 1) -> None:
        self._ex = ThreadPoolExecutor(max(1, max_parallel), thread_name_prefix="n2p-auftrag")
        self._alle: dict[str, Auftrag] = {}
        self._lock = threading.Lock()

    def starten(self, art: str, fn: Callable[[Auftrag], Any], *, projekt: Optional[str] = None) -> Auftrag:
        a = Auftrag(id=secrets.token_hex(6), art=art, projekt=projekt)
        with self._lock:
            self._alle[a.id] = a
            alt = sorted(self._alle.values(), key=lambda x: x.erstellt)[:-100]
            for x in alt:
                if x.status in ("fertig", "fehler"):
                    self._alle.pop(x.id, None)

        def lauf() -> None:
            a.status, a.schritt = "laeuft", "Läuft"
            try:
                a.ergebnis = fn(a)
                a.status, a.schritt, a.fortschritt = "fertig", "Fertig", 1.0
            except Exception as e:                       # Fehler gehen als deutscher Text an die App
                a.status, a.schritt = "fehler", "Fehler"
                a.fehler = str(e) or e.__class__.__name__
                a.meldungen.append(traceback.format_exc(limit=3))
            finally:
                a.beendet = time.time()
        self._ex.submit(lauf)
        return a

    def holen(self, aid: str) -> Optional[Auftrag]:
        return self._alle.get(aid)

    def liste(self, projekt: Optional[str] = None) -> list[Auftrag]:
        return [a for a in sorted(self._alle.values(), key=lambda x: x.erstellt, reverse=True)
                if projekt is None or a.projekt == projekt]

    def warten(self, aid: str, timeout: float = 60.0) -> Optional[Auftrag]:
        """Nur für Tests: wartet, bis der Auftrag fertig ist."""
        ende = time.time() + timeout
        while time.time() < ende:
            a = self.holen(aid)
            if a and a.status in ("fertig", "fehler"):
                return a
            time.sleep(0.05)
        return self.holen(aid)
