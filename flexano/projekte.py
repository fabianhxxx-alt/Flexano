"""Projekt-Baukasten: Flexano baut eigene Webseiten, Web-Apps, Spiele und Programme – testet sie selbst im Browser,
behebt Fehler, zeigt eine Vorschau und sichert jede Version.

Sicherheit: Projekte laufen abgeschottet (CSP-Sandbox = eigener, „leerer“ Ursprung). Ihr JavaScript kann Flexano'
Schnittstelle also NICHT bedienen. Jedes Projekt hat einen geheimen Link (auch fürs Handy im WLAN) – ohne Link kein Zugriff.
Spielstände/Einstellungen (localStorage) speichert Flexano pro Projekt.
"""
from __future__ import annotations
from .fehler import swallowed

import asyncio
import hashlib
import hmac
import json
import re
import secrets
import shutil
import sys
import time
import zipfile
from pathlib import Path

from . import osapi, store
from .config import DATA, settings
from .tools import S, tool

VERSIONS = ".versionen"
MAX_FILES = 25
MAX_BYTES = 2_000_000
STORE_MAX = 1_000_000
TEXT_EXT = {".html", ".htm", ".css", ".js", ".mjs", ".json", ".svg", ".txt", ".md", ".py", ".toml", ".csv", ".xml", ".webmanifest"}


def root() -> Path:
    d = Path(settings.get("tools.workdir") or (Path.home() / "Flexano")).expanduser() / "Projekte"
    d.mkdir(parents=True, exist_ok=True)
    return d


def slug(text: str) -> str:
    t = text.lower()
    for a, b in (("ä", "ae"), ("ö", "oe"), ("ü", "ue"), ("ß", "ss")):
        t = t.replace(a, b)
    return re.sub(r"[^a-z0-9]+", "-", t).strip("-")[:40] or "projekt"


def pdir(name: str) -> Path:
    n = slug(name)
    return root() / n


def _key() -> bytes:
    f = DATA / "projekte.key"
    if not f.exists():
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(secrets.token_hex(32), "utf-8")
    return f.read_text("utf-8").strip().encode()


def token(name: str) -> str:
    return hmac.new(_key(), slug(name).encode(), hashlib.sha256).hexdigest()[:20]


def link(name: str, absolute: bool = False) -> str:
    rel = f"/projekte/{slug(name)}-{token(name)}/"
    if not absolute:
        return rel
    host = settings.get("server.host") or "127.0.0.1"
    port = int(settings.get("server.port") or 8765)
    if host in ("0.0.0.0", "::"):
        from .grundlagen import own_ip
        host = own_ip()
    return f"http://{host}:{port}{rel}"


def resolve(key: str) -> Path | None:
    """„name-token“ aus dem Link → Projektordner (nur mit richtigem Token)."""
    m = re.fullmatch(r"([a-z0-9-]{1,40})-([0-9a-f]{20})", key or "")
    if not m or not hmac.compare_digest(m.group(2), token(m.group(1))):
        return None
    d = root() / m.group(1)
    return d if d.is_dir() else None


def start_file(d: Path) -> str:
    """Startdatei: index.html – sonst die größte HTML-Datei (falls von Hand angelegt)."""
    if (d / "index.html").exists():
        return "index.html"
    htmls = sorted((f for f in d.glob("*.htm*") if f.is_file()), key=lambda f: f.stat().st_size, reverse=True)
    return htmls[0].name if htmls else ""


def guard_write(path: Path) -> str:
    """Neue Projekte nur über project_build (dann wird getestet, gesichert, abgeschottet). Vorhandene darf man bearbeiten."""
    try:
        rel = path.resolve().relative_to(root().resolve())
    except (ValueError, OSError):
        return ""
    if not rel.parts or len(rel.parts) < 2 and not path.suffix:
        return ""
    if (root() / rel.parts[0] / "projekt.json").exists():
        return ""
    return ("Neue Webseiten, Spiele und Programme bitte mit project_build bauen (testet im Browser, bessert nach, sichert Versionen) – "
            "nicht von Hand in den Projekte-Ordner schreiben.")


def meta(d: Path) -> dict:
    try:
        return json.loads((d / "projekt.json").read_text("utf-8"))
    except Exception:
        return {}


def files_of(d: Path) -> dict[str, str]:
    out = {}
    for f in sorted(d.rglob("*")):
        rel = f.relative_to(d).as_posix()
        if f.is_file() and not rel.startswith((VERSIONS, ".")) and rel not in ("projekt.json", "_speicher.json") \
                and f.suffix.lower() in TEXT_EXT and f.stat().st_size < 400_000:
            out[rel] = f.read_text("utf-8", "replace")
    return out


def all_projects() -> list[dict]:
    out = []
    for d in sorted(root().iterdir(), key=lambda p: p.stat().st_mtime, reverse=True):
        if d.is_dir() and (d / "projekt.json").exists():
            m = meta(d)
            out.append({"name": d.name, "title": m.get("title") or d.name, "kind": m.get("kind", "web"), "request": m.get("request", ""),
                        "updated": m.get("updated", 0), "versions": len(versions(d.name)), "link": link(d.name),
                        "path": str(d), "preview": (d / ".vorschau.png").exists(), "online": m.get("online") or {}})
    return out


