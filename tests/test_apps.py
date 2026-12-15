"""Tests für „Apps“: MCP-Verzeichnis, Home Assistant, Rechte pro App, Schlüssel und die Verbindung übers Netz.

Start:  python -m pytest tests -q
Läuft mit einem leeren, eigenen Datenordner (FLEXANO_HOME) – deine echten Daten werden nicht angefasst. Kein Internet nötig.
"""
from __future__ import annotations

import asyncio
import json
import os
import sys
import tempfile
from pathlib import Path

import pytest

# ein gemeinsamer, leerer Test-Datenordner für alle Testdateien (nie dein echter Flexano-Ordner)
HOME = Path(os.environ.get("FLEXANO_TEST_HOME") or tempfile.mkdtemp(prefix="flexano-test-"))
os.environ["FLEXANO_TEST_HOME"] = os.environ["FLEXANO_HOME"] = str(HOME)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import httpx  # noqa: E402

from flexano.config import settings  # noqa: E402
from flexano import appkatalog, mcp, tools  # noqa: E402

REG_ITEM = {
    "server": {"name": "io.github.beispiel/wetter", "title": "Wetter", "description": "Wetterdaten", "version": "1.2.0",
               "repository": {"url": "https://github.com/beispiel/wetter"},
               "packages": [{"registryType": "npm", "identifier": "@beispiel/wetter-mcp", "version": "1.2.0",
                             "transport": {"type": "stdio"},
                             "environmentVariables": [{"name": "WETTER_API_KEY", "description": "Key", "isRequired": True},
                                                      {"name": "STADT", "description": "Ort"}]},
                            {"registryType": "pypi", "identifier": "wetter-mcp", "version": "1.2.0", "transport": {"type": "stdio"}}],
               "remotes": [{"type": "streamable-http", "url": "https://wetter.example/mcp",
                            "headers": [{"name": "Authorization", "isSecret": True, "isRequired": True}]}]},
    "_meta": {"io.modelcontextprotocol.registry/official": {"status": "active", "isLatest": True}},
}


@pytest.fixture(autouse=True)
def frisch():
    settings.set("mcp.servers", [])
    mcp._servers.clear()
    yield
    mcp._servers.clear()


# ------------------------------------------------------------------ Verzeichnis
def test_verzeichnis_eintrag_lesen():
    e = appkatalog._entry(REG_ITEM)
    assert e["title"] == "Wetter" and e["publisher"] == "io.github.beispiel"
    kinds = [o["kind"] for o in e["options"]]
    assert kinds == ["npm", "pypi", "remote"]
    npm = e["options"][0]
    assert npm["command"] == "npx" and npm["args"] == ["-y", "@beispiel/wetter-mcp@1.2.0"]
    key = next(f for f in npm["fields"] if f["env"] == "WETTER_API_KEY")
    assert key["secret"] and key["required"]
    assert not next(f for f in npm["fields"] if f["env"] == "STADT")["secret"]


def test_alte_versionen_werden_ausgeblendet():
    alt = json.loads(json.dumps(REG_ITEM))
    alt["_meta"]["io.modelcontextprotocol.registry/official"]["isLatest"] = False
    assert appkatalog._entry(alt) is None


def test_geheimnisse_kommen_nicht_in_die_einstellungen():
    e = appkatalog._entry(REG_ITEM)
    conf, secrets = appkatalog.registry_conf(e, e["options"][0], {"wetter_api_key": "geheim123", "stadt": "Köln"})
    assert conf["env"] == {"WETTER_API_KEY": "${wetter_api_key}", "STADT": "Köln"}
    assert secrets == {"wetter_api_key": "geheim123"}
    appkatalog.add(conf, secrets)
    assert "geheim123" not in json.dumps(settings.get("mcp.servers"))
    assert settings.secret(mcp.secret_key("wetter", "wetter_api_key")) == "geheim123"
    assert mcp._fill(conf["env"], "wetter")["WETTER_API_KEY"] == "geheim123"


def test_pflichtfeld_fehlt():
    e = appkatalog._entry(REG_ITEM)
    with pytest.raises(ValueError):
        appkatalog.registry_conf(e, e["options"][0], {})


