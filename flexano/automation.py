"""Automatik: Auslöser (Ordner, Webseiten, Webhooks), Schlafen (früher „Nachtschicht“) und Modell-Scout."""
from __future__ import annotations

import asyncio
import difflib
import fnmatch
import hashlib
import json
import time
import uuid
from datetime import datetime
from pathlib import Path

from .config import DATA, settings
from .i18n import t as _t
from . import providers, store
from .tools import S, tool

store.q("""CREATE TABLE IF NOT EXISTS triggers(id TEXT PRIMARY KEY, name TEXT, type TEXT, config TEXT, prompt TEXT, deliver TEXT,
           enabled INTEGER, state TEXT, last_check REAL, last_fired REAL, last_result TEXT)""")


# ================================================================== Auslöser
def triggers_all():
    out = []
    for t in store.q("SELECT * FROM triggers ORDER BY name"):
        t["config"] = json.loads(t["config"] or "{}")
        t["state"] = json.loads(t["state"] or "{}")
        out.append(t)
    return out


def trigger_save(t: dict) -> str:
    tid = t.get("id") or uuid.uuid4().hex[:8]
    cfg = t.get("config") or {}
    if t["type"] == "folder":
        cfg.setdefault("interval", 30)
        cfg["path"] = str(Path(cfg.get("path", "~/Downloads")).expanduser())
    elif t["type"] == "web":
        cfg.setdefault("interval", 1800)
    store.q("""INSERT INTO triggers(id,name,type,config,prompt,deliver,enabled,state,last_check,last_fired,last_result)
               VALUES(?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET name=excluded.name, type=excluded.type,
               config=excluded.config, prompt=excluded.prompt, deliver=excluded.deliver, enabled=excluded.enabled""",
            (tid, t.get("name", "Auslöser"), t["type"], json.dumps(cfg), t.get("prompt", ""), t.get("deliver", "dashboard"),
             1 if t.get("enabled", True) else 0, "{}", 0, None, ""))
    return tid


def trigger_delete(tid: str):
    store.q("DELETE FROM triggers WHERE id=?", (tid,))


def _set_state(tid, state):
    store.q("UPDATE triggers SET state=?, last_check=? WHERE id=?", (json.dumps(state)[:200000], time.time(), tid))


async def fire(t: dict, info: str, broadcast=None) -> str:
    from .agent import Agent
    from . import channels
    sid = store.new_session(title=f"⚡ {t['name']}", source="auslöser")
    task = (f"[Automatischer Auslöser „{t['name']}“ hat ausgelöst. Der Nutzer liest dein Ergebnis später als Nachricht.]\n"
            f"Was passiert ist:\n{info}\n\nAuftrag: {t['prompt'] or 'Fasse kurz zusammen, was passiert ist.'}")

    async def emit(ev):
        if broadcast and ev.get("type") in ("learned", "approval"):
            await broadcast(ev)
    try:
        res = await Agent(emit, source="auslöser").run(task, sid)
    except Exception as e:
        res = f"Fehler: {e}"
    store.q("UPDATE triggers SET last_fired=?, last_result=? WHERE id=?", (time.time(), res[:4000], t["id"]))
    await channels.deliver(f"⚡ {t['name']}", res, t.get("deliver") or "dashboard", sid, broadcast)
    return res


async def check_triggers(broadcast):
    from .tools import html_to_text, UA
    now = time.time()
    for t in triggers_all():
        if not t["enabled"]:
            continue
        cfg, st = t["config"], t["state"]
        if now - (t["last_check"] or 0) < float(cfg.get("interval", 60)):
            continue
        try:
            if t["type"] == "folder":
                p = Path(cfg["path"])
                if not p.is_dir():
                    _set_state(t["id"], st)
                    continue
                pattern = cfg.get("pattern") or "*"
                names = sorted(f.name for f in p.iterdir() if f.is_file() and fnmatch.fnmatch(f.name, pattern)
                               and not f.name.endswith((".part", ".crdownload", ".tmp")))
                if "seen" not in st:  # erster Lauf: nur merken
                    _set_state(t["id"], {"seen": names})
                    continue
                new = [n for n in names if n not in st["seen"]]
                _set_state(t["id"], {"seen": names[-5000:]})
                for n in new[:5]:
                    asyncio.create_task(fire(t, f"Neue Datei: {p / n}", broadcast))
            elif t["type"] == "web":
                r = await providers.http().get(cfg["url"], headers=UA)
                _, text = html_to_text(r.text) if "html" in r.headers.get("content-type", "") else ("", r.text)
                text = text[:60000]
                h = hashlib.sha256(text.encode()).hexdigest()
                want = (cfg.get("contains") or "").strip().lower()
                if want:
                    hit = want in text.lower()
                    _set_state(t["id"], {"hit": hit})
                    if hit and not st.get("hit"):
                        asyncio.create_task(fire(t, f"Auf {cfg['url']} steht jetzt „{cfg['contains']}“.", broadcast))
                    continue
                if st.get("hash") and st["hash"] != h:
                    diff = "\n".join(list(difflib.unified_diff(st.get("text", "").splitlines(), text.splitlines(), lineterm="", n=1))[:120])
                    asyncio.create_task(fire(t, f"Die Webseite {cfg['url']} hat sich geändert. Unterschiede:\n{diff[:6000]}", broadcast))
                _set_state(t["id"], {"hash": h, "text": text[:20000]})
            else:
                _set_state(t["id"], st)
        except Exception as e:
            store.log(f"Auslöser '{t['name']}': {e}", "warn")
            _set_state(t["id"], st)


