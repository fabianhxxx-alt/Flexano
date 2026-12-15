"""Mit jedem installierten Programm arbeiten: Programme finden, Dateien damit öffnen, Programme starten."""
from __future__ import annotations
from .fehler import swallowed

import asyncio
import configparser
import mimetypes
import os
import shlex
import shutil
import subprocess
import sys
import time
from pathlib import Path

DIRS = [Path("/usr/share/applications"), Path("/usr/local/share/applications"), Path.home() / ".local/share/applications",
        Path("/var/lib/flatpak/exports/share/applications"), Path.home() / ".local/share/flatpak/exports/share/applications",
        Path("/var/lib/snapd/desktop/applications")]
_CACHE = {"ts": 0.0, "apps": []}


def list_apps(refresh: bool = False) -> list[dict]:
    if not refresh and _CACHE["apps"] and time.time() - _CACHE["ts"] < 300:
        return _CACHE["apps"]
    seen, out = set(), []
    if sys.platform in ("win32", "darwin"):
        out = _list_other()
        _CACHE.update(ts=time.time(), apps=out)
        return out
    for d in DIRS:
        if not d.is_dir():
            continue
        for f in sorted(d.glob("*.desktop")):
            if f.name in seen:
                continue
            cp = configparser.RawConfigParser(strict=False, interpolation=None)
            try:
                cp.read(f, encoding="utf-8")
                e = cp["Desktop Entry"]
            except Exception:
                continue
            if e.get("Type", "Application") != "Application" or e.get("NoDisplay", "").lower() == "true" or e.get("Hidden", "").lower() == "true":
                continue
            seen.add(f.name)
            out.append({"id": f.name, "file": str(f), "name": e.get("Name[de]") or e.get("Name") or f.stem,
                        "generic": e.get("GenericName[de]") or e.get("GenericName") or "", "exec": e.get("Exec", ""),
                        "mimes": [m for m in e.get("MimeType", "").split(";") if m], "categories": e.get("Categories", ""),
                        "icon": e.get("Icon", ""), "terminal": e.get("Terminal", "").lower() == "true"})
    out.sort(key=lambda a: a["name"].lower())
    _CACHE.update(ts=time.time(), apps=out)
    return out


def _list_other() -> list[dict]:
    """Windows: Startmenü-Verknüpfungen · macOS: Programme-Ordner."""
    out, seen = [], set()
    if sys.platform == "win32":
        roots = [Path(os.environ.get("APPDATA", "")) / "Microsoft/Windows/Start Menu/Programs",
                 Path(os.environ.get("PROGRAMDATA", "C:/ProgramData")) / "Microsoft/Windows/Start Menu/Programs"]
        files = [f for r in roots if r.is_dir() for f in r.rglob("*.lnk")]
        skip = ("uninstall", "deinstall", "readme", "hilfe", "help", "website")
    else:
        roots = [Path("/Applications"), Path("/System/Applications"), Path.home() / "Applications", Path("/Applications/Utilities")]
        files = [f for r in roots if r.is_dir() for f in r.glob("*.app")]
        skip = ()
    for f in files:
        name = f.stem
        if name.lower() in seen or any(s in name.lower() for s in skip):
            continue
        seen.add(name.lower())
        out.append({"id": name, "file": str(f), "name": name, "generic": "", "exec": "", "mimes": [], "categories": "", "icon": "", "terminal": False})
    out.sort(key=lambda a: a["name"].lower())
    return out


def mime_of(path: str) -> str:
    if shutil.which("xdg-mime") and Path(path).exists():
        try:
            return subprocess.run(["xdg-mime", "query", "filetype", path], capture_output=True, text=True, timeout=5).stdout.strip()
        except Exception:
            swallowed()
    return mimetypes.guess_type(path)[0] or "application/octet-stream"


def default_app(mime: str) -> str:
    if not shutil.which("xdg-mime"):
        return ""
    try:
        return subprocess.run(["xdg-mime", "query", "default", mime], capture_output=True, text=True, timeout=5).stdout.strip()
    except Exception:
        return ""


def apps_for(path: str) -> dict:
    mime = mime_of(path)
    top = mime.split("/")[0] + "/*"
    dflt = default_app(mime)
    if not dflt and (mime.startswith("text/") or mime in ("application/json", "application/xml")):
        dflt = default_app("text/plain")
    alts = {mime, top} | ({"text/plain"} if mime.startswith("text/") or mime in ("application/json", "application/xml", "application/x-shellscript") else set())
    apps = [a for a in list_apps() if alts & set(a["mimes"])]
    apps.sort(key=lambda a: (a["id"] != dflt, a["terminal"], a["name"].lower()))
    return {"mime": mime, "default": dflt, "apps": [{"id": a["id"], "name": a["name"], "default": a["id"] == dflt} for a in apps]}