# ------------------------------------------------------------------ Versionen
def versions(name: str) -> list[str]:
    v = pdir(name) / VERSIONS
    return sorted((x.name for x in v.iterdir() if x.is_dir()), reverse=True) if v.exists() else []


def backup(name: str):
    d = pdir(name)
    fs = files_of(d)
    if not fs:
        return
    vd = d / VERSIONS / time.strftime("%Y%m%d-%H%M%S")
    n = 1
    while vd.exists():
        vd = d / VERSIONS / (time.strftime("%Y%m%d-%H%M%S") + f"-{n}")
        n += 1
    for rel, txt in fs.items():
        (vd / rel).parent.mkdir(parents=True, exist_ok=True)
        (vd / rel).write_text(txt, "utf-8")
    for old in versions(name)[10:]:  # die letzten 10 Versionen behalten
        shutil.rmtree(d / VERSIONS / old, ignore_errors=True)


def _write(d: Path, files: dict[str, str]):
    for rel in list(files_of(d)):  # alte Projektdateien ersetzen (Versionen, Speicher, Vorschau bleiben)
        if rel not in files:
            (d / rel).unlink(missing_ok=True)
    for rel, txt in files.items():
        f = (d / rel).resolve()
        if d.resolve() not in f.parents:
            continue
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(txt, "utf-8")


def rollback(name: str) -> str:
    vs = versions(name)
    if not vs:
        return "Keine frühere Version vorhanden."
    d = pdir(name)
    src = d / VERSIONS / vs[0]
    fs = {f.relative_to(src).as_posix(): f.read_text("utf-8", "replace") for f in src.rglob("*") if f.is_file()}
    _write(d, fs)
    shutil.rmtree(src, ignore_errors=True)
    return f"Zurück auf die Version vom {vs[0][:4]}-{vs[0][4:6]}-{vs[0][6:8]} {vs[0][9:11]}:{vs[0][11:13]}."


# ------------------------------------------------------------------ Erzeugen
RULES_WEB = """Du baust eine fertige, schöne, funktionierende Webseite / Web-App / ein Browser-Spiel.
- Reines HTML/CSS/JavaScript ohne Build-Schritt. Einstieg: index.html. Weitere Dateien (style.css, game.js …) relativ verlinken.
- Bibliotheken nur, wenn sie wirklich helfen, per <script src> von https://cdn.jsdelivr.net oder https://cdnjs.cloudflare.com mit fester Version.
- Spiele: <canvas> oder DOM, Steuerung mit Tastatur UND Maus/Touch (Handy!), Start-/Neustart-Knopf, Punktestand, Spielende.
  Highscore/Einstellungen in localStorage (wird automatisch pro Projekt gespeichert).
- Bilder/Grafiken: als SVG/Canvas/CSS selbst zeichnen oder Emojis – keine Bilddateien erfinden.
- Modernes, ansprechendes Design, passt sich an Handy und PC an, Texte auf Deutsch (außer anders gewünscht).
- Keine Dateien/Adressen von Flexano aufrufen, keine Tracker, keine Formulare an fremde Server.
- Keine Platzhalter („hier kommt …“): alles muss echt funktionieren."""

RULES_PY = """Du baust ein fertiges, funktionierendes Python-Programm.
- Einstieg: main.py (mit if __name__ == "__main__":). Python 3.10+.
- Fenster-Programme mit tkinter (ist immer dabei), sonst Kommandozeile. Bevorzugt nur Standardbibliothek.
  Zusatzpakete nur, wenn nötig – dann in requirements.txt (eine Zeile pro Paket).
- Ordentliche Fehlermeldungen, Texte auf Deutsch (außer anders gewünscht). Keine Platzhalter: alles muss echt funktionieren.
- Liest/schreibt nur Dateien, die der Nutzer auswählt bzw. im eigenen Ordner."""

FORMAT = """Halte den Code kompakt (kein unnötiger Kommentar-Ballast). Gib JEDE Datei vollständig zurück (die Startdatei heißt index.html bzw. main.py, Verweise immer relativ ohne „/“ am Anfang), genau so:
### pfad/datei.ext
```sprache
…Inhalt…
```
Zuerst eine Zeile TITEL: <kurzer Name des Projekts>. Sonst keine Erklärungen."""


FILE_RE = re.compile(r"((?:\.{1,2}/)*[\w][\w./-]*\.(?:html?|css|js|mjs|json|svg|txt|md|py|toml|csv|xml|webmanifest))\b", re.I)
DEFAULT_NAME = {"html": "index.html", "css": "style.css", "javascript": "script.js", "js": "script.js", "python": "main.py",
                "py": "main.py", "json": "data.json", "svg": "bild.svg"}


def _safe(rel: str) -> str:
    rel = rel.strip().replace("\\", "/")
    if not rel or rel.startswith("/") or ":" in rel or ".." in rel.split("/"):
        return ""
    while rel.startswith("./"):
        rel = rel[2:]
    return "" if rel in ("projekt.json", "_speicher.json") or rel.startswith(".") else rel


