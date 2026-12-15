"""Tests: Notizen mit Sichtbarkeit (private sieht die KI nie) und „Auftrag aufbereiten & planen“.

Start:  python -m pytest tests -q   (ohne Internet)
"""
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

from flexano import agent, notizen, scheduler, store  # noqa: E402
from flexano.tools import TOOLS, access_check  # noqa: E402


def run(c):
    return asyncio.run(c)


@pytest.fixture
def notes():
    notizen._store([])
    a = notizen.save({"title": "Wohnung", "text": "Ich wohne in Musterstadt.", "ki": "immer"})
    b = notizen.save({"title": "Rezepte", "text": "Kaiserschmarrn: 4 Eier …", "ki": "bedarf"})
    c = notizen.save({"title": "Tagebuch", "text": "GEHEIM-12345 mein privater Text", "ki": "privat"})
    yield a, b, c
    notizen._store([])


def test_private_notizen_sieht_die_ki_nie(notes):
    p = notizen.for_prompt()
    assert "Musterstadt" in p and "„Rezepte“" in p and "Kaiserschmarrn" not in p
    assert "GEHEIM" not in p and "Tagebuch" not in p
    for args in ({"action": "list"}, {"action": "search", "query": "GEHEIM"}, {"action": "read", "note": "Tagebuch"},
                 {"action": "read", "note": notes[2]["id"]}, {"action": "update", "note": "Tagebuch", "text": "x"}):
        assert "GEHEIM" not in run(TOOLS["notes"].fn(args, None))
    assert "GEHEIM" in notizen.all_notes()[-1]["text"] or any("GEHEIM" in n["text"] for n in notizen.all_notes())  # unverändert
    assert access_check("read_file", {"path": str(notizen.FILE)})[0]  # Datei selbst ist geschützt


def test_notizen_im_system_prompt(notes):
    s = agent.build_system("hallo", None, False, [])
    assert "Musterstadt" in s and "GEHEIM" not in s


def test_ki_kann_notizen_anlegen_und_ergaenzen(notes):
    run(TOOLS["notes"].fn({"action": "add", "title": "Einkauf", "text": "Milch"}, None))
    run(TOOLS["notes"].fn({"action": "append", "note": "Einkauf", "text": "Brot"}, None))
    assert "Milch\nBrot" in run(TOOLS["notes"].fn({"action": "read", "note": "einkauf"}, None))


@pytest.mark.parametrize("z,want", [
    ({"art": "jetzt"}, ""),
    ({"art": "einmal", "datum": "2030-05-01", "uhrzeit": "09:30"}, "at 2030-05-01 09:30"),
    ({"art": "taeglich", "uhrzeit": "07:05"}, "5 7 * * *"),
    ({"art": "wochentage", "uhrzeit": "18:00", "tage": [1, 3, 7]}, "0 18 * * 0,1,3"),
    ({"art": "intervall", "minuten": 90}, "every 90m"),
    ({"art": "intervall", "minuten": 120}, "every 2h"),
])
def test_zeiten(z, want):
    assert notizen.schedule_of(z) == want
    if want:
        assert scheduler.next_run(want, 1_700_000_000) is not None


def test_ungueltige_zeiten():
    for z in ({"art": "wochentage", "tage": []}, {"art": "intervall", "minuten": 1}, {"art": "taeglich", "uhrzeit": "25:00"}):
        with pytest.raises(ValueError):
            notizen.schedule_of(z)


def test_aufbereiten_mit_rueckfragen(monkeypatch):
    seen = []

    async def ask_json(models, system, user, emit, purpose, default):
        seen.append(user)
        if "ANTWORTEN" in user:
            return {"titel": "Vereins-Mails", "verstanden": "Montags Mails prüfen.", "auftrag": "Jeden Montag 7:00 Mails vom FC prüfen, per ntfy",
                    "fragen": [], "zeit": {"art": "wochentage", "uhrzeit": "07:00", "tage": [1]}}
        return {"titel": "Mails", "verstanden": "Mails prüfen.", "auftrag": "Mails prüfen", "fragen": [{"frage": "Welcher Verein?", "optionen": ["FC", "SV"]}],
                "zeit": {"art": "jetzt"}}
    monkeypatch.setattr(agent, "ask_json", ask_json)
    monkeypatch.setattr(agent, "roles", lambda *a, **k: {"worker": ["test:modell"]})
    r1 = run(notizen.refine("montags vereinsmails checken"))
    assert r1["fragen"][0]["optionen"] == ["FC", "SV"]
    r2 = run(notizen.refine("montags vereinsmails checken", [{"q": "Welcher Verein?", "a": "FC"}], r1))
    assert "Welcher Verein?: FC" in seen[-1] and r2["fragen"] == [] and r2["zeit"]["tage"] == [1]
    res = run(notizen.plan_job({**r2, "zeit": r2["zeit"], "deliver": "ntfy"}))
    job = store.q("SELECT * FROM jobs WHERE id=?", (res["id"],), one=True)
    assert job["schedule"] == "0 7 * * 1" and job["deliver"] == "ntfy" and "FC" in job["prompt"]
    store.job_delete(res["id"])
