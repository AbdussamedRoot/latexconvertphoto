# Notiz2Paper

Aus Fotos deiner handschriftlichen Physik-Notizen wird sauberes LaTeX in der Vorlage deiner Wahl, mit Vorschau wie bei Overleaf.

![So sieht die App aus](docs/bilder/app_uebersicht.jpg)

**So funktioniert es:** Die Android-App macht die Fotos und zeigt das Ergebnis. Erkennung und LaTeX laufen auf deinem PC. Handy und PC sprechen verschlüsselt miteinander, im WLAN oder unterwegs über Tailscale. Gelesen wird die Handschrift von Claude über dein Claude-Abo (Claude Code), du brauchst also keinen kostenpflichtigen API-Schlüssel.

**Grundregeln, die die App immer einhält:**

- Es wird nichts erfunden und nichts „verbessert“, nur übernommen, was auf deinen Fotos steht.
- Unleserliches wird nie geraten, sondern als `\todo{unleserlich}` markiert und dir gezeigt.
- Deine Herleitung bleibt deine Herleitung.
- Fotos verlassen deine Geräte nur für die Erkennung über Claude.

---

## 1. Was du brauchst

| Gerät | Voraussetzung |
|---|---|
| **PC** (Windows, macOS oder Linux) | Python 3.10 oder neuer, TeX Live (oder MiKTeX), Claude Code mit deinem Claude-Abo (Pro oder Max) |
| **Handy** | Android 8 oder neuer, zum Beispiel Xiaomi Redmi 13C |

## 2. PC einrichten (einmalig, etwa 30–60 Minuten)

### 2.1 Python

- **Windows:** Python von <https://www.python.org/downloads/> installieren. Im Installer unbedingt **„Add python.exe to PATH“** ankreuzen.
- **macOS:** `brew install python`, oder den Installer von python.org verwenden.
- **Linux:** meist schon vorhanden; sonst `sudo apt install python3 python3-venv`.

### 2.2 LaTeX (TeX Live)

- **Windows:** <https://tug.org/texlive/windows.html> → `install-tl-windows.exe` → Standardinstallation. Das dauert eine Weile, ist aber am verlässlichsten. MiKTeX geht auch; dann beim ersten Setzen fehlende Pakete automatisch nachladen lassen.
- **macOS:** MacTeX von <https://tug.org/mactex/>.
- **Linux:** `sudo apt install texlive-full latexmk`, oder kleiner: `texlive-latex-extra texlive-science texlive-publishers texlive-bibtex-extra biber latexmk`.

### 2.3 Claude Code (für die Erkennung über dein Abo)

Offizielle Anleitung: <https://code.claude.com/docs/en/setup>

- **Windows (PowerShell):** `irm https://claude.ai/install.ps1 | iex`
- **macOS/Linux:** `curl -fsSL https://claude.ai/install.sh | bash`

Danach einmal im Terminal `claude` starten, `/login` eingeben und dich mit deinem Claude-Konto anmelden. Mehr musst du nicht tun. Notiz2Paper ruft Claude Code im Hintergrund auf („headless“) und nutzt dein Abo. Ist auf dem PC ein `ANTHROPIC_API_KEY` gesetzt, entfernt Notiz2Paper ihn für die Erkennung, damit keine API-Kosten entstehen. Details stehen in [docs/CLAUDE_HEADLESS.md](docs/CLAUDE_HEADLESS.md).

### 2.4 Notiz2Paper installieren

Den Code herunterladen. Das geht mit `git clone https://github.com/AbdussamedRoot/latexconvertphoto.git` oder auf GitHub über „Code → Download ZIP“ mit anschließendem Entpacken. Danach im Ordner `server` ausführen:

**Windows (Eingabeaufforderung oder PowerShell):**

```bat
cd latexconvertphoto\server
py -m venv .venv
.venv\Scripts\activate
pip install -e .
n2p doctor
```

**Linux/macOS** (am einfachsten mit den beiden Skripten im Ordner `server`):

```bash
cd latexconvertphoto/server
bash einrichten.sh
```

`einrichten.sh` legt die Python-Umgebung `.venv` an, installiert alles und prüft die Installation. Meldet es, dass `venv` fehlt, führe unter Ubuntu `sudo apt install python3-venv` aus und starte das Skript noch einmal. Den Server startest du danach jedes Mal mit:

```bash
bash start.sh
```

Lieber von Hand? Dann geht es so:

```bash
cd latexconvertphoto/server
python3 -m venv .venv
source .venv/bin/activate
pip install -e .
n2p doctor
```

Den Befehl `n2p` gibt es nur in dieser Umgebung. In jedem neuen Terminal also erst `source .venv/bin/activate` ausführen, oder gleich `bash start.sh` verwenden.

Tipp: Lade den Code am besten mit `git clone` statt als ZIP herunter (`sudo apt install git`). Updates holst du dann einfach mit `git pull` im Ordner `latexconvertphoto`.

`n2p doctor` prüft, ob Python-Pakete, LaTeX und Claude Code gefunden werden. Mit `n2p doctor --test-aufruf` probierst du zusätzlich eine echte, kleine Erkennung aus.

