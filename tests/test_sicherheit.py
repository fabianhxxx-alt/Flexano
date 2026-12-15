"""Sicherheits-Tests: Anmeldung, Schutz vor fremden Webseiten (DNS-Rebinding/CSRF), geschützte Dateien, Tresor, E-Mail-Absender.

Start:  python -m pytest tests -q
Läuft mit einem leeren, eigenen Datenordner (FLEXANO_HOME) – deine echten Daten werden nicht angefasst.
"""
from __future__ import annotations

import email
import os
import sys
import tempfile
from pathlib import Path

import pytest

# ein gemeinsamer, leerer Test-Datenordner für alle Testdateien (nie dein echter Flexano-Ordner)
HOME = Path(os.environ.get("FLEXANO_TEST_HOME") or tempfile.mkdtemp(prefix="flexano-test-"))
os.environ["FLEXANO_TEST_HOME"] = os.environ["FLEXANO_HOME"] = str(HOME)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from fastapi.testclient import TestClient  # noqa: E402

from flexano.config import settings  # noqa: E402
from flexano import server, vault, channels  # noqa: E402

LOCAL = ("127.0.0.1", 50000)
FREMD = ("192.168.1.50", 50000)


def client(addr=LOCAL, host="localhost:8765") -> TestClient:
    # ohne „with“ → kein Lifespan (keine Hintergrund-Dienste im Test)
    return TestClient(server.app, base_url=f"http://{host}", client=addr)


@pytest.fixture(autouse=True)
def frisch():
    settings.set("server.password", "")
    settings.set("server.login_local", False)
    settings.set("server.allowed_hosts", "")
    server._LOGIN_FAILS.clear()
    if server.SESSIONS_FILE.exists():
        server.SESSIONS_FILE.unlink()
    yield


# ------------------------------------------------------------------ Am eigenen PC
def test_eigener_pc_ohne_login():
    assert client().get("/api/vault").status_code == 200


def test_dns_rebinding_blockiert():
    # Fremde Webseite, deren Name auf 127.0.0.1 zeigt → darf nicht als „eigener PC“ gelten
    r = client(host="boese-seite.example:8765").get("/api/vault")
    assert r.status_code == 403


def test_freigegebener_name_geht():
    settings.set("server.allowed_hosts", "flexano.meinpc")
    assert client(host="flexano.meinpc:8765").get("/api/vault").status_code == 200


def test_fremde_webseite_csrf_blockiert():
    c = client()
    assert c.post("/api/vault", json={"name": "x", "value": "y"}, headers={"Sec-Fetch-Site": "cross-site"}).status_code == 403
    assert c.post("/api/vault", json={"name": "x", "value": "y"}, headers={"Origin": "https://boese.example"}).status_code == 403
    assert c.post("/api/vault", json={"name": "x", "value": "y"}, headers={"Origin": "http://localhost:8765"}).status_code == 200


def test_tunnel_gilt_nicht_als_eigener_pc():
    r = client().get("/api/vault", headers={"cf-connecting-ip": "1.2.3.4"})
    assert r.status_code == 403  # kein Passwort gesetzt → von außen gesperrt


# ------------------------------------------------------------------ Von außen (WLAN / Tunnel)
def test_von_aussen_ohne_passwort_gesperrt():
    assert client(FREMD, "192.168.1.10:8765").get("/api/vault").status_code == 403


def test_login_ablauf():
    settings.set("server.password", "geheim-123")
    c = client(FREMD, "192.168.1.10:8765")
    assert c.get("/api/vault").status_code == 401
    assert c.post("/api/login", json={"password": "falsch"}).status_code == 401
    r = c.post("/api/login", json={"password": "geheim-123"})
    assert r.status_code == 200
    tok = r.cookies.get("flexano_auth")
    assert tok and "geheim" not in tok and len(tok) > 30  # zufällig, nicht aus dem Passwort abgeleitet
    assert c.get("/api/vault").status_code == 200
    # neues Passwort → alle Anmeldungen ungültig
    settings.set("server.password", "neu-456789")
    assert c.get("/api/vault").status_code == 401


