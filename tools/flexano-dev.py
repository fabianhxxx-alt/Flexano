#!/usr/bin/env python3
"""flexano-dev – Flexano-Erweiterungen mit JEDEM Werkzeug entwickeln (nur Python, keine Zusatzpakete).

Läuft überall: auf diesem PC, auf einem anderen Rechner, in Online-Entwicklungsumgebungen.
Herunterladen von einem anderen Rechner:   curl -O http://<flexano-pc>:8765/flexano-dev.py

  python3 flexano-dev.py einrichten URL SCHLÜSSEL   Verbindung speichern (Schlüssel: Dashboard → Werkstatt)
  python3 flexano-dev.py liste                      alle Erweiterungen
  python3 flexano-dev.py holen NAME [ORDNER]        Erweiterung herunterladen, um sie lokal zu bearbeiten
  python3 flexano-dev.py hochladen ORDNER [NAME]    Ordner zu Flexano schicken (lädt neu, zeigt Fehler)
  python3 flexano-dev.py beobachten ORDNER [NAME]   bei jedem Speichern automatisch hochladen + testen
  python3 flexano-dev.py an NAME | aus NAME         ein-/ausschalten
  python3 flexano-dev.py testen NAME WERKZEUG '{"x": 1}'
  python3 flexano-dev.py route NAME ROUTE '{"x": 1}'
  python3 flexano-dev.py bauen werkzeug|erweiterung|skill "Beschreibung" [ORDNER]   Flexano' KI baut es für dich
  python3 flexano-dev.py fragen "Text"              Flexano etwas fragen
  python3 flexano-dev.py logs [ANZAHL]
  python3 flexano-dev.py mcp                        MCP-Server für KI-Coding-Tools (Claude Code, Cursor, Windsurf, Cline, Zed …)

Verbindung auch über Umgebungsvariablen: FLEXANO_URL, FLEXANO_DEV_TOKEN
"""
import json
import os
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

CONF = Path.home() / ".config" / "flexano-dev.json"
FILES = ("extension.json", "main.py", "page.html", "README.md")


def conf():
    c = {}
    if CONF.exists():
        try:
            c = json.loads(CONF.read_text())
        except Exception:
            pass
    tok = os.environ.get("FLEXANO_DEV_TOKEN") or c.get("token", "")
    if not tok:  # auf demselben PC wie Flexano: Schlüssel direkt aus Flexano' Datei nehmen
        local = Path(__file__).resolve().parent / "data" / "secrets.json"
        try:
            tok = json.loads(local.read_text()).get("dev_token", "")
        except Exception:
            pass
    return (os.environ.get("FLEXANO_URL") or c.get("url") or "http://localhost:8765").rstrip("/"), tok


