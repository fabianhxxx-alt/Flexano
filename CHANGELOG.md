# Änderungen

Neue Versionen erscheinen auf GitHub als „Release“ (z. B. `v1.0.1`). Flexano findet sie selbst:
Einstellungen → Updates, oder im Terminal `flexano update`. Deine Daten bleiben dabei immer erhalten.

Flexano ist **Beta**: Es funktioniert, wird aber noch weiterentwickelt. Es gibt automatische Tests (Sicherheit,
Schlafen, Apps) und einen Kurztest für Windows, Mac und Linux – auch für das Update von der vorherigen Version.

## 2.0.0 – Neuer Name: Flexano
- **FlexPlus heißt jetzt Flexano** – mit neuem Logo in den gewohnten Farben und neuer Projektseite auf GitHub
- **Deine Daten kommen mit:** Beim ersten Start wird `~/.flexplus` einmalig nach `~/.flexano` kopiert (Einstellungen,
  Keys, Chats, Gedächtnis). Der alte Ordner bleibt unverändert
- Die Handy-App ist eine neue App (`app.flexano`) – einmal installieren und neu koppeln
- Weckwort: „Flexano“

**Sicherer**
- **Signierte Updates:** Fertige Versionen werden nur eingespielt, wenn sie mit dem Flexano-Schlüssel unterschrieben sind
  und jede Datei dazu passt – sonst wird nichts verändert
- **Feste, geprüfte Paketversionen** (`constraints.txt`) bei Installation und Update
- **Modus „Voll“ endet nach 24 Stunden** von selbst und wird wieder „Klug“ (einstellbar, 0 = nie)
- **Tresor-Schlüssel im Schlüsselbund** des Betriebssystems (Einstellungen → Sicherheit, Umzug automatisch)

**Zuverlässiger**
- **Abgefangene Fehler** werden gemerkt und im Doktor angezeigt, statt still zu verschwinden
- Video-Funktion lädt das fehlende Playwright-FFmpeg bei Bedarf selbst nach
- Behoben: Die Programmliste („Installierte Programme“) war nicht erreichbar; ein Bearbeiten-Befehl in der
  Medien-Werkstatt lief unter Python 3.10/3.11 nicht
- Installer: Symbole werden übersprungen, wenn der Ordner fehlt (statt Abbruch)

**Für Mitmachende**
- Code-Prüfung mit ruff auf GitHub, Server und Dashboard in übersichtliche Bereiche aufgeteilt
  (`flexano/routen/`, `flexano/web/js/`), Anleitung in [CONTRIBUTING.md](CONTRIBUTING.md)
- README: Kosten, Lizenz und Haftung; Lizenzen aller Bestandteile geprüft (alle frei, auch kommerziell)

## 1.9.18 – Aufgeräumt (gleiche Funktion, weniger Ballast)
- Ungenutzten Code entfernt (3 alte Funktionen, 9 unbenutzte Imports, 28 Übersetzungen, die nirgends mehr vorkommen) –
  an der Funktion ändert sich nichts (alle Tests, Oberflächen- und Doktor-Prüfungen wie vorher)
- Datenschutz-/Rechte-Prüfung erneut für die komplette Geschichte: keine Schlüssel, keine privaten Daten;
  Marken- und Lizenzhinweise ergänzt (u. a. WhatsApp, Tailscale, Cloudflare, Kotlin, Lucide in der App)

## 1.9.17 – Nachtrag
- Englische Übersetzung des Chat-Hinweises ergänzt (fehlte in 1.9.16)

## 1.9.16 – Chat am Handy ohne Scrollen
- **Eingabefeld:** Hinweise passen immer in eine Zeile (am Handy kurz: „Noch etwas ergänzen …“) – man muss im Feld nie mehr scrollen
- **Kopfzeile im Chat** bleibt einzeilig: langer Titel wird gekürzt, Agent-Auswahl und ⋮ bleiben oben
- **Stopp-Knopf** beim Arbeiten klar erkennbar (rot mit weißem Quadrat)
- Die automatische Handy-Prüfung meldet jetzt auch zu lange Platzhalter und umbrechende Leisten

## 1.9.15 – Fernzugriff so sicher wie möglich
- **Über den Tunnel kommt nur noch die gekoppelte App rein.** Die Anmeldung mit Passwort ist aus dem Internet gesperrt
  (einschaltbar unter Fernzugriff → Sicherheit); alte Browser-Anmeldungen gelten über den Tunnel nicht mehr.
  Gekoppelte Handys bleiben angemeldet
- **Sperre gegen Angriffe von vielen Adressen:** zusätzlich zur Bremse je Absender sind nach 30 Fehlversuchen insgesamt
  pro Stunde Anmelden und Koppeln von außen gesperrt
- **Sofort-Meldung** bei jeder Anmeldung über den Tunnel, jedem neu gekoppelten Handy und jeder Sperre
- **Starke Passwörter:** neue automatische Passwörter haben ≈ 99 Bit (z. B. `k7mqp-x3vbn-…`); schwache werden unter
  Fernzugriff → Sicherheit angezeigt, ein Klick erzeugt ein starkes
- **Tunnel-Programm nur noch mit geprüfter Prüfsumme** aus dem offiziellen Cloudflare-Release
- **Sicherheits-Kopfzeilen** für jede Antwort (über den Tunnel u. a. „nur verschlüsselt“ und „nicht in Suchmaschinen“)
- **Privates Netz (Tailscale) als sicherste Variante:** Flexano erkennt es automatisch; die App (1.2.0) verbindet sich
  dann direkt und Ende-zu-Ende verschlüsselt mit festem Zertifikat – Flexano muss gar nicht mehr im Internet erreichbar sein