@tool("trigger_create", "triggers",
      "Legt einen Auslöser an, der automatisch eine Aufgabe startet. type='folder' (neue Datei in Ordner: path, pattern z. B. '*.pdf'), "
      "'web' (Webseite ändert sich: url; optional contains = Text, auf den gewartet wird, z. B. 'auf Lager'), "
      "'webhook' (Aufruf von außen, z. B. Home Assistant oder iPhone-Kurzbefehl). prompt = was dann zu tun ist.",
      {"type": S("folder|web|webhook", enum=["folder", "web", "webhook"]), "name": S("Name"), "prompt": S("Was tun, wenn ausgelöst"),
       "path": S("Ordner (folder)"), "pattern": S("Dateimuster (folder, optional)"), "url": S("Adresse (web)"),
       "contains": S("Warten auf diesen Text (web, optional)"), "interval": S("Prüfabstand in Sekunden (optional)", "integer"),
       "deliver": S("dashboard, telegram, ntfy, discord, email … oder 'alle'")}, ["type", "name", "prompt"])
async def t_trig(a, ctx):
    cfg = {k: a[k] for k in ("path", "pattern", "url", "contains", "interval") if a.get(k)}
    tid = trigger_save({"type": a["type"], "name": a["name"], "prompt": a["prompt"], "config": cfg,
                        "deliver": a.get("deliver") or ("telegram" if ctx.source == "telegram" else "dashboard")})
    if a["type"] == "webhook":
        return (f"Webhook angelegt (ID {tid}). Aufruf: POST http://<dieser-PC>:{settings.get('server.port')}/api/hook/{tid}"
                f"?secret=<Webhook-Geheimwort aus dem Dashboard> mit beliebigem Text/JSON.")
    return f"Auslöser angelegt (ID {tid})."


@tool("trigger_list", "triggers", "Zeigt alle Auslöser.", {})
async def t_trig_list(a, ctx):
    return "\n".join(f"- {t['id']}: {t['name']} [{t['type']}] {'an' if t['enabled'] else 'aus'}" for t in triggers_all()) or "Keine."


@tool("trigger_delete", "triggers", "Löscht einen Auslöser.", {"id": S("ID")}, ["id"])
async def t_trig_del(a, ctx):
    trigger_delete(a["id"])
    return "Gelöscht."


# ================================================================== Modell-Scout
HEALTH: dict[str, dict] = {}
BENCH: dict = {"running": False, "results": [], "ts": 0, "found": []}

BENCH_TASKS = [
    ("rechnen", "Was ist 17*23+5? Antworte nur mit der Zahl.", lambda r: "396" in r.text.replace(".", "").replace(" ", "")),
    ("json", 'Gib NUR dieses JSON ausgefüllt zurück: {"hauptstadt": "...", "land": "Frankreich"}',
     lambda r: bool(providers.extract_json_objects(r.text)) and "paris" in r.text.lower()),
    ("deutsch", "Nenne genau drei Obstsorten, durch Kommas getrennt, ohne weiteren Text.",
     lambda r: len([x for x in r.text.strip().strip(".").split(",") if x.strip()]) == 3 and len(r.text) < 80),
    ("werkzeug", "Benutze das Werkzeug calculator, um 1234*5678 zu berechnen.", lambda r: any(t["name"] == "calculator" for t in r.tool_calls)),
]
CALC_SCHEMA = [{"name": "calculator", "description": "Rechnet", "parameters": {"type": "object", "properties": {"expression": {"type": "string"}}, "required": ["expression"]}}]


async def health_check(refs: list[str] | None = None) -> dict:
    if refs is None:
        m = settings.get("models")
        refs = []
        for k in ("free_main", "free_fast", "free_checker", "vision", "premium"):
            refs += [r for r in (m.get(k) or []) if r not in refs]
    from .agent import _usable
    refs = _usable(refs)
    sem = asyncio.Semaphore(4)

    async def one(ref):
        async with sem:
            r = await providers.test(ref)
            HEALTH[ref] = {**r, "ts": time.time()}
    await asyncio.gather(*(one(r) for r in refs))
    return HEALTH


async def discover() -> list[str]:
    """Sucht kostenlose Modelle mit Werkzeug-Unterstützung bei OpenRouter (dort ändert sich das Angebot ständig)."""
    try:
        r = await providers.http().get("https://openrouter.ai/api/v1/models")
        data = r.json().get("data", [])
    except Exception as e:
        store.log(f"Scout: {e}", "warn")
        return []
    free = [m["id"] for m in data if m["id"].endswith(":free") and "tools" in (m.get("supported_parameters") or [])]
    known = set(settings.get("_scout_known") or [])
    new = [f for f in free if f not in known]
    if known and new:
        store.log(f"Scout: neue Modelle gefunden: {', '.join(new[:10])}")
    settings.set("_scout_known", sorted(set(free) | known))
    BENCH["found"] = [f"openrouter:{f}" for f in free]
    return BENCH["found"]


