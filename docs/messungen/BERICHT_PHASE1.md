# Messbericht Phase 1: Erkennungs-Pipeline

Stand: 15.12.2026 · Testsatz: `testdaten/synthetisch` (12 Seiten) · Rohdaten: `docs/messungen/phase1/`

## Das Wichtigste in Kürze

- **Empfohlene Variante V3** (Zeilen einzeln, drei unabhängige Durchläufe, Konsens, Ampel): **67 von 79 Formelzeilen exakt richtig (84,8 %)**. Fehlerrate pro Formelzeichen 2,1 %; der Text war fehlerfrei.
- **Ampel:** Von den grün markierten Zeilen stimmen **42 von 43 (97,7 %)**. **11 der 12 falschen Zeilen** sind gelb oder rot. Die Kehrseite: Auch 25 der 67 richtigen Zeilen sind gelb oder rot. Du schaust also knapp die Hälfte der Zeilen kurz an, die grünen kannst du überspringen.
- **Ein Tipp genügt oft:** Bei unsicheren Stellen stehen beide Lesarten im Kasten. Wählst du dort die richtige, sind **70 von 79 (88,6 %)** exakt.
- **Nach Formelart:** Formeln im Stil deiner ART-Notizen (Physik-Bank: Killing-Vektoren, Komar, Smarr, Kerr-Schild, Formen, Tetraden) werden zu **94–96 % exakt** erkannt. Echte, oft unordentlich geschriebene Ausdrücke fremder Schreiber aus anderen Gebieten nur zu **50–65 %**.
- **Prüf-Agent (V4) und Plausibilitätsprüfung (V5)** bringen auf diesem Testsatz **keinen messbaren Gewinn**. Die Ursache beim Prüf-Agenten ist wahrscheinlich gefunden (zu kleine Prüfbilder, Abschnitt 5).
- **Offenes Modell (Pix2Text) als Zweitmeinung:** allein 38 % exakt, als Stichentscheid ohne jede Wirkung. **Nicht übernommen**, so wie du es vorgegeben hast („nur behalten, wenn messbar besser“).
- **Grenzen:** Die Seiten sind synthetisch, nicht deine eigene Handschrift. Die Stichprobe ist klein (95-%-Intervall für V3: etwa 75–91 %). Die Abo-Aufrufe wurden nachgestellt (Abschnitt 9). **Echte Fotos fehlen noch** (`testdaten/echt/`).

## 1. Testsatz

12 synthetische Fotos (`testdaten/synthetisch/`, Erzeugung in der dortigen `README.md`):

- **Papier:** 6 kariert, 4 liniert, 2 blanko. Darunter sind 3 Collegeblock-Seiten mit Lochung und 2 A5-Heftseiten mit Klammern.
- **Stift:** 6 Kugelschreiber blau, 4 schwarz, 2 Bleistift.
- **Fotoeffekte:** Perspektive, Drehung, Schatten, Farbstich, Unschärfe.
- **Handschrift ist echt menschlich** (Datensatz MathWriting von Google). Die 53 Formeln der Physik-Bank (Wald-Notation) sind aus handgeschriebenen Einzelzeichen zusammengesetzt, mit einem einheitlichen „Schreiber“ pro Seite. Die 26 MathWriting-Formeln sind komplette echte Ausdrücke vieler Schreiber.
- **Umfang:** 79 Formelzeilen und 29 Textzeilen (980 Zeichen).
- **Besonderheiten:** eingerahmte Ergebnisse auf 7 Seiten, Durchgestrichenes auf 6, Skizzen auf 3, zweizeilige Herleitungen auf 2.

Die Seitenaufteilung stimmte auf allen 12 Seiten mit der Grundwahrheit überein. Dazu gehören: Textzeilen von Formeln getrennt, Durchgestrichenes ignoriert, Skizzen als Bild erkannt und Rahmen erkannt. Ein automatischer Test sichert das ab (`tests/test_vision_testsatz.py`).

## 2. So liest du die Zahlen

