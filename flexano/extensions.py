"""Erweiterungen (Plugins wie bei OpenClaw) – ein Ordner pro Erweiterung in data/extensions/<name>/

    extension.json   Name, Titel, Beschreibung, Symbol, Einstellungen
    main.py          Python-Code (alles optional):
        TOOLS = [{"name", "description", "parameters", "run": funktion(args[, flexano])}]   neue Werkzeuge
        ROUTES = {"name": funktion(body[, flexano])}   eigene Schnittstellen  -> /api/ext/<erweiterung>/<name>
        async def run(flexano)                         Hintergrund-Aufgabe (z. B. eigener Chat-Kanal, Überwachung)
        def on_message(text, info) -> text|None     Hook: bevor Flexano eine Nachricht bearbeitet
        def after_answer(answer, info) -> text|None Hook: bevor die Antwort rausgeht
        def on_tool_call(name, args, info) -> None | "Grund zum Ablehnen" | dict (neue Argumente)
        async def on_startup(flexano)
    page.html        eigene Dashboard-Seite (bekommt eine eigene Seite im Menü)

Das Objekt `flexano` (auch als Modul-Variable FLEXANO verfügbar) bietet:
    flexano.setting(key), flexano.set_setting(key, value), flexano.log(text), await flexano.notify(text),
    await flexano.ask(text) -> Antwort, await flexano.chat_message(chat, user, name, text, reply) (eigener Kanal),
    flexano.http (httpx-Client), flexano.data_dir (eigener Ordner für Dateien),
    await flexano.tool(name, args) -> Text   JEDES Flexano-Werkzeug und jede verbundene App benutzen (Browser, PC steuern,
        Programme öffnen, Befehle, Kalender, Home Assistant …) – mit denselben Sicherheitsregeln und Rückfragen wie im Chat,
    flexano.tools() -> Liste der verfügbaren Werkzeug-Namen
"""
from __future__ import annotations
from .fehler import swallowed

import asyncio
import importlib.util
import inspect
import io
import json
import re
import shutil
import time
import traceback
import zipfile
from pathlib import Path

from .config import DATA, settings
from . import store

import contextvars

# Werkzeug-Kontext des gerade laufenden Gesprächs (damit Rückfragen aus einer Erweiterung beim Nutzer ankommen)
_CTX: contextvars.ContextVar = contextvars.ContextVar("flexano_ext_ctx", default=None)
NO_TOOLS_FROM_EXT = {"feature_build", "extension_create", "tool_create"}  # keine Endlos-Schleifen „Funktion baut Funktion“


class ToolError(RuntimeError):
    """Ein Flexano-Werkzeug hat einen Fehler gemeldet (oder der Nutzer hat abgelehnt)."""

EXT_DIR = DATA / "extensions"
EXT_DIR.mkdir(parents=True, exist_ok=True)
LOADED: dict[str, dict] = {}   # name -> {"module", "manifest", "error", "task", "provides"}
SAFE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,40}$")


def slug(name: str) -> str:
    return re.sub(r"[^a-z0-9_-]+", "-", (name or "").lower()).strip("-")[:40] or "erweiterung"


