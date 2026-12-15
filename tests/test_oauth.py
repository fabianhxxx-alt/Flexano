"""Tests für „Anmelden per Klick“ (OAuth für Apps) – mit einem nachgebauten Dienst, ohne Internet.

Start:  python -m pytest tests -q
"""
from __future__ import annotations

import asyncio
import base64
import hashlib
import json
import os
import sys
import tempfile
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest

# ein gemeinsamer, leerer Test-Datenordner für alle Testdateien (nie dein echter Flexano-Ordner)
HOME = Path(os.environ.get("FLEXANO_TEST_HOME") or tempfile.mkdtemp(prefix="flexano-test-"))
os.environ["FLEXANO_TEST_HOME"] = os.environ["FLEXANO_HOME"] = str(HOME)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import httpx  # noqa: E402

from flexano import mcp, mcp_oauth  # noqa: E402
from flexano.config import settings  # noqa: E402

APP = "https://dienst.example"
MCP_URL = APP + "/mcp"


class FakeDienst:
    """Nachgebauter Dienst: MCP-Server + Anmelde-Server (mit oder ohne Selbst-Registrierung)."""

    def __init__(self, registration=True):
        self.registration = registration
        self.codes, self.tokens, self.refresh = {}, set(), {}
        self.seen = []
        self.n = 0

    def __call__(self, req: httpx.Request) -> httpx.Response:
        u = urlsplit(str(req.url))
        self.seen.append((req.method, u.path))
        if u.path == "/mcp":
            auth = req.headers.get("authorization", "")
            if auth.removeprefix("Bearer ") not in self.tokens:
                return httpx.Response(401, headers={"WWW-Authenticate": f'Bearer resource_metadata="{APP}/.well-known/oauth-protected-resource"'})
            msg = json.loads(req.content)
            if "id" not in msg:
                return httpx.Response(202)
            res = {"tools": [{"name": "hallo"}]} if msg["method"] == "tools/list" else {}
            return httpx.Response(200, json={"jsonrpc": "2.0", "id": msg["id"], "result": res})
        if u.path == "/.well-known/oauth-protected-resource":
            return httpx.Response(200, json={"resource": MCP_URL, "authorization_servers": [APP]})
        if u.path == "/.well-known/oauth-authorization-server":
            meta = {"issuer": APP, "authorization_endpoint": APP + "/authorize", "token_endpoint": APP + "/token",
                    "code_challenge_methods_supported": ["S256"]}
            if self.registration:
                meta["registration_endpoint"] = APP + "/register"
            return httpx.Response(200, json=meta)
        if u.path == "/register":
            body = json.loads(req.content)
            assert body["token_endpoint_auth_method"] == "none"
            return httpx.Response(201, json={"client_id": "client-123", "redirect_uris": body["redirect_uris"]})
        if u.path == "/token":
            f = parse_qs(req.content.decode())
            self.n += 1
            if f["grant_type"] == ["authorization_code"]:
                c = self.codes.pop(f["code"][0], None)
                ver = f["code_verifier"][0]
                good = c and base64.urlsafe_b64encode(hashlib.sha256(ver.encode()).digest()).rstrip(b"=").decode() == c["challenge"]
                if not good or f["redirect_uri"][0] != c["redirect"] or f["resource"][0] != MCP_URL:
                    return httpx.Response(400, json={"error": "invalid_grant"})
            elif f["grant_type"] == ["refresh_token"]:
                if f["refresh_token"][0] not in self.refresh:
                    return httpx.Response(400, json={"error": "invalid_grant"})
            tok, ref = f"tok-{self.n}", f"ref-{self.n}"
            self.tokens.add(tok)
            self.refresh[ref] = True
            return httpx.Response(200, json={"access_token": tok, "refresh_token": ref, "expires_in": 3600, "token_type": "Bearer"})
        return httpx.Response(404)

    def authorize(self, url: str) -> tuple[str, str]:
        """So tut, als hätte sich der Nutzer im Browser angemeldet: gibt (state, code) zurück."""
        q = {k: v[0] for k, v in parse_qs(urlsplit(url).query).items()}
        assert q["response_type"] == "code" and q["code_challenge_method"] == "S256" and q["resource"] == MCP_URL
        code = f"code-{len(self.codes)}"
        self.codes[code] = {"challenge": q["code_challenge"], "redirect": q["redirect_uri"]}
        return q["state"], code