- **exakt:** Die ganze Formelzeile stimmt Zeichen für Zeichen, nach Normalisierung (Leerzeichen, `\left`/`\right` und Ähnliches zählen nicht). Bei einem Kasten `\unsicher{a}{b}` zählt die erste Lesart. `\unleserlich` zählt als Fehler.
- **Fehlerrate:** Anteil falscher, fehlender oder überzähliger Zeichen (LaTeX-Tokens wie `\xi`, `_`, `{`).
- **Ampel:**
  - **grün:** alle Durchläufe einig, keine Warnung.
  - **gelb:** prüfen.
  - **rot:** Durchläufe uneinig oder unleserlich.
  - **Fehler markiert:** Anteil der falschen Zeilen, die gelb oder rot sind (je höher, desto besser).
  - **Fehlalarm:** Anteil der richtigen Zeilen, die trotzdem gelb oder rot sind (je niedriger, desto besser).
- **Zählregel aufrecht/kursiv:** `\mathrm{tr}` gegen `tr` zählt nicht als Fehler, weil man das auf einem Handschriftfoto nicht sehen kann. Diese Regel habe ich nach der ersten Auswertung ergänzt. Die strengen Werte stehen in Abschnitt 3.

## 3. Ergebnisse

| Variante | Was passiert | Aufrufe pro Seite | exakt | Fehlerrate Formeln | Fehlerrate Text | grün: davon richtig | Fehler markiert | Fehlalarm |
|---|---|---|---|---|---|---|---|---|
| V1 | ganze Seite in einem Aufruf | 1 | 64/79 = 81,0 % | 2,8 % | 0,0 % | (keine Ampel möglich) | – | – |
| V2 | Zeilen einzeln, 1 Durchlauf | 2 | 66/79 = 83,5 % | 2,1 % | 0,2 % | 55/58 = 94,8 % | 10/13 = 77 % | 11/66 = 17 % |
| **V3** | **Zeilen, 3 Durchläufe + Konsens** | **4** | **67/79 = 84,8 %** | **2,1 %** | **0,0 %** | **42/43 = 97,7 %** | **11/12 = 92 %** | **25/67 = 37 %** |
| V4 | V3 + Prüf-Agent | 5 | 67/79 = 84,8 % | 2,1 % | 0,0 % | 41/42 = 97,6 % | 11/12 = 92 % | 26/67 = 39 % |
| V5 | V4 + Plausibilität | 5 | 67/79 = 84,8 % | 2,1 % | 0,0 % | 39/40 = 97,5 % | 11/12 = 92 % | 28/67 = 42 % |
| V3+M | V3 + offenes Modell als Stichentscheid | 4 + lokal | identisch mit V3 | | | | | |
| V3+Mv | V3 + offenes Modell als volle Stimme | 4 + lokal | 67/79 = 84,8 % | 2,1 % | 0,0 % | 25/25 = 100 % | 12/12 = 100 % | 42/67 = 63 % |

**Strenge Zählung** (`--streng`, aufrecht/kursiv zählt als Fehler): V1 79,7 %, V2 81,0 %, V3 bis V5 82,3 % exakt.

**Einzelne Durchläufe allein** (Teil von V3):

| Durchlauf | Bildaufbereitung | exakt | Fehlerrate Formeln |
|---|---|---|---|
| A | eng zugeschnitten, grau | 66/79 = 83,5 % | 2,1 % |
| B | mit Umgebung, Zeile farbig markiert | 68/79 = 86,1 % | 2,3 % |
| C | binarisiert, größer | 59/79 = 74,7 % | 3,7 % |
| M | Pix2Text-MFR 1.5 (lokal) | 30/79 = 38,0 % | 15,7 % |

**Nach Herkunft der Formel:**

| Variante | Physik-Bank (53, wie deine Notizen) | MathWriting (26, fremde echte Ausdrücke) |
|---|---|---|
| V1 | 51/53 = 96,2 % | 13/26 = 50,0 % |
| V2 | 50/53 = 94,3 % | 16/26 = 61,5 % |
| V3 | 50/53 = 94,3 % | 17/26 = 65,4 % |

**Was das bedeutet:**

- **Genauigkeit:** Die drei Durchläufe erhöhen die Genauigkeit kaum. Durchlauf B allein liegt sogar eine Formel vor V3, und das ist innerhalb des Messrauschens. Ihr eigentlicher Nutzen ist die **Ampel**: Wo sich die Durchläufe uneinig sind, steckt fast immer ein Fehler. Mit einem Durchlauf (V2) bleiben 3 von 13 Fehlern grün, mit dreien (V3) nur einer.
- **Ganze Seite:** Für Formeln deiner Art ist V1 genauso gut. Der Seitenkontext hilft bei einheitlicher Notation. Bei schwer lesbaren Ausdrücken fällt V1 aber deutlich ab, und es gibt keine Ampel.
- Unterschiede von 1 bis 3 Formeln zwischen den Varianten sind bei 79 Formeln **nicht aussagekräftig**.

