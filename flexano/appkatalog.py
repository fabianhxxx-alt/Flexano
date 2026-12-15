"""Apps: Programme und Dienste mit Flexano verbinden, damit die KI sie steuern kann.

Grundlage ist MCP (Model Context Protocol, ein offener Standard). Quellen:
  - Empfohlene Apps (fest eingebaut, z. B. Home Assistant)
  - das offizielle, öffentliche MCP-Verzeichnis (registry.modelcontextprotocol.io) – tausende Apps
  - eigene Apps (eigenes Programm oder eigene Adresse)
Flexano zeigt nur die öffentlichen Einträge an. Die Programme selbst kommen direkt von ihren Herstellern
(npm, PyPI oder deren eigene Server) – Flexano liefert nichts davon mit.
"""
from __future__ import annotations
from .fehler import swallowed

import re
import shutil
import sys
import time
from pathlib import Path

from .config import DATA, settings
from . import mcp

REGISTRY = "https://registry.modelcontextprotocol.io/v0/servers"
_CACHE: dict[str, tuple[float, dict]] = {}
_SECRETY = re.compile(r"(KEY|TOKEN|SECRET|PASSWORD|PASSWD|PWD|AUTH|BEARER|CREDENTIAL)", re.I)

# ------------------------------------------------------------------ Empfohlene Apps
FEATURED = [
    {"id": "homeassistant", "title": "Home Assistant", "icon": "🏠",
     "desc": "Smart Home steuern: Licht, Heizung, Steckdosen, Rollläden, Szenen – alles, was dein Home Assistant kennt.",
     "help": "In Home Assistant: Einstellungen → Geräte & Dienste → Integration hinzufügen → „Model Context Protocol Server“ "
             "(Home Assistant ab Version 2025.11). Am einfachsten: Token leer lassen und nach dem Verbinden auf „Anmelden“ "
             "drücken. Oder einen Token erstellen: dein Profil (unten links) → Sicherheit → „Langlebige Zugangs-Token“.",
     "fields": [{"key": "url", "label": "Adresse deines Home Assistant", "placeholder": "http://homeassistant.local:8123"},
                {"key": "token", "label": "Langlebiger Zugangs-Token (leer lassen = per Klick anmelden)", "secret": True}],
     "access": "nachfragen"},
    # Offizielle Apps im Netz – „Anmelden per Klick“ (kein Token nötig)
    {"id": "notion", "title": "Notion", "icon": "📝", "url": "https://mcp.notion.com/mcp",
     "desc": "Seiten, Datenbanken und Aufgaben in Notion lesen und bearbeiten – z. B. deinen Arbeitsplan von überall aus pflegen.",
     "help": "Offizieller Notion-Zugang. Nach „Verbinden“ auf „Anmelden“ drücken und Notion freigeben, welche Seiten Flexano sehen darf.",
     "fields": [], "access": "nachfragen"},
    {"id": "linear", "title": "Linear", "icon": "📐", "url": "https://mcp.linear.app/mcp",
     "desc": "Tickets und Projekte in Linear ansehen, anlegen und bearbeiten.", "help": "Offizieller Linear-Zugang – nach „Verbinden“ auf „Anmelden“ drücken.",
     "fields": [], "access": "nachfragen"},
    {"id": "atlassian", "title": "Jira & Confluence", "icon": "🧭", "url": "https://mcp.atlassian.com/v2/mcp",
     "desc": "Jira-Vorgänge und Confluence-Seiten (Atlassian) lesen und bearbeiten.", "help": "Offizieller Atlassian-Zugang – nach „Verbinden“ auf „Anmelden“ drücken.",
     "fields": [], "access": "nachfragen"},
    {"id": "asana", "title": "Asana", "icon": "✅", "url": "https://mcp.asana.com/v2/mcp",
     "desc": "Aufgaben und Projekte in Asana verwalten.", "help": "Offizieller Asana-Zugang – nach „Verbinden“ auf „Anmelden“ drücken.",
     "fields": [], "access": "nachfragen"},
    {"id": "todoist", "title": "Todoist", "icon": "☑️", "url": "https://ai.todoist.net/mcp",
     "desc": "Deine Todoist-Aufgaben lesen, anlegen und abhaken.", "help": "Offizieller Todoist-Zugang – nach „Verbinden“ auf „Anmelden“ drücken.",
     "fields": [], "access": "nachfragen"},
    {"id": "github", "title": "GitHub", "icon": "🐙", "url": "https://api.githubcopilot.com/mcp/",
     "desc": "Repositories, Issues und Pull Requests auf GitHub.",
     "help": "Braucht einen Token: GitHub → Settings → Developer settings → Personal access tokens → Fine-grained token.",
     "fields": [{"key": "token", "label": "GitHub-Token", "secret": True}], "access": "nachfragen"},
    {"id": "dateien", "title": "Dateien (Ordner freigeben)", "icon": "📁",
     "desc": "Die KI darf in einem bestimmten Ordner Dateien lesen, suchen und schreiben – über den offiziellen MCP-Dateiserver.",
     "help": "Braucht Node.js (nodejs.org).",
     "fields": [{"key": "path", "label": "Ordner", "placeholder": "C:\\Users\\DU\\Dokumente"}],
     "access": "nachfragen", "needs": "npx"},
    {"id": "git", "title": "Git (Programmier-Projekte)", "icon": "🌿",
     "desc": "Git-Projekte ansehen und verwalten: Änderungen, Verlauf, Commits – über den offiziellen MCP-Git-Server.",
     "help": "Braucht uv (Flexano kann es selbst installieren).",
     "fields": [{"key": "path", "label": "Projekt-Ordner (mit .git)", "placeholder": "C:\\Users\\DU\\Projekte\\meins"}],
     "access": "nachfragen", "needs": "uvx"},
]


