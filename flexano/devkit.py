"""Werkstatt: Werkzeuge, Erweiterungen und Skills mit den eigenen KI-Modellen bauen, ändern, reparieren –
oder außerhalb (VS Code …) entwickeln: geänderte Dateien werden automatisch neu geladen."""
from __future__ import annotations
from .fehler import swallowed

import asyncio
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

from . import osapi
from .config import settings
from . import extensions, features, store

TOOL_FORMAT = '''"""Kurze Beschreibung"""
NAME = "werkzeugname"
DESCRIPTION = "Was das Werkzeug macht (für die KI verständlich)"
PARAMETERS = {"stadt": {"type": "string", "description": "Name der Stadt"}}
REQUIRED = ["stadt"]


def run(args):
    # args ist ein dict mit den Parametern. Rückgabe: Text.
    return "Ergebnis"
'''

EXT_RULES = extensions.__doc__ + '''
Regeln für main.py:
- Python-Standardbibliothek und httpx (über FLEXANO.http, asynchron: await FLEXANO.http.get(...)) gehen immer.
- Weitere Python-Pakete (z. B. openpyxl für Excel, python-docx für Word, pypdf für PDF, pillow für Bilder, pywin32 für
  Office-/Windows-Steuerung per COM, pywinauto für Fenster, pyautogui, feedparser …) trägst du in extension.json unter
  "requires": ["paketname"] ein – Flexano fragt den Nutzer und installiert sie. Importiere sie IN den Funktionen
  (nicht ganz oben), damit ein fehlendes Paket nicht das Laden verhindert.
- ALLES, was Flexano selbst kann, nutzt du über `await FLEXANO.tool("werkzeugname", {argumente})` → Text. Gleiche
  Sicherheitsregeln und Rückfragen wie im Chat – du musst nichts selbst absichern. Damit steuerst du andere Programme:
    · Befehle/Programme der Befehlszeile: tool("shell", {"command": "..."})  (z. B. ffmpeg, git, winget, PowerShell)
    · Programm starten / Datei mit Programm öffnen: tool("open_with", {"action": "start"|"open", "app": "...", "path": "..."})
    · Fenster, Maus, Tastatur, Bildschirm: tool("desktop", {...}) bzw. tool("pc", {...})
    · Webseiten wie ein Mensch bedienen (Klicks, Formulare, Logins): tool("browser", {"action": "open", "url": ...})
    · Verbundene Apps (Home Assistant, Notion, …): tool("mcp__<app>__<funktion>", {...})
    · Python ausführen, Dateien lesen/schreiben, Kalender, Erinnerungen, Wissensbasis, Websuche: die passenden Werkzeuge
  Fehler eines Werkzeugs kommen als Ausnahme (Exception) – abfangen und verständlich zurückgeben.
- Funktionen in TOOLS bekommen ein dict und geben Text (oder JSON-fähige Daten) zurück; sie dürfen async sein.
- run(flexano) läuft dauerhaft im Hintergrund: Schleife mit await asyncio.sleep(...), Fehler abfangen.
- page.html ist eine vollständige, eigenständige HTML-Seite (modernes Design, alles inline). FARBEN NUR über diese CSS-Variablen:
  var(--bg) Hintergrund, var(--panel) Karten, var(--line) Rahmen, var(--text) Schrift, var(--muted) blasse Schrift, var(--accent) Akzent.
  Im :root nur als Rückfall definieren – Flexano setzt sie automatisch passend zu Hell/Dunkel des Dashboards. Keine festen Hintergrundfarben. Sie ruft Daten mit
  fetch("/api/ext/<name>/<route>", {method:"POST", headers:{"Content-Type":"application/json"}, body: JSON.stringify({...})}) ab.
- extension.json: {"name","title","description","icon" (ein Emoji),"version","requires": ["paket", …],
  "settings": {"schluessel": {"label","type": "text|number|bool","default","help"}}}
'''


def _models():
    from .agent import roles
    R = roles(int(settings.get("regler.level", 0)))
    # Fürs Programmieren das beste verfügbare Modell: Premium (wenn erlaubt) > Code-Modell > Hauptmodell
    route = [m for m in (settings.get("models.routes.code") or [])]
    from .agent import _usable
    return (R["planner"] if R["level"] >= 2 else []) + _usable(route) + R["worker"]