## 4. Fehleranalyse (V3, die 12 falschen Zeilen)

| Seite | Ampel | steht auf dem Blatt | erkannt | Art |
|---|---|---|---|---|
| s01 | rot | `z_{n+1}+2z_{n}\epsilon+\epsilon^{2}` | `Z_{n+1}+2Z_{n}\unsicher{\xi}{\varepsilon}+…` | groß/klein, ξ/ε |
| s02 | rot | `\sigma_{X}^{2}=x_{0}^{2}/3` | `\sigma^{2}X=\unsicher{x_{0}^{2}}{\tilde{x}_{0}}/3` | Index als Buchstabe daneben |
| s02 | gelb | `tr_{B}(\|\psi\rangle\langle\psi\|)=\rho` | `\unsicher{\mathrm{tr}}{-1-}_{\unsicher{D}{B}}(…)=\rho` | B/D (richtige Lesart im Kasten) |
| s03 | **grün** | `\epsilon_{abc}\in\Sigma_{t}` | `\varepsilon_{abc}\in\Sigma_{t}` | Schreibvariante ϵ/ε |
| s03 | gelb | `l_{e}=m_{0}\omega_{e}r_{e}^{2}=\hbar/2` | `L_{e}=\unsicher{m}{M}_{0}\unsicher{\omega}{w}_{e}r_{e}^{2}=\hbar/2` | l/L |
| s04 | gelb | `\kappa k=1` | `\kappa \unsicher{K}{k}=1` | K/k (richtige Lesart im Kasten) |
| s05 | gelb | `\gamma_{i}={\phi_{i}}^{2}` | `\gamma_{i}=\phi_{i}^{2}` | Staffelung der Indizes |
| s05 | gelb | `\mu_{eff}=K(\frac{\partial u}{\partial y})^{n-1}` | `\unsicher{u}{\mu}_{eff}=k(\frac{\unsicher{d}{\partial}u}{\unsicher{d}{\partial}y})^{n-1}` | μ/u, K/k, ∂/d |
| s06 | gelb | `(q_{t}^{i}-\Gamma^{i})\partial_{i}` | `(q^{i}_{t}-\unsicher{T}{\Gamma}^{i})\gamma_{i}` | ∂/γ, Γ/T |
| s07 | gelb | `(\rho,\rho\dot{q}_{i},\rho\dot{p}_{i})` | `(\rho,\rho q_{i},\rho p_{i})` | Punkte übersehen |
| s09 | gelb | `e^{(\alpha\beta^{*}-\alpha^{*}\beta)/2}` | `e^{(\alpha\beta^{*}-\alpha^{*}\beta/2)}` | Klammer verrutscht |
| s11 | gelb | `\nabla_{a}\nabla_{b}\xi_{c}=-R_{bca}{}^{d}\xi_{d}` | `\nabla_{a}\unsicher{D}{\nabla}_{b}\xi_{c}=-R_{bca}{}^{d}\unsicher{\zeta}{\xi}_{d}` | ∇/D, ξ/ζ (beide richtigen Lesarten im Kasten) |

- **Häufigste Ursache:** ähnlich aussehende Zeichen (∂/d/γ, ∇/D, ξ/ζ, Γ/T, μ/u) und Groß-/Kleinschreibung (z, l, k). Das sind genau die Verwechslungen, die das **Schriftprofil** (Kalibrierungsblatt) und deine Korrekturen beheben sollen. Hier wurde es nicht benutzt, weil die Testseiten von vielen Schreibern stammen.
- **Bewusst nicht geraten:** In 3 Zeilen steht die richtige Lesart im Kasten (s02, s04, s11). Ein Antippen genügt.
- **Einzige grüne Fehlzeile:** ϵ gegen ε, zwei Schreibweisen desselben Buchstabens. Dein Glossar legt fest, welche du meinst.
- **Konsens überstimmt:** In 3 Zeilen hatte ein einzelner Durchlauf recht, die Mehrheit aber nicht. Bei s07 hat nur der vergrößerte Durchlauf C die Punkte über q und p gesehen.