def call(method, path, body=None, timeout=600):
    url, tok = conf()
    req = urllib.request.Request(url + path, method=method, data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Content-Type": "application/json", "x-flexano-dev-token": tok})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode() or "null")
    except urllib.error.HTTPError as e:
        try:
            msg = json.loads(e.read().decode()).get("error") or e.reason
        except Exception:
            msg = e.reason
        raise SystemExit(f"Fehler {e.code}: {msg}")
    except urllib.error.URLError as e:
        raise SystemExit(f"Flexano nicht erreichbar unter {url} ({e.reason}). Läuft Flexano? Stimmt die Adresse?")


def read_folder(folder):
    d = Path(folder)
    return {f: (d / f).read_text("utf-8") for f in FILES if (d / f).exists()}


def show(r):
    if r.get("ok"):
        print("✔", "läuft" if r.get("enabled", True) else "gespeichert (aus)", "–", ", ".join(r.get("provides") or []) or "")
    else:
        print("✘", r.get("error"))
        if r.get("trace"):
            print(r["trace"])


def upload(folder, name=None, enable=False):
    files = read_folder(folder)
    if "main.py" not in files:
        raise SystemExit("Im Ordner fehlt main.py")
    if not name:
        try:
            name = json.loads(files.get("extension.json", "{}")).get("name")
        except Exception:
            name = None
        name = name or Path(folder).resolve().name
    return call("PUT", f"/api/dev/extensions/{name}", {"files": files, "enable": enable})


# ------------------------------------------------------------------ MCP-Server
MCP_TOOLS = [
    ("flexano_anleitung", "Die Anleitung, wie Flexano-Erweiterungen aufgebaut sind (zuerst lesen!).", {}, []),
    ("flexano_erweiterungen_liste", "Alle Erweiterungen in Flexano mit Status, Fehlern und was sie anbieten.", {}, []),
    ("flexano_erweiterung_lesen", "Liest die Dateien einer Erweiterung (extension.json, main.py, page.html).", {"name": {"type": "string"}}, ["name"]),
    ("flexano_erweiterung_speichern", "Speichert Dateien einer Erweiterung in Flexano, lädt sie neu und meldet Fehler. files = {Dateiname: Inhalt}.",
     {"name": {"type": "string"}, "files": {"type": "object"}, "einschalten": {"type": "boolean"}}, ["name", "files"]),
    ("flexano_erweiterung_einschalten", "Schaltet eine Erweiterung an oder aus.", {"name": {"type": "string"}, "an": {"type": "boolean"}}, ["name"]),
    ("flexano_werkzeug_testen", "Ruft ein Werkzeug einer Erweiterung mit Testargumenten auf.",
     {"name": {"type": "string"}, "werkzeug": {"type": "string"}, "args": {"type": "object"}}, ["name", "werkzeug"]),
    ("flexano_route_testen", "Ruft eine Schnittstelle (ROUTES) einer Erweiterung auf.",
     {"name": {"type": "string"}, "route": {"type": "string"}, "body": {"type": "object"}}, ["name", "route"]),
    ("flexano_logs", "Die letzten Einträge aus Flexano' Protokoll (Fehler, Warnungen).", {"anzahl": {"type": "integer"}}, []),
    ("flexano_fragen", "Gibt Flexano (dem KI-Assistenten) eine Aufgabe und liefert die Antwort.", {"text": {"type": "string"}}, ["text"]),
]


def mcp_call(name, a):
    if name == "flexano_anleitung":
        return call("GET", "/api/dev/guide")["text"]
    if name == "flexano_erweiterungen_liste":
        return json.dumps(call("GET", "/api/dev/extensions"), ensure_ascii=False, indent=1)
    if name == "flexano_erweiterung_lesen":
        return json.dumps(call("GET", f"/api/dev/extensions/{a['name']}"), ensure_ascii=False, indent=1)
    if name == "flexano_erweiterung_speichern":
        return json.dumps(call("PUT", f"/api/dev/extensions/{a['name']}", {"files": a["files"], "enable": a.get("einschalten", False)}), ensure_ascii=False)
    if name == "flexano_erweiterung_einschalten":
        return json.dumps(call("POST", f"/api/dev/extensions/{a['name']}/enable", {"on": a.get("an", True)}), ensure_ascii=False)
    if name == "flexano_werkzeug_testen":
        return json.dumps(call("POST", f"/api/dev/extensions/{a['name']}/tool", {"tool": a["werkzeug"], "args": a.get("args") or {}}), ensure_ascii=False)
    if name == "flexano_route_testen":
        return json.dumps(call("POST", f"/api/dev/extensions/{a['name']}/route", {"route": a["route"], "body": a.get("body") or {}}), ensure_ascii=False)
    if name == "flexano_logs":
        return "\n".join(f"{l['zeit']} [{l['level']}] {l['text']}" for l in call("GET", f"/api/dev/logs?n={int(a.get('anzahl') or 40)}"))
    if name == "flexano_fragen":
        return call("POST", "/api/dev/ask", {"text": a["text"]})["answer"]
    raise ValueError("Unbekanntes Werkzeug")


def mcp():
    def send(msg):
        sys.stdout.write(json.dumps(msg) + "\n")
        sys.stdout.flush()
    for line in sys.stdin:
        try:
            req = json.loads(line)
        except Exception:
            continue
        mid, method = req.get("id"), req.get("method", "")
        if mid is None:
            continue  # Benachrichtigung
        try:
            if method == "initialize":
                res = {"protocolVersion": req.get("params", {}).get("protocolVersion", "2025-06-18"), "capabilities": {"tools": {}},
                       "serverInfo": {"name": "flexano", "version": "1.0"}}
            elif method == "tools/list":
                res = {"tools": [{"name": n, "description": d, "inputSchema": {"type": "object", "properties": p, "required": r}} for n, d, p, r in MCP_TOOLS]}
            elif method == "tools/call":
                p = req.get("params", {})
                try:
                    res = {"content": [{"type": "text", "text": mcp_call(p.get("name"), p.get("arguments") or {})}]}
                except SystemExit as e:
                    res = {"content": [{"type": "text", "text": str(e)}], "isError": True}
                except Exception as e:
                    res = {"content": [{"type": "text", "text": f"{type(e).__name__}: {e}"}], "isError": True}
            elif method == "ping":
                res = {}
            else:
                send({"jsonrpc": "2.0", "id": mid, "error": {"code": -32601, "message": "Unbekannt"}})
                continue
            send({"jsonrpc": "2.0", "id": mid, "result": res})
        except Exception as e:
            send({"jsonrpc": "2.0", "id": mid, "error": {"code": -32000, "message": str(e)}})


# ------------------------------------------------------------------ Befehle
def main():
    a = sys.argv[1:]
    if not a or a[0] in ("-h", "--help", "hilfe"):
        print(__doc__)
        return
    cmd = a[0]
    if cmd == "einrichten":
        CONF.parent.mkdir(parents=True, exist_ok=True)
        CONF.write_text(json.dumps({"url": a[1], "token": a[2] if len(a) > 2 else ""}))
        os.chmod(CONF, 0o600)
        print("Gespeichert. Test:", len(call("GET", "/api/dev/extensions")), "Erweiterungen gefunden.")
    elif cmd == "mcp":
        mcp()
    elif cmd == "liste":
        for x in call("GET", "/api/dev/extensions"):
            print(f"{x['icon']} {x['name']:22} {'an ' if x['enabled'] else 'aus'} {', '.join(x['provides'])} {('⚠ ' + x['error']) if x['error'] else ''}")
    elif cmd == "holen":
        name = a[1]
        folder = Path(a[2] if len(a) > 2 else name)
        folder.mkdir(parents=True, exist_ok=True)
        for f, content in call("GET", f"/api/dev/extensions/{name}").items():
            (folder / f).write_text(content, "utf-8")
            print("↓", folder / f)
    elif cmd == "hochladen":
        show(upload(a[1], a[2] if len(a) > 2 else None))
    elif cmd == "beobachten":
        folder, name = a[1], (a[2] if len(a) > 2 else None)
        print(f"Beobachte {folder} – speichern lädt automatisch zu Flexano hoch (Strg+C beendet)")
        last = None
        while True:
            stamp = max(((Path(folder) / f).stat().st_mtime for f in FILES if (Path(folder) / f).exists()), default=0)
            if stamp != last:
                if last is not None:
                    print(time.strftime("%H:%M:%S"), end=" ")
                    show(upload(folder, name, enable=True))
                last = stamp
            time.sleep(1)
    elif cmd in ("an", "aus"):
        show(call("POST", f"/api/dev/extensions/{a[1]}/enable", {"on": cmd == "an"}))
    elif cmd == "testen":
        r = call("POST", f"/api/dev/extensions/{a[1]}/tool", {"tool": a[2], "args": json.loads(a[3]) if len(a) > 3 else {}})
        print(r.get("result") if r.get("ok") else f"✘ {r.get('error')}\n{r.get('trace', '')}")
    elif cmd == "route":
        r = call("POST", f"/api/dev/extensions/{a[1]}/route", {"route": a[2], "body": json.loads(a[3]) if len(a) > 3 else {}})
        print(json.dumps(r.get("result"), ensure_ascii=False, indent=2) if r.get("ok") else f"✘ {r.get('error')}")
    elif cmd == "bauen":
        kinds = {"werkzeug": "tool", "erweiterung": "extension", "skill": "skill"}
        r = call("POST", "/api/dev/generate", {"kind": kinds.get(a[1], a[1]), "description": a[2]})
        folder = Path(a[3] if len(a) > 3 else "neu-von-flexano")
        folder.mkdir(parents=True, exist_ok=True)
        for f, content in (r.get("files") or {}).items():
            (folder / f).write_text(content, "utf-8")
            print("✎", folder / f)
        if r.get("warning"):
            print("⚠", r["warning"])
    elif cmd == "fragen":
        print(call("POST", "/api/dev/ask", {"text": " ".join(a[1:])})["answer"])
    elif cmd == "logs":
        for l in call("GET", f"/api/dev/logs?n={int(a[1]) if len(a) > 1 else 40}"):
            print(l["zeit"], f"[{l['level']}]", l["text"])
    else:
        print(__doc__)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