def parse_files(text: str) -> tuple[str, dict[str, str]]:
    """Dateien aus der KI-Antwort holen – egal ob „### datei“, „**datei**“, „datei:“ oder ```html index.html."""
    text = text or ""
    title = (re.search(r"TITEL:\s*\**(.+?)\**\s*$", text, re.M) or [None, ""])[1].strip()[:60]
    files: dict[str, str] = {}
    for m in re.finditer(r"^[ \t]*```([^\n`]*)\n(.*?)\n[ \t]*```[ \t]*$", text, re.S | re.M):
        info, body = m.group(1).strip(), m.group(2)
        name = ""
        hit = FILE_RE.search(info)
        if hit:
            name = hit.group(1)
        else:
            before = [l for l in text[:m.start()].splitlines() if l.strip()][-2:]
            for line in reversed(before):
                hit = FILE_RE.search(line.replace("`", " ").replace("*", " "))
                if hit:
                    name = hit.group(1)
                    break
        if not name:
            lang = (info.split() or [""])[0].lower()
            name = DEFAULT_NAME.get(lang, "")
            if not name or name in files:
                continue
        rel = _safe(name)
        if rel and rel not in files:
            files[rel] = body
    return title, dict(list(files.items())[:MAX_FILES])


def tidy(files: dict[str, str], kind: str) -> dict[str, str]:
    """Typische KI-Fehler gerade biegen: Startdatei anders genannt, Pfade mit „/“ am Anfang (gehen im Projekt-Link nicht)."""
    files = dict(files)
    main = "main.py" if kind == "python" else "index.html"
    ext = ".py" if kind == "python" else (".html", ".htm")
    if main not in files:
        cands = [k for k in files if k.lower().endswith(ext)]
        if cands:
            old = max(cands, key=lambda k: len(files[k]))
            files[main] = files.pop(old)
            for k in files:
                files[k] = files[k].replace(f'"{old}"', f'"{main}"').replace(f"'{old}'", f"'{main}'")
    if kind != "python":
        for k in list(files):
            txt = files[k]
            for f in files:
                for q in ('"', "'", "("):
                    txt = txt.replace(f"{q}/{f}", f"{q}{f}")
            files[k] = txt
    return files


def guess_kind(request: str) -> str:
    r = request.lower()
    if any(k in r for k in ("python", "tkinter", "kommandozeile", "skript", "script", ".exe", "desktop-programm", "desktop-app",
                            "konsolen", "cli")):
        return "python"
    return "web"


def missing_refs(files: dict[str, str], kind: str) -> list[str]:
    """Dateien, auf die verwiesen wird, die aber fehlen (z. B. weil die KI-Antwort zu lang war und abgeschnitten wurde)."""
    main = "main.py" if kind == "python" else "index.html"
    out = [] if main in files else [main]
    if kind == "python":
        return out
    for name, txt in files.items():
        if not name.endswith((".html", ".htm", ".css", ".js", ".mjs")):
            continue
        refs = re.findall(r"""(?:src|href)\s*=\s*["']([^"'#?]+)["']""", txt) + re.findall(r"""import\s[^;]*?from\s*["'](\.{1,2}/[^"']+)["']""", txt)
        base = name.rsplit("/", 1)[0] + "/" if "/" in name else ""
        for r in refs:
            if re.match(r"^[a-z][\w+.-]*:|^//|^/", r, re.I):
                continue
            rel = _safe(base + r.lstrip("./") if not r.startswith("../") else r)
            if rel and rel not in files and rel not in out and "." in rel.rsplit("/", 1)[-1] \
                    and "." + rel.rsplit(".", 1)[-1].lower() in TEXT_EXT:
                out.append(rel)
    return out[:6]


async def generate(kind: str, request: str, current: dict | None, error: str) -> tuple[str, dict]:
    from .devkit import _ask
    sysmsg = (RULES_PY if kind == "python" else RULES_WEB) + "\n\n" + FORMAT
    user = f"AUFGABE: {request}"
    if current:
        user += "\n\nBISHERIGER STAND (ändere nur, was nötig ist, gib aber jede Datei vollständig zurück):\n" + \
                "\n\n".join(f"### {k}\n```\n{v}\n```" for k, v in current.items())
    if error:
        user += f"\n\nBEIM TESTEN GEFUNDEN – bitte beheben:\n{error[:3500]}"
    title, files = parse_files(await _ask(sysmsg, user))
    files = tidy(files, kind)
    # Zu lange Antworten werden abgeschnitten → fehlende Dateien einzeln nachholen
    for _ in range(2):
        need = missing_refs(files, kind)
        if not need:
            break
        for name in need:
            ctx = "\n\n".join(f"### {k}\n```\n{v[:12000]}\n```" for k, v in files.items())
            _t, one = parse_files(await _ask(sysmsg, f"{user}\n\nSCHON FERTIG:\n{ctx}\n\nGib jetzt NUR die fehlende Datei {name} "
                                                      f"vollständig zurück (### {name} + Codeblock), passend zu den fertigen Dateien."))
            body = one.get(name) or (next(iter(one.values())) if len(one) == 1 else "")
            if body:
                files[name] = body
        files = tidy(files, kind)
    return title, files


