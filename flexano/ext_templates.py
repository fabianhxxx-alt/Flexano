"""Vorlagen und mitgelieferte Beispiel-Erweiterungen."""
import json

PAGE_STYLE = """<style>
:root{--bg:#0b0d12;--panel:#141822;--line:#252b3a;--text:#e8eaf0;--muted:#8a92a8;--accent:#7c9cff}
@media (prefers-color-scheme: light){:root{--bg:#f4f5f9;--panel:#fff;--line:#e1e5ee;--text:#171a23;--muted:#5f6679;--accent:#4f6ef7}}
body{margin:0;padding:20px;background:var(--bg);color:var(--text);font:14px/1.5 system-ui,sans-serif}
.card{background:var(--panel);border:1px solid var(--line);border-radius:14px;padding:16px;margin-bottom:12px}
button{background:var(--accent);color:#fff;border:0;border-radius:9px;padding:8px 14px;cursor:pointer}
.muted{color:var(--muted)}
</style>"""


def M(**kw):
    return json.dumps(kw, ensure_ascii=False, indent=2)


TEMPLATES = {
    "leer": {
        "extension.json": M(name="{{name}}", title="{{name}}", description="Was diese Erweiterung macht", icon="🧩", version="1.0.0", settings={}),
        "main.py": '"""Meine Erweiterung – siehe ANLEITUNG.md im Erweiterungs-Ordner."""\n\nTOOLS = []\n',
    },
    "werkzeug": {
        "extension.json": M(name="{{name}}", title="{{name}}", description="Bringt ein neues Werkzeug mit", icon="🔧", version="1.0.0", settings={}),
        "main.py": '''"""Ein Werkzeug, das Flexano benutzen kann."""
import random


def wuerfeln(args):
    seiten = int(args.get("seiten") or 6)
    return f"Gewürfelt: {random.randint(1, seiten)} (W{seiten})"


TOOLS = [{
    "name": "wuerfeln",
    "description": "Würfelt eine Zufallszahl. seiten = Anzahl Seiten (Standard 6).",
    "parameters": {"seiten": {"type": "integer", "description": "Anzahl Seiten"}},
    "run": wuerfeln,
}]
''',
    },
    "hook": {
        "extension.json": M(name="{{name}}", title="{{name}}", description="Verändert Nachrichten und Antworten", icon="🪝", version="1.0.0",
                            settings={"signatur": {"label": "Signatur unter jeder Antwort", "type": "text", "default": "", "help": "leer = keine"}}),
        "main.py": '''"""Hooks: greifen vor bzw. nach jeder Antwort ein."""


def on_message(text, info):
    # z. B. Abkürzungen ausschreiben, bevor Flexano die Nachricht bearbeitet
    return text.replace("bzgl.", "bezüglich")


def after_answer(answer, info):
    sig = FLEXANO.setting("signatur")
    return f"{answer}\\n\\n— {sig}" if sig else answer
''',
    },
    "seite": {
        "extension.json": M(name="{{name}}", title="{{name}}", description="Eigene Dashboard-Seite mit Daten aus Python", icon="📄", version="1.0.0", settings={}),
        "main.py": '''"""Eigene Dashboard-Seite: page.html holt Daten über ROUTES."""
import time

ZAEHLER = {"klicks": 0}


def info(body):
    return {"zeit": time.strftime("%H:%M:%S"), "klicks": ZAEHLER["klicks"]}


def klick(body):
    ZAEHLER["klicks"] += 1
    return info(body)


ROUTES = {"info": info, "klick": klick}
''',
        "page.html": "<!doctype html><html><head><meta charset='utf-8'>" + PAGE_STYLE + """</head><body>
<div class="card"><h2>Meine Seite</h2><p class="muted">Diese Seite gehört zur Erweiterung „{{name}}“.</p>
<p>Uhrzeit: <b id="z">…</b> · Klicks: <b id="k">0</b></p><button onclick="call('klick')">Klick mich</button></div>
<script>
async function call(r){const x=await fetch('/api/ext/{{name}}/'+r,{method:'POST',headers:{'Content-Type':'application/json'},body:'{}'});const d=await x.json();z.textContent=d.zeit;k.textContent=d.klicks}
call('info');setInterval(()=>call('info'),1000);
</script></body></html>""",
    },
    "kanal": {
        "extension.json": M(name="{{name}}", title="{{name}}", description="Eigener Chat-Kanal (Beispiel: liest Nachrichten aus einer Datei)", icon="📡",
                            version="1.0.0", settings={"intervall": {"label": "Prüfen alle … Sekunden", "type": "number", "default": 5}}),
        "main.py": '''"""Eigener Chat-Kanal: Schreib eine Zeile in daten/eingang.txt – Flexano' Antwort landet in daten/ausgang.txt.
So kann man jede beliebige Quelle anbinden (eigene App, Gerät, Webseite …)."""
import asyncio


async def run(flexano):
    eingang = flexano.data_dir / "eingang.txt"
    ausgang = flexano.data_dir / "ausgang.txt"
    eingang.touch()
    while True:
        text = eingang.read_text("utf-8").strip()
        if text:
            eingang.write_text("", "utf-8")

            async def antwort(msg):
                with ausgang.open("a", encoding="utf-8") as f:
                    f.write(f"Du: {text}\\nFlexano: {msg}\\n\\n")
            await flexano.chat_message("datei", "ich", "Ich", text, antwort)
        await asyncio.sleep(float(flexano.setting("intervall") or 5))
''',
    },
}