@pytest.mark.parametrize("args", [["-y", "--registry=http://boese"], ["-y", "paket", "--extra"], ["--evil"], []])
def test_keine_fremden_befehle_ueber_das_verzeichnis(args):
    e = appkatalog._entry(REG_ITEM)
    opt = dict(e["options"][0], args=args, fields=[])
    with pytest.raises(ValueError):
        appkatalog.registry_conf(e, opt, {})


def test_befehl_kommt_nie_vom_browser():
    e = appkatalog._entry(REG_ITEM)
    opt = dict(e["options"][0], command="cmd.exe", fields=[])
    conf, _ = appkatalog.registry_conf(e, opt, {})
    assert conf["command"] == "npx"  # egal, was geschickt wird


def test_apps_im_netz_nur_https():
    e = appkatalog._entry(REG_ITEM)
    opt = dict(e["options"][2], url="http://unsicher.example/mcp")
    with pytest.raises(ValueError):
        appkatalog.registry_conf(e, opt, {"authorization": "x"})


# ------------------------------------------------------------------ Home Assistant
def test_home_assistant():
    conf, secrets = appkatalog._featured_conf("homeassistant", {"url": "http://ha.local:8123/", "token": "abc"})
    assert conf["url"] == "http://ha.local:8123/api/mcp"
    assert conf["headers"] == {"Authorization": "Bearer ${token}"}
    assert secrets == {"token": "abc"}
    conf2, _ = appkatalog._featured_conf("homeassistant", {"url": "http://ha.local:8123/api/mcp", "token": "abc"})
    assert conf2["url"] == "http://ha.local:8123/api/mcp"  # nicht doppelt anhängen
    with pytest.raises(ValueError):
        appkatalog._featured_conf("homeassistant", {"url": "ha.local", "token": "abc"})


def test_home_assistant_ohne_token_heisst_anmelden_per_klick():
    conf, secrets = appkatalog._featured_conf("homeassistant", {"url": "http://ha.local:8123", "token": ""})
    assert conf["auth"] == "oauth" and conf["headers"] == {} and secrets == {}


def test_fehlender_token_wird_gemeldet():
    conf = {"name": "homeassistant", "url": "http://ha.local:8123/api/mcp", "headers": {"Authorization": "Bearer ${token}"}}
    c = appkatalog.add(conf, {})
    assert mcp.missing_secrets(c) == ["token"]
    appkatalog.update(c["name"], {"secrets": {"token": "neu"}})
    assert mcp.missing_secrets(c) == []


def test_entfernen_loescht_auch_den_schluessel():
    conf, secrets = appkatalog._featured_conf("homeassistant", {"url": "http://ha.local:8123", "token": "abc"})
    c = appkatalog.add(conf, secrets)
    appkatalog.remove(c["name"])
    assert settings.get("mcp.servers") == []
    assert settings.secret(mcp.secret_key(c["name"], "token")) == ""


def test_gleicher_name_wird_nicht_ueberschrieben():
    a = appkatalog.add({"name": "x", "url": "https://a.example/mcp"}, {})
    b = appkatalog.add({"name": "x", "url": "https://b.example/mcp"}, {})
    assert (a["name"], b["name"]) == ("x", "x-2")


# ------------------------------------------------------------------ Home Assistant installieren (Docker)
def test_ha_docker_befehl_ist_der_offizielle():
    cmd = appkatalog.ha_docker_command("Europe/Berlin")
    assert cmd[:3] == ["docker", "run", "-d"] and cmd[-1] == "ghcr.io/home-assistant/home-assistant:stable"
    assert "TZ=Europe/Berlin" in cmd and f"{appkatalog.HA_DIR}:/config" in cmd and "--restart=unless-stopped" in cmd
    assert ("--network=host" in cmd) == sys.platform.startswith("linux")


def test_ha_installieren_ohne_docker(monkeypatch):
    monkeypatch.setattr(appkatalog, "which", lambda c: None)
    asyncio.run(appkatalog.ha_install())
    assert "Docker fehlt" in appkatalog.HA_INSTALL["error"] and not appkatalog.HA_INSTALL["running"]


