"""Design-Regeln der Oberfläche, die nie wieder kaputtgehen sollen.

- Keine System-Dialoge (confirm/prompt/alert): die sehen je nach Betriebssystem grau/eckig aus → fxConfirm/fxPrompt/fxChoose.
- Jedes Dropdown bekommt die Flexano-Optik (fxEnhance), jedes Datums-/Uhrzeitfeld den Flexano-Kalender (fxDateEnhance)
  – geprüft live in tools/ui_check.py.
"""
from __future__ import annotations

import re
from pathlib import Path

WEB = Path(__file__).resolve().parent.parent / "flexano" / "web"


def _js() -> str:
    """Das ganze Dashboard-Skript (app.js + js/*.js)."""
    return "\n".join(f.read_text("utf-8") for f in [WEB / "app.js", *sorted((WEB / "js").glob("*.js"))])


def _code(f: str) -> str:
    return _js() if f == "app.js" else (WEB / f).read_text("utf-8")


def test_keine_system_dialoge():
    for f in ("app.js", "index.html"):
        code = _code(f)
        hits = [m.group(0) for m in re.finditer(r"(?<![\w.$])(?:window\.)?(confirm|prompt|alert)\(", code)]
        assert not hits, f"{f}: System-Dialog benutzt – bitte fxConfirm/fxPrompt nehmen: {hits[:3]}"


def test_dropdown_baukasten_ist_da():
    js, html = _js(), (WEB / "index.html").read_text("utf-8")
    assert "function fxEnhance" in js and "MutationObserver" in js
    assert ".fxpop{" in html and "border-radius:14px" in html.split(".fxpop{", 1)[1].split("}", 1)[0]


def test_kalender_baukasten_ist_da():
    js, html = _js(), (WEB / "index.html").read_text("utf-8")
    assert "function fxDateEnhance" in js and 'input[type="date"]' in js and 'input[type="datetime-local"]' in js
    assert "input.fx-hidden" in html and ".fxday{" in html and ".fxtime{" in html


def test_keine_monats_oder_wochenfelder():
    """month/week kann der Flexano-Kalender (noch) nicht – also gar nicht erst benutzen."""
    for f in ("app.js", "index.html"):
        code = _code(f)
        assert not re.search(r"""type=["']?(month|week)""", code), f"{f}: type=month/week gefunden"


def test_hintergrund_ergebnis_spricht_nur_das_fragende_geraet():
    """Fragt man am Handy, darf der PC zu Hause nicht plötzlich losreden (nur das Gerät mit derselben Sprech-Sitzung)."""
    js = _js()
    assert "if (!inVoice || !VSID || ev.voice_session !== VSID)" in js
    assert "window.FlexanoTTS" in js and "NATIVE_TTS?.stop()" in js
