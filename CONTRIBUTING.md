# Mitmachen bei Flexano

Schön, dass du helfen willst! Fehler melden, Ideen, Übersetzungen und Code sind willkommen.
*English: Issues and pull requests in English are welcome too.*

## Fehler melden und Ideen

- **Fehler:** [Issue öffnen](https://github.com/fabianhxxx-alt/Flexano/issues). Schreib dazu, was du gemacht hast,
  was passiert ist und was du erwartet hast. Sehr hilfreich ist die Ausgabe von `flexano doktor`.
  **Entferne vorher API-Keys, Passwörter und private Daten.**
- **Sicherheitslücken** bitte **nicht** öffentlich melden, sondern wie in [SECURITY.md](SECURITY.md) beschrieben.

## Entwickeln

```bash
git clone https://github.com/fabianhxxx-alt/Flexano.git
cd Flexano
./install.sh                     # Windows: powershell -ExecutionPolicy Bypass -File install.ps1
```

Deine echten Daten bleiben in `~/.flexano`. Zum Ausprobieren lieber einen eigenen Datenordner nehmen:
`FLEXANO_HOME=/tmp/flexano-test flexano start`.

### Prüfen, bevor du einen Pull-Request schickst

```bash
python -m pip install pytest ruff
ruff check flexano tests tools        # Code-Prüfung (fehlende Namen, unbenutzte Importe, Syntax)
python -m pytest tests -q             # Tests – nutzen einen leeren Test-Datenordner, kein Internet nötig
python tools/i18n_check.py --strict   # jeder neue Text braucht eine englische Übersetzung
python tools/ci_smoke.py              # startet Flexano einmal komplett und prüft Dashboard, API und Befehle
```

Dieselben Prüfungen laufen automatisch auf GitHub (Windows, Linux, macOS).

## Wo liegt was?

| Ordner/Datei | Inhalt |
|---|---|
| `flexano/server.py` | Web-Server: Anmeldung, Schutz, Grund-API |
| `flexano/routen/` | weitere API-Bereiche (Handy, Assistent, Medien, Projekte, Einrichtung, Entwickler) |
| `flexano/web/app.js` + `flexano/web/js/*.js` | Dashboard. Die Teile werden in Namens-Reihenfolge zu **einem** Skript verbunden |
| `flexano/agent.py`, `flexano/tools.py` | KI-Schleife und Werkzeuge |
| `flexano/i18n/en.json` | englische Übersetzungen (Schlüssel = deutscher Text) |
| `android/` | Android-App (Kotlin) |
| `installer/` | Windows-Setup (Inno Setup) |
| `tests/` | automatische Tests |

## Regeln für Code

- **Texte:** Oberfläche und Meldungen auf Deutsch, immer mit `t("…")` (Python) bzw. `t("…")` (JavaScript),
  dazu die englische Übersetzung in `flexano/i18n/en.json`.
- **Einheitliche Oberfläche:** keine `alert`/`confirm`/`prompt` und keine nativen Dropdowns. Nimm `fxConfirm`,
  `fxPrompt` und die Baukasten-Elemente aus `flexano/web/js/70-baukasten.js`. Prüfe hell, dunkel und Handy-Breite.
- **Sicherheit zuerst:** Neue Werkzeuge, die etwas verändern, respektieren die Zugriffsstufen („Nachfragen“, „Klug“,
  „Voll“, „Nur lesen“). Fremde Inhalte (Web, E-Mail) gelten als Daten, nie als Anweisung.
- **Keine Geheimnisse ins Repository:** keine Keys, Tokens, Passwörter, Signier-Schlüssel oder persönlichen Daten.
- **Fehler nicht verschlucken:** statt `except Exception: pass` lieber `swallowed()` aus `flexano/fehler.py`.
  Dann tauchen die Fehler im Doktor auf.
- **Abhängigkeiten:** Neue Pakete nur, wenn nötig und mit freier Lizenz (MIT, BSD, Apache-2.0, ISC, PSF, MPL-2.0).
  Eintragen in `requirements.txt`, die geprüfte Version in `constraints.txt`.

## Lizenz deiner Beiträge

Flexano steht unter der [MIT-Lizenz](LICENSE). Mit einem Pull-Request stimmst du zu, dass dein Beitrag unter
derselben Lizenz veröffentlicht wird, und bestätigst, dass du das Recht dazu hast. Kopiere also keinen fremden Code,
dessen Lizenz das nicht erlaubt.
