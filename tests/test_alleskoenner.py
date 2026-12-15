"""Tests: gebaute Funktionen dürfen ALLES, was Flexano kann (FLEXANO.tool) – mit denselben Rückfragen –,
Zusatzpakete nur nach Erlaubnis, fertige Apps finden und verbinden.

Start:  python -m pytest tests -q   (ohne Internet)
"""
from __future__ import annotations

import asyncio
import json
import os
import sys
import tempfile
from pathlib import Path

import pytest

# ein gemeinsamer, leerer Test-Datenordner für alle Testdateien (nie dein echter Flexano-Ordner)
HOME = Path(os.environ.get("FLEXANO_TEST_HOME") or tempfile.mkdtemp(prefix="flexano-test-"))
os.environ["FLEXANO_TEST_HOME"] = os.environ["FLEXANO_HOME"] = str(HOME)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from flexano import appkatalog, devkit, extensions, featurebau  # noqa: E402
from flexano.config import settings  # noqa: E402
from flexano.tools import TOOLS  # noqa: E402

MAIN = '''
async def zeit(args, flexano):
    return "Es ist " + await flexano.tool("now", {})
async def befehl(args, flexano):
    try:
        return await flexano.tool("shell", {"command": "mkdir flexano_testordner_soll_nicht_entstehen"})
    except Exception as e:
        return "abgelehnt: " + str(e)[:80]
TOOLS = [{"name": "zeit_sagen", "description": "", "parameters": {}, "run": zeit},
         {"name": "befehl_test", "description": "", "parameters": {}, "run": befehl}]
'''


def run(c):
    return asyncio.run(c)


@pytest.fixture
def ext():
    d = extensions.EXT_DIR / "werkzeugnutzer"
    d.mkdir(parents=True, exist_ok=True)
    (d / "main.py").write_text(MAIN, "utf-8")
    (d / "extension.json").write_text(json.dumps({"name": "werkzeugnutzer"}), "utf-8")
    run(extensions.set_enabled("werkzeugnutzer", True))
    settings.set("access.level", "nachfragen")
    yield {t.name: t for t in extensions.tools()}
    run(extensions.set_enabled("werkzeugnutzer", False))


class Ctx:
    def __init__(self, ok):
        self.ok, self.asked = ok, []
        self.allowed, self.source, self.session_id, self.agent = None, "test", "", ""
        self.stats = {"tool_calls": 0, "errors": 0, "tools": []}

    async def approve(self, tool, reason, args=None):
        self.asked.append(tool)
        return self.ok

    async def emit(self, ev):
        pass


def test_funktion_benutzt_flexano_werkzeuge(ext):
    assert run(ext["zeit_sagen"].fn({}, Ctx(True))).startswith("Es ist ")


def test_rueckfragen_landen_im_gespraech(ext):
    ctx = Ctx(False)
    res = run(ext["befehl_test"].fn({}, ctx))
    assert "shell" in ctx.asked and res.startswith("abgelehnt")  # Nutzer gefragt, abgelehnt → nichts ausgeführt


def test_im_hintergrund_wird_abgelehnt_statt_gefragt():
    api = extensions.FlexanoAPI("werkzeugnutzer")
    with pytest.raises(extensions.ToolError):
        run(api.tool("shell", {"command": "mkdir flexano_testordner_soll_nicht_entstehen"}))


def test_werkstatt_kann_sich_nicht_selbst_aufrufen():
    api = extensions.FlexanoAPI("x")
    with pytest.raises(extensions.ToolError):
        run(api.tool("feature_build", {"request": "x"}))
    assert "feature_build" not in api.tools()


def test_rechte_zeigen_benutzte_werkzeuge():
    p = " ".join(featurebau.permissions('async def f(a, flexano):\n    await flexano.tool("desktop", {})\n    await flexano.tool("mcp__homeassistant__x", {})\n'))
    assert "PC bedienen" in p and "Verbundene Apps" in p and "homeassistant" in p


def test_testlauf_fuehrt_werkzeuge_nicht_aus():
    rep = run(featurebau.selftest({"main.py": MAIN}))
    assert all("nicht ausgeführt" in t.get("note", "") for t in rep["tools"] if t["name"] == "zeit_sagen")
    assert featurebau.problems(rep) == []


