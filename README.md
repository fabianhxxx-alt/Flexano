<p align="center"><img src="flexano/web/brand/flexano-192.png" width="110" alt="Flexano"></p>
<h1 align="center">Flexano</h1>
<p align="center"><b>Dein persönlicher KI-Assistent für Windows, Mac und Linux</b> – als eigenes Programm, mit Sprache, Telegram, PC-Steuerung und Gedächtnis. Auf Deutsch und Englisch.<br>
Arbeitet mit fast jedem KI-Anbieter, lernt dazu und richtet sich selbst ein.</p>
<p align="center"><b>Version 2.0.0 · Beta</b> · Windows · Mac · Linux · <a href="docs/einrichten.md">Einrichten in 10 Minuten</a> · <a href="CHANGELOG.md">Was ist neu?</a> · <a href="LICENSE">MIT-Lizenz</a></p>

> **Beta:** Flexano funktioniert und wird täglich benutzt, ist aber noch in Entwicklung. Neue Versionen kommen
> regelmäßig – Flexano meldet sie selbst und aktualisiert sich mit einem Klick, deine Daten bleiben dabei erhalten.
> Für Windows, Mac und Linux gibt es automatische Tests – für Start, Updates und Sicherheit. Fehler oder Wünsche? Gern als
> [Issue](https://github.com/fabianhxxx-alt/Flexano/issues) melden.

<details>
<summary><b>English</b></summary>

Flexano is a personal AI assistant for Windows, Mac and Linux that runs on your own computer – as its own desktop window,
with voice (wake word, phone calls), Telegram and other chat apps, PC control, calendar, memory and automatic updates.
It works with almost any AI provider (many have free tiers) and with local models. **Apps** connect Flexano to
Home Assistant and thousands of other tools via MCP (you choose per app: control, ask first, or read only), and while
**sleeping** at night it reviews your conversations and tidies its memory – every change is listed in a dream diary and can be undone. The interface and command line are
available in **German and English** and switch automatically; Flexano replies in the language you write in.

Install: **Flexano-Setup.exe** from the latest release (Windows, no admin rights, installs Python if needed), `./install.sh` (Mac/Linux) or `install.ps1` (Windows), then double-click „Flexano“. Change the language with
`flexano language en`. Your data stays on your PC in `~/.flexano`. Licence: MIT. Flexano is in **beta**.

**Security:** You decide what Flexano may do on your PC (ask first, smart, full, read-only). Secrets in the vault are never
shown to the AI and can be bound to specific websites. Without a login the dashboard only answers on this PC
(localhost/IP) and blocks requests from other websites; remote access always needs a password.
After reading web content, Flexano always asks before running programs. Details: [SECURITY.md](SECURITY.md).
</details>

![Übersicht](docs/bilder/flexano-uebersicht.png)

<table>
<tr>
<td width="50%"><img src="docs/bilder/flexano-sprechen.png" alt="Sprechen"><br><b>Sprechen & Telefonieren</b> – die Kugel hört, denkt und spricht mit dir</td>
<td width="50%"><img src="docs/bilder/flexano-dunkel.png" alt="Dunkelmodus"><br><b>Hell & Dunkel</b> – auf Wunsch automatisch nach Uhrzeit</td>
</tr>
<tr>
<td><img src="docs/bilder/flexano-befehle.png" alt="Befehle"><br><b>Befehls-Menü</b> – „/“ tippen, wie in Telegram und Discord</td>
<td><img src="docs/bilder/flexano-hilfe.png" alt="Hilfe"><br><b>Hilfe-Center</b> – jede Funktion erklärt, mit Suche</td>
</tr>
<tr>
<td><img src="docs/bilder/flexano-einrichtung.png" alt="Einrichtung"><br><b>Einrichtungs-Assistent</b> – Schritt für Schritt</td>
<td><img src="docs/bilder/flexano-handy.png" alt="Handy"><br><b>Auch auf dem Handy</b> – im WLAN oder unterwegs</td>
</tr>
</table>

## Was Flexano kann

- **Chatten, planen, erledigen:** Aufgaben in Schritten, mit Prüfer, Werkzeugen und Sub-Agenten im Team
- **Einfach sprechen:** Weckwort, Dazwischenreden, Stimmerkennung – und **telefonieren** (Flexano ruft dich an)
- **Überall erreichbar:** Telegram, Discord, Signal, Matrix, Slack, E-Mail, ntfy – mit Sprachnachrichten und Push
- **PC bedienen** (Windows, Mac, Linux): Programme, Dateien, Browser, Lautstärke, WLAN, Maus & Tastatur – mit Rechten, die du festlegst
- **Handy-App (Android):** Widgets für den Startbildschirm (fertige und selbst gebaute), komplettes Dashboard, Teilen aus WhatsApp & Co. an den Assistenten, Freigaben mit Erlauben/Ablehnen als Benachrichtigung, Updates direkt in der App – einfach per QR-Code koppeln
- **Persönlicher Assistent:** wertet Nachrichten aus (einfügen, Chat, Telegram-Weiterleitung, E-Mail-Postfach), schlägt Antworten in deinem Stil vor, trägt Termine & Aufgaben ein, plant deinen Tag und schickt morgens einen Überblick
- **Notizen & Aufträge:** Notizen mit Sichtbarkeit (immer · bei Bedarf · privat) und Notion-Abgleich, Aufträge frei hinschreiben – Flexano fasst zusammen, fragt nach und plant sie zur gewünschten Zeit
- **GitHub eingebaut:** Links in den Chat werfen, „Was liegt an?“, Issues per KI beheben (fertiger PR), Reviews, „Warum ist der Build rot?“ – mit eigener GitHub-Seite
- **Kreativ-Studio:** Bilder, Musik, Videos und 3D – mit jeder Text-KI oder Spezial-KIs (wählbar, auch einmalig); eigene Bilder, Musik und Videos schneiden, mischen, beschriften, filtern, umwandeln
- **3D-Werkstatt:** 3D-Modelle beschreiben und bauen lassen – mit jeder KI; GLB zum Drehen/AR, STL für den 3D-Drucker, OBJ; 3D-Dateien anhängen und umwandeln
- **Eigene Projekte:** Webseiten, Web-Apps, Spiele und Programme bauen lassen – Flexano testet sie selbst im Browser, bessert nach, sichert Versionen; abgeschottet, auch aufs Handy, mit einem Klick online (GitHub Pages / Netlify)
- **Heimnetz & Geräte:** alle Geräte im WLAN finden, Fire TV/Android steuern (Fernbedienung, „Mach Netflix an“ sofort per Sprache), SSH auf Raspberry Pi/NAS/Server, Wake-on-LAN und jede Web-Schnittstelle (Shelly, Tasmota, REST-APIs) – Zusatzwerkzeuge erst bei Bedarf
- **Bilder, Musik, Videos** verstehen und erstellen · Kalender & Erinnerungen · Tresor für Passwörter
- **Apps verbinden:** Home Assistant (Smart Home), Notion, Linear, Jira, Asana, Todoist, GitHub, Dateien, Git und tausende Apps aus dem offiziellen MCP-Verzeichnis –
  die KI bedient sie für dich. Pro App legst du fest: steuern, vor Änderungen fragen oder nur lesen
- **Baut sich selbst neue Funktionen:** „Bau mir eine Funktion, die …“ – Flexano schreibt sie, testet sie abgeschottet,
  bessert selbst nach und schaltet sie nach deinem OK **ohne Neustart** ein. Jede Version wird gesichert
- **Plan & Regeln:** Schreib Flexano deine Regeln (wie antworten, wann melden, was nie) und einen Arbeitsplan – auch aus
  Notion & Co. Flexano arbeitet ihn selbstständig ab und meldet sich z. B. nur, wenn es kritisch ist
- **Gründliche Recherche:** `/recherche Thema` – Flexano sucht und liest viele Quellen und schreibt einen Bericht mit
  Quellenangaben (als Datei). Websuche über DuckDuckGo & Co. oder – mit Key – Brave, Tavily, Exa, Serper, Perplexity, Firecrawl
- **Skill-Katalog:** tausende Skills aus ClawHub (OpenClaw) – Flexano übernimmt nur die Anleitung, prüft sie dreifach
  (eigene Regeln, KI, ClawHub-Scan) und schaltet sie erst mal aus
- **Vom Handy teilen:** Links, Texte, Fotos und Dateien im Teilen-Menü an Flexano schicken („fass das zusammen“)
- **Schlafen:** Nachts geht Flexano die Gespräche durch, merkt sich Wichtiges und räumt sein Gedächtnis auf. Was sich
  geändert hat, steht im **Traum-Tagebuch** – mit einem Klick rückgängig
- **Sicher gebaut:** Du legst fest, was Flexano darf. Es fragt vor riskanten Aktionen nach, Passwörter im Tresor sieht
  die KI nie und sie lassen sich an bestimmte Webseiten binden. Fremde Webseiten können das Dashboard nicht fernsteuern. Mehr in [SECURITY.md](SECURITY.md)
- **Viele KI-Anbieter:** NVIDIA, Groq, Gemini, OpenRouter, Mistral, OpenAI, Claude, lokale Modelle (Ollama) und jeder
  OpenAI-kompatible Server. Fällt einer aus, springt der nächste ein. Der **Fähigkeiten-Check** zeigt, was noch fehlt.
- **Deutsch und Englisch** – Oberfläche und Terminal wählen die Sprache automatisch, Flexano antwortet in deiner Sprache

## Installieren – Windows, Mac oder Linux

> **Neu hier?** Die [Schritt-für-Schritt-Anleitung](docs/einrichten.md) erklärt alles vom Herunterladen bis zum ersten Gespräch, auch den KI-Key und Telegram (ca. 10 Minuten).

**Windows – am einfachsten:** [**Flexano-Setup.exe**](https://github.com/fabianhxxx-alt/Flexano/releases/latest) herunterladen
(unter „Assets“) und doppelklicken. Keine Admin-Rechte nötig – fehlt Python, installiert das Setup es selbst (von python.org).
Windows warnt evtl. „Der Computer wurde durch Windows geschützt“, weil das Setup noch nicht digital signiert ist:
**Weitere Informationen → Trotzdem ausführen**. Deinstallieren: Einstellungen → Apps → Flexano (deine Daten bleiben).

**Oder per Befehl** – du brauchst **Python 3.10 oder neuer** (Windows installiert `install.ps1` es bei Bedarf selbst ·
Mac: `brew install python@3.12` · Linux: meist schon da).

**Windows** – PowerShell öffnen (Start → „PowerShell“) und eingeben:

```powershell
git clone https://github.com/fabianhxxx-alt/Flexano.git Flexano
cd Flexano
powershell -ExecutionPolicy Bypass -File install.ps1
```

**Mac** – Terminal öffnen (`⌘` + Leertaste → „Terminal“) · **Linux** – Terminal öffnen (`Strg` + `Alt` + `T`):

```bash
git clone https://github.com/fabianhxxx-alt/Flexano.git Flexano
cd Flexano
./install.sh
```

Ohne Git geht es auch: auf GitHub **Code → Download ZIP**, entpacken, im Ordner den Installer ausführen
(Windows: Rechtsklick auf `install.ps1` → **Mit PowerShell ausführen**).

Das richtet alles ein: Python-Umgebung, den Befehl `flexano` und das Symbol **„Flexano“** (Windows/Linux: Startmenü und Desktop · Mac: Programme-Ordner).
Danach startet der Einrichtungs-Assistent. Das Wichtigste dort: **einen KI-Key eintragen**, z. B. von
[Groq](https://console.groq.com/keys), [NVIDIA](https://build.nvidia.com) oder [Google Gemini](https://aistudio.google.com/apikey).
Flexano testet den Key und wählt die Modelle selbst aus.

## Starten

- **Doppelklick auf „Flexano“** – oder im Terminal: `flexano start`
- Flexano öffnet sich als **eigenes Programm-Fenster** (im Browser immer auch unter **http://localhost:8765**). Beim ersten Mal führt dich der Assistent durch die Einrichtung.

## Einrichten

Zuerst die KI, dann alles andere.

```bash
flexano setup        # Assistent: KI-Anbieter & Keys (mit Test), Modelle, Telegram, Sprechen, Rechte, Fernzugriff, Autostart
flexano setup ki     # nur einen Teil: ki · kanäle · sprechen · rechte · fernzugriff · autostart
```

Oder im Dashboard: **Einstellungen → Einrichtung**.

## Die wichtigsten Befehle

| Befehl | Was er macht |
|---|---|
| `flexano start` / `stop` / `restart` | starten (im Hintergrund), beenden, neu starten |
| `flexano app` | als eigenes Programm-Fenster öffnen (`flexano open` = im Browser) |
| `flexano status` | läuft alles? was ist eingerichtet? |
| `flexano setup` | Einrichtungs-Assistent |
| `flexano doctor` | alles prüfen und reparieren |
| `flexano check` | reichen die KI-Modelle für Telefonieren, Bilder, Sprechen …? |
| `flexano keys add groq` | API-Key eintragen (bleibt geheim) |
| `flexano models` | welches Modell für welche Aufgabe |
| `flexano channels telegram` | Telegram koppeln |
| `flexano chat` / `flexano ask "…"` | im Terminal chatten / eine Frage stellen |
| `flexano logs -f` | Protokoll live ansehen |
| `flexano autostart an` | nach der Anmeldung automatisch starten |
| `flexano language en` | Sprache der Oberfläche (auto, de, en) |
| `flexano update` / `backup` | neue Version holen / Daten sichern |

Im Chat (Dashboard, Telegram, Discord …) zeigt `/` das Befehls-Menü.

Alle Terminal-Befehle: `flexano hilfe` · Einrichten: [docs/einrichten.md](docs/einrichten.md) · Ausführlich: [docs/befehle.md](docs/befehle.md) · Alle Funktionen: [docs/anleitung.md](docs/anleitung.md)

## Updates

Flexano schaut täglich auf GitHub nach neuen Versionen. Einspielen mit einem Klick (Einstellungen → Updates) oder:

```bash
flexano update          # nachsehen, sichern, aktualisieren – deine Daten bleiben
flexano update zurück   # letztes Update rückgängig machen
```

Funktioniert mit `git clone` und mit heruntergeladenen ZIP-/TAR-Dateien. Was neu ist: [CHANGELOG.md](CHANGELOG.md)

## Ordner

```
Flexano/            Programm (dieses Repository)
  flexano/          Python-Code, Dashboard (web/), mitgelieferte Skills
  docs/              Anleitung, Befehle, Bilder
  tools/             Entwickler-Werkzeug (Erweiterungen bauen)
  tests/             automatische Tests (Sicherheit)
  install.sh         Installation
~/.flexano/         deine Daten: Einstellungen, Keys, Chats, Gedächtnis, Skills – bleiben bei Updates erhalten
```

## Datenschutz

Deine Daten bleiben auf deinem PC (`~/.flexano`, nur für dich lesbar). An KI-Anbieter geht nur, was für eine Antwort
nötig ist. Spracherkennung, Stimmerkennung und Modelle können auch komplett lokal laufen.

## Sicherheit

Flexano kann auf deinem PC Programme starten und Dateien ändern. Deshalb ist Sicherheit eingebaut, nicht angeklebt:

- **Du legst die Rechte fest:** „Nachfragen“, „Klug“, „Voll“ oder „Nur lesen“, dazu freigegebene Ordner
- **Fremde Inhalte sind nur Daten:** Text aus Webseiten und E-Mails wird markiert. Hat Flexano gerade so etwas gelesen,
  fragt es vor Programmen und Python-Code immer nach – auch im Modus „Voll“
- **Tresor:** Passwörter und Keys sieht die KI nie, nur einen Platzhalter. Jede Benutzung wird mit Ziel nachgefragt, und
  Einträge lassen sich an Webseiten binden („nur für meinebank.de“)
- **Dashboard:** am eigenen PC ohne Login, aber nur unter `localhost`/IP-Adresse; Anfragen fremder Webseiten werden
  blockiert. Im WLAN oder unterwegs nur mit Passwort, jedes Gerät mit eigener Anmeldung
- **E-Mail-Befehle** nur von bestätigten Absendern (DKIM/DMARC), Telegram & Co. nur von freigegebenen Personen

Sicherheitslücke gefunden? Bitte privat melden – wie, steht in [SECURITY.md](SECURITY.md).

## Mitmachen

Ideen, Fehler und Verbesserungen sind willkommen – als [Issue](https://github.com/fabianhxxx-alt/Flexano/issues)
oder Pull-Request. Wie das geht und welche Regeln gelten: [CONTRIBUTING.md](CONTRIBUTING.md). Kurz:

```bash
python -m pip install pytest ruff
ruff check flexano tests tools   # Code-Prüfung
python -m pytest tests -q        # Tests (nutzen einen leeren Test-Datenordner)
python tools/ci_smoke.py         # startet Flexano einmal komplett und prüft Dashboard, API und Befehle
python tools/i18n_check.py       # fehlen englische Übersetzungen?
```

## Kosten

Flexano selbst ist kostenlos, auch alle mitgelieferten Bestandteile. Kosten entstehen nur, wenn **du** einen
kostenpflichtigen KI-Anbieter einträgst (z. B. OpenAI, Anthropic). Kostenlos geht es mit lokalen Modellen (Ollama)
oder den Gratis-Kontingenten mancher Anbieter. Ein Budget-Limit lässt sich einstellen.

## Lizenz und Haftung

[MIT](LICENSE) – frei nutzbar und veränderbar, auch für eigene und kommerzielle Projekte. Fremde Bestandteile und
ihre Lizenzen: [THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md)

Flexano wird **ohne Gewähr** bereitgestellt (siehe LICENSE). Es ist eine Beta und kann auf deinem PC Programme
starten, Dateien ändern und in deinem Namen handeln, soweit du es erlaubst. Du entscheidest über die Rechte und bist
für das verantwortlich, was du Flexano tun lässt. Prüfe wichtige Ergebnisse, gerade bei Geld, Gesundheit und Recht.
Für die Nutzung externer KI-Anbieter gelten deren eigene Bedingungen und Preise. Flexano steht in keiner Verbindung
zu diesen Anbietern.