def _code_block(text: str, lang: str = "") -> str:
    m = re.findall(r"```(?:%s|python|py|html|json|markdown|md)?\s*\n(.*?)```" % lang, text or "", re.S)
    return (max(m, key=len) if m else text or "").strip()


async def _ask(system: str, user: str) -> str:
    from .agent import llm
    quiet = lambda ev: asyncio.sleep(0)
    from .studio import creator_models  # gewähltes Text-Modell für Baupläne & Code (einmalig oder als Standard)
    rep = await llm(creator_models(), [{"role": "system", "content": system}, {"role": "user", "content": user}], None, quiet, "werkstatt")
    return rep.text


async def generate(kind: str, description: str, current: dict | None = None, error: str = "") -> dict:
    """kind: tool | extension | skill. current = bisheriger Stand (zum Ändern/Reparieren), error = Fehlermeldung."""
    task = description.strip()
    ctx = ""
    if current:
        ctx = "\n\nBISHERIGER STAND:\n" + "\n\n".join(f"### {k}\n```\n{v}\n```" for k, v in current.items() if v)
    if error:
        ctx += f"\n\nFEHLERMELDUNG BEIM TESTEN:\n{error[:3000]}\nBehebe den Fehler."
    if kind == "tool":
        sys = ("Du schreibst ein Werkzeug (Plugin) für den KI-Assistenten Flexano in Python. Gib NUR die komplette Datei in einem ```python Block zurück. "
               "Exakt dieses Format:\n" + TOOL_FORMAT + "\nNur Standardbibliothek (urllib, json, datetime …). Fehler abfangen und als verständlichen Text zurückgeben. "
               "Kommentare und Texte auf Deutsch.")
        for attempt in range(2):
            code = _code_block(await _ask(sys, f"Aufgabe: {task}{ctx}"), "python")
            err = extensions.check_code(code)
            meta_ok = "def run" in code and "NAME" in code
            if not err and meta_ok:
                return {"files": {"plugin.py": code}}
            ctx += f"\n\nDein letzter Versuch war fehlerhaft ({err or 'Format falsch: NAME und def run(args) fehlen'}):\n```python\n{code}\n```"
        return {"files": {"plugin.py": code}, "warning": err or "Format unvollständig"}
    if kind == "skill":
        sys = ("Du schreibst einen Skill (Schritt-für-Schritt-Anleitung) für den KI-Assistenten Flexano im SKILL.md-Format. Gib NUR die Datei zurück in einem ```markdown Block: "
               "Kopf zwischen --- mit name (klein-mit-bindestrichen) und description (1 Satz: wann nützlich), danach Markdown mit "
               "## Wann benutzen, ## Schritte (nummeriert, mit konkreten Werkzeugen wie web_search, shell, read_file, write_file, calculator …), "
               "## Fallstricke, ## Prüfen. Auf Deutsch.")
        text = _code_block(await _ask(sys, f"Skill für: {task}{ctx}"), "markdown")
        if not text.startswith("---"):
            text = f"---\nname: {re.sub(r'[^a-z0-9]+', '-', task.lower())[:40].strip('-')}\ndescription: {task[:150]}\n---\n\n" + text
        return {"files": {"SKILL.md": text}}
    # Erweiterung
    sys = ("Du baust eine Erweiterung für den KI-Assistenten Flexano. So funktionieren Erweiterungen:\n" + EXT_RULES +
           "\nGib die Dateien GENAU so zurück, jede in ihrem eigenen Block:\n### extension.json\n```json\n...\n```\n### main.py\n```python\n...\n```\n"
           "### page.html (nur wenn eine Dashboard-Seite sinnvoll ist)\n```html\n...\n```\nTexte auf Deutsch.")
    files = {}
    for attempt in range(2):
        out = await _ask(sys, f"Erweiterung: {task}{ctx}")
        files = {}
        for fname, lang in (("extension.json", "json"), ("main.py", "python"), ("page.html", "html")):
            m = re.search(r"#+\s*" + re.escape(fname) + r"[^\n]*\n+```(?:" + lang + r")?\s*\n(.*?)```", out, re.S)
            if m:
                files[fname] = m.group(1).strip()
        if "main.py" not in files:
            blocks = re.findall(r"```python\s*\n(.*?)```", out, re.S)
            if blocks:
                files["main.py"] = max(blocks, key=len).strip()
        err = extensions.check_code(files.get("main.py", "")) if files.get("main.py") else "main.py fehlt"
        try:
            json.loads(files.get("extension.json", "{}"))
        except Exception as e:
            err = err or f"extension.json ist kein gültiges JSON: {e}"
        if not err:
            wants_page = re.search(r"seite|dashboard|oberfläche|anzeige|page|html|ansicht", task, re.I)
            if wants_page and not files.get("page.html"):
                files["page.html"] = await _page_for(task, files)
            return {"files": files}
        ctx += f"\n\nDein letzter Versuch war fehlerhaft: {err}. Bitte vollständig und korrekt neu."
    return {"files": files, "warning": err}