def _featured_conf(fid: str, values: dict) -> tuple[dict, dict]:
    """Gibt (MCP-Eintrag, Geheimnisse) für eine empfohlene App zurück."""
    if fid == "homeassistant":
        base = (values.get("url") or "").strip().rstrip("/")
        if not re.match(r"^https?://", base):
            raise ValueError("Bitte die Adresse mit http:// oder https:// angeben, z. B. http://homeassistant.local:8123")
        if base.endswith("/api/mcp"):
            base = base[: -len("/api/mcp")]
        if not (values.get("token") or "").strip():  # ohne Token: Anmelden per Klick
            return ({"name": "homeassistant", "title": "Home Assistant", "url": base + "/api/mcp", "headers": {},
                     "auth": "oauth", "source": "empfohlen"}, {})
        return ({"name": "homeassistant", "title": "Home Assistant", "url": base + "/api/mcp",
                 "headers": {"Authorization": "Bearer ${token}"}, "source": "empfohlen"},
                {"token": values.get("token", "")})
    feat = next((f for f in FEATURED if f["id"] == fid and f.get("url")), None)
    if feat:  # offizielle App im Netz: Anmelden per Klick, oder Token (GitHub)
        conf = {"name": fid, "title": feat["title"], "url": feat["url"], "headers": {}, "source": "empfohlen"}
        if (values.get("token") or "").strip():
            conf["headers"] = {"Authorization": "Bearer ${token}"}
            return conf, {"token": values["token"].strip()}
        conf["auth"] = "oauth"
        return conf, {}
    if fid == "dateien":
        path = (values.get("path") or "").strip()
        if not path or not Path(path).expanduser().is_dir():
            raise ValueError("Diesen Ordner gibt es nicht.")
        return ({"name": "dateien", "title": "Dateien", "command": "npx",
                 "args": ["-y", "@modelcontextprotocol/server-filesystem", str(Path(path).expanduser())], "source": "empfohlen"}, {})
    if fid == "git":
        path = (values.get("path") or "").strip()
        if not path or not (Path(path).expanduser() / ".git").exists():
            raise ValueError("In diesem Ordner ist kein Git-Projekt (.git fehlt).")
        return ({"name": "git", "title": "Git", "command": "uvx",
                 "args": ["mcp-server-git", "--repository", str(Path(path).expanduser())], "source": "empfohlen"}, {})
    raise ValueError("Unbekannte App")