async def benchmark(refs: list[str]) -> list[dict]:
    from .agent import _usable
    refs = _usable(refs)[:16]
    BENCH.update(running=True, results=[], ts=time.time())
    sem = asyncio.Semaphore(3)

    async def one(ref):
        async with sem:
            score, t0, notes = 0, time.time(), []
            for name, prompt, check in BENCH_TASKS:
                try:
                    rep = await asyncio.wait_for(providers.chat(ref, [{"role": "user", "content": prompt}],
                                                                CALC_SCHEMA if name == "werkzeug" else None, max_tokens=3000), 90)
                    ok = check(rep)
                except Exception as e:
                    ok, rep = False, None
                    notes.append(f"{name}: {str(e)[:80]}")
                score += 1 if ok else 0
                if not ok and rep is not None:
                    notes.append(f"{name}: ✗")
            res = {"model": ref, "score": score, "max": len(BENCH_TASKS), "seconds": round(time.time() - t0, 1), "notes": notes}
            BENCH["results"].append(res)
            return res
    try:
        out = await asyncio.gather(*(one(r) for r in refs))
    finally:
        BENCH["running"] = False
    out.sort(key=lambda x: (-x["score"], x["seconds"]))
    BENCH["results"] = out
    return out


# ================================================================== Nachtschicht („Schlafen“)
# Wie Schlaf beim Menschen: 1) Leichtschlaf – den Tag durchgehen und Wichtiges ins Gedächtnis übernehmen,
# 2) Tiefschlaf – das Gedächtnis aufräumen, 3) Traum-Tagebuch schreiben (was genau sich geändert hat, rückgängig machbar).
DIARY = DATA / "memory" / "TRAUMTAGEBUCH.md"
MEM_NAMES = {"user": "Über dich", "memory": "Notizen", "lessons": "Lektionen"}
SLEEP = {"running": False}
_SKIP_SOURCES = ("zeitplan", "helper", "hintergrund", "subagent", "plan", "auslöser")


def _checkpoint_id(path, reason: str) -> str:
    """Sicherungspunkt anlegen und seine ID zurückgeben (für „Letzten Schlaf rückgängig machen“)."""
    from . import features
    features.checkpoint(path, reason)
    cps = features.checkpoints_list(1)
    return cps[0]["id"] if cps else ""


def last_activity() -> float:
    """Wann hat der Nutzer zuletzt selbst etwas geschrieben? (Automatische Läufe zählen nicht.)"""
    ph = ",".join("?" * len(_SKIP_SOURCES))
    r = store.q(f"SELECT MAX(m.ts) AS t FROM messages m JOIN sessions s ON s.id=m.session_id "
                f"WHERE m.role='user' AND s.source NOT IN ({ph})", _SKIP_SOURCES, one=True)
    return float((r or {}).get("t") or 0)


def _day_transcript(since: float, limit_chars: int = 14000) -> str:
    """Die Gespräche seit dem letzten Schlaf als Text (neueste zuletzt, gekürzt)."""
    ph = ",".join("?" * len(_SKIP_SOURCES))
    rows = store.q(f"SELECT m.role, m.content, m.ts, s.title FROM messages m JOIN sessions s ON s.id=m.session_id "
                   f"WHERE m.ts>? AND m.role IN ('user','assistant') AND s.source NOT IN ({ph}) ORDER BY m.ts",
                   (since, *_SKIP_SOURCES)) or []
    lines = []
    for r in rows:
        txt = str(r.get("content") or "").strip()
        if txt:
            lines.append(("Nutzer: " if r["role"] == "user" else "Assistent: ") + txt[:800])
    out = "\n".join(lines)
    return out[-limit_chars:]


async def _learn_from_day(models: list, since: float) -> tuple[list[str], list[str]]:
    """Leichtschlaf: aus den Gesprächen seit dem letzten Schlaf dauerhafte Fakten übernehmen.
    Gibt (neu gelernt, Sicherungspunkt-IDs) zurück."""
    from .agent import ask_json, memory_level, MEMORY_PROMPT, MEMORY_PROMPT_TAIL
    mem = memory_level()
    mode = (settings.get("learning") or {}).get("mode", "alles")
    if mem < 2 or mode in ("nichts", "nur_skills"):  # Nutzer will nicht, dass Flexano von selbst etwas merkt
        return [], []
    day = _day_transcript(since)
    if len(day) < 40:
        return [], []
    quiet = lambda ev: asyncio.sleep(0)
    j = await ask_json(models, "Du gehst im Schlaf die Gespräche des Tages noch einmal durch. " + MEMORY_PROMPT[mem] + MEMORY_PROMPT_TAIL,
                       f"Bekannt (Nutzer):\n{store.mem_read('user')[:2500]}\n\nBekannt (Notizen):\n{store.mem_read('memory')[:2500]}\n\n"
                       f"Gespräche seit dem letzten Schlaf:\n{day}", quiet, "schlafen: lernen", {"user": [], "memory": []})
    learned, cps = [], []
    for tgt in ("user", "memory"):
        facts = [str(f).strip() for f in (j.get(tgt) or []) if isinstance(f, str) and 5 < len(str(f).strip()) < 300]
        if not facts:
            continue
        cps.append(_checkpoint_id(store.MEM_FILES[tgt], "Schlafen: vor dem Lernen"))
        for f in facts[:12]:
            if store.mem_add(tgt, f) != "Steht schon drin.":
                learned.append(f"{MEM_NAMES[tgt]}: {f}")
    return learned, [c for c in cps if c]


