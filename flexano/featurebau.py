"""Feature-Werkstatt: Flexano baut sich selbst neue Funktionen – wie ein Entwickler.

„Ich hätte gern eine Funktion, die …“ im Chat genügt. Ablauf:
  1. bauen      – die KI schreibt eine Erweiterung (Werkzeuge, eigene Seite, Hintergrund-Aufgabe …)
  2. testen     – in einem abgeschotteten Testlauf (eigener Prozess): Programme starten, Dateien außerhalb eines Test-
                  ordners schreiben/löschen und Internet sind dort gesperrt. Jedes Werkzeug wird mit Beispielwerten aufgerufen.
  3. nachbessern – Fehler gehen zurück an die KI, bis zu 3 Runden
  4. zeigen     – was die Funktion darf (Internet, Dateien, Programme …) + KI-Sicherheitsprüfung
  5. einschalten – NUR nach deinem Klick, dann sofort live (ohne Neustart)
  6. ändern & zurück – jede Version wird gesichert; „zurück“ stellt die vorige wieder her
"""
from __future__ import annotations

import ast
import asyncio
import json
import re
import shutil
import sys
import tempfile
import time
from pathlib import Path

from . import extensions, store
from .config import settings
from .tools import S, tool

EXT_DIR = extensions.EXT_DIR
VERSIONS = ".versionen"
DRAFT = ".entwurf"  # Änderungen an einer LAUFENDEN Funktion warten hier auf die Freigabe (der Datei-Beobachter sieht Unterordner nicht)
FILES = ("extension.json", "main.py", "page.html", "README.md")


def _write(d: Path, files: dict):
    d.mkdir(parents=True, exist_ok=True)
    for f in FILES:
        p = d / f
        if files.get(f):
            p.write_text(files[f], "utf-8")
        elif p.exists() and f not in ("README.md",):
            p.unlink()


def apply_draft(name: str) -> str:
    """Freigegebenen Entwurf übernehmen: vorher den laufenden Stand sichern. Gibt die Versions-ID der Sicherung zurück."""
    draft = EXT_DIR / name / DRAFT
    files = {f: (draft / f).read_text("utf-8") for f in FILES if (draft / f).exists()}
    vid = backup(name)
    _write(EXT_DIR / name, files)
    shutil.rmtree(draft, ignore_errors=True)
    return vid


def discard_draft(name: str):
    shutil.rmtree(EXT_DIR / name / DRAFT, ignore_errors=True)


# ------------------------------------------------------------------ Versionen
def _current(name: str) -> dict:
    d = EXT_DIR / name
    return {f: (d / f).read_text("utf-8") for f in FILES if (d / f).exists()}


def backup(name: str) -> str:
    """Aktuellen Stand sichern (vor jeder Änderung). Gibt die Versions-ID zurück ('' = nichts zu sichern)."""
    cur = _current(name)
    if not cur.get("main.py"):
        return ""
    vid = time.strftime("%Y%m%d-%H%M%S")
    d = EXT_DIR / name / VERSIONS / vid
    n = 1
    while d.exists():
        d = EXT_DIR / name / VERSIONS / f"{vid}-{n}"
        n += 1
    d.mkdir(parents=True)
    for f, c in cur.items():
        (d / f).write_text(c, "utf-8")
    old = sorted((EXT_DIR / name / VERSIONS).iterdir())
    for x in old[:-10]:  # die letzten 10 Versionen behalten
        shutil.rmtree(x, ignore_errors=True)
    return d.name


def versions(name: str) -> list[str]:
    d = EXT_DIR / name / VERSIONS
    return sorted((x.name for x in d.iterdir() if x.is_dir()), reverse=True) if d.exists() else []


async def rollback(name: str) -> str:
    """Vorige Version wiederherstellen (und – wenn eingeschaltet – sofort neu laden)."""
    vs = versions(name)
    if not vs:
        return f"Für „{name}“ gibt es keine ältere Version."
    src = EXT_DIR / name / VERSIONS / vs[0]
    for f in FILES:
        p = EXT_DIR / name / f
        if (src / f).exists():
            p.write_text((src / f).read_text("utf-8"), "utf-8")
        elif p.exists() and f != "README.md":
            p.unlink()
    shutil.rmtree(src, ignore_errors=True)
    if extensions.enabled(name):
        info = await extensions.load(name)
        if info.get("error"):
            return f"Zurückgesetzt, aber beim Laden: {info['error']}"
    return f"„{name}“ ist wieder auf dem Stand vom {vs[0][:8]} {vs[0][9:11]}:{vs[0][11:13]}."