async def _page_for(task: str, files: dict) -> str:
    """Schreibt die Dashboard-Seite passend zu den vorhandenen ROUTES."""
    try:
        name = json.loads(files.get("extension.json") or "{}").get("name") or "NAME"
    except Exception:
        name = "NAME"
    sys = ("Schreibe page.html für eine Flexano-Erweiterung: eine vollständige, eigenständige HTML-Seite mit modernem Design, alles inline. "
           "FARBEN NUR über die CSS-Variablen var(--bg), var(--panel), var(--line), var(--text), var(--muted), var(--accent) – im :root nur als Rückfall "
           "definieren; Flexano setzt sie automatisch passend zum hellen oder dunklen Dashboard. Keine festen Hintergrund- oder Schriftfarben. "
           "Alles auf Deutsch, gut bedienbar auch am Handy. "
           "Daten holt und speichert sie NUR über die vorhandenen ROUTES aus main.py: "
           f"fetch('/api/ext/{name}/<route>', {{method:'POST', headers:{{'Content-Type':'application/json'}}, body: JSON.stringify({{...}})}}). "
           "Gib NUR den HTML-Code in einem ```html Block zurück.")
    out = await _ask(sys, f"Aufgabe: {task}\n\nmain.py:\n```python\n{files.get('main.py', '')[:9000]}\n```")
    return _code_block(out, "html")


# ------------------------------------------------------------------ Einfache Werkzeuge direkt speichern (von dir geschrieben)
def save_tool_file(code: str) -> dict:
    err = extensions.check_code(code)
    if err:
        return {"ok": False, "error": err}
    m = re.search(r'^NAME\s*=\s*["\']([^"\']+)["\']', code, re.M)
    if not m or "def run" not in code:
        return {"ok": False, "error": "Es fehlen NAME = \"...\" oder def run(args)."}
    name = re.sub(r"[^a-z0-9_]", "_", m.group(1).lower()).strip("_")[:40]
    p = features.PDIR / f"{name}.py"
    if p.exists():
        features.checkpoint(p, "Werkstatt")
    (features.PDIR / f"{name}.py.pending").unlink(missing_ok=True)
    p.write_text(code, "utf-8")
    meta = features._plugin_meta(p)
    if meta.get("error"):
        return {"ok": False, "error": meta["error"]}
    return {"ok": True, "name": name, "file": p.name}


# ------------------------------------------------------------------ Außerhalb entwickeln – mit JEDEM Editor
# (id, Anzeige, Programme die es sein könnten, im Terminal?)
EDITORS = [
    ("vscode", "VS Code", ["code", "code-insiders"], False), ("vscodium", "VSCodium", ["codium"], False),
    ("cursor", "Cursor", ["cursor"], False), ("windsurf", "Windsurf", ["windsurf"], False), ("zed", "Zed", ["zed", "zeditor"], False),
    ("pycharm", "PyCharm", ["pycharm", "pycharm-professional", "pycharm-community", "charm"], False),
    ("idea", "IntelliJ IDEA", ["idea", "idea-ultimate", "idea-community"], False), ("fleet", "JetBrains Fleet", ["fleet"], False),
    ("sublime", "Sublime Text", ["subl", "sublime_text"], False), ("lapce", "Lapce", ["lapce"], False),
    ("kate", "Kate", ["kate"], False), ("gedit", "Gedit", ["gedit", "gnome-text-editor"], False), ("xed", "Xed", ["xed"], False),
    ("geany", "Geany", ["geany"], False), ("mousepad", "Mousepad", ["mousepad"], False), ("pluma", "Pluma", ["pluma"], False),
    ("emacs", "Emacs", ["emacs"], False), ("nvim", "Neovim (Terminal)", ["nvim"], True), ("vim", "Vim (Terminal)", ["vim"], True),
    ("helix", "Helix (Terminal)", ["hx", "helix"], True), ("micro", "Micro (Terminal)", ["micro"], True), ("nano", "Nano (Terminal)", ["nano"], True),
    ("files", "Dateimanager", ["explorer" if sys.platform == "win32" else "open" if sys.platform == "darwin" else "xdg-open"], False),
]
TERMINALS = [["gnome-terminal", "--"], ["konsole", "-e"], ["xfce4-terminal", "-x"], ["kitty"], ["alacritty", "-e"], ["xterm", "-e"]]
FLATPAKS = {"com.visualstudio.code": "vscode", "com.vscodium.codium": "vscodium", "dev.zed.Zed": "zed", "com.jetbrains.PyCharm-Community": "pycharm",
            "com.jetbrains.PyCharm-Professional": "pycharm", "com.sublimetext.three": "sublime", "org.kde.kate": "kate", "org.geany.Geany": "geany"}