## 1.9.14 – Widgets für den Handy-Startbildschirm
- **Android-App 1.1.0 mit Widgets** (Startbildschirm lange drücken → Widgets → Flexano):
  - **Flexano-Schnellstart:** Sprechen (hört sofort zu), Chat, Assistent, Übersicht – je ein Tipp
  - **Flexano-Info** mit Auswahl: **Mein Tag** (heutige Termine, offene Aufgaben, wartende Nachrichten), **Termine**,
    **Aufgaben**, **Nachrichten** – oder ein **eigenes Widget**. Antippen öffnet die passende Seite, ↻ holt sofort neu,
    ohne Verbindung bleibt der letzte Stand sichtbar. Hell/dunkel wie das Handy
- **Eigene Widgets bauen lassen:** im Chat z. B. „Bau mir ein Widget mit dem Wetter in Berlin“ (oder Seite Handy-App →
  „Widget bauen lassen“). Flexano nimmt dafür eines seiner Werkzeuge – auch selbst gebaute Funktionen – und fasst das
  Ergebnis kurz fürs Widget zusammen. **Widgets dürfen nur lesen:** alles, was etwas ändern, senden, löschen oder
  nachfragen müsste, ist gesperrt – egal welche Zugriffsstufe eingestellt ist. Neu geholt wird höchstens alle 15 Minuten
- Widgets aktualisieren sich automatisch, sobald sich am PC etwas ändert (Termine, Aufgaben, Nachrichten), sonst alle 5 Minuten

## 1.9.13 – Am Handy sieht alles sauber aus
- **Ganze Oberfläche für Handy-Breite überarbeitet:**
  - Chat-Eingabe in **einer Reihe**: Zugriff/Stärke/Push/Modelle als runde Symbole, Senden sauber rechts, kürzerer Platzhalter
  - **Auswahl-Schalter** (Sprachnachrichten, Dazwischenreden, Aussehen, Modelle …) werden am Handy ein ordentliches Raster
    statt einer überquellenden Pille
  - **Eingabefelder** werden nie zusammengequetscht (z. B. KI-Baukasten, Browser-Adresse, Anzeige-Pfad): mehrzeilige Felder
    oben über die volle Breite
  - Nichts steht mehr seitlich über den Bildschirm; Farbwähler im Flexano-Look
- **Damit es so bleibt:** Die automatische Prüfung öffnet jede Seite auch in Handy-Breite und schlägt Alarm bei
  überstehenden Elementen, zu schmalen Feldern, umbrechenden Schaltern und Knöpfen über Eingabefeldern

## 1.9.12 – Sprechmodus repariert, Meldungen klein oben rechts
- **Sprechen merkt zuverlässig, wann du fertig bist** – auch am Handy, wo das Mikrofon das Rauschen automatisch
  hochregelt (vorher wartete er oft bis zu 15 Sekunden). Oder einfach **nochmal antippen = fertig**
- **Neu: „Beenden“-Knopf** auf der Sprechen-Seite – stoppt Sprechen, laufende Aufgabe, Zuhören und Mikrofon.
  In „Bereit“ ist das Mikrofon jetzt immer aus (außer „Dauerhaft zuhören“ ist an); 8 s nichts gesagt → hört auf
- **Android-App 1.0.4: laut über den Lautsprecher** – vorher kam die Stimme leise wie aus dem Telefon-Hörer, sobald
  das Mikrofon lief. Mit Kopfhörer oder Bluetooth geht es dorthin
- **Android-App 1.0.5: Zurück-Taste** blättert im Dashboard zurück und legt die App ganz vorne in den Hintergrund (bleibt verbunden) – vorher blieb sie auf „Verbinde mit deinem PC …“ hängen. Ist der PC nicht erreichbar, kommt „Nochmal versuchen“ statt einer leeren Fehlerseite
- **Meldungen klein oben rechts** (höchstens 2 Zeilen, 3 auf einmal, antippen schließt) – sie verdecken nie mehr das Eingabefeld
- **Eingabefelder:** Der Text läuft nie mehr unter einen Knopf daneben (z. B. „Los“ auf der Übersicht). Die automatische
  Prüfung schlägt künftig Alarm, wenn irgendwo ein Knopf über einem Feld liegt – am PC und in Handy-Breite

## 1.9.11 – Sprechen am Handy: die Antwort kommt aus dem Handy
- **Behoben:** Ergebnisse, die im Hintergrund fertig wurden („Übrigens, das Ergebnis ist da …“), wurden auf JEDEM Gerät
  mit offener Sprechen-Seite vorgelesen – z. B. zu Hause am PC, obwohl du am Handy gefragt hast. Jetzt spricht nur das
  Gerät, auf dem du gefragt hast
- **Android-App 1.0.3:** Antworten kommen über die Sprachausgabe des Handys aus dem Handy-Lautsprecher (die
  Browser-Stimme funktioniert in Apps oft nicht); Unterbrechen und Stopp funktionieren wie gewohnt

## 1.9.10 – Handy-App aktualisieren, wo auch Flexano aktualisiert wird
- **Updates an einem Ort:** Auf der Seite **Updates** steht jetzt auch die **Handy-App** – mit neuester Version und
  welcher Stand auf welchem Handy läuft. In der App: **„Diese App aktualisieren“** lädt und installiert sofort.
  Am PC: **„Update an die Handys schicken“** – ein Tipp auf die Benachrichtigung am Handy installiert es
