# Terminal-Befehle

Alles, was im Dashboard geht, geht auch im Terminal. Deutsche Namen funktionieren auch (in Klammern).

## Starten & Stoppen

| Befehl | Was er macht |
|---|---|
| `flexano start` (`starten`) | Startet Flexano im Hintergrund mit Wächter (startet nach Absturz neu) und öffnet Flexano als Programm-Fenster (oder als Browser-Tab, siehe Einstellung „Dashboard öffnen als“). `--no-browser` = ohne Fenster |
| `flexano stop` (`stopp`) | Beendet Flexano |
| `flexano restart` (`neustart`) | Neu starten |
| `flexano status` | Läuft der Server? Welche Anbieter, Kanäle, Autostart, Fähigkeiten? |
| `flexano app` (`programm`) | Flexano als eigenes Programm-Fenster öffnen – ohne Adressleiste und Tabs (startet Flexano, falls nötig). `--zeigen` = nur anzeigen, welcher Browser dafür benutzt wird |
| `flexano open` (`öffnen`) | Dashboard im Browser öffnen (startet Flexano, falls nötig) |
| `flexano run` | Im Vordergrund laufen lassen (zum Zuschauen; Strg+C beendet) |

## Einrichten

| Befehl | Was er macht |
|---|---|
| `flexano setup` (`einrichten`, `onboard`) | Assistent: Name → KI-Anbieter & Keys (mit echter Test-Antwort) → Modelle automatisch → Fähigkeiten-Check → Telegram/ntfy → Sprechen → Rechte → Fernzugriff → Autostart |
| `flexano setup BEREICH` | Nur ein Teil: `ki`, `kanäle`, `sprechen`, `rechte`, `fernzugriff`, `autostart` |
| `flexano keys` | Zeigt, für welche Anbieter Keys da sind (nie die Keys selbst) |
| `flexano keys add ANBIETER` | Key eintragen (Eingabe unsichtbar) und sofort testen |
| `flexano keys entfernen ANBIETER [NR]` | Key entfernen |
| `flexano models` (`modelle`) | Modelle je Rolle (Hauptmodell, Schnell, Prüfer, Premium, Bilder) |
| `flexano models setzen ROLLE ANBIETER:MODELL` | Modell an erste Stelle setzen |
| `flexano models test [MODELL]` | Modell mit einer echten Anfrage testen |
| `flexano models verfügbar ANBIETER` | Alle Modelle eines Anbieters auflisten |
| `flexano models auto` | Fehlende Rollen automatisch mit passenden Modellen füllen |
| `flexano check` (`fähigkeiten`) | Reichen die Modelle? (Denken, Prüfer, Bilder sehen, Hören, Sprechen, Telefonieren, Malen, Musik, Video …) |
| `flexano check --fix` | Einrichten, was mit deinen Keys geht |
| `flexano channels` (`kanäle`) | Status aller Kanäle |
| `flexano channels telegram` | Telegram-Bot verbinden und mit dir koppeln |
| `flexano channels ntfy` | Push aufs Handy mit der App ntfy |
| `flexano autostart an` / `aus` | Nach der Anmeldung automatisch im Hintergrund starten |
| `flexano language` (Alias `sprache`) | Zeigt die Sprache der Oberfläche und die möglichen Sprachen |
| `flexano language KÜRZEL` | Sprache ändern: `auto` (wie der Computer), `de`, `en`, `fr`, `es`, `it`, `pt`, `tr`, `pl`, `ru`, `zh`, `ja` |

## Benutzen

| Befehl | Was er macht |
|---|---|
| `flexano chat` | Im Terminal chatten (`/neu`, `/regler 0-3`, `/exit`) |
| `flexano ask "Frage"` (`frag`) | Eine Frage stellen, nur die Antwort ausgeben – gut für Skripte |

## Wartung

| Befehl | Was er macht |
|---|---|
| `flexano doctor` (`doktor`) | Prüft alles und repariert, was gefahrlos geht – auch wenn das Dashboard nicht startet |
| `flexano logs` | Die letzten Einträge im Protokoll · `-f` = live mitlesen · `-n 100` = mehr |
| `flexano update` (`aktualisieren`) | Neue Version von GitHub holen: vorher Backup, nur das Programm wird ausgetauscht, Daten bleiben, dann Neustart. Geht mit Git-Kopie und mit Download |
| `flexano update prüfen` | Nur nachsehen, ob es etwas Neues gibt |
| `flexano update zurück` | Letztes Update rückgängig machen |
| `flexano update kanal stabil\|neueste` | Nur fertige Versionen oder jede Änderung |
| `flexano update repo NAME/Flexano` | GitHub-Repository einstellen (sonst aus der Git-Adresse) |
| `flexano backup [ORDNER]` (`sicherung`) | Sicherung von Programm und Daten: eigener Ordner mit Backup und passender Anleitung (ohne API-Keys und Tresor), Standard: ~/Flexano-Backups |
| `flexano version` | Version und Ordner |
| `flexano dev …` | Entwickler-Werkzeug für Erweiterungen (siehe Dashboard → Werkstatt) |

## Umgebungsvariablen

| Variable | Wofür |
|---|---|
| `FLEXANO_HOME` | Anderer Daten-Ordner statt `~/.flexano` (z. B. für ein zweites Flexano) |
| `FLEXANO_NO_BROWSER=1` | Beim Start keinen Browser öffnen |
| `NO_COLOR=1` | Ausgabe ohne Farben |
| `FLEXANO_LANG=en` | Sprache der Oberfläche für diesen Aufruf festlegen (sonst Einstellung bzw. Systemsprache) |