def _which_any(cmds):
    for c in cmds:
        p = shutil.which(c)
        if p:
            return p
    for c in cmds:  # JetBrains Toolbox legt Startskripte hier ab
        p = Path.home() / ".local/share/JetBrains/Toolbox/scripts" / c
        if p.exists():
            return str(p)
    return None


def detect_editors() -> list[dict]:
    """Findet installierte Editoren – nur nachschauen, nichts starten."""
    out = []
    for eid, label, cmds, term in EDITORS:
        p = _which_any(cmds)
        if p:
            out.append({"id": eid, "label": label, "cmd": [p], "terminal": term})
    try:
        apps = subprocess.run(["flatpak", "list", "--app", "--columns=application"], capture_output=True, text=True, timeout=5).stdout.split()
        for app, eid in FLATPAKS.items():
            if app in apps and not any(e["id"] == eid for e in out):
                label = next(l for i, l, _, _ in EDITORS if i == eid) + " (Flatpak)"
                out.append({"id": eid, "label": label, "cmd": ["flatpak", "run", app], "terminal": False})
    except Exception:
        swallowed()
    return out


def open_folder(path: Path, editor: str | None = None) -> str:
    path.mkdir(parents=True, exist_ok=True)
    choice = editor or settings.get("devkit.editor") or "auto"
    if choice == "custom" and settings.get("devkit.editor_cmd"):
        import shlex
        cmd = [c.replace("{pfad}", str(path)) for c in shlex.split(settings.get("devkit.editor_cmd"))]
        if not any("{pfad}" in c for c in shlex.split(settings.get("devkit.editor_cmd"))):
            cmd.append(str(path))
        subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **osapi.detach())
        return f"Geöffnet mit eigenem Befehl: {path}"
    eds = detect_editors()
    ed = next((e for e in eds if e["id"] == choice), None) or (eds[0] if eds else None)
    if not ed:
        return f"Kein Editor gefunden – Ordner: {path}"
    cmd = ed["cmd"] + [str(path)]
    if ed["terminal"] and sys.platform in ("win32", "darwin"):
        osapi.open_terminal(cmd, cwd=str(path))
        return f"Geöffnet mit {ed['label']}: {path}"
    if ed["terminal"]:
        term = next((t for t in TERMINALS if shutil.which(t[0])), None)
        if not term:
            return f"Kein Terminal gefunden – Ordner: {path}"
        cmd = term + cmd
    subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, cwd=str(path), **osapi.detach())
    return f"Geöffnet mit {ed['label']}: {path}"


def link_folder(folder: str, name: str = "", template: str = "leer") -> str:
    """Eine Erweiterung aus einem beliebigen Projektordner (z. B. Git-Projekt) einbinden – Flexano verknüpft nur, kopiert nichts."""
    from .ext_templates import TEMPLATES
    src = Path(folder).expanduser().resolve()
    src.mkdir(parents=True, exist_ok=True)
    name = extensions.slug(name or src.name)
    if not (src / "main.py").exists():  # leerer Ordner -> Vorlage hineinlegen
        for f, content in TEMPLATES.get(template, TEMPLATES["leer"]).items():
            if not (src / f).exists():
                (src / f).write_text(content.replace("{{name}}", name), "utf-8")
    link = extensions.EXT_DIR / name
    if link.exists() or link.is_symlink():
        raise ValueError(f"Eine Erweiterung „{name}“ gibt es schon")
    if sys.platform == "win32":  # Windows: Verzeichnis-Verknüpfung (Junction) braucht keine Admin-Rechte
        subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(src)], check=True, capture_output=True, **osapi.hidden())
    else:
        link.symlink_to(src, target_is_directory=True)
    write_helpers(link)
    return name


