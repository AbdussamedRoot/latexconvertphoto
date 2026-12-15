# Vorlagen (Phase 2)

Der **Inhalt** eines Dokuments (Metadaten, Abschnitte, Blöcke, Literatur) und sein **Layout** (Vorlage, Variante, Optionen) werden getrennt gespeichert. Deshalb kannst du die Vorlage jederzeit wechseln, ohne dass sich am Inhalt etwas ändert.

```
server/notiz2paper/dokument/   Inhaltsmodell (Dokument, Abschnitt, Block, Metadaten, Layout), Satz der Blöcke
server/notiz2paper/vorlagen/   Katalog, Rendern (Jinja2), Kompilieren (latexmk), deutsche Fehlermeldungen,
                               Wort-/Längenzählung, Klassenverwaltung, Vorschau, eigene Vorlagen
  daten/<id>/vorlage.json      Manifest: Name, Kategorie, Optionen, Varianten, Felder für den Assistenten, Grenzen
  daten/<id>/main.tex.j2       Vorlage (Jinja2 mit LaTeX-freundlichen Begrenzern ((* … *)), ((( … ))))
  daten/_gemeinsam/            gemeinsame Bausteine (Markierungen, Schriften, Farben, Schlussteil)
  vorschau/                    Galerie-Bilder (eine Kachel je Variante)
```

## Blöcke und wie Vorlagen sie darstellen

| Block | Bedeutung | Darstellung (die Vorlage kann sie ändern) |
|---|---|---|
| `text` | Fließtext mit `$…$` | Absatz; mit `ergaenzung` → `\nzpergaenzung` (Lernskript: **[E]**) |
| `formel` | abgesetzte Formel | `equation`; eingerahmt → `\nzpbox` (Journal: `\boxed`, Lernskript: farbiger Kasten) |
| `herleitung` | mehrzeilige Rechnung | `align`, nur die letzte Zeile bekommt eine Nummer |
| `bild` | Skizze oder Abbildung | `figure` (Beamer: ohne Gleiten, Poster: `tikzfigure`, mehrspaltig: fest) |
| `kasten` | Definition, Satz, Beweis, Merke, Beispiel, Bemerkung, Aufgabe, Lösung | Umgebungen `nzpdefinition` … `nzploesung` |
| `todo` | z. B. „unleserlich“ | `\todo{…}` (rot) |
| `randnotiz` | Randnotiz aus dem Foto | Fußnote (Mitschrift: am Rand) |
| `roh` | selbst eingegebenes LaTeX | unverändert (gefährliche Befehle wie `\input` werden entfernt) |

Unsichere Stellen bleiben immer sichtbar: `\nzpunsicher{a}{b}` (beide Lesarten) und `\nzpunleserlich` mit `\todo{unleserlich}`. Vor jedem Block steht `%% nzp:block <id>`. Darüber ordnet der Kompilierdienst Fehlermeldungen dem Block zu, und damit auch der Stelle im Foto.

## Vorlagen

| Kategorie | Vorlage | Varianten / Optionen | Klasse |
|---|---|---|---|
| Journal | APS Physical Review | PRD, PRL, PRX, PR Research*, PRA, PRB, PRC, PRE, RMP × Reprint/Preprint; Regular Article/Letter | REVTeX 4.2f (TeX Live) |
| Journal | J. Math. Phys. (AIP) | Reprint/Preprint | REVTeX 4.2 `aip,jmp` |
| Journal | Physics Letters B | Preprint / Endformat 5p zweispaltig | elsarticle |
| Journal | arXiv-Preprint | 1/2 Spalten, DE/EN, Schrift, Farbe | article |
| Journal | JHEP | – | jheppub v1.1227 + JHEP.bst (SISSA, nachgeladen) |
| Journal | Classical and Quantum Gravity | Paper/Letter, anonymisiert | IOP iopjournal 2024 (nachgeladen) |
| Journal | General Relativity and Gravitation | 1/2 Spalten | Springer Nature sn-jnl (nachgeladen) |
| Journal | European Physical Journal C | zweispaltig (iicol) / einspaltig | Springer Nature sn-jnl (nachgeladen) |
| Schule | Lernskript | farbige Kästen, [E]-Ergänzungen, 1/2 Spalten | KOMA-Script + tcolorbox |
| Schule | Vorlesungsmitschrift | breiter Rand für Randnotizen, Kopfzeile mit Fach/Dozent/Datum | KOMA-Script |
| Schule | Übungsblatt | Aufgaben nummeriert, Lösungen ein-/ausblendbar | KOMA-Script + tcolorbox |
| Schule | Formelsammlung/Spickzettel | 2–4 Spalten, hoch/quer, 9/10 pt | KOMA-Script + multicol |
| Schule | Facharbeit | Deckblatt, Inhaltsverzeichnis, 1,5-zeilig, Korrekturrand, Zitate als Nummern/Autor-Jahr/Fußnoten, Selbstständigkeitserklärung | KOMA-Script + biblatex |
| Präsentation | Beamer | 16:9 / 4:3, Farbschema, Schrift | beamer |
| Präsentation | Poster | A0/A1, hoch/quer, 2–4 Spalten | tikzposter |