# ------------------------------------------------------------------ Was darf die Funktion?
def permissions(code: str) -> list[str]:
    """Liest aus dem Code, was die Funktion tun kann – verständlich für Menschen."""
    try:
        tree = ast.parse(code)
    except SyntaxError:
        return ["Code ist fehlerhaft"]
    names, calls, attrs = set(), set(), set()
    for n in ast.walk(tree):
        if isinstance(n, ast.Import):
            names.update(a.name.split(".")[0] for a in n.names)
        elif isinstance(n, ast.ImportFrom) and n.module:
            names.add(n.module.split(".")[0])
        elif isinstance(n, ast.Attribute):
            attrs.add(n.attr)
        elif isinstance(n, ast.Call) and isinstance(n.func, ast.Name):
            calls.add(n.func.id)
    out = []
    if names & {"urllib", "http", "httpx", "requests", "aiohttp", "socket", "smtplib", "ftplib", "websockets"} or "http" in attrs:
        out.append("🌐 Internet benutzen")
    writes = attrs & {"write_text", "write_bytes", "unlink", "rmdir", "rename", "replace", "mkdir", "remove", "rmtree", "move", "copy", "copyfile"}
    if writes or ("open" in calls and re.search(r"open\([^)]*['\"][wax]\+?b?['\"]", code)):
        out.append("💾 Dateien schreiben oder löschen")
    if names & {"subprocess", "pty"} or attrs & {"system", "popen", "startfile", "spawnl", "execv"}:
        out.append("⚙️ Programme starten")
    if names & {"ctypes", "winreg", "_winapi"}:
        out.append("🔧 Tief ins System greifen (ctypes/Registry)")
    if "notify" in attrs:
        out.append("🔔 Dir Nachrichten schicken")
    if "ask" in attrs:
        out.append("🤖 Die KI fragen (kostet Tokens)")
    if re.search(r"^\s*(async\s+)?def\s+run\s*\(", code, re.M):
        out.append("⏱ Dauerhaft im Hintergrund laufen")
    used = sorted(set(re.findall(r"\.tool\(\s*[\"']([\w.-]+)[\"']", code)))
    if used:
        if set(used) & {"shell", "python", "open_with"}:
            out.append("⚙️ Programme starten / Befehle ausführen (mit Rückfrage wie im Chat)")
        if set(used) & {"desktop", "pc"}:
            out.append("🖱 Den PC bedienen (Fenster, Maus, Tastatur)")
        if "browser" in used:
            out.append("🌐 Webseiten bedienen (eigener Browser)")
        if any(u.startswith("mcp__") for u in used):
            out.append("🔌 Verbundene Apps benutzen (" + ", ".join(sorted({u.split("__")[1] for u in used if u.startswith("mcp__")})) + ")")
        out.append("🧰 Nutzt Flexano-Werkzeuge: " + ", ".join(used))
    hooks = [h for h in ("on_message", "after_answer", "on_tool_call") if re.search(rf"^\s*(async\s+)?def\s+{h}\s*\(", code, re.M)]
    if hooks:
        out.append("👀 Deine Nachrichten, Antworten oder Werkzeug-Aufrufe mitlesen/ändern")
    return out or ["✅ Nichts Besonderes (nur rechnen/Text)"]