async def _consolidate(target: str, models: list, changes: dict | None = None) -> str:
    """Tiefschlaf: eine Gedächtnis-Liste aufräumen. Trägt in `changes` ein, was genau wegfiel/neu ist."""
    from .agent import ask_json
    entries = store.mem_entries(target)
    if len(entries) < 3:
        return f"{target}: nichts zu tun"
    quiet = lambda ev: asyncio.sleep(0)
    j = await ask_json(models, "Räume diese Gedächtnis-Liste auf: Doppeltes zusammenführen, Widersprüche auflösen (das Neuere gilt), "
                               "veraltete Momentaufnahmen (Speicher, Wetter, Preise) streichen. ALLE dauerhaften Fakten behalten. "
                               'Format: {"entries": ["…", "…"]}',
                       "\n".join(f"{i + 1}. {e}" for i, e in enumerate(entries)), quiet, "aufräumen", {})
    new = [str(e).strip() for e in (j.get("entries") or []) if str(e).strip()]
    if not new or len(new) < len(entries) * 0.3:
        return f"{target}: unverändert (Ergebnis unsicher)"
    if new == entries:
        return f"{target}: schon aufgeräumt"
    cp = _checkpoint_id(store.MEM_FILES[target], "Schlafen")
    store.mem_write(target, store.SEP.join(new))
    if changes is not None:
        old_set, new_set = set(entries), set(new)
        changes.setdefault("removed", []).extend(f"{MEM_NAMES.get(target, target)}: {e}" for e in entries if e not in new_set)
        changes.setdefault("merged", []).extend(f"{MEM_NAMES.get(target, target)}: {e}" for e in new if e not in old_set)
        if cp:
            changes.setdefault("checkpoints", []).append(cp)
    return f"{target}: {len(entries)} → {len(new)} Einträge"


# ------------------------------------------------------------------ Träumen: Muster erkennen → Vorschläge
IDEAS = DATA / "memory" / "VORSCHLAEGE.json"


def ideas_load() -> dict:
    try:
        return json.loads(IDEAS.read_text("utf-8"))
    except Exception:
        return {"open": [], "dismissed": [], "accepted": []}


def ideas_save(d: dict):
    IDEAS.parent.mkdir(parents=True, exist_ok=True)
    IDEAS.write_text(json.dumps(d, ensure_ascii=False, indent=1), "utf-8")


def _week_overview(days: int = 14, limit_chars: int = 9000) -> str:
    """Was der Nutzer in den letzten Tagen gefragt hat – mit Wochentag und Uhrzeit (für Muster)."""
    ph = ",".join("?" * len(_SKIP_SOURCES))
    rows = store.q(f"SELECT m.content, m.ts FROM messages m JOIN sessions s ON s.id=m.session_id WHERE m.role='user' AND m.ts>? "
                   f"AND s.source NOT IN ({ph}) ORDER BY m.ts", (time.time() - days * 86400, *_SKIP_SOURCES)) or []
    wd = ["Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"]
    lines = [f"{wd[datetime.fromtimestamp(r['ts']).weekday()]} {datetime.fromtimestamp(r['ts']).strftime('%d.%m. %H:%M')}: "
             f"{str(r['content'] or '').strip()[:200]}" for r in rows if str(r.get("content") or "").strip()]
    return "\n".join(lines)[-limit_chars:]


