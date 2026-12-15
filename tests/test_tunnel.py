"""Tests: Tunnel so sicher wie möglich – über den Tunnel nur gekoppelte Geräte, globale Sperre gegen viele Absender,
Meldungen, starke Passwörter, geprüfter Download des Tunnel-Programms, Sicherheits-Kopfzeilen, privates Netz.

Start:  python -m pytest tests -q   (ohne Internet)
"""
from __future__ import annotations

import asyncio
import hashlib
import os
import sys
import tempfile
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import pytest

HOME = Path(os.environ.get("FLEXANO_TEST_HOME") or tempfile.mkdtemp(prefix="flexano-test-"))
os.environ["FLEXANO_TEST_HOME"] = os.environ["FLEXANO_HOME"] = str(HOME)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from fastapi.testclient import TestClient  # noqa: E402

from flexano import handy, remote, server  # noqa: E402
from flexano.config import settings  # noqa: E402

LOCAL = ("127.0.0.1", 50000)
TUNNEL = {"cf-connecting-ip": "203.0.113.7"}  # so kommt jede Anfrage über den Cloudflare-Tunnel an


def pc() -> TestClient:
    return TestClient(server.app, base_url="http://localhost:8765", client=LOCAL)


def tunnel() -> TestClient:
    # cloudflared verbindet sich lokal, schickt aber immer die echte Absender-Adresse mit
    return TestClient(server.app, base_url="http://localhost:8765", client=LOCAL, headers=TUNNEL)


@pytest.fixture(autouse=True)
def frisch(monkeypatch):
    settings.set("server.password", "ein-sehr-langes-test-passwort")
    settings.set("remote.tunnel_password", False)
    settings.set("handy.geraete", [])
    server._LOGIN_FAILS.clear()
    server._ALL_FAILS.clear()
    handy._PAIRS.clear()
    if server.SESSIONS_FILE.exists():
        server.SESSIONS_FILE.unlink()
    alerts = []
    monkeypatch.setattr(server, "_security_alert", lambda title, text: alerts.append((title, text)))
    monkeypatch.setattr(handy, "addresses", lambda: {"lan": "", "fp": "", "tunnel": "https://x.trycloudflare.com", "vpn": "", "lan_on": False, "tunnel_on": True})
    yield alerts
    settings.set("server.password", "")
    settings.set("remote.tunnel_password", False)
    settings.set("handy.geraete", [])


def test_passwort_anmeldung_ueber_tunnel_standardmaessig_aus(frisch):
    r = tunnel().post("/api/login", json={"password": "ein-sehr-langes-test-passwort"})
    assert r.status_code == 403 and "gekoppelte" in r.json()["detail"]
    # im Heimnetz geht es weiter wie gewohnt
    lan = TestClient(server.app, base_url="http://192.168.1.50:8765", client=("192.168.1.60", 5000))
    assert lan.post("/api/login", json={"password": "ein-sehr-langes-test-passwort"}).status_code == 200


def test_alte_browser_anmeldung_gilt_nicht_ueber_tunnel():
    lan = TestClient(server.app, base_url="http://192.168.1.50:8765", client=("192.168.1.60", 5000))
    lan.post("/api/login", json={"password": "ein-sehr-langes-test-passwort"})
    tok = lan.cookies.get("flexano_auth")
    assert lan.get("/api/approvals").status_code == 200
    c = tunnel()
    c.cookies.set("flexano_auth", tok)
    r = c.get("/api/approvals")
    assert r.status_code == 401  # gestohlenes/altes Browser-Cookie hilft über den Tunnel nicht


def test_gekoppeltes_handy_kommt_ueber_tunnel_rein(frisch):
    code = parse_qs(urlparse(pc().post("/api/handy/koppeln").json()["payload"]).query)["code"][0]
    r = tunnel().post("/api/handy/verbinden", json={"code": code, "device": "Pixel"})
    assert r.status_code == 200
    tok = r.json()["token"]
    assert tunnel().get("/api/approvals", headers={"x-flexano-token": tok}).status_code == 200
    assert any("Neues Handy" in a[0] for a in frisch)  # sofort gemeldet


