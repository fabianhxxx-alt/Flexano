"""Tests: Handy-App koppeln (einmaliger QR-Code → Geräte-Token), abmelden, Bremse gegen Durchprobieren, App-Updates.

Start:  python -m pytest tests -q   (ohne Internet)
"""
from __future__ import annotations

import os
import sys
import tempfile
import time
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import pytest

HOME = Path(os.environ.get("FLEXANO_TEST_HOME") or tempfile.mkdtemp(prefix="flexano-test-"))
os.environ["FLEXANO_TEST_HOME"] = os.environ["FLEXANO_HOME"] = str(HOME)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from fastapi.testclient import TestClient  # noqa: E402

from flexano import handy, server  # noqa: E402
from flexano.config import settings  # noqa: E402

LOCAL = ("127.0.0.1", 50000)
HANDY = ("192.168.1.50", 50000)  # Beispiel-Adresse im Heimnetz


def client(addr=LOCAL, host="localhost:8765") -> TestClient:
    return TestClient(server.app, base_url=f"http://{host}", client=addr)


@pytest.fixture(autouse=True)
def frisch(monkeypatch):
    settings.set("server.password", "")
    settings.set("handy.geraete", [])
    server._LOGIN_FAILS.clear()
    handy._PAIRS.clear()
    if server.SESSIONS_FILE.exists():
        server.SESSIONS_FILE.unlink()
    monkeypatch.setattr(handy, "addresses", lambda: {"lan": "https://192.168.1.50:8766", "fp": "ab" * 32, "tunnel": "", "lan_on": True, "tunnel_on": False})
    yield
    settings.set("server.password", "")
    settings.set("handy.geraete", [])


def code_of(pair: dict) -> str:
    q = parse_qs(urlparse(pair["payload"]).query)
    assert urlparse(pair["payload"]).scheme == "flexano"
    assert q["lan"] == ["https://192.168.1.50:8766"] and q["fp"] == ["ab" * 32]
    return q["code"][0]


def test_koppeln_einmalig_und_geraete_token():
    pair = client().post("/api/handy/koppeln").json()
    assert settings.get("server.password")  # ohne Passwort kein Zugriff von außen → wird automatisch gesetzt
    code = code_of(pair)
    fremd = client(HANDY, "192.168.1.50:8765")
    assert fremd.get("/api/handy/hallo").status_code == 401  # ohne Token: nichts
    r = fremd.post("/api/handy/verbinden", json={"code": code, "device": "Pixel 9"})
    assert r.status_code == 200
    tok = r.json()["token"]
    assert r.json()["device"] and r.json()["lan"] == "https://192.168.1.50:8766"
    # Code ist verbraucht
    assert fremd.post("/api/handy/verbinden", json={"code": code, "device": "Dieb"}).status_code == 401
    # mit Token: alles geht (auch das Dashboard-API)
    h = {"x-flexano-token": tok}
    assert fremd.get("/api/handy/hallo", headers=h).json()["ok"] is True
    assert fremd.get("/api/approvals", headers=h).status_code == 200
    devs = client().get("/api/handy/geraete").json()["items"]
    assert [d["name"] for d in devs] == ["Pixel 9"] and "session" not in devs[0]
    # Gerät am PC abmelden → Token sofort ungültig
    assert client().delete("/api/handy/geraete/" + devs[0]["id"]).json()["ok"]
    assert fremd.get("/api/handy/hallo", headers=h).status_code == 401


def test_code_laeuft_ab_und_falsche_codes_werden_gebremst():
    pair = client().post("/api/handy/koppeln").json()
    code = code_of(pair)
    fremd = client(HANDY, "192.168.1.50:8765")
    for i in range(10):
        assert fremd.post("/api/handy/verbinden", json={"code": f"falsch{i}"}).status_code == 401
    # nach 10 Fehlversuchen ist Schluss – auch mit dem richtigen Code
    assert fremd.post("/api/handy/verbinden", json={"code": code}).status_code == 429
    server._LOGIN_FAILS.clear()
    # abgelaufener Code
    for k in list(handy._PAIRS):
        handy._PAIRS[k] = time.time() - 1
    assert fremd.post("/api/handy/verbinden", json={"code": code}).status_code == 401


def test_neues_passwort_meldet_handys_ab():
    code = code_of(client().post("/api/handy/koppeln").json())
    fremd = client(HANDY, "192.168.1.50:8765")
    tok = fremd.post("/api/handy/verbinden", json={"code": code, "device": "X"}).json()["token"]
    settings.set("server.password", "ganz-neues-passwort")
    assert fremd.get("/api/handy/hallo", headers={"x-flexano-token": tok}).status_code == 401


def test_geraetename_bereinigt():
    d = handy.add_device("<script>alert(1)</script>\x00Handy", "h")
    assert "<" not in d["name"] and "\x00" not in d["name"]