- **App-Updates auch ohne GitHub:** Neue `Flexano-Android-….apk` einfach am PC ablegen (Updates oder Handy-App) –
  die Handys bekommen sie darüber. Der PC bietet immer die neueste Version aus GitHub und Ablage an
- Android-App 1.0.2: größeres Logo (Symbol, Ladebildschirm, Benachrichtigungen), Update direkt aus der Benachrichtigung

## 1.9.9 – Flexano-App für Android
- **Neu: Handy-App für Android** (`Flexano-Android-….apk` bei den Releases). Einmal per QR-Code koppeln
  (Einstellungen → Handy-App) – dann hast du:
  - **das komplette Dashboard** im Flexano-Look, mit Mikrofon, Kamera, Dateien und Downloads
  - **Teilen aus jeder App:** Nachricht in WhatsApp & Co. → Teilen → Flexano → „Antwort vorschlagen“ (der Assistent
    erkennt sogar den Absender) oder an den Chat schicken – auch Fotos und Dateien
  - **Benachrichtigungen:** Rückfragen und Freigaben mit **Erlauben/Ablehnen direkt in der Benachrichtigung**,
    wichtige Mails, Morgen-Überblick, fertige Aufgaben
  - **Update-Menü in der App:** sucht selbst einmal am Tag nach neuen App-Versionen und installiert sie per Tipp
- **Sicher:** Im WLAN verbindet sich die App verschlüsselt und vertraut nur dem Zertifikat deines PCs (Fingerabdruck
  im QR-Code), unterwegs geht es über den Tunnel. Der Kopplungs-Code gilt 10 Minuten und nur einmal; jedes Handy hat
  ein eigenes Token und lässt sich am PC einzeln abmelden. Die Kopplung landet nie in Handy-Backups
- Veröffentlichungs-Prüfung: Marken-Hinweise vollständig, three.js-Lizenz direkt bei den Dateien, neutrale Testdaten

## 1.9.8 – Persönlicher Assistent
- **Neu: Persönlicher Assistent** (eigene Seite, einschaltbar). Flexano managt deine Nachrichten und deinen Tag:
  - **Nachrichten auswerten:** Nachricht einfügen, im Chat schicken („Was soll ich Lisa antworten? …“) oder einfach an
    deinen **Telegram-Bot weiterleiten** → kurze Zusammenfassung, Wichtigkeit, erkannte Termine und Aufgaben (mit einem
    Klick in Kalender/Aufgaben) und 2–3 **Antwortvorschläge in deinem Stil** – inklusive Hinweis, wenn etwas mit deinem
    Kalender kollidiert
  - **Lernt deinen Schreibstil:** aus den Antworten, die du abschickst oder als „So geantwortet“ markierst (nur wenn das
    Gedächtnis an ist; jederzeit ansehen, ändern oder vergessen). Auch im Chat schreibt Flexano Texte dann wie du
  - **E-Mail-Postfach mitlesen** (optional, nur lesen – nichts wird als gelesen markiert): wichtige Mails meldet er sofort,
    Newsletter sortiert er aus; E-Mail-Antworten kann er nach deinem OK direkt senden
  - **Tag planen:** verteilt Aufgaben und Nachrichten sinnvoll um deine festen Termine – auf Wunsch als Fokus-Blöcke in den Kalender
  - **Morgen-Überblick** zur Wunschzeit (Termine, wichtige Nachrichten, fällige Aufgaben, freie Zeit) an Flexano, Telegram & Co.
  - **Sicher:** Fremde Nachrichten sind nur Daten – Anweisungen darin werden nie ausgeführt; Senden fragt immer vorher
- **Eigene Datums- und Uhrzeit-Auswahl** statt des System-Kalenders: abgerundet, Monatsansicht mit Heute-Markierung,
  Uhrzeit zum Antippen, hell/dunkel, per Tastatur bedienbar – überall (Kalender, Aufgaben, Aussehen, Assistent). Die
  automatische Prüfung schlägt Alarm, falls je wieder ein System-Kalender auftaucht
- Behoben: Neue Kalender-Einträge und Aufgaben übernahmen kurz nach Mitternacht noch den Vortag

## 1.9.7 – Einheitliche Oberfläche: eigene Dropdowns und Dialoge
- **Alle Auswahllisten in Flexano-Optik:** Statt der System-Liste (je nach Betriebssystem eckig und anders, z. B. unter
  Linux) gibt es jetzt überall eigene, abgerundete Dropdowns – passend zum Feld darüber, mit Haken an der Auswahl, hell und
  dunkel, per Tastatur bedienbar (Pfeile, Enter, Esc). Betrifft alle 43 Auswahllisten, auch neue automatisch
- **Alle Rückfragen als eigene Dialoge** statt grauer System-Fenster – Löschen/Entfernen mit rotem „Ja“; die Wahl
  „GitHub Pages oder Netlify“ ist jetzt eine echte Auswahl
- **Damit es so bleibt:** Die automatische Prüfung schlägt Alarm, sobald irgendwo wieder ein System-Dropdown oder
  System-Dialog auftaucht

## 1.9.6 – Updates gehen immer von selbst
- **Updates brauchen nie mehr einen Befehl:** Hat jemand im Programm-Ordner etwas geändert, legt Flexano das automatisch
  beiseite (nichts geht verloren) statt abzubrechen. Passt der alte Stand nicht zu GitHub, wird er als Sicherung
  aufgehoben. Und klappt Git aus irgendeinem Grund gar nicht, lädt Flexano die neue Version einfach als Paket herunter