def test_handy_von_vor_dem_update_wird_nicht_ausgesperrt():
    # Sitzung ohne „kind“ (alte Version), die zu einem gekoppelten Gerät gehört
    tok = server._new_session(None)
    h = hashlib.sha256(tok.encode()).hexdigest()
    d = server._load_sessions()
    d[h].pop("kind")
    server._save_sessions(d)
    handy.add_device("Altes Handy", h)
    assert tunnel().get("/api/approvals", headers={"x-flexano-token": tok}).status_code == 200


def test_passwort_erlaubt_dann_mit_meldung(frisch):
    settings.set("remote.tunnel_password", True)
    r = tunnel().post("/api/login", json={"password": "ein-sehr-langes-test-passwort"})
    assert r.status_code == 200 and any("Neue Anmeldung" in a[0] for a in frisch)


def test_globale_sperre_gegen_viele_absender(frisch, monkeypatch):
    settings.set("remote.tunnel_password", True)

    async def nosleep(*a, **k):
        return None
    monkeypatch.setattr(server.asyncio, "sleep", nosleep)
    for i in range(server.GLOBAL_LIMIT):  # jeder Versuch von einer anderen Adresse
        c = TestClient(server.app, base_url="http://localhost:8765", client=LOCAL, headers={"cf-connecting-ip": f"198.51.100.{i}"})
        assert c.post("/api/login", json={"password": f"falsch{i}"}).status_code == 401
    assert any("gesperrt" in a[0] for a in frisch)
    # jetzt kommt auch das RICHTIGE Passwort nicht mehr durch – und Koppeln auch nicht
    assert tunnel().post("/api/login", json={"password": "ein-sehr-langes-test-passwort"}).status_code == 429
    code = parse_qs(urlparse(pc().post("/api/handy/koppeln").json()["payload"]).query)["code"][0]
    assert tunnel().post("/api/handy/verbinden", json={"code": code}).status_code == 429


def test_starke_passwoerter():
    pw = remote.strong_password()
    assert len(pw) == 23 and pw.count("-") == 3 and not remote.weak_password(pw)
    assert len({remote.strong_password() for _ in range(50)}) == 50
    assert remote.weak_password("sonne-wolke-baum-42")  # altes Schema
    assert remote.weak_password("kurz")
    settings.set("server.password", "")
    assert not remote.weak_password(remote.ensure_password())


def test_tunnel_programm_nur_mit_pruefsumme():
    rel = {"assets": [{"name": "cloudflared-windows-amd64.exe", "digest": "sha256:" + "ab" * 32}], "body": ""}
    assert remote.expected_sha256(rel, "cloudflared-windows-amd64.exe") == "ab" * 32
    rel2 = {"assets": [{"name": "cloudflared-linux-amd64"}], "body": "SHA256 Checksums:\ncloudflared-linux-amd64: " + "cd" * 32 + "\n"}
    assert remote.expected_sha256(rel2, "cloudflared-linux-amd64") == "cd" * 32
    assert remote.expected_sha256({"assets": [], "body": ""}, "cloudflared-linux-amd64") == ""


def test_sicherheits_kopfzeilen():
    r = tunnel().get("/manifest.json")
    assert r.headers["x-content-type-options"] == "nosniff" and r.headers["referrer-policy"] == "no-referrer"
    assert "max-age" in r.headers["strict-transport-security"] and "noindex" in r.headers["x-robots-tag"]
    assert "strict-transport-security" not in pc().get("/manifest.json").headers  # am eigenen PC (http) nicht
    r = tunnel().get("/api/vault")  # auch abgelehnte Anfragen bekommen den Schutz
    assert r.status_code == 401 and r.headers["x-content-type-options"] == "nosniff" and "max-age" in r.headers["strict-transport-security"]


def test_privates_netz_wird_erkannt(monkeypatch):
    import socket
    import types

    class A:
        def __init__(self, ip):
            self.family, self.address = socket.AF_INET, ip
    fake = types.SimpleNamespace(net_if_addrs=lambda: {"Ethernet": [A("192.168.1.5")], "Tailscale": [A("100.101.102.103")]})
    monkeypatch.setitem(sys.modules, "psutil", fake)
    assert remote.vpn_ip() == "100.101.102.103"
    fake2 = types.SimpleNamespace(net_if_addrs=lambda: {"Ethernet": [A("192.168.1.5")]})
    monkeypatch.setitem(sys.modules, "psutil", fake2)
    assert remote.vpn_ip() == ""
