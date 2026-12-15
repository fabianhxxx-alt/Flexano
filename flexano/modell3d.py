"""3D-Werkstatt: 3D-Modelle erstellen lassen – mit JEDER KI.

So geht's ohne spezielle 3D-KI: Die KI schreibt einen Bauplan (kurzes JavaScript mit Grundformen, Drehkörpern,
Extrusionen …). Flexano baut ihn in einem unsichtbaren Browser ohne Internet zusammen, rendert vier Ansichten, lässt sie
(mit Bild-Modell) prüfen, bessert nach und speichert GLB (Ansehen/AR), STL (3D-Druck) und OBJ. Jede Version wird gesichert.
Optional: Meshy (echte KI-3D-Modelle, z. B. Figuren/Tiere) mit eigenem Schlüssel im Tresor.
"""
from __future__ import annotations
from .fehler import swallowed

import asyncio
import base64
import json
import re
import shutil
import tempfile
import threading
import time
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import store
from .config import settings
from .tools import S, tool

WEB = Path(__file__).parent / "web"
EXT3D = (".glb", ".gltf", ".obj", ".stl", ".ply", ".fbx", ".3mf", ".dae")
VERSIONS = ".versionen"
HTTP_TRANSPORT = None  # nur für Tests (Meshy)


def root() -> Path:
    d = Path(settings.get("tools.workdir") or (Path.home() / "Flexano")).expanduser() / "3D-Modelle"
    d.mkdir(parents=True, exist_ok=True)
    return d


def slug(text: str) -> str:
    from .projekte import slug as s
    return s(text)


def mdir(name: str) -> Path:
    return root() / slug(name)


def meta(d: Path) -> dict:
    try:
        return json.loads((d / "modell.json").read_text("utf-8"))
    except Exception:
        return {}


def all_models() -> list[dict]:
    out = []
    for d in sorted(root().iterdir(), key=lambda p: p.stat().st_mtime, reverse=True):
        if d.is_dir() and (d / "modell.json").exists():
            m = meta(d)
            out.append({"name": d.name, "title": m.get("title") or d.name, "request": m.get("request", ""), "updated": m.get("updated", 0),
                        "size": (m.get("stats") or {}).get("size"), "triangles": (m.get("stats") or {}).get("triangles"),
                        "source": m.get("source", "code"), "versions": len(versions(d.name)), "path": str(d),
                        "files": [f.name for f in d.iterdir() if f.suffix in (".glb", ".stl", ".obj")], "preview": (d / "vorschau.png").exists()})
    return out


def versions(name: str) -> list[str]:
    v = mdir(name) / VERSIONS
    return sorted((x.name for x in v.iterdir() if x.is_dir()), reverse=True) if v.exists() else []


def backup(name: str):
    d = mdir(name)
    vd = d / VERSIONS / time.strftime("%Y%m%d-%H%M%S")
    n = 1
    while vd.exists():
        vd = d / VERSIONS / (time.strftime("%Y%m%d-%H%M%S") + f"-{n}")
        n += 1
    vd.mkdir(parents=True)
    for f in d.iterdir():
        if f.is_file():
            shutil.copy2(f, vd / f.name)
    for old in versions(name)[10:]:
        shutil.rmtree(d / VERSIONS / old, ignore_errors=True)


def rollback(name: str) -> str:
    vs = versions(name)
    if not vs:
        return "Keine frühere Version vorhanden."
    d = mdir(name)
    src = d / VERSIONS / vs[0]
    for f in d.iterdir():
        if f.is_file():
            f.unlink()
    for f in src.iterdir():
        shutil.copy2(f, d / f.name)
    shutil.rmtree(src, ignore_errors=True)
    return "Zurück auf die vorige Version."