@pytest.fixture
def dienst(monkeypatch):
    d = FakeDienst()
    real = httpx.AsyncClient

    def client(*a, **k):
        k.pop("verify", None)
        return real(*a, transport=httpx.MockTransport(d), **k)
    monkeypatch.setattr(httpx, "AsyncClient", client)
    mcp_oauth.logout("dienst")
    yield d
    mcp_oauth.logout("dienst")


def _login(d, base="http://localhost:8765"):
    url = asyncio.run(mcp_oauth.start("dienst", MCP_URL, base))
    q = {k: v[0] for k, v in parse_qs(urlsplit(url).query).items()}
    state, code = d.authorize(url)
    return q, asyncio.run(mcp_oauth.finish(state, code))


def test_ohne_anmeldung_wird_anmelden_angeboten(dienst):
    s = asyncio.run(mcp.start_one({"name": "dienst", "url": MCP_URL}))
    assert s.needs_login and "Anmelden" in s.error


def test_anmelden_mit_selbst_registrierung(dienst):
    q, app = _login(dienst)
    assert app == "dienst" and q["client_id"] == "client-123"
    assert q["redirect_uri"] == "http://localhost:8765/api/apps/oauth/callback"
    assert mcp_oauth.logged_in("dienst")
    s = asyncio.run(mcp.start_one({"name": "dienst", "url": MCP_URL, "auth": "oauth"}))
    assert not s.error and [t["name"] for t in s.tools] == ["hallo"]


def test_anmelden_ohne_registrierung_nimmt_adresse_als_kennung(dienst):
    dienst.registration = False  # wie Home Assistant
    q, _ = _login(dienst)
    assert q["client_id"] == "http://localhost:8765/"


def test_state_nur_einmal_gueltig(dienst):
    url = asyncio.run(mcp_oauth.start("dienst", MCP_URL, "http://localhost:8765"))
    state, code = dienst.authorize(url)
    asyncio.run(mcp_oauth.finish(state, code))
    with pytest.raises(RuntimeError):
        asyncio.run(mcp_oauth.finish(state, code))
    with pytest.raises(RuntimeError):
        asyncio.run(mcp_oauth.finish("erfunden", "x"))


def test_token_wird_selbst_erneuert(dienst):
    _login(dienst)
    d = mcp_oauth._load("dienst")
    d["expires_at"] = 0  # abgelaufen
    mcp_oauth._save("dienst", d)
    new = asyncio.run(mcp_oauth.access_token("dienst"))
    assert new != d["access_token"] and new in dienst.tokens


def test_ungueltiger_token_wird_erneuert_und_nochmal_versucht(dienst):
    _login(dienst)
    dienst.tokens.clear()  # Dienst hat alle Token vergessen → 401 → Erneuern → klappt
    s = asyncio.run(mcp.start_one({"name": "dienst", "url": MCP_URL, "auth": "oauth"}))
    assert not s.error, s.error


def test_kaputte_erneuerung_heisst_neu_anmelden(dienst):
    _login(dienst)
    dienst.tokens.clear()
    dienst.refresh.clear()
    s = asyncio.run(mcp.start_one({"name": "dienst", "url": MCP_URL, "auth": "oauth"}))
    assert s.needs_login and not mcp_oauth.logged_in("dienst")


def test_token_liegt_nicht_in_den_einstellungen(dienst):
    _login(dienst)
    assert "tok-" not in json.dumps(settings.data)


def test_unverschluesselter_anmeldeserver_wird_abgelehnt():
    with pytest.raises(RuntimeError):
        mcp_oauth._check_url("http://boese.example/token", "https://dienst.example/mcp")
    mcp_oauth._check_url("http://ha.local:8123/auth/token", "http://ha.local:8123/api/mcp")  # Heimnetz-App über http: erlaubt
