"""Tests für die Feature-Werkstatt: bauen → testen → nachbessern → Freigabe → live ohne Neustart → zurück.

Start:  python -m pytest tests -q   (ohne Internet; die KI wird nachgebaut)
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

from flexano import devkit, extensions, featurebau  # noqa: E402

GUT = '''
TOOLS = [{"name": "verdoppeln", "description": "Verdoppelt eine Zahl",
          "parameters": {"type": "object", "properties": {"zahl": {"type": "integer"}}, "required": ["zahl"]},
          "run": lambda args: str(args["zahl"] * 2)}]
'''
KAPUTT = GUT.replace('args["zahl"] * 2', 'args["zahll"] * 2')  # Tippfehler → KeyError beim Test
MANIFEST = json.dumps({"name": "rechner", "title": "Rechner", "description": "Verdoppelt Zahlen"})


def run(c):
    return asyncio.run(c)


# ------------------------------------------------------------------ Was darf die Funktion?
def test_rechte_werden_erkannt():
    p = featurebau.permissions("import subprocess\nimport httpx\nfrom pathlib import Path\nPath('x').write_text('y')\nasync def run(f):\n    pass\n"
                               "def after_answer(a, i):\n    return a\n")
    text = " ".join(p)
    assert "Internet" in text and "Programme starten" in text and "Dateien" in text and "Hintergrund" in text and "mitlesen" in text


def test_harmlose_funktion():
    assert featurebau.permissions(GUT) == ["✅ Nichts Besonderes (nur rechnen/Text)"]


# ------------------------------------------------------------------ Abgeschotteter Testlauf
def test_testlauf_ruft_werkzeuge_auf():
    rep = run(featurebau.selftest({"main.py": GUT, "extension.json": MANIFEST}))
    assert rep["tools"][0]["ok"] and rep["tools"][0]["result"] == "4"
    assert featurebau.problems(rep) == []


def test_testlauf_findet_fehler_mit_zeile():
    rep = run(featurebau.selftest({"main.py": KAPUTT}))
    probs = featurebau.problems(rep)
    assert probs and "KeyError" in probs[0] and "Zeile" in probs[0]


def test_testlauf_findet_ladefehler():
    rep = run(featurebau.selftest({"main.py": "import gibtsnicht_xyz\n"}))
    assert "ModuleNotFoundError" in rep["load"]


def test_testlauf_sperrt_gefaehrliches(tmp_path):
    ziel = tmp_path / "darf_nicht_entstehen.txt"
    code = f'''
import subprocess
from pathlib import Path
def schreiben(a):
    Path({str(ziel)!r}).write_text("x")
    return "geschrieben"
def starten(a):
    subprocess.run(["cmd", "/c", "echo hi"])
    return "gestartet"
async def netz(a, flexano):
    await flexano.http.get("https://example.com")
    return "geladen"
TOOLS = [{{"name": "schreiben", "description": "", "parameters": {{}}, "run": schreiben}},
         {{"name": "starten", "description": "", "parameters": {{}}, "run": starten}},
         {{"name": "netz", "description": "", "parameters": {{}}, "run": netz}}]
'''
    rep = run(featurebau.selftest({"main.py": code}))
    assert not ziel.exists()  # wirklich nichts außerhalb des Testordners geschrieben
    notes = {t["name"]: t.get("note", "") for t in rep["tools"]}
    assert all("gesperrt" in notes[n] for n in ("schreiben", "starten", "netz")), rep
    assert featurebau.problems(rep) == []  # gesperrt ist kein Programmfehler


def test_testlauf_haengt_nicht_ewig():
    code = 'import time\nTOOLS=[{"name":"schlaf","description":"","parameters":{},"run":lambda a: time.sleep(60)}]\n'
    rep = run(featurebau.selftest({"main.py": code}))
    assert any("hängt" in t.get("error", "") for t in rep["tools"])


# ------------------------------------------------------------------ Bauen mit Nachbessern
@pytest.fixture
def ki(monkeypatch):
    calls = []

    async def generate(kind, description, current=None, error=""):
        calls.append({"current": current, "error": error})
        code = KAPUTT if len(calls) == 1 else GUT  # erster Versuch fehlerhaft, zweiter richtig
        return {"files": {"main.py": code, "extension.json": MANIFEST}}

    async def review(files, request):
        return {"risk": "niedrig", "reasons": [], "summary": "Verdoppelt Zahlen."}
    monkeypatch.setattr(devkit, "generate", generate)
    monkeypatch.setattr(featurebau, "review", review)
    for n in ("rechner",):
        if extensions.enabled(n):
            run(extensions.set_enabled(n, False))
        import shutil
        shutil.rmtree(extensions.EXT_DIR / n, ignore_errors=True)
    return calls


def test_baut_und_bessert_selbst_nach(ki):
    r = run(featurebau.build("Verdopple Zahlen"))
    assert r["ok"] and r["name"] == "rechner" and len(ki) == 2
    assert "KeyError" in ki[1]["error"]  # der Fehler aus Runde 1 ging zurück an die KI
    assert extensions.pending("rechner") and not extensions.enabled("rechner")  # gebaut, aber noch AUS


class Ctx:
    def __init__(self, ok):
        self.ok, self.asked = ok, []

    async def approve(self, tool, reason, args=None):
        self.asked.append(reason)
        return self.ok

    async def emit(self, ev):
        pass


def test_nach_freigabe_sofort_live(ki):
    from flexano.tools import TOOLS
    ctx = Ctx(True)
    text = run(TOOLS["feature_build"].fn({"request": "Verdopple Zahlen"}, ctx))
    assert "Eingeschaltet" in text and ctx.asked
    assert extensions.enabled("rechner") and extensions.LOADED["rechner"]["module"]
    assert any(t.name == "verdoppeln" for t in extensions.tools())  # ohne Neustart verfügbar
    run(extensions.set_enabled("rechner", False))


def test_ohne_freigabe_bleibt_es_aus(ki):
    from flexano.tools import TOOLS
    text = run(TOOLS["feature_build"].fn({"request": "Verdopple Zahlen"}, Ctx(False)))
    assert "Noch nicht eingeschaltet" in text and not extensions.enabled("rechner")


def test_aenderung_fasst_laufende_version_erst_nach_ok_an(ki, monkeypatch):
    from flexano.tools import TOOLS
    run(TOOLS["feature_build"].fn({"request": "Verdopple Zahlen"}, Ctx(True)))  # Version 1 läuft
    live = (extensions.EXT_DIR / "rechner" / "main.py").read_text("utf-8")

    async def gen2(kind, description, current=None, error=""):
        assert current and "verdoppeln" in current["main.py"]  # Änderung baut auf dem Vorhandenen auf
        return {"files": {"main.py": GUT.replace("* 2", "* 3").replace("Verdoppelt", "Verdreifacht"), "extension.json": MANIFEST}}
    monkeypatch.setattr(devkit, "generate", gen2)
    text = run(TOOLS["feature_build"].fn({"request": "Mach dreifach draus", "name": "rechner"}, Ctx(False)))
    assert "bleibt" in text
    assert (extensions.EXT_DIR / "rechner" / "main.py").read_text("utf-8") == live  # unberührt
    assert not (extensions.EXT_DIR / "rechner" / featurebau.DRAFT).exists()

    run(TOOLS["feature_build"].fn({"request": "Mach dreifach draus", "name": "rechner"}, Ctx(True)))
    assert "* 3" in (extensions.EXT_DIR / "rechner" / "main.py").read_text("utf-8")
    assert featurebau.versions("rechner")  # alte Version gesichert
    msg = run(featurebau.rollback("rechner"))
    assert "wieder auf dem Stand" in msg and (extensions.EXT_DIR / "rechner" / "main.py").read_text("utf-8") == live
    run(extensions.set_enabled("rechner", False))


def test_rote_sicherheitspruefung_schaltet_nicht_ein(ki, monkeypatch):
    from flexano.tools import TOOLS

    async def rot(files, request):
        return {"risk": "hoch", "reasons": ["schickt Daten weg"], "summary": ""}
    monkeypatch.setattr(featurebau, "review", rot)
    ctx = Ctx(True)
    text = run(TOOLS["feature_build"].fn({"request": "x"}, ctx))
    assert "ROT" in text and not ctx.asked and not extensions.enabled("rechner")
