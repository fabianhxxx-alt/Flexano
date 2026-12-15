"""Notizen (mit Sichtbarkeit für die KI) und „Auftrag aufbereiten“: frei drauflosschreiben → Flexano fasst zusammen, fragt nach,
verbessert – und plant den Auftrag zur gewünschten Zeit (jetzt, einmal, täglich, an Wochentagen, alle X Minuten)."""
from __future__ import annotations

import json
import re
import time
import uuid
from datetime import datetime

from . import store
from .config import DATA
from .tools import S, tool

FILE = DATA / "memory" / "notizen.json"
SICHT = {"immer": "KI kennt sie immer", "bedarf": "KI liest sie bei Bedarf", "privat": "Privat – KI sieht sie nie"}
PROMPT_MAX = 4000


# ------------------------------------------------------------------ Notizen
def _load() -> list[dict]:
    try:
        data = json.loads(FILE.read_text("utf-8"))
        return data if isinstance(data, list) else []
    except Exception:
        return []


def _store(items: list[dict]):
    FILE.parent.mkdir(parents=True, exist_ok=True)
    tmp = FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(items, ensure_ascii=False, indent=1), "utf-8")
    tmp.replace(FILE)


def all_notes() -> list[dict]:
    return sorted(_load(), key=lambda n: (not n.get("pinned"), -float(n.get("updated") or 0)))


def save(note: dict) -> dict:
    items = _load()
    nid = str(note.get("id") or "") or uuid.uuid4().hex[:8]
    old = next((n for n in items if n["id"] == nid), {})
    ki = note.get("ki", old.get("ki", "bedarf"))
    n = {"id": nid, "title": str(note.get("title", old.get("title", "")) or "").strip()[:120] or "Notiz",
         "text": str(note.get("text", old.get("text", "")) or "")[:50000], "ki": ki if ki in SICHT else "bedarf",
         "pinned": bool(note.get("pinned", old.get("pinned", False))), "created": old.get("created") or time.time(),
         "updated": note.get("_ts") or time.time(), "notion_id": note.get("notion_id", old.get("notion_id", "")),
         "notion_synced": note.get("notion_synced", old.get("notion_synced", 0)),
         "notion": bool(note.get("notion", old.get("notion", ki != "privat"))),
         # „dirty“ = vom Nutzer/der KI geändert, noch nicht in Notion. Abgleich-interne Speicherungen (_ts) setzen es gezielt.
         "dirty": (bool(note.get("_dirty", False)) or float(old.get("updated") or 0) > float(note["_ts"]) + 0.001) if "_ts" in note else True}
    items = [x for x in items if x["id"] != nid] + [n]
    _store(items)
    return n


def delete(nid: str) -> bool:
    items = _load()
    rest = [n for n in items if n["id"] != nid]
    _store(rest)
    return len(rest) != len(items)


def visible() -> list[dict]:
    """Was die KI überhaupt sehen darf (private Notizen NIE)."""
    return [n for n in all_notes() if n.get("ki") in ("immer", "bedarf")]


def for_prompt() -> str:
    """Für die System-Anweisung: „immer“-Notizen ganz, „bei Bedarf“ nur als Titel."""
    out, size = [], 0
    for n in visible():
        if n["ki"] == "immer":
            block = f"### {n['title']}\n{n['text'].strip()}"
            if size + len(block) > PROMPT_MAX:
                block = block[:max(0, PROMPT_MAX - size)] + " …"
            out.append(block)
            size += len(block)
            if size >= PROMPT_MAX:
                break
    more = [n["title"] for n in visible() if n["ki"] == "bedarf"]
    txt = ("## Notizen des Nutzers (beachten)\n" + "\n\n".join(out)) if out else ""
    if more:
        txt += ("\n\n" if txt else "") + "Weitere Notizen (bei Bedarf mit `notes` lesen): " + ", ".join(f"„{t}“" for t in more[:40])
    return txt


def _find(ref: str) -> dict | None:
    ref = (ref or "").strip().lower()
    vs = visible()
    return next((n for n in vs if n["id"] == ref), None) or next((n for n in vs if n["title"].lower() == ref), None) \
        or next((n for n in vs if ref and ref in n["title"].lower()), None)


