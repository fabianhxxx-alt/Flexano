# Flexano – dein KI-Agent

Flexano ist ein persönlicher KI-Assistent für deinen PC, nach dem Vorbild von OpenClaw und Hermes Agent. Er arbeitet
mit vielen KI-Modellen gründlich (z. B. NVIDIA Nemotron). Mit dem **Regler** schaltest du bei Bedarf Claude oder
ChatGPT dazu.

## Starten

Doppelklick auf **„Flexano“** (Schreibtisch oder Startmenü) – oder im Terminal `flexano start`.
Flexano öffnet sich als eigenes Programm-Fenster. Im Browser geht es parallel unter **http://localhost:8765** (lässt sich auch aufs Handy legen).
Lieber immer im Browser? Einstellungen → Allgemein → „Dashboard öffnen als“.
Installieren, Einrichten und alle Terminal-Befehle: siehe [README](../README.md) und [Befehle](befehle.md).

## Einrichtung & Fähigkeiten-Check
- **Beim ersten Start** führt dich ein Assistent durch alles: Name → KI-Anbieter (Key einfügen, Flexano testet ihn sofort mit einer echten Antwort; ein abgelehnter Key wird nicht gespeichert) → passende Modelle für jede Aufgabe (automatisch, mit Test) → Handy & Rechte → Autostart. Später: Einstellungen → **Einrichtung** oder im Terminal `flexano setup`.
- **Jeder Anbieter geht**, auch einzeln oder unbekannte/eigene: Flexano liest die Modell-Liste und sucht sich das passende Modell selbst aus.
- **Fähigkeiten-Check** (Einstellungen → Fähigkeiten-Check, Übersicht, `flexano check`): Reichen die Modelle für Denken, Prüfer, Bilder sehen, Hören, Sprechen, Telefonieren, Bilder malen, Musik und Video? Er zeigt, was fehlt, welcher Anbieter helfen würde, und richtet auf Knopfdruck ein, was mit deinen Keys geht. Einmal am Tag prüft er selbst – je nach Einstellung richtet er ein (**auto**), gibt nur Bescheid (**fragen**) oder ist aus.

## Chat-Befehle (Menü wie bei Telegram)
Tipp im Chat „/“ – dann erscheint das Menü: `/anruf`, `/neu`, `/stopp`, `/regler`, `/staerke`, `/gedaechtnis`, `/sprache`, `/status`, `/check`, `/hilfe` (im Dashboard zusätzlich `/nebenbei`, `/inkognito`, `/vorlesen`).
- **Telegram:** Flexano meldet das Menü selbst an (Knopf „Menü“ neben dem Eingabefeld). Befehle mit Auswahl zeigen Knöpfe zum Antippen.
- **Discord:** echte Slash-Befehle mit Auswahllisten, dazu `/frag` für Fragen im Server.
- **Signal, Matrix, Slack, E-Mail:** haben kein Menü – die Befehle funktionieren trotzdem, `/hilfe` zeigt sie.

## Gedächtnis-Regler
Unter **Gedächtnis** (oder `/gedaechtnis 0–4`): 0 = nichts merken · 1 = nur wenn du „merk dir …“ sagst · 2 = wichtige Dinge über dich · **3 = viel** (Standard: auch Pläne, Entscheidungen, passende Stellen aus früheren Gesprächen) · 4 = alles.
Lange Gespräche werden im Hintergrund zusammengefasst, damit nichts Wichtiges vom Anfang verloren geht. „Vergiss …“ entfernt Einträge wieder.

## Der Regler

| Stufe | Was passiert |
|---|---|
| 0 – Standard | Die Standard-Modelle (Nemotron & Co.) machen alles, der Booster macht sie gründlich |
| 1 – Standard + Hilfe | Die Standard-Modelle arbeiten; scheitert ein Schritt, hilft Premium |
| 2 – Premium plant | Claude/ChatGPT plant und prüft, die Standard-Modelle arbeiten |
| 3 – Nur Premium | Alles mit Claude/ChatGPT |

Der **Budget-Wächter** stoppt Premium-Modelle automatisch, wenn dein Tages-/Monatslimit erreicht ist.

## Schlau-Booster (damit jedes Modell gründlich arbeitet)

Einordnen → Plan in kleinen Schritten → Werkzeuge statt Raten → Prüfer (andere Modell-Familie) kontrolliert jeden
Schritt → gezielte Wiederholung → Endkontrolle. Dazu: **Rat der Modelle** (mehrere Modelle antworten, ein
Richter vereint das Beste), **Modell je Aufgabe** (eigenes Modell fürs Programmieren, Recherche …), automatische
**Ersatzmodelle** bei Limits, **Zeitbremse**, Reparatur kaputter Werkzeug-Aufrufe (JSON und XML).

## Was Flexano kann

- **PC**: Befehle, Dateien, Python, Programme/Webseiten öffnen, Screenshots, Zwischenablage, Tippen
- **Internet**: Suche (ohne Key über Bing/DuckDuckGo/Mojeek/Wikipedia; besser mit Brave/Tavily), Webseiten lesen,
  echtes **Wetter**, **Wikipedia**