# ------------------------------------------------------------------ Testen
SHIM = """<script>/* Flexano: Speicher für abgeschottete Projekte */(function(){var D={};try{var x=new XMLHttpRequest();x.open('GET','_speicher',false);x.send();if(x.status==200)D=JSON.parse(x.responseText||'{}')||{}}catch(e){}
var T=null;function save(){clearTimeout(T);T=setTimeout(function(){try{fetch('_speicher',{method:'POST',body:JSON.stringify(D),keepalive:true})}catch(e){}},300)}
function mk(p){var o={getItem:function(k){k=p+k;return Object.prototype.hasOwnProperty.call(D,k)?D[k]:null},setItem:function(k,v){D[p+k]=String(v);save()},
removeItem:function(k){delete D[p+k];save()},clear:function(){Object.keys(D).forEach(function(k){if(k.indexOf(p)==0)delete D[k]});save()},
key:function(i){return Object.keys(D).filter(function(k){return k.indexOf(p)==0}).map(function(k){return k.slice(p.length)})[i]||null}};
Object.defineProperty(o,'length',{get:function(){return Object.keys(D).filter(function(k){return k.indexOf(p)==0}).length}});return o}
var ok=true;try{window.localStorage.getItem('x')}catch(e){ok=false}
if(!ok){try{Object.defineProperty(window,'localStorage',{value:mk('l:'),configurable:true});Object.defineProperty(window,'sessionStorage',{value:mk('s:'),configurable:true})}catch(e){}}})();</script>"""


def inject(html: str) -> str:
    m = re.search(r"<head[^>]*>", html, re.I)
    if m:
        return html[:m.end()] + SHIM + html[m.end():]
    return SHIM + html


async def test_web(d: Path) -> dict:
    """Projekt in einem unsichtbaren Browser öffnen, ausprobieren (Tasten, Klicks), Fehler sammeln, Vorschaubild machen."""
    import functools
    import threading
    from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
    rep = {"errors": [], "shot": "", "note": ""}
    if not start_file(d):
        rep["errors"].append("index.html fehlt")
        return rep
    try:
        from playwright.async_api import async_playwright
        from .browser import find_browser
    except Exception:
        rep["note"] = "Kein Browser zum Testen – nur Dateien geprüft."
        return rep

    class H(SimpleHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_POST(self):  # _speicher im Test einfach annehmen
            self.send_response(204)
            self.end_headers()
    srv = ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(H, directory=str(d)))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    port = srv.server_address[1]
    fp_port = int(settings.get("server.port") or 8765)
    try:
        async with async_playwright() as pw:
            kw = {"headless": True}
            exe = find_browser()
            if exe:
                kw["executable_path"] = exe
            try:
                b = await pw.chromium.launch(**kw)
            except Exception as e:
                rep["note"] = f"Browser-Test nicht möglich ({str(e)[:120]}) – nur Dateien geprüft."
                return rep
            try:
                page = await b.new_page(viewport={"width": 1100, "height": 750})

                async def guard(route):  # Flexano selbst ist für das Projekt tabu
                    u = route.request.url
                    if re.match(rf"https?://(127\.0\.0\.1|localhost|\[::1\]):{fp_port}\b", u):
                        await route.abort()
                    else:
                        await route.continue_()
                await page.route("**/*", guard)
                page.on("pageerror", lambda e: rep["errors"].append(f"JavaScript-Fehler: {e}"))
                page.on("console", lambda m: rep["errors"].append(f"Konsole: {m.text}") if m.type == "error" else None)
                page.on("response", lambda r: rep["errors"].append(f"Datei fehlt ({r.status}): {r.url.split(str(port), 1)[-1]}")
                        if r.status >= 400 and f":{port}/" in r.url and "favicon" not in r.url and "_speicher" not in r.url else None)
                await page.goto(f"http://127.0.0.1:{port}/{start_file(d)}", wait_until="load", timeout=30000)
                await page.wait_for_timeout(1500)
                # ausprobieren wie ein Mensch: klicken, Tasten
                try:
                    btn = page.locator("button:visible").first
                    if await btn.count():
                        await btn.click(timeout=2000)
                except Exception:
                    swallowed()
                await page.mouse.click(550, 375)
                for k in ("Space", "ArrowRight", "ArrowUp", "ArrowLeft", "Enter"):
                    await page.keyboard.press(k)
                    await page.wait_for_timeout(150)
                await page.wait_for_timeout(800)
                info = await page.evaluate("() => ({t: (document.body && document.body.innerText || '').trim().length, "
                                           "c: document.querySelectorAll('canvas').length, n: document.body ? document.body.querySelectorAll('*').length : 0})")
                if info["t"] < 3 and info["c"] == 0 and info["n"] < 3:
                    rep["errors"].append("Die Seite ist leer – nichts wird angezeigt.")
                shot = d / ".vorschau.png"
                await page.screenshot(path=str(shot))
                rep["shot"] = str(shot)
            finally:
                await b.close()
    except Exception as e:
        rep["note"] = f"Browser-Test abgebrochen: {str(e)[:150]}"
    finally:
        srv.shutdown()
    seen, uniq = set(), []
    for e in rep["errors"]:
        if e not in seen:
            seen.add(e)
            uniq.append(e[:300])
    rep["errors"] = uniq[:15]
    return rep