def test_ha_installieren_mit_docker(monkeypatch, tmp_path):
    """Nachgebautes Docker: merkt sich die Befehle; Home Assistant „antwortet“ sofort."""
    calls = []

    class P:
        returncode = 0

        def __init__(self, args):
            self.args = args

        async def communicate(self):
            return (b"" if self.args[1] != "ps" else b"\n"), b""

    async def fake_exec(*args, **k):
        calls.append(args[1:])
        return P(args)
    monkeypatch.setattr(appkatalog, "which", lambda c: "docker" if c == "docker" else None)
    monkeypatch.setattr(asyncio, "create_subprocess_exec", fake_exec)
    monkeypatch.setattr(appkatalog, "HA_DIR", tmp_path / "ha")
    real = httpx.AsyncClient
    monkeypatch.setattr(httpx, "AsyncClient", lambda *a, **k: real(transport=httpx.MockTransport(lambda r: httpx.Response(200, json=[]))))
    asyncio.run(appkatalog.ha_install())
    assert appkatalog.HA_INSTALL["done"] and not appkatalog.HA_INSTALL["error"], appkatalog.HA_INSTALL
    assert [c[0] for c in calls] == ["info", "ps", "pull", "run"]


# ------------------------------------------------------------------ Rechte pro App
class FakeServer:
    kind = "stdio"
    error = ""

    def __init__(self, access):
        self.name = "test"
        self.conf = {"name": "test", "title": "Test-App", "access": access}
        self.tools = [{"name": "lesen", "annotations": {"readOnlyHint": True}}, {"name": "schalten"}]
        self.calls = []

    async def call(self, method, params, timeout=120):
        self.calls.append(params)
        return {"content": [{"type": "text", "text": "erledigt"}]}


class Ctx:
    allowed, source, session_id = None, "test", ""

    def __init__(self, tainted=""):
        self.stats = {"errors": 0, "tools": [], "tool_calls": 0, **({"tainted": tainted} if tainted else {})}
        self.asked = []

    async def approve(self, name, reason, args):
        self.asked.append(reason)
        return False

    async def emit(self, ev):
        pass


def _run(access, tainted="", tool="schalten"):
    t = _names(access)[tool]
    ctx = Ctx(tainted)
    import flexano.mcp as m
    orig = m.get
    m.get = lambda n: t if n == t.name else None
    try:
        res, err = asyncio.run(tools.run_tool(t.name, {}, ctx))
    finally:
        m.get = orig
    return res, err, ctx


def test_steuern_ohne_fremde_inhalte_fragt_nicht():
    settings.set("access.level", "nachfragen")
    res, err, ctx = _run("steuern")
    assert not ctx.asked and not err and "erledigt" in res


def test_steuern_nach_fremden_inhalten_fragt():
    """Hat Flexano vorher eine Webseite gelesen, darf diese die App nicht ungefragt schalten lassen."""
    settings.set("access.level", "voll")
    try:
        res, err, ctx = _run("steuern", tainted="web_fetch")
        assert ctx.asked and err
    finally:
        settings.set("access.level", "nachfragen")


def test_steuern_nach_lesen_bei_derselben_app_fragt_nicht():
    res, err, ctx = _run("steuern", tainted="mcp__test__lesen")
    assert not ctx.asked and not err


def test_webseite_bleibt_gemerkt_auch_nach_app_lesen():
    """Webseite → dann App gelesen → App schalten: muss trotzdem fragen (die Webseite zählt weiter)."""
    t = _names("steuern")["schalten"]
    ctx = Ctx()
    ctx.stats["tainted"] = "mcp__test__lesen"
    ctx.stats["taint_sources"] = ["web_fetch", "mcp__test__lesen"]
    import flexano.mcp as m
    orig, m.get = m.get, (lambda n: t if n == t.name else None)
    try:
        res, err = asyncio.run(tools.run_tool(t.name, {}, ctx))
    finally:
        m.get = orig
    assert ctx.asked and err


def test_lesen_nach_fremden_inhalten_geht_weiter():
    res, err, ctx = _run("steuern", tainted="web_fetch", tool="lesen")
    assert not ctx.asked and not err


