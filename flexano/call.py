"""Anrufe: Flexano ruft dich an – oder du rufst Flexano an.

Telegram, Signal & Co. erlauben Bots keine echten Anrufe. Darum klingelt Flexano über ALLE eingerichteten Wege
(Dashboard mit Klingelton, Push, Telegram mit „Annehmen“-Knopf, ntfy, Discord …). Ein Tipp auf den Link öffnet die
Anruf-Seite (im Browser, auch am Handy) – dort redet ihr ganz normal, freihändig, mit Dazwischenreden.
Der Link enthält einen Einmal-Schlüssel (15 Minuten gültig), damit du ohne Passwort reinkommst.
"""
from __future__ import annotations
from .fehler import swallowed

import secrets
import time

from .config import settings
from . import store

CALLS: dict[str, dict] = {}
TTL = 15 * 60


def base_url() -> tuple[str, str]:
    """Beste Adresse für den Link – und ein Hinweis, falls sie nur am PC funktioniert."""
    from . import remote
    try:
        st = remote.status()
    except Exception:
        st = {}
    if st.get("tunnel_url"):
        return st["tunnel_url"].rstrip("/"), ""
    if st.get("lan") and st.get("lan_url"):
        return st["lan_url"].rstrip("/"), "Der Link geht nur im selben WLAN wie dein PC. Für unterwegs: Einstellungen → Fernzugriff → „Von überall“."
    port = settings.get("server.port") or 8765
    return f"http://localhost:{port}", "Fernzugriff ist aus – der Link geht nur an diesem PC. Fürs Handy: Einstellungen → Fernzugriff einschalten."


def _clean():
    for k in [k for k, v in CALLS.items() if time.time() - v["ts"] > TTL]:
        CALLS.pop(k, None)


async def start(reason: str, source: str = "", incoming: bool = False, ring: bool = False) -> dict:
    """Neuen Anruf vorbereiten. ring=True: Flexano klingelt auf allen Wegen."""
    _clean()
    cid, tok = secrets.token_urlsafe(6), secrets.token_urlsafe(18)
    base, hint = base_url()
    CALLS[cid] = {"id": cid, "token": tok, "reason": (reason or "").strip()[:400], "ts": time.time(), "source": source,
                  "incoming": incoming, "state": "klingelt", "session": ""}
    url = f"{base}/anruf/{cid}?t={tok}"
    store.log(f"Anruf {'von dir' if incoming else 'an dich'} vorbereitet ({source or 'Flexano'}): {reason[:80]}")
    if ring:
        await _ring(CALLS[cid], url, hint)
    return {"id": cid, "url": url, "hint": hint}


async def _ring(c: dict, url: str, hint: str):
    from . import push, telegram, channels
    title = "📞 Flexano ruft an"
    text = c["reason"] or "Ich möchte kurz mit dir sprechen."
    if push.BROADCAST:  # Dashboard: Klingel-Fenster mit Ton
        await push.BROADCAST({"type": "call", "id": c["id"], "reason": text, "url": f"/anruf/{c['id']}?t={c['token']}"})
    if not push.watching():  # PC-Meldung, falls du nicht hinschaust
        await push.send(title, text, "call", phone=False)
    # Handy: Telegram mit Knopf, andere Kanäle mit Link
    if settings.get("telegram.enabled") and (settings.get("telegram.notify_chat") or settings.get("telegram.allowed_users")):
        chat = settings.get("telegram.notify_chat") or settings.get("telegram.allowed_users")[0]
        await telegram.send_call_button(int(chat), f"{title}\n{text}", {"url": url, "hint": hint})
    others = [ch for ch in (settings.get("channels.notify") or []) if ch != "telegram" and (settings.get(f"channels.{ch}") or {}).get("enabled")]
    for ch in others:
        try:
            await channels.notify(f"{title}\n{text}\n\nAnnehmen: {url}" + (f"\n({hint})" if hint else ""), ch)
        except Exception:
            swallowed()


def check(cid: str, tok: str) -> dict | None:
    _clean()
    c = CALLS.get(cid)
    return c if c and secrets.compare_digest(c["token"], tok or "") else None


def info(cid: str) -> dict | None:
    c = CALLS.get(cid)
    return {k: c[k] for k in ("id", "reason", "incoming", "state", "session")} if c else None


def update(cid: str, **kw):
    if cid in CALLS:
        CALLS[cid].update(kw)
        if kw.get("state") == "beendet":
            store.log(f"Anruf beendet ({cid})")