def test_app_update_aus_releases(monkeypatch):
    import asyncio
    rels = [{"tag_name": "v1.9.9", "draft": False, "body": "Neu", "assets": [
        {"name": "Flexano-Android-1.0.0.apk", "size": 10, "url": "https://api/a1", "digest": "sha256:aa"},
        {"name": "Flexano-Setup-1.9.9.exe", "size": 5, "url": "x"}]},
        {"tag_name": "v1.9.10", "draft": False, "body": "Neuer", "assets": [
            {"name": "Flexano-Android-1.2.0.apk", "size": 20, "url": "https://api/a2", "digest": "sha256:bb"}]},
        {"tag_name": "v2.0.0", "draft": True, "assets": [{"name": "Flexano-Android-9.0.0.apk", "size": 1, "url": "y"}]}]

    class R:
        def raise_for_status(self):
            pass

        def json(self):
            return rels

    class H:
        async def get(self, *a, **k):
            return R()
    from flexano import providers
    monkeypatch.setattr(providers, "http", lambda: H())
    info = asyncio.run(handy.latest_apk())
    assert info["version"] == "1.2.0" and info["sha256"] == "bb" and info["size"] == 20  # Entwürfe zählen nicht


def test_app_update_ohne_github_ueber_den_pc(monkeypatch, tmp_path):
    """GitHub gesperrt/weg → die am PC abgelegte App-Datei wird angeboten und durchgereicht."""
    monkeypatch.setattr(handy, "LOCAL_DIR", tmp_path)

    async def kaputt():
        raise RuntimeError("Client error '404 Not Found'")
    monkeypatch.setattr(handy, "latest_apk", kaputt)
    c = client()
    assert c.get("/api/handy/app-update").status_code == 502  # nichts da → klare Meldung
    apk = b"PK\x03\x04" + b"x" * 20000
    # falscher Name / keine App → abgelehnt
    assert c.post("/api/handy/app-datei", files={"file": ("app.apk", apk)}).status_code == 400
    assert c.post("/api/handy/app-datei", files={"file": ("Flexano-Android-1.0.2.apk", b"kein zip" * 3000)}).status_code == 400
    assert c.post("/api/handy/app-datei", files={"file": ("../../Flexano-Android-1.0.2.apk", apk)}).json()["version"] == "1.0.2"
    assert (tmp_path / "Flexano-Android-1.0.2.apk").exists() and not list(tmp_path.parent.glob("Flexano-Android-*.apk"))
    info = c.get("/api/handy/app-update").json()
    assert info["version"] == "1.0.2" and info["source"] == "pc" and "path" not in info and len(info["sha256"]) == 64
    r = c.get("/api/handy/app-update/apk")
    assert r.status_code == 200 and r.content == apk
    import hashlib
    assert r.headers["x-apk-sha256"] == hashlib.sha256(apk).hexdigest()


def test_neueste_version_gewinnt(monkeypatch, tmp_path):
    import asyncio
    monkeypatch.setattr(handy, "LOCAL_DIR", tmp_path)
    (tmp_path / "Flexano-Android-1.0.1.apk").write_bytes(b"PK" + b"a" * 20000)

    async def gh():
        return {"version": "1.0.10", "name": "Flexano-Android-1.0.10.apk", "size": 1, "api_url": "u", "sha256": "", "notes": ""}
    monkeypatch.setattr(handy, "latest_apk", gh)
    best, err = asyncio.run(handy.best_apk())
    assert best["version"] == "1.0.10" and best["source"] == "github" and not err  # 1.0.10 > 1.0.1 (Zahlen, nicht Text)


def test_app_version_je_handy_und_update_anstossen(monkeypatch, tmp_path):
    monkeypatch.setattr(handy, "LOCAL_DIR", tmp_path)

    async def kein_github():
        return None
    monkeypatch.setattr(handy, "latest_apk", kein_github)
    code = code_of(client().post("/api/handy/koppeln").json())
    fremd = client(HANDY, "192.168.1.50:8765")
    ua = {"User-Agent": "FlexanoApp/1.0.1 (Android 15)"}
    tok = fremd.post("/api/handy/verbinden", json={"code": code, "device": "Testhandy"}, headers=ua).json()["token"]
    assert client().get("/api/handy/app-dateien").json()["devices"][0]["app"] == "1.0.1"
    # App wurde aktualisiert → neue Version wird sofort gemerkt
    fremd.get("/api/handy/hallo", headers={"x-flexano-token": tok, "User-Agent": "FlexanoApp/1.0.2 (Android 15)"})
    assert client().get("/api/handy/app-dateien").json()["devices"][0]["app"] == "1.0.2"
    # ohne App-Datei: klare Meldung; mit Datei: alle Handys bekommen „Update bereit“
    assert client().post("/api/handy/update-anstossen").status_code == 404
    (tmp_path / "Flexano-Android-1.0.3.apk").write_bytes(b"PK" + b"a" * 20000)
    seen = []

    async def bc(ev):
        seen.append(ev)
    monkeypatch.setattr(server, "broadcast", bc)
    r = client().post("/api/handy/update-anstossen").json()
    assert r == {"version": "1.0.3", "devices": 1} and seen == [{"type": "app_update", "version": "1.0.3"}]