- **Bilder**: Bilder/Screenshots verstehen (auch per Telegram/Discord), **Bilder malen**
- **Sprache**: Mikrofon im Dashboard, Vorlesen, Telegram-Sprachnachrichten
- **Wissensbasis**: PDFs, Word, Texte hochladen – Flexano durchsucht sie bei Fragen
- **Selbst lernen**: schreibt sich Skills, merkt sich Fakten über dich, notiert Lektionen aus Fehlern
- **Eigene Werkzeuge**: Fehlt Flexano ein Werkzeug, schreibt es sich eins (du gibst es frei)
- **Sub-Agenten**: Spezialisten arbeiten gleichzeitig; Flexano erfindet bei Bedarf neue
- **Automatik**: Zeitplan („jeden Morgen um 7 …“), Auslöser (neue Datei im Ordner, Webseite ändert sich),
  **Webhooks** (Home Assistant, iPhone-Kurzbefehle, IFTTT, n8n), **Schlafen** (lernt aus den Gesprächen,
  räumt das Gedächtnis auf, verbessert Skills, sucht neue Modelle – mit Traum-Tagebuch)
- **Aufgabenliste** (Kanban), **Rückgängig** für jede Dateiänderung, **Inkognito-Chat**, Chat-Export, Backup
- **Modell-Scout**: findet neue Modelle und benotet sie mit Tests
- **MCP-Server** einbinden, Skills von Hermes/OpenClaw importieren

## Aufbau des Dashboards
- **Einfache Ansicht** (Standard): Jede Seite zeigt nur das Wichtigste. Zahlen, Tabellen und Profi-Einstellungen liegen hinter „Mehr anzeigen“. Wer alles auf einmal sehen will, schaltet unter Einstellungen → „Einfache Ansicht“ (oder Aussehen → Ansicht) um.
- Die **Einstellungen** sind nach Häufigkeit sortiert: „Häufig gebraucht“, „Ab und zu“ und „Erweitert“. Was du oft öffnest, rutscht von selbst nach oben.
- Im Chat stecken Inkognito, Vorlesen und Export im Menü mit den drei Punkten oben rechts.
- **Links nur das Wichtigste:** Übersicht, Chat, Sprechen, Arbeiten (Kalender, Aufgaben, Galerie, Anzeige, Browser, Team) und Wissen.
- **Ganz unten, immer sichtbar: „Einstellungen“.** Dort stehen oben die wichtigen Bereiche (Modelle & Keys, Regler & Stärke, Aussehen, Kanäle, Sprechen, Zugriff, Tresor, Kosten, Automatik).
- Darunter liegen die **„Erweiterten Einstellungen“**: Lokale KI, Modell-Scout, Skills, Werkstatt, Werkzeuge & MCP, Fernzugriff, Doktor, Umzug, Rückgängig und alle Einstellungen für Experten.
- **Die Suche findet alles**, auch Dinge aus dem erweiterten Bereich. Gefundene Einstellungen erscheinen direkt zum Ändern, ohne erst hineinzuklicken.
- Mit Strg+K geht das von überall. Jede Unterseite hat oben einen Rückweg „← Einstellungen“.

## Logo & Firmenfarben
Flexano hat ein eigenes Logo (Schiefergrau und Türkis). Es erscheint als App-Symbol, im Browser-Tab und in der Seitenleiste. Diese Farben sind Standard; unter „Aussehen“ lässt sich das ändern. Die Logo-Dateien liegen in `flexano/web/brand/`.

## Regler, Stärke, Prüfer – und was das bedeutet
Unter „Regler & Stärke“ steht bei jeder Wahl, was sie für **Dauer, Tokens und Genauigkeit** bedeutet:
- **Prüfer-Strenge:** Aus · Locker · Normal · Streng. Lockerer ist schneller und braucht weniger Tokens, strenger ist zuverlässiger, dauert aber länger.
- Darunter steht immer **„Damit arbeitet Flexano gerade“**: Modelle, Regler, Stärke und Prüfer. Ein Klick auf den Modellnamen im Chat führt dorthin.
- **Ersatz-Modelle (Fallback):** „Eigene“ (nur deine Liste), „Automatisch“ (Flexano wählt die besten getesteten) oder „Beides“.
  Dazu lässt sich einstellen, was die Automatik nehmen darf: **Nur Standard** (Voreinstellung), **Standard zuerst** (Premium nur als letzte Rettung) oder **Auch Premium**. Eine Vorschau zeigt, welche Modelle Flexano nacheinander probiert. Grün heißt Standard, Lila heißt Premium. Bei OpenRouter zählen nur Modelle mit „:free“ als Standard.
- **Bilder verstehen:** automatisch, immer beschreiben lassen (geht mit jedem Textmodell) oder direkt ans Hauptmodell.

## Chats & Projekte
- Jeder Chat lässt sich **umbenennen, anpinnen, archivieren, in ein Projekt verschieben oder löschen**: über die drei Punkte oder einen Rechtsklick.
- **Projekte** bündeln Chats. Ein neuer Chat in einem Projekt kennt das Wissen **aller Chats** des Projekts und die Projekt-Notizen.
- Die Projekt-Chats werden automatisch zusammengefasst. Mit dem Gehirn-Knopf lässt sich das Wissen auffrischen.
- **Nebenfrage:** `/btw deine Frage` liefert eine schnelle Antwort, die nicht gespeichert wird und die laufende Arbeit nicht stört.

