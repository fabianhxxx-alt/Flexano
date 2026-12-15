"""MCP-Server anbinden (Model Context Protocol) – lokal (stdio) oder übers Netz (Streamable HTTP).

In den Einstellungen unter mcp.servers, z. B.:
  {"name": "files", "command": "npx", "args": ["-y", "@modelcontextprotocol/server-filesystem", "/home/DEIN-NAME"], "enabled": true}
  {"name": "homeassistant", "url": "http://homeassistant.local:8123/api/mcp",
   "headers": {"Authorization": "Bearer ${token}"}, "access": "nachfragen", "enabled": true}

Geheimnisse (Token, API-Keys) stehen NICHT in den Einstellungen: „${feld}“ in env/headers/args/url wird beim Start
durch den gespeicherten Schlüssel „app_<name>_<feld>“ ersetzt (Einstellungen → Apps).

Rechte pro App („access“):
  steuern    – die KI darf alles direkt benutzen
  nachfragen – nur Lesen geht direkt, alles andere fragt vorher (Standard für neue Apps)
  lesen      – nur Werkzeuge, die laut App nichts verändern; der Rest ist ausgeblendet
"""
from __future__ import annotations
from .fehler import swallowed

import asyncio
import json
import os
import re

from .config import settings
from . import store

_servers: dict[str, "Server | HttpServer"] = {}
PROTOCOL = "2025-06-18"
CLIENT = {"name": "flexano", "version": "1.0"}
ACCESS = ("steuern", "nachfragen", "lesen")
_PH = re.compile(r"\$\{(\w+)\}")


def secret_key(app: str, field: str) -> str:
    return f"app_{re.sub(r'[^a-z0-9]+', '_', app.lower()).strip('_')}_{field}"


def _fill(value, app: str):
    """„${feld}“ durch den gespeicherten Schlüssel ersetzen (auch in Listen/Dicts)."""
    if isinstance(value, str):
        return _PH.sub(lambda m: settings.secret(secret_key(app, m.group(1))) or "", value)
    if isinstance(value, list):
        return [_fill(v, app) for v in value]
    if isinstance(value, dict):
        return {k: _fill(v, app) for k, v in value.items()}
    return value


def missing_secrets(conf: dict) -> list[str]:
    """Welche „${feld}“-Schlüssel fehlen noch?"""
    found = set(_PH.findall(json.dumps({k: conf.get(k) for k in ("env", "headers", "args", "url")})))
    return sorted(f for f in found if not settings.secret(secret_key(conf.get("name", ""), f)))


class Server:
    """Lokales Programm, spricht MCP über stdin/stdout."""
    kind = "stdio"

    def __init__(self, conf: dict):
        self.conf = conf
        self.name = conf["name"]
        self.proc = None
        self.tools: list = []
        self._id = 0
        self._pending: dict[int, asyncio.Future] = {}
        self.error = ""

    async def start(self):
        from .appkatalog import which, extra_path
        env = {**os.environ, **_fill(self.conf.get("env") or {}, self.name)}
        if extra_path():  # mitgeliefertes Node.js für npx-Apps
            env["PATH"] = extra_path() + os.pathsep + env.get("PATH", "")
        cmd = which(self.conf["command"]) or self.conf["command"]  # Windows: npx/uvx sind .cmd-Dateien; uvx auch aus der Flexano-Umgebung
        if not which(self.conf["command"]) and self.conf["command"] in ("npx", "uvx"):
            raise RuntimeError({"npx": "Node.js fehlt – unter Apps auf „Node.js laden“ drücken.",
                                "uvx": "uv fehlt – unter Apps auf „uv installieren“ drücken."}[self.conf["command"]])
        self.proc = await asyncio.create_subprocess_exec(cmd, *_fill(self.conf.get("args") or [], self.name),
                                                         stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
                                                         stderr=asyncio.subprocess.DEVNULL, env=env, limit=2 ** 24)
        asyncio.create_task(self._reader())
        await self.call("initialize", {"protocolVersion": PROTOCOL, "capabilities": {}, "clientInfo": CLIENT})
        await self._send({"jsonrpc": "2.0", "method": "notifications/initialized"})
        res = await self.call("tools/list", {})
        self.tools = res.get("tools", [])

    async def _send(self, msg):
        self.proc.stdin.write((json.dumps(msg) + "\n").encode())
        await self.proc.stdin.drain()

    async def _reader(self):
        while self.proc and self.proc.stdout:
            line = await self.proc.stdout.readline()
            if not line:
                break
            try:
                msg = json.loads(line)
            except Exception:
                continue
            fut = self._pending.pop(msg.get("id"), None) if "id" in msg else None
            if fut and not fut.done():
                if "error" in msg:
                    fut.set_exception(RuntimeError(msg["error"].get("message", str(msg["error"]))))
                else:
                    fut.set_result(msg.get("result", {}))

    async def call(self, method, params, timeout=120):
        self._id += 1
        fut = asyncio.get_running_loop().create_future()
        self._pending[self._id] = fut
        await self._send({"jsonrpc": "2.0", "id": self._id, "method": method, "params": params})
        return await asyncio.wait_for(fut, timeout)

    async def stop(self):
        if self.proc and self.proc.returncode is None:
            self.proc.kill()


