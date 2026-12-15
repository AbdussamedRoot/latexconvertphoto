# Workflow-Plan Notiz2Paper

Stand: Phase 1 gemessen (docs/messungen/BERICHT_PHASE1.md), Phase 2 fertig (15 Vorlagen, 43 Varianten), Phase 3 fertig (Server-API mit TLS und QR-Kopplung, Android-App mit erstem Start, Editor, Prüfansicht; Ende-zu-Ende getestet). Als Nächstes Phase 4 (Export). Reihenfolge laut Auftrag: 1) Erkennung + Testsatz → **Stopp mit Messwerten** → 2) Vorlagen + Vorschau → 3) Android-App → 4) Export.

## Architektur

```
 Handy (Android-App, Kotlin/Compose)                PC (Python-Server „notiz2paper“)
 ┌──────────────────────────────┐   TLS + Token    ┌───────────────────────────────────────┐
 │ Kamera/ML-Kit-Scanner/Galerie│ ───────────────► │ Bildvorbereitung (OpenCV)             │
 │ Projekte, Abschnitte, Diktat │   gekoppelt per  │ Erkennung: claude -p (dein Abo)       │
 │ Vorlagen-Galerie, Assistent  │   QR-Code;       │   Layout → 3 Durchläufe → Konsens     │
 │ Editor Foto | LaTeX | PDF    │   unterwegs über │   → Prüf-Agent (Rendern + Vergleich)  │
 │ Prüfansicht (rot zuerst)     │ ◄─────────────── │ Plausibilität, Schriftprofil, Glossar │
 │ Export: PDF, ZIP, arXiv-Check│   Tailscale      │ Vorlagen + latexmk/TeX Live + SyncTeX │
 └──────────────────────────────┘                  └───────────────────────────────────────┘
```

## Phasen und Parallelität

| Phase | Teilaufgabe | parallel zu |
|---|---|---|
| 0 | Umgebung, Netz, Recherche „Claude Code headless mit Abo“ | – |
| 1A | Bildvorbereitung: Blatt finden/entzerren/drehen, Schatten, Kontrast, Raster/Linien/Lochrand entfernen, Unschärfe-/Dunkel-Warnung, Zeilen/Kacheln, Nahaufnahmen registrieren | 1B, 1C, 1D |
| 1B | Testsatz-Generator: echte Handschrift (MathWriting) + Physik-Formeln aus handgeschriebenen Einzelzeichen, Papier- und Foto-Simulation, Format für echte Fotos | 1A, 1C, 1D |
| 1C | LaTeX-Analyse: Normalisierung, zeichengenauer Vergleich, Mehrheitsentscheid, Metriken, Mathe-Plausibilität | 1A, 1B, 1D |
| 1D | Orchestrierung: Claude-Backend, Prompts, Layout-Pass, 3 unabhängige Durchläufe, Prüf-Agent, Ampel, Schriftprofil/Kalibrierung/Korrekturen/Glossar | 1A, 1B, 1C |
| 1E | Messung: Pipeline-Varianten V1…V5 auf dem Testsatz (Erkennungs-Durchläufe als parallele Agenten) | 1G |
| 1F | Gegnerischer Agent: harte Fälle bauen, Erkennung brechen, Fixes | – |
| 1G | Offene Modelle als Zweitmeinung messen, nur bei messbarer Verbesserung behalten | 1E |
| ⏸ | **Bericht mit gemessener Genauigkeit → Freigabe abwarten** | |
| 2 | Vorlagen-Engine (Inhalt/Layout getrennt) ‖ APS REVTeX 4.2 ‖ weitere Journals ‖ Schule/Lernen ‖ Beamer/Poster ‖ Kompilierdienst (SyncTeX, deutsche Fehlererklärungen) ‖ Vorschaubilder ‖ CI-Kompiliertest | intern parallel |
| 3 | Server-API ‖ App: Kopplung, Kamera/Scanner, Projekte/Abschnitte, Assistent, Editor, Prüfansicht, Versionen, Literatur, Übersetzung | intern parallel |
| 3a | **Erster Start (Onboarding):** Foto-Schule (Licht, Schatten, gerade von oben, ganzes Blatt, scharf, Nahaufnahme für kleine Indizes) → Kalibrierungsblatt (Zeichen abschreiben, ausgedruckt oder ohne Drucker nach Anleitung auf eigenem Papier) → Foto mit Live-Prüfung → Schriftprofil anzeigen und bestätigen → Probefoto | Teil von 3 |
| 4 | Export: PDF teilen, Overleaf-ZIP, arXiv-Check | – |
| Ende | Unabhängiger Agent prüft die App aus Nutzersicht; README | – |

## Grundregeln (gelten für jede Stufe)

- Nichts erfinden, nichts „verbessern“: nur übernehmen, was auf den Fotos steht.
- Unleserliches → `\todo{unleserlich}`, nie raten. Uneinige Durchläufe → markieren (gelb/rot).
- Plausibilitäts-Checks warnen nur, sie ändern nie etwas.
- Fotos verlassen die eigenen Geräte nur für die Erkennung über Claude.

## Erster Start der App (Wunsch aus Phase 2, umgesetzt in Phase 3)

1. **Foto-Schule**, bevor das erste Foto entsteht. Kurze Bildtafeln, die auch später bei jeder Aufnahme als Hinweis erscheinen:
   - helles, gleichmäßiges Licht (Tageslicht am Fenster oder Deckenlampe), kein Blitz und kein glänzender Lichtfleck;
   - kein eigener Schatten: das Handy nicht zwischen Lampe und Blatt halten;
   - Blatt flach hinlegen, ganz im Bild, gerade von oben;
   - ruhig halten, die App löst erst aus, wenn das Bild scharf ist;
   - lieber näher herangehen als zoomen; für winzige Indizes eine zusätzliche Nahaufnahme.

   Die App prüft jedes Foto live auf Dunkelheit, Unschärfe, Schatten und Schräglage (Server: `assess_quality`) und warnt vor der Erkennung.
2. **Kalibrierungsblatt**. Die App fordert dich auf, bestimmte Zeichen zu schreiben und zu fotografieren: lateinische und griechische Buchstaben, Ziffern, ∇ ∂ δ ∧ ⊗ ⊕ ∫ ∮ ∑, Indizes, Striche, Komma- und Semikolon-Ableitungen.
   - **Mit Drucker:** Blatt mit Kästchen und Eckmarkern ausdrucken und ausfüllen (`n2p kalibrierung blatt`).
   - **Ohne Drucker:** Die App zeigt Zeile für Zeile, was du auf kariertes Papier schreiben sollst.

   Danach wird das Blatt fotografiert, und die App zeigt die ausgeschnittenen Zeichen zur Kontrolle. Daraus entsteht das Schriftprofil, und die Verwechslungspaare (ν/v, ξ/ζ, ω/w …) werden gezielt geprüft.
3. **Probefoto** einer echten Notizseite. Danach siehst du das Ergebnis mit Ampel.
