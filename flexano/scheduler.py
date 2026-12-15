"""Zeitplan: Aufgaben automatisch ausführen (Cron, 'every 30m', 'at 2026-11-04 09:00')."""
from __future__ import annotations

import asyncio
import re
import time
from datetime import datetime, timedelta

from .config import settings
from . import store


def _field(spec: str, lo: int, hi: int) -> set[int]:
    out = set()
    for part in spec.split(","):
        step = 1
        if "/" in part:
            part, s = part.split("/")
            step = int(s)
        if part in ("*", ""):
            a, b = lo, hi
        elif "-" in part:
            a, b = map(int, part.split("-"))
        else:
            a = b = int(part)
        out.update(range(a, b + 1, step))
    return out


def next_run(schedule: str, after: float) -> float | None:
    s = (schedule or "").strip().lower()
    try:
        m = re.fullmatch(r"(?:every|alle)\s+(\d+)\s*(m|min|h|std|d|tag|tage)?", s)
        if m:
            n = int(m.group(1))
            unit = (m.group(2) or "m")[0]
            return after + n * {"m": 60, "h": 3600, "s": 3600, "d": 86400, "t": 86400}[unit]
        m = re.fullmatch(r"(?:at|am|um)\s+(.+)", s)
        if m:
            for fmt in ("%Y-%m-%d %H:%M", "%d.%m.%Y %H:%M", "%Y-%m-%dT%H:%M"):
                try:
                    t = datetime.strptime(m.group(1).strip(), fmt).timestamp()
                    return t if t > after else None
                except ValueError:
                    pass
            return None
        parts = s.split()
        if len(parts) != 5:
            return None
        mins, hours, days, months, wdays = (_field(parts[0], 0, 59), _field(parts[1], 0, 23), _field(parts[2], 1, 31),
                                            _field(parts[3], 1, 12), _field(parts[4], 0, 7))
        wdays = {0 if w == 7 else w for w in wdays}
        t = datetime.fromtimestamp(after).replace(second=0, microsecond=0) + timedelta(minutes=1)
        for _ in range(60 * 24 * 370):
            if (t.minute in mins and t.hour in hours and t.day in days and t.month in months
                    and ((t.weekday() + 1) % 7) in wdays):
                return t.timestamp()
            t += timedelta(minutes=1)
    except Exception:
        return None
    return None


async def run_job(job: dict, emit=None):
    from .agent import Agent
    from . import telegram
    prof = store.agent_get(job["agent"]) if job.get("agent") else None
    sid = store.new_session(title=f"⏰ {job['name']}", source="zeitplan", agent=job.get("agent") or "")

    async def _emit(ev):
        if emit and ev.get("type") in ("job_done", "learned", "approval"):
            await emit(ev)
    only = bool(job.get("only_changes"))
    last = (job.get("last_result") or "").strip()
    try:
        task = (f"[Automatisch geplante Aufgabe „{job['name']}“ – jetzt fällig. Der Nutzer liest dein Ergebnis später als Nachricht.]\n"
                f"Auftrag: {job['prompt']}\n\n"
                "Erledige den Auftrag. Ist es eine Erinnerung, schreib die Erinnerung direkt an den Nutzer (kurz, freundlich, z. B. "
                "„Zeit, ein Glas Wasser zu trinken! 💧“).")
        if last and not last.startswith("Fehler"):  # Gedächtnis: was beim letzten Mal herauskam
            when = time.strftime("%d.%m. %H:%M", time.localtime(job.get("last_run") or time.time()))
            task += f"\n\nDein Ergebnis beim letzten Mal ({when}) – zum Vergleichen, nicht einfach wiederholen:\n{last[:2500]}"
        if only:
            task += ("\n\nWICHTIG: Melde dich nur, wenn sich gegenüber dem letzten Mal etwas Wesentliches geändert hat. "
                     "Ist alles im Grunde gleich geblieben, antworte NUR mit dem Wort UNVERÄNDERT.")
        res = await Agent(_emit, source="zeitplan", profile=prof).run(task, sid)
    except Exception as e:
        res = f"Fehler: {e}"
    if only and last and res.strip().upper().strip(" .!").startswith("UNVERÄNDERT"):
        store.q("UPDATE jobs SET last_run=? WHERE id=?", (time.time(), job["id"]))  # altes Ergebnis bleibt der Vergleich
        store.delete_session(sid)  # stille Läufe nicht im Verlauf sammeln
        store.log(f"Zeitplan: '{job['name']}' – nichts Neues, keine Meldung")
        return res
    store.q("UPDATE jobs SET last_run=?, last_result=? WHERE id=?", (time.time(), res[:4000], job["id"]))
    from . import channels
    await channels.deliver(f"⏰ {job['name']}", res, job.get("deliver") or "dashboard", sid, emit)
    return res


async def loop(broadcast):
    while True:
        try:
            if settings.get("scheduler.enabled", True):
                now = time.time()
                for job in store.jobs_all():
                    if not job["enabled"]:
                        continue
                    if not job["next_run"]:
                        nr = next_run(job["schedule"], now)
                        store.q("UPDATE jobs SET next_run=? WHERE id=?", (nr, job["id"]))
                        continue
                    if job["next_run"] <= now:
                        from .kalender import paused_now
                        pz = paused_now(now)
                        if pz:  # Kalender sagt: gerade Pause (z. B. Urlaub) → nach der Pause weitermachen
                            nr = next_run(job["schedule"], pz["end"])
                            store.q("UPDATE jobs SET next_run=? WHERE id=?", (nr, job["id"]))
                            store.log(f"Zeitplan: '{job['name']}' pausiert wegen Kalender-Eintrag „{pz['title']}“")
                            continue
                        nr = next_run(job["schedule"], now)
                        store.q("UPDATE jobs SET next_run=?, enabled=? WHERE id=?", (nr, 1 if nr else 0, job["id"]))
                        store.log(f"Zeitplan: starte '{job['name']}'")
                        asyncio.create_task(run_job(job, broadcast))
        except Exception as e:
            store.log(f"Zeitplan-Fehler: {e}", "error")
        await asyncio.sleep(20)