def _parse_sse(text: str, want_id) -> dict | None:
    """Antwort aus einem Server-Sent-Events-Strom holen (die Nachricht mit unserer id)."""
    data, out = [], None
    for line in text.splitlines() + [""]:
        if line.startswith("data:"):
            data.append(line[5:].lstrip())
        elif not line.strip() and data:
            try:
                msg = json.loads("\n".join(data))
            except Exception:
                msg = None
            data = []
            if isinstance(msg, dict) and msg.get("id") == want_id:
                out = msg
    return out


class HttpServer:
    """App im Netz (z. B. Home Assistant), spricht MCP über „Streamable HTTP“."""
    kind = "http"

    def __init__(self, conf: dict):
        self.conf = conf
        self.name = conf["name"]
        self.tools: list = []
        self.error = ""
        self._id = 0
        self._session = ""
        self._client = None
        self.needs_login = False

    def _headers(self) -> dict:
        h = {"Accept": "application/json, text/event-stream", "Content-Type": "application/json",
             **{k: v for k, v in _fill(self.conf.get("headers") or {}, self.name).items() if v}}
        if self._session:
            h["Mcp-Session-Id"] = self._session
            h["MCP-Protocol-Version"] = PROTOCOL
        return h

    async def _post(self, msg: dict, timeout: float = 120):
        import httpx
        if self._client is None:
            self._client = httpx.AsyncClient(timeout=timeout, follow_redirects=True,
                                             verify=not self.conf.get("insecure_tls", False))
        from . import mcp_oauth
        url = _fill(self.conf["url"], self.name)
        oauth = self.conf.get("auth") == "oauth"
        for attempt in (0, 1):
            h = self._headers()
            if oauth:  # Anmelden per Klick: Token holen (und bei Bedarf selbst erneuern)
                h["Authorization"] = "Bearer " + await mcp_oauth.access_token(self.name, force_refresh=attempt == 1)
            r = await self._client.post(url, json=msg, headers=h, timeout=timeout)
            if r.status_code != 401 or not oauth:
                break
        if r.status_code == 401 and not oauth and "authorization" not in {k.lower() for k in h}:
            # ohne Token gefragt und der Dienst will eine Anmeldung → „Anmelden“ anbieten, falls er OAuth kann
            meta = mcp_oauth.metadata_url_from(r.headers.get("www-authenticate", ""))
            raise mcp_oauth.LoginNeeded(meta)
        if r.status_code == 401 and oauth:
            mcp_oauth.logout(self.name)
            raise mcp_oauth.LoginNeeded()
        if r.status_code in (401, 403):
            raise RuntimeError(f"Zugang abgelehnt ({r.status_code}) – stimmt der Schlüssel/Token?")
        if r.status_code == 404 and self._session:
            self._session = ""  # Sitzung abgelaufen → einmal neu anmelden
            raise ConnectionResetError("Sitzung abgelaufen")
        r.raise_for_status()
        sid = r.headers.get("mcp-session-id")
        if sid:
            self._session = sid
        return r

    async def call(self, method, params, timeout=120, _retry=True):
        self._id += 1
        rid = self._id
        try:
            r = await self._post({"jsonrpc": "2.0", "id": rid, "method": method, "params": params}, timeout)
        except ConnectionResetError:
            if not _retry:
                raise
            await self._initialize()
            return await self.call(method, params, timeout, _retry=False)
        ctype = r.headers.get("content-type", "")
        msg = _parse_sse(r.text, rid) if "text/event-stream" in ctype else r.json()
        if not isinstance(msg, dict):
            raise RuntimeError("Keine Antwort von der App")
        if "error" in msg:
            raise RuntimeError(msg["error"].get("message", str(msg["error"])))
        return msg.get("result", {})

    async def _initialize(self):
        self._session = ""
        await self.call("initialize", {"protocolVersion": PROTOCOL, "capabilities": {}, "clientInfo": CLIENT}, 30, _retry=False)
        try:
            await self._post({"jsonrpc": "2.0", "method": "notifications/initialized"}, 30)
        except Exception:
            swallowed()  # manche Server antworten darauf nicht – egal

    async def start(self):
        await self._initialize()
        res = await self.call("tools/list", {})
        self.tools = res.get("tools", [])

    async def stop(self):
        if self._client is not None:
            try:
                await self._client.aclose()
            except Exception:
                swallowed()
            self._client = None


