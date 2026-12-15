"""Push-Nachrichten: Flexano meldet sich, wenn es fertig ist oder dich braucht – am PC und aufs Handy.

- Am PC: Meldung im Browser (wenn das Dashboard offen ist) oder als System-Meldung.
- Aufs Handy: über die eingerichteten Kanäle (ntfy, Telegram, …).
- „Nur wenn ich weg bin“: Das Dashboard meldet, ob es gerade sichtbar ist. Schaust du gerade hin, kommt keine Push.
"""
from __future__ import annotations
from .fehler import swallowed

import asyncio
import time

from .config import settings
from . import store

PRESENCE: dict[str, dict] = {}  # Browser-Tab → {"visible": bool, "ts": Zeit}
BROADCAST = None  # wird vom Server gesetzt


def seen(client: str, visible: bool):
    PRESENCE[client] = {"visible": bool(visible), "ts": time.time()}
    for k in [k for k, v in PRESENCE.items() if time.time() - v["ts"] > 600]:
        PRESENCE.pop(k, None)


def dashboard_open() -> bool:
    return any(time.time() - v["ts"] < 75 for v in PRESENCE.values())


def watching() -> bool:
    """Schaut der Nutzer gerade aufs Dashboard?"""
    return any(v["visible"] and time.time() - v["ts"] < 75 for v in PRESENCE.values())


def conf() -> dict:
    return {"done": "weg", "need": True, "min_seconds": 15, "pc": True, "phone": True, **(settings.get("push") or {})}


async def send(title: str, text: str, kind: str = "info", session: str = "", phone: bool | None = None) -> str:
    """Eine Push-Nachricht verschicken. Gibt zurück, wohin sie ging."""
    c = conf()
    where = []
    if c.get("pc", True):
        if BROADCAST:
            await BROADCAST({"type": "push", "title": title, "text": text[:400], "kind": kind, "session": session})
        if dashboard_open():
            where.append("Dashboard")
        else:  # kein Dashboard offen → normale PC-Meldung
            try:
                from . import osapi
                if await asyncio.to_thread(osapi.notify, title, text[:300]):
                    where.append("PC")
            except Exception:
                swallowed()
    if c.get("phone", True) if phone is None else phone:
        from . import channels
        ready = [ch for ch in (settings.get("channels.notify") or [])
                 if (settings.get("telegram.enabled") if ch == "telegram" else (settings.get(f"channels.{ch}") or {}).get("enabled"))]
        if ready:
            r = await channels.notify(f"{title}\n\n{text}"[:3500])
            if r.startswith("Benachrichtigt"):
                where.append("Handy (" + r.split(":", 1)[1].strip() + ")")
    store.log(f"Push ({kind}): {title} → {', '.join(where) or 'nirgends'}")
    return ", ".join(where)


async def run_done(answer: str, seconds: float, session: str, asked: bool = False):
    """Nach einer Antwort im Chat: Push, wenn gewünscht."""
    c = conf()
    if not asked:
        if c["done"] == "aus" or seconds < float(c.get("min_seconds") or 0):
            return
        if c["done"] == "weg" and watching():
            return
    title = (store.session_get(session) or {}).get("title") or "Gespräch"
    short = " ".join((answer or "").split())
    await send(f"✅ Fertig: {title[:60]}", short[:300] + ("…" if len(short) > 300 else ""), "asked" if asked else "done", session)


async def run_needs(ev: dict, session: str):
    """Flexano wartet auf dich (Erlaubnis oder Rückfrage)."""
    c = conf()
    if not c.get("need", True) or watching():
        return
    if ev["type"] == "approval":
        text = f"Darf ich das? ({ev.get('tool', '')}) – {str(ev.get('reason', ''))[:200]}"
    else:
        text = str(ev.get("question") or ev.get("text") or "Ich habe eine Rückfrage.")[:300]
    await send("✋ Flexano braucht dich", text, "need", session)
