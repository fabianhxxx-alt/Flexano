"""Tests: Zugriffsstufen am Chat – Komplett geschützt · Nur lesen · Nachfragen · Bearbeiten, nichts löschen · Auto · Voller Zugriff."""
from __future__ import annotations

import asyncio
import os
import sys
import tempfile
from pathlib import Path

import pytest

HOME = Path(os.environ.get("FLEXANO_TEST_HOME") or tempfile.mkdtemp(prefix="flexano-test-"))
os.environ["FLEXANO_TEST_HOME"] = os.environ["FLEXANO_HOME"] = str(HOME)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from flexano import agent  # noqa: E402
from flexano.config import settings  # noqa: E402
from flexano.tools import Ctx, access_check, deletes, run_tool  # noqa: E402


def run(c):
    return asyncio.run(c)


@pytest.fixture
def stufe():
    old = settings.get("access.level")

    def setze(v):
        settings.set("access.level", v)
    yield setze
    settings.set("access.level", old or "nachfragen")


def ctx(ok):
    asked = []

    async def emit(ev):
        pass

    async def approve(tool, reason, args=None):
        asked.append(tool)
        return ok
    c = Ctx(emit=emit, approve=approve, source="test")
    c.asked = asked
    return c


@pytest.mark.parametrize("name,args", [
    ("shell", {"command": "rm -rf ordner"}), ("shell", {"command": "Remove-Item x.txt -Recurse"}), ("shell", {"command": "del /q *.tmp"}),
    ("shell", {"command": "git clean -fd"}), ("shell", {"command": "Get-ChildItem *.log | ri"}), ("shell", {"command": "format D:"}),
    ("python", {"code": "import shutil\nshutil.rmtree('x')"}), ("python", {"code": "Path('a.txt').unlink()"}),
    ("python", {"code": "cur.execute('DELETE FROM kunden')"}), ("ssh", {"action": "run", "command": "rm backup.tar"}),
    ("adb", {"action": "uninstall", "target": "netflix"}), ("http_request", {"url": "x", "method": "DELETE"}),
    ("mcp__notion__notion-delete-page", {}), ("mcp__github__delete_file", {}),
])
def test_loeschen_wird_erkannt(name, args):
    assert deletes(name, args)


@pytest.mark.parametrize("name,args", [
    ("shell", {"command": "mkdir neu && copy a.txt neu"}), ("shell", {"command": "npm run format"}), ("shell", {"command": "git status"}),
    ("shell", {"command": "type delete_me.txt"}), ("python", {"code": "print('remove duplicates')"}), ("http_request", {"url": "x"}),
    ("mcp__homeassistant__HassTurnOff", {}), ("ssh", {"action": "test"}), ("write_file", {"path": "a.txt", "content": "rm -rf"}),
])
def test_normales_ist_kein_loeschen(name, args):
    assert not deletes(name, args)


def test_nichts_loeschen_sperrt_nur_loeschen(stufe):
    stufe("ohne_loeschen")
    assert "nichts löschen" in access_check("shell", {"command": "rm -rf x"})[0]
    assert not access_check("shell", {"command": "mkdir x"})[0]
    stufe("voll")
    assert not access_check("shell", {"command": "rm -rf x"})[0]  # nur diese Stufe sperrt es


def test_bearbeiten_ohne_nachfrage_anderes_mit(stufe):
    stufe("ohne_loeschen")
    work = Path(settings.get("tools.workdir"))
    c = ctx(False)
    res, err = run(run_tool("write_file", {"path": str(work / "zugriff-test.txt"), "content": "hallo"}, c))
    assert not err and (work / "zugriff-test.txt").read_text("utf-8") == "hallo" and "write_file" not in c.asked
    res, err = run(run_tool("shell", {"command": "pip install requests"}, c))
    assert "shell" in c.asked and "NICHT erlaubt" in res  # Befehle werden weiter gefragt
    res, err = run(run_tool("shell", {"command": "del zugriff-test.txt"}, ctx(True)))
    assert err and "Gesperrt" in res and (work / "zugriff-test.txt").exists()  # Löschen gesperrt, auch mit Ja


def test_komplett_geschuetzt_und_nur_lesen(stufe):
    stufe("aus")
    assert access_check("write_file", {"path": "a.txt"})[0] and access_check("ssh", {"action": "run"})[0]
    stufe("nur_lesen")
    assert access_check("shell", {"command": "dir"})[0] and not access_check("read_file", {"path": "a.txt"})[0]


def test_ki_kennt_die_stufe(stufe):
    stufe("ohne_loeschen")
    assert "NICHTS LÖSCHEN" in agent.build_system("hallo", None, False, [])
    stufe("aus")
    assert "KOMPLETT GESCHÜTZT" in agent.build_system("hallo", None, False, [])