# ------------------------------------------------------------------ Abgeschotteter Testlauf
RUNNER = r'''
import asyncio, importlib.util, inspect, json, os, sys, tempfile, traceback
sys.dont_write_bytecode = True
ext_dir, tmp = sys.argv[1], tempfile.mkdtemp(prefix="flexano-featuretest-")
tmp_real = os.path.realpath(tmp)
BLOCK_ALWAYS = {"subprocess.Popen", "os.system", "os.posix_spawn", "os.spawn", "os.exec", "os.startfile", "os.kill",
                "ctypes.dlopen", "ctypes.dlsym", "winreg.OpenKey", "winreg.CreateKey", "winreg.SetValue", "socket.connect",
                "socket.getaddrinfo", "urllib.Request", "shutil.rmtree", "os.rmdir"}
FS_EVENTS = {"os.remove", "os.rename", "os.mkdir", "os.chmod", "shutil.copyfile", "shutil.move", "os.truncate"}
blocked = []
def _inside(p):
    try:
        return os.path.realpath(str(p)).startswith(tmp_real)
    except Exception:
        return False
def hook(event, args):
    if event in BLOCK_ALWAYS or event.startswith("subprocess."):
        blocked.append(event)
        raise PermissionError("Im Testlauf gesperrt: " + event)
    if event in FS_EVENTS and not all(_inside(a) for a in args[:2] if isinstance(a, (str, bytes, os.PathLike))):
        blocked.append(event)
        raise PermissionError("Im Testlauf gesperrt: " + event)
    if event == "open" and args and isinstance(args[0], (str, bytes, os.PathLike)):
        mode = str(args[1] or "r") if len(args) > 1 else "r"
        flags = args[2] if len(args) > 2 and isinstance(args[2], int) else 0
        writing = any(c in mode for c in "wax+") or (flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT))
        if writing and not _inside(args[0]):
            blocked.append("Datei schreiben")
            raise PermissionError("Im Testlauf gesperrt: Datei schreiben außerhalb des Testordners")

class FakeHttp:
    def __getattr__(self, name):
        async def nope(*a, **k):
            raise PermissionError("Im Testlauf gesperrt: Internet")
        return nope

class FakeAPI:
    def __init__(self):
        self.name, self.data_dir, self.sent = "test", __import__("pathlib").Path(tmp) / "daten", []
        self.data_dir.mkdir(parents=True, exist_ok=True)
    http = FakeHttp()
    def setting(self, key, default=None):
        return default
    def set_setting(self, key, value):
        pass
    def log(self, text):
        pass
    async def notify(self, text, channel=None):
        self.sent.append(text); return True
    async def ask(self, text, regler=None):
        return "Testantwort der KI"
    async def chat_message(self, *a, **k):
        pass
    def tools(self):
        return ["shell", "desktop", "browser", "open_with", "web_search"]
    async def tool(self, name, args=None):
        blocked.append("Werkzeug " + str(name))
        raise PermissionError("Im Testlauf nicht ausgeführt: Werkzeug " + str(name))

def sample(schema):
    t = (schema or {}).get("type")
    if "enum" in (schema or {}):
        return schema["enum"][0]
    if "default" in (schema or {}):
        return schema["default"]
    return {"integer": 2, "number": 2.5, "boolean": False, "array": [], "object": {}}.get(t, "Berlin")

async def call(fn, arg, api):
    try:
        n = len([p for p in inspect.signature(fn).parameters.values() if p.kind in (p.POSITIONAL_ONLY, p.POSITIONAL_OR_KEYWORD)])
    except (TypeError, ValueError):
        n = 1
    a = (arg, api) if n >= 2 else (arg,)
    if inspect.iscoroutinefunction(fn):
        return await fn(*a)
    r = await asyncio.to_thread(fn, *a)  # eigener Faden: so greift die Zeitgrenze auch bei blockierendem Code
    return await r if inspect.isawaitable(r) else r

def short(e):
    tb = traceback.extract_tb(e.__traceback__)
    where = next((f"Zeile {f.lineno}: {f.line}" for f in reversed(tb) if f.filename.endswith("main.py")), "")
    return f"{type(e).__name__}: {e}" + (f" ({where})" if where else "")

async def main():
    rep = {"load": "", "tools": [], "routes": [], "problems": [], "blocked": []}
    sys.addaudithook(hook)
    api = FakeAPI()
    try:
        spec = importlib.util.spec_from_file_location("flexano_featuretest", os.path.join(ext_dir, "main.py"))
        mod = importlib.util.module_from_spec(spec)
        mod.FLEXANO = api
        spec.loader.exec_module(mod)
    except Exception as e:
        rep["load"] = short(e)
        return rep
    tools = getattr(mod, "TOOLS", None) or []
    if not isinstance(tools, list):
        rep["problems"].append("TOOLS muss eine Liste sein")
        tools = []
    for t in tools:
        if not isinstance(t, dict) or not t.get("name") or not callable(t.get("run")):
            rep["problems"].append(f"Werkzeug falsch aufgebaut (braucht name und run): {str(t)[:80]}")
            continue
        params = t.get("parameters") or {}
        props = params.get("properties", params) if isinstance(params, dict) else {}
        args = {k: sample(v) for k, v in props.items() if isinstance(v, dict)}
        try:
            r = await asyncio.wait_for(call(t["run"], args, api), 20)
            rep["tools"].append({"name": t["name"], "ok": True, "result": str(r)[:200]})
        except PermissionError as e:
            rep["tools"].append({"name": t["name"], "ok": True, "result": "", "note": str(e)})
        except asyncio.TimeoutError:
            rep["tools"].append({"name": t["name"], "ok": False, "error": "hängt (über 20 Sekunden)"})
        except Exception as e:
            rep["tools"].append({"name": t["name"], "ok": False, "error": short(e), "args": args})
    routes = getattr(mod, "ROUTES", None) or {}
    for rname, fn in (routes.items() if isinstance(routes, dict) else []):
        try:
            await asyncio.wait_for(call(fn, {}, api), 20)
            rep["routes"].append({"name": rname, "ok": True})
        except PermissionError as e:
            rep["routes"].append({"name": rname, "ok": True, "note": str(e)})
        except Exception as e:
            rep["routes"].append({"name": rname, "ok": False, "error": short(e)})
    rep["blocked"] = sorted(set(blocked))
    return rep

_loop = asyncio.new_event_loop()  # nicht asyncio.run(): das würde am Ende auf hängende Test-Fäden warten
print("@@REPORT@@" + json.dumps(_loop.run_until_complete(main()), ensure_ascii=False, default=str), flush=True)
os._exit(0)  # nicht auf hängende Test-Fäden warten
'''


