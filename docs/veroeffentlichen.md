# Neue Version veröffentlichen (für den Betreuer)

1. Änderungen machen und testen (`flexano doctor`, Dashboard durchklicken).
2. Versionsnummer erhöhen: `flexano/__init__.py` → `__version__ = "1.0.1"`
   (1.0.**1** = Fehlerbehebung · 1.**1**.0 = neue Funktionen · **2**.0.0 = große Umstellung)
3. In `CHANGELOG.md` oben eintragen, was neu ist.
4. Hochladen und markieren:
   ```bash
   git add -A
   git commit -m "Flexano 1.0.1: …"
   git tag v1.0.1
   git push && git push --tags
   ```
5. Auf GitHub: **Releases → Draft a new release** → Tag `v1.0.1` wählen → Text aus dem CHANGELOG einfügen → **Publish**.

Ab dann sehen alle Nutzer (Kanal „stabil“) innerhalb eines Tages „Update verfügbar“ und können mit einem Klick
oder `flexano update` aktualisieren – ihre Daten bleiben erhalten, vorher wird automatisch gesichert.
Tester mit Kanal „neueste“ bekommen jede Änderung auf `main` sofort.
