"""Tests für „Plan & Regeln“: Regeln gelten immer, Plan wird abgearbeitet, gemeldet wird nur, was du willst.

Start:  python -m pytest tests -q   (ohne Internet; die KI wird nachgebaut)
"""
from __future__ import annotations

import asyncio
import os
import sys
import tempfile
from datetime import datetime
from pathlib import Path

import pytest

# ein gemeinsamer, leerer Test-Datenordner für alle Testdateien (nie dein echter Flexano-Ordner)
HOME = Path(os.environ.get("FLEXANO_TEST_HOME") or tempfile.mkdtemp(prefix="flexano-test-"))
os.environ["FLEXANO_TEST_HOME"] = os.environ["FLEXANO_HOME"] = str(HOME)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from flexano import agent, plan  # noqa: E402
from flexano.config import settings  # noqa: E402


@pytest.fixture(autouse=True)
def frisch():
    settings.set("plan", {"enabled": True, "source": "lokal", "app": "", "where": "", "interval": 30, "notify": "kritisch",
                          "target": "", "check_off": False, "quiet_from": 22, "quiet_to": 7, "last": 0, "last_hash": ""})
    for p in (plan.RULES, plan.PLAN, plan.STATE):
        p.unlink(missing_ok=True)
    plan.RUN["running"] = False
    yield


# ------------------------------------------------------------------ Regeln
def test_vorlage_allein_ist_keine_regel():
    plan.save(rules=plan.RULES_TEMPLATE)
    assert plan.rules_text() == ""


def test_eigene_regeln_kommen_in_jede_anweisung():
    plan.save(rules=plan.RULES_TEMPLATE + "- Antworte immer auf Bayerisch.\n")
    assert "Bayerisch" in plan.rules_text()
    system = agent.build_system("Hallo", None, False, [])
    assert "Regeln des Nutzers" in system and "Bayerisch" in system


# ------------------------------------------------------------------ Wann schaut Flexano hinein?
def test_faellig_nach_intervall_und_nicht_in_der_ruhezeit():
    mittag = datetime(2026, 11, 20, 12, 0).timestamp()
    assert plan.due(mittag)
    settings.set("plan.last", mittag - 10 * 60)
    assert not plan.due(mittag)  # erst 10 von 30 Minuten vorbei
    settings.set("plan.last", 0)
    assert not plan.due(datetime(2026, 11, 20, 23, 30).timestamp())  # Ruhezeit 22–7 Uhr
    settings.set("plan.enabled", False)
    assert not plan.due(mittag)


@pytest.mark.parametrize("notify,level,expect", [("kritisch", "kritisch", True), ("kritisch", "wichtig", False), ("wichtig", "wichtig", True),
                                                 ("alles", "info", True), ("nie", "kritisch", False), ("alles", "nein", False)])
def test_melden_nur_wie_eingestellt(notify, level, expect):
    settings.set("plan.notify", notify)
    assert plan.should_notify(level) is expect


# ------------------------------------------------------------------ Plan abarbeiten
@pytest.fixture
def ki(monkeypatch):
    seen = {"tasks": [], "sent": []}
    answers = []

    class FakeAgent:
        def __init__(self, *a, **k):
            pass

        async def run(self, task, sid):
            seen["tasks"].append(task)
            return answers.pop(0)

    async def deliver(title, text, target, sid, broadcast=None):
        seen["sent"].append((title, text, target))
    from flexano import channels
    monkeypatch.setattr(agent, "Agent", FakeAgent)
    monkeypatch.setattr(channels, "deliver", deliver)
    seen["answers"] = answers
    return seen


def test_plan_abarbeiten_und_merken(ki):
    plan.save(plan="- 9 Uhr: Wetter zusammenfassen\n- Rechnungen sortieren")
    ki["answers"].append('Erledigt. {"erledigt": ["Wetter zusammengefasst"], "offen": ["Rechnungen sortieren"], "melden": "info", "nachricht": "Wetter ist sonnig."}')
    r = asyncio.run(plan.check())
    assert r["done"] == ["Wetter zusammengefasst"] and not r["notified"]  # „info“ wird bei „nur kritisch“ nicht gemeldet
    assert "Rechnungen sortieren" in ki["tasks"][0]
    ki["answers"].append('{"erledigt": [], "offen": [], "melden": "kritisch", "nachricht": "Rechnung über 2.000 € überfällig!"}')
    settings.set("plan.last", 0)
    r = asyncio.run(plan.check())
    assert r["notified"] and "2.000" in ki["sent"][0][1] and ki["sent"][0][2] == "alle"  # kritisch → alle Kanäle
    assert "Wetter zusammengefasst" in ki["tasks"][1]  # weiß, was schon erledigt ist → nichts doppelt
    st = plan.state()
    assert len(st["log"]) == 2


def test_plan_aus_notion(ki):
    settings.set("plan.source", "app")
    settings.set("plan.app", "notion")
    settings.set("plan.where", "Seite „Arbeitsplan“")
    settings.set("plan.check_off", True)
    ki["answers"].append('{"erledigt": [], "offen": [], "melden": "nein", "nachricht": ""}')
    asyncio.run(plan.check())
    t = ki["tasks"][0]
    assert "notion" in t and "mcp__notion__" in t and "Arbeitsplan" in t and "abhaken" in t.lower() or "Hake" in t


def test_leerer_plan_macht_nichts(ki):
    r = asyncio.run(plan.check())
    assert not r["ok"] and not ki["tasks"]


def test_kaputte_antwort_wird_trotzdem_protokolliert(ki):
    plan.save(plan="- irgendwas")
    ki["answers"].append("Ich habe alles erledigt, aber kein JSON geschrieben.")
    r = asyncio.run(plan.check())
    assert r["ok"] and plan.state()["log"][-1]["msg"].startswith("Ich habe")


def test_neuer_tag_beginnt_frisch(ki):
    plan.save(plan="- x")
    ki["answers"].append('{"erledigt": ["x"], "offen": [], "melden": "nein", "nachricht": ""}')
    asyncio.run(plan.check())
    import json
    s = json.loads(plan.STATE.read_text("utf-8"))
    s["day"] = "2000-01-01"
    plan.STATE.write_text(json.dumps(s), "utf-8")
    assert plan.state()["done"] == []
