"""Gemeinsame Test-Einstellungen: Die Tests prüfen deutsche Meldungen – unabhängig von der Systemsprache
(z. B. englisches Windows auf GitHub). Wer bewusst eine andere Sprache testen will, setzt FLEXANO_LANG selbst."""
import os

os.environ.setdefault("FLEXANO_LANG", "de")