def make(conf: dict):
    return HttpServer(conf) if conf.get("url") else Server(conf)


async def start_one(conf: dict):
    s = make(conf)
    miss = missing_secrets(conf)
    if miss:
        s.error = "Es fehlt noch: " + ", ".join(miss)
    else:
        try:
            await asyncio.wait_for(s.start(), 60)
            store.log(f"MCP '{s.name}' gestartet: {len(s.tools)} Werkzeuge")
        except Exception as e:
            from .mcp_oauth import LoginNeeded
            s.error = str(e) or type(e).__name__
            s.needs_login = isinstance(e, LoginNeeded)
            store.log(f"MCP '{s.name}' Fehler: {s.error}", "warn" if s.needs_login else "error")
    return s


async def start_all():
    await stop_all()
    for conf in settings.get("mcp.servers", []) or []:
        if not conf.get("enabled", True) or not conf.get("name") or not (conf.get("command") or conf.get("url")):
            continue
        _servers[conf["name"]] = await start_one(conf)


async def stop_all():
    for s in list(_servers.values()):
        await s.stop()
    _servers.clear()


def status():
    return [{"name": n, "kind": s.kind, "tools": [t["name"] for t in s.tools], "error": s.error,
             "access": s.conf.get("access") or "steuern", "needs_login": getattr(s, "needs_login", False)} for n, s in _servers.items()]


def _read_only(t: dict) -> bool:
    return bool((t.get("annotations") or {}).get("readOnlyHint"))


def tools():
    from .tools import Tool
    out = []
    for sname, s in _servers.items():
        access = s.conf.get("access") or "steuern"  # alte Einträge ohne „access“ verhalten sich wie bisher
        title = s.conf.get("title") or sname
        for t in s.tools:
            ro = _read_only(t)
            if access == "lesen" and not ro:
                continue
            full = f"mcp__{sname}__{t['name']}"[:64]

            async def fn(args, ctx, _s=s, _n=t["name"]):
                res = await _s.call("tools/call", {"name": _n, "arguments": args})
                parts = []
                for c in res.get("content", []):
                    parts.append(c.get("text") if c.get("type") == "text" else f"[{c.get('type')}]")
                return "\n".join(p for p in parts if p) or json.dumps(res)[:4000]

            ask = None
            if access == "nachfragen" and not ro:
                def ask(args, _title=title, _n=t["name"]):
                    return f"Die App „{_title}“ soll „{_n}“ ausführen"
            out.append(Tool(full, f"mcp:{sname}", (t.get("description") or "")[:1000],
                            t.get("inputSchema") or {"type": "object", "properties": {}}, fn, ask, force_ask=ask is not None, writes=not ro))
    return out


def get(name):
    for t in tools():
        if t.name == name:
            return t
    return None
