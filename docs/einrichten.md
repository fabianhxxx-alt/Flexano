# Flexano einrichten – Schritt für Schritt

Diese Anleitung führt dich vom Herunterladen bis zum ersten Gespräch.
Du brauchst etwa **10 Minuten**. Alles, was du tippen musst, steht in grauen Kästen: kopieren, ins Terminal einfügen, Enter.

> **Terminal öffnen**
> - **Windows:** Start-Taste drücken, „PowerShell“ tippen, Enter. Einfügen: Rechtsklick.
> - **Mac:** `⌘` + Leertaste, „Terminal“ tippen, Enter. Einfügen: `⌘` + `V`.
> - **Linux:** `Strg` + `Alt` + `T`. Einfügen: `Strg` + `Umschalt` + `V`.

---

## Was du brauchst

- Einen PC mit **Windows 10/11**, **macOS 12 oder neuer** oder **Linux** (z. B. Ubuntu 22.04)
- **Python 3.10 oder neuer** und **Git**. Falls sie fehlen, einmal ausführen:
  - Windows (PowerShell): `winget install Python.Python.3.12 Git.Git` – danach PowerShell neu öffnen
  - Mac: `brew install python@3.12 git` (Homebrew gibt es auf https://brew.sh)
  - Linux: `sudo apt install python3 python3-venv git`
- Einen **kostenlosen Zugang (API-Key)** bei mindestens einem KI-Anbieter, siehe Schritt 3.

---

## Schritt 1 – Herunterladen

**Weg A, mit Git (empfohlen, dann gehen Updates am besten):**
```bash
git clone https://github.com/fabianhxxx-alt/Flexano.git Flexano
cd Flexano
```

**Weg B, ohne Git:**
1. Oben auf dieser GitHub-Seite auf den grünen Knopf **„Code“** klicken, dann **„Download ZIP“**.
2. Die ZIP-Datei entpacken, z. B. in deinen persönlichen Ordner.
3. Im Terminal in den Ordner wechseln, z. B.:
   ```bash
   cd Flexano-main
   ```
   (Unter Windows geht auch: im entpackten Ordner Rechtsklick auf `install.ps1` → **Mit PowerShell ausführen**, dann weiter bei Schritt 3.)

## Schritt 2 – Installieren

**Windows:**
```powershell
powershell -ExecutionPolicy Bypass -File install.ps1
```

**Mac und Linux:**
```bash
./install.sh
```

Das dauert beim ersten Mal 1–3 Minuten. Danach gibt es:
- den Befehl **`flexano`** im Terminal,
- das Symbol **„Flexano“**: Windows und Linux im Startmenü und auf dem Desktop, Mac im Programme-Ordner (Launchpad).

Am Ende fragt das Programm: **„Jetzt einrichten?“** Drück einfach **Enter**.

> Meldet das Terminal „flexano: Befehl nicht gefunden“, öffne einfach ein **neues** Terminal-Fenster.

## Schritt 3 – KI-Anbieter verbinden (das Wichtigste)

Flexano braucht ein KI-Modell zum Denken. Der Assistent fragt dich, welchen Anbieter du nutzen willst.
Bei diesen bekommst du in wenigen Minuten einen Key:

| Anbieter | Wo es den Key gibt |
|---|---|
| NVIDIA | https://build.nvidia.com → anmelden → „Get API Key“ |
| Groq | https://console.groq.com/keys → „Create API Key“ |
| Google Gemini | https://aistudio.google.com/apikey → „API-Schlüssel erstellen“ |
| OpenRouter | https://openrouter.ai/keys → „Create Key“ |

So geht's:
1. Auf der Seite des Anbieters anmelden und einen Key erstellen.
2. Den Key kopieren (eine lange Zeichenkette).
3. Im Assistenten einfügen. Flexano **testet ihn sofort** und sucht die passenden Modelle selbst aus.

**Tipp:** Trag **zwei Anbieter** ein. Ist einer überlastet, springt der andere ein.
Später weitere Keys eintragen: `flexano keys add groq` (statt `groq` den Namen des Anbieters).

Deine Keys bleiben auf deinem PC (`~/.flexano`, nur für dich lesbar) und werden nirgends angezeigt.

## Schritt 4 – Der Rest des Assistenten

Danach fragt der Assistent noch ein paar Dinge. Alles ist **freiwillig**; mit Enter überspringst du einen Punkt:

- **Telegram:** mit Flexano vom Handy schreiben und telefonieren, siehe Schritt 6
- **Sprechen:** Mikrofon und Stimme
- **Rechte:** was Flexano am PC darf (z. B. Programme öffnen). Standard: **erst nachfragen**
- **Fernzugriff:** das Dashboard auch vom Handy aus öffnen
- **Autostart:** Flexano nach dem Anmelden automatisch starten

Einen Teil später nochmal machen: `flexano setup ki` (oder `kanäle`, `sprechen`, `rechte`, `fernzugriff`, `autostart`).

## Schritt 5 – Starten

- **Doppelklick auf „Flexano“** (Schreibtisch oder Startmenü), oder im Terminal:
  ```bash
  flexano start
  ```
- Flexano öffnet sich als eigenes Programm-Fenster (im Browser geht es auch: **http://localhost:8765** oder `flexano open`)
- Schreib oben ins Feld zum Beispiel: *„Was kannst du alles?“*

Läuft alles? Prüfen und automatisch reparieren:
```bash
flexano doctor
```

## Schritt 6 – Telegram (optional, sehr praktisch)

1. Öffne Telegram und such nach **@BotFather**.
2. Schreib `/newbot`, gib einen Namen ein (z. B. „Mein Flexano“) und einen Benutzernamen, der auf **bot** endet.
3. BotFather schickt dir einen **Token** (sieht aus wie `123456:ABC…`). Kopieren.
4. Im Terminal:
   ```bash
   flexano channels telegram
   ```
   Den Token einfügen.
5. Schreib deinem neuen Bot in Telegram „Hallo“. Damit ist er **nur mit dir** gekoppelt; Fremde bekommen keine Antwort.

Im Telegram-Chat zeigt **`/`** alle Befehle, z. B. `/anruf` zum Telefonieren oder `/hilfe`.

**Profilbild für den Bot (optional):** Bei @BotFather `/setuserpic` schreiben, deinen Bot wählen und das Bild
[`flexano/web/brand/flexano-profilbild.png`](../flexano/web/brand/flexano-profilbild.png) als **Foto** schicken.

## Schritt 7 – Reichen meine KI-Modelle?

```bash
flexano check
```

Das zeigt mit ✔ / ! / ✘, was schon geht (Denken, Bilder sehen, Hören, Sprechen, Telefonieren …) und welcher Anbieter fehlt.
`flexano check --fix` richtet selbst ein, was mit deinen Keys möglich ist.

---

## Wenn etwas nicht geht

| Problem | Lösung |
|---|---|
| „Python 3.10 oder neuer fehlt“ | Windows: `winget install Python.Python.3.12` · Mac: `brew install python@3.12` · Linux: `sudo apt install python3 python3-venv` |
| `flexano` wird nicht gefunden | neues Terminal-Fenster öffnen |
| Dashboard öffnet sich nicht | `flexano status`, dann `flexano restart` |
| KI antwortet nicht | `flexano doctor` – zeigt, ob ein Key falsch oder ein Anbieter am Limit ist |
| Mikrofon geht nicht | Im Programm-Fenster ist es schon erlaubt. Im Browser: am PC über `http://localhost:8765` öffnen (Browser erlauben das Mikrofon nur dort oder über https) |
| Windows: „Ausführung von Skripts ist deaktiviert“ | den Installer so starten: `powershell -ExecutionPolicy Bypass -File install.ps1` |
| Mac: Flexano darf Maus/Tastatur/Bildschirm nicht | Systemeinstellungen → Datenschutz & Sicherheit → **Bedienungshilfen** und **Bildschirmaufnahme**: Terminal bzw. Python erlauben |
| Irgendwas anderes | `flexano logs -f` zeigt, was gerade passiert |

## Aktualisieren, sichern, entfernen

```bash
flexano update      # neue Version holen – deine Daten bleiben
flexano backup      # alle Daten sichern (ohne Keys)
```

**Entfernen:** `flexano stop`, dann den Programmordner löschen.
Deine Daten liegen getrennt in `~/.flexano`; lösch den Ordner nur, wenn du wirklich alles weg haben willst.