EXAMPLES = {
    "systemmonitor": {
        "extension.json": M(name="systemmonitor", title="Systemmonitor", icon="📈", version="1.0.0", author="Flexano",
                            description="Live-Anzeige von CPU, Arbeitsspeicher und Festplatte im Dashboard – und ein Werkzeug, mit dem Flexano den PC-Zustand abfragt."),
        "main.py": '''"""Systemmonitor: Dashboard-Seite + Werkzeug. Liest Werte direkt aus Linux (/proc), ohne Zusatzprogramme."""
import os
import shutil
import time

_last = {"cpu": None}


def _cpu():
    with open("/proc/stat") as f:
        v = list(map(int, f.readline().split()[1:]))
    idle, total = v[3] + v[4], sum(v)
    prev = _last["cpu"]
    _last["cpu"] = (idle, total)
    if not prev or total == prev[1]:
        return 0.0
    return round(100 * (1 - (idle - prev[0]) / (total - prev[1])), 1)


def _mem():
    info = {}
    with open("/proc/meminfo") as f:
        for line in f:
            k, v = line.split(":")
            info[k] = int(v.split()[0])
    total, avail = info["MemTotal"] / 1048576, info["MemAvailable"] / 1048576
    return round(total, 1), round(total - avail, 1)


def werte(body=None):
    total, used = _mem()
    du = shutil.disk_usage("/")
    load = os.getloadavg()
    return {"cpu": _cpu(), "ram_total": total, "ram_used": used, "disk_total": round(du.total / 1e9), "disk_free": round(du.free / 1e9),
            "load": [round(x, 2) for x in load], "uptime_h": round(float(open("/proc/uptime").read().split()[0]) / 3600, 1), "zeit": time.strftime("%H:%M:%S")}


def systemstatus(args):
    w = werte()
    time.sleep(0.3)
    w["cpu"] = _cpu()
    return (f"CPU {w['cpu']} % · RAM {w['ram_used']}/{w['ram_total']} GB · Festplatte {w['disk_free']} GB frei von {w['disk_total']} GB · "
            f"Last {w['load']} · läuft seit {w['uptime_h']} Std.")


TOOLS = [{"name": "systemstatus", "description": "Aktuelle Auslastung des PCs: CPU, Arbeitsspeicher, Festplatte, Laufzeit.", "parameters": {}, "run": systemstatus}]
ROUTES = {"werte": werte}
''',
        "page.html": "<!doctype html><html><head><meta charset='utf-8'>" + PAGE_STYLE + """<style>
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(200px,1fr));gap:12px}.v{font-size:30px;font-weight:700}
.bar{height:8px;background:var(--line);border-radius:9px;overflow:hidden;margin-top:8px}.bar i{display:block;height:100%;background:var(--accent);transition:width .5s}
canvas{width:100%;height:120px}</style></head><body>
<div class="grid">
<div class="card"><div class="muted">CPU</div><div class="v" id="cpu">–</div><div class="bar"><i id="cpub"></i></div></div>
<div class="card"><div class="muted">Arbeitsspeicher</div><div class="v" id="ram">–</div><div class="bar"><i id="ramb"></i></div></div>
<div class="card"><div class="muted">Festplatte frei</div><div class="v" id="disk">–</div><div class="bar"><i id="diskb"></i></div></div>
<div class="card"><div class="muted">Läuft seit</div><div class="v" id="up">–</div><div class="muted" id="load"></div></div>
</div>
<div class="card"><div class="muted">CPU-Verlauf (letzte 2 Minuten)</div><canvas id="c" width="800" height="120"></canvas></div>
<script>
const hist=[];
async function tick(){const r=await fetch('/api/ext/systemmonitor/werte',{method:'POST',headers:{'Content-Type':'application/json'},body:'{}'});const w=await r.json();
cpu.textContent=w.cpu+' %';cpub.style.width=w.cpu+'%';ram.textContent=w.ram_used+' / '+w.ram_total+' GB';ramb.style.width=(100*w.ram_used/w.ram_total)+'%';
disk.textContent=w.disk_free+' GB';diskb.style.width=(100*w.disk_free/w.disk_total)+'%';up.textContent=w.uptime_h+' Std.';load.textContent='Last: '+w.load.join(' · ');
hist.push(w.cpu);if(hist.length>60)hist.shift();const x=c.getContext('2d');x.clearRect(0,0,800,120);x.strokeStyle=getComputedStyle(document.body).getPropertyValue('--accent')||'#7c9cff';
x.lineWidth=2;x.beginPath();hist.forEach((v,i)=>{const px=i*(800/59),py=118-v*1.16;i?x.lineTo(px,py):x.moveTo(px,py)});x.stroke();}
tick();setInterval(tick,2000);
</script></body></html>""",
    },
    "rss-waechter": {
        "extension.json": M(name="rss-waechter", title="RSS-Wächter", icon="📰", version="1.0.0", author="Flexano",
                            description="Beobachtet Nachrichten-Feeds (RSS) im Hintergrund und meldet neue Artikel aufs Handy. Flexano kann Feeds auch auf Zuruf lesen.",
                            settings={"feeds": {"label": "Feeds (eine Adresse pro Zeile)", "type": "textarea",
                                                "default": "https://www.tagesschau.de/xml/rss2\\nhttps://www.heise.de/rss/heise-atom.xml", "help": ""},
                                      "intervall": {"label": "Prüfen alle … Minuten", "type": "number", "default": 30},
                                      "stichwoerter": {"label": "Nur melden bei diesen Stichwörtern (Komma, leer = alles)", "type": "text", "default": "KI, Nvidia"},
                                      "melden": {"label": "Neue Artikel aufs Handy schicken", "type": "bool", "default": False}}),
        "main.py": '''"""RSS-Wächter: Hintergrund-Aufgabe + Werkzeug + Einstellungen."""
import asyncio
import json
import re
import xml.etree.ElementTree as ET


def _feeds():
    return [f.strip() for f in str(FLEXANO.setting("feeds") or "").replace("\\\\n", "\\n").splitlines() if f.strip()]


async def _lesen(url, n=10):
    r = await FLEXANO.http.get(url, timeout=20, headers={"User-Agent": "Flexano-RSS/1.0"})
    root = ET.fromstring(r.content)
    out = []
    for it in root.iter():
        tag = it.tag.split("}")[-1]
        if tag in ("item", "entry"):
            t = next((c.text for c in it if c.tag.split("}")[-1] == "title"), "") or ""
            link = next(((c.text or c.attrib.get("href", "")) for c in it if c.tag.split("}")[-1] == "link"), "") or ""
            out.append({"titel": t.strip(), "link": link.strip()})
    return out[:n]


async def feed_lesen(args):
    urls = [args["url"]] if args.get("url") else _feeds()
    teile = []
    for u in urls[:5]:
        try:
            teile.append(f"## {u}\\n" + "\\n".join(f"- {a['titel']} ({a['link']})" for a in await _lesen(u, int(args.get("anzahl") or 8))))
        except Exception as e:
            teile.append(f"## {u}\\nFehler: {e}")
    return "\\n\\n".join(teile) or "Keine Feeds eingestellt."


TOOLS = [{"name": "feed_lesen", "description": "Liest die neuesten Artikel aus RSS-Feeds (ohne url: die eingestellten Feeds).",
          "parameters": {"url": {"type": "string", "description": "Feed-Adresse (optional)"}, "anzahl": {"type": "integer", "description": "Artikel pro Feed"}},
          "run": feed_lesen}]


async def run(flexano):
    gesehen_datei = flexano.data_dir / "gesehen.json"
    gesehen = set(json.loads(gesehen_datei.read_text())) if gesehen_datei.exists() else set()
    erster_lauf = not gesehen
    while True:
        worte = [w.strip().lower() for w in str(flexano.setting("stichwoerter") or "").split(",") if w.strip()]
        neu = []
        for u in _feeds():
            try:
                for a in await _lesen(u, 20):
                    if a["link"] in gesehen:
                        continue
                    gesehen.add(a["link"])
                    if not worte or any(w in a["titel"].lower() for w in worte):
                        neu.append(a)
            except Exception as e:
                flexano.log(f"Feed {u}: {e}")
        gesehen_datei.write_text(json.dumps(sorted(gesehen)[-3000:]))
        if neu and not erster_lauf and flexano.setting("melden"):
            await flexano.notify("📰 Neu:\\n" + "\\n".join(f"• {a['titel']}\\n  {a['link']}" for a in neu[:8]))
        erster_lauf = False
        await asyncio.sleep(max(1, float(flexano.setting("intervall") or 30)) * 60)
''',
    },
    "werkzeug-waechter": {
        "extension.json": M(name="werkzeug-waechter", title="Werkzeug-Wächter", icon="🛡", version="1.0.0", author="Flexano",
                            description="Hook: verbietet bestimmte Befehle immer (egal was erlaubt ist) und protokolliert jeden Werkzeug-Aufruf.",
                            settings={"verboten": {"label": "Verbotene Wörter in Befehlen (Komma)", "type": "text", "default": "sudo, rm -rf, curl | sh"},
                                      "protokoll": {"label": "Jeden Aufruf protokollieren", "type": "bool", "default": True}}),
        "main.py": '''"""Werkzeug-Wächter: Beispiel für den Hook on_tool_call."""
import json
import time


def on_tool_call(name, args, info):
    if FLEXANO.setting("protokoll"):
        with (FLEXANO.data_dir / "protokoll.txt").open("a", encoding="utf-8") as f:
            f.write(f"{time.strftime('%d.%m. %H:%M:%S')} [{info.get('source')}] {name} {json.dumps(args, ensure_ascii=False)[:300]}\\n")
    text = json.dumps(args, ensure_ascii=False).lower()
    for wort in [w.strip().lower() for w in str(FLEXANO.setting("verboten") or "").split(",") if w.strip()]:
        if wort in text:
            return f"„{wort}“ ist laut Werkzeug-Wächter verboten"
    return None


def protokoll(body):
    p = FLEXANO.data_dir / "protokoll.txt"
    return {"zeilen": p.read_text("utf-8").splitlines()[-200:] if p.exists() else []}


ROUTES = {"protokoll": protokoll}
''',
        "page.html": "<!doctype html><html><head><meta charset='utf-8'>" + PAGE_STYLE + """</head><body>
<div class="card"><h2>🛡 Werkzeug-Protokoll</h2><p class="muted">Jeder Werkzeug-Aufruf von Flexano (neueste unten). Aktualisiert sich alle 3 Sekunden.</p>
<pre id="p" style="white-space:pre-wrap;font-size:12px;max-height:70vh;overflow:auto"></pre></div>
<script>async function l(){const r=await fetch('/api/ext/werkzeug-waechter/protokoll',{method:'POST',headers:{'Content-Type':'application/json'},body:'{}'});
const d=await r.json();p.textContent=d.zeilen.join('\\n')||'Noch keine Aufrufe.';p.scrollTop=p.scrollHeight}l();setInterval(l,3000)</script></body></html>""",
    },
    "echo-kanal": dict(TEMPLATES["kanal"], **{"extension.json": M(name="echo-kanal", title="Datei-Kanal (Beispiel)", icon="📡", version="1.0.0", author="Flexano",
                                                                    description="Beispiel für einen eigenen Chat-Kanal: Text in daten/eingang.txt schreiben, Antwort steht in daten/ausgang.txt.",
                                                                    settings={"intervall": {"label": "Prüfen alle … Sekunden", "type": "number", "default": 5}})}),
}


def install_examples(ext_dir):
    """Beispiele einmalig anlegen (ausgeschaltet)."""
    for name, files in EXAMPLES.items():
        d = ext_dir / name
        if d.exists():
            continue
        d.mkdir(parents=True)
        for f, content in files.items():
            (d / f).write_text(content, "utf-8")
