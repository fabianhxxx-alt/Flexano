"""Plan & Regeln: Du sagst Flexano, WIE es arbeiten soll (Regeln) und WAS es tun soll (Arbeitsplan).

Regeln   – wie Flexano antwortet, wann es dir schreiben darf, was es nie tun soll. Gelten IMMER (jeder Chat, jede Automatik).
Plan     – z. B. der Tagesplan. Kommt von hier, aus Notion (oder jeder anderen verbundenen App), aus einer Datei oder einer
           Webseite. Flexano schaut regelmäßig hinein, erledigt Fälliges, merkt sich Erledigtes und meldet sich nur so oft,
           wie du willst (z. B. nur bei Kritischem).
"""
from __future__ import annotations

import hashlib
import json
import re
import time
from datetime import datetime
from pathlib import Path

from .config import DATA, settings
from . import store

RULES = DATA / "memory" / "REGELN.md"
PLAN = DATA / "memory" / "ARBEITSPLAN.md"
STATE = DATA / "memory" / "plan_stand.json"
LEVELS = ["nein", "info", "wichtig", "kritisch"]
NOTIFY_MIN = {"alles": "info", "wichtig": "wichtig", "kritisch": "kritisch", "nie": None}
RUN = {"running": False}

RULES_TEMPLATE = """## Wie du antwortest
- (z. B. kurz und auf den Punkt, duzen, Listen statt langer Texte)

## Wann du mir Nachrichten schickst
- (z. B. nur wenn etwas kritisch ist – nicht zwischen 22 und 7 Uhr)

## Was du nie tust
- (z. B. nie ohne Rückfrage E-Mails verschicken oder Termine absagen)
"""


def _read(p: Path) -> str:
    try:
        return p.read_text("utf-8")
    except Exception:
        return ""


def rules_text() -> str:
    """Nur das, was der Nutzer wirklich geschrieben hat (ohne die Platzhalter der Vorlage)."""
    lines = [l for l in _read(RULES).splitlines() if l.strip() and not re.match(r"^\s*-\s*\(z\. B\..*\)\s*$", l)]
    body = [l for l in lines if not l.startswith("#")]
    return "\n".join(lines).strip() if body else ""


def get() -> dict:
    return {"rules": _read(RULES) or RULES_TEMPLATE, "plan": _read(PLAN), "settings": settings.get("plan") or {}}


def save(rules: str | None = None, plan: str | None = None):
    for p, txt in ((RULES, rules), (PLAN, plan)):
        if txt is not None:
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(txt[:50_000], "utf-8")


def state() -> dict:
    try:
        s = json.loads(STATE.read_text("utf-8"))
    except Exception:
        s = {}
    today = datetime.now().strftime("%Y-%m-%d")
    if s.get("day") != today:  # neuer Tag → Erledigtes zurücksetzen, Protokoll behalten
        s = {"day": today, "done": [], "log": (s.get("log") or [])[-30:]}
    return s


def _save_state(s: dict):
    STATE.parent.mkdir(parents=True, exist_ok=True)
    STATE.write_text(json.dumps(s, ensure_ascii=False, indent=1), "utf-8")


async def _plan_source() -> tuple[str, str]:
    """(Plantext, Hinweis für die KI). Bei Apps liest die KI den Plan selbst mit den Werkzeugen der App."""
    c = settings.get("plan") or {}
    src, where = c.get("source") or "lokal", (c.get("where") or "").strip()
    if src == "datei" and where:
        return _read(Path(where).expanduser())[:20_000], f"(aus der Datei {where})"
    if src == "url" and where:
        from .tools import TOOLS
        return (await TOOLS["web_fetch"].fn({"url": where, "max_chars": 20_000}, None)), f"(von {where})"
    if src == "app" and c.get("app"):
        return "", (f"Der Plan steht in der App „{c['app']}“{f' unter: {where}' if where else ''}. Lies ihn ZUERST mit den Werkzeugen "
                    f"dieser App (mcp__{c['app']}__…) – er kann sich jederzeit geändert haben.")
    return _read(PLAN)[:20_000], ""


def due(now: float | None = None) -> bool:
    c = settings.get("plan") or {}
    if not c.get("enabled") or RUN["running"]:
        return False
    now = now or time.time()
    iv = max(5, int(float(c.get("interval", 30) or 30)))
    if now - float(c.get("last", 0) or 0) < iv * 60:
        return False
    a, b = int(c.get("quiet_from", 22) or 0), int(c.get("quiet_to", 7) or 0)
    h = datetime.fromtimestamp(now).hour
    quiet = (a <= h or h < b) if a > b else (a <= h < b)
    return not quiet