\* REVTeX 4.2f hat keine eigene Option für Physical Review Research. Die Vorlage verwendet deshalb den allgemeinen Physical-Review-Stil `physrev`.

**Stiloptionen** (wo sinnvoll):
- Sprache Deutsch oder Englisch;
- 1 oder 2 Spalten;
- Schrift Computer Modern, Latin Modern, STIX oder Libertinus;
- Gleichungsnummern pro Abschnitt;
- Farbschema (Blau, Grün, Rot, Lila, Petrol, Grau).

Journal-Vorlagen sind englisch und folgen dem Verlagsstil.

## Grenzen und Wortzähler

Der Assistent zeigt die Wortzahl des Abstracts und die Grenze des Journals an. `zaehlen.pruefen` warnt nur und kürzt nie.

| Journal | Grenze | Quelle |
|---|---|---|
| PRL | 3750 Wörter nach APS-Längenrechnung, Abstract ≤ 600 Zeichen | journals.aps.org/prl/authors |
| PRA–PRE, PR Research (Letter) | 4500 Wörter | journals.aps.org/authors/length-guide |
| APS allgemein | Abstract < 500 Wörter | journals.aps.org/authors/style-basics |
| RMP | 50 000 Wörter | journals.aps.org/rmp/authors |
| arXiv | Abstract ≤ 1920 Zeichen, nur ASCII | info.arxiv.org/help/prep.html |
| JMP, PLB | Abstract etwa 250 Wörter (Richtwert, nicht offiziell bestätigt) | Autorenhinweise der Verlage |
| CQG | Abstract „normally not more than 300 words“ (Richtwert) | offizielles IOP-Template |
| EPJC | Abstract 150–250 Wörter (Richtwert) | ältere EPJ-Autorenhinweise |

So zählt die APS-Längenrechnung:
- Text, dazu 16 Wörter pro Gleichungszeile.
- Abbildungen einspaltig: 150 ÷ Seitenverhältnis + 20 Wörter.
- Abbildungen zweispaltig: 300 ÷ (0,5 · Seitenverhältnis) + 40 Wörter.
- Bei PRX und RMP zählt jede Abbildung pauschal 170 bzw. 340 Wörter.

## Klassen: Version prüfen und offizielle Dateien laden

```bash
n2p klassen pruefen          # installierte Version gegen CTAN bzw. Verlag
```

```bash
n2p klassen holen alle       # Verlagsklassen (JHEP, IOP, Springer Nature) offiziell laden
```

- **Klassen aus TeX Live** (REVTeX, elsarticle, KOMA-Script, Beamer, tikzposter): Ist eine davon veraltet, nennt `pruefen` den passenden Befehl `tlmgr update …`.
- **Verlagsklassen** (JHEP, IOP, Springer Nature): Sie landen in `~/Notiz2Paper/klassen/<name>/`. Daneben liegt `quelle.json` mit URL, Datum und Prüfsumme. Ändert der Verlag die Datei, meldet `pruefen` ein Update.

## Befehle

```bash
n2p vorlagen liste           # alle Vorlagen und Varianten
```

```bash
n2p vorlagen test            # jede Variante mit Beispielinhalt kompilieren (Pflichttest)
```

```bash
n2p vorlagen vorschau        # Galerie-Bilder neu erzeugen (--gross: ganze Seiten)
```

```bash
n2p vorlagen eigene meine.cls --name "Meine Vorlage"
```

```bash
n2p vorlagen setzen dokument.json --vorlage aps --variante prl-reprint --aus ausgabe/
```

Eine **eigene Vorlage** legst du aus einer `.tex`-Datei an (die Präambel wird übernommen), aus einer `.cls`-Datei oder aus einer `.sty`-Datei. Notiz2Paper kompiliert sie sofort mit dem Beispielinhalt und erklärt Fehler auf Deutsch.

## Eine neue Vorlage hinzufügen

1. Ordner `daten/<id>/` mit `vorlage.json` und `main.tex.j2` anlegen. Eine vorhandene Vorlage ist ein gutes Muster.
2. In `main.tex.j2` die gemeinsamen Bausteine einbinden: `((* include "befehle.tex.j2" *))`, dazu nach Bedarf `schrift`, `farben` und `schluss`. Danach `((( koerper )))` und `((( anhang )))` an die richtige Stelle setzen.
3. `n2p vorlagen test --nur <id>` ausführen, danach `n2p vorlagen vorschau --nur <id>`.
