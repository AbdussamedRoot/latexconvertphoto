# Lizenzhinweis – abgeleitete Daten aus MathWriting

Die Dateien in diesem Ordner sind **abgeleitet** aus dem Datensatz *MathWriting*
(Google, 2024; Gervais, Fadeeva, Maksai: „MathWriting: A Dataset For Handwritten
Mathematical Expression Recognition“, arXiv:2404.10690).

- `glyphen.npz`: normierte, vereinfachte Strichzüge der 6423 Einzelglyphen
  (Verweise aus `symbols.jsonl`, Strokes aus den referenzierten InkMLs in `train/`).
- `mathwriting_auswahl.npz`: eine Auswahl kompletter, echt handgeschriebener
  Ausdrücke aus dem Split `test/` mit ihrem `normalizedLabel`.
  Aus `valid/` wird nichts verwendet.

Lizenz: **CC BY-NC-SA 4.0** (https://creativecommons.org/licenses/by-nc-sa/4.0/).
Die LaTeX-Ausdrücke stammen laut MathWriting teilweise aus Wikipedia (CC BY-SA 4.0).
Nicht-kommerzielle Nutzung, Namensnennung, Weitergabe unter gleichen Bedingungen.
Neu erzeugen: `python3 -m notiz2paper.synth.symbols --cache-bauen --mathwriting <pfad>`.