@tool("notes", "memory",
      "Notizen des Nutzers: list, read (note=Titel/ID), search (query), add (title, text), append (note, text), update (note, text). "
      "Neue Notizen sind „bei Bedarf“ sichtbar. Private Notizen des Nutzers siehst du nicht – das ist Absicht.",
      {"action": S("list | read | search | add | append | update"), "note": S("Titel oder ID"), "title": S("Titel für add"),
       "text": S("Inhalt"), "query": S("Suchwort")}, ["action"])
async def t_notes(a, ctx):
    act = str(a.get("action") or "list").lower()
    if act == "list":
        vs = visible()
        return "\n".join(f"- {n['title']} (ID {n['id']}, {SICHT[n['ki']]})" for n in vs) or "Keine (für dich sichtbaren) Notizen."
    if act == "search":
        q = str(a.get("query") or "").lower()
        hits = [n for n in visible() if q and (q in n["title"].lower() or q in n["text"].lower())]
        return "\n\n".join(f"### {n['title']} (ID {n['id']})\n{n['text'][:1500]}" for n in hits[:8]) or "Nichts gefunden."
    if act == "add":
        n = save({"title": a.get("title") or (str(a.get("text") or "")[:40]), "text": a.get("text") or "", "ki": "bedarf"})
        return f"Notiz „{n['title']}“ angelegt (ID {n['id']})."
    n = _find(str(a.get("note") or ""))
    if not n:
        return "Diese Notiz gibt es nicht (oder sie ist privat)."
    if act == "read":
        return f"### {n['title']}\n{n['text']}"
    if act == "append":
        save({"id": n["id"], "text": (n["text"].rstrip() + "\n" + str(a.get("text") or "")).strip()})
        return f"An „{n['title']}“ angehängt."
    if act == "update":
        save({"id": n["id"], "text": str(a.get("text") or "")})
        return f"„{n['title']}“ aktualisiert."
    return "Unbekannte Aktion."


# ------------------------------------------------------------------ Auftrag aufbereiten
REFINE = """Der Nutzer hat dir frei aufgeschrieben, was du (ein KI-Assistent mit Werkzeugen: PC, Web, Apps, Dateien, Nachrichten …) für ihn
tun sollst. Mach daraus einen klaren Auftrag.
- "titel": kurzer Name (max. 6 Wörter)
- "verstanden": 2–4 einfache Sätze in Du-Form: So habe ich es verstanden (damit der Nutzer prüfen kann, ob es stimmt)
- "auftrag": der vollständige, präzise Auftrag an die KI (alle Details, Ziel, Ergebnis, wohin melden) – so, dass sie ihn später
  OHNE Rückfrage richtig erledigen kann
- "fragen": höchstens 3 kurze Rückfragen zu Dingen, die wirklich unklar sind und das Ergebnis ändern (jeweils {"frage": "...",
  "optionen": ["...", "..."]}); ist alles klar, leere Liste
- "zeit": Vorschlag, wann es laufen soll: {"art": "jetzt"|"einmal"|"taeglich"|"wochentage"|"intervall", "uhrzeit": "HH:MM",
  "datum": "YYYY-MM-DD", "tage": [1..7 = Mo..So], "minuten": Zahl} – nur was im Text steht oder sich klar ergibt, sonst "jetzt"
- "nur_aenderungen": true, wenn sich der Nutzer nur melden lassen will, wenn sich etwas ändert
Schreib auf Deutsch, wenn der Nutzer Deutsch schreibt."""