HELPER_STUB = '''"""Nur für die Autovervollständigung in deinem Editor (PyCharm, VS Code, Zed …).
Flexano setzt beim Laden automatisch FLEXANO = echtes Objekt. Diese Datei wird von Flexano nicht benutzt."""
from pathlib import Path


class FlexanoAPI:
    data_dir: Path  # eigener Ordner für Dateien dieser Erweiterung
    http: "httpx.AsyncClient"  # z. B. r = await FLEXANO.http.get(url)

    def setting(self, key: str, default=None): """Einstellung dieser Erweiterung lesen (Standard aus extension.json)."""
    def set_setting(self, key: str, value) -> None: """Einstellung speichern."""
    def log(self, text: str) -> None: """Ins Flexano-Protokoll schreiben (Dashboard → Kosten & Logs)."""
    async def notify(self, text: str, channel: str | None = None) -> str: """Nachricht an den Nutzer (Telegram, ntfy …)."""
    async def ask(self, text: str, regler: int | None = None) -> str: """Flexano eine Aufgabe geben und die Antwort bekommen."""
    async def chat_message(self, chat: str, user: str, name: str, text: str, reply) -> None: """Für eigene Chat-Kanäle."""


FLEXANO = FlexanoAPI()
'''

HELPER_TEST = '''"""Erweiterung OHNE Flexano testen – funktioniert in jedem Editor/Terminal:
    python lokal_testen.py                         zeigt, was die Erweiterung anbietet
    python lokal_testen.py WERKZEUG '{"x": 1}'     ruft ein Werkzeug auf
    python lokal_testen.py route ROUTE '{"x": 1}'  ruft eine Schnittstelle auf
"""
import asyncio, importlib.util, inspect, json, sys
from pathlib import Path

HIER = Path(__file__).resolve().parent
MANIFEST = json.loads((HIER / "extension.json").read_text("utf-8")) if (HIER / "extension.json").exists() else {}


class FakeFlexano:
    def __init__(self):
        self.data_dir = HIER / "daten"; self.data_dir.mkdir(exist_ok=True); self._s = {}
        try:
            import httpx; self.http = httpx.AsyncClient(timeout=30, follow_redirects=True)
        except ImportError:
            self.http = None
    def setting(self, k, d=None): return self._s.get(k, (MANIFEST.get("settings", {}).get(k) or {}).get("default", d))
    def set_setting(self, k, v): self._s[k] = v
    def log(self, t): print("[log]", t)
    async def notify(self, t, channel=None): print("[Benachrichtigung]", t); return "ok"
    async def ask(self, t, regler=None): return f"(Test: Flexano würde hier antworten auf: {t})"
    async def chat_message(self, chat, user, name, text, reply): await reply(f"(Test-Antwort auf: {text})")


async def call(fn, arg, flexano):
    n = len([p for p in inspect.signature(fn).parameters.values() if p.kind in (p.POSITIONAL_ONLY, p.POSITIONAL_OR_KEYWORD)])
    r = fn(*((arg, flexano) if n >= 2 else (arg,)))
    return await r if inspect.isawaitable(r) else r


async def main():
    flexano = FakeFlexano()
    spec = importlib.util.spec_from_file_location("erweiterung", HIER / "main.py")
    m = importlib.util.module_from_spec(spec); m.FLEXANO = flexano; spec.loader.exec_module(m)
    tools = {t["name"]: t for t in getattr(m, "TOOLS", [])}
    routes = getattr(m, "ROUTES", {}) or {}
    a = sys.argv[1:]
    if not a:
        print("Werkzeuge:", list(tools) or "keine"); print("Schnittstellen:", list(routes) or "keine")
        print("Hooks:", [h for h in ("on_message", "after_answer", "on_tool_call", "run", "on_startup") if callable(getattr(m, h, None))] or "keine")
    elif a[0] == "route":
        print(json.dumps(await call(routes[a[1]], json.loads(a[2]) if len(a) > 2 else {}, flexano), ensure_ascii=False, indent=2, default=str))
    else:
        print(await call(tools[a[0]]["run"], json.loads(a[1]) if len(a) > 1 else {}, flexano))

asyncio.run(main())
'''


