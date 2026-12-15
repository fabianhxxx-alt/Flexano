---
name: eigenes-werkzeug-erstellen
description: Wenn der Nutzer ein eigenes Flexano-Werkzeug (Plugin) erstellen möchte,
  das eine API abfragt oder Daten verarbeitet und per tool_create registriert wird.
version: 1.0.0
metadata:
  flexano:
    created_by: auto
    updated: 2026-11-03 13:21
    tags: []
---

## Wann benutzen
- Du möchtest eine wiederverwendbare Funktion als eigenes Flexano-Werkzeug (Plugin) bereitstellen.
- Die Funktion ruft eine externe HTTP-API ab, transformiert Daten oder führt eine lokale Berechnung durch.
- Das Werkzeug soll später über `tool_create` registriert und im Dashboard freigegeben werden.
- Du willst nur die Python-Standardbibliothek nutzen (z. B. `urllib`, `json`), ohne zusätzliche Abhängigkeiten.

## Schritte
1. **Anforderungen klären**  
   - Welche Eingabeparameter braucht das Tool? (z. B. `von`, `nach`)  
   - Welche API-Endpunkte werden aufgerufen? (Basis-URL, Query-Parameter)  
   - Welches Ausgabeformat wird erwartet? (JSON-Objekt mit definierten Feldern)

2. **Python-Implementierung schreiben**  
   - Erstelle eine Funktion `run(params: dict) -> dict`, die:
     - Parameter validiert (`params.get("von")`, `params.get("nach")`).
     - Die Request-URL baut (z. B. `f"https://api.example.com/latest?base={von}&symbols={nach}"`).
     - Mit `urllib.request.urlopen` den Request ausführt (Timeout setzen!).
     - Die Antwort als JSON parst (`json.load`).
     - Ein einheitliches Ergebnis-Dict zurückgibt (z. B. `{"rate": 1.12, "date": "2026-11-02", "base": "EUR", "target": "USD"}`).
   - Fehlerbehandlung: `try/except` für Netzwerkfehler, HTTP-Fehlercodes, JSON-Parsing-Fehler → gebe ein Dict mit `"error": "..."` zurück.

3. **Tool per `tool_create` registrieren**  
   - Rufe `tool_create` mit folgenden Feldern auf:
     - `name`: eindeutiger Plugin-Name (z. B. `plugin_wechselkurs`).
     - `description`: Kurzbeschreibung für das Dashboard.
     - `parameters`: JSON-Schema der Eingabeparameter (Typ `object`, `properties`, `required`).
     - `code`: Der komplette Python-Code als String (inkl. `def run(params): …`).
   - Beispiel-Aufruf:
     ```json
     {
       "name": "plugin_wechselkurs",
       "description": "Aktueller Wechselkurs zwischen zwei Währungen via Frankfurter API",
       "parameters": {
         "type": "object",
         "properties": {
           "von": {"type": "string", "description": "Basiswährung (ISO-Code)"},
           "nach": {"type": "string", "description": "Zielwährung (ISO-Code)"}
         },
         "required": ["von", "nach"]
       },
       "code": "import urllib.request, json\n\ndef run(params):\n    von = params.get('von', '').upper()\n    nach = params.get('nach', '').upper()\n    if not von or not nach:\n        return {'error': 'Parameter von und nach sind erforderlich'}\n    url = f'https://api.frankfurter.dev/v1/latest?base={von}&symbols={nach}'\n    try:\n        with urllib.request.urlopen(url, timeout=10) as resp:\n            data = json.load(resp)\n        rate = data.get('rates', {}).get(nach)\n        if rate is None:\n            return {'error': f'Kein Kurs für {nach} gefunden'}\n        return {\n            'rate': rate,\n            'date': data.get('date'),\n            'base': von,\n            'target': nach\n        }\n    except Exception as e:\n        return {'error': str(e)}"
     }
     ```

4. **Im Dashboard freigeben**  
   - Öffne „Werkzeuge → Eigene Werkzeuge“.
   - Suche das neu erstellte Tool (`plugin_wechselkurs`) und klicke auf **Freigeben / Aktivieren**.

5. **Tool testen**  
   - Rufe das Tool über die Flexano-Oberfläche oder per `tool_call` auf:
     ```json
     {"von": "EUR", "nach": "USD"}
     ```
   - Prüfe, ob die Rückgabe dem erwarteten Schema entspricht.

## Fallstricke
- **Timeouts vergessen** → `urllib.request.urlopen(..., timeout=10)` setzen, damit das Tool nicht ewig hängt.
- **Fehlerbehandlung unvollständig** → Netzwerkfehler, HTTP 4xx/5xx, leere/ungültige JSON-Antworten abfangen und saubere Fehlermeldungen zurückgeben.
- **Parameter-Validierung** → Prüfe Pflichtfelder und erlaubte Werte (z. B. ISO-Währungscodes) vor dem Request.
- **Encoding/Decoding** → `json.load(resp)` liest direkt vom Response-Stream; bei Nicht-UTF-8-Antworten `resp.read().decode('utf-8')` nutzen.
- **Registrierungsschlüssel** → `name` muss eindeutig sein; bei Namenskonflikten wird das alte Tool überschrieben.
- **Dashboard-Freigabe** → Erst nach dem Aktivieren im Dashboard ist das Tool für `tool_call` nutzbar.

## Prüfen
- [ ] Funktion `run(params)` existiert und gibt immer ein Dict zurück.
- [ ] Alle Pfade (Erfolg, Fehler, Validierung) liefern konsistente Keys (`rate`, `date`, `base`, `target` bzw. `error`).
- [ ] `tool_create` wurde mit korrektem JSON-Schema und escapetem Code-String aufgerufen.
- [ ] Tool erscheint unter „Eigene Werkzeuge“ und ist **aktiviert**.
- [ ] Testaufruf `{"von": "EUR", "nach": "USD"}` liefert plausiblen Kurs und Datum.
- [ ] Edge-Cases getestet: ungültige Währungscodes, fehlende Parameter, API-Ausfall.