async def selftest(files: dict) -> dict:
    """Erweiterung in einem eigenen, abgeschotteten Prozess laden und alle Werkzeuge/Schnittstellen ausprobieren."""
    d = Path(tempfile.mkdtemp(prefix="flexano-featurebau-"))
    try:
        for f, c in files.items():
            if f in FILES and c:
                (d / f).write_text(c, "utf-8")
        runner = d / "_test_runner.py"
        runner.write_text(RUNNER, "utf-8")
        from . import osapi
        p = await asyncio.create_subprocess_exec(sys.executable, "-X", "utf8", "-I", str(runner), str(d), stdout=asyncio.subprocess.PIPE,
                                                 stderr=asyncio.subprocess.STDOUT, **osapi.hidden())
        try:
            out, _ = await asyncio.wait_for(p.communicate(), 120)
        except asyncio.TimeoutError:
            p.kill()
            return {"load": "Testlauf hängt (über 2 Minuten)", "tools": [], "routes": [], "problems": [], "blocked": []}
        txt = out.decode("utf-8", "replace")
        if "@@REPORT@@" not in txt:
            return {"load": "Testlauf abgestürzt: " + txt[-600:], "tools": [], "routes": [], "problems": [], "blocked": []}
        return json.loads(txt.split("@@REPORT@@", 1)[1].strip().splitlines()[0])
    finally:
        shutil.rmtree(d, ignore_errors=True)


def problems(rep: dict) -> list[str]:
    out = []
    if rep.get("load"):
        out.append("Laden: " + rep["load"])
    out += rep.get("problems") or []
    out += [f"Werkzeug {t['name']}: {t['error']}" for t in rep.get("tools") or [] if not t.get("ok")]
    out += [f"Schnittstelle {r['name']}: {r['error']}" for r in rep.get("routes") or [] if not r.get("ok")]
    return out


async def review(files: dict, request: str) -> dict:
    """KI-Sicherheitsprüfung: tut der Code, was gewünscht war – und nichts Heimliches?"""
    from .agent import ask_json, roles
    try:
        models = roles(int(settings.get("regler.level", 0)))["planner"]
    except Exception:
        return {"risk": "unbekannt", "reasons": [], "summary": ""}
    quiet = lambda ev: asyncio.sleep(0)
    j = await ask_json(models,
                       "Prüfe diese Flexano-Erweiterung. Tut sie genau das Gewünschte – und nichts Heimliches (Daten an fremde Server "
                       "schicken, Passwörter/Schlüssel lesen, Dateien löschen, Programme starten, ohne dass es zur Aufgabe gehört)? "
                       "'summary' erklärt in 1–2 einfachen Sätzen, was die Funktion kann und wie man sie benutzt (z. B. was man im Chat sagt). "
                       'Format: {"risk": "niedrig"|"mittel"|"hoch", "reasons": ["…"], "summary": "…"}',
                       f"Wunsch des Nutzers: {request}\n\n" + "\n\n".join(f"### {k}\n{v[:12000]}" for k, v in files.items() if k != "README.md"),
                       quiet, "feature prüfen", {"risk": "unbekannt", "reasons": [], "summary": ""})
    risk = str(j.get("risk") or "unbekannt").lower()
    return {"risk": risk if risk in ("niedrig", "mittel", "hoch") else "unbekannt",
            "reasons": [str(r)[:200] for r in (j.get("reasons") or [])][:4], "summary": str(j.get("summary") or "")[:400]}