async def refine(text: str, answers: list | None = None, previous: dict | None = None) -> dict:
    from .agent import ask_json, roles
    from .config import settings
    R = roles(int(settings.get("regler.level", 0)))
    user = f"Jetzt: {datetime.now().strftime('%A, %d.%m.%Y %H:%M')}\n\nTEXT DES NUTZERS:\n{text.strip()[:8000]}"
    if previous:
        user += f"\n\nDEIN BISHERIGES VERSTÄNDNIS:\n{json.dumps({k: previous.get(k) for k in ('titel', 'auftrag')}, ensure_ascii=False)}"
    qa = [x for x in (answers or []) if isinstance(x, dict) and str(x.get("a") or "").strip()]
    if qa:
        user += "\n\nANTWORTEN DES NUTZERS AUF DEINE RÜCKFRAGEN (einarbeiten, nicht nochmal fragen):\n" + \
                "\n".join(f"- {x.get('q')}: {x.get('a')}" for x in qa)

    async def quiet(ev):
        pass
    j = await ask_json(R["worker"], REFINE, user, quiet, "auftrag", {"titel": "Auftrag", "verstanden": "", "auftrag": text, "fragen": [], "zeit": {"art": "jetzt"}})
    fr = []
    for f in (j.get("fragen") or [])[:3]:
        if isinstance(f, dict) and str(f.get("frage") or "").strip():
            fr.append({"frage": str(f["frage"])[:200], "optionen": [str(o)[:80] for o in (f.get("optionen") or []) if str(o).strip()][:5]})
        elif isinstance(f, str) and f.strip():
            fr.append({"frage": f[:200], "optionen": []})
    z = j.get("zeit") if isinstance(j.get("zeit"), dict) else {"art": "jetzt"}
    return {"titel": str(j.get("titel") or "Auftrag")[:80], "verstanden": str(j.get("verstanden") or "")[:1500],
            "auftrag": str(j.get("auftrag") or text)[:6000], "fragen": fr, "zeit": z, "nur_aenderungen": bool(j.get("nur_aenderungen"))}


def schedule_of(z: dict) -> str:
    """Zeit-Auswahl → Zeitplan für den Zeitplaner ('' = sofort)."""
    art = str(z.get("art") or "jetzt").lower()
    hm = re.fullmatch(r"(\d{1,2}):(\d{2})", str(z.get("uhrzeit") or "").strip())
    h, m = (int(hm.group(1)), int(hm.group(2))) if hm else (8, 0)
    if not (0 <= h <= 23 and 0 <= m <= 59):
        raise ValueError("Uhrzeit ungültig")
    if art == "jetzt":
        return ""
    if art == "einmal":
        d = str(z.get("datum") or "").strip() or datetime.now().strftime("%Y-%m-%d")
        datetime.strptime(d, "%Y-%m-%d")
        return f"at {d} {h:02d}:{m:02d}"
    if art == "taeglich":
        return f"{m} {h} * * *"
    if art == "wochentage":
        days = sorted({int(x) % 7 for x in (z.get("tage") or []) if str(x).isdigit() and 1 <= int(x) <= 7})  # 7 = So → 0
        if not days:
            raise ValueError("Bitte mindestens einen Wochentag wählen")
        return f"{m} {h} * * {','.join(map(str, days))}"
    if art == "intervall":
        n = int(z.get("minuten") or 0)
        if n < 5:
            raise ValueError("Mindestens alle 5 Minuten")
        return f"every {n}m" if n % 60 else f"every {n // 60}h"
    if art == "cron":
        return str(z.get("cron") or "").strip()
    raise ValueError("Unbekannte Zeit-Art")


async def plan_job(data: dict, broadcast=None) -> dict:
    """Aufbereiteten Auftrag speichern (Zeitplan) oder sofort starten."""
    import asyncio
    from . import scheduler
    sched = schedule_of(data.get("zeit") or {})
    job = {"name": str(data.get("titel") or "Auftrag")[:80], "prompt": str(data.get("auftrag") or "").strip(),
           "deliver": data.get("deliver") or "dashboard", "only_changes": bool(data.get("nur_aenderungen")), "agent": data.get("agent") or ""}
    if not job["prompt"]:
        raise ValueError("Der Auftrag ist leer")
    if not sched:
        job["id"] = "sofort-" + uuid.uuid4().hex[:6]
        asyncio.create_task(scheduler.run_job(job, broadcast))
        store.log(f"Auftrag „{job['name']}“ sofort gestartet")
        return {"ok": True, "when": "jetzt"}
    nr = scheduler.next_run(sched, time.time())
    if nr is None:
        raise ValueError("Dieser Zeitpunkt liegt in der Vergangenheit oder ist ungültig")
    jid = store.job_save({**job, "schedule": sched, "next_run": nr})
    store.log(f"Auftrag „{job['name']}“ geplant: {sched}")
    return {"ok": True, "id": jid, "schedule": sched, "next_run": nr}



# ------------------------------------------------------------------ Abgleich mit Notion (in beide Richtungen)
NOTION_API = "https://api.notion.com/v1"
HTTP_TRANSPORT = None  # nur für Tests
SYNC = {"running": False, "last": 0.0, "msg": ""}


