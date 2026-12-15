"""Tests: Grundfähigkeiten – Heimnetz, HTTP-Schnittstellen, SSH, Fire TV/Android (ADB) – samt Sicherheitsregeln.

Start:  python -m pytest tests -q   (ohne Internet; SSH-Test nur, wenn „asyncssh“ installiert ist)
"""
from __future__ import annotations

import asyncio
import json
import os
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

HOME = Path(os.environ.get("FLEXANO_TEST_HOME") or tempfile.mkdtemp(prefix="flexano-test-"))
os.environ["FLEXANO_TEST_HOME"] = os.environ["FLEXANO_HOME"] = str(HOME)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from flexano import grundlagen as g  # noqa: E402
from flexano.config import settings  # noqa: E402
from flexano.extensions import EXT_DIR  # noqa: E402
from flexano.tools import TOOLS, access_check, taint_sensitive  # noqa: E402


def run(c):
    return asyncio.run(c)


class Ctx:
    def __init__(self, ok=True):
        self.ok, self.asked = ok, []
        self.stats = {"tool_calls": 0, "errors": 0, "tools": []}

    async def approve(self, tool, reason, args=None):
        self.asked.append(tool)
        return self.ok

    async def emit(self, ev):
        pass


def test_werkzeuge_angemeldet():
    for n in ("network", "ssh", "adb", "http_request"):
        assert TOOLS[n].group == "system"  # standardmäßig an


# ------------------------------------------------------------------ Sicherheit
def test_aendernde_aktionen_fragen():
    assert TOOLS["http_request"].needs_approval({"url": "http://x", "method": "GET"}) is None
    assert "POST" in TOOLS["http_request"].needs_approval({"url": "http://x", "method": "post"})
    assert "uname" in TOOLS["ssh"].needs_approval({"action": "run", "host": "pi@1.2.3.4", "command": "uname"})
    assert TOOLS["ssh"].needs_approval({"action": "test", "host": "1.2.3.4"}) is None
    assert TOOLS["adb"].needs_approval({"action": "key", "value": "home"}) is None
    assert TOOLS["adb"].needs_approval({"action": "shell", "command": "reboot"})


def test_nach_fremden_inhalten_nur_mit_rueckfrage():
    assert taint_sensitive("ssh", {"action": "run"}) and not taint_sensitive("ssh", {"action": "test"})
    assert taint_sensitive("http_request", {"method": "DELETE"}) and not taint_sensitive("http_request", {})
    assert taint_sensitive("adb", {"action": "shell"}) and not taint_sensitive("adb", {"action": "key"})


def test_nur_lesen_modus():
    settings.set("access.level", "nur_lesen")
    try:
        assert access_check("ssh", {"action": "run"})[0]
        assert not access_check("ssh", {"action": "test"})[0]
        assert access_check("adb", {"action": "key"})[0] and not access_check("adb", {"action": "info"})[0]
        assert access_check("http_request", {"method": "POST"})[0] and not access_check("http_request", {})[0]
    finally:
        settings.set("access.level", "nachfragen")


def test_erweiterungen_nicht_von_hand_schreiben():
    msg, _ = access_check("write_file", {"path": str(EXT_DIR / "x" / "main.py")})
    assert "feature_build" in msg


def test_ki_darf_eigene_schnittstelle_nicht_aufrufen():
    port = int(settings.get("server.port") or 8765)
    res = run(TOOLS["http_request"].fn({"url": f"http://127.0.0.1:{port}/api/approvals/1", "method": "POST", "json": {"ok": True}}, Ctx()))
    assert res.startswith("Blockiert")


# ------------------------------------------------------------------ HTTP gegen einen kleinen Test-Server
class _H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        self._send({"weg": self.path, "auth": self.headers.get("Authorization", "")})

    def do_POST(self):
        n = int(self.headers.get("Content-Length") or 0)
        self._send({"bekommen": json.loads(self.rfile.read(n) or b"{}")})

    def _send(self, obj):
        b = json.dumps(obj).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)


