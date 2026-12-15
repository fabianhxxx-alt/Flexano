"""Das Dashboard-Skript: app.js (Grundlagen) + web/js/*.js (Bereiche), in fester Reihenfolge zu EINEM Skript verbunden.

Die Teile sind normale Skripte mit gemeinsamen Namen – zusammengesetzt verhalten sie sich genau wie eine große Datei.
"""
from __future__ import annotations

from pathlib import Path

WEB = Path(__file__).parent / "web"


def js_files() -> list[Path]:
    return [WEB / "app.js"] + sorted((WEB / "js").glob("*.js"))


def js_bundle() -> str:
    return "\n".join(f.read_text("utf-8") for f in js_files())