# ------------------------------------------------------------------ Voraussetzungen
NODE_DIR = DATA / "tools" / "node"  # Node.js, das Flexano selbst geladen hat (ohne Installation, ohne Admin)


def _venv_bin(name: str) -> str | None:
    p = Path(sys.executable).parent / (name + (".exe" if sys.platform == "win32" else ""))
    return str(p) if p.exists() else None


def node_bin_dir() -> Path | None:
    """Ordner mit node/npx aus Flexano' eigenem Node.js – oder None."""
    if not NODE_DIR.exists():
        return None
    for d in sorted(NODE_DIR.iterdir(), reverse=True):  # neueste Version zuerst
        b = d if sys.platform == "win32" else d / "bin"
        if (b / ("npx.cmd" if sys.platform == "win32" else "npx")).exists():
            return b
    return None


def which(cmd: str) -> str | None:
    found = shutil.which(cmd)
    if found:
        return found
    if cmd in ("uv", "uvx"):
        return _venv_bin(cmd)
    if cmd in ("node", "npx", "npm"):
        b = node_bin_dir()
        if b:
            p = b / (cmd + (".exe" if cmd == "node" else ".cmd") if sys.platform == "win32" else cmd)
            return str(p) if p.exists() else None
    return None


def extra_path() -> str:
    """Zusätzlicher PATH für Apps (damit npx das mitgelieferte node findet)."""
    b = node_bin_dir()
    return str(b) if b else ""


def _node_asset() -> tuple[str, str]:
    import platform
    m = platform.machine().lower()
    arch = "arm64" if m in ("arm64", "aarch64") else "x64"
    if sys.platform == "win32":
        return f"win-{arch}", "zip"
    if sys.platform == "darwin":
        return f"darwin-{arch}", "tar.gz"
    return f"linux-{arch}", "tar.xz"


async def install_node(progress=None) -> str:
    """Node.js (aktuelle LTS) von nodejs.org laden, Prüfsumme kontrollieren, in Flexano' Ordner entpacken."""
    import hashlib
    import tarfile
    import tempfile
    import zipfile
    import httpx
    plat, ext = _node_asset()
    async with httpx.AsyncClient(timeout=60, follow_redirects=True, headers={"User-Agent": "Flexano"}) as c:
        idx = (await c.get("https://nodejs.org/dist/index.json")).json()
        rel = next(x for x in idx if x.get("lts"))
        ver = rel["version"]
        name = f"node-{ver}-{plat}.{ext}"
        sums = (await c.get(f"https://nodejs.org/dist/{ver}/SHASUMS256.txt")).text
        want = next((l.split()[0] for l in sums.splitlines() if l.strip().endswith(" " + name)), "")
        if not want:
            raise RuntimeError(f"Keine Prüfsumme für {name} gefunden")
        tmp = Path(tempfile.mkdtemp(prefix="flexano-node-"))
        f = tmp / name
        h = hashlib.sha256()
        async with c.stream("GET", f"https://nodejs.org/dist/{ver}/{name}") as r:
            r.raise_for_status()
            with open(f, "wb") as out:
                async for chunk in r.aiter_bytes(1 << 20):
                    out.write(chunk)
                    h.update(chunk)
    if h.hexdigest() != want:
        shutil.rmtree(tmp, ignore_errors=True)
        raise RuntimeError("Prüfsumme stimmt nicht – Download verworfen")
    NODE_DIR.mkdir(parents=True, exist_ok=True)
    dest = NODE_DIR / f"node-{ver}-{plat}"
    if dest.exists():
        shutil.rmtree(dest, ignore_errors=True)
    if ext == "zip":
        with zipfile.ZipFile(f) as z:
            z.extractall(NODE_DIR)
    else:
        with tarfile.open(f) as t:
            try:
                t.extractall(NODE_DIR, filter="data")  # sicher entpacken (keine Pfade außerhalb)
            except TypeError:  # ältere Python-Versionen kennen „filter“ noch nicht
                t.extractall(NODE_DIR)
    shutil.rmtree(tmp, ignore_errors=True)
    if not node_bin_dir():
        raise RuntimeError("Node.js wurde entpackt, aber npx fehlt")
    return f"Node.js {ver} ist bereit."