async def dream(models: list) -> list[dict]:
    """REM-Phase: wiederkehrende Wünsche finden und daraus Vorschläge machen (z. B. ein Zeitplan)."""
    from .agent import ask_json
    from .scheduler import next_run
    week = _week_overview()
    if week.count("\n") < 5:  # zu wenig Gespräche für Muster
        return []
    d = ideas_load()
    known = [i["title"] for i in d["open"] + d["dismissed"] + d["accepted"]]
    jobs = [f"{j['name']} ({j['schedule']})" for j in store.jobs_all()]
    quiet = lambda ev: asyncio.sleep(0)
    j = await ask_json(models,
                       "Du bist Flexano und „träumst“: Du suchst in den Nachrichten des Nutzers der letzten zwei Wochen nach "
                       "WIEDERKEHRENDEN Mustern (gleiche Frage zu ähnlicher Zeit, regelmäßige Aufgaben), die Flexano ihm künftig "
                       "von selbst abnehmen könnte – als Zeitplan. Nur echte Muster (mindestens 3-mal), nichts Erfundenes, höchstens 3 "
                       "Vorschläge, keine, die es schon gibt oder die abgelehnt wurden. Zeitplan im Cron-Format (Minute Stunde Tag Monat "
                       "Wochentag, 0=Sonntag). 'why' spricht den Nutzer direkt an (z. B. „Du fragst fast jeden Morgen nach dem Wetter.“). "
                       "'prompt' ist der Auftrag, den Flexano dann jedes Mal erledigt. Wenn es kein klares Muster gibt: leere Liste.\n"
                       'Format: {"ideas": [{"title": "Kurzer Name", "why": "…", "schedule": "0 7 * * *", "prompt": "…"}]}',
                       f"Schon vorhandene Zeitpläne: {', '.join(jobs) or 'keine'}\nSchon vorgeschlagen/abgelehnt: {', '.join(known) or 'nichts'}\n\n"
                       f"Nachrichten:\n{week}", quiet, "schlafen: träumen", {"ideas": []})
    new = []
    for i in (j.get("ideas") or [])[:3]:
        if not isinstance(i, dict):
            continue
        title, why, sched, prompt = (str(i.get(k) or "").strip() for k in ("title", "why", "schedule", "prompt"))
        if not (title and prompt and sched) or title in known or not next_run(sched, time.time()):
            continue  # unvollständig, schon bekannt oder ungültiger Zeitplan
        new.append({"id": uuid.uuid4().hex[:8], "title": title[:80], "why": why[:300], "schedule": sched[:60], "prompt": prompt[:1000],
                    "ts": time.time()})
    if new:
        d["open"] = (d["open"] + new)[-10:]
        ideas_save(d)
    return new


def idea_answer(iid: str, accept: bool) -> dict:
    """Vorschlag annehmen (wird ein Zeitplan) oder ablehnen (kommt nie wieder)."""
    d = ideas_load()
    i = next((x for x in d["open"] if x["id"] == iid), None)
    if not i:
        raise KeyError(iid)
    d["open"] = [x for x in d["open"] if x["id"] != iid]
    if accept:
        i["job"] = store.job_save({"name": i["title"], "schedule": i["schedule"], "prompt": i["prompt"], "deliver": "dashboard"})
        d["accepted"].append(i)
    else:
        d["dismissed"].append({"title": i["title"], "ts": time.time()})
        d["dismissed"] = d["dismissed"][-100:]
    ideas_save(d)
    return i


def _diary_write(started: float, learned: list, changes: dict, skills: list, report: list, ideas: list | None = None):
    """Traum-Tagebuch: neuester Eintrag oben. Klar lesbar, was sich geändert hat."""
    def block(title, items):
        return f"**{title}**\n" + ("\n".join(f"- {i}" for i in items) if items else "- nichts") + "\n"
    entry = (f"{datetime.fromtimestamp(started).strftime('%d.%m.%Y %H:%M')}\n\n"
             + block("Neu gelernt aus den Gesprächen", learned)
             + block("Zusammengefasst (neue Fassung)", changes.get("merged", []))
             + block("Entfernt (doppelt oder veraltet)", changes.get("removed", []))
             + block("Skills verbessert", skills)
             + (block("Geträumt – Vorschläge für dich", [f"{i['title']}: {i['why']}" for i in ideas]) if ideas else "")
             + "\nTechnischer Bericht:\n" + "\n".join(f"- {r}" for r in report) + "\n")
    entries = [entry] + _diary_entries()[:59]  # nur die letzten 60 Nächte behalten
    _diary_save(entries)


DIARY_HEAD = "# Traum-Tagebuch\nWas Flexano im Schlaf an seinem Gedächtnis geändert hat (neuester Eintrag oben).\n"
DIARY_MARK = "\n## 🌙 "


def _diary_entries() -> list[str]:
    old = DIARY.read_text("utf-8") if DIARY.exists() else ""
    return [e for e in old.split(DIARY_MARK)[1:] if e.strip()]


def _diary_save(entries: list[str]):
    DIARY.parent.mkdir(parents=True, exist_ok=True)
    DIARY.write_text(DIARY_HEAD + "".join(DIARY_MARK + e.rstrip("\n") + "\n" for e in entries), "utf-8")


def diary_read() -> str:
    return DIARY.read_text("utf-8") if DIARY.exists() else ""


def sleep_undo() -> str:
    """Den letzten Schlaf rückgängig machen (Gedächtnis auf den Stand davor)."""
    from . import features
    cps = list(settings.get("nightshift.last_checkpoints") or [])
    if not cps:
        return "Es gibt keinen Schlaf zum Rückgängigmachen."
    for cid in reversed(cps):  # in umgekehrter Reihenfolge → Stand vor dem ersten Schritt
        features.checkpoint_restore(cid)
    settings.set("nightshift.last_checkpoints", [])
    entries = _diary_entries()
    if entries:  # Vermerk direkt unter dem Datum des letzten Schlafs
        note = f"> ↩️ {datetime.now().strftime('%d.%m.%Y %H:%M')}: Dieser Schlaf wurde rückgängig gemacht.\n\n"
        entries[0] = entries[0].replace("\n\n", "\n\n" + note, 1)
        _diary_save(entries)
    return "Der letzte Schlaf ist rückgängig gemacht – das Gedächtnis ist wieder wie vorher."