# ------------------------------------------------------------------ Schnittstelle für Erweiterungen
class FlexanoAPI:
    def __init__(self, name: str):
        self.name = name
        self.data_dir = EXT_DIR / name / "daten"
        self.data_dir.mkdir(parents=True, exist_ok=True)

    @property
    def http(self):
        from . import providers
        return providers.http()

    def setting(self, key, default=None):
        val = (settings.get(f"extensions.{self.name}") or {}).get(key)
        if val is None:
            val = ((manifest(self.name).get("settings") or {}).get(key) or {}).get("default", default)
        return val

    def set_setting(self, key, value):
        cur = dict(settings.get(f"extensions.{self.name}") or {})
        cur[key] = value
        settings.set(f"extensions.{self.name}", cur)

    def log(self, text):
        store.log(f"[{self.name}] {text}")

    async def notify(self, text, channel=None):
        from . import channels
        return await channels.notify(text, channel)

    async def ask(self, text, regler=None):
        from .agent import Agent
        sid = store.new_session(title=f"🧩 {self.name}: {text[:40]}", source="erweiterung")

        async def emit(ev):
            pass
        return await Agent(emit, source="erweiterung", regler=regler).run(text, sid)

    async def chat_message(self, chat, user, name, text, reply):
        """Für eigene Chat-Kanäle: Nachricht an Flexano geben, Antwort kommt über reply(text)."""
        from . import channels
        await channels.handle(f"ext_{self.name}", str(chat), str(user), name or str(user), text, reply)

    def tools(self) -> list[str]:
        """Namen aller Werkzeuge, die diese Erweiterung über tool() benutzen kann."""
        from .tools import active_tools
        return sorted(t.name for t in active_tools() if t.name not in NO_TOOLS_FROM_EXT and not t.group.startswith(f"ext:{self.name}"))

    async def tool(self, name: str, args: dict | None = None) -> str:
        """Ein Flexano-Werkzeug benutzen – genau wie die KI im Chat (gleiche Rechte, gleiche Rückfragen).
        Läuft die Erweiterung gerade für ein Gespräch, landen Rückfragen dort. Im Hintergrund (ohne Gespräch) wird bei
        riskanten Aktionen NICHT gefragt, sondern abgelehnt – außer Flexano steht auf „Voll“."""
        from .tools import Ctx, run_tool
        if name in NO_TOOLS_FROM_EXT:
            raise ToolError(f"Werkzeug „{name}“ ist für Erweiterungen gesperrt.")
        ctx = _CTX.get()
        if ctx is None:
            async def _emit(ev):
                pass

            async def _deny(*a, **k):
                self.log(f"Rückfrage im Hintergrund abgelehnt: {a[:2]}")
                return False
            ctx = Ctx(emit=_emit, approve=_deny, source=f"erweiterung:{self.name}")
        res, err = await run_tool(name, args or {}, ctx)
        if err:
            raise ToolError(res)
        return res


# ------------------------------------------------------------------ Laden
def manifest(name: str) -> dict:
    p = EXT_DIR / name / "extension.json"
    try:
        return json.loads(p.read_text("utf-8"))
    except Exception:
        return {"name": name}


def enabled(name: str) -> bool:
    return name in (settings.get("extensions_enabled") or [])


def pending(name: str) -> bool:
    return (EXT_DIR / name / ".wartet").exists()


def _provides(mod, name) -> list:
    out = []
    if getattr(mod, "TOOLS", None):
        out.append(f"{len(mod.TOOLS)} Werkzeug(e)")
    for h, label in (("on_message", "Hook: Nachricht"), ("after_answer", "Hook: Antwort"), ("on_tool_call", "Hook: Werkzeug"),
                     ("run", "Hintergrund-Aufgabe"), ("on_startup", "Start-Aktion")):
        if callable(getattr(mod, h, None)):
            out.append(label)
    if getattr(mod, "ROUTES", None):
        out.append("Schnittstellen")
    if (EXT_DIR / name / "page.html").exists():
        out.append("Dashboard-Seite")
    return out


async def _supervise(name: str, fn, api):
    delay = 5
    while name in LOADED and enabled(name):
        try:
            await fn(api)
            break
        except asyncio.CancelledError:
            break
        except Exception as e:
            LOADED[name]["error"] = f"Hintergrund-Aufgabe: {e}"
            store.log(f"Erweiterung {name}: {e}", "warn")
            await asyncio.sleep(delay)
            delay = min(delay * 2, 300)


async def load(name: str) -> dict:
    await unload(name)
    d = EXT_DIR / name
    info = {"module": None, "manifest": manifest(name), "error": "", "task": None, "provides": [], "loaded_at": time.time()}
    if not (d / "main.py").exists():
        info["error"] = "main.py fehlt"
        LOADED[name] = info
        return info
    try:
        spec = importlib.util.spec_from_file_location(f"flexano_ext_{name.replace('-', '_')}", d / "main.py")
        mod = importlib.util.module_from_spec(spec)
        api = FlexanoAPI(name)
        mod.FLEXANO = api
        mod.NOVA = api  # alte Erweiterungen (vor der Umbenennung) laufen weiter
        spec.loader.exec_module(mod)
        info.update(module=mod, api=api, provides=_provides(mod, name))
        LOADED[name] = info
        if callable(getattr(mod, "on_startup", None)):
            r = mod.on_startup(api)
            if inspect.isawaitable(r):
                await r
        if callable(getattr(mod, "run", None)):
            info["task"] = asyncio.create_task(_supervise(name, mod.run, api))
        store.log(f"Erweiterung geladen: {name}")
    except Exception as e:
        info["error"] = f"{type(e).__name__}: {e}"
        info["trace"] = traceback.format_exc()[-2000:]
        LOADED[name] = info
        store.log(f"Erweiterung {name} Fehler: {e}", "error")
    return info


