"""Tests: Handy-Widgets – fertige Inhalte, eigene Widgets (nur lesend!), Zwischenspeicher, Schnittstellen.

Start:  python -m pytest tests -q   (ohne Internet)
"""
from __future__ import annotations

import asyncio
import os
import sys
import tempfile
from datetime import datetime, timedelta
from pathlib import Path

import pytest

HOME = Path(os.environ.get("FLEXANO_TEST_HOME") or tempfile.mkdtemp(prefix="flexano-test-"))
os.environ["FLEXANO_TEST_HOME"] = os.environ["FLEXANO_HOME"] = str(HOME)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from fastapi.testclient import TestClient  # noqa: E402

from flexano import kalender, server, store, widgets  # noqa: E402
from flexano.config import settings  # noqa: E402
from flexano.features import todo_add, todo_delete  # noqa: E402
from flexano.tools import S, TOOLS, tool  # noqa: E402

CALLS = []


@tool("test_kurs", "apps", "Test: liefert einen Kurs", {"waehrung": S("Währung")}, [])
async def _kurs(a, ctx):
    CALLS.append(a)
    return f"Kurs {a.get('waehrung', 'BTC')}: 42.000 €"


def run(c):
    return asyncio.run(c)


@pytest.fixture(autouse=True)
def frisch():
    settings.set("handy.widgets", [])
    CALLS.clear()
    en = settings.get("tools.enabled") or []
    if "apps" not in en:
        settings.set("tools.enabled", en + ["apps"])
    yield
    settings.set("handy.widgets", [])
    for e in store.q("SELECT id FROM events WHERE source='widget-test'"):
        kalender.delete(e["id"])


def test_fertige_widgets():
    in1h = (datetime.now() + timedelta(minutes=30))
    if in1h.date() == datetime.now().date():
        kalender.save({"title": "Zahnarzt", "start": in1h.strftime("%Y-%m-%d %H:%M"), "source": "widget-test"})
    tid = todo_add("Steuer machen")
    tag = widgets.builtin("tag")
    assert tag["action"] == "/#home" and any("Aufgabe" in z for z in tag["lines"])
    assert any("Steuer machen" in z for z in widgets.builtin("aufgaben")["lines"])
    assert widgets.builtin("termine")["lines"] and widgets.builtin("nachrichten")["lines"]
    todo_delete(tid)


def test_nur_lesende_quellen():
    assert widgets.check_source("shell", {"command": "dir"})
    assert widgets.check_source("write_file", {"path": "x", "content": "y"})
    assert widgets.check_source("calendar", {"action": "add", "title": "x", "start": "2030-01-01"})  # schreibt → gesperrt
    assert widgets.check_source("calendar", {"action": "delete", "id": "x"})
    assert widgets.check_source("gibtsnicht", {})
    assert widgets.check_source("calendar", {"action": "list"}) is None
    assert widgets.check_source("test_kurs", {"waehrung": "BTC"}) is None
    with pytest.raises(ValueError):
        widgets.add_custom("Böse", "shell", {"command": "del *"})
    assert widgets.custom() == []


def test_eigenes_widget_mit_zwischenspeicher():
    w = widgets.add_custom("Bitcoin", "test_kurs", {"waehrung": "BTC"}, "", 30, "₿")
    assert w["interval"] == 30 and w["key"].startswith("w_")
    c1 = run(widgets.content(w["key"]))
    assert c1["lines"] == ["Kurs BTC: 42.000 €"] and c1["title"] == "Bitcoin"
    run(widgets.content(w["key"]))
    assert len(CALLS) == 1  # zweites Mal aus dem Zwischenspeicher
    run(widgets.content(w["key"], force=True))
    assert len(CALLS) == 2
    keys = [x["key"] for x in widgets.available()]
    assert keys[:4] == ["tag", "termine", "aufgaben", "nachrichten"] and w["key"] in keys
    assert widgets.remove_custom(w["key"]) and run(widgets.content(w["key"]))["title"] == "Widget entfernt"


def test_ki_werkzeug_und_mindestabstand():
    out = run(TOOLS["widget"].fn({"action": "add", "title": "Kurs", "source_tool": "test_kurs", "args": {"waehrung": "ETH"}, "interval_min": 1}, None))
    assert "angelegt" in out and "Kurs ETH" in out
    assert widgets.custom()[0]["interval"] == 15  # nie öfter als alle 15 Minuten
    out = run(TOOLS["widget"].fn({"action": "add", "title": "x", "source_tool": "shell", "args": {"command": "x"}}, None))
    assert "Nicht angelegt" in out


def test_schnittstellen():
    c = TestClient(server.app, base_url="http://localhost:8765", client=("127.0.0.1", 50000))
    assert [i["key"] for i in c.get("/api/handy/widgets").json()["items"]][:4] == ["tag", "termine", "aufgaben", "nachrichten"]
    r = c.get("/api/handy/widget/aufgaben").json()
    assert r["title"] == "Aufgaben" and isinstance(r["lines"], list)
    w = widgets.add_custom("Kurs", "test_kurs", {}, "", 30, "₿")
    assert c.get(f"/api/handy/widget/{w['key']}").json()["lines"] == ["Kurs BTC: 42.000 €"]
    assert c.delete(f"/api/handy/widgets/{w['key']}").json()["ok"]