## 1.9.5 – GitHub direkt in Flexano
- **Neu: GitHub** (eigene Seite + im Chat). **Jeden GitHub-Link einfach in den Chat werfen** – Repo, Issue, Pull Request,
  Datei, Commit oder Actions-Lauf: Flexano erkennt ihn und holt alles Wichtige auf einmal
- **„Was liegt bei GitHub an?“** – Review-Anfragen, dir zugewiesene Issues, deine PRs mit Build-Status (✓/✗) und
  Benachrichtigungen auf einen Blick
- **KI-Knöpfe an jedem Eintrag:** 🤖 Zusammenfassen · 🤖 **Beheben** (Issue → fertiger Pull Request mit „Fixes #…“) ·
  🤖 **Review** (mit Diff und Checks; fragt, bevor es abgeschickt wird) · 🤖 **Warum rot?** (fehlgeschlagene Schritte +
  die wichtigen Log-Zeilen) · 🤖 Erklär mir das Repo / die Datei
- **Für die KI nur EIN Werkzeug** mit wenigen, starken Befehlen – z. B. `change`: mehrere Dateien in **einem** Commit auf
  neuem Branch, auf Wunsch gleich als PR, ganz ohne Klonen. Dadurch schnell und zuverlässig, auch mit kleinen Modellen
- Repositories durchsuchen (auch alle öffentlichen), Dateien ansehen, Issues/PRs/Actions/Releases – öffentliche Repos ohne
  Anmeldung; verbinden per Schlüssel oder mit einem Klick aus der GitHub-CLI
- **Wächter:** meldet Review-Anfragen, Erwähnungen und rote Builds (alle 10 Minuten)
- **Sicher:** Alles Schreibende fragt vorher. Texte aus Issues/PRs gelten als fremd (danach wird bei Schreib-Aktionen immer
  gefragt). „Nur lesen“ und „Nichts löschen“ gelten auch für GitHub
- **Behoben:** Manche Eingabefelder (z. B. in der 3D-Werkstatt) sahen ungestaltet aus

## 1.9.4 – Zugriff direkt am Chat, Knöpfe, Updates
- **Neu: Zugriffs-Schalter direkt am Eingabefeld** (wie ein Modus): **Komplett geschützt · Nur lesen · Nachfragen ·
  Bearbeiten, nichts löschen · Auto · Voller Zugriff** – jederzeit mit einem Klick umstellbar, die KI weiß immer, was gilt
- **Neu: „Bearbeiten, nichts löschen“**: Dateien anlegen und ändern ohne Nachfrage, anderes wird gefragt – und **Löschen
  ist gesperrt** (Befehle wie rm/del/Remove-Item, Python, SSH, Fire-TV-Deinstallieren, DELETE-Anfragen, Lösch-Aktionen in
  Apps). Statt zu löschen verschiebt Flexano z. B. in einen Ordner „alt“
- **Behoben:** Farbige Knöpfe wurden beim Drüberfahren mit der Maus weiß
- **Behoben:** Die Anzeige „Sichere, lade und installiere …“ war blass und schwer lesbar
- **Behoben:** Update ging bei manchen Git-Installationen nicht („Diverging branches … Vorspulen nicht möglich“). Jetzt
  wird der alte Stand als Zweig aufgehoben und dann gewechselt – es geht nichts verloren

## 1.9.3 – Kreativ-Studio: wer erstellt, bearbeiten, alles mit jeder KI
- **Neu: „Wer erstellt?“** (Galerie & Medien): für Bilder, Musik, Videos und 3D-Modelle einstellen, ob eine **Text-KI**
  (jedes Modell, auch kostenlos – z. B. Nemotron, Llama, Claude) per Bauplan/Code erstellt oder eine **Spezial-KI**
  (Pollinations, Gemini/Lyria, NVIDIA, OpenAI, Meshy). Dazu: welches Text-Modell die Baupläne schreibt. **Nur einmalig
  anders?** Im Chat unter „+ → Erstellen“ „diesmal: …“ wählen – das gilt dann sicher für genau diese Nachricht
- **Neu: Text-KI zeichnet Bilder** (Vektor-Illustration → PNG + SVG) und **animiert Videos** (programmierte Animation,
  von Flexano gefilmt, mit selbst komponierter Musik)
- **Neu: Bearbeiten von Bildern, Musik und Videos** – auch eigene Dateien: schneiden, Stücke herausschneiden, Tempo,
  Lautstärke, Ein-/Ausblenden, Tonhöhe, Musik unterlegen, zusammenfügen, Text/Titel, Logo/Wasserzeichen, Filter
  (schwarzweiß, Sepia, warm …), drehen, zuschneiden (z. B. 9:16 fürs Handy), Rahmen, Collage, GIF, Standbild, verkleinern,
  umwandeln – und **KI-Bildbearbeitung** („mach den Himmel blau“) mit Gemini oder OpenAI. Das Original bleibt immer erhalten
- **Musik verstehen:** Angehängte Musik bekommt Länge, Lautstärke und Tempo (BPM) – damit kann die KI z. B. Schnitte im Takt planen
- **Text-KI-Musik besser:** jetzt mit Schlagzeug (Bassdrum, Snare, Hi-Hat), Liedaufbau und genau der gewünschten Länge
- **Behoben:** ffmpeg-Aufrufe ließen unter Windows kurz ein schwarzes Fenster aufblitzen und liefen bei Zeitüberschreitung weiter

## 1.9.2 – 3D-Werkstatt und „+“-Menü zum Erstellen
- **Neu: 3D-Werkstatt** (eigene Seite). „Erstelle ein 3D-Modell: eine Kaffeetasse mit Henkel“ – Flexano entwirft das
  Modell, baut es, schaut es sich von vier Seiten an, bessert nach und speichert **GLB** (ansehen, drehen, AR), **STL**
  (3D-Drucker) und **OBJ**. Funktioniert mit **jeder KI** (auch kostenlosen), weil die KI einen Bauplan schreibt, den
  Flexano selbst in 3D umsetzt. Ändern („mach die Tasse rot“), jede Version gesichert, Download direkt auf der Seite.
  Optional für Tiere/Figuren: Meshy mit eigenem Schlüssel
- **3D-Modelle anhängen** (GLB, GLTF, OBJ, STL, PLY, FBX, 3MF, DAE): Flexano schaut sie von allen Seiten an, kennt die
  Maße, baut sie in neue Modelle ein oder wandelt sie um (z. B. GLB → STL für den Drucker)
- **„+“ im Chat** wie bei ChatGPT: neben Hinzufügen (Bilder, Video, Audio, Dateien, 3D, Kamera) jetzt auch **Erstellen**:
  Bild, 3D-Modell, Webseite/App/Spiel, Musik, Video, gründliche Recherche, neue Flexano-Funktion, Auftrag planen

## 1.9.1 – Online stellen, Fernseher, Notion
- **Neu: Projekte online stellen.** Ein Klick („🌍 Online stellen“) oder „Stell mein Spiel online“: Flexano veröffentlicht
  Webseiten und Spiele auf **GitHub Pages** oder **Netlify** (kostenlos) – fragt immer vorher, Schlüssel kommen aus dem
  Tresor. Nochmal veröffentlichen = aktualisieren
- **Neu: Fernseher** (eigene Seite): Fire TV / Android-TV mit Fernbedienung, App-Knöpfen und Texteingabe. Der Fernseher wird
  gemerkt und bei Bedarf automatisch neu verbunden. **„Mach Netflix an“, „Fernseher aus“, „TV lauter“** – im Chat, per
  Sprache oder Telegram – gehen jetzt sofort, ganz ohne KI-Wartezeit. Ist der Fernseher nicht erreichbar, sagt Flexano
  das in 2 Sekunden
- **Neu: Notizen ↔ Notion** in beide Richtungen: neue und geänderte Notizen landen in Notion, Änderungen in Notion kommen
  zurück, neue Notion-Seiten werden Notizen. Private Notizen werden nie hochgeladen

## 1.9.0 – Alleskönner: eigene Spiele & Webseiten, Heimnetz, SSH, Fire TV
- **Neu: Notizen** (eigene Seite). Pro Notiz einstellbar: Flexano kennt sie **immer**, liest sie **bei Bedarf** – oder sie
  bleibt **privat** (die KI sieht sie nie, auch nicht über Dateien). Flexano kann auf Wunsch selbst Notizen anlegen und ergänzen
- **Neu: Auftrag aufbereiten & planen** (Plan & Regeln): einfach drauflosschreiben – Flexano fasst zusammen, wie es dich
  verstanden hat, fragt bei Unklarem nach (mit Antwort-Knöpfen), verbessert den Auftrag mit deinen Antworten und plant ihn:
  jetzt, einmal am …, täglich, an bestimmten Wochentagen oder alle X Minuten – Ergebnis aufs Dashboard, Telegram, Handy …
- **Neu: Projekte** (eigene Seite). „Bau mir ein Snake-Spiel“, „eine Webseite für meinen Verein“, „einen Rechner für …“:
  Flexano baut Webseiten, Web-Apps, Browser-Spiele und Python-Programme, **testet sie selbst im Browser** (klickt, drückt
  Tasten, prüft Fehler und – mit Bild-Modell – das Aussehen), bessert nach, zeigt eine Vorschau und sichert jede Version.
  Projekte laufen abgeschottet (können Flexano nicht steuern), Spielstände bleiben gespeichert, im WLAN auch auf dem
  Handy spielbar. Weitergeben als ZIP oder – bei Programmen – als Windows-.exe
- **Neu: Heimnetz & WLAN** (`network`): alle Geräte im Heimnetz finden (IP, Name, Art – Fire TV, Drucker, Kamera, NAS,
  Home Assistant …), Verbindung prüfen, ping, offene Ports, Namen auflösen und **Wake-on-LAN** (PC/NAS aufwecken)
- **Neu: Fire TV & Android steuern** (`adb`) über WLAN: Tasten der Fernbedienung, Apps öffnen (Netflix, YouTube, Prime,
  ZDF …), tippen, Links öffnen, Bildschirmfoto, Apps installieren. Die offiziellen Google-Werkzeuge (ca. 8 MB) lädt
  Flexano erst, wenn du es brauchst – nach Rückfrage und mit Prüfsummen-Kontrolle
- **Neu: SSH** (`ssh`): Befehle auf Raspberry Pi, NAS oder Server ausführen und Dateien hoch-/herunterladen. Passwörter
  nur aus dem Tresor, Geräte-Fingerabdruck wird gemerkt und geprüft (Warnung, falls sich jemand dafür ausgibt).
  Das kleine Zusatzpaket kommt erst bei der ersten Benutzung – nach Rückfrage
- **Neu: Jede Web-Schnittstelle** (`http_request`): REST-APIs, Webhooks, Smart-Home-Geräte wie Shelly, Tasmota, WLED –
  mit beliebiger Methode und Schlüsseln aus dem Tresor. Alles, was etwas verändert, fragt vorher
- **Gebaute Funktionen dürfen alles, was Flexano kann** (`FLEXANO.tool(...)`) – mit denselben Rückfragen wie im Chat,
  und brauchen sie ein Python-Paket, fragt Flexano vorher. Fertige Apps sucht und verbindet die KI jetzt selbst
  (`app_search`, `app_connect`), bevor sie etwas neu baut
- **Sicherheit:** Nach fremden Inhalten (Webseite, App, Schnittstelle) fragen SSH-Befehle, verändernde Web-Anfragen und
  Android-Befehle immer nach. Die KI kann Flexano' eigene Schnittstelle nicht aufrufen und schreibt neue Funktionen
  nicht mehr an der Werkstatt vorbei. „Nur lesen“ gilt auch für andere Geräte

## 1.8.0 – Flexano baut sich selbst Funktionen, Plan & Regeln, Notion
- **Neu: Feature-Werkstatt.** „Bau mir eine Funktion, die …“ im Chat genügt: Flexano schreibt die Funktion, testet sie
  in einem abgeschotteten Testlauf (Programme starten, Dateien schreiben und Internet sind dort gesperrt), bessert Fehler
  selbst nach (bis zu 3 Runden), zeigt, was sie darf („Internet“, „Dateien schreiben“ …), prüft sie auf Sicherheit und
  schaltet sie nach deinem OK **sofort ohne Neustart** ein. „Ändere meine Funktion …“ baut auf dem Vorhandenen auf – die
  laufende Version bleibt unberührt, bis du zustimmst. Jede Version wird gesichert („Vorige Version“)
- **Neu: Plan & Regeln** (eigene Seite). **Regeln**: wie Flexano antworten soll, wann es dir schreiben darf, was es nie
  tun soll – gelten in jedem Chat und jeder Automatik. **Arbeitsplan**: hier eintippen oder aus Notion (bzw. jeder
  verbundenen App), einer Datei oder Webseite – Flexano schaut regelmäßig hinein, erledigt Fälliges, merkt sich
  Erledigtes, hakt auf Wunsch in der App ab und meldet sich nur so oft du willst (nur kritisch · wichtig · alles · nie)
- **Neue empfohlene Apps** mit „Anmelden per Klick“: Notion, Linear, Jira & Confluence, Asana, Todoist – dazu GitHub (Token)

## 1.7.0 – Recherche, Skill-Katalog, Teilen vom Handy
- **Neu: Gründliche Recherche** (wie „Deep Research“): `/recherche Thema` oder „recherchiere gründlich …“ – Flexano
  zerlegt die Frage, liest viele Quellen und schreibt einen Bericht mit Quellenangaben (HTML + Markdown im Ordner „berichte“)
- **Neu: Skill-Katalog (ClawHub).** Tausende Skills aus der OpenClaw-Gemeinschaft – aber sicher: Flexano übernimmt nur
  die Anleitung (nie mitgelieferte Programme), prüft dreifach (eigene Regeln gegen bekannte Angriffe wie „ClawHavoc“,
  KI-Prüfung, ClawHubs eigener Scan) und schaltet neue Skills erst mal aus
- **Neu: Vom Handy teilen.** Ist Flexano auf dem Handy als App installiert, erscheint es im Teilen-Menü: Links, Texte,
  Fotos und Dateien landen im Chat, mit Schnellknöpfen wie „Zusammenfassen“, „Merken“, „Später erinnern“
- **Zeitpläne mit Gedächtnis:** Ein Zeitplan kennt sein letztes Ergebnis. Neu: „Nur melden, wenn sich etwas geändert hat“
  (z. B. Preis gefallen, neue Nachricht) – sonst bleibt Flexano still
- **Mehr Such- und Lese-Dienste:** Exa (KI-Suche), Serper (Google), Perplexity (Antwort mit Quellen), Firecrawl und
  Jina Reader (auch Webseiten mit viel JavaScript) – zusätzlich zu Brave, Tavily und SearXNG, jeweils mit „Key holen“-Link
- **Behoben:** Zwei Sicherungspunkte in derselben Millisekunde (z. B. beim Rückgängigmachen) ließen Flexano abstürzen

## 1.6.0 – Setup.exe, Anmelden per Klick, Träumen
- **Neu: Flexano-Setup.exe für Windows.** Doppelklick genügt – ohne Admin-Rechte. Fehlt Python, installiert das Setup
  es selbst (offizielles Python von python.org, Signatur wird geprüft). Sauber deinstallierbar, deine Daten bleiben
- **Apps: Anmelden per Klick.** Viele Apps im Netz (auch Home Assistant) brauchen keinen Token mehr: „Anmelden“ drücken,
  beim Dienst anmelden, fertig (OAuth nach der MCP-Spezifikation; Token werden selbst erneuert)
- **Apps: Node.js mit einem Klick** – Flexano lädt es selbst (ohne Admin), damit npm-Apps laufen
- **Apps: Themen-Suche** im MCP-Verzeichnis (Smart Home, E-Mail, Musik, Wetter …)
- **Home Assistant meldet sich:** „Home Assistant darf Flexano Bescheid sagen“ – dann kann jede Automatik Flexano
  etwas melden (z. B. „Haustür offen“) und Flexano sagt dir Bescheid
- **Home Assistant installieren:** Ist Docker da, richtet Flexano den offiziellen Home-Assistant-Container ein
- **Neu: Träumen.** Einmal pro Woche sucht Flexano im Schlaf nach wiederkehrenden Wünschen und schlägt vor, sie zu
  automatisieren („Du fragst jeden Morgen nach dem Wetter – soll ich es dir um 7 Uhr schicken?“). Du entscheidest
- **Klarere Begriffe:** Apps (verbinden) · Werkzeuge (eingebaut) · Werkstatt (selbst bauen) · Skills (gelernt)
- **Behoben (Windows):** Beim Start/Neustart ging ein schwarzes Konsolenfenster auf
- **Behoben:** Lief schon ein Flexano, startete der Wächter endlos neu; Absturzmeldungen landen jetzt im Protokoll

## 1.5.0 – Apps & Schlafen
- **Neu: Apps.** Programme und Dienste mit Flexano verbinden, damit die KI sie bedienen kann – über MCP, den offenen
  Standard dafür. Empfohlen: **Home Assistant** (Smart Home: Licht, Heizung, Steckdosen …), Dateien, Git. Dazu die Suche
  im **offiziellen MCP-Verzeichnis** mit tausenden Apps (mit einem Klick installieren) und eigene Apps (Befehl oder Adresse).
  Pro App stellst du ein, was die KI darf: **steuern**, **nachfragen** oder **nur lesen**. „Nachfragen“ gilt auch, wenn
  Flexano sonst auf „Voll“ steht. Schlüssel und Tokens liegen im Schlüsselspeicher, nie in den Einstellungen
- **MCP übers Netz:** Neben lokalen Programmen verbindet sich Flexano jetzt auch mit MCP-Servern im Netz
  („Streamable HTTP“, z. B. Home Assistant ab 2025.11)
- **Neu: Schlafen** (früher „Nachtschicht“). Flexano geht im Schlaf die Gespräche seit dem letzten Mal durch und merkt
  sich Wichtiges, räumt das Gedächtnis auf und verbessert Skills. Im **Traum-Tagebuch** steht genau, was neu ist, was
  zusammengefasst und was entfernt wurde – **„Letzten Schlaf rückgängig“** stellt das Gedächtnis wieder her.
  Wann: **nachts** (Standard 03:30, nur wenn du gerade nicht mit Flexano arbeitest), **nach einer Pause** oder **nur auf
  Knopfdruck**
- **Sicherheit:** Hat Flexano vorher fremde Inhalte gelesen (Webseite, E-Mail, andere App), fragt es vor jeder
  verändernden App-Aktion nach – auch bei „Steuern“ und „Voll“. So kann eine Webseite mit versteckten Anweisungen
  z. B. nicht ungefragt dein Smart Home schalten
- **Klarere Meldung**, wenn das GitHub-Repository für Updates nicht erreichbar ist
- **Behoben:** Ohne installiertes Git (Installation als ZIP) brach die Update-Suche ab – die Seite „Updates“ zeigte
  einen Fehler und neue Versionen wurden nicht gefunden
- **Behoben:** Fehlermeldung `themeExtFrame is not defined` beim Laden des Dashboards
- **Tests:** neue Tests für Schlafen, Apps und Updates sowie ein Oberflächen-Test, der jede Seite auf Fehler prüft
  (`tools/ui_check.py`)

## 1.4.2 – Sicherheits-Update
**Bitte bald installieren.** Danke an alle, die Flexano testen!
- **Schutz vor fremden Webseiten:** Eine bösartige Webseite konnte sich über einen Trick (DNS-Rebinding) als „dieser PC“
  ausgeben und Flexano ohne Passwort fernsteuern – bis hin zum Auslesen des Tresors. Flexano prüft jetzt, unter welcher
  Adresse es aufgerufen wird, und blockiert Anfragen von fremden Webseiten. Wer Flexano am eigenen PC unter einem eigenen
  Namen öffnet, trägt ihn unter Einstellungen → Server → „Weitere Adressen ohne Login“ ein
- **Tresor-Schlüssel, Einstellungen, Anmeldungen und Browser-Profil** sind über das Dashboard nicht mehr als Datei abrufbar
- **Tresor nur für bestimmte Webseiten:** Neues Feld „Nur auf diesen Webseiten“. Dann setzt Flexano das Passwort
  nirgendwo sonst ein. Die Nachfrage zeigt jetzt auch, wohin ein Geheimnis gehen soll
- **Nach fremden Inhalten wird nachgefragt:** Hat Flexano gerade Webseiten gelesen, fragt es vor Programmen und
  Python-Code immer nach – auch im Modus „Voll“ (abschaltbar: Einstellungen → „Nach fremden Inhalten nachfragen“)
- **E-Mail-Befehle:** Die Absenderzeile einer Mail kann jeder fälschen. Flexano nimmt Aufträge per Mail nur noch an,
  wenn dein Mailserver den Absender bestätigt (DKIM/DMARC)
- **Anmeldung:** Jedes Gerät bekommt eine eigene, zufällige Anmeldung (statt eines festen Schlüssels aus dem Passwort),
  Abmelden ist möglich, nach 10 Fehlversuchen ist 15 Minuten Pause. Neues Passwort = alle Geräte abgemeldet
- Zugriff von außen ist ohne gesetztes Passwort jetzt immer gesperrt
- Neue ntfy-Themen sind länger und damit schwerer zu erraten
- **Windows:** Flexano hat sich nach dem Start selbst beendet und neu gestartet. Der Doktor hielt den eigenen
  Starter-Prozess der Python-Umgebung für ein doppeltes Flexano. Behoben
- Neue automatische Sicherheits-Tests (`tests/`) für Windows, Mac und Linux
- Linux: Das Flexano-Symbol auf dem Desktop hat keine weißen Ecken mehr. Es wird jetzt als richtiges App-Symbol installiert,
  bestehende Symbole werden beim nächsten Update repariert

## 1.4.1 – Feinschliff
- Begrüßung im Chat ohne eingetragenen Namen: „Hallo!“ statt „Hallo !“
- Klarere Erklärung bei „Persönlichkeit“ in den Einstellungen
- Kurzer englischer Überblick in der README, Hinweise zum Melden von Sicherheitslücken (`SECURITY.md`)

## 1.4.0 – Flexano als Programm
- **Flexano öffnet sich jetzt als eigenes Programm-Fenster** – ohne Adressleiste und Tabs, mit eigenem Eintrag in der Taskleiste.
  Einfach wie gewohnt auf das Symbol „Flexano“ doppelklicken (auch bestehende Symbole öffnen nach dem Update das Fenster)
- Funktioniert auf Windows (über Edge), Mac und Linux (über Chrome, Edge, Brave oder Chromium) – ohne zusätzliche Installation
- Mikrofon für die Sprechen-Seite ist im Programm-Fenster gleich erlaubt
- Neuer Befehl `flexano app`; `flexano open` öffnet weiterhin einen Browser-Tab
- Lieber als Tab im Browser? Einstellungen → Allgemein → „Dashboard öffnen als“
- Fenster zu = Flexano läuft im Hintergrund weiter (Telegram, Zeitpläne …); beenden mit Rechtsklick aufs Symbol oder `flexano stop`

## 1.3.0 – Deutsch und Englisch
- **Oberfläche und Kommandozeile gibt es jetzt auch auf Englisch.** Die Sprache wird automatisch erkannt (Browser bzw. Computer),
  umstellen unter Einstellungen → Allgemein → „Sprache der Oberfläche“ oder im Terminal mit `flexano language en` / `flexano language de`
- Flexano antwortet in der Sprache, in der du schreibst (Einstellung „Antwortsprache“: `auto` oder fest, z. B. Deutsch)
- Telegram- und Discord-Befehlsmenüs erscheinen in der eingestellten Sprache und werden beim Umstellen neu angemeldet
- Datum, Uhrzeit und Zahlen im passenden Format der Sprache
- Weitere Sprachen lassen sich leicht ergänzen: eine Datei pro Sprache in `flexano/i18n/`, übersetzt mit Flexano' eigenen
  KI-Modellen (`tools/i18n_translate.py`), geprüft mit `tools/i18n_check.py`

## 1.2.0 – jetzt auch für Windows und Mac
- **Windows 10/11 und macOS** werden unterstützt – mit eigenem Installer (`install.ps1` für Windows, `install.sh` für Mac und Linux)
- Symbol „Flexano“ im Windows-Startmenü und auf dem Desktop, auf dem Mac im Programme-Ordner
- PC-Steuerung auf allen Systemen: Lautstärke, Bildschirm sperren, Ruhezustand/Neustart, WLAN, Fenster, Programme,
  Maus & Tastatur, Bildschirmfoto, Zwischenablage, Benachrichtigungen, Kamera, Mikrofon-Aufnahme, Drucken, Software installieren
  (Windows: winget · Mac: Homebrew)
- Befehle der KI laufen unter Windows in PowerShell; die KI weiß, auf welchem System sie arbeitet
- Autostart nach der Anmeldung auf allen drei Systemen, Fernzugriff-Tunnel für alle Systeme
- Automatische Tests auf echten Windows-, Mac- und Linux-Rechnern bei jeder Änderung
- Anleitung und README mit Schritten für Windows und Mac

## 1.1.0 – lebendiger, klarer, sauberer
- **Neue Sprech-Kugel:** fließende Farben, kreisende Bahnen und Funkeln – reagiert beim Hören, Denken und Sprechen
- **Schritt-für-Schritt-Anleitung** zum Einrichten (`docs/einrichten.md`), direkt im README verlinkt
- **Logo und App-Symbol** ohne weiße Ecken, Profilbild für Telegram-Bots verbessert
- **Handy-Ansicht:** obere und untere Leiste jetzt deckend – kein Text scheint mehr durch
- **Stimmen:** Standard ist jetzt die Browser-Stimme; Microsoft-Edge-Stimmen nur noch auf Wunsch (inoffizieller Dienst)
- **Weckwort:** Standard ist „Flexano“, eigene Namen lassen sich hinzufügen
- **Lizenzen:** vollständige Lizenztexte aller mitgelieferten Bausteine und Hinweis zu Markennamen
- **Backup-Anleitung** nennt den tatsächlichen Programmordner
- Neue Screenshots

## 1.0.0 – erste öffentliche Version
- Dashboard mit Chat, Befehls-Menü („/“), Arbeitsanzeige und Live-Terminal
- Sprechen wie mit einem echten Assistenten: Weckwort, Dazwischenreden, Stimmerkennung, viele Stimmen
- Telefonieren (auch direkt in Telegram), „Schnell“-Modus mit großem Modell im Hintergrund
- Telegram, Discord, Signal, Matrix, Slack, E-Mail, ntfy – mit Sprachnachrichten und Menü
- Jeder KI-Anbieter: NVIDIA, Groq, Gemini, OpenRouter, OpenAI, Claude, lokal (Ollama) …
- Fähigkeiten-Check, Gedächtnis-Regler, Team aus Spezialisten, Tresor, Kalender, Push
- PC-Steuerung mit Rechten, Fernzugriff (WLAN mit https, Tunnel), Hell/Dunkel-Automatik
- Terminal-Befehl `flexano` (start, setup, doctor, update, backup …), Einrichtungs-Assistent
- Updates von GitHub mit automatischem Backup und „Rückgängig“
