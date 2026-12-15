"""Tests für „Schlafen“ (Nachtschicht): wann Flexano schläft, Traum-Tagebuch und Rückgängig.

Start:  python -m pytest tests -q
Läuft mit einem leeren, eigenen Datenordner (FLEXANO_HOME) – deine echten Daten werden nicht angefasst.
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

from flexano.config import settings  # noqa: E402
from flexano import automation, store, agent  # noqa: E402

NACHT = datetime(2026, 11, 20, 4, 0)  # 04:00 – nach der Standard-Uhrzeit 03:30


@pytest.fixture(autouse=True)
def frisch():
    settings.set("nightshift.enabled", True)
    settings.set("nightshift.mode", "nachts")
    settings.set("nightshift.time", "03:30")
    settings.set("nightshift.idle_minutes", 30)
    settings.set("nightshift.last_run", "2026-11-19")
    settings.set("nightshift.last_ts", 0)
    settings.set("nightshift.last_checkpoints", [])
    store.q("DELETE FROM messages")
    automation.SLEEP["running"] = False
    if automation.DIARY.exists():
        automation.DIARY.unlink()
    yield


def _schreiben(ts: float):
    sid = store.new_session(title="Test", source="dashboard")
    store.add_message(sid, {"role": "user", "content": "Hallo"})
    store.q("UPDATE messages SET ts=? WHERE session_id=?", (ts, sid))


def test_nachts_schlaeft_wenn_ruhig():
    _schreiben(NACHT.timestamp() - 3 * 3600)
    assert automation.sleep_due(NACHT)


def test_nachts_nicht_vor_der_uhrzeit():
    assert not automation.sleep_due(datetime(2026, 11, 20, 3, 0))


def test_nachts_nicht_zweimal_am_tag():
    settings.set("nightshift.last_run", "2026-11-20")
    assert not automation.sleep_due(NACHT)


def test_nachts_stoert_nicht_bei_der_arbeit():
    _schreiben(NACHT.timestamp() - 5 * 60)  # vor 5 Minuten noch geschrieben
    assert not automation.sleep_due(NACHT)


def test_automatische_laeufe_zaehlen_nicht_als_benutzung():
    sid = store.new_session(title="⏰ Job", source="zeitplan")
    store.add_message(sid, {"role": "user", "content": "geplant"})
    store.q("UPDATE messages SET ts=? WHERE session_id=?", (NACHT.timestamp() - 60, sid))
    assert automation.sleep_due(NACHT)


def test_erster_start_erst_ab_morgen():
    settings.set("nightshift.last_run", "")
    assert not automation.sleep_due(NACHT)
    assert settings.get("nightshift.last_run") == "2026-11-20"


def test_nur_auf_knopfdruck():
    settings.set("nightshift.mode", "knopf")
    assert not automation.sleep_due(NACHT)


def test_aus():
    settings.set("nightshift.enabled", False)
    assert not automation.sleep_due(NACHT)


def test_pause():
    settings.set("nightshift.mode", "pause")
    settings.set("nightshift.pause_minutes", 120)
    now = NACHT.timestamp()
    _schreiben(now - 3 * 3600)
    assert automation.sleep_due(NACHT)
    _schreiben(now - 10 * 60)  # kurze Pause → noch nicht
    assert not automation.sleep_due(NACHT)


def test_pause_nicht_ohne_neues_seit_letztem_schlaf():
    settings.set("nightshift.mode", "pause")
    now = NACHT.timestamp()
    _schreiben(now - 20 * 3600)
    settings.set("nightshift.last_ts", now - 19 * 3600)  # schon geschlafen, seitdem nichts los
    assert not automation.sleep_due(NACHT)


def test_aufraeumen_tagebuch_und_rueckgaengig(monkeypatch):
    alt = ["Der Hund heißt Bello.", "Der Hund des Nutzers heißt Bello.", "Wohnt in Köln.", "Heute 12 °C."]
    store.mem_write("user", store.SEP.join(alt))

    async def fake_ask_json(models, system, user, emit, purpose, default):
        return {"entries": ["Der Hund des Nutzers heißt Bello.", "Wohnt in Köln."]}
    monkeypatch.setattr(agent, "ask_json", fake_ask_json)

    changes: dict = {}
    rep = asyncio.run(automation._consolidate("user", [], changes))
    assert "4 → 2" in rep
    assert store.mem_entries("user") == ["Der Hund des Nutzers heißt Bello.", "Wohnt in Köln."]
    assert any("Heute 12 °C." in r for r in changes["removed"])
    assert changes["checkpoints"]

    automation._diary_write(NACHT.timestamp(), ["Über dich: Mag Pizza."], changes, [], ["test"])
    text = automation.diary_read()
    assert text.startswith("# Traum-Tagebuch")
    assert "Mag Pizza" in text and "Heute 12 °C." in text

    # zweiter Eintrag kommt oben drauf, der erste bleibt
    automation._diary_write(NACHT.timestamp() + 86400, [], {}, [], [])
    assert len(automation._diary_entries()) == 2
    assert automation._diary_entries()[1].count("Mag Pizza") == 1

    settings.set("nightshift.last_checkpoints", changes["checkpoints"])
    automation.sleep_undo()
    assert store.mem_entries("user") == alt
    assert "rückgängig" in automation._diary_entries()[0]
    assert automation.sleep_undo().startswith("Es gibt keinen Schlaf")


def _viele_wetterfragen():
    for tag in range(6):
        _schreiben(NACHT.timestamp() - tag * 86400 - 3600)
    store.q("UPDATE messages SET content='Wie wird das Wetter heute?'")


def test_traeumen_macht_vorschlaege(monkeypatch):
    automation.ideas_save({"open": [], "dismissed": [], "accepted": []})
    _viele_wetterfragen()
    import time as _time
    monkeypatch.setattr(automation.time, "time", lambda: NACHT.timestamp())

    async def fake(models, system, user, emit, purpose, default):
        assert "Wie wird das Wetter heute?" in user
        return {"ideas": [{"title": "Wetter am Morgen", "why": "Du fragst fast jeden Morgen nach dem Wetter.", "schedule": "0 7 * * *",
                           "prompt": "Schick mir das Wetter für heute."},
                          {"title": "Kaputt", "why": "x", "schedule": "das ist kein zeitplan", "prompt": "x"},
                          {"title": "", "why": "x", "schedule": "0 8 * * *", "prompt": "x"}]}
    monkeypatch.setattr(agent, "ask_json", fake)
    new = asyncio.run(automation.dream([]))
    assert [i["title"] for i in new] == ["Wetter am Morgen"]  # ungültiger Zeitplan / ohne Namen fliegt raus
    # noch einmal: derselbe Vorschlag kommt nicht doppelt
    assert asyncio.run(automation.dream([])) == []


def test_vorschlag_annehmen_wird_zeitplan_ablehnen_kommt_nie_wieder():
    automation.ideas_save({"open": [{"id": "a1", "title": "Wetter am Morgen", "why": "…", "schedule": "0 7 * * *", "prompt": "Wetter!"},
                                    {"id": "b2", "title": "Nachrichten", "why": "…", "schedule": "0 8 * * *", "prompt": "News!"}],
                           "dismissed": [], "accepted": []})
    i = automation.idea_answer("a1", True)
    assert any(j["id"] == i["job"] and j["schedule"] == "0 7 * * *" for j in store.jobs_all())
    automation.idea_answer("b2", False)
    d = automation.ideas_load()
    assert d["open"] == [] and d["dismissed"][0]["title"] == "Nachrichten"
    with pytest.raises(KeyError):
        automation.idea_answer("b2", True)


def test_ohne_genug_gespraeche_kein_traum(monkeypatch):
    async def nie(*a, **k):
        raise AssertionError("sollte gar nicht fragen")
    monkeypatch.setattr(agent, "ask_json", nie)
    assert asyncio.run(automation.dream([])) == []


def test_viele_sicherungspunkte_in_derselben_millisekunde(monkeypatch, tmp_path):
    from flexano import features
    monkeypatch.setattr(features.time, "time", lambda: 1_800_000_000.0)  # Uhr steht still
    f = tmp_path / "a.txt"
    f.write_text("x", "utf-8")
    for _ in range(3):
        features.checkpoint(f, "test")  # darf nicht abstürzen
    ids = [c["id"] for c in features.checkpoints_list(3)]
    assert len(set(ids)) == 3


# ------------------------------------------------------------------ Zeitpläne mit Gedächtnis
def _job_mit(monkeypatch, antwort, only=True, last="Preis: 199 €"):
    from flexano import scheduler, channels
    jid = store.job_save({"name": "Preis-Check", "schedule": "0 8 * * *", "prompt": "Preis prüfen", "only_changes": only})
    store.q("UPDATE jobs SET last_result=?, last_run=? WHERE id=?", (last, 1, jid))
    job = next(j for j in store.jobs_all() if j["id"] == jid)
    seen, sent = {}, []

    class FakeAgent:
        def __init__(self, *a, **k):
            pass

        async def run(self, task, sid):
            seen["task"] = task
            return antwort

    async def deliver(*a, **k):
        sent.append(a)
    monkeypatch.setattr(agent, "Agent", FakeAgent)
    monkeypatch.setattr(channels, "deliver", deliver)
    asyncio.run(scheduler.run_job(job))
    return jid, seen["task"], sent


def test_zeitplan_kennt_letztes_ergebnis(monkeypatch):
    jid, task, sent = _job_mit(monkeypatch, "Preis: 179 €", only=False)
    assert "Preis: 199 €" in task and sent
    assert next(j for j in store.jobs_all() if j["id"] == jid)["last_result"] == "Preis: 179 €"


def test_nur_bei_aenderung_bleibt_still(monkeypatch):
    jid, task, sent = _job_mit(monkeypatch, "UNVERÄNDERT")
    assert "UNVERÄNDERT" in task and not sent
    assert next(j for j in store.jobs_all() if j["id"] == jid)["last_result"] == "Preis: 199 €"  # Vergleich bleibt


def test_nur_bei_aenderung_meldet_aenderung(monkeypatch):
    jid, task, sent = _job_mit(monkeypatch, "Der Preis ist auf 149 € gefallen!")
    assert sent


def test_unsicheres_ergebnis_wird_nicht_uebernommen(monkeypatch):
    alt = [f"Fakt Nummer {i}." for i in range(10)]
    store.mem_write("memory", store.SEP.join(alt))

    async def fake_ask_json(*a, **k):
        return {"entries": ["Nur noch einer."]}  # würde 90 % löschen → zu riskant
    monkeypatch.setattr(agent, "ask_json", fake_ask_json)
    assert "unsicher" in asyncio.run(automation._consolidate("memory", []))
    assert store.mem_entries("memory") == alt