Optional, für die Vorlagen von JHEP, CQG/IOP, GRG und EPJC: `n2p klassen holen jheppub iop sn-jnl`. Damit werden die offiziellen Klassen der Verlage geladen. `n2p klassen pruefen` zeigt, ob deine LaTeX-Klassen aktuell sind.

### 2.5 Server starten

```bash
n2p server
```

Unter Linux/macOS geht das auch mit `bash start.sh`. Beim ersten Start erzeugt der PC ein eigenes Zertifikat und zeigt einen **QR-Code**. Den scannst du gleich mit der App. Ist der QR-Code im Fenster nicht lesbar, öffne die angezeigte PNG-Datei. Unter Windows fragt die Firewall beim ersten Start nach: **„Private Netzwerke“ erlauben**.

Ein weiteres Handy koppelst du so: Lass den Server laufen und führe in einem zweiten Fenster `n2p koppeln` aus. Gekoppelte Geräte zeigt `n2p geraete`, und mit `n2p geraete --entfernen ID` entfernst du eines.

## 3. App aufs Handy

### Weg A: Herunterladen (am einfachsten)

1. Auf dem Handy diese Seite öffnen: <https://github.com/AbdussamedRoot/latexconvertphoto/releases>
2. Beim neuesten Eintrag „Notiz2Paper-App (Build …)“ auf **Notiz2Paper.apk** tippen und herunterladen.
3. Die heruntergeladene Datei antippen. Android fragt, ob der Browser Apps installieren darf. Auf dem Redmi 13C (MIUI/HyperOS) geht das so: **Einstellungen → Apps → Spezielle App-Berechtigungen → Unbekannte Apps installieren → Chrome → Erlauben**. Danach zurück und **Installieren** tippen.
4. Falls MIUI eine „Sicherheitsprüfung“ zeigt: **Trotzdem installieren**. Die App ist nicht aus dem Play Store, sondern direkt aus diesem Projekt.

### Weg B: Per USB-Kabel vom PC

Die Datei `Notiz2Paper.apk` von der Release-Seite auf dem PC herunterladen. Das Handy per USB verbinden und „Dateiübertragung“ wählen. Dann die Datei in den Ordner `Download` kopieren und auf dem Handy mit der App **Dateien** öffnen und installieren (Freigabe wie oben).

### Weg C: Selbst bauen

Mit Android Studio den Ordner `android` öffnen und dann **Build → Build APK(s)** wählen. Im Terminal geht es mit `cd android` und `./gradlew assembleRelease`. Dafür brauchst du JDK 17 oder neuer und das Android SDK. Die APK liegt danach unter `android/app/build/outputs/apk/release/`.

## 4. Erster Start der App

Die App führt dich durch vier Schritte:

1. **Foto-Schule:** sechs kurze Bildtafeln. Sie erklären, wie Fotos gut lesbar werden: helles Licht, kein Schatten, gerade von oben, ruhig halten, kein Blitz und für winzige Indizes eine Nahaufnahme. Die Kamera der App prüft Licht, Schärfe und Neigung live. Vor der Erkennung warnt die App bei unscharfen oder dunklen Fotos.
2. **Mit dem PC verbinden:** den QR-Code von `n2p server` scannen. Ohne Kamera kannst du den Code auch abtippen und vergleichst dann den Zertifikat-Fingerabdruck.
3. **Schriftprobe:** Du schreibst die wichtigen Zeichen (lateinisch, griechisch, Ziffern, ∇ ∂ δ ∧ ⊗ ⊕ ∫ ∮ ∑, Indizes, Striche, Komma- und Semikolon-Ableitungen) und fotografierst sie. **Mit Drucker** füllst du ein Blatt mit Kästchen aus. **Ohne Drucker** zeigt die App Zeile für Zeile, was du auf kariertes Papier schreibst. Danach prüfst du die ausgeschnittenen Zeichen. Die Erkennung lernt daraus und unterscheidet so ν/v, ξ/ζ, ω/w oder ∂/δ/d sicherer.
4. **Probefoto** einer echten Notizseite. Du siehst das Ergebnis mit Ampel: Grün heißt sicher, Gelb heißt prüfen, Rot heißt unsicher.

## 5. Arbeiten mit der App

