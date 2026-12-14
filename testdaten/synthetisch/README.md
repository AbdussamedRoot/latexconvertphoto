# Synthetischer Testsatz (Notiz2Paper)

Erzeugt mit `python3 -m notiz2paper.synth.make_testset --out /home/user/latexconvertphoto/testdaten/synthetisch --seed 1` (Generator `notiz2paper.synth 0.1`, deterministisch).
Ziel: Fotos handschriftlicher Physik-Notizen mit **exakt bekanntem LaTeX**, um die
Erkennung (Zeichenfehlerrate, Anteil komplett richtiger Formeln) zu messen.
Echte Fotos des Schülers kommen nach `testdaten/echt/` (gleiches Dateiformat).

## Wie erzeugt

- **Handschrift ist echt menschlich** (MathWriting, Google 2024):
  - Formeln der *Physik-Bank* (Wald/ART: Killing-Vektoren, Komar-Integrale, Smarr-Formel
    für Kerr, Kerr-Schild Single Copy, Differentialformen, Tetraden) werden mit
    `matplotlib.mathtext` gesetzt; jedes Zeichen wird durch eine handgeschriebene
    Einzelglyphe (6423 Glyphen aus `symbols.jsonl`, Quell-Inks aus `train/`) ersetzt –
    pro Seite ein konsistenter „Schreiber“ (Neigung, bevorzugte Instanz je Zeichen,
    Abstände), Indizes kleiner und versetzt.
  - Formeln der Herkunft `mathwriting` sind **komplett echte Ausdrücke** aus dem Split
    `test/` (Ground Truth = `normalizedLabel`). Aus `valid/` wird nichts verwendet.
  - Deutscher Text in Druckschrift-Handschrift aus denselben Einzelglyphen
    (Umlaute = Grundbuchstabe + zwei Punkte, ß aus handgeschriebenem β), Inline-Mathe über
    dieselbe Formel-Komposition.
- Papier simuliert (12 px/mm): kariert 5 mm, liniert 8–9 mm (rote Randlinie), blanko,
  Collegeblock (4-fach-Lochung Ø 6 mm + Perforation), A5-Heft (Falzschatten, Klammern).
- Stift simuliert: Kugelschreiber blau/schwarz (leichte Breiten-/Druckschwankung,
  seltene Aussetzer), Bleistift (grau, heller, körnig).
- Foto simuliert: Tisch-Hintergrund, Perspektive, Drehung ≤ 6°, Beleuchtungsverlauf,
  weicher Schatten, Vignette, Farbstich, Rauschen, leichte Unschärfe, JPEG (≤ 1,2 MB).

## Dateien je Seite

- `sXX.jpg` – das Foto (ca. 2400×3200).
- `sXX.tex` – Ground Truth als natürliches LaTeX in Lesereihenfolge: Textzeilen als Absätze
  (eine Zeile je handgeschriebener Zeile, Inline-Mathe in `$...$`), jede Formelzeile als
  `\[ ... \]`, eingerahmte als `\[ \boxed{...} \]`, zweizeilige Herleitungen als
  `align*`, Skizzen als `% SKIZZE`, durchgestrichene Zeilen nur als Kommentar
  `% DURCHGESTRICHEN: ...`.
- `sXX.json` – Detail-Ground-Truth: `bloecke` mit `typ` (text | formel | eingerahmt |
  durchgestrichen | skizze), `latex`, `herkunft` (physikbank | mathwriting | text | skizze),
  `bbox_flach` (x0, y0, x1, y1 im flachen Blatt, px, exklusiv), `quad_foto` (4 Ecken im Foto),
  ggf. `gruppe`/`zeile`/`align` (Herleitung) und `quelle_id` (MathWriting-Sample);
  außerdem `blatt_ecken_foto`, `homographie_flach_zu_foto`, `effekte`, `x_hoehe_px`.

LaTeX-Konvention (wie MathWriting `normalizedLabel`): Indizes immer in Klammern
(`\xi_{a}`), Striche als `^{\prime}`, Funktionen als Buchstaben (`cos`), kein `\mathrm`.

## Seiten

| Seite | Beschreibung | Text | Formeln | davon Physik-Bank | Besonderheiten |
|---|---|---|---|---|---|
| s01 | kariert A4, Kugelschreiber blau, Herleitung + Rahmen + Streichung | 2 | 8 | 5 | Rahmen, durchgestrichen, „=“-Herleitung |
| s02 | kariert A4, Kugelschreiber schwarz, Skizze, engere Indizes | 3 | 6 | 4 | Rahmen, Skizze |
| s03 | kariert A4, Bleistift (hell, körnig) | 3 | 7 | 5 | durchgestrichen |
| s04 | liniert A4 mit Randlinie, blau | 3 | 6 | 4 | Rahmen, durchgestrichen |
| s05 | liniert A4 mit Randlinie, schwarz, Skizze + Herleitung | 2 | 7 | 5 | Skizze, „=“-Herleitung |
| s06 | Collegeblock liniert (Lochrand, Randlinie), blau, engere Indizes | 2 | 7 | 5 | Rahmen, durchgestrichen |
| s07 | blanko A4, schwarz | 3 | 7 | 5 | Rahmen |
| s08 | blanko A4, blau, Skizze | 2 | 6 | 4 | durchgestrichen, Skizze |
| s09 | Collegeblock kariert mit Lochrand, blau | 3 | 7 | 5 | Rahmen |
| s10 | Collegeblock kariert mit Lochrand, schwarz | 2 | 8 | 5 | durchgestrichen |
| s11 | A5-Heft kariert (Falz, Klammern), blau | 2 | 5 | 3 | Rahmen |
| s12 | A5-Heft liniert, Bleistift | 2 | 5 | 3 | – |

Insgesamt 12 Seiten, 12.3 MB.

## Lizenz / Quellen

Die Handschrift ist abgeleitet aus **MathWriting** (Gervais, Fadeeva, Maksai, Google 2024,
arXiv:2404.10690), Lizenz **CC BY-NC-SA 4.0** (https://creativecommons.org/licenses/by-nc-sa/4.0/);
die LaTeX-Ausdrücke von MathWriting stammen teilweise aus Wikipedia (CC BY-SA 4.0).
Dieser Testsatz steht daher ebenfalls unter **CC BY-NC-SA 4.0** (nicht kommerziell,
Namensnennung, Weitergabe unter gleichen Bedingungen).

## Bekannte Grenzen

- Glyphen eines „Schreibers“ stammen von verschiedenen MathWriting-Autoren (nur Neigung,
  Größe und Abstände sind vereinheitlicht); einzelne Glyphen sind schwer lesbar – wie in
  echter Handschrift (z. B. κ/k, ν/v, ω/w, ε/∈ sind bewusst verwechslungsnah).
- Formeln mit Symbolen ohne handgeschriebene Vorlage (z. B. `\ell`, `\star`, `\mathcal`)
  werden nicht verwendet; `.`/`\cdot`/Akzentpunkte werden synthetisch gezeichnet.
- Bei Ausdrücken der Herkunft `mathwriting` ist die Grundlinie geschätzt.
