"""Test: Tresor-Schlüssel zieht in den Schlüsselbund des Systems und zurück – ohne dass ein Geheimnis verloren geht.

Läuft mit einem leeren, eigenen Datenordner (FLEXANO_HOME) und einem nachgebauten Schlüsselbund –
deine echten Daten und dein echter Schlüsselbund werden nicht angefasst.
"""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

import pytest

HOME = Path(os.environ.get("FLEXANO_TEST_HOME") or tempfile.mkdtemp(prefix="flexano-test-"))
os.environ["FLEXANO_TEST_HOME"] = os.environ["FLEXANO_HOME"] = str(HOME)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from flexano import schluesselbund, vault  # noqa: E402
from flexano.config import settings  # noqa: E402


@pytest.fixture()
def bund(tmp_path, monkeypatch):
    """Eigener Tresor-Ordner + nachgebauter Schlüsselbund."""
    store: dict = {}
    monkeypatch.setattr(vault, "FILE", tmp_path / "vault.json")
    monkeypatch.setattr(vault, "KEYFILE", tmp_path / "vault.key")
    monkeypatch.setattr(schluesselbund, "available", lambda: True)
    monkeypatch.setattr(schluesselbund, "get", lambda n: store.get(n))

    def put(n, v):
        store[n] = v
        return True
    monkeypatch.setattr(schluesselbund, "put", put)
    monkeypatch.setattr(schluesselbund, "remove", lambda n: store.pop(n, None))
    yield store
    settings.set("security.keyring", False)


def test_umzug_hin_und_zurueck(bund):
    settings.set("security.keyring", False)
    vault.put("Shop", "geheim-123")
    assert vault.KEYFILE.exists() and not bund
    settings.set("security.keyring", True)
    assert vault._value("Shop") == "geheim-123"
    assert not vault.KEYFILE.exists() and bund.get(vault.KR_NAME)  # umgezogen
    assert vault.where() == "schluesselbund"
    settings.set("security.keyring", False)
    assert vault._value("Shop") == "geheim-123"
    assert vault.KEYFILE.exists() and not bund  # zurück in der Datei


def test_kein_neuer_schluessel_wenn_eintraege_da(bund):
    settings.set("security.keyring", False)
    vault.put("Shop", "geheim-123")
    vault.KEYFILE.unlink()  # Schlüssel weg (z. B. Schlüsselbund gesperrt)
    with pytest.raises(RuntimeError):
        vault._key()
    assert not vault.KEYFILE.exists()  # kein neuer, falscher Schlüssel erzeugt


def test_schluesselbund_nicht_da_bleibt_datei(bund, monkeypatch):
    monkeypatch.setattr(schluesselbund, "available", lambda: False)
    settings.set("security.keyring", True)
    vault.put("A", "1")
    assert vault.KEYFILE.exists() and vault._value("A") == "1"


def test_ohne_paket_kein_absturz(monkeypatch):
    monkeypatch.setitem(sys.modules, "keyring", None)  # „nicht installiert“
    assert schluesselbund.available() is False
    assert schluesselbund.get("x") is None and schluesselbund.put("x", "y") is False