- **Neues Projekt:** In der Galerie eine Vorlage wählen. Ein Antippen zeigt eine ganze Beispielseite. Der Assistent fragt genau die Angaben ab, die diese Vorlage braucht, samt Wortzähler und Grenze für den Abstract. Deine Angaben (Name, Institution, Schule …) merkt er sich fürs nächste Mal.
- **Fotos hinzufügen:** Beim jeweiligen Abschnitt (Einleitung, Setup, Rechnung, Ergebnisse, Diskussion, Anhang) auf **+** tippen. Dort kannst du fotografieren (Serienaufnahme), mehrere Bilder aus der Galerie wählen, den Google-Dokumentenscanner nutzen oder eigenen Text tippen bzw. diktieren. Durch langes Drücken verschiebst du Einträge.
- **Erkennen:** „Fotos erkennen“ tippen. Jede Zeile wird mehrmals unabhängig gelesen und verglichen. Wo die Lesungen uneins sind, wird markiert und nicht geraten.
- **Prüfen:** Unsichere Stellen kommen zuerst. Oben siehst du dein Foto, darunter, wie die Stelle gesetzt wird. Dann tippst du **Stimmt so**, wählst eine andere Lesart, korrigierst die Stelle mit **Ändern** oder markierst sie mit **Unleserlich**. Korrekturen merkt sich dein Schriftprofil.
- **Editor:** Er hat drei Ansichten: **Foto | LaTeX-Code | PDF**. Tippst du im PDF auf eine Formel, springst du zu Code und Foto, und umgekehrt genauso. LaTeX-Fehler werden auf Deutsch erklärt. Seiten- und Wortzahl werden gegen die Grenzen der Zeitschrift geprüft. Die Vorlage lässt sich jederzeit wechseln, ohne dass sich am Inhalt etwas ändert.
- **Versionen:** Jede Änderung wird gespeichert. Die Unterschiede siehst du farbig, und jede Version lässt sich wiederherstellen.
- **Literatur:** Eine arXiv-Nummer, DOI oder einen INSPIRE-Schlüssel eingeben, dann holt der PC den BibTeX-Eintrag von INSPIRE-HEP.

## 6. Unterwegs: sicher über Tailscale

Zu Hause reicht das WLAN. Für unterwegs empfehle ich **Tailscale**. Es baut ein privates, verschlüsseltes Netz nur zwischen deinen Geräten auf. Der PC wird dabei nicht ins offene Internet gestellt, und du brauchst keine Portfreigabe am Router.

1. Tailscale auf dem PC installieren (<https://tailscale.com/download>) und anmelden.
2. Die Tailscale-App aus dem Play Store aufs Handy installieren und mit **demselben Konto** anmelden.
3. Am PC `n2p koppeln` ausführen und den neuen QR-Code scannen. Er enthält jetzt auch die Tailscale-Adresse (100.x.y.z).

Die App probiert dann zuerst das WLAN und danach automatisch Tailscale. Der PC muss eingeschaltet sein und `n2p server` muss laufen.

## 7. Sicherheit und Datenschutz

- Handy und PC verbinden sich über TLS. Die App vertraut nur genau dem Zertifikat deines PCs, denn sie kennt dessen Fingerabdruck aus dem QR-Code. Andere Geräte im WLAN können sich nicht dazwischenschalten.
- Der Kopplungscode gilt 10 Minuten und nur ein einziges Mal. Nach 5 Fehlversuchen wird er gesperrt. Auf dem PC wird nur ein Hash des Geräte-Tokens gespeichert.
- Fotos, Projekte und Schriftprofil liegen auf deinem PC unter `~/Notiz2Paper` (Windows: `C:\Users\<Name>\Notiz2Paper`). Für die Erkennung gehen Bildausschnitte an Claude. Für die Literatur geht nur die eingegebene Kennung (zum Beispiel die arXiv-Nummer) an INSPIRE.

## 8. Wenn etwas nicht klappt

| Problem | Lösung |
|---|---|
| „PC nicht erreichbar“ | Läuft `n2p server`? Ist das Handy im selben WLAN? Hat die Windows-Firewall Python für „Private Netzwerke“ erlaubt? Unterwegs: Ist Tailscale auf beiden Geräten an? |
| „Zertifikat passt nicht“ | Der PC hat ein neues Zertifikat, zum Beispiel weil der Ordner `~/Notiz2Paper/server` gelöscht wurde. Dann in der App unter Einstellungen → **Neu koppeln** wählen. |
| „Claude Code fehlt“ | Abschnitt 2.3, danach `n2p doctor`. |
| LaTeX-Fehler beim Setzen | Die Meldung im Editor erklärt den Fehler auf Deutsch, und ein Tipp darauf springt zum Block. Fehlende Verlagsklassen lädst du mit `n2p klassen holen …`. |
| App-Update lässt sich nicht installieren | Wenn die neue APK anders signiert ist, die alte App zuerst deinstallieren. Deine Projekte bleiben auf dem PC erhalten. |

## 9. Für Neugierige und Entwickler

- Aufbau und Phasen: [docs/WORKFLOW.md](docs/WORKFLOW.md); Vorlagen: [docs/VORLAGEN.md](docs/VORLAGEN.md); Messung der Erkennung: [docs/messungen/BERICHT_PHASE1.md](docs/messungen/BERICHT_PHASE1.md)
- Server-Tests: `cd server && python -m pytest`. Das Kompilieren aller 43 Vorlagen-Varianten gehört dazu.
- App-Tests: `cd android && ./gradlew testDebugUnitTest`. Die App läuft dabei auf der JVM (Robolectric) gegen den echten Python-Server mit TLS, Kopplung, Vorlagen und LaTeX. Nur die Erkennung kommt aus einem festen Ersatz. Nebenbei entstehen Bildschirmfotos unter `android/app/build/bildschirme/`.
- Eigene Testfotos mit korrektem LaTeX gehören nach `testdaten/echt/`. Die Genauigkeit misst `n2p auswerten`.