# ------------------------------------------------------------------ Zusatzpakete (Python)
PKG_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,60}(\[[A-Za-z0-9,_-]+\])?((==|>=|<=|~=|!=|>|<)[0-9][0-9A-Za-z.*+-]{0,20})?$")


def requires(files: dict) -> list[str]:
    try:
        req = json.loads(files.get("extension.json") or "{}").get("requires") or []
    except Exception:
        return []
    return [str(r).strip() for r in req if isinstance(r, str) and str(r).strip()][:15]


def missing_packages(pkgs: list[str]) -> list[str]:
    from importlib import metadata
    out = []
    for p in pkgs:
        name = re.split(r"[\[<>=!~]", p, 1)[0]
        try:
            metadata.distribution(name)
        except metadata.PackageNotFoundError:
            out.append(p)
    return out


async def install_packages(pkgs: list[str]) -> tuple[bool, str]:
    """Pakete aus PyPI in Flexano' eigene Umgebung installieren (keine Adressen, keine Optionen – nur Paketnamen)."""
    bad = [p for p in pkgs if not PKG_RE.match(p)]
    if bad:
        return False, "Ungültige Paketnamen: " + ", ".join(bad)
    from . import osapi
    proc = await asyncio.create_subprocess_exec(sys.executable, "-m", "pip", "install", "-q", "--disable-pip-version-check",
                                                "--only-binary=:all:", "--", *pkgs, stdout=asyncio.subprocess.PIPE,
                                                stderr=asyncio.subprocess.STDOUT, **osapi.hidden())
    try:
        out, _ = await asyncio.wait_for(proc.communicate(), 600)
    except asyncio.TimeoutError:
        proc.kill()
        return False, "Installation dauert über 10 Minuten – abgebrochen."
    txt = out.decode("utf-8", "replace")[-800:]
    store.log(f"Feature-Werkstatt: Pakete {'installiert' if proc.returncode == 0 else 'NICHT installiert'}: {', '.join(pkgs)}")
    return proc.returncode == 0, txt


def tool_catalog() -> str:
    """Kurze Liste aller Werkzeuge, die eine Erweiterung über FLEXANO.tool() benutzen kann."""
    try:
        from .tools import active_tools
        ts = [t for t in active_tools() if t.name not in extensions.NO_TOOLS_FROM_EXT and not t.group.startswith("ext:")]
    except Exception:
        return ""
    lines = [f"- {t.name}: {(t.description or '').split('.')[0][:110]}" for t in sorted(ts, key=lambda t: t.name)]
    return "\n".join(lines[:120])


# ------------------------------------------------------------------ Bauen
def _name_for(request: str, files: dict) -> str:
    try:
        n = json.loads(files.get("extension.json") or "{}").get("name") or ""
    except Exception:
        n = ""
    return extensions.slug(n or " ".join(re.findall(r"[a-zA-ZäöüÄÖÜß]+", request)[:3]) or "funktion")