def _names(access):
    mcp._servers["test"] = FakeServer(access)
    return {t.name.split("__")[-1]: t for t in mcp.tools()}


def test_recht_lesen_blendet_aenderungen_aus():
    assert set(_names("lesen")) == {"lesen"}


def test_recht_nachfragen():
    t = _names("nachfragen")
    assert t["lesen"].needs_approval is None
    assert "Test-App" in t["schalten"].needs_approval({}) and t["schalten"].force_ask


def test_recht_steuern():
    t = _names("steuern")
    assert t["schalten"].needs_approval is None and not t["schalten"].force_ask


def test_nachfragen_gilt_auch_bei_voll(monkeypatch):
    """Steht Flexano auf „Voll“, muss eine App auf „nachfragen“ trotzdem fragen."""
    settings.set("access.level", "voll")
    t = _names("nachfragen")["schalten"]
    asked = []

    class Ctx:
        allowed, source, session_id, stats = None, "test", "", {"errors": 0}

        async def approve(self, name, reason, args):
            asked.append(reason)
            return False

        async def emit(self, ev):
            pass
    monkeypatch.setattr(mcp, "get", lambda n: t if n == t.name else None)
    res, err = asyncio.run(tools.run_tool(t.name, {}, Ctx()))
    assert asked and err
    settings.set("access.level", "nachfragen")


# ------------------------------------------------------------------ Verbindung übers Netz (nachgebauter Server)
def test_http_verbindung_mit_sitzung_und_sse():
    seen = []

    def handler(req: httpx.Request):
        msg = json.loads(req.content)
        seen.append((msg.get("method"), req.headers.get("mcp-session-id"), req.headers.get("authorization")))
        if msg.get("method") == "initialize":
            return httpx.Response(200, json={"jsonrpc": "2.0", "id": msg["id"], "result": {"protocolVersion": mcp.PROTOCOL}},
                                  headers={"Mcp-Session-Id": "sitzung-1"})
        if "id" not in msg:
            return httpx.Response(202)
        if msg["method"] == "tools/list":
            body = "event: message\ndata: " + json.dumps({"jsonrpc": "2.0", "id": msg["id"],
                                                         "result": {"tools": [{"name": "licht_an"}]}}) + "\n\n"
            return httpx.Response(200, text=body, headers={"content-type": "text/event-stream"})
        if msg["method"] == "tools/call":
            return httpx.Response(200, json={"jsonrpc": "2.0", "id": msg["id"],
                                             "result": {"content": [{"type": "text", "text": "Licht ist an"}]}})
        return httpx.Response(400)

    settings.set_secret(mcp.secret_key("ha", "token"), "tok")
    s = mcp.HttpServer({"name": "ha", "url": "http://ha.test/api/mcp", "headers": {"Authorization": "Bearer ${token}"}})

    async def run():
        s._client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
        await s.start()
        r = await s.call("tools/call", {"name": "licht_an", "arguments": {}})
        await s.stop()
        return r
    r = asyncio.run(run())
    assert [t["name"] for t in s.tools] == ["licht_an"]
    assert r["content"][0]["text"] == "Licht ist an"
    assert seen[0] == ("initialize", None, "Bearer tok")
    assert all(sid == "sitzung-1" for m, sid, _ in seen[1:])


def test_http_falscher_token():
    settings.set_secret(mcp.secret_key("ha-falsch", "token"), "falsch")
    s = mcp.HttpServer({"name": "ha-falsch", "url": "http://ha.test/api/mcp", "headers": {"Authorization": "Bearer ${token}"}})

    async def run():
        s._client = httpx.AsyncClient(transport=httpx.MockTransport(lambda r: httpx.Response(401)))
        await s.start()
    with pytest.raises(RuntimeError, match="Zugang abgelehnt"):
        asyncio.run(run())


def test_fehlende_schluessel_starten_nicht():
    s = asyncio.run(mcp.start_one({"name": "ohne-token", "url": "http://ha.test/api/mcp", "headers": {"Authorization": "Bearer ${token}"}}))
    assert "token" in s.error