def sleep_due(now: datetime | None = None) -> bool:
    """Soll Flexano jetzt schlafen? Hängt von der Art ab (nachts / nach Pause / nur auf Knopfdruck)."""
    if not settings.get("nightshift.enabled") or SLEEP["running"]:
        return False
    now = now or datetime.now()
    mode = settings.get("nightshift.mode") or "nachts"
    if mode == "knopf":
        return False
    idle = (now.timestamp() - last_activity()) / 60
    if mode == "pause":
        need = max(15, int(float(settings.get("nightshift.pause_minutes", 120) or 120)))
        last = float(settings.get("nightshift.last_ts", 0) or 0)
        # nach einer Pause schlafen – höchstens alle 12 Stunden und nur, wenn seitdem etwas los war
        return idle >= need and now.timestamp() - last > 12 * 3600 and last_activity() > last
    # nachts: ab der Uhrzeit, einmal pro Tag, und nur wenn der Nutzer gerade nicht mit Flexano arbeitet
    if not settings.get("nightshift.last_run"):  # erster Start: erst ab morgen Nacht
        settings.set("nightshift.last_run", now.strftime("%Y-%m-%d"))
        return False
    try:
        hh, mm = (settings.get("nightshift.time") or "03:30").split(":")
        at = (int(hh), int(mm))
    except Exception:
        at = (3, 30)
    if (now.hour, now.minute) < at or settings.get("nightshift.last_run") == now.strftime("%Y-%m-%d"):
        return False
    return idle >= max(0, int(float(settings.get("nightshift.idle_minutes", 30) or 0)))


async def _improve_skills(models: list) -> list[str]:
    from .agent import llm
    from . import features
    quiet = lambda ev: asyncio.sleep(0)
    done = []
    autos = [s for s in store.skills_all() if s["created_by"] in ("auto", "agent")]
    autos.sort(key=lambda s: Path(s["path"]).stat().st_mtime, reverse=True)
    for s in autos[:2]:
        rep = await llm(models, [{"role": "system", "content": "Verbessere diese Skill-Anleitung: klarer, korrekt, allgemein gültig, mit konkreten "
                                                                "Werkzeug-Namen. Nichts Wichtiges streichen. Gib NUR die verbesserte Anleitung in Markdown zurück."},
                                 {"role": "user", "content": s["body"][:6000]}], None, quiet, "skill verbessern")
        body = rep.text.strip()
        if len(body) > len(s["body"]) * 0.5 and not body.startswith("{"):
            features.checkpoint(Path(s["path"]), "Schlafen")
            store.skill_save(s["name"], s["description"], body, created_by=s["created_by"])
            done.append(s["name"])
    return done


async def nightshift(broadcast=None) -> str:
    if SLEEP["running"]:
        return "Flexano schläft gerade schon."
    SLEEP["running"] = True
    try:
        return await _nightshift(broadcast)
    finally:
        SLEEP["running"] = False


