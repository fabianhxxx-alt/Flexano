"""Test: abgefangene Fehler werden gemerkt und zusammengefasst (für den Doktor)."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from flexano import fehler  # noqa: E402


def test_abgefangene_fehler_werden_gemerkt():
    fehler._SEEN.clear()  # andere Tests haben vielleicht schon Fehler gemerkt
    vorher = 0
    for _ in range(3):
        try:
            raise ValueError("kaputt")
        except Exception:
            fehler.swallowed()
    n, top = fehler.summary(24)
    assert n == vorher + 3
    wo, wie_oft, was = top[0]
    assert wo.startswith("test_fehler.py:") and wie_oft >= 3 and "ValueError: kaputt" in was


def test_merken_wirft_nie():
    fehler.swallowed()  # ohne aktiven Fehler: darf nichts kaputt machen