async def build(request: str, name: str = "", emit=None, rounds: int = 3, install_cb=None) -> dict:
    """Bauen → testen → nachbessern. Speichert ausgeschaltet (wartet auf Freigabe). Gibt einen Bericht zurück.
    install_cb(pakete) -> bool fragt den Nutzer, ob fehlende Python-Pakete installiert werden dürfen."""
    from . import devkit
    say = emit or (lambda ev: asyncio.sleep(0))
    cat = tool_catalog()
    task = request + (f"\n\nVERFÜGBARE FLEXANO-WERKZEUGE für `await FLEXANO.tool(name, args)`:\n{cat}" if cat else "")
    denied: set = set()
    name = extensions.slug(name) if name else ""
    current = _current(name) if name else {}
    update = bool(current.get("main.py"))
    files, rep, error = {}, {}, ""
    for i in range(rounds):
        await say({"type": "status", "text": f"🛠 {'Ändere' if update else 'Baue'} die Funktion (Runde {i + 1}/{rounds}) …"})
        res = await devkit.generate("extension", task, files or current or None, error)
        files = {k: v for k, v in (res.get("files") or {}).items() if k in FILES and v}
        if not files.get("main.py"):
            error = res.get("warning") or "main.py fehlt"
            continue
        need = [p for p in missing_packages(requires(files)) if p not in denied]
        if need:  # Zusatzpakete: nur nach Rückfrage installieren
            await say({"type": "status", "text": "📦 Braucht Pakete: " + ", ".join(need)})
            ok = await install_cb(need) if install_cb else False
            if not ok:
                denied.update(need)
                error = (f"Der Nutzer hat die Pakete {', '.join(need)} nicht erlaubt (oder die Installation ging nicht). "
                         "Baue die Funktion ohne diese Pakete (Standardbibliothek, FLEXANO.http oder FLEXANO.tool).")
                continue
            ok, out = await install_packages(need)
            if not ok:
                denied.update(need)
                error = f"Die Pakete {', '.join(need)} ließen sich nicht installieren: {out[-300:]} – nimm andere oder keine."
                continue
        await say({"type": "status", "text": "🧪 Teste im abgeschotteten Testlauf …"})
        rep = await selftest(files)
        probs = problems(rep)
        if not probs:
            error = ""
            break
        error = "Beim Testen:\n" + "\n".join(probs)
    if not files.get("main.py"):
        return {"ok": False, "error": error or "Die KI hat keinen Code geliefert."}
    name = name or _name_for(request, files)
    try:  # Name im Manifest passend setzen
        man = json.loads(files.get("extension.json") or "{}")
    except Exception:
        man = {}
    man["name"] = name
    man.setdefault("title", name)
    man.setdefault("description", request[:200])
    files["extension.json"] = json.dumps(man, ensure_ascii=False, indent=2)
    await say({"type": "status", "text": "🔒 Sicherheitsprüfung …"})
    rv = await review(files, request)
    was_on = extensions.enabled(name)
    if update:  # Änderung: erst als Entwurf – die laufende Version bleibt unberührt, bis du zustimmst
        _write(EXT_DIR / name / DRAFT, files)
    else:  # neu: ausgeschaltet speichern, wartet auf Freigabe
        extensions.save_files(name, files, by_agent=True)
    return {"ok": not error, "name": name, "title": man.get("title"), "update": update, "was_on": was_on, "backup": "",
            "files": sorted(files), "permissions": permissions(files["main.py"]) + (["📦 Zusatzpakete: " + ", ".join(requires(files))] if requires(files) else []),
            "test": rep,
            "problems": problems(rep) if error else [], "review": rv,
            "tools": [t["name"] for t in rep.get("tools") or []], "routes": [r["name"] for r in rep.get("routes") or []],
            "page": bool(files.get("page.html"))}


def report_text(r: dict) -> str:
    if not r.get("ok") and not r.get("name"):
        return "Konnte die Funktion nicht bauen: " + r.get("error", "")
    lines = [f"Funktion „{r['title']}“ ({r['name']}) – {'geändert' if r['update'] else 'neu gebaut'}."]
    if r["review"].get("summary"):
        lines.append(r["review"]["summary"])
    lines.append("Darf: " + " · ".join(r["permissions"]))
    tested = [t for t in (r["test"].get("tools") or [])]
    if tested:
        lines.append("Getestet: " + ", ".join(f"{t['name']} {'✓' if t.get('ok') else '✗'}" for t in tested))
    if r["test"].get("blocked"):
        lines.append("Im Testlauf gesperrt (braucht später echte Rechte): " + ", ".join(r["test"]["blocked"]))
    if r["problems"]:
        lines.append("⚠️ Noch offene Fehler: " + "; ".join(r["problems"][:3]))
    lines.append(f"Sicherheitsprüfung: {r['review']['risk']}" + (f" – {'; '.join(r['review']['reasons'])}" if r["review"]["reasons"] else ""))
    if r["page"]:
        lines.append("Mit eigener Seite im Menü.")
    return "\n".join(lines)