async def test_python(d: Path) -> dict:
    rep = {"errors": [], "shot": "", "note": ""}
    if not (d / "main.py").exists():
        rep["errors"].append("main.py fehlt")
        return rep
    for f in d.rglob("*.py"):
        if VERSIONS in f.parts:
            continue
        try:
            compile(f.read_text("utf-8"), str(f), "exec")
        except SyntaxError as e:
            rep["errors"].append(f"Syntaxfehler in {f.relative_to(d).as_posix()} Zeile {e.lineno}: {e.msg}")
    req = d / "requirements.txt"
    if req.exists():
        from .featurebau import PKG_RE
        bad = [l for l in req.read_text("utf-8").split() if l and not l.startswith("#") and not PKG_RE.match(l)]
        if bad:
            rep["errors"].append("Ungültige Einträge in requirements.txt: " + ", ".join(bad))
    rep["note"] = "Code geprüft (nicht gestartet – starten mit project_run)."
    return rep


async def vision_check(shot: str, request: str) -> str:
    """Ein Bild-Modell schaut aufs Vorschaubild: sieht das aus wie gewünscht? ('' = passt / nicht prüfbar)"""
    try:
        from . import features
        txt = await features.describe_images([features.image_from_file(shot)],
                                             f"Das ist ein Bildschirmfoto einer gerade gebauten App. Gewünscht war: „{request[:400]}“. "
                                             "Antworte NUR mit OK, wenn es ordentlich aussieht und zum Wunsch passt. Sonst nenne kurz die "
                                             "sichtbaren Probleme (z. B. leer, kaputtes Layout, Text überlappt, fehlt etwas Wichtiges).")
    except Exception:
        return ""
    t = (txt or "").strip()
    if not t or t.upper().startswith("OK") or t.startswith("("):
        return ""
    return t[:800]


# ------------------------------------------------------------------ Bauen (erzeugen → testen → nachbessern)
async def build(request: str, name: str = "", kind: str = "", emit=None, rounds: int = 3) -> dict:
    say = emit or (lambda ev: asyncio.sleep(0))
    existing = pdir(name) if name and pdir(name).exists() else None
    m = meta(existing) if existing else {}
    kind = kind if kind in ("web", "python") else (m.get("kind") or guess_kind(request))
    current = files_of(existing) if existing else None
    full_req = (m.get("request", "") + "\n\nÄNDERUNG: " + request) if existing else request
    files, title, error, rep, looked = {}, m.get("title", ""), "", {"errors": []}, False
    tmp = root() / f".bau-{secrets.token_hex(4)}"
    try:
        for r in range(1, rounds + 1):
            await say({"type": "status", "text": f"🛠 Projekt: Runde {r} – {'baue' if r == 1 else 'bessere nach'} …"})
            t, files = await generate(kind, request if not existing else f"{m.get('request', '')}\n\nÄNDERUNG JETZT: {request}",
                                      files or current, error)
            title = title or t
            if not files:
                error = "Es kam keine Datei zurück. Halte dich genau an das Format (### datei + Codeblock)."
                continue
            if sum(len(v) for v in files.values()) > MAX_BYTES:
                error = "Zu groß – bitte schlanker (unter 2 MB Text)."
                continue
            if tmp.exists():
                shutil.rmtree(tmp, ignore_errors=True)
            tmp.mkdir(parents=True)
            _write(tmp, files)
            await say({"type": "status", "text": f"🧪 Projekt: Teste im Browser (Runde {r}) …" if kind == "web" else "🧪 Projekt: Prüfe Code …"})
            rep = await (test_web(tmp) if kind == "web" else test_python(tmp))
            if not rep["errors"] and rep.get("shot") and r < rounds and not looked and settings.get("projekte.vision_check", True):
                looked = True  # das Aussehen nur einmal prüfen lassen
                look = await vision_check(rep["shot"], full_req)
                if look:
                    rep["errors"].append("Aussehen: " + look)
                    rep["vision"] = True
            if not rep["errors"]:
                break
            error = "\n".join(rep["errors"])
        if not files:
            return {"ok": False, "error": error or "Nichts gebaut."}
        n = (existing.name if existing else slug(name or title or request[:40]))
        d = root() / n
        if not existing and d.exists():  # Name schon vergeben → nummerieren
            i = 2
            while (root() / f"{n}-{i}").exists():
                i += 1
            n, d = f"{n}-{i}", root() / f"{n}-{i}"
        d.mkdir(parents=True, exist_ok=True)
        if existing:
            backup(n)
        _write(d, files)
        if (tmp / ".vorschau.png").exists():
            shutil.copy(tmp / ".vorschau.png", d / ".vorschau.png")
        now = time.time()
        (d / "projekt.json").write_text(json.dumps({"title": title or n, "kind": kind, "request": full_req[:4000],
                                                     "created": m.get("created", now), "updated": now}, ensure_ascii=False, indent=1), "utf-8")
        store.log(f"Projekt „{title or n}“ {'geändert' if existing else 'gebaut'} ({len(files)} Dateien)")
        return {"ok": True, "name": n, "title": title or n, "kind": kind, "files": sorted(files), "path": str(d),
                "problems": rep["errors"], "note": rep.get("note", ""), "link": link(n), "changed": bool(existing)}
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