@pytest.fixture(scope="module")
def web():
    srv = HTTPServer(("127.0.0.1", 0), _H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield srv.server_address[1]
    srv.shutdown()


def test_http_get_und_post(web):
    r = run(TOOLS["http_request"].fn({"url": f"127.0.0.1:{web}/relay/0?turn=on", "headers": {"Authorization": "Bearer x"}}, Ctx()))
    assert "HTTP 200" in r and "/relay/0?turn=on" in r and "Bearer x" in r
    r = run(TOOLS["http_request"].fn({"url": f"http://127.0.0.1:{web}/", "method": "POST", "json": {"an": True}}, Ctx()))
    assert '"an": true' in r


def test_ports_finden_offenen_port(web):
    r = run(TOOLS["network"].fn({"action": "ports", "host": "127.0.0.1", "ports": f"{web},{web + 1}"}, Ctx()))
    assert f"offen {web}" in r


# ------------------------------------------------------------------ Netzwerk-Helfer
def test_ports_lesen():
    assert g._parse_ports("22, 80,8000-8002") == [22, 80, 8000, 8001, 8002]


def test_wake_on_lan_prueft_adresse():
    with pytest.raises(ValueError):
        g.wake_on_lan("kein-mac")


def test_eigene_adresse():
    assert run(TOOLS["network"].fn({"action": "dns", "host": "localhost"}, Ctx())).startswith("localhost →")
    assert g.own_ip().count(".") == 3


def test_geraete_erkennen():
    assert "Fire TV" in g._guess("amazon-1a2b3c", [5555])
    assert g._guess("", [62078]) == "iPhone/iPad"


# ------------------------------------------------------------------ Fire TV / Android
def test_adb_ohne_werkzeuge_nur_mit_erlaubnis(monkeypatch):
    monkeypatch.setattr(g, "adb_path", lambda: "")
    ctx = Ctx(False)
    res = run(TOOLS["adb"].fn({"action": "devices"}, ctx))
    assert ctx.asked == ["adb_install"] and "nicht erlaubt" in res


def test_adb_tasten_und_geraet(monkeypatch):
    calls = []

    async def fake(*cmd, timeout=20, binary=False):
        calls.append(cmd)
        return 0, ""
    monkeypatch.setattr(g, "adb_path", lambda: "adb")
    monkeypatch.setattr(g, "_run", fake)
    assert "✅" in run(TOOLS["adb"].fn({"action": "key", "value": "down down ok", "device": "192.168.1.50"}, Ctx()))
    assert calls[-1] == ("adb", "-s", "192.168.1.50:5555", "shell", "input", "keyevent", "20", "20", "23")
    assert "Unbekannte Taste" in run(TOOLS["adb"].fn({"action": "key", "value": "zaubern"}, Ctx()))
    run(TOOLS["adb"].fn({"action": "open", "target": "netflix"}, Ctx()))
    assert "com.netflix.ninja" in calls[-1]


# ------------------------------------------------------------------ SSH (echter kleiner SSH-Server im Test)
def test_ssh_paket_nur_mit_erlaubnis():
    ctx = Ctx(False)
    assert "nicht erlaubt" in run(g._need_package(ctx, "gibtsganzsichernicht_xyz123", "SSH")) and ctx.asked == ["pakete"]


def test_ssh_ziel_lesen():
    assert g._ssh_target({"host": "pi@raspi.local:2222"}) == ("pi", "raspi.local", 2222)


def test_ssh_befehl_datei_und_schluesselwechsel(tmp_path):
    asyncssh = pytest.importorskip("asyncssh")

    class Srv(asyncssh.SSHServer):
        def begin_auth(self, username):
            return True

        def password_auth_supported(self):
            return True

        def validate_password(self, username, password):
            return username == "pi" and password == "geheim"

    async def handle(process):
        process.stdout.write(f"lief: {process.command}\n")
        process.exit(0)

    async def main():
        out = {}
        key = asyncssh.generate_private_key("ssh-ed25519")
        srv = await asyncssh.create_server(Srv, "127.0.0.1", 0, server_host_keys=[key], process_factory=handle, sftp_factory=True)
        port = srv.sockets[0].getsockname()[1]
        base = {"host": "pi@127.0.0.1", "port": port, "password": "geheim"}
        out["falsch"] = await TOOLS["ssh"].fn({**base, "action": "test", "password": "falsch"}, Ctx())
        out["run"] = await TOOLS["ssh"].fn({**base, "action": "run", "command": "hostname"}, Ctx())
        src = tmp_path / "hallo.txt"
        src.write_text("Servus", "utf-8")
        out["up"] = await TOOLS["ssh"].fn({**base, "action": "upload", "local": str(src), "remote": str(tmp_path / "oben.txt")}, Ctx())
        srv.close()
        await srv.wait_closed()
        # Gleicher Rechner, anderer Schlüssel → Warnung statt Verbindung
        srv2 = await asyncssh.create_server(Srv, "127.0.0.1", port, server_host_keys=[asyncssh.generate_private_key("ssh-ed25519")],
                                            process_factory=handle)
        out["neu"] = await TOOLS["ssh"].fn({**base, "action": "run", "command": "x"}, Ctx())
        srv2.close()
        return out
    out = run(main())
    assert "abgelehnt" in out["falsch"]
    assert "lief: hostname" in out["run"] and "Exit-Code 0" in out["run"]
    assert (tmp_path / "oben.txt").read_text("utf-8") == "Servus" and "✅" in out["up"]
    assert "ACHTUNG" in out["neu"]