def notion_conf() -> dict:
    from .config import settings
    return settings.get("notizen.notion") or {}


def notion_token() -> str:
    from . import vault
    from .config import settings
    return vault._value("Notion") or settings.secret("notion_token") or ""


def page_id(ref: str) -> str:
    """Notion-Link oder ID → ID mit Bindestrichen."""
    m = re.findall(r"[0-9a-fA-F]{32}|[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}", ref or "")
    if not m:
        return ""
    h = m[-1].replace("-", "").lower()
    return f"{h[:8]}-{h[8:12]}-{h[12:16]}-{h[16:20]}-{h[20:]}"


def _rt(text: str) -> list:
    return [{"type": "text", "text": {"content": text[i:i + 1900]}} for i in range(0, len(text), 1900)] or [{"type": "text", "text": {"content": ""}}]


def to_blocks(text: str) -> list:
    out = []
    for line in (text or "").splitlines():
        if not line.strip():
            continue
        m = re.match(r"^(#{1,3})\s+(.*)", line)
        if m:
            kind = f"heading_{len(m.group(1))}"
            out.append({"object": "block", "type": kind, kind: {"rich_text": _rt(m.group(2))}})
        elif re.match(r"^\s*[-*•]\s+", line):
            out.append({"object": "block", "type": "bulleted_list_item", "bulleted_list_item": {"rich_text": _rt(re.sub(r"^\s*[-*•]\s+", "", line))}})
        elif re.match(r"^\s*\[( |x)\]\s+", line, re.I):
            out.append({"object": "block", "type": "to_do", "to_do": {"rich_text": _rt(re.sub(r"^\s*\[( |x)\]\s+", "", line, flags=re.I)),
                                                                       "checked": "[x]" in line.lower()[:6]}})
        else:
            out.append({"object": "block", "type": "paragraph", "paragraph": {"rich_text": _rt(line)}})
    return out


def from_blocks(blocks: list) -> str:
    lines = []
    for b in blocks:
        t = b.get("type", "")
        rt = (b.get(t) or {}).get("rich_text") or []
        txt = "".join(x.get("plain_text") or (x.get("text") or {}).get("content", "") for x in rt)
        if t.startswith("heading_"):
            lines.append("#" * int(t[-1]) + " " + txt)
        elif t in ("bulleted_list_item", "numbered_list_item"):
            lines.append("- " + txt)
        elif t == "to_do":
            lines.append(("[x] " if (b.get("to_do") or {}).get("checked") else "[ ] ") + txt)
        elif t in ("paragraph", "quote", "callout", "code"):
            lines.append(txt)
    return "\n".join(lines)


def _iso(ts: str) -> float:
    try:
        return datetime.fromisoformat(ts.replace("Z", "+00:00")).timestamp()
    except Exception:
        return 0.0


class _Notion:
    def __init__(self, token: str):
        import httpx
        kw = {"transport": HTTP_TRANSPORT} if HTTP_TRANSPORT else {}
        self.c = httpx.AsyncClient(timeout=30, headers={"Authorization": f"Bearer {token}", "Notion-Version": "2022-06-28",
                                                        "User-Agent": "Flexano"}, **kw)

    async def req(self, method: str, path: str, **kw) -> dict:
        r = await self.c.request(method, NOTION_API + path, **kw)
        if r.status_code == 401:
            raise RuntimeError("Der Notion-Schlüssel ist ungültig.")
        if r.status_code == 404 and path.startswith("/blocks/") and "children" in path:
            raise RuntimeError("Notion findet die Seite nicht – hast du die Seite mit deiner Integration geteilt („…“ → Verbindungen)?")
        if r.status_code >= 400:
            raise RuntimeError(f"Notion meldet {r.status_code}: {r.text[:200]}")
        return r.json() if r.content else {}

    async def children(self, bid: str) -> list:
        out, cur = [], None
        for _ in range(20):
            j = await self.req("GET", f"/blocks/{bid}/children", params={"page_size": 100, **({"start_cursor": cur} if cur else {})})
            out += j.get("results") or []
            cur = j.get("next_cursor")
            if not j.get("has_more") or not cur:
                break
        return out

    async def put_text(self, pid: str, text: str):
        for b in await self.children(pid):  # Inhalt ersetzen (Unterseiten nie anfassen)
            if b.get("type") != "child_page":
                await self.req("DELETE", f"/blocks/{b['id']}")
        blocks = to_blocks(text)
        for i in range(0, len(blocks), 100):
            await self.req("PATCH", f"/blocks/{pid}/children", json={"children": blocks[i:i + 100]})

    async def close(self):
        await self.c.aclose()


