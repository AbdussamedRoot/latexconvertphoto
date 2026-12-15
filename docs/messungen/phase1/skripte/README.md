# Zusatzanalysen zum Messbericht Phase 1

Die Skripte lesen die Ausgabe von `n2p auswerten` (`details_V*.json`). Sie rufen nichts neu auf.
Starten im Ordner `server/` mit `PYTHONPATH=.`. Das erste Argument ist der Auswertungsordner, das zweite der Testsatz.

| Skript | Was es misst |
|---|---|
| `analyse_passes.py` | jeden Durchlauf (A, B, C, M) allein, dazu wie oft der Stichentscheid greift (braucht `details_V3+Mv.json`) |
| `analyse_lesarten.py` | wie viele Formeln exakt wären, wenn man im Unsicher-Kasten die richtige Lesart wählt (Varianten als weitere Argumente) |
| `analyse_herkunft.py` | Exakt-Quote nach Herkunft (Physik-Bank / MathWriting) |