async def _nightshift(broadcast=None) -> str:
    from .agent import roles
    from . import channels
    store.log("Schlafen startet")
    started = time.time()
    try:
        R = roles(int(settings.get("regler.level", 0)))
    except Exception as e:
        return f"Schlafen: {e}"
    models = R["planner"]
    report, learned, changes, imp, cps = [], [], {}, [], []
    if settings.get("nightshift.learn_from_day", True):
        try:
            since = float(settings.get("nightshift.last_ts", 0) or 0) or started - 86400
            learned, c = await _learn_from_day(models, since)
            cps += c
            report.append(f"Aus den Gesprächen gelernt: {len(learned)}")
        except Exception as e:
            report.append(f"Lernen: Fehler {e}")
    if settings.get("nightshift.consolidate_memory", True):
        for tgt in ("user", "memory", "lessons"):
            try:
                report.append(await _consolidate(tgt, models, changes))
            except Exception as e:
                report.append(f"{tgt}: Fehler {e}")
        cps += changes.get("checkpoints", [])
    if settings.get("nightshift.improve_skills", True):
        try:
            imp = await _improve_skills(models)
            report.append(f"Skills verbessert: {', '.join(imp) or 'keine'}")
        except Exception as e:
            report.append(f"Skills: Fehler {e}")
    ideas = []
    if settings.get("nightshift.dream", True) and started - float(settings.get("nightshift.last_dream", 0) or 0) > 6 * 86400:
        try:  # Träumen: einmal pro Woche Muster suchen und Vorschläge machen
            ideas = await dream(models)
            settings.set("nightshift.last_dream", started)
            report.append(f"Geträumt: {len(ideas)} Vorschläge")
        except Exception as e:
            report.append(f"Träumen: Fehler {e}")
    if settings.get("nightshift.scout_models", True):
        known_before = set(settings.get("_scout_known") or [])
        found = await discover()
        new = [f for f in found if f.split(":", 1)[1] not in known_before] if known_before else []
        h = await health_check()
        bad = [k for k, v in h.items() if not v.get("ok")]
        report.append(f"Standard-Modelle mit Werkzeugen bei OpenRouter: {len(found)}" + (f", NEU: {', '.join(new[:8])}" if new else ""))
        report.append("Modelle ok: " + str(len(h) - len(bad)) + (f", gestört: {', '.join(bad)}" if bad else ""))
    try:
        from . import doctor
        rep = await doctor.run(fix=True, live=True, test_models=True)
        fixed = sum(1 for f in rep["findings"] if f["fixed"])
        probs = sum(1 for f in rep["findings"] if f["status"] != "ok" and not f["fixed"])
        report.append(f"Doktor: {fixed} repariert, {probs} offene Hinweise")
    except Exception as e:
        report.append(f"Doktor: Fehler {e}")
    settings.set("nightshift.last_run", datetime.now().strftime("%Y-%m-%d"))
    settings.set("nightshift.last_ts", started)
    settings.set("nightshift.last_checkpoints", cps)
    try:
        _diary_write(started, learned, changes, imp, report, ideas)
    except Exception as e:
        report.append(f"Tagebuch: Fehler {e}")
    for i in ideas:  # Vorschläge als eigene, freundliche Nachricht
        await channels.deliver("💡 " + _t("Mir ist etwas aufgefallen"),
                               f"{i['why']}\n\n{_t('Vorschlag')}: **{i['title']}** ({i['schedule']})\n"
                               + _t("Annehmen oder ablehnen: Automatik → 🌙 Schlafen → Vorschläge"), "dashboard", "", broadcast)
    n_rm, n_new = len(changes.get("removed", [])), len(changes.get("merged", []))
    text = ("🌙 Ausgeschlafen\n"
            f"- Neu gelernt: {len(learned)} · Zusammengefasst: {n_new} · Entfernt: {n_rm}\n"
            + "\n".join(f"- {r}" for r in report)
            + "\n\nGenau nachlesen (und rückgängig machen): Automatik → 🌙 Schlafen → Traum-Tagebuch")
    sid = store.new_session(title="🌙 Schlafen", source="zeitplan")
    store.add_message(sid, {"role": "assistant", "content": text})
    store.log(text)
    await channels.deliver("🌙 Schlafen", text, "dashboard", sid, broadcast)
    return text



# ------------------------------------------------------------------ Mithilfe (Aufpasser)
HELPER_FILE = DATA / "memory" / "AUFPASSEN.md"
HELPER_DEFAULT = """# Worauf Flexano aufpassen soll
# (eine Sache pro Zeile – Flexano meldet sich nur, wenn wirklich etwas Wichtiges ist)
- Sind offene Punkte auf meiner Aufgabenliste heute fällig?
- Ist auf dem PC der Speicherplatz knapp (unter 10 %)?
"""
HELPER_STATE = {"running": False, "last_result": "", "last_ts": 0}


def helper_list() -> str:
    if not HELPER_FILE.exists():
        HELPER_FILE.parent.mkdir(parents=True, exist_ok=True)
        HELPER_FILE.write_text(HELPER_DEFAULT, "utf-8")
    return HELPER_FILE.read_text("utf-8")


def helper_save(text: str):
    HELPER_FILE.parent.mkdir(parents=True, exist_ok=True)
    HELPER_FILE.write_text(text, "utf-8")


def _quiet() -> bool:
    h = datetime.now().hour
    a, b = int(settings.get("helper.quiet_from", 22) or 0), int(settings.get("helper.quiet_to", 7) or 0)
    return (a <= h or h < b) if a > b else (a <= h < b)


async def helper_run(broadcast, force: bool = False) -> str:
    """Geht die Aufpass-Liste durch. Meldet sich nur, wenn etwas wichtig ist."""
    if HELPER_STATE["running"]:
        return "läuft schon"
    items = [l for l in helper_list().splitlines() if l.strip() and not l.lstrip().startswith("#")]
    if not items:
        return "Liste ist leer."
    HELPER_STATE["running"] = True
    settings.set("helper.last", time.time())
    try:
        from .agent import Agent

        async def emit(ev):
            pass
        task = ("Du bist im Modus MITHILFE: Prüfe still die folgende Aufpass-Liste des Nutzers mit deinen Werkzeugen. "
                "Wenn NICHTS davon gerade wichtig ist oder Handeln braucht, antworte NUR mit dem Wort NICHTS. "
                "Sonst schreib eine kurze, freundliche Meldung (max. 5 Zeilen) mit dem, was wichtig ist, und einem Vorschlag.\n\n"
                + "\n".join(items))
        sid = store.new_session(title="🤝 Mithilfe", source="helper")
        ans = (await Agent(emit, source="helper").run(task, sid)).strip()
        HELPER_STATE.update(last_result=ans[:1500], last_ts=time.time())
        quiet = ans.upper().strip(" .!") in ("NICHTS", "NICHTS WICHTIGES") or len(ans) < 3
        if quiet:
            store.delete_session(sid)  # stille Durchläufe nicht im Verlauf sammeln
        else:
            from . import channels
            await channels.deliver("🤝 Flexano-Mithilfe", ans, settings.get("helper.target") or "dashboard", sid, broadcast)
        return "Nichts Wichtiges." if quiet else ans
    finally:
        HELPER_STATE["running"] = False