async def notion_sync() -> dict:
    """Notizen ↔ Notion: Neues hoch, Geändertes in beide Richtungen, neue Notion-Seiten unter der Startseite werden Notizen.
    Private Notizen werden NIE hochgeladen (außer der Nutzer schaltet es pro Notiz ausdrücklich ein)."""
    conf = notion_conf()
    parent = page_id(conf.get("parent", ""))
    token = notion_token()
    if not conf.get("enabled") or not parent or not token:
        return {"ok": False, "msg": "Notion-Abgleich ist nicht eingerichtet (Schlüssel + Startseite)."}
    if SYNC["running"]:
        return {"ok": False, "msg": "Läuft schon."}
    SYNC["running"] = True
    up = down = new = 0
    n = _Notion(token)
    try:
        known = {x.get("notion_id") for x in all_notes() if x.get("notion_id")}
        for note in all_notes():
            if not note.get("notion"):
                continue
            nid = note.get("notion_id")
            if not nid:  # neu → hochladen
                j = await n.req("POST", "/pages", json={"parent": {"page_id": parent},
                                                         "properties": {"title": {"title": _rt(note["title"])}}, "children": to_blocks(note["text"])[:100]})
                save({"id": note["id"], "notion_id": j["id"], "notion_synced": time.time(), "_ts": note["updated"]})
                known.add(j["id"])
                up += 1
                continue
            pg = await n.req("GET", f"/pages/{nid}")
            if pg.get("archived") or pg.get("in_trash"):
                save({"id": note["id"], "notion": False, "notion_id": "", "_ts": note["updated"]})  # in Notion gelöscht → nicht mehr abgleichen
                continue
            remote_ts = _iso(pg.get("last_edited_time", ""))
            synced = float(note.get("notion_synced") or 0)
            local_changed = bool(note.get("dirty"))
            remote_changed = remote_ts > synced + 60  # Notion rundet auf die Minute
            del synced
            if local_changed:  # bei beidseitiger Änderung gewinnt die eigene Notiz (Notion-Stand bleibt im Verlauf von Notion)
                await n.req("PATCH", f"/pages/{nid}", json={"properties": {"title": {"title": _rt(note["title"])}}})
                await n.put_text(nid, note["text"])
                save({"id": note["id"], "notion_synced": time.time(), "_ts": note["updated"]})
                up += 1
            elif remote_changed:
                title = "".join(x.get("plain_text", "") for x in (((pg.get("properties") or {}).get("title") or {}).get("title") or [])) or note["title"]
                text = from_blocks(await n.children(nid))
                save({"id": note["id"], "title": title, "text": text, "notion_synced": time.time() + 1, "_ts": time.time()})
                down += 1
        for b in await n.children(parent):  # neue Seiten in Notion → neue Notizen
            if b.get("type") == "child_page" and b["id"] not in known:
                text = from_blocks(await n.children(b["id"]))
                save({"title": (b.get("child_page") or {}).get("title") or "Notion", "text": text, "ki": "bedarf", "notion": True,
                      "notion_id": b["id"], "notion_synced": time.time() + 1, "_ts": time.time()})
                new += 1
        msg = f"Notion: {up} hochgeladen, {down} aus Notion übernommen, {new} neu"
        store.log(msg)
        SYNC.update(last=time.time(), msg=msg)
        return {"ok": True, "up": up, "down": down, "new": new, "msg": msg}
    except Exception as e:
        SYNC.update(last=time.time(), msg=f"Fehler: {e}")
        store.log(f"Notion-Abgleich: {e}", "warn")
        return {"ok": False, "msg": str(e)}
    finally:
        SYNC["running"] = False
        await n.close()


def sync_due(now: float | None = None) -> bool:
    c = notion_conf()
    if not c.get("enabled") or SYNC["running"]:
        return False
    return (now or time.time()) - SYNC["last"] >= max(5, int(c.get("interval") or 15)) * 60