def should_notify(level: str) -> bool:
    need = NOTIFY_MIN.get((settings.get("plan") or {}).get("notify") or "kritisch")
    if need is None or level not in LEVELS:
        return False
    return LEVELS.index(level) >= LEVELS.index(need) and level != "nein"


async def check(broadcast=None, force: bool = False) -> dict:
    """Einmal in den Plan schauen und erledigen, was fällig ist."""
    if RUN["running"]:
        return {"ok": False, "text": "Läuft schon."}
    RUN["running"] = True
    settings.set("plan.last", time.time())
    try:
        from .agent import Agent, extract_json_objects
        c = settings.get("plan") or {}
        text, hint = await _plan_source()
        if not text.strip() and not hint:
            return {"ok": False, "text": "Der Plan ist leer."}
        st = state()
        h = hashlib.sha256((text or hint).encode()).hexdigest()[:16]
        changed = h != c.get("last_hash")
        settings.set("plan.last_hash", h)
        task = (f"[Du arbeitest selbstständig nach dem Arbeitsplan des Nutzers. Er ist gerade NICHT am Gerät. Jetzt: "
                f"{datetime.now().strftime('%A, %d.%m.%Y %H:%M')}.]\n"
                + (f"{hint}\n" if hint else "")
                + (f"\nARBEITSPLAN {'(hat sich seit dem letzten Mal GEÄNDERT) ' if changed else ''}:\n{text}\n" if text else "")
                + f"\nHeute schon erledigt: {', '.join(st['done']) or 'noch nichts'}.\n"
                "Erledige jetzt, was laut Plan fällig ist und was du selbst erledigen kannst. Nichts doppelt machen. Nicht nachfragen – "
                "riskante Aktionen werden wie immer freigegeben oder abgelehnt. Bei Unklarem: lieber auslassen und als offen notieren.\n"
                + ("Hake Erledigtes in der App im Plan ab, wenn das möglich ist.\n" if c.get("check_off") and c.get("source") == "app" else "")
                + "Antworte am Ende NUR mit JSON: {\"erledigt\": [\"kurz, was du gerade erledigt hast\"], \"offen\": [\"was noch ansteht\"], "
                  "\"melden\": \"nein\"|\"info\"|\"wichtig\"|\"kritisch\", \"nachricht\": \"was der Nutzer wissen muss (kurz)\"}. "
                  "„kritisch“ nur, wenn der Nutzer wirklich sofort etwas wissen oder tun muss.")
        sid = store.new_session(title="📋 Arbeitsplan", source="plan")

        async def emit(ev):
            if broadcast and ev.get("type") in ("approval",):
                await broadcast(ev)
        answer = await Agent(emit, source="plan").run(task, sid)
        objs = extract_json_objects(answer or "")
        j = objs[-1] if objs and isinstance(objs[-1], dict) else {"erledigt": [], "offen": [], "melden": "info", "nachricht": answer[:500]}
        done = [str(x)[:200] for x in (j.get("erledigt") or []) if str(x).strip()]
        level = str(j.get("melden") or "nein").lower()
        level = level if level in LEVELS else "info"
        msg = str(j.get("nachricht") or "").strip()
        st["done"] = (st["done"] + done)[-100:]
        st["log"] = (st.get("log") or []) + [{"ts": time.time(), "done": done, "open": [str(x)[:200] for x in (j.get("offen") or [])][:20],
                                               "level": level, "msg": msg[:600]}]
        st["log"] = st["log"][-30:]
        _save_state(st)
        if not done and level == "nein":
            store.delete_session(sid)  # stille Durchläufe nicht im Verlauf sammeln
        notified = False
        if msg and (should_notify(level) or force):
            from . import channels
            icon = {"kritisch": "🚨", "wichtig": "❗", "info": "📋"}.get(level, "📋")
            await channels.deliver(f"{icon} Arbeitsplan", msg, c.get("target") or "alle" if level == "kritisch" else c.get("target") or "dashboard",
                                   sid, broadcast)
            notified = True
        store.log(f"Arbeitsplan: {len(done)} erledigt, melden={level}{' (gesendet)' if notified else ''}")
        return {"ok": True, "done": done, "level": level, "msg": msg, "notified": notified}
    except Exception as e:
        store.log(f"Arbeitsplan: Fehler {e}", "error")
        return {"ok": False, "text": str(e)}
    finally:
        RUN["running"] = False
