"""Test: Die Stufe „Voll“ (alles ohne Nachfrage) endet nach der eingestellten Zeit von selbst und wird wieder „Klug“.

Läuft mit einem leeren, eigenen Datenordner (FLEXANO_HOME) – deine echten Daten werden nicht angefasst.
"""
from __future__ import annotations

import asyncio
import os
import sys
import tempfile
import time
from pathlib import Path

HOME = Path(os.environ.get("FLEXANO_TEST_HOME") or tempfile.mkdtemp(prefix="flexano-test-"))
os.environ["FLEXANO_TEST_HOME"] = os.environ["FLEXANO_HOME"] = str(HOME)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from flexano.config import settings  # noqa: E402
from flexano import automation, channels  # noqa: E402


def _ohne_meldung(monkeypatch):
    gesendet = []

    async def deliver(title, text, target, sid="", broadcast=None):
        gesendet.append(title)
    monkeypatch.setattr(channels, "deliver", deliver)
    return gesendet


def test_voll_merkt_sich_den_zeitpunkt():
    settings.set("access.level", "voll")
    assert abs(float(settings.get("access.full_since")) - time.time()) < 5
    settings.set("access.level", "nachfragen")
    assert not settings.get("access.full_since")


def test_voll_endet_nach_ablauf(monkeypatch):
    gesendet = _ohne_meldung(monkeypatch)
    settings.set("access.full_hours", 24)
    settings.set("access.level", "voll")
    assert asyncio.run(automation.full_access_expiry(None)) is False  # gerade erst eingeschaltet
    settings.set("access.full_since", time.time() - 25 * 3600)
    assert asyncio.run(automation.full_access_expiry(None)) is True
    assert settings.get("access.level") == "klug" and gesendet


def test_null_stunden_heisst_nie(monkeypatch):
    _ohne_meldung(monkeypatch)
    settings.set("access.level", "voll")
    settings.set("access.full_hours", 0)
    settings.set("access.full_since", time.time() - 999 * 3600)
    assert asyncio.run(automation.full_access_expiry(None)) is False
    assert settings.get("access.level") == "voll"
    settings.set("access.full_hours", 24)
    settings.set("access.level", "nachfragen")