## Sprechen
- Seite **Sprechen**: einmal antippen und reden. Oder „Dauerhaft zuhören“ einschalten: Flexano reagiert dann, sobald du **„Flexano, …“** sagst. Eigene Weckwörter kannst du hinzufügen.
- **Stimmen:** Browser (lokal, Standard), Google Gemini, OpenAI, Piper (komplett offline). Microsoft Edge nur auf Wunsch: inoffizieller Dienst, nur für private Nutzung.
- **Erkennung:** Cloud (Groq Whisper) oder **lokal** (faster-whisper, offline). Bei lokaler Erkennung verlässt nichts den PC. Das empfiehlt sich fürs Dauerzuhören.
- Nach einer Antwort kannst du ein paar Sekunden ohne Weckwort weiterreden.
- Die Diktierfunktion im Chat (Mikrofon-Knopf) nutzt dieselbe Erkennung.
- **Dazwischenreden:** Redest du, während Flexano spricht, hört es zu. Während es arbeitet, baut es deine Ergänzung gleich ein. „Stopp“ bricht ab.
  - **Sofort reagieren** (Standard): Flexano verstummt sofort. Am besten, wenn du allein bist.
  - **Erst prüfen, ob ich gemeint bin:** Flexano spricht leiser weiter und prüft in ca. 1 Sekunde, ob der Satz für ihn war. Redest du mit jemand anderem („Schatz, mach die Tür zu“) oder telefonierst, macht es einfach weiter. Mit Weckwort oder „Stopp“ reagiert es immer sofort.
- **Nur auf meine Stimme hören:** Auf der Sprechen-Seite unter „Stimmerkennung“ einmal drei Sätze vorlesen (ca. 20 Sekunden). Danach reagiert Flexano nur noch auf dich – andere Leute und der Fernseher werden ignoriert. Läuft komplett auf deinem PC, es werden keine Aufnahmen gespeichert, nur ein Stimm-Fingerabdruck. Strenge: Locker · Normal · Streng. Mit „Testen“ siehst du, ob Flexano dich erkennt.
- **Welches Modell antwortet:** Unter jeder Antwort (im Chat und beim Sprechen) steht klein das KI-Modell. Fährst du mit der Maus darüber, siehst du auch die Helfer-Modelle (Planen, Prüfen). Abschaltbar unter Einstellungen → Chat.

## Arbeitsanzeige & Live-Ansicht
- Während Flexano arbeitet, zeigt die Antwort-Blase eine kleine Animation, **was es gerade tut** („Denkt nach mit …“, „Terminal: …“, „Sucht im Internet …“), eine **Uhr** und deine aktuellen **Rechte**.
- Die **Live-Ansicht** zeigt wie ein Terminal jeden Befehl mit Ausgabe und jede PC-Aktion. Befehle mit **Admin-Rechten (sudo)** sind orange markiert. Danach klappt sie zu (Klick öffnet sie wieder). Ausschaltbar: Einstellungen → Chat → „Live-Ansicht“.