def find_app(name: str, path: str = "") -> dict | None:
    """Programm per Name finden. Fenster-Programme vor Terminal-Programmen; bei Oberbegriffen
    („Texteditor“, „Bildbetrachter“) lieber ein passendes Programm für die Datei."""
    n = (name or "").lower().strip()
    if not n:
        return None
    apps = list_apps()
    tests = [(lambda a: a["id"].lower() in (n, n + ".desktop"), True), (lambda a: a["name"].lower() == n, True),
             (lambda a: n in a["name"].lower() or n in a["id"].lower(), True), (lambda a: n in a["generic"].lower(), False),
             (lambda a: n in a["exec"].lower().split(" ")[0], True)]
    for test, exact in tests:
        hit = sorted([a for a in apps if test(a)], key=lambda a: a["terminal"])
        if not hit:
            continue
        if not exact and path:  # Oberbegriff: passendes Fenster-Programm für diese Datei bevorzugen
            fit = [a for a in apps_for(path)["apps"]]
            ids = {a["id"] for a in hit}
            gui = [x for x in fit if not next((a for a in apps if a["id"] == x["id"]), {}).get("terminal")]
            pick = next((x for x in gui if x["id"] in ids), None) or (gui[0] if gui and hit[0]["terminal"] else None)
            if pick:
                return next(a for a in apps if a["id"] == pick["id"])
        return hit[0]
    return None


def _exec_cmd(app: dict, files: list[str]) -> list[str]:
    parts = shlex.split(app["exec"])
    out, used = [], False
    for p in parts:
        if p in ("%f", "%u"):
            out += files[:1]
            used = True
        elif p in ("%F", "%U"):
            out += files
            used = True
        elif p.startswith("%"):
            continue
        else:
            out.append(p)
    if files and not used:
        out += files
    return out


async def launch(app: dict | None, files: list[str]) -> str:
    env = dict(os.environ)
    if sys.platform in ("win32", "darwin"):
        from . import osapi
        if app is None and not files:
            return "Weder Programm noch Datei angegeben."
        if app is None:
            await asyncio.to_thread(osapi.open_path, files[0])
        elif sys.platform == "darwin":
            await asyncio.create_subprocess_exec("open", "-a", app["file"], *files)
        elif files:
            await asyncio.create_subprocess_exec("cmd", "/c", "start", "", app["file"], *files, **osapi.hidden())
        else:
            await asyncio.to_thread(os.startfile, app["file"])
        return f"Geöffnet mit {app['name'] if app else 'dem Standard-Programm'}" + (f": {', '.join(files)}" if files else "")
    if app is None:
        if not files:
            return "Weder Programm noch Datei angegeben."
        cmd = ["xdg-open", files[0]]
    elif app.get("terminal"):
        term = next((t for t in ("x-terminal-emulator", "gnome-terminal", "konsole", "xfce4-terminal", "xterm") if shutil.which(t)), None)
        if not term:
            return f"{app['name']} läuft nur im Terminal, aber kein Terminal-Programm gefunden."
        cmd = [term, "--", *_exec_cmd(app, files)] if term == "gnome-terminal" else [term, "-e", " ".join(shlex.quote(x) for x in _exec_cmd(app, files))]
    elif shutil.which("gio") and app.get("file"):
        cmd = ["gio", "launch", app["file"], *files]
    else:
        cmd = _exec_cmd(app, files)
    await asyncio.create_subprocess_exec(*cmd, stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL,
                                         env=env, start_new_session=True)
    return f"Geöffnet mit {app['name'] if app else 'dem Standard-Programm'}" + (f": {', '.join(files)}" if files else "")


async def tool(a: dict) -> str:
    from .tools import _path
    action = a.get("action") or ("open" if a.get("path") else "list")
    path = str(_path(a["path"])) if a.get("path") and not str(a["path"]).startswith(("http://", "https://")) else (a.get("path") or "")
    if action == "list":
        q = (a.get("app") or "").lower()
        apps = [x for x in list_apps(True) if not q or q in x["name"].lower() or q in x["generic"].lower() or q in x["categories"].lower()]
        return f"{len(apps)} Programme:\n" + "\n".join(f"- {x['name']}" + (f" ({x['generic']})" if x["generic"] else "") for x in apps[:200])
    if action == "which":
        if not path:
            return "path fehlt."
        r = apps_for(path)
        return f"Dateityp: {r['mime']}\nPassende Programme:\n" + ("\n".join(f"- {x['name']}{' (Standard)' if x['default'] else ''}" for x in r["apps"]) or "keine gefunden")
    if action == "start":
        app = find_app(a.get("app", ""))
        if not app:
            return f"Programm „{a.get('app')}“ nicht gefunden. Mit action=list nachsehen."
        return await launch(app, [])
    # open
    if not path:
        return "path fehlt."
    if not path.startswith(("http://", "https://")) and not Path(path).exists():
        return f"Datei nicht gefunden: {path}"
    app = find_app(a.get("app", ""), path) if a.get("app") else None
    if a.get("app") and not app:
        return f"Programm „{a.get('app')}“ nicht gefunden. Passende: " + ", ".join(x["name"] for x in apps_for(path)["apps"][:10])
    return await launch(app, [path])