# ------------------------------------------------------------------ Werkzeuge für die KI
@tool("project_build", "plugins",
      "Baut ein EIGENES PROJEKT für den Nutzer: Webseite, Web-App, Browser-Spiel, Rechner, Quiz, Präsentation, Dashboard … "
      "(kind=web) oder ein Python-Programm mit Fenster/Kommandozeile (kind=python). Schreibt den Code, testet ihn selbst im "
      "Browser (klickt, drückt Tasten, prüft Fehler und Aussehen), bessert nach und zeigt eine Vorschau. Zum ÄNDERN eines "
      "Projekts name aus project_list angeben. (Für neue Flexano-Funktionen dagegen: feature_build.)",
      {"request": S("Was gebaut/geändert werden soll – möglichst genau (Inhalt, Aussehen, Steuerung …)"),
       "name": S("Nur zum Ändern: Name des vorhandenen Projekts"), "kind": S("web (Standard) oder python")}, ["request"])
async def t_project_build(a, ctx):
    r = await build(str(a["request"]), str(a.get("name") or ""), str(a.get("kind") or ""), getattr(ctx, "emit", None))
    if not r.get("ok"):
        return f"Das Projekt ließ sich nicht bauen: {r.get('error')}"
    lines = [f"✅ Projekt „{r['title']}“ {'geändert' if r['changed'] else 'gebaut'} (Name: {r['name']}, {len(r['files'])} Dateien: "
             f"{', '.join(r['files'][:8])}). Ordner: {r['path']}"]
    if r["kind"] == "web":
        lines.append(f"Vorschau/Link: {r['link']}" + (f" · im WLAN/Handy: {link(r['name'], True)}" if (settings.get("server.host") or "") in ("0.0.0.0", "::") else ""))
        try:
            from . import viewer
            await viewer.show({"url": r["link"], "title": r["title"], "note": "Dein Projekt – läuft abgeschottet"}, ctx)
        except Exception:
            swallowed()
    else:
        lines.append("Starten: project_run (fragt vorher). Als .exe: project_export format=exe.")
    if r["problems"]:
        lines.append("⚠️ Noch offen nach 3 Runden: " + " | ".join(r["problems"][:5]))
    if r["note"]:
        lines.append(r["note"])
    return "\n".join(lines)


@tool("project_list", "plugins", "Zeigt alle eigenen Projekte (Webseiten, Spiele, Programme) mit Name, Art und Link.", {})
async def t_project_list(a, ctx):
    ps = all_projects()
    if not ps:
        return "Noch keine Projekte. Bauen mit project_build."
    return "\n".join(f"- {p['name']}: „{p['title']}“ ({'Programm' if p['kind'] == 'python' else 'Web'}, {p['versions']} frühere Versionen)"
                     f" – {p['link'] if p['kind'] == 'web' else p['path']}" for p in ps)


def _run_approval(a):
    d = pdir(str(a.get("name") or ""))
    if meta(d).get("kind") == "python":
        return f"Selbst gebautes Programm „{d.name}“ auf deinem PC starten?\n{d / 'main.py'}"
    return None


@tool("project_run", "plugins", "Öffnet ein Projekt: Web-Projekte im Browser des Nutzers, Python-Programme werden gestartet (mit Rückfrage).",
      {"name": S("Projektname")}, ["name"], _run_approval)
async def t_project_run(a, ctx):
    d = pdir(str(a["name"]))
    if not (d / "projekt.json").exists():
        return f"Projekt „{a['name']}“ gibt es nicht (project_list)."
    if meta(d).get("kind") != "python":
        import webbrowser
        url = link(d.name, True)
        webbrowser.open(url)
        return f"Im Browser geöffnet: {url}"
    req = d / "requirements.txt"
    if req.exists():
        from .featurebau import install_packages, missing_packages
        need = missing_packages([l for l in req.read_text("utf-8").split() if l and not l.startswith("#")])
        if need:
            if not (getattr(ctx, "approve", None) and await ctx.approve("pakete", "Das Programm braucht diese Python-Pakete:\n" +
                                                                       "\n".join(f"• {p}" for p in need) + "\nInstallieren (in Flexano' eigene Umgebung)?",
                                                                       {"packages": need})):
                return "Ohne die Pakete startet das Programm nicht – der Nutzer hat sie nicht erlaubt."
            ok, out = await install_packages(need)
            if not ok:
                return f"Pakete ließen sich nicht installieren: {out[-300:]}"
    py = sys.executable
    if osapi.IS_WIN and Path(py).with_name("pythonw.exe").exists():
        py = str(Path(py).with_name("pythonw.exe"))  # ohne schwarzes Fenster bei Fenster-Programmen
    logf = d / ".ausgabe.log"
    with open(logf, "wb") as lf:
        proc = await asyncio.create_subprocess_exec(py, "main.py", cwd=str(d), stdout=lf, stderr=asyncio.subprocess.STDOUT,
                                                    stdin=asyncio.subprocess.DEVNULL, **osapi.detach())
    try:
        await asyncio.wait_for(proc.wait(), 8)
        txt = logf.read_text("utf-8", "replace")[-3000:]
        return (f"Programm beendet (Code {proc.returncode}). Ausgabe:\n{txt}" if proc.returncode == 0
                else f"Das Programm ist mit einem Fehler beendet (Code {proc.returncode}):\n{txt}\n→ mit project_build (name={d.name}) beheben lassen.")
    except asyncio.TimeoutError:
        return f"Läuft (Fenster/Programm „{d.name}“ ist offen)."