## 5. Prüf-Agent (V4): warum noch kein Gewinn

Der Prüf-Agent bekommt pro Zeile ein Bild mit dem Foto-Ausschnitt oben und der gesetzten Abschrift unten.

- **Bei den 12 falschen Zeilen:**
  - 3-mal meldete er eine sichere Abweichung, davon nur einmal mit der richtigen Lesart (x₀² ohne Tilde) und zweimal mit einer falschen (K statt k, T statt Γ).
  - 7-mal war er unsicher, darunter einmal mit richtiger Beobachtung („Punkt über dem p erkennbar“).
  - 2-mal meldete er nichts.
- **Bei den richtigen Zeilen:** einmal eine erfundene Abweichung (grün → gelb), sonst überwiegend „unsicher“.

**Wahrscheinliche Ursache:** Die Prüfbilder sind klein, im Median 605 × 303 Pixel für Foto und Satz zusammen. Durchlauf C sieht dieselbe Zeile mit 895 × 438 Pixeln. Der Prüf-Agent schrieb selbst, dass er viele Kästen „ohne Zoom“ nicht entscheiden konnte.

**Vorschlag:**

- Prüfbilder in doppelter Auflösung, Foto und Satz gleich hoch.
- Den Prüfer bei Kästen ausdrücklich nur zwischen den beiden Lesarten wählen lassen.
- Danach neu messen. Bis dahin kostet der Prüf-Agent etwa 4.000 Bild-Tokens pro Seite ohne messbaren Nutzen.

## 6. Plausibilitätsprüfung (V5)

- **Ergebnis:** 4 Warnungen, alle auf **richtig** erkannten Zeilen.
- **Ursachen:**
  - Indizes, die hier Namen sind: e für Elektron, c für Zyklotron.
  - ∂S/∂E_i: Ein Index im Nenner zählt als oben. Die Warnung ist formal richtig, betrifft aber die Formel selbst, keine Erkennungsfehler.
  - `[2..N]` wurde für eine Antisymmetrisierung gehalten.
- **Einschätzung:** In deinen ART-Notizen mit abstrakten Indizes a, b, c … dürfte die Prüfung mehr bringen als bei diesen gemischten Formeln. Das zeigt sich erst mit echten Fotos.
- **Behoben:** Die Warnungen werden jetzt auf der ersten Lesart der Kästen berechnet. Vorher enthielten die Warntexte Bruchstücke wie `m}M_0`.
- **Vorschlag für die App:** Plausibilitätswarnungen als eigenes ⚠-Symbol zeigen, statt die Ampel zu verschlechtern. Sie ändern ohnehin nie etwas am Text.

## 7. Offenes Modell als Zweitmeinung (Pix2Text-MFR 1.5)

- **Eigenschaften:** MIT-Lizenz, läuft lokal auf dem PC (ONNX, etwa 0,3 s pro Zeile, das Foto verlässt den PC nicht). Getestet nur auf Formelzeilen.
- **Allein:** 30/79 = 38 % exakt, Fehlerrate 15,7 %. Typische Schwächen: gestaffelte Indizes und griechische Buchstaben (χ/x, ψ/φ).
- **Als Stichentscheid:** Nur 4 Zeilen waren „uneinig“. In keiner davon stimmte das Modell mit einer der drei Claude-Lesarten überein, also ohne jede Wirkung.
- **Als volle Stimme:** gleiche Genauigkeit und alle Fehler markiert, aber 63 % Fehlalarme statt 37 %.
- **Entscheidung:** Das Modell wird **nicht übernommen** und ist standardmäßig aus. Der Code bleibt als optionales Extra (`pip install -e .[zweitmeinung]`) für spätere Vergleiche, zum Beispiel mit deinen echten Fotos.

## 8. Aufwand pro Seite (Abo-Kontingent)

Bild-Tokens pro Seite, geschätzt aus den Bildgrößen. Dazu kommt je Aufruf etwa 1.000–1.500 Tokens Text (Anweisung, Antwortformat) plus die Antwort.

| Aufruf | Bild-Tokens |
|---|---|
| Layout (ganze Seite mit Nummern) | ~4.700 |
| Durchlauf A | ~1.100 |
| Durchlauf B | ~1.200 |
| Durchlauf C | ~2.800 |
| Prüf-Agent | ~4.000 |