# ------------------------------------------------------------------ Werkbank (unsichtbarer Browser)
async def bench(task: dict, files: dict[str, Path] | None = None) -> dict:
    """task: {"code": …} oder {"file": name, "unit": "m"|"mm"}, "export": ["glb","stl","obj"]. files: Dateien, die H.load/„file“ lesen darf."""
    try:
        from playwright.async_api import async_playwright
        from .browser import find_browser
    except Exception:
        return {"ok": False, "error": "Kein Browser für die 3D-Werkbank (Playwright fehlt)."}
    work = Path(tempfile.mkdtemp(prefix="flexano-3d-"))
    for n, p in (files or {}).items():
        shutil.copy2(p, work / n)

    class H(SimpleHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def translate_path(self, path):
            from urllib.parse import unquote
            p = unquote(path.split("?", 1)[0])
            if p.startswith("/vendor/"):
                base, rel = WEB / "vendor", p[len("/vendor/"):]
            elif p.startswith("/work/"):
                base, rel = work, p[len("/work/"):]
            elif p == "/bank.html":
                return str(WEB / "modell3d.html")
            else:
                return str(work / "__nichts__")
            f = (base / rel).resolve()
            return str(f) if base.resolve() in f.parents or f == base.resolve() else str(work / "__nichts__")

        def guess_type(self, path):
            return "text/javascript" if str(path).endswith(".js") else super().guess_type(path)
    srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    port = srv.server_address[1]
    try:
        async with async_playwright() as pw:
            kw = {"headless": True, "args": ["--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"]}
            exe = find_browser()
            if exe:
                kw["executable_path"] = exe
            b = await pw.chromium.launch(**kw)
            try:
                page = await b.new_page()

                async def guard(route):  # nur die eigene Werkbank – kein Internet, kein Flexano
                    if route.request.url.startswith(f"http://127.0.0.1:{port}/"):
                        await route.continue_()
                    else:
                        await route.abort()
                await page.route("**/*", guard)
                logs = []
                page.on("console", lambda m: logs.append(m.text) if m.type == "error" else None)
                await page.goto(f"http://127.0.0.1:{port}/bank.html", wait_until="load", timeout=30000)
                await page.wait_for_function("window.ready === true", timeout=30000)
                res = await asyncio.wait_for(page.evaluate("t => window.flex(t)", task), 120)
                if not res.get("ok") and logs and not res.get("error"):
                    res["error"] = " | ".join(logs[:3])
                return res
            finally:
                await b.close()
    except asyncio.TimeoutError:
        return {"ok": False, "error": "Der Bauplan lief über 2 Minuten (Endlosschleife oder viel zu fein?)."}
    except Exception as e:
        return {"ok": False, "error": f"3D-Werkbank: {str(e)[:300]}"}
    finally:
        srv.shutdown()
        shutil.rmtree(work, ignore_errors=True)


def save_outputs(d: Path, res: dict):
    files = res.get("files") or {}
    if files.get("glb"):
        (d / "modell.glb").write_bytes(base64.b64decode(files["glb"]))
    if files.get("stl"):
        (d / "modell.stl").write_bytes(base64.b64decode(files["stl"]))
    if files.get("obj"):
        (d / "modell.obj").write_text(files["obj"], "utf-8")
    if res.get("preview", "").startswith("data:image/png;base64,"):
        (d / "vorschau.png").write_bytes(base64.b64decode(res["preview"].split(",", 1)[1]))


# ------------------------------------------------------------------ Bauplan von der KI
RULES = """Du entwirfst ein 3D-Modell als Bauplan in JavaScript (three.js). Dein Code ist der KÖRPER einer async-Funktion mit
den Variablen THREE, scene und H (Helfer). Einheit: MILLIMETER. Das Modell steht auf dem Boden (unterste Kante y = 0),
mittig bei x = 0, z = 0. y zeigt nach oben. Winkel in GRAD.
Helfer (color = "#rrggbb", pos = [x,y,z] = Mittelpunkt, rot = [rx,ry,rz] in Grad, o = Optionen):
- H.box(breite, höhe, tiefe, color, pos, rot, {r: rundung})
- H.cylinder(radiusOben, radiusUnten, höhe, color, pos, rot, {seg, open})
- H.sphere(r, color, pos, rot)          - H.cone(r, höhe, color, pos, rot)
- H.torus(r, dicke, color, pos, rot, {arc: grad})
- H.lathe([[radius, höhe], …], color, pos, rot)  → Drehkörper (Vase, Tasse, Flasche, Figur-Rumpf …), Punkte von unten nach oben
- H.extrude([[x,y], …], tiefe, color, pos, rot, {holes: [[[x,y],…]], bevel})  → Umriss in die Tiefe ziehen (Halter, Schild, Logo)
- H.circle(r, n, cx, cy) → Punkte eines Kreises (z. B. für Löcher)
- H.tube([[x,y,z], …], radius, color, {closed})  → Rohr/Kabel/Griff entlang einer Kurve
- H.parametric((u, v) => [x, y, z], color)       → freie Fläche
- H.group(pos, rot) → Gruppe; Teile mit {parent: gruppe} hineinlegen
- await H.load("datei.glb", pos, rot, scale) → angehängtes Modell einbauen (nur wenn genannt)
- Material: H.mat(color, {metal: 0..1, rough: 0..1, opacity}) – oder einfach color.
Regeln: Realistische Proportionen und echte Maße (z. B. Tasse ~ 80 mm Ø, 95 mm hoch). Genug Details, damit man das Objekt
sofort erkennt. Für 3D-Druck: Teile müssen sich berühren/überlappen, Wände ≥ 1,5 mm, nichts schwebt. Keine Texturen/Bilder
laden, kein fetch, kein DOM. Höchstens ~300 Teile.
Antworte mit einer Zeile TITEL: <kurzer Name> und dann NUR dem Code in EINEM ```javascript Block."""


async def generate(request: str, current: str = "", error: str = "", attached: list[str] | None = None) -> tuple[str, str]:
    from .devkit import _ask
    user = f"WUNSCH: {request}"
    if attached:
        user += "\nAngehängte Modelle (mit await H.load(name) benutzbar): " + ", ".join(attached)
    if current:
        user += f"\n\nBISHERIGER BAUPLAN (ändere nur, was nötig ist, gib aber den ganzen Code zurück):\n```javascript\n{current}\n```"
    if error:
        user += f"\n\nPROBLEM BEIM BAUEN/ANSEHEN – bitte beheben:\n{error[:2500]}"
    out = await _ask(RULES, user)
    title = (re.search(r"TITEL:\s*\**(.+?)\**\s*$", out or "", re.M) or [None, ""])[1].strip()[:60]
    blocks = re.findall(r"```(?:javascript|js)?\s*\n(.*?)\n```", out or "", re.S)
    return title, (max(blocks, key=len) if blocks else "").strip()


async def look(preview: str, request: str) -> str:
    """Bild-Modell prüft die vier Ansichten. '' = passt (oder kein Bild-Modell)."""
    if not preview.startswith("data:image/png;base64,"):
        return ""
    try:
        from . import features
        txt = await features.describe_images([{"mime": "image/png", "data": preview.split(",", 1)[1]}],
                                             f"Das sind vier Ansichten (vorne, rechts, oben, schräg) eines gerade gebauten 3D-Modells. Gewünscht war: "
                                             f"„{request[:400]}“. Antworte NUR mit OK, wenn man das Gewünschte klar erkennt und nichts falsch schwebt "
                                             "oder verdreht ist. Sonst nenne kurz und konkret, was falsch ist oder fehlt.")
    except Exception:
        return ""
    t = (txt or "").strip()
    return "" if not t or t.upper().startswith("OK") or t.startswith("(") else t[:700]


async def build(request: str, name: str = "", emit=None, rounds: int = 3, attached: dict[str, Path] | None = None) -> dict:
    say = emit or (lambda ev: asyncio.sleep(0))
    existing = mdir(name) if name and (mdir(name) / "modell.json").exists() else None
    m = meta(existing) if existing else {}
    current = (existing / "bauplan.js").read_text("utf-8") if existing and (existing / "bauplan.js").exists() else ""
    full = (m.get("request", "") + "\n\nÄNDERUNG: " + request) if existing else request
    code, title, error, res, looked = current, m.get("title", ""), "", {}, False
    for r in range(1, rounds + 1):
        await say({"type": "status", "text": f"🧊 3D-Werkstatt: Runde {r} – {'entwerfe' if r == 1 and not existing else 'bessere nach'} …"})
        t, new = await generate(full, code, error, list(attached or {}))
        title = title or t
        if not new:
            error = "Es kam kein Code zurück. Antworte mit TITEL und EINEM ```javascript Block."
            continue
        code = new
        await say({"type": "status", "text": "🧊 3D-Werkstatt: baue und schaue es mir an …"})
        res = await bench({"code": code, "export": ["glb", "stl", "obj"]}, attached)
        if not res.get("ok"):
            error = res.get("error") or "Unbekannter Fehler"
            continue
        error = ""
        if r < rounds and not looked and settings.get("modell3d.vision_check", True):
            looked = True
            problem = await look(res.get("preview", ""), full)
            if problem:
                error = "Beim Ansehen der vier Ansichten aufgefallen: " + problem
                res["look"] = problem
                continue
        break
    if not res.get("ok"):
        return {"ok": False, "error": error or "Nichts gebaut."}
    n = existing.name if existing else slug(name or title or request[:40])
    d = root() / n
    if not existing and d.exists():
        i = 2
        while (root() / f"{n}-{i}").exists():
            i += 1
        n, d = f"{n}-{i}", root() / f"{n}-{i}"
    d.mkdir(parents=True, exist_ok=True)
    if existing:
        backup(n)
    for a, p in (attached or {}).items():  # angehängte Teile mitspeichern, damit der Bauplan auch später läuft
        if not (d / a).exists():
            shutil.copy2(p, d / a)
    (d / "bauplan.js").write_text(code, "utf-8")
    save_outputs(d, res)
    now = time.time()
    (d / "modell.json").write_text(json.dumps({"title": title or n, "request": full[:4000], "source": "code", "stats": res.get("stats"),
                                               "created": m.get("created", now), "updated": now,
                                               "attached": sorted(set(m.get("attached", [])) | set(attached or {}))},
                                              ensure_ascii=False, indent=1), "utf-8")
    store.log(f"3D-Modell „{title or n}“ {'geändert' if existing else 'gebaut'}")
    return {"ok": True, "name": n, "title": title or n, "path": str(d), "stats": res.get("stats"), "changed": bool(existing),
            "remaining": error, "look": res.get("look", "")}


# ------------------------------------------------------------------ Optional: Meshy (echte KI-3D-Modelle)
def meshy_key() -> str:
    from . import vault
    return vault._value("Meshy") or settings.secret("meshy_api_key") or ""


async def meshy(request: str, name: str = "", emit=None) -> dict:
    import httpx
    say = emit or (lambda ev: asyncio.sleep(0))
    key = meshy_key()
    kw = {"transport": HTTP_TRANSPORT} if HTTP_TRANSPORT else {}
    async with httpx.AsyncClient(timeout=60, headers={"Authorization": f"Bearer {key}"}, **kw) as c:
        r = await c.post("https://api.meshy.ai/openapi/v2/text-to-3d", json={"mode": "preview", "prompt": request[:600], "art_style": "realistic"})
        if r.status_code >= 400:
            return {"ok": False, "error": f"Meshy meldet {r.status_code}: {r.text[:200]}"}
        tid = r.json().get("result")
        for i in range(120):  # bis zu 10 Minuten
            await asyncio.sleep(5 if not HTTP_TRANSPORT else 0)
            j = (await c.get(f"https://api.meshy.ai/openapi/v2/text-to-3d/{tid}")).json()
            if i % 6 == 0:
                await say({"type": "status", "text": f"🧊 Meshy: {j.get('status', '?')} {j.get('progress', 0)} %"})
            if j.get("status") == "SUCCEEDED":
                url = (j.get("model_urls") or {}).get("glb")
                break
            if j.get("status") in ("FAILED", "CANCELED", "EXPIRED"):
                return {"ok": False, "error": f"Meshy: {j.get('status')} {j.get('task_error', '')}"}
        else:
            return {"ok": False, "error": "Meshy hat nach 10 Minuten nicht geliefert."}
        glb = (await c.get(url)).content
    tmp = Path(tempfile.mkdtemp(prefix="flexano-meshy-")) / "meshy.glb"
    tmp.write_bytes(glb)
    res = await bench({"file": "meshy.glb", "unit": "m", "export": ["stl", "obj"]}, {"meshy.glb": tmp})
    n = slug(name or request[:40])
    d = root() / n
    if d.exists():
        backup(n)
    d.mkdir(parents=True, exist_ok=True)
    shutil.copy2(tmp, d / "modell.glb")
    save_outputs(d, {**res, "files": {k: v for k, v in (res.get("files") or {}).items() if k != "glb"}})
    now = time.time()
    (d / "modell.json").write_text(json.dumps({"title": request[:60], "request": request, "source": "meshy", "stats": res.get("stats"),
                                               "created": now, "updated": now}, ensure_ascii=False, indent=1), "utf-8")
    shutil.rmtree(tmp.parent, ignore_errors=True)
    return {"ok": True, "name": n, "title": request[:60], "path": str(d), "stats": res.get("stats"), "changed": False, "remaining": "", "look": ""}


# ------------------------------------------------------------------ Angehängte 3D-Modelle (Chat)
async def inspect(path: Path) -> dict:
    """Angehängtes Modell ansehen: Maße, Dreiecke, vier Ansichten."""
    ext = path.suffix.lower()
    name = "modell" + ext
    return await bench({"file": name, "unit": "m" if ext in (".glb", ".gltf") else "mm", "export": []}, {name: path})


async def convert(path: Path, fmt: str, out: Path) -> str:
    ext = path.suffix.lower()
    name = "modell" + ext
    res = await bench({"file": name, "unit": "m" if ext in (".glb", ".gltf") else "mm", "export": [fmt]}, {name: path})
    if not res.get("ok"):
        raise RuntimeError(res.get("error") or "Umwandeln ging nicht")
    data = (res.get("files") or {}).get(fmt)
    if not data:
        raise RuntimeError("Nichts exportiert")
    if fmt == "obj":
        out.write_text(data, "utf-8")
    else:
        out.write_bytes(base64.b64decode(data))
    return str(out)


# ------------------------------------------------------------------ Werkzeuge für die KI
def _approval(a):
    if str(a.get("mode") or "").lower() == "meshy":
        return "Den Wunsch an Meshy (externer KI-3D-Dienst, kostet Meshy-Guthaben) schicken?\n" + str(a.get("request") or "")[:300]
    return None


@tool("model3d_create", "plugins",
      "3D-WERKSTATT: erstellt oder ändert ein 3D-MODELL (Gegenstände, Möbel, Gebäude, Fahrzeuge, Ersatzteile, Halter, Figuren, "
      "Geschenke, 3D-Druck-Teile …). Entwirft, baut, schaut sich vier Ansichten an, bessert nach und speichert GLB (Ansehen/AR), "
      "STL (3D-Druck) und OBJ – mit Vorschau zum Drehen. Ändern: name aus model3d_list. Angehängte Modelle: attach=Pfade. "
      "mode=meshy nur für sehr organische/realistische Dinge (Tiere, Menschen), wenn der Nutzer einen Meshy-Schlüssel hat.",
      {"request": S("Was gebaut/geändert werden soll – mit Maßen, wenn bekannt"), "name": S("Nur zum Ändern: Name des Modells"),
       "attach": {"type": "array", "items": {"type": "string"}, "description": "Pfade angehängter 3D-Dateien, die eingebaut werden sollen"},
       "mode": S("code (Standard, geht mit jeder KI) oder meshy")}, ["request"], _approval)
async def t_model3d_create(a, ctx):
    from .tools import _path
    emit = getattr(ctx, "emit", None)
    if not a.get("mode"):
        a = {**a, "mode": settings.get("media.model3d") or "code"}
    if str(a.get("mode") or "").lower() == "meshy":
        if not meshy_key():
            return "Für Meshy fehlt der Schlüssel „Meshy“ im Tresor (meshy.ai → API). Bitte mit secret_request darum – oder ohne mode bauen."
        r = await meshy(str(a["request"]), str(a.get("name") or ""), emit)
    else:
        att = {}
        for p in a.get("attach") or []:
            f = _path(str(p))
            if f.is_file() and f.suffix.lower() in EXT3D:
                att[re.sub(r"[^\w.-]", "_", f.name)] = f
        r = await build(str(a["request"]), str(a.get("name") or ""), emit, attached=att)
    if not r.get("ok"):
        return f"Das 3D-Modell ließ sich nicht bauen: {r.get('error')}"
    s = r.get("stats") or {}
    size = " × ".join(str(x) for x in s.get("size") or []) or "?"
    try:
        from . import viewer
        await viewer.show({"path": str(Path(r["path"]) / "modell.glb"), "title": r["title"], "note": f"{size} mm – zum Drehen"}, ctx)
    except Exception:
        swallowed()
    out = (f"✅ 3D-Modell „{r['title']}“ {'geändert' if r['changed'] else 'fertig'} (Name: {r['name']}). Maße (B×H×T): {size} mm, "
           f"{s.get('triangles', '?')} Dreiecke.\nDateien in {r['path']}: modell.glb (ansehen/AR), modell.stl (3D-Druck), modell.obj, vorschau.png")
    if r.get("remaining"):
        out += "\n⚠️ Noch nicht ganz perfekt: " + r["remaining"][:300]
    return out


@tool("model3d_list", "plugins", "Zeigt alle 3D-Modelle aus der 3D-Werkstatt (Name, Maße, Dateien).", {})
async def t_model3d_list(a, ctx):
    ms = all_models()
    if not ms:
        return "Noch keine 3D-Modelle. Erstellen mit model3d_create."
    return "\n".join(f"- {m['name']}: „{m['title']}“ – {' × '.join(map(str, m['size'] or []))} mm, {', '.join(m['files'])}" for m in ms)


@tool("model3d_convert", "plugins",
      "Wandelt eine 3D-Datei um (GLB, GLTF, OBJ, STL, PLY, FBX, 3MF, DAE → glb, stl oder obj), z. B. für den 3D-Drucker. Ergebnis im Arbeitsordner.",
      {"path": S("3D-Datei"), "format": S("glb, stl oder obj")}, ["path", "format"])
async def t_model3d_convert(a, ctx):
    from .tools import _path
    p = _path(str(a["path"]))
    fmt = str(a.get("format") or "").lower().strip(".")
    if not p.is_file() or p.suffix.lower() not in EXT3D:
        return "Bitte eine vorhandene 3D-Datei angeben (" + ", ".join(EXT3D) + ")."
    if fmt not in ("glb", "stl", "obj"):
        return "Ziel-Format: glb, stl oder obj."
    out = Path(settings.get("tools.workdir")) / f"{p.stem}.{fmt}"
    if out.resolve() == p.resolve():
        out = out.with_name(f"{p.stem}-neu.{fmt}")
    try:
        return "✅ Umgewandelt: " + await convert(p, fmt, out)
    except Exception as e:
        return f"Umwandeln ging nicht: {e}"


@tool("model3d_rollback", "plugins", "Setzt ein 3D-Modell auf die vorige Version zurück.", {"name": S("Name des Modells")}, ["name"])
async def t_model3d_rollback(a, ctx):
    if not (mdir(str(a["name"])) / "modell.json").exists():
        return "Dieses 3D-Modell gibt es nicht (model3d_list)."
    return rollback(mdir(str(a["name"])).name)
