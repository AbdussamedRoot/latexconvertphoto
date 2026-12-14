# Testdaten

Hier liegen Fotos mit **bekanntem, korrektem LaTeX**. Damit misst `n2p auswerten`, wie gut die Erkennung ist:
- **Zeichenfehlerrate (CER):** Anteil falscher, fehlender oder überzähliger Zeichen. `\alpha` zählt als ein Zeichen.
- **Anteil komplett richtiger Formeln:** Formeln ohne einen einzigen Fehler.
- **Treffsicherheit der Ampel:** Wie oft ist eine grüne Zeile wirklich richtig, und wie viele Fehler waren gelb oder rot markiert?

| Ordner | Inhalt |
|---|---|
| `echt/` | **deine** Fotos (bitte 10–20 Stück: kariert, liniert, blanko gemischt) |
| `synthetisch/` | erzeugter Testsatz aus echter Handschrift (MathWriting) auf simuliertem Papier |
| `gegner/` | absichtlich schwierige Fälle vom Gegner-Agenten |

## So legst du deine echten Fotos an

Lege für jede Seite zwei Dateien mit gleichem Namen in `testdaten/echt/`:

```
testdaten/echt/
  seite01.jpg   ← das Foto (so, wie du es mit dem Handy aufnimmst)
  seite01.tex   ← was auf der Seite steht, als korrektes LaTeX
```

So sieht `seite01.tex` aus. Jede handgeschriebene Zeile wird eine Zeile, in Lesereihenfolge:

```latex
Wir betrachten den Killing-Vektor $\xi^{a}$ der Kerr-Metrik.
\[ \nabla_{a}\xi_{b}+\nabla_{b}\xi_{a}=0 \]
Daraus folgt
\begin{align*}
\nabla_{a}\nabla_{b}\xi_{c} &= -R_{bca}{}^{d}\xi_{d} \\
 &= R_{cbad}\xi^{d}
\end{align*}
\[ \boxed{M=2\Omega_{H}J+\frac{\kappa A}{4\pi}} \]
% SKIZZE
```

Regeln für die Lösungsdatei:
- **Text:** normale Zeilen, Mathe darin in `$…$`.
- **Abgesetzte Formel:** `\[ … \]`, eine Formel pro handgeschriebener Zeile.
- **Mehrzeilige Herleitung:** `align*`, Zeilen mit `\\` getrennt.
- **Eingerahmtes Ergebnis:** `\boxed{…}`.
- **Skizze:** eine Zeile `% SKIZZE`.
- **Durchgestrichenes:** einfach weglassen.
- **Was du nicht mehr lesen kannst:** an der Stelle `\todo{unleserlich}` schreiben.

Schreib das LaTeX genau so, wie es auf dem Papier steht, auch wenn dort ein Fehler ist. Gemessen wird die Abschrift, nicht die Physik.

## Messung starten

```bash
cd server
python -m notiz2paper.eval.run_eval --daten ../testdaten/echt --cache ../testdaten/_cache
```

Ergebnis: `testdaten/echt/_auswertung/bericht_V*.md` mit den Varianten V1 bis V5 im Vergleich.