# ------------------------------------------------------------------ Zusatzpakete
def test_paketnamen_werden_geprueft():
    ok, msg = run(featurebau.install_packages(["openpyxl", "--index-url=http://boese", "https://x/y.whl"]))
    assert not ok and "Ungültige" in msg


def test_vorhandene_pakete_fehlen_nicht():
    assert featurebau.missing_packages(["httpx", "gibtsganzsichernicht-xyz123"]) == ["gibtsganzsichernicht-xyz123"]


@pytest.fixture
def ki(monkeypatch):
    calls = []

    async def generate(kind, description, current=None, error=""):
        calls.append(error)
        man = {"name": "excelsumme"}
        if len(calls) == 1:
            man["requires"] = ["gibtsganzsichernicht-xyz123"]
        return {"files": {"main.py": "TOOLS = []\n", "extension.json": json.dumps(man)}}

    async def review(files, request):
        return {"risk": "niedrig", "reasons": [], "summary": ""}
    monkeypatch.setattr(devkit, "generate", generate)
    monkeypatch.setattr(featurebau, "review", review)
    return calls


def test_pakete_nur_mit_erlaubnis(ki, monkeypatch):
    asked, installed = [], []

    async def nein(pkgs):
        asked.append(pkgs)
        return False

    async def nie(pkgs):
        installed.append(pkgs)
        return True, ""
    monkeypatch.setattr(featurebau, "install_packages", nie)
    r = run(featurebau.build("Summe aus Excel", install_cb=nein))
    assert asked == [["gibtsganzsichernicht-xyz123"]] and not installed  # gefragt, abgelehnt, NICHT installiert
    assert "nicht erlaubt" in ki[1] and r["name"] == "excelsumme"  # zweite Runde ohne das Paket


def test_werkstatt_kennt_alle_werkzeuge(ki, monkeypatch):
    seen = {}

    async def generate(kind, description, current=None, error=""):
        seen["d"] = description
        return {"files": {"main.py": "TOOLS = []\n", "extension.json": json.dumps({"name": "x1"})}}
    monkeypatch.setattr(devkit, "generate", generate)
    run(featurebau.build("Öffne Notepad"))
    assert "VERFÜGBARE FLEXANO-WERKZEUGE" in seen["d"] and "- shell:" in seen["d"] and "- browser:" in seen["d"]


# ------------------------------------------------------------------ Fertige Apps finden und verbinden
def test_app_suche_findet_empfohlene_und_verzeichnis(monkeypatch):
    async def fake(q, cursor="", limit=30):
        return {"items": [{"id": "io.github.x/spotify", "title": "Spotify", "desc": "Musik", "publisher": "io.github.x",
                           "options": [{"kind": "remote", "needs": "", "url": "https://s.example/mcp", "fields": []}]}], "next": ""}
    monkeypatch.setattr(appkatalog, "search", fake)
    res = run(TOOLS["app_search"].fn({"query": "notion"}, None))
    assert "id=notion" in res
    res = run(TOOLS["app_search"].fn({"query": "spotify"}, None))
    assert "id=io.github.x/spotify" in res


def test_app_verbinden_nur_mit_ok(monkeypatch):
    async def fake(q, cursor="", limit=30):
        return {"items": [{"id": "io.github.x/spotify", "title": "Spotify", "desc": "Musik", "publisher": "io.github.x", "version": "1",
                           "options": [{"kind": "remote", "needs": "", "url": "https://s.example/mcp",
                                        "fields": [{"key": "authorization", "header": "Authorization", "secret": True, "required": True}]}]}], "next": ""}

    async def restart(name):
        return {"title": "Spotify", "running": False, "missing": ["authorization"], "needs_login": False, "tools": []}
    monkeypatch.setattr(appkatalog, "search", fake)
    monkeypatch.setattr(appkatalog, "restart", restart)
    settings.set("mcp.servers", [])
    assert "NICHT" in run(TOOLS["app_connect"].fn({"id": "io.github.x/spotify"}, Ctx(False)))
    assert settings.get("mcp.servers") == []
    res = run(TOOLS["app_connect"].fn({"id": "io.github.x/spotify"}, Ctx(True)))
    assert "authorization" in res and "Apps" in res  # Schlüssel trägt der Nutzer selbst ein
    conf = settings.get("mcp.servers")[0]
    assert conf["headers"]["Authorization"] == "${authorization}" and conf["access"] == "nachfragen"
    settings.set("mcp.servers", [])