## Team-Fenster
Im **Team**-Stammbaum öffnet ein Klick auf einen Agenten sein Fenster: **Steckbrief** (wer er ist) · **Einstellen** (Name, Rolle, Persönlichkeit, Modell, Werkzeuge; beim Chef: Flexano' Name und Art) · **Schreiben** (direkt mit diesem Agenten chatten). Jeder Agent kennt seine eigene Rolle und stellt sich so vor.

## Telefonieren & Sprachnachrichten
- **Flexano ruft dich an:** Sag z. B. „Ruf mich an, wenn der Download fertig ist“. Dann klingelt es im Dashboard (mit Ton) und auf dem Handy (Telegram mit „Annehmen“-Knopf, ntfy, Discord …). Ein Tipp öffnet die Anruf-Seite, und ihr redet freihändig, mit Dazwischenreden. „Auflegen“ oder „Tschüss“ beendet den Anruf.
- **⚡ Schnell oder 🧠 Gründlich** (Sprechen-Seite und Anruf-Fenster): Bei „Schnell“ antwortet ein flottes Modell in 1–3 Sekunden; schwere Aufgaben erledigt das große Modell im Hintergrund, danach sagt Flexano dir das Ergebnis (oder schickt eine Push).
- **In Telegram:** `/anruf` öffnet den Anruf direkt in Telegram (Mini-App) – dafür muss der Fernzugriff „Von überall“ an sein.
- **Stimmen:** Gemini, OpenAI/ChatGPT, ElevenLabs (auch eigene Stimmen), Deepgram, Piper und jeder gefundene Anbieter. Claude bietet keine Stimme an.
- **Mikrofon:** geht nur über `localhost` oder `https://`. Im WLAN gibt es dafür automatisch eine sichere Adresse (Port 8766; der Browser warnt beim ersten Mal einmal).
- **Du rufst Flexano an:** In Telegram & Co. **/anruf** schreiben, oder auf der Sprechen-Seite „Jetzt telefonieren“.
- Telegram, Signal & Co. erlauben Bots keine echten Anrufe, darum läuft das Gespräch über den Link. Der Link gilt 15 Minuten und meldet dich ohne Passwort an. Fürs Handy muss der **Fernzugriff** an sein (im WLAN oder „von überall“).
- **Sprachnachrichten:** Flexano versteht Sprachnachrichten in Telegram, Discord, Signal und Matrix und antwortet zusätzlich als Sprachnachricht (einstellbar: wenn du sprichst · immer · nie).
- **Sprach-Anbieter richtet Flexano selbst ein:** Es durchsucht alle eingerichteten Anbieter nach Sprach-Modellen, auch neue oder eigene mit OpenAI-kompatibler Schnittstelle. Dazu kommen bekannte wie Groq, OpenAI, Mistral, Gemini, ElevenLabs und Deepgram sowie lokal faster-whisper und Piper. Fällt einer aus, springt der nächste ein. Jede Kombination geht, auch ein einzelner Anbieter.

## Benachrichtigungen (Push)
- Flexano meldet sich, **wenn eine Antwort fertig ist** (Standard: nur wenn du gerade nicht aufs Dashboard schaust) und **wenn es dich braucht** (Erlaubnis oder Rückfrage).
- **Am PC:** Meldung oben am Bildschirm. **Aufs Handy:** über ntfy, Telegram & Co. (unter „Kanäle“ einrichten).
- Im Chat: die **Glocke** unten im Eingabefeld = Push für genau diese Antwort. Oder einfach schreiben: „Schick mir eine Push, wenn du fertig bist.“
- Einstellungen → **Benachrichtigungen**, dort gibt es auch eine Test-Push.

## Bilder, Musik & Videos
- Seite **Galerie & Medien** oder einfach im Chat: „Mal mir …“, „Mach mir ein Lied über …“, „Erstelle ein Video von …“.
- **Bilder:** Pollinations, NVIDIA, Gemini, OpenAI.
- **Musik:** Mit einem Pollinations-Key echte KI-Musik (Lyria, ElevenLabs Music). Ohne Key komponiert Flexano selbst eine Melodie mit Bass und Akkorden.
- **Videos:** Mit Pollinations-Key echte KI-Videos (Veo, Wan, Seedance, Kling …). Ohne Key entsteht ein Video aus KI-Bildern mit Kamerafahrten und Musik.
- Hinweis: Google-Bilder und Lyria-Musik brauchen bei Google ein Konto mit Abrechnung.

## Lokale KI (Ollama & Co.)
- Seite **Lokale KI** erkennt Ollama, LM Studio, llama.cpp und Jan. Sie empfiehlt Modelle passend zu deinem Arbeitsspeicher, lädt sie per Klick und trägt sie **fest** ein (als Hauptmodell, Ersatz oder Schnellmodell).
- **Nur lokal:** Nichts verlässt den PC. Spracherkennung und Stimme laufen dann ebenfalls lokal.
- Ehrlicher Hinweis: Auf einem PC mit 4 GB Arbeitsspeicher laufen nur sehr kleine Modelle.

## Der ganze PC (wie ein Mitarbeiter)
Mit dem Werkzeug `pc` kann Flexano den Laptop selbst bedienen:
- **Geräte & System:** Akku, Temperaturen, Kamera, USB, Laufwerke, Bildschirme, Drucker
- **Lautstärke, Mikrofon, Helligkeit**
- **WLAN und Bluetooth:** ein/aus, suchen, verbinden
- **Fenster:** anzeigen, nach vorne holen, schließen, maximieren
- **Programme:** beenden, Software installieren
- **Bildschirm ansehen** (mit Koordinaten zum Klicken), **Maus und Tastatur** (Tippen mit Umlauten, jede Tastenkombination)
- **Medientasten, Kamera-Foto, Mikrofon-Aufnahme, Drucken, Systemeinstellungen, Sperren, Ruhezustand, Neustart**

Ein paar Hinweise:
- **„Volle Kontrolle“** (Einstellungen → Zugriff & Rechte, oder auf der Sprechen-Seite): Dann darf Flexano das alles ohne Nachfrage. Bei „Sicher“ fragt es vor Änderungen. Harmloses wie Lautstärke, Helligkeit oder Nachsehen geht immer ohne Nachfrage.
- **Admin-Rechte:** Dein PC-Passwort einmal im Tresor als „Admin-Passwort“ ablegen. Flexano kann dann installieren und Systemänderungen machen, ohne das Passwort je zu sehen. Fehlt es, fragt Flexano danach.
- **Im Sprechmodus** fragt Flexano bei Bedarf per Stimme um Erlaubnis. Antworte einfach mit „ja“, „nein“ oder „immer“, oder tippe auf den Knopf. Erlaubnis-Anfragen erscheinen außerdem auf jeder Seite oben rechts.

## Zugriff & Rechte
- **Wo:** Überall lesen (Standard) · Nur Arbeitsordner · Ausgewählte Ordner · Ganzer PC.
- **Wie viel:** Voll · **Klug** (ein Prüf-Modell erlaubt Harmloses selbst und blockt Gefährliches) · Nachfragen (Standard) · Nur lesen · Aus.
- Hat Flexano gerade Webseiten gelesen, fragt es vor Programmen und Python-Code **immer** nach – auch bei „Voll“ und „Klug“.
  Webseiten können versteckte Anweisungen enthalten. Abschaltbar unter „Nach fremden Inhalten nachfragen“ (nicht empfohlen).
- API-Keys und der Tresor sind immer geschützt.

## Fernzugriff
- **Im Heimnetz** (Handy im selben WLAN) oder **von überall** über einen Cloudflare-Tunnel. Dazu gibt es einen QR-Code zum Abscannen.
- Von anderen Geräten braucht man ein Passwort (wird automatisch erzeugt). Am eigenen PC nicht. Ohne Passwort ist der Zugriff von außen gesperrt.
- Jedes Gerät bekommt eine eigene Anmeldung (90 Tage). Neues Passwort = alle Geräte abgemeldet. Nach 10 falschen Versuchen ist 15 Minuten Pause.
- Am eigenen PC geht es ohne Login nur über `localhost` oder die IP-Adresse. Öffnest du Flexano unter einem eigenen Namen,
  trag ihn unter Einstellungen → Server → „Weitere Adressen ohne Login“ ein.

## Lernen
Unter „Gedächtnis“ stellst du ein, ob Flexano **alles**, **nur Skills** oder **nichts** lernt, und ob es sich Dinge über dich und den PC merken darf.

## Schlafen (Gedächtnis aufräumen)
Wie Schlaf beim Menschen: Flexano geht die Gespräche seit dem letzten Mal durch und übernimmt Wichtiges ins Gedächtnis,
fasst Doppeltes zusammen, streicht Veraltetes (Wetter, Preise …), verbessert seine Skills und prüft deine Modelle.
- **Wann:** Einstellungen → Automatik → 🌙 Schlafen. **nachts** (Standard 03:30 – Flexano wartet, bis du mindestens
  30 Minuten nichts geschrieben hast), **pause** (nach einer Weile ohne Nachricht, höchstens alle 12 Stunden) oder
  **knopf** (nur mit „Jetzt schlafen“)
- **Traum-Tagebuch:** listet nach jedem Schlaf genau auf, was neu gelernt, zusammengefasst und entfernt wurde
- **Rückgängig:** „Letzten Schlaf rückgängig“ setzt das Gedächtnis auf den Stand davor zurück
- Was Flexano von selbst lernt, richtet sich nach deiner Gedächtnis-Stufe – bei „Nichts merken“ lernt es auch im Schlaf nichts

## Apps (Programme & Dienste verbinden)
Unter **Apps** verbindest du Programme und Dienste mit Flexano – dann kann die KI sie bedienen. Grundlage ist MCP, ein
offener Standard, den sehr viele Programme sprechen.
- **Home Assistant:** Smart Home steuern („Mach das Licht im Wohnzimmer an“, „Heizung auf 21 Grad“). In Home Assistant
  (ab 2025.11): Einstellungen → Geräte & Dienste → Integration hinzufügen → „Model Context Protocol Server“. Dann in deinem
  Profil → Sicherheit einen „Langlebigen Zugangs-Token“ erstellen und in Flexano mit der Adresse eintragen
- **Dateien, Git:** einen Ordner oder ein Programmier-Projekt freigeben
- **Alle Apps:** Suche im offiziellen MCP-Verzeichnis mit tausenden Apps. Diese Einträge kommen von ihren Herstellern und
  sind nicht von Flexano geprüft – vor dem Installieren zeigt Flexano genau, was gestartet wird und von wem es kommt
- **Eigene App:** jedes Programm mit MCP-Schnittstelle – als Befehl oder als Adresse im Netz
- **Rechte pro App:** **Steuern** (alles direkt), **Vor Änderungen fragen** (Lesen geht direkt) oder **Nur lesen**.
  „Vor Änderungen fragen“ gilt auch, wenn Flexano sonst auf „Voll“ steht
- Token und Keys der Apps liegen im Schlüsselspeicher, nie in den Einstellungen. Entfernst du eine App, sind sie mit weg
- Manche Apps brauchen **Node.js** (nodejs.org) oder **uv** (kann Flexano selbst installieren)

## Wenn-dann-Merker
„Wenn ich die Steuer erwähne, erinnere mich an den Zahnarzt-Beleg.“ Flexano merkt sich solche Anlässe und bringt den Merker genau dann.

## Telegram
Bei größeren Aufgaben schickt Flexano **eine** Nachricht mit Checkliste. Sie aktualisiert sich live (▢ → ▸ → ✅) statt vieler Einzelnachrichten.

## Neues Dashboard
- **Aufbau:** Die Seitenleiste ist in Gruppen sortiert (Arbeiten, Wissen, KI & Kosten, Erweitern, System). Gruppen lassen sich zuklappen, die ganze Leiste lässt sich auf Symbole verkleinern. Oben gibt es „Neuer Auftrag“ und „Suchen & Befehle“ (Strg+K).
- **Hell / Dunkel:** Mond-/Sonnen-Knopf unten links neben „Einstellungen“. Unter Aussehen auch automatisch: **wie der PC**, **nach Uhrzeit** (z. B. dunkel 19–7 Uhr) oder **nach Sonne** (dunkel nach Sonnenuntergang an deinem Ort). Selbstgebaute Erweiterungs-Seiten passen sich mit an.
- **Aussehen** (Einstellungen → Aussehen): 8 Farbwelten oder eigene Farben; **runde Ecken** von eckig bis sehr rund; Abstände; Schriftgröße und Schriftart; Linien-Symbole oder Emojis; Glas-Effekt; Animationen. Änderungen wirken sofort.
- **Nutzung & Kosten:** Aufrufe, Tokens, Kosten und Ersparnis gegenüber Premium-KI. Dazu ein Diagramm pro Tag, **jeder API-Key einzeln** (Aufrufe, Limits, Pause, aktiv), jedes Modell mit Erfolgsquote, die echte Abrechnung direkt vom Anbieter (z. B. OpenRouter-Guthaben) und Links zu den Abrechnungsseiten.
- **Modelle & Keys:** Oben die Regler „welche KI?“ und „wie gründlich?“. In jeder Anbieter-Karte steht die Nutzung der letzten 30 Tage, pro Key und pro Modell.

## Stärke (Schnell · Medium · Stark · Ultra)
Neben dem Regler (welche KI) gibt es jetzt die **Stärke** (wie gründlich):
- **Schnell** – ohne Plan und Prüfer, flott und sparsam.
- **Medium** – plant größere Aufgaben und prüft jeden Schritt.
- **Stark** (Standard) – Plan, Prüfer und Schlusskontrolle.
- **Ultra** – alles an: Rat der Modelle, Doppelprüfung, mehr Zeit.
- **Eigene** – genau deine Booster-Einstellungen.

Einstellbar ist die Stärke im Chat unten im Eingabefeld, unter „Regler & Stärke“ und bei „Modelle & Keys“. Bei Claude steuert sie auch, wie tief das Modell nachdenkt.

## Chat
- **＋-Knopf:** Bilder, Videos, Musik und Audio, Dateien, Foto aufnehmen, Geheimnis geben.
  - Bei Videos schaut Flexano sich Standbilder an und hört den Ton.
  - Audio wird in Text umgewandelt.
- **Spracheingabe:** Mikrofon antippen, sprechen, nochmal antippen. Dabei sieht man Zeit und Pegel. Auf Wunsch wird sofort gesendet (Einstellung „Spracheingabe sofort senden“).
- **Checkliste:** Bei größeren Aufgaben zeigt Flexano die Schritte mit Häkchen und Fortschrittsbalken: was erledigt ist, woran es gerade arbeitet und was noch kommt.
- **Zwischennachrichten:** Flexano schreibt zwischendurch kurz, was es geschafft hat (aus / kurz / normal). Auf Wunsch kommen die Zwischennachrichten auch auf Telegram.
- **Weiterschreiben während der Arbeit:** Einfach tippen und Enter drücken, während Flexano arbeitet. Die Nachricht wird in die laufende Arbeit eingebaut. Kommt sie zu spät, wird sie danach automatisch abgeschickt. Das geht auch auf Telegram.

## Tresor (Keys & Passwörter, die Flexano benutzt, ohne sie zu sehen)
- Unter **System → Tresor** gibst du einen Namen (z. B. „Shop Passwort“) und den geheimen Wert ein. Der Wert wird verschlüsselt gespeichert.
- Flexano schreibt nur `{{tresor:Shop Passwort}}`. Der echte Wert wird erst beim Ausführen eingesetzt und aus allen Ergebnissen wieder herausgefiltert. Er erscheint weder im Chat, noch im Protokoll, noch bei der KI.
- Braucht Flexano etwas, **fragt es im Chat danach**: Das Eingabefeld verwandelt sich in ein sicheres Feld mit Name und Wert. Danach macht Flexano sofort weiter.
- Auf Telegram schickst du den Wert einfach als Antwort. Flexano legt ihn in den Tresor und löscht deine Nachricht.
- Bevor Flexano ein Geheimnis benutzt, fragt es nach und zeigt, **wohin** es geht (z. B. „Ziel: shop.de“). Pro Gespräch und Ziel einmal. Das lässt sich abschalten.
- **„Nur auf diesen Webseiten“** (empfohlen): Dann setzt Flexano den Wert nur dort ein, z. B. `shop.de` (gilt auch für `www.shop.de`).
  Will eine andere Seite oder ein Programm den Wert, wird das immer blockiert – auch ohne Nachfrage.
- Im eigenen Browser darf Flexano Passwörter nur aus dem Tresor eintippen.

## Kalender
- Unter **Arbeiten → Kalender** gibt es Monats-, Wochen- und Listenansicht. Termine, Erinnerungen, Urlaub, Fokus-Zeit, Geburtstage und Aufgaben lassen sich eintragen, auch wiederkehrend.
- Die Automatik-Aufgaben erscheinen grau im Kalender.
- Flexano **kennt deine nächsten Termine** und richtet sich danach.
- Im Chat einfach sagen: „Trag mir Freitag 14 Uhr Zahnarzt ein“.
- Erinnerungen kommen rechtzeitig, über das Dashboard oder einen Kanal deiner Wahl.
- Einträge mit **„Automatik pausieren“** (z. B. Urlaub) halten alle geplanten Aufgaben an. Danach geht es automatisch weiter.

## Team-Stammbaum (mehrere Agenten)
Im Dashboard unter **👥 Team** siehst du alle Agenten als Stammbaum. Oben steht Flexano als Chef.
- **Karte anklicken**: Name, Symbol, Rolle, Vorgesetzten, Modell, Regler, Anweisung und Werkzeuge ändern.
- **Karte auf eine andere ziehen**: Der Agent wird dort untergeordnet. Kreise (A unter B unter A) werden verhindert.
- **＋ an einer Karte**: legt einen Unter-Agenten an.
- **Teamleitungen** geben Aufgaben nur an ihre eigenen Untergebenen weiter.
- **🤖 KI-Team-Architekt**: Ziel beschreiben (z. B. „Hilfe bei Kundenmails und Angeboten“). Die KI schlägt Rollen, Aufbau, Werkzeuge und Modelle vor. Du hakst an, was übernommen wird. Löschvorschläge sind zur Sicherheit nie vorab angehakt.
- **🎯 Modelle automatisch verteilen**: Jeder Agent bekommt ein Modell, das zu seiner Rolle passt. Gleich gute Modelle werden auf verschiedene Anbieter verteilt, damit die Anbieter-Limits nicht alle gleichzeitig greifen.
- **📦 Team-Vorlagen**: Recherche, Software, Content und Alltag mit einem Klick.
- **Export/Import**: Ein Team als Datei sichern oder weitergeben.
- **Live**: Arbeitende Agenten und ihre Verbindungen leuchten grün. Die Zahl oben rechts an der Karte zeigt, wie oft der Agent eingesetzt wurde.

## Eigener Browser, Anzeige, Programme, Rückfragen, Mithilfe
**🌐 Browser:** Flexano hat einen eigenen Browser (dein installiertes Chrome, aber mit einem eigenen, getrennten Profil). Dein normaler Browser bleibt unberührt.
- Im Chat einfach sagen: „Geh auf … und such …“. Flexano öffnet Seiten, klickt, tippt, füllt Formulare aus und liest Ergebnisse.
- Im Dashboard unter **🌐 Browser** siehst du alles live und kannst selbst eingreifen: ins Bild klicken, tippen, scrollen.
- **Passwörter tippt Flexano nie selbst.** Zum Einloggen tippst du sie dort selbst ein; danach bleibt man eingeloggt.
- Vor Klicks auf „Kaufen“, „Bestellen“, „Senden“, „Löschen“, „Spenden“ usw. fragt Flexano um Erlaubnis.
- Downloads landen in `~/.flexano/workspace/downloads`. Ein ungenutzter Browser wird nach 20 Minuten geschlossen.
- Soll ein echtes Fenster auf dem Bildschirm aufgehen? Einstellung „Browser-Fenster sichtbar“.

**🖼️ Anzeige:** Hier zeigt Flexano dir Dinge.
- Unterstützt: Bilder, Videos, Musik, PDF, Word/Excel/PowerPoint (Vorschau über LibreOffice), Tabellen (CSV), Markdown, Code, Ordner, Webseiten, eigene Mini-Apps und **3D-Modelle** (GLB, GLTF, OBJ, STL, PLY, FBX, 3MF, DAE).
- 3D-Modelle kannst du drehen, zoomen, als Drahtgitter ansehen und als Bild speichern. Maße und Anzahl der Dreiecke stehen dabei.
- Du kannst auch selbst einen Pfad eingeben oder eine Datei hochladen. Wenn du über Telegram fragst, schickt Flexano die Datei dorthin.

**🧰 Jedes Programm:** Flexano kennt alle installierten Programme.
- „Öffne die Datei mit GIMP“, „Welche Programme können STL-Dateien öffnen?“, „Starte LibreOffice“.
- In der Anzeige gibt es dafür bei jeder Datei den Knopf **Öffnen mit …**.

**❓ Rückfragen (wie „ask_user“ bei OpenClaw):** Wenn eine Entscheidung wirklich bei dir liegt, fragt Flexano nach und wartet.
- Die Frage kommt mit Antwort-Knöpfen im Chat, oben rechts im Dashboard oder auf Telegram. Du kannst auch einfach eine eigene Antwort schreiben.
- Ohne Antwort entscheidet Flexano nach 10 Minuten selbst sinnvoll und sagt dir, was es angenommen hat.

**🤝 Mithilfe (wie „Heartbeat“ bei OpenClaw):** Unter „Zeitplan & Auslöser“.
- Flexano geht regelmäßig deine Aufpass-Liste durch und meldet sich **nur**, wenn etwas wichtig ist. In der Ruhezeit meldet es sich nicht.
- Läuft im Hintergrund mit den Standard-Modellen. Ist am Anfang ausgeschaltet.

## Kanäle

Dashboard, Terminal, **Telegram**, **Discord**, **Slack**, **Matrix/Element**, **E-Mail**, **ntfy** (Handy-Push-App
ohne Anmeldung), **Signal** (über signal-cli-rest-api), **Webhooks**.
Einrichtung mit Anleitung im Dashboard unter „Kanäle“.
Per **E-Mail** nimmt Flexano Aufträge nur an, wenn dein Mailserver den Absender bestätigt (DKIM/DMARC) – die Absenderzeile
allein kann jeder fälschen. Bei großen Anbietern wie Gmail oder Outlook klappt das automatisch. Kommt ein Auftrag nicht an,
steht im Protokoll „Absender nicht bestätigt“.

## Anbieter (35)

Standard: NVIDIA NIM, OpenRouter, Groq, Google Gemini, Hugging Face, Cerebras, Mistral, GitHub Models, SambaNova,
Cohere, Chutes, Pollinations und LLM7 (beide ohne Key), lokal: Ollama, LM Studio, llama.cpp, vLLM, Jan.
Premium: Anthropic (Claude), OpenAI, xAI, DeepSeek, Together, Fireworks, DeepInfra, Nebius, Hyperbolic, Novita,
Perplexity, Moonshot (Kimi), Z.ai (GLM), Alibaba Qwen, MiniMax, Venice, Nous Portal. Dazu eigene Server.

## Werkstatt – Flexano selbst erweitern

Dashboard → **🛠 Werkstatt**:
- **KI-Baukasten**: beschreiben, was du willst → deine eingestellten Modelle bauen ein Werkzeug, eine Erweiterung oder
  einen Skill → im Editor ansehen, **▶ Testen**, „✏️ Ändern lassen“, „🩹 Fehler von KI reparieren lassen“, speichern.
- **Erweiterungen** (wie OpenClaw-Plugins) können: Werkzeuge, Hooks (Nachrichten/Antworten/Werkzeug-Aufrufe verändern
  oder verbieten), Hintergrund-Aufgaben, eigene Chat-Kanäle, eigene Dashboard-Seiten (erscheinen im Menü) und Einstellungen.
  Mitgeliefert: Systemmonitor, RSS-Wächter, Werkzeug-Wächter, Datei-Kanal. Vorlagen für alles.
- **Außerhalb entwickeln**: „📂 Ordner öffnen“ öffnet die Erweiterung in VS Code (oder dem Dateimanager). Speichern =
  Flexano lädt automatisch neu und zeigt Fehler sofort. Anleitung: `~/.flexano/extensions/ANLEITUNG.md`. ZIP-Export/-Import.
- **Skills**: „🤖 Mit KI erstellen“ und **🖼 Galerie** – einzelne Skills aus Hermes (über 190) und OpenClaw (50) auswählen.
- Von Flexano selbst gebaute Werkzeuge/Erweiterungen und importierte ZIPs laufen erst nach deiner Freigabe.

## Umzug & Sync mit Hermes und OpenClaw

Dashboard → **🔄 Umzug & Sync**: Notizen, Wissen über dich, Persönlichkeit (SOUL.md), Skills, OpenClaw-Tagebuch
(→ Wissensbasis) und Hermes-Zeitpläne zu Flexano holen – oder Flexano' Wissen und Skills zu Hermes/OpenClaw schicken –
oder **dauerhaft abgleichen** (alle X Minuten, in beide Richtungen; bei geänderten Skills gewinnt die neuere Fassung).
Vor Änderungen an Hermes/OpenClaw-Dateien legt Flexano eine Sicherung (`*.flexano-sicherung-*`) daneben. Übernommene
Zeitpläne sind erst aus, damit nichts doppelt läuft. Ordner: `~/.hermes` und `~/.openclaw` (änderbar).

## Doktor (Selbstreparatur)

Flexano prüft sich selbst – beim Start, alle 30 Minuten und gründlich beim Schlafen – und repariert, was
gefahrlos geht: fehlende Ordner und Programm-Bausteine, kaputte Einstellungen, Key-Dateirechte, ungültige
Modell-Einträge, gestörte oder verschwundene Modelle, kaputte Skills/Werkzeuge/Agenten, hängende Aufgaben,
doppelte Prozesse, abgestürzte Kanäle und MCP-Server. Einstellungen und Keys haben immer eine Sicherungskopie;
ist eine Datei beschädigt, wird sie automatisch wiederhergestellt. Stürzt Flexano ab, startet der Wächter es neu
(nach 3 Abstürzen läuft erst der Doktor). Im Dashboard unter „Doktor“ erklärt die KI auf Knopfdruck, was los ist.
Startet gar nichts mehr: `flexano doctor` im Terminal.

## Sicherheit

- Dashboard nur auf diesem PC (127.0.0.1). Im Heimnetz und unterwegs nur mit Passwort.
- Fremde Webseiten können das Dashboard nicht benutzen: Ohne Login antwortet es nur unter `localhost`/IP-Adresse und blockiert Anfragen anderer Seiten.
- Tresor, Schlüssel, Einstellungen und Browser-Profil lassen sich nicht über das Dashboard herunterladen.
- Gefährliche Aktionen fragen nach (Erlauben / Immer erlauben / Ablehnen) – auch per Telegram oder Antwort „ja/nein“.
- Schutz vor fremden Anweisungen: Inhalte aus dem Internet/E-Mails werden als reine Daten markiert.
- Eigene Werkzeuge von Flexano laufen erst nach deiner Freigabe, in einem eigenen Prozess.
- Neue Absender in allen Kanälen musst du einmal freigeben. Webhooks brauchen ein Geheimwort.
- API-Keys liegen in `~/.flexano/secrets.json` (nur für dich lesbar) und sind nie im Backup.
- Flexano startet nur automatisch, wenn du es einschaltest (`flexano autostart an` oder im Einrichtungs-Assistenten).

## Ordner

Programm und deine Daten sind getrennt – so kann man das Programm aktualisieren oder neu installieren, ohne dass etwas verloren geht.

```
Flexano/              Programm (das, was auf GitHub liegt)
  flexano/            Python-Code · flexano/web/ = Dashboard · flexano/starter_skills/ = mitgelieferte Skills
  docs/                Anleitung, Befehle, Bilder
  tools/               flexano-dev.py für Entwickler
  install.sh           einmal ausführen: richtet alles ein
~/.flexano/           DEINE Daten (nie auf GitHub): Einstellungen, Keys, Chats, Gedächtnis, Skills, Arbeitsordner
```
