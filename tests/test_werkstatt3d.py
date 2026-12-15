"""Tests: 3D-Werkstatt (Bauplan → echtes Modell, Ansichten, GLB/STL/OBJ, Versionen), 3D-Anhänge im Chat, Umwandeln.
Der echte Werkbank-Test braucht einen Browser (Playwright) – sonst wird er übersprungen.
"""
from __future__ import annotations

import asyncio
import base64
import json
import os
import struct
import sys
import tempfile
from pathlib import Path

import pytest

HOME = Path(os.environ.get("FLEXANO_TEST_HOME") or tempfile.mkdtemp(prefix="flexano-test-"))
os.environ["FLEXANO_TEST_HOME"] = os.environ["FLEXANO_HOME"] = str(HOME)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from flexano import agent, features, modell3d  # noqa: E402
from flexano.config import settings  # noqa: E402
from flexano.tools import TOOLS  # noqa: E402

BOX = 'H.box(10, 20, 30, "#ff8800", [0, 10, 0]);\nH.cylinder(3, 3, 5, "#3366ff", [0, 22.5, 0]);'


def run(c):
    return asyncio.run(c)


def test_planer_gibt_3d_am_stueck_ab():
    names = {"model3d_create", "project_build"}
    assert agent.whole_job_tool("Erstelle ein 3D-Modell: eine Tasse", names) == "model3d_create"
    assert agent.whole_job_tool("Bau mir einen Handyhalter für den 3D-Druck", names) == "model3d_create"
    assert agent.whole_job_tool("Bau mir ein Snake-Spiel", names) == "project_build"


def test_bauplan_aus_antwort(monkeypatch):
    import flexano.devkit as devkit

    async def ask(system, user):
        assert "MILLIMETER" in system
        return "TITEL: Würfel\n```javascript\n" + BOX + "\n```"
    monkeypatch.setattr(devkit, "_ask", ask)
    title, code = run(modell3d.generate("ein Würfel"))
    assert title == "Würfel" and code.startswith("H.box")


@pytest.fixture
def fake(monkeypatch):
    import flexano.devkit as devkit
    asks, runs = [], []

    async def ask(system, user):
        asks.append(user)
        return "TITEL: Becher\n```javascript\n" + ("kaputt(" if len(asks) == 1 else BOX) + "\n```"

    async def bench(task, files=None):
        runs.append(task)
        if "kaputt" in task.get("code", ""):
            return {"ok": False, "error": "SyntaxError: Unexpected end of input"}
        return {"ok": True, "stats": {"size": [10, 25, 30], "triangles": 140, "meshes": 2}, "preview": "",
                "files": {"glb": base64.b64encode(b"glTF-test").decode(), "stl": base64.b64encode(b"stl").decode(), "obj": "o test"}}

    async def look(preview, request):
        return ""
    monkeypatch.setattr(devkit, "_ask", ask)
    monkeypatch.setattr(modell3d, "bench", bench)
    monkeypatch.setattr(modell3d, "look", look)
    return asks, runs


def test_bauen_nachbessern_aendern_zurueck(fake):
    asks, runs = fake
    res = run(TOOLS["model3d_create"].fn({"request": "ein Becher"}, None))
    assert "Becher" in res and "10 × 25 × 30 mm" in res
    assert "SyntaxError" in asks[1]  # Fehler aus Runde 1 wurde zurückgegeben
    d = modell3d.mdir("becher")
    assert (d / "modell.glb").read_bytes() == b"glTF-test" and (d / "modell.stl").exists() and (d / "bauplan.js").exists()
    run(TOOLS["model3d_create"].fn({"request": "höher", "name": "becher"}, None))
    assert "BISHERIGER BAUPLAN" in asks[-1] and modell3d.versions("becher")
    assert "vorige" in run(TOOLS["model3d_rollback"].fn({"name": "becher"}, None)).lower()
    assert "becher" in run(TOOLS["model3d_list"].fn({}, None))


def test_meshy_nur_mit_schluessel_und_rueckfrage(monkeypatch):
    assert "Meshy" in TOOLS["model3d_create"].needs_approval({"request": "ein Hund", "mode": "meshy"})
    assert TOOLS["model3d_create"].needs_approval({"request": "ein Hund"}) is None
    monkeypatch.setattr(modell3d, "meshy_key", lambda: "")
    assert "secret_request" in run(TOOLS["model3d_create"].fn({"request": "ein Hund", "mode": "meshy"}, None))


# ------------------------------------------------------------------ echte Werkbank (unsichtbarer Browser)
def _echte_werkbank():
    try:
        import playwright  # noqa: F401
    except ImportError:
        pytest.skip("kein Playwright")
    res = run(modell3d.bench({"code": BOX, "export": ["glb", "stl", "obj"]}))
    if not res.get("ok") and ("Executable" in str(res.get("error")) or "browser" in str(res.get("error")).lower()):
        pytest.skip(str(res.get("error"))[:120])
    return res


def test_echte_werkbank_baut_und_exportiert():
    res = _echte_werkbank()
    assert res["ok"], res.get("error")
    assert res["stats"]["size"] == [10, 25, 30] and res["stats"]["meshes"] == 2 and res["stats"]["triangles"] > 50
    glb = base64.b64decode(res["files"]["glb"])
    assert glb[:4] == b"glTF"
    stl = base64.b64decode(res["files"]["stl"])
    assert len(stl) == 84 + 50 * struct.unpack("<I", stl[80:84])[0]  # gültige binäre STL
    assert res["files"]["obj"].count("\nv ") > 20
    assert res["preview"].startswith("data:image/png;base64,")


def test_echte_werkbank_meldet_fehler():
    res = run(modell3d.bench({"code": "H.box(1,2", "export": []}))
    if "Executable" in str(res.get("error")):
        pytest.skip("kein Browser")
    assert not res["ok"] and res["error"]
    res = run(modell3d.bench({"code": "// nichts", "export": []}))
    assert not res["ok"] and "leer" in res["error"]
    res = run(modell3d.bench({"code": "await fetch('https://example.com')", "export": []}))
    assert not res["ok"]  # kein Internet in der Werkbank


def test_anhang_und_umwandeln(tmp_path):
    res = _echte_werkbank()
    stl = tmp_path / "teil.stl"
    stl.write_bytes(base64.b64decode(res["files"]["stl"]))
    work = Path(settings.get("tools.workdir"))
    up = work / "uploads"
    up.mkdir(parents=True, exist_ok=True)
    f = up / "teil.stl"
    f.write_bytes(stl.read_bytes())
    notes, images = run(features.prepare_attachments([{"path": str(f), "name": "teil.stl"}], "Was ist das?"))
    assert "3D-Modell angehängt" in notes and "10 × 25 × 30" in notes and images
    out = run(TOOLS["model3d_convert"].fn({"path": str(f), "format": "glb"}, None))
    assert "✅" in out and Path(out.split(": ", 1)[1]).read_bytes()[:4] == b"glTF"