def requirements() -> dict:
    return {"npx": bool(which("npx")), "uvx": bool(which("uvx")), "docker": bool(which("docker"))}


async def install_uv() -> str:
    """uv (für Python-Apps) in die Flexano-Umgebung installieren – ohne Admin-Rechte."""
    import asyncio
    p = await asyncio.create_subprocess_exec(sys.executable, "-m", "pip", "install", "-q", "uv",
                                             stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT)
    out, _ = await p.communicate()
    if p.returncode != 0:
        raise RuntimeError(out.decode(errors="replace")[-400:])
    return "uv ist installiert."


# ------------------------------------------------------------------ Home Assistant installieren (offizieller Container)
HA_IMAGE = "ghcr.io/home-assistant/home-assistant:stable"
HA_DIR = DATA / "homeassistant"  # Einstellungen von Home Assistant (bleiben bei Updates erhalten)
HA_INSTALL = {"running": False, "step": "", "error": "", "done": False}


def ha_docker_command(tz: str = "") -> list[str]:
    """Der offizielle Befehl aus der Home-Assistant-Anleitung (Container)."""
    import os
    if not tz:  # Zeitzone im Format „Europe/Berlin“ (Windows liefert nur „Mitteleuropäische Zeit“ – unbrauchbar)
        tz = os.environ.get("TZ", "")
        lt = Path("/etc/localtime")
        if not tz and lt.is_symlink() and "zoneinfo/" in str(lt.resolve()):
            tz = str(lt.resolve()).split("zoneinfo/", 1)[1]
    tz = tz or "Europe/Berlin"
    cmd = ["docker", "run", "-d", "--name", "homeassistant", "--restart=unless-stopped", "-e", f"TZ={tz}",
           "-v", f"{HA_DIR}:/config"]
    if sys.platform.startswith("linux"):
        cmd += ["--network=host"]  # unter Linux findet HA so Geräte im Heimnetz von selbst
    else:
        cmd += ["-p", "8123:8123"]  # Docker Desktop (Windows/Mac): nur den Port freigeben
    return cmd + [HA_IMAGE]


async def ha_install() -> None:
    """Home Assistant als Docker-Container einrichten und warten, bis es antwortet."""
    import asyncio
    import httpx
    HA_INSTALL.update(running=True, step="", error="", done=False)
    try:
        docker = which("docker")
        if not docker:
            raise RuntimeError("Docker fehlt. Installiere Docker Desktop (docker.com) oder nimm ein eigenes Gerät.")

        async def run(*args):
            p = await asyncio.create_subprocess_exec(docker, *args, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT)
            out, _ = await p.communicate()
            return p.returncode, out.decode(errors="replace")
        HA_INSTALL["step"] = "Prüfe Docker …"
        code, out = await run("info")
        if code != 0:
            raise RuntimeError("Docker läuft nicht. Bitte Docker Desktop starten und noch einmal versuchen.")
        code, out = await run("ps", "-a", "--filter", "name=^homeassistant$", "--format", "{{.Names}}")
        if "homeassistant" in out:
            HA_INSTALL["step"] = "Home Assistant ist schon da – starte es …"
            await run("start", "homeassistant")
        else:
            HA_INSTALL["step"] = "Lade Home Assistant (ca. 1–2 GB, einige Minuten) …"
            code, out = await run("pull", HA_IMAGE)
            if code != 0:
                raise RuntimeError("Download fehlgeschlagen: " + out[-300:])
            HA_DIR.mkdir(parents=True, exist_ok=True)
            HA_INSTALL["step"] = "Starte Home Assistant …"
            code, out = await run(*ha_docker_command()[1:])
            if code != 0:
                raise RuntimeError("Start fehlgeschlagen: " + out[-300:])
        HA_INSTALL["step"] = "Warte, bis Home Assistant bereit ist (der erste Start dauert ein paar Minuten) …"
        for _ in range(120):
            try:
                async with httpx.AsyncClient(timeout=5) as c:
                    if (await c.get("http://localhost:8123/api/onboarding")).status_code in (200, 401, 404):
                        HA_INSTALL.update(done=True, step="Fertig! Öffne http://localhost:8123, lege dein Konto an – dann hier „Verbinden“ drücken.")
                        return
            except Exception:
                swallowed()
            await asyncio.sleep(5)
        raise RuntimeError("Home Assistant antwortet nach 10 Minuten noch nicht – „docker logs homeassistant“ zeigt, warum.")
    except Exception as e:
        HA_INSTALL["error"] = str(e)
    finally:
        HA_INSTALL["running"] = False