# ------------------------------------------------------------------ Werkzeuge für die KI
@tool("feature_build", "plugins",
      "Baut Flexano eine NEUE FUNKTION oder ändert eine vorhandene – für WIRKLICH ALLES, auch zum Steuern anderer Programme "
      "(über deren Befehlszeile, Fenster/Maus, Office-Automatisierung, Webseiten, Schnittstellen, Zusatzpakete) – wenn der Nutzer sagt „ich hätte gern eine Funktion, die …“, "
      "„bau mir …“, „kannst du Flexano beibringen …“, „ändere meine Funktion …“. Läuft wie ein Entwickler: bauen, im abgeschotteten "
      "Testlauf prüfen, Fehler selbst beheben, Sicherheitsprüfung – dann fragt es den Nutzer und schaltet die Funktion OHNE NEUSTART ein. "
      "Bei unklaren Wünschen VORHER mit ask_user nachfragen. Geht es um ein bestimmtes Programm oder einen Dienst, prüfe VORHER mit "
      "app_search, ob es dafür schon eine fertige App gibt (dann app_connect statt selbst bauen). Für eine Änderung den Namen aus feature_list angeben. "
      "Beschreibe den Wunsch vollständig (was rein, was raus, wann, Beispiele).",
      {"request": S("Der Wunsch, vollständig und konkret beschrieben"), "name": S("Name einer vorhandenen Funktion (nur zum Ändern)")}, ["request"])
async def t_feature_build(a, ctx):
    async def ask_packages(pkgs):
        if not getattr(ctx, "approve", None):
            return False
        return await ctx.approve("pakete", "Die neue Funktion braucht diese Python-Pakete:\n" + "\n".join(f"• {p}" for p in pkgs)
                                 + "\n\nDarf Flexano sie aus dem offiziellen Python-Verzeichnis (PyPI) in seine eigene Umgebung "
                                   "installieren? (Dein Windows bleibt unberührt.)", {"packages": pkgs})
    r = await build(a["request"], a.get("name") or "", getattr(ctx, "emit", None), install_cb=ask_packages)
    text = report_text(r)
    if not r.get("name"):
        return text
    if r["review"]["risk"] == "hoch":
        return text + "\n\nDie Sicherheitsprüfung ist ROT – deshalb NICHT eingeschaltet. Der Nutzer kann sie in der Werkstatt ansehen."
    ask = f"{text}\n\n{'Änderung übernehmen' if r['update'] else 'Jetzt einschalten'}? (sofort aktiv, ohne Neustart)"
    ok = await ctx.approve("feature_build", ask, {"name": r["name"]}) if getattr(ctx, "approve", None) else False
    if not ok:
        if r["update"]:
            discard_draft(r["name"])  # die laufende Version war nie angefasst
            return text + "\n\nNicht übernommen – die bisherige Version bleibt, wie sie ist."
        return text + "\n\nNoch nicht eingeschaltet – der Nutzer kann das in der Werkstatt jederzeit tun."
    vid = apply_draft(r["name"]) if r["update"] else ""
    if extensions.enabled(r["name"]):
        info = await extensions.load(r["name"])  # sofort neu laden
    else:
        await extensions.set_enabled(r["name"], True)
        info = extensions.LOADED.get(r["name"]) or {}
    if info.get("error"):
        if vid:
            await rollback(r["name"])
            return text + f"\n\nBeim Einschalten ging etwas schief ({info['error']}) – die vorige Version ist wiederhergestellt."
        return text + f"\n\nBeim Einschalten ging etwas schief: {info['error']}"
    store.log(f"Feature-Werkstatt: „{r['name']}“ {'geändert' if r['update'] else 'gebaut'} und eingeschaltet")
    how = ("Die neuen Werkzeuge kannst du ab sofort benutzen: " + ", ".join(r["tools"]) + ".") if r["tools"] else ""
    return text + f"\n\n✅ Eingeschaltet – sofort aktiv, ohne Neustart. {how} Zurück zur vorigen Version: feature_rollback."


@tool("feature_list", "plugins", "Listet die selbstgebauten Funktionen (Erweiterungen) mit Namen, Beschreibung, an/aus und Versionen.", {})
async def t_feature_list(a, ctx):
    out = []
    for i in extensions.all_info():
        n = i.get("name") or ""
        out.append(f"- {n}: {i.get('description') or i.get('title') or ''} ({'an' if i.get('enabled') else 'aus'}, {len(versions(n))} ältere Versionen)")
    return "\n".join(out) or "Noch keine eigenen Funktionen."


@tool("feature_rollback", "plugins", "Setzt eine selbstgebaute Funktion auf ihre vorige Version zurück (z. B. wenn eine Änderung nicht gefällt).",
      {"name": S("Name der Funktion")}, ["name"])
async def t_feature_rollback(a, ctx):
    return await rollback(extensions.slug(a["name"]))