@tool("project_export", "plugins",
      "Packt ein Projekt zum Weitergeben: format=zip (alle Dateien) oder format=exe (Python-Programm als Windows-.exe, lädt dafür "
      "einmalig „PyInstaller“ nach Rückfrage). Ergebnis liegt im Arbeitsordner.",
      {"name": S("Projektname"), "format": S("zip (Standard) oder exe")}, ["name"])
async def t_project_export(a, ctx):
    d = pdir(str(a["name"]))
    if not (d / "projekt.json").exists():
        return f"Projekt „{a['name']}“ gibt es nicht (project_list)."
    out_dir = Path(settings.get("tools.workdir") or Path.home())
    fmt = str(a.get("format") or "zip").lower()
    if fmt == "exe":
        if meta(d).get("kind") != "python":
            return "Als .exe geht nur ein Python-Programm. Web-Projekte: format=zip oder einfach den Link teilen."
        from .featurebau import install_packages, missing_packages
        if missing_packages(["pyinstaller"]):
            if not (getattr(ctx, "approve", None) and await ctx.approve("pakete", "Für die .exe braucht Flexano einmalig das Paket "
                                                                       "„PyInstaller“ (ca. 10 MB, offizielles PyPI). Installieren?", {"packages": ["pyinstaller"]})):
                return "Ohne PyInstaller keine .exe – der Nutzer hat es nicht erlaubt."
            ok, msg = await install_packages(["pyinstaller"])
            if not ok:
                return f"PyInstaller ließ sich nicht installieren: {msg[-300:]}"
        work = DATA / "tmp" / f"exe-{d.name}"
        shutil.rmtree(work, ignore_errors=True)
        gui = "tkinter" in (d / "main.py").read_text("utf-8", "replace")
        proc = await asyncio.create_subprocess_exec(sys.executable, "-m", "PyInstaller", "--onefile", "--noconfirm",
                                                    *(["--windowed"] if gui else []), "--name", d.name, "--distpath", str(out_dir),
                                                    "--workpath", str(work), "--specpath", str(work), "main.py", cwd=str(d),
                                                    stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT, **osapi.hidden())
        try:
            log, _ = await asyncio.wait_for(proc.communicate(), 900)
        except asyncio.TimeoutError:
            proc.kill()
            return "Das Packen dauerte über 15 Minuten – abgebrochen."
        shutil.rmtree(work, ignore_errors=True)
        exe = out_dir / (d.name + (".exe" if osapi.IS_WIN else ""))
        return f"✅ Fertig: {exe}" if exe.exists() else "Packen ging nicht:\n" + log.decode("utf-8", "replace")[-1200:]
    z = out_dir / f"{d.name}.zip"
    with zipfile.ZipFile(z, "w", zipfile.ZIP_DEFLATED) as zf:
        for rel in files_of(d):
            zf.write(d / rel, f"{d.name}/{rel}")
    return f"✅ Gepackt: {z}"


@tool("project_rollback", "plugins", "Setzt ein Projekt auf die vorige Version zurück (jede Änderung wird gesichert, die letzten 10).",
      {"name": S("Projektname")}, ["name"])
async def t_project_rollback(a, ctx):
    d = pdir(str(a["name"]))
    if not (d / "projekt.json").exists():
        return f"Projekt „{a['name']}“ gibt es nicht."
    return rollback(d.name)



# ------------------------------------------------------------------ Veröffentlichen (GitHub Pages / Netlify)
HTTP_TRANSPORT = None  # nur für Tests


def _token(kind: str) -> str:
    from . import vault
    from .mcp import secret_key
    if kind == "github":
        return vault._value("GitHub") or settings.secret(secret_key("github", "token")) or ""
    return vault._value("Netlify") or settings.secret("netlify_token") or ""


def _client(headers: dict):
    import httpx
    kw = {"transport": HTTP_TRANSPORT} if HTTP_TRANSPORT else {}
    return httpx.AsyncClient(timeout=60, headers={"User-Agent": "Flexano", **headers}, **kw)


def _set_meta(d: Path, **kw):
    m = meta(d)
    m.setdefault("online", {}).update(kw)
    (d / "projekt.json").write_text(json.dumps(m, ensure_ascii=False, indent=1), "utf-8")


async def publish_github(name: str, token: str) -> str:
    import base64
    d = pdir(name)
    files = files_of(d)
    if not files:
        raise RuntimeError("Das Projekt hat keine Dateien.")
    repo = f"flexano-{d.name}"[:90]
    async with _client({"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json",
                        "X-GitHub-Api-Version": "2022-11-28"}) as c:
        r = await c.get("https://api.github.com/user")
        if r.status_code == 401:
            raise RuntimeError("Der GitHub-Token ist ungültig oder abgelaufen.")
        r.raise_for_status()
        owner = r.json()["login"]
        r = await c.get(f"https://api.github.com/repos/{owner}/{repo}")
        if r.status_code == 404:
            r = await c.post("https://api.github.com/user/repos", json={"name": repo, "auto_init": True, "private": False,
                                                                         "description": (meta(d).get("title") or d.name) + " – gebaut mit Flexano"})
            if r.status_code >= 400:
                raise RuntimeError(f"Repository ließ sich nicht anlegen ({r.status_code}): {r.text[:200]} – braucht der Token das Recht „Administration“ + „Contents“?")
        branch = "main"
        for rel, txt in files.items():
            url = f"https://api.github.com/repos/{owner}/{repo}/contents/{rel}"
            old = await c.get(url, params={"ref": branch})
            body = {"message": f"Flexano: {rel}", "content": base64.b64encode(txt.encode("utf-8")).decode(), "branch": branch}
            if old.status_code == 200:
                if base64.b64decode(old.json().get("content", "")).decode("utf-8", "replace") == txt:
                    continue
                body["sha"] = old.json()["sha"]
            r = await c.put(url, json=body)
            if r.status_code >= 400:
                raise RuntimeError(f"{rel} ließ sich nicht hochladen ({r.status_code}): {r.text[:200]}")
        r = await c.get(f"https://api.github.com/repos/{owner}/{repo}/pages")
        if r.status_code == 404:
            r = await c.post(f"https://api.github.com/repos/{owner}/{repo}/pages", json={"source": {"branch": branch, "path": "/"}})
            if r.status_code >= 400 and r.status_code != 409:
                raise RuntimeError(f"GitHub Pages ließ sich nicht einschalten ({r.status_code}): {r.text[:200]}")
    url = f"https://{owner.lower()}.github.io/{repo}/"
    _set_meta(d, github=url)
    store.log(f"Projekt „{d.name}“ auf GitHub Pages veröffentlicht: {url}")
    return url