Damit braucht V3 etwa 10.000 Bild-Tokens in 4 Aufrufen, V4 etwa 14.000 in 5 Aufrufen. Die Aufrufe einer Seite laufen parallel. Die echten Verbrauchswerte protokolliert der PC-Server bei jedem Aufruf (`CallStats`).

## 9. Grenzen dieser Messung (ehrlich)

1. **Nicht deine Handschrift.** `testdaten/echt/` ist noch leer. Deine Schrift kann schwerer sein (Bleistift, enge Indizes) oder leichter (ein einheitlicher Schreiber, dazu das Schriftprofil). Die Messung muss mit deinen Fotos wiederholt werden.
2. **Nachgestellte Abo-Aufrufe.** In dieser Cloud-Umgebung lief `claude -p` nicht. Stattdessen haben Agenten mit demselben Modell die Aufträge beantwortet, mit genau denselben Bildern in derselben Auflösung und mit denselben Anweisungen. Zwei Unterschiede:
   - Ein Agent hat mehrere Aufträge nacheinander bearbeitet, in der App ist jeder Aufruf isoliert.
   - Der Agent für Durchlauf A hat eine frühere Antwort desselben Durchlaufs (s04) nachträglich um eine Unsicher-Markierung ergänzt.

   Die Durchläufe A, B, C und die Prüfung blieben voneinander getrennt.
3. **Kleine Stichprobe.** Bei 79 Formeln liegt das 95-%-Intervall für V3 bei etwa 75–91 %.
4. **Lehrbuchformeln.** Die Physik-Bank-Formeln sind bekannte Formeln. Ob die Erkennung eine absichtlich veränderte Formel (Vorzeichen, Indexreihenfolge) stillschweigend „korrigiert“, misst erst der Gegner-Test. Dieser Fall ist dort jetzt Pflicht, wegen der Grundregel „Meine Herleitung bleibt meine Herleitung“.
5. **Gegner-Test steht noch aus.** Gemeint sind schiefe Fotos, starke Schatten, Bleistift, enge Indizes und Durchgestrichenes. Er wurde wegen des Nutzungslimits angehalten und folgt.
6. **Zählregel nachträglich.** Die Regel aufrecht/kursiv habe ich nach der ersten Auswertung ergänzt. Die strengen Werte stehen in Abschnitt 3.

## 10. Empfehlung

- **Standard für die App:** V3. Dazu gehören:
  - unsichere Zeilen zuerst zeigen,
  - beide Lesarten im Kasten zum Antippen,
  - Unleserliches als `\todo{unleserlich}`.
- **Prüf-Agent:** verbessern (Abschnitt 5) und neu messen. Erst danach standardmäßig einschalten.
- **Echte Fotos:** 10–20 Seiten mit korrektem LaTeX nach `testdaten/echt/` legen, dann neu messen, auch mit Schriftprofil.

## 11. Selbst nachmessen (auf deinem PC)

Voraussetzungen: Python 3.10 oder neuer, TeX Live (pdflatex) und Claude Code mit Abo-Anmeldung. Die genaue Anleitung zur Anmeldung steht in `docs/CLAUDE_HEADLESS.md`.

```bash
cd server
pip install -e .[dev]
n2p doctor
```

Zuerst den synthetischen Testsatz. V1 bis V3 laufen über die mitgelieferten Antworten in `testdaten/_cache`, ohne neue Aufrufe. V4 und V5 brauchen neue Aufrufe, falls deine TeX-Installation die Prüfbilder minimal anders setzt.

```bash
n2p auswerten --daten ../testdaten/synthetisch --cache ../testdaten/_cache --glossar standard --varianten V1,V2,V3,V4,V5 --aus ../auswertung
```

Danach deine echten Fotos: Pro Seite `name.jpg` und daneben `name.tex` mit dem richtigen LaTeX, Format wie in `testdaten/synthetisch`.

```bash
n2p auswerten --daten ../testdaten/echt --cache ../testdaten/_cache --glossar standard --aus ../auswertung-echt
```

Die Auswertungsdaten dieses Berichts liegen in `docs/messungen/phase1/`:

- `zusammenfassung.json`: Standardzählung.
- `zusammenfassung_streng.json`: strenge Zählung.
- `einzeldurchlaeufe.json`: die einzelnen Durchläufe.
- `bericht_V*.md`: Bericht je Variante.
- `skripte/`: die Zusatzanalysen dieses Berichts.