# ------------------------------------------------------------------ Offizielles MCP-Verzeichnis
def slug(text: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", (text or "").lower()).strip("-")
    return s[:40] or "app"


def _field_key(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")[:40] or "wert"


def _env_fields(env_list: list) -> list[dict]:
    out = []
    for e in env_list or []:
        n = str(e.get("name") or "").strip()
        if not n:
            continue
        out.append({"key": _field_key(n), "env": n, "label": n, "help": str(e.get("description") or "")[:300],
                    "secret": bool(e.get("isSecret")) or bool(_SECRETY.search(n)),
                    "required": bool(e.get("isRequired")), "default": str(e.get("default") or "")})
    return out


def _options(srv: dict) -> list[dict]:
    """Wie man die App starten kann: als npm-/Python-Paket (läuft auf dem PC) oder als Adresse im Netz."""
    opts = []
    for p in srv.get("packages") or []:
        rt, ident, ver = (p.get("registryType") or "").lower(), p.get("identifier") or "", p.get("version") or ""
        if (p.get("transport") or {}).get("type", "stdio") != "stdio" or not ident:
            continue
        if rt == "npm":
            opts.append({"kind": "npm", "needs": "npx", "label": f"npm-Paket {ident}", "command": "npx",
                         "args": ["-y", f"{ident}@{ver}" if ver else ident], "fields": _env_fields(p.get("environmentVariables"))})
        elif rt == "pypi":
            opts.append({"kind": "pypi", "needs": "uvx", "label": f"Python-Paket {ident}", "command": "uvx",
                         "args": [f"{ident}=={ver}" if ver else ident], "fields": _env_fields(p.get("environmentVariables"))})
    for r in srv.get("remotes") or []:
        if (r.get("type") or "") not in ("streamable-http", "http") or not r.get("url"):
            continue
        fields = []
        for h in r.get("headers") or []:
            n = str(h.get("name") or "").strip()
            if n:
                fields.append({"key": _field_key(n), "header": n, "label": n, "help": str(h.get("description") or "")[:300],
                               "secret": bool(h.get("isSecret")) or bool(_SECRETY.search(n)), "required": bool(h.get("isRequired"))})
        opts.append({"kind": "remote", "needs": "", "label": "Im Netz (nichts zu installieren)", "url": r["url"], "fields": fields})
    return opts


def _entry(item: dict) -> dict | None:
    srv = item.get("server") or item
    meta = (item.get("_meta") or {}).get("io.modelcontextprotocol.registry/official") or {}
    if meta.get("isLatest") is False or (meta.get("status") or "active") != "active":
        return None
    opts = _options(srv)
    if not opts:
        return None
    name = srv.get("name") or ""
    return {"id": name, "title": srv.get("title") or name.split("/")[-1], "desc": (srv.get("description") or "")[:400],
            "version": srv.get("version") or "", "publisher": name.split("/")[0] if "/" in name else "",
            "repo": (srv.get("repository") or {}).get("url") or "", "website": srv.get("websiteUrl") or "", "options": opts}


async def search(query: str = "", cursor: str = "", limit: int = 30) -> dict:
    key = f"{query}|{cursor}|{limit}"
    hit = _CACHE.get(key)
    if hit and time.time() - hit[0] < 600:
        return hit[1]
    import httpx
    params = {"limit": max(1, min(100, limit))}
    if query:
        params["search"] = query[:80]
    if cursor:
        params["cursor"] = cursor
    async with httpx.AsyncClient(timeout=20, headers={"User-Agent": "Flexano"}) as c:
        r = await c.get(REGISTRY, params=params)
        r.raise_for_status()
        data = r.json()
    seen, items = set(), []
    for it in data.get("servers") or []:
        e = _entry(it)
        if e and e["id"] not in seen:
            seen.add(e["id"])
            items.append(e)
    res = {"items": items, "next": (data.get("metadata") or {}).get("nextCursor") or ""}
    _CACHE[key] = (time.time(), res)
    return res


def registry_conf(entry: dict, option: dict, values: dict) -> tuple[dict, dict]:
    """MCP-Eintrag aus einem Verzeichnis-Eintrag bauen. Geheime Werte kommen in den Schlüsselspeicher, nicht in die Einstellungen."""
    kind = option.get("kind")
    if kind not in ("npm", "pypi", "remote"):
        raise ValueError("Diese Art App wird noch nicht unterstützt.")
    conf = {"name": slug(entry.get("title") or entry.get("id")), "title": str(entry.get("title") or entry.get("id"))[:60],
            "source": "verzeichnis", "registry_id": str(entry.get("id") or "")[:200], "version": str(entry.get("version") or "")[:40]}
    secrets = {}
    if kind == "remote":
        url = str(option.get("url") or "")
        if not url.startswith("https://"):
            raise ValueError("Apps im Netz nur über https://")
        conf["url"], conf["headers"] = url, {}
    else:
        # Befehl nur aus dem, was das Verzeichnis kennt – nie frei vom Browser übernommen
        cmd = "npx" if kind == "npm" else "uvx"
        args = [str(a) for a in option.get("args") or []][:3]
        if kind == "npm" and (len(args) != 2 or args[0] != "-y" or args[1].startswith("-")):
            raise ValueError("Ungültiger Paketname")
        if kind == "pypi" and (len(args) != 1 or args[0].startswith("-")):
            raise ValueError("Ungültiger Paketname")
        conf["command"], conf["args"], conf["env"] = cmd, args, {}
    for f in option.get("fields") or []:
        k = _field_key(str(f.get("key") or f.get("env") or f.get("header") or ""))
        v = str(values.get(k, "") or f.get("default") or "")
        if f.get("required") and not v:
            raise ValueError(f"Bitte „{f.get('label') or k}“ ausfüllen.")
        target = ("env", f["env"]) if f.get("env") else ("headers", f["header"]) if f.get("header") else None
        if not target or not v:
            continue
        if f.get("secret"):
            secrets[k] = v
            conf[target[0]][target[1]] = "${" + k + "}"
        else:
            conf[target[0]][target[1]] = v
    return conf, secrets


# ------------------------------------------------------------------ Installierte Apps verwalten
def installed() -> list[dict]:
    st = {s["name"]: s for s in mcp.status()}
    out = []
    for c in settings.get("mcp.servers", []) or []:
        n = c.get("name", "")
        s = st.get(n) or {}
        from . import mcp_oauth
        out.append({"name": n, "title": c.get("title") or n, "source": c.get("source") or "eigene",
                    "needs_login": bool(s.get("needs_login")), "oauth": c.get("auth") == "oauth", "logged_in": mcp_oauth.logged_in(n),
                    "kind": "http" if c.get("url") else "stdio", "where": c.get("url") or " ".join([c.get("command", ""), *c.get("args", [])]),
                    "enabled": c.get("enabled", True), "access": c.get("access") or "steuern", "running": n in st and not s.get("error"),
                    "error": s.get("error", ""), "tools": s.get("tools", []), "missing": mcp.missing_secrets(c),
                    "secrets": sorted(set(re.findall(r"\$\{(\w+)\}", str({k: c.get(k) for k in ("env", "headers", "args", "url")})))),
                    "registry_id": c.get("registry_id", ""), "version": c.get("version", "")})
    return out


def _unique_name(name: str, servers: list) -> str:
    names = {s.get("name") for s in servers}
    if name not in names:
        return name
    i = 2
    while f"{name}-{i}" in names:
        i += 1
    return f"{name}-{i}"


def add(conf: dict, secrets: dict, access: str = "nachfragen", replace: bool = False) -> dict:
    servers = list(settings.get("mcp.servers", []) or [])
    if replace:
        servers = [s for s in servers if s.get("name") != conf["name"]]
    else:
        conf["name"] = _unique_name(conf["name"], servers)
    conf["access"] = access if access in mcp.ACCESS else "nachfragen"
    conf["enabled"] = True
    for k, v in secrets.items():
        if v:
            settings.set_secret(mcp.secret_key(conf["name"], k), v)
    servers.append(conf)
    settings.set("mcp.servers", servers)
    return conf


def update(name: str, body: dict) -> dict:
    servers = list(settings.get("mcp.servers", []) or [])
    for s in servers:
        if s.get("name") == name:
            if body.get("access") in mcp.ACCESS:
                s["access"] = body["access"]
            if "enabled" in body:
                s["enabled"] = bool(body["enabled"])
            for k, v in (body.get("secrets") or {}).items():
                if re.fullmatch(r"\w{1,40}", str(k)) and v:
                    settings.set_secret(mcp.secret_key(name, k), str(v))
            settings.set("mcp.servers", servers)
            return s
    raise KeyError(name)


def remove(name: str) -> None:
    servers = list(settings.get("mcp.servers", []) or [])
    conf = next((s for s in servers if s.get("name") == name), None)
    if not conf:
        raise KeyError(name)
    for k in set(re.findall(r"\$\{(\w+)\}", str({k: conf.get(k) for k in ("env", "headers", "args", "url")}))):
        settings.set_secret(mcp.secret_key(name, k), "")  # gespeicherte Schlüssel dieser App mit entfernen
    from . import mcp_oauth
    mcp_oauth.logout(name)  # Anmeldung (OAuth-Token) ebenfalls löschen
    settings.set("mcp.servers", [s for s in servers if s.get("name") != name])


async def restart(name: str) -> dict:
    """Nur diese eine App neu starten (die anderen laufen weiter)."""
    old = mcp._servers.pop(name, None)
    if old:
        await old.stop()
    conf = next((s for s in settings.get("mcp.servers", []) or [] if s.get("name") == name), None)
    if conf and conf.get("enabled", True):
        mcp._servers[name] = await mcp.start_one(conf)
    return next((a for a in installed() if a["name"] == name), {})


# ------------------------------------------------------------------ Werkzeuge für die KI: fertige Apps finden und verbinden
from .tools import S, tool  # noqa: E402


@tool("app_search", "apps",
      "Sucht eine FERTIGE App (MCP) für ein Programm oder einen Dienst – unter den empfohlenen Apps und im offiziellen "
      "MCP-Verzeichnis (tausende: Spotify, Notion, GitHub, Datenbanken, Smart Home …). Nimm das, BEVOR du mit feature_build "
      "selbst etwas baust. Ergebnis: id, Art (npm/pypi/im Netz), Herausgeber, Beschreibung.",
      {"query": S("Programm oder Dienst, z. B. 'spotify', 'excel', 'home assistant'")}, ["query"])
async def t_app_search(a, ctx):
    q = str(a.get("query") or "").strip()
    out = []
    for f in FEATURED:
        if q.lower() in (f["title"] + " " + f["desc"] + " " + f["id"]).lower():
            out.append(f"- id={f['id']} (empfohlen, {'Anmelden per Klick' if f.get('url') and not f['fields'] else 'bitte Daten eintragen'}): "
                       f"{f['title']} – {f['desc'][:150]}")
    try:
        res = await search(q, limit=10)
        for e in res["items"][:8]:
            kinds = ", ".join(o["kind"] + (f" (braucht {o['needs']})" if o.get("needs") and not requirements().get(o["needs"]) else "")
                              for o in e["options"])
            out.append(f"- id={e['id']} (Verzeichnis, nicht geprüft, Herausgeber {e['publisher'] or '?'}; Arten: {kinds}): {e['title']} – {e['desc'][:150]}")
    except Exception as err:
        out.append(f"(MCP-Verzeichnis gerade nicht erreichbar: {err})")
    have = [x["name"] for x in installed()]
    return (("Schon verbunden: " + ", ".join(have) + "\n") if have else "") + ("\n".join(out) or "Keine fertige App gefunden – dann mit feature_build selbst bauen.")


@tool("app_connect", "apps",
      "Verbindet eine fertige App aus app_search (id angeben). Fragt den Nutzer vorher. Braucht die App eine Anmeldung oder "
      "einen Schlüssel, sag dem Nutzer, dass er das unter „Apps“ erledigt (Anmelden-Knopf bzw. Feld) – frag NIE im Chat nach Passwörtern.",
      {"id": S("id aus app_search"), "option": S("Welche Art (Nummer aus der Liste, Standard 0)", "integer"),
       "url": S("Nur für Home Assistant: Adresse, z. B. http://homeassistant.local:8123")}, ["id"])
async def t_app_connect(a, ctx):
    aid = str(a.get("id") or "").strip()
    feat = next((f for f in FEATURED if f["id"] == aid), None)
    try:
        if feat:
            conf, secrets = _featured_conf(aid, {"url": a.get("url") or ""} if aid == "homeassistant" else {"path": a.get("url") or ""})
            what = conf.get("url") or " ".join([conf.get("command", ""), *conf.get("args", [])])
        else:
            items = (await search(aid.split("/")[-1], limit=30))["items"]
            e = next((x for x in items if x["id"] == aid), None)
            if not e:
                return f"App „{aid}“ nicht im Verzeichnis gefunden – erst app_search benutzen."
            opt = e["options"][max(0, min(len(e["options"]) - 1, int(a.get("option") or 0)))]
            values = {f["key"]: f.get("default") or "" for f in opt.get("fields") or [] if not f.get("secret")}
            for f in opt.get("fields") or []:  # Pflicht-Geheimnisse trägt der Nutzer selbst ein – hier leer lassen
                f["required"] = f.get("required") and not f.get("secret")
            conf, secrets = registry_conf(e, opt, values)
            what = opt.get("url") or f"{opt['command']} {' '.join(opt['args'])}"
            for f in opt.get("fields") or []:
                if f.get("secret"):
                    target = "env" if f.get("env") else "headers"
                    conf.setdefault(target, {})[f.get("env") or f.get("header")] = "${" + _field_key(f["key"]) + "}"
    except ValueError as err:
        return f"Ging nicht: {err}"
    reason = (f"App „{conf.get('title') or conf['name']}“ verbinden?\nFlexano startet bzw. verbindet: {what}\n"
              + ("Herausgeber: " + (aid.split("/")[0] if "/" in aid else "?") + " – nicht von Flexano geprüft.\n" if not feat else "")
              + "Was die KI damit darf: „Vor Änderungen fragen“ (änderbar unter Apps).")
    if not getattr(ctx, "approve", None) or not await ctx.approve("app_connect", reason, {"id": aid}):
        return "Der Nutzer hat die App NICHT verbunden."
    conf = add(conf, secrets, "nachfragen")
    st = await restart(conf["name"])
    if st.get("running"):
        return f"✅ {st['title']} ist verbunden ({len(st['tools'])} Funktionen) – du kannst sie sofort benutzen: mcp__{conf['name']}__…"
    if st.get("needs_login"):
        return f"{st['title']} ist eingetragen. Der Nutzer muss sich einmal anmelden: Apps → {st['title']} → „Anmelden“."
    if st.get("missing"):
        return f"{st['title']} ist eingetragen, braucht aber noch: {', '.join(st['missing'])} – der Nutzer trägt das unter Apps → {st['title']} ein."
    return f"{st['title']} ist eingetragen, meldet aber: {st.get('error')}"
