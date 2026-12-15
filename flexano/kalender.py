"""Kalender: Termine des Nutzers + alles, was Flexano automatisch macht.

Flexano kennt die nächsten Termine (stehen in seiner Anweisung), erinnert rechtzeitig,
und geplante Automatik-Aufgaben pausieren während Einträgen mit „Automatik pausieren“ (z. B. Urlaub).
"""
from __future__ import annotations
from .fehler import swallowed

import time
import uuid
from datetime import datetime, timedelta

from . import store
from .config import settings

store.q("""CREATE TABLE IF NOT EXISTS events(id TEXT PRIMARY KEY, title TEXT, start REAL, end REAL, all_day INTEGER, notes TEXT,
           kind TEXT, remind_min INTEGER, repeat TEXT, pause_auto INTEGER, source TEXT, created REAL, reminded REAL)""")

KINDS = {"termin": "Termin", "erinnerung": "Erinnerung", "urlaub": "Urlaub / frei", "fokus": "Fokus-Zeit", "geburtstag": "Geburtstag", "aufgabe": "Aufgabe"}


def _ts(v) -> float:
    if isinstance(v, (int, float)):
        return float(v)
    v = str(v).strip().replace("T", " ")
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d", "%d.%m.%Y %H:%M", "%d.%m.%Y"):
        try:
            return datetime.strptime(v[:19] if "%S" in fmt else v[:16] if "%M" in fmt else v[:10], fmt).timestamp()
        except Exception:
            swallowed()
    raise ValueError(f"Datum nicht verstanden: {v} (Format: 2026-11-05 14:30)")


def save(ev: dict) -> dict:
    eid = ev.get("id") or uuid.uuid4().hex[:10]
    start = _ts(ev["start"])
    if not ev.get("id"):  # gleichen Termin nicht doppelt anlegen
        dup = store.q("SELECT id FROM events WHERE lower(title)=lower(?) AND abs(start-?) < 60", (str(ev.get("title") or "Termin")[:200], start), one=True)
        if dup:  # vorhandenen Eintrag ergänzen statt überschreiben
            eid = dup["id"]
            old = get(eid) or {}
            ev = {**old, **{k: v for k, v in ev.items() if v not in (None, "") and k not in ("id",)}}
            ev["title"] = old.get("title") or ev.get("title")
    all_day = 1 if ev.get("all_day") else 0
    end = _ts(ev["end"]) if ev.get("end") else (start + 86400 - 1 if all_day else start + 3600)
    if end < start:
        end = start + 3600
    row = (str(ev.get("title") or "Termin")[:200], start, end, all_day, str(ev.get("notes") or "")[:4000], ev.get("kind") or "termin",
           int(ev.get("remind_min") if ev.get("remind_min") not in (None, "") else (15 if not all_day else 0)),
           ev.get("repeat") or "", 1 if ev.get("pause_auto") else 0, ev.get("source") or "user")
    if store.q("SELECT id FROM events WHERE id=?", (eid,), one=True):
        store.q("UPDATE events SET title=?, start=?, end=?, all_day=?, notes=?, kind=?, remind_min=?, repeat=?, pause_auto=?, source=?, reminded=0 WHERE id=?", (*row, eid))
    else:
        store.q("INSERT INTO events(title,start,end,all_day,notes,kind,remind_min,repeat,pause_auto,source,id,created,reminded) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,0)",
                (*row, eid, time.time()))
    return get(eid)


def get(eid: str) -> dict | None:
    return store.q("SELECT * FROM events WHERE id=?", (eid,), one=True)


def delete(eid: str):
    store.q("DELETE FROM events WHERE id=?", (eid,))


def _shift(ts: float, rep: str, n: int) -> float:
    d = datetime.fromtimestamp(ts)
    if rep == "daily":
        d += timedelta(days=n)
    elif rep == "weekly":
        d += timedelta(weeks=n)
    elif rep == "monthly":
        m = d.month - 1 + n
        y, m = d.year + m // 12, m % 12 + 1
        try:
            d = d.replace(year=y, month=m)
        except ValueError:
            return 0
    elif rep == "yearly":
        try:
            d = d.replace(year=d.year + n)
        except ValueError:
            return 0
    return d.timestamp()