async def unload(name: str):
    info = LOADED.pop(name, None)
    if info and info.get("task") and not info["task"].done():
        info["task"].cancel()


async def load_all():
    for d in sorted(EXT_DIR.iterdir()):
        if d.is_dir() and enabled(d.name) and not pending(d.name):
            await load(d.name)


def all_info() -> list[dict]:
    out = []
    for d in sorted(EXT_DIR.iterdir()):
        if not d.is_dir():
            continue
        m = manifest(d.name)
        info = LOADED.get(d.name, {})
        out.append({"name": d.name, "title": m.get("title") or d.name, "description": m.get("description", ""), "icon": m.get("icon", "🧩"),
                    "version": m.get("version", ""), "author": m.get("author", ""), "enabled": enabled(d.name), "pending": pending(d.name),
                    "loaded": bool(info.get("module")), "error": info.get("error", ""), "trace": info.get("trace", ""),
                    "provides": info.get("provides") or [], "has_page": (d / "page.html").exists(),
                    "settings_schema": m.get("settings") or {}, "settings": settings.get(f"extensions.{d.name}") or {},
                    "files": sorted(p.name for p in d.iterdir() if p.is_file() and not p.name.startswith(".")),
                    "linked": str(d.resolve()) if d.is_symlink() else "",
                    "versions": len([v for v in (d / ".versionen").iterdir() if v.is_dir()]) if (d / ".versionen").exists() else 0})
    return out


# ------------------------------------------------------------------ Hooks (werden vom Agenten aufgerufen)
def _active():
    return [(n, i["module"]) for n, i in LOADED.items() if i.get("module") and enabled(n)]


async def _call(fn, *a):
    r = fn(*a)
    return await r if inspect.isawaitable(r) else r


async def _invoke(fn, arg, api):
    """Ruft fn(arg) oder – wenn die Funktion zwei Werte erwartet – fn(arg, flexano) auf."""
    try:
        n = len([p for p in inspect.signature(fn).parameters.values() if p.kind in (p.POSITIONAL_ONLY, p.POSITIONAL_OR_KEYWORD)])
    except (TypeError, ValueError):
        n = 1
    return await _call(fn, *((arg, api) if n >= 2 else (arg,)))


async def hook_message(text: str, info: dict) -> str:
    for n, m in _active():
        if callable(getattr(m, "on_message", None)):
            try:
                r = await _call(m.on_message, text, info)
                if isinstance(r, str):
                    text = r
            except Exception as e:
                store.log(f"Hook on_message ({n}): {e}", "warn")
    return text


async def hook_answer(answer: str, info: dict) -> str:
    for n, m in _active():
        if callable(getattr(m, "after_answer", None)):
            try:
                r = await _call(m.after_answer, answer, info)
                if isinstance(r, str):
                    answer = r
            except Exception as e:
                store.log(f"Hook after_answer ({n}): {e}", "warn")
    return answer


async def hook_tool(name: str, args: dict, info: dict):
    """Gibt (args, ablehnungsgrund) zurück."""
    for n, m in _active():
        if callable(getattr(m, "on_tool_call", None)):
            try:
                r = await _call(m.on_tool_call, name, args, info)
                if isinstance(r, str) and r:
                    return args, f"Erweiterung „{n}“ hat abgelehnt: {r}"
                if isinstance(r, dict):
                    args = r
            except Exception as e:
                store.log(f"Hook on_tool_call ({n}): {e}", "warn")
    return args, None


def tools():
    from .tools import Tool
    out = []
    for n, m in _active():
        api = LOADED[n].get("api")
        for t in getattr(m, "TOOLS", None) or []:
            try:
                fn = t["run"]

                async def run(args, ctx, _fn=fn, _api=api):
                    tok = _CTX.set(ctx)  # Rückfragen aus flexano.tool() landen in diesem Gespräch
                    try:
                        r = await _invoke(_fn, args, _api)
                    finally:
                        _CTX.reset(tok)
                    return r if isinstance(r, str) else json.dumps(r, ensure_ascii=False, default=str)
                params = t.get("parameters") or {}
                if params.get("type") != "object":
                    params = {"type": "object", "properties": params, "required": t.get("required", [])}
                out.append(Tool(t["name"], f"ext:{n}", t.get("description", "")[:800], params, run, None))
            except Exception as e:
                store.log(f"Werkzeug aus {n} fehlerhaft: {e}", "warn")
    return out


