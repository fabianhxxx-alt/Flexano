---
name: programm-schreiben-und-testen
description: Wenn der Nutzer ein Skript oder Programm in einer Sprache (z. B. Python,
  Bash) erstellen, ausführen und die Ausgabe sehen möchte.
version: 1.0.0
metadata:
  flexano:
    created_by: auto
    updated: 2026-11-03 12:59
    tags: []
---

## Wann benutzen
Dieser Skill wird angewendet, wenn der Nutzer ein Skript oder Programm in einer gängigen Skriptsprache (z. B. Python, Bash, Node.js) erstellen, ausführen und die direkte Ausgabe sehen möchte. Typische Szenarien sind schnelle Prototypen, Automatisierungsaufgaben, Datenkonvertierung oder Demonstrationen von Algorithmen.

## Schritte
1. **Datei anlegen**  
   Werkzeug: `write_file`  
   Parameter: `path` (z. B. `skript.py`), `content` (vollständiger Quellcode).  
   Tipp: Shebang (`#!/usr/bin/env python3`) und Encoding (`# -*- coding: utf-8 -*-`) nicht vergessen.

2. **Ausführbar machen (nur bei Bash/Shell-Skripten nötig)**  
   Werkzeug: `shell`  
   Befehl: `chmod +x <dateiname>`

3. **Skript ausführen**  
   Werkzeug: `shell`  
   Befehl: `<interpreter> <dateiname>` (z. B. `python3 skript.py` oder `./skript.sh`)

4. **Ausgabe prüfen**  
   Werkzeug: `read_file` (falls Ausgabe in Datei umgeleitet) oder direkt die `shell`-Rückgabe lesen.  
   Bei Fehlern: Traceback/Fehlermeldung analysieren.

5. **Iterieren (optional)**  
   Bei Fehlern oder Änderungswünschen: `write_file` (überschreiben) → `shell` (neu ausführen) → Ausgabe prüfen.

## Fallstricke
- **Fehlende Ausführungsrechte** bei Shell-Skripten (`chmod +x` vergessen).  
- **Falscher Interpreter** im Shebang oder beim Aufruf (z. B. `python` statt `python3`).  
- **Pfadprobleme**: Skript liegt nicht im aktuellen Arbeitsverzeichnis → absoluten/relativen Pfad angeben.  
- **Encoding-Probleme** bei Umlauten/Sonderzeichen → Datei als UTF-8 speichern und ggf. `PYTHONIOENCODING=utf-8` setzen.  
- **Unbehandelte Exceptions** führen zu Abbruch ohne sichtbare Ausgabe → `try/except` oder `set -e` (Bash) nutzen.  
- **Lange Laufzeiten / Endlosschleifen** → Timeouts oder `Ctrl+C` einplanen.

## Prüfen
- **Exit-Code** prüfen (`echo $?` nach `shell`): `0` = Erfolg, `≠0` = Fehler.  
- **Erwartete Ausgabe** mit tatsächlicher Ausgabe vergleichen (z. B. Tabellenformat, Zeilenanzahl, Wertebereich).  
- **Fehlerausgabe (stderr)** separat betrachten – sie erscheint oft nicht in stdout.  
- **Linter/Formatter** (optional) vorab laufen lassen: `python3 -m py_compile skript.py`, `shellcheck skript.sh`.  
- **Aufräumen**: Temporäre Dateien nach Test löschen, falls nicht benötigt.