def between(a: float, b: float) -> list[dict]:
    """Alle Einträge im Zeitraum, Wiederholungen ausgerechnet."""
    out = []
    for e in store.q("SELECT * FROM events WHERE start <= ? AND (repeat != '' OR end >= ?)", (b, a)):
        dur = e["end"] - e["start"]
        if not e["repeat"]:
            out.append({**e, "occ": e["start"]})
            continue
        for n in range(0, 800):
            s = _shift(e["start"], e["repeat"], n)
            if not s or s > b:
                break
            if s + dur >= a:
                out.append({**e, "start": s, "end": s + dur, "occ": s})
    return sorted(out, key=lambda x: x["start"])


def jobs_between(a: float, b: float) -> list[dict]:
    """Geplante Automatik-Aufgaben als Kalender-Einträge (zum Anzeigen)."""
    from .scheduler import next_run
    out = []
    for j in store.jobs_all():
        if not j["enabled"]:
            continue
        t, n = a - 1, 0
        while n < 200:
            t = next_run(j["schedule"], t)
            if not t or t > b:
                break
            out.append({"id": "job-" + j["id"], "job": j["id"], "title": j["name"], "start": t, "end": t + 900, "kind": "automatik",
                        "notes": j["prompt"], "all_day": 0})
            n += 1
    return out


def free_slots(date: str, h0: int = 8, h1: int = 20, min_minutes: int = 30) -> list[tuple[float, float]]:
    """Freie Zeiten an einem Tag (zwischen h0 und h1 Uhr), ganztägige Einträge zählen nicht."""
    d = datetime.fromtimestamp(_ts(date))
    day0 = d.replace(hour=h0, minute=0, second=0).timestamp()
    day1 = d.replace(hour=h1, minute=0, second=0).timestamp()
    busy = sorted((e["start"], e["end"]) for e in between(day0, day1) if not e["all_day"])
    free, t = [], day0
    for s_, e_ in busy:
        if s_ > t + min_minutes * 60:
            free.append((t, min(s_, day1)))
        t = max(t, e_)
    if day1 > t + min_minutes * 60:
        free.append((t, day1))
    return free


def paused_now(ts: float | None = None) -> dict | None:
    ts = ts or time.time()
    for e in between(ts - 86400 * 2, ts + 1):
        if e["pause_auto"] and e["start"] <= ts <= e["end"]:
            return e
    return None


WT = ["Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"]
REP = {"daily": "täglich", "weekly": "wöchentlich", "monthly": "monatlich", "yearly": "jährlich"}


def fmt(e: dict) -> str:
    s = datetime.fromtimestamp(e["start"])
    when = WT[s.weekday()] + s.strftime(" %d.%m.%Y") + ("" if e["all_day"] else s.strftime(" %H:%M") + datetime.fromtimestamp(e["end"]).strftime("–%H:%M"))
    extra = (" (Automatik pausiert)" if e.get("pause_auto") else "") + (f" [{REP.get(e['repeat'], e['repeat'])}]" if e.get("repeat") else "")
    extra += f" · Erinnerung {e['remind_min']} Min. vorher" if e.get("remind_min") else ""
    return f"{when} · {e['title']} ({KINDS.get(e['kind'], e['kind'])}){extra}" + (f" – {e['notes'][:120]}" if e.get("notes") else "")


def upcoming_text(days: int = 3) -> str:
    now = time.time()
    evs = between(now, now + days * 86400)
    if not evs:
        return ""
    return "\n".join("- " + fmt(e) for e in evs[:12])


async def remind_loop_tick(broadcast):
    """Erinnerungen verschicken (wird vom Automatik-Takt aufgerufen)."""
    now = time.time()
    for e in between(now - 3600, now + 86400):
        if not e["remind_min"]:
            continue
        due = e["start"] - e["remind_min"] * 60
        key = f"{e['id']}@{int(e['occ'])}"
        if due <= now < e["start"] + 60 and key not in (settings.get("_cal_reminded") or []):
            done = (settings.get("_cal_reminded") or [])[-300:] + [key]
            settings.set("_cal_reminded", done)
            from . import channels
            mins = max(0, int((e["start"] - now) / 60))
            text = f"📅 {e['title']} – " + ("jetzt" if mins < 1 else f"in {mins} Minuten") + (f"\n{e['notes'][:300]}" if e.get("notes") else "")
            await channels.deliver("📅 Erinnerung", text, settings.get("calendar.remind_target") or "dashboard", "", broadcast)