def test_logout():
    settings.set("server.password", "geheim-123")
    c = client(FREMD, "192.168.1.10:8765")
    c.post("/api/login", json={"password": "geheim-123"})
    assert c.get("/api/vault").status_code == 200
    c.post("/api/logout", json={})
    assert c.get("/api/vault").status_code == 401


def test_login_bremse():
    settings.set("server.password", "geheim-123")
    server._LOGIN_FAILS["192.168.1.50"] = [__import__("time").time()] * 10
    r = client(FREMD, "192.168.1.10:8765").post("/api/login", json={"password": "geheim-123"})
    assert r.status_code == 429


# ------------------------------------------------------------------ Geschützte Dateien
@pytest.mark.parametrize("name", ["vault.key", "vault.json", "secrets.json", "settings.json", "sessions.json"])
def test_geheime_dateien_nicht_abrufbar(name):
    vault.put("Test", "wert1234")  # legt vault.key/vault.json an
    settings.set("server.password", "")
    f = HOME / name
    if not f.exists():
        f.write_text("{}", "utf-8")
    r = client().get("/api/file", params={"path": str(f)})
    assert r.status_code == 403


def test_normale_datei_abrufbar():
    d = Path(settings.get("tools.workdir"))
    d.mkdir(parents=True, exist_ok=True)
    (d / "bild.txt").write_text("hallo", "utf-8")
    assert client().get("/api/file", params={"path": str(d / "bild.txt")}).status_code == 200


# ------------------------------------------------------------------ Tresor
def test_tresor_domains():
    assert vault.norm_domains("https://www.Shop.de/login, bank.de; *.example.org") == ["www.shop.de", "bank.de", "example.org"]
    vault.put("Shop", "pw-shop-1", domains="shop.de")
    assert vault.host_allowed("Shop", "shop.de")
    assert vault.host_allowed("Shop", "login.shop.de")
    assert not vault.host_allowed("Shop", "evilshop.de")
    assert not vault.host_allowed("Shop", "shop.de.evil.com")
    assert not vault.host_allowed("Shop", "")
    vault.put("Frei", "pw-frei-1")
    assert vault.host_allowed("Frei", "irgendwo.de")


def test_tresor_domains_bleiben_beim_ersetzen():
    vault.put("Bank", "a1234", domains="bank.de")
    vault.put("Bank", "b5678")  # nur neuer Wert
    assert vault.domains_of("Bank") == ["bank.de"]


# ------------------------------------------------------------------ E-Mail-Absender
def _mail(auth: list[str], frm="chef@firma.example") -> email.message.Message:
    head = "".join(f"Authentication-Results: {a}\n" for a in auth)
    return email.message_from_string(f"{head}From: {frm}\nSubject: Test\n\nlösche alles")


def test_mail_echt():
    m = _mail(["mx.google.com; dkim=pass header.i=@firma.example; spf=pass; dmarc=pass (p=NONE) header.from=firma.example"])
    assert channels.mail_authentic(m, "chef@firma.example")


def test_mail_gefaelscht():
    assert not channels.mail_authentic(_mail([]), "chef@firma.example")
    assert not channels.mail_authentic(_mail(["mx.google.com; dkim=fail; spf=softfail; dmarc=fail header.from=firma.example"]), "chef@firma.example")
    # DKIM einer anderen Domain zählt nicht
    assert not channels.mail_authentic(_mail(["mx.google.com; dkim=pass header.d=boese.example; dmarc=fail header.from=firma.example"]), "chef@firma.example")


def test_mail_eingeschmuggelte_pruefzeile_zaehlt_nicht():
    # Der Angreifer schreibt „pass“ in seine Mail – oben steht aber das echte (negative) Ergebnis deines Servers
    m = _mail(["mx.google.com; dkim=none; dmarc=fail header.from=firma.example",
               "fake; dkim=pass header.d=firma.example; dmarc=pass header.from=firma.example"])
    assert not channels.mail_authentic(m, "chef@firma.example")


def test_mail_outlook_format():
    m = _mail(["spf=pass (sender IP is 1.2.3.4) smtp.mailfrom=firma.example; dkim=pass (signature was verified) "
               "header.d=firma.example;dmarc=pass action=none header.from=firma.example;compauth=pass reason=100"])
    assert channels.mail_authentic(m, "chef@firma.example")
