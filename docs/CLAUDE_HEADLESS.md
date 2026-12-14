# Erkennung über dein Claude-Abo (ohne API-Key)

Recherche vom 14.12.2026, Quelle ist die offizielle Claude-Code-Dokumentation (code.claude.com/docs).

## Kurzfassung

- Notiz2Paper ruft das **unveränderte Programm `claude`** (Claude Code) im Headless-Modus auf: `claude -p`.
- Angemeldet wird **nur über Claude Code selbst**, und zwar auf einem von zwei Wegen:
  1. Einmal im Terminal `claude` starten, dann `/login` und mit deinem Claude-Konto (Pro/Max) anmelden. Das ist der Standardweg.
  2. Wenn keine Browser-Anmeldung möglich ist: `claude setup-token`. Das erzeugt ein **Ein-Jahres-Token** für dein Abo. Du setzt es selbst als Umgebungsvariable `CLAUDE_CODE_OAUTH_TOKEN`.
- Notiz2Paper **liest, speichert und überträgt keine Zugangsdaten**. Laut den Nutzungsbedingungen ist genau das die erlaubte Form: Der Endnutzer meldet sich selbst im unveränderten Claude-Code-Programm mit seinem eigenen Abo an.
- **Kein API-Key, keine Zusatzkosten.** Die Nutzung zählt zu den Nutzungsgrenzen deines Abos, die für „gewöhnliche, individuelle Nutzung“ ausgelegt sind.

## Wichtige Details aus der Doku

| Thema | Was die Doku sagt | Was Notiz2Paper daraus macht |
|---|---|---|
| Vorrang der Zugangsdaten | Im `-p`-Modus wird `ANTHROPIC_API_KEY` **immer** verwendet, wenn er gesetzt ist. Das wäre eine kostenpflichtige API-Abrechnung. | Der Server entfernt `ANTHROPIC_API_KEY`, `ANTHROPIC_AUTH_TOKEN` und Cloud-Anbieter-Schalter aus der Umgebung des Unterprozesses. |
| `--bare` | Liest **keinen** Abo-Login und auch nicht `CLAUDE_CODE_OAUTH_TOKEN`, sondern nur einen API-Key. | Wird **nie** benutzt. Zur Abschottung dient stattdessen `--safe-mode` (Hooks, Plugins und CLAUDE.md sind aus, der Login bleibt). |
| Strukturierte Antwort | `--output-format json` + `--json-schema '…'` liefert das Ergebnis im Feld `structured_output`. | Jede Antwort folgt einem festen JSON-Schema und wird zusätzlich geprüft. |
| Bilder | Eine Nachricht im Format `stream-json` kann Bild-Blöcke enthalten (`{"type":"image","source":{"type":"base64",…}}`). | Bildausschnitte gehen direkt als PNG in die Nachricht, ohne Werkzeug-Aufrufe (`--tools ""`). |
| Datenschutz | `--no-session-persistence` speichert die Sitzung nicht auf der Festplatte. | Gesetzt: Fotos landen nicht im Claude-Verlauf. Telemetrie und Fehlerberichte sind abgeschaltet. |

## Aufruf, so wie ihn der Server baut

```text
claude -p --input-format stream-json --output-format stream-json --verbose
       --model opus --system-prompt-file <datei> --tools "" --json-schema '<schema>'
       --no-session-persistence --safe-mode --strict-mcp-config --permission-prompts none
```

Über die Standardeingabe kommt genau eine Nachricht: Text mit der Anweisung, dazu die nummerierten Bildausschnitte als PNG.

## Modellwahl

Standard ist `opus`, das stärkste Modell für das Lesen von Handschrift. Wenn du Kontingent sparen willst, geht `sonnet`: `n2p erkennen --modell sonnet …`. Wie stark sich die Genauigkeit dabei ändert, steht im Messbericht.

## Datenfluss

Fotos verlassen deine Geräte nur in einem einzigen Fall: Bildausschnitte gehen über Claude Code an Claude, um sie zu erkennen. Alles andere läuft lokal auf deinem PC: Vorverarbeitung, Konsens, Plausibilitätsprüfung, LaTeX und PDF.