STARTED = time.time()

async def full_access_expiry(broadcast) -> bool:
    """Sicherheit: Die Stufe „Voll“ (alles ohne Nachfrage) gilt nur eine begrenzte Zeit, dann wieder „Klug“."""
    if (settings.get("access.level") or "") != "voll":
        return False
    try:
        hours = float(settings.get("access.full_hours", 24) or 0)
    except (TypeError, ValueError):
        hours = 24.0
    if hours <= 0:
        return False
    since = float(settings.get("access.full_since", 0) or 0)
    if not since:  # alte Einstellung ohne Zeitpunkt: ab jetzt zählen
        settings.set("access.full_since", time.time())
        return False
    if time.time() - since < hours * 3600:
        return False
    settings.set("access.level", "klug")
    from . import channels
    await channels.deliver("🛡 " + _t("Volle Kontrolle beendet"),
                           _t("Nach {h} Stunden steht Flexano wieder auf „Klug“: Harmloses macht es selbst, Riskantes fragt es. "
                              "Wieder einschalten: Einstellungen → Zugriff.", h=f"{hours:g}"), "dashboard", "", broadcast)
    return True


async def loop(broadcast):
    last_doc = time.time()
    while True:
        try:
            await check_triggers(broadcast)
            await full_access_expiry(broadcast)
            try:
                from .kalender import remind_loop_tick
                await remind_loop_tick(broadcast)
            except Exception as e:
                store.log(f"Kalender-Erinnerung: {e}", "warn")
            if time.time() - last_doc > 30 * 60:
                last_doc = time.time()
                from . import doctor
                rep = await doctor.run(fix=True, live=True, test_models=False)
                fixed = [f for f in rep["findings"] if f["fixed"]]
                fails = [f for f in rep["findings"] if f["status"] == "fail" and not f["fixed"]]
                if fixed:
                    await broadcast({"type": "job_done", "name": "🩺 Doktor", "text": "Selbst repariert: " + "; ".join(f["name"] for f in fixed)})
                key = "|".join(sorted(f["name"] for f in fails))
                if fails and key != settings.get("_doctor_last_alert"):  # dieselbe Meldung nicht ständig wiederholen
                    settings.set("_doctor_last_alert", key)
                    from . import channels
                    await channels.deliver("🩺 Flexano braucht dich", "\n".join(f"- {f['name']}: {f['detail']}" for f in fails), "dashboard", "", broadcast)
            if settings.get("helper.enabled") and not _quiet():
                iv = max(10, int(settings.get("helper.interval", 60) or 60))
                if time.time() - float(settings.get("helper.last", 0) or 0) > iv * 60:
                    asyncio.create_task(helper_run(broadcast))
            from . import plan as plan_mod
            if plan_mod.due():  # Arbeitsplan: regelmäßig hineinschauen und erledigen, was fällig ist
                asyncio.create_task(plan_mod.check(broadcast))
            from . import github_hub
            if github_hub.watch_due():  # GitHub-Wächter: Review-Anfragen, Erwähnungen, rote Builds melden
                github_hub.WATCH["last"] = time.time()
                asyncio.create_task(github_hub.watch(broadcast))
            from . import assistent
            if assistent.mail_due():  # Assistent: Postfach lesen (nur lesen) und auswerten
                assistent.STATE["mail_last"] = time.time()
                asyncio.create_task(assistent.mail_check(broadcast))
            if assistent.briefing_due():  # Assistent: Morgen-Briefing
                asyncio.create_task(assistent.send_briefing(broadcast))
            from . import notizen as notiz_mod
            if notiz_mod.sync_due():  # Notizen ↔ Notion
                notiz_mod.SYNC["last"] = time.time()
                asyncio.create_task(notiz_mod.notion_sync())
            if sleep_due():
                settings.set("nightshift.last_run", datetime.now().strftime("%Y-%m-%d"))
                asyncio.create_task(nightshift(broadcast))
            # Updates: einmal am Tag (5 Minuten nach dem Start)
            if time.time() - float(settings.get("_update_checked", 0) or 0) > 86400 and time.time() - STARTED > 300:
                settings.set("_update_checked", time.time())
                from . import updater
                asyncio.create_task(updater.periodic(broadcast))
            # Fähigkeiten-Check: einmal am Tag (und 2 Minuten nach dem Start)
            if time.time() - float(settings.get("_cap_checked", 0) or 0) > 86400 and time.time() - STARTED > 120:
                settings.set("_cap_checked", time.time())
                from . import faehigkeiten
                asyncio.create_task(faehigkeiten.periodic(broadcast))
        except Exception as e:
            store.log(f"Automatik-Fehler: {e}", "error")
        await asyncio.sleep(15)