def _dashboard_ctx(name: str):
    """Kontext für Klicks auf der eigenen Seite einer Erweiterung: Rückfragen erscheinen als Karte im Dashboard."""
    from .tools import Ctx

    async def emit(ev):
        try:
            from .server import broadcast
            await broadcast(ev)
        except Exception:
            swallowed()

    async def approve(tool: str, reason: str, args: dict | None = None) -> bool:
        import uuid
        from .agent import APPROVALS
        aid = uuid.uuid4().hex[:8]
        fut = asyncio.get_running_loop().create_future()
        APPROVALS[aid] = {"id": aid, "tool": tool, "reason": f"[{name}] {reason}", "args": args or {}, "future": fut,
                          "source": f"erweiterung:{name}", "ts": time.time()}
        await emit({"type": "approval", "id": aid, "tool": tool, "reason": f"[{name}] {reason}"})
        try:
            return await asyncio.wait_for(fut, settings.get("tools.approval_timeout", 300))
        except asyncio.TimeoutError:
            return False
        finally:
            APPROVALS.pop(aid, None)
    return Ctx(emit=emit, approve=approve, source=f"erweiterung:{name}")


async def route(name: str, rname: str, body: dict):
    info = LOADED.get(name)
    if not info or not info.get("module"):
        raise KeyError("Erweiterung nicht geladen")
    fn = (getattr(info["module"], "ROUTES", None) or {}).get(rname)
    if not fn:
        raise KeyError("Schnittstelle nicht gefunden")
    tok = _CTX.set(_dashboard_ctx(name))  # du hast auf der Seite geklickt → Rückfragen kommen ins Dashboard
    try:
        return await _invoke(fn, body, info.get("api"))
    finally:
        _CTX.reset(tok)


# ------------------------------------------------------------------ Verwalten
def save_files(name: str, files: dict, by_agent: bool = False) -> str:
    name = slug(name)
    d = EXT_DIR / name
    d.mkdir(parents=True, exist_ok=True)
    for fname, content in files.items():
        fname = Path(fname).name
        if fname not in ("extension.json", "main.py", "page.html", "README.md") or content is None:
            continue
        (d / fname).write_text(content, "utf-8")
    if not (d / "extension.json").exists():
        (d / "extension.json").write_text(json.dumps({"name": name, "title": name, "description": ""}, ensure_ascii=False, indent=2), "utf-8")
    if by_agent and settings.get("security.plugins_need_approval", True):
        (d / ".wartet").touch()
    return name


def check_code(code: str) -> str:
    import ast
    try:
        ast.parse(code)
        return ""
    except SyntaxError as e:
        return f"Syntaxfehler in Zeile {e.lineno}: {e.msg}"


async def set_enabled(name: str, on: bool):
    if on and not (EXT_DIR / name / "main.py").exists():
        raise ValueError(f"Erweiterung „{name}“ gibt es nicht (oder main.py fehlt)")
    en = [x for x in (settings.get("extensions_enabled") or []) if x != name]
    if on:
        en.append(name)
        (EXT_DIR / name / ".wartet").unlink(missing_ok=True)
    settings.set("extensions_enabled", en)
    if on:
        await load(name)
    else:
        await unload(name)


async def delete(name: str):
    await set_enabled(name, False)
    p = EXT_DIR / slug(name)
    if p.is_symlink():
        p.unlink()  # verknüpfter Projektordner: nur die Verknüpfung lösen, dein Projekt bleibt
    else:
        shutil.rmtree(p, ignore_errors=True)


def export_zip(name: str) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for f in (EXT_DIR / name).iterdir():
            if f.is_file() and not f.name.startswith(".") and f.name not in ("flexano_stub.py", "lokal_testen.py"):
                z.write(f, f"{name}/{f.name}")
    return buf.getvalue()


def import_zip(data: bytes) -> str:
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        names = [n for n in z.namelist() if n.endswith(("extension.json", "main.py", "page.html", "README.md"))]
        if not any(n.endswith("main.py") for n in names):
            raise ValueError("Keine main.py in der ZIP-Datei")
        base = slug(Path([n for n in names if n.endswith("main.py")][0]).parent.name or "importiert")
        files = {Path(n).name: z.read(n).decode("utf-8") for n in names}
    name = save_files(base, files)
    (EXT_DIR / name / ".wartet").touch()  # Importiertes erst nach Freigabe
    return name