def write_helpers(d: Path):
    """Hilfsdateien für jeden Editor: Autovervollständigung + Testen ohne Flexano."""
    for fname, content in (("flexano_stub.py", HELPER_STUB), ("lokal_testen.py", HELPER_TEST)):
        p = d / fname
        if not p.exists():
            p.write_text(content, "utf-8")


_MTIMES: dict[str, float] = {}


def _stamp(d: Path) -> float:
    return max((f.stat().st_mtime for f in d.iterdir() if f.is_file()), default=0)


async def watch(broadcast):
    """Lädt Erweiterungen automatisch neu, sobald eine Datei gespeichert wird (auch aus VS Code & Co.)."""
    while True:
        try:
            for d in extensions.EXT_DIR.iterdir():
                if not d.is_dir() or not extensions.enabled(d.name):
                    continue
                st = _stamp(d)
                old = _MTIMES.get(d.name)
                _MTIMES[d.name] = st
                loaded_at = extensions.LOADED.get(d.name, {}).get("loaded_at", 0)
                if (old is not None and st > old) or (old is None and loaded_at and st > loaded_at + 0.5):
                    info = await extensions.load(d.name)
                    await broadcast({"type": "ext_reloaded", "name": d.name, "error": info.get("error", "")})
        except Exception as e:
            store.log(f"Werkstatt-Beobachter: {e}", "warn")
        await asyncio.sleep(2)


GUIDE = """# Flexano-Erweiterungen selbst entwickeln

Jede Erweiterung ist ein Ordner hier drin. Speicherst du eine Datei, lädt Flexano sie automatisch neu
(Fehler siehst du sofort im Dashboard unter „Werkstatt“).

{doc}

## Kleinstes Beispiel (main.py)

```python
TOOLS = [{{
    "name": "wuerfeln",
    "description": "Würfelt eine Zahl von 1 bis 6",
    "parameters": {{}},
    "run": lambda args: str(__import__("random").randint(1, 6)),
}}]

def after_answer(answer, info):
    return answer  # hier könnte man jede Antwort verändern
```

## Mit welchem Werkzeug du willst

- **Jeder Editor** (VS Code, Cursor, Windsurf, PyCharm/JetBrains, Zed, Sublime, Kate, Geany, Vim, Emacs …):
  Ordner öffnen, bearbeiten, speichern – Flexano lädt automatisch neu. Den Lieblings-Editor stellst du im Dashboard
  unter Werkstatt → „Entwickeln mit …“ ein (auch eigener Befehl möglich).
- **Eigener Projektordner / Git**: Werkstatt → „Eigenen Projektordner einbinden“. Die Erweiterung bleibt in deinem Ordner.
- **Autovervollständigung**: `flexano_stub.py` in jedem Erweiterungs-Ordner.
- **Ohne Flexano testen**: `python lokal_testen.py` (zeigt alles an), `python lokal_testen.py WERKZEUG '{{"x": 1}}'`.
- **Kommandozeile / andere Rechner / Online-IDEs**: `tools/flexano-dev.py` im Flexano-Ordner (nur Python nötig):
  `flexano dev liste | holen | hochladen | beobachten | testen | route | bauen | fragen | logs`
  Von einem anderen Rechner: `curl -O http://<flexano-pc>:8765/flexano-dev.py` und `python3 flexano-dev.py einrichten URL SCHLÜSSEL`.
- **KI-Coding-Tools** (Claude Code, Cursor, Windsurf, Cline, Zed, JetBrains AI, Continue …): `python3 flexano-dev.py mcp`
  ist ein MCP-Server. Fertige Einträge zum Kopieren: Dashboard → Werkstatt → „Einrichten für …“.

Tipps: Mit `flexano doctor` werden fehlerhafte Erweiterungen erkannt. ZIP-Export/-Import im Dashboard.
"""


def write_guide_and_helpers():
    write_guide()
    for d in extensions.EXT_DIR.iterdir():
        if d.is_dir():
            write_helpers(d)


def write_guide():
    (extensions.EXT_DIR / "ANLEITUNG.md").write_text(GUIDE.format(doc=extensions.__doc__.strip()), "utf-8")
    from .ext_templates import install_examples
    install_examples(extensions.EXT_DIR)
