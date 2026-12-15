# Sicherheit

Flexano läuft auf deinem eigenen Rechner und kann – je nach Rechten, die du vergibst – Programme starten, Dateien
lesen und den PC bedienen. Deshalb nehmen wir Sicherheitslücken ernst.

## Lücke melden

Bitte **nicht** als öffentliches Issue. Stattdessen auf GitHub unter **Security → Report a vulnerability**
(„Sicherheitslücke privat melden“) – das sieht nur der Betreuer. Beschreibe kurz, was passiert und wie man es nachstellt.
Du bekommst so schnell wie möglich eine Antwort; behoben wird in der nächsten Version.

## Gut zu wissen

- Das Dashboard ist standardmäßig nur auf diesem PC erreichbar (`127.0.0.1`). Im Heimnetz oder unterwegs geht es
  nur mit Passwort (Einstellungen → Server) – ohne Passwort ist der Zugriff von außen gesperrt.
- Am eigenen PC braucht das Dashboard kein Login. Damit fremde Webseiten das nicht ausnutzen können, antwortet Flexano
  ohne Login nur unter `localhost`, IP-Adressen, `*.local` und Namen, die du freigibst, und blockiert Anfragen von
  fremden Webseiten (Sec-Fetch-Site/Origin).
- **Fremde Inhalte (Webseiten, E-Mails) können versteckte Anweisungen enthalten** („Prompt-Injection“). Flexano
  markiert sie als Daten und fragt nach dem Lesen solcher Inhalte vor Programmen und Python-Code nach. Der Modus
  „Voll“ bleibt trotzdem ein Risiko: Nutze ihn nur, wenn du weißt, was Flexano gerade liest.
- Binde Tresor-Einträge an Webseiten („Nur auf diesen Webseiten“), dann werden sie nirgendwo sonst eingesetzt.
- Keys und Tresor liegen verschlüsselt bzw. nur für dich lesbar in `~/.flexano` und kommen nie ins Repository oder in Sicherungen.
- Was Flexano am PC darf, legst du selbst fest („Nachfragen“, „Klug“, „Voll“, „Nur lesen“).
- **Apps** (Home Assistant & Co.) bekommen eigene Rechte: „Steuern“, „Vor Änderungen fragen“ (Standard) oder „Nur lesen“.
  Hat Flexano vorher fremde Inhalte aus einer anderen Quelle gelesen (Webseite, E-Mail, andere App), fragt es vor jeder
  verändernden App-Aktion nach – auch bei „Steuern“ und „Voll“. Apps aus dem öffentlichen MCP-Verzeichnis sind nicht von
  Flexano geprüft und laufen mit deinen Rechten: Installiere nur, was du kennst. Ihre Token liegen im Schlüsselspeicher.

---

**English:** Please report security issues privately via **Security → Report a vulnerability** on GitHub, not as a public issue.