async def publish_netlify(name: str, token: str) -> str:
    import io
    d = pdir(name)
    files = files_of(d)
    if not files:
        raise RuntimeError("Das Projekt hat keine Dateien.")
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for rel, txt in files.items():
            zf.writestr(rel, txt)
    site = (meta(d).get("online") or {}).get("netlify_site", "")
    async with _client({"Authorization": f"Bearer {token}", "Content-Type": "application/zip"}) as c:
        if site:
            r = await c.post(f"https://api.netlify.com/api/v1/sites/{site}/deploys", content=buf.getvalue())
            if r.status_code == 404:
                site = ""
        if not site:
            r = await c.post("https://api.netlify.com/api/v1/sites", content=buf.getvalue())
        if r.status_code == 401:
            raise RuntimeError("Der Netlify-Token ist ungültig.")
        if r.status_code >= 400:
            raise RuntimeError(f"Netlify meldet {r.status_code}: {r.text[:200]}")
        j = r.json()
    site = j.get("site_id") or j.get("id") or site
    url = j.get("ssl_url") or j.get("url") or ""
    if not url and site:
        url = f"https://{j.get('name') or site}.netlify.app/"
    _set_meta(d, netlify=url, netlify_site=site)
    store.log(f"Projekt „{d.name}“ auf Netlify veröffentlicht: {url}")
    return url


def _publish_approval(a):
    d = pdir(str(a.get("name") or ""))
    ziel = "Netlify" if str(a.get("where") or "").lower().startswith("netlify") else "GitHub Pages"
    return (f"Projekt „{meta(d).get('title') or d.name}“ ÖFFENTLICH ins Internet stellen ({ziel})?\n"
            f"Jeder mit dem Link kann es sehen. Dateien: {', '.join(list(files_of(d))[:8])}")


@tool("project_publish", "plugins",
      "Stellt ein Web-Projekt ÖFFENTLICH ins Internet: where=github (GitHub Pages, kostenlos) oder netlify. Fragt den Nutzer immer "
      "vorher. Braucht einen Schlüssel im Tresor („GitHub“ bzw. „Netlify“) – fehlt er, mit secret_request darum bitten "
      "(GitHub: Fine-grained Token mit Rechten Administration + Contents + Pages; Netlify: User settings → Applications → Personal access token). "
      "Nochmal aufrufen = Aktualisieren.",
      {"name": S("Projektname"), "where": S("github (Standard) oder netlify")}, ["name"], _publish_approval)
async def t_project_publish(a, ctx):
    d = pdir(str(a["name"]))
    if not (d / "projekt.json").exists():
        return f"Projekt „{a['name']}“ gibt es nicht (project_list)."
    if meta(d).get("kind") == "python":
        return "Ein Python-Programm läuft nicht als Webseite. Zum Weitergeben: project_export (zip oder exe)."
    where = "netlify" if str(a.get("where") or "").lower().startswith("netlify") else "github"
    token = _token(where)
    if not token:
        return (f"Es fehlt der Schlüssel „{'Netlify' if where == 'netlify' else 'GitHub'}“ im Tresor. Bitte den Nutzer mit secret_request darum "
                + ("(Netlify → User settings → Applications → Personal access tokens → New access token)."
                   if where == "netlify" else
                   "(github.com → Settings → Developer settings → Fine-grained tokens → Generate: Repository access „All repositories“, "
                   "Rechte Administration, Contents und Pages auf „Read and write“)."))
    try:
        url = await (publish_netlify if where == "netlify" else publish_github)(d.name, token)
    except Exception as e:
        return f"Veröffentlichen ging nicht: {e}"
    note = ("\nGitHub Pages braucht beim ersten Mal 1–2 Minuten. Ist dein GitHub-Konto gesperrt oder versteckt, bleibt die Seite unsichtbar – "
            "dann lieber where=netlify." if where == "github" else "")
    return f"🌍 Online: {url}{note}"


from .tools import TOOLS as _TOOLS  # noqa: E402
_TOOLS["project_publish"].force_ask = True  # öffentlich → immer fragen, auch bei „Voll“
