"""Chat-Kanäle außer Telegram: Discord, Slack, Matrix, E-Mail, ntfy, Signal.

Alle Kanäle teilen sich dieselbe Logik (Freigabe, Befehle, Gespräche, Erlaubnis-Fragen per Antwort „ja/immer/nein“).
"""
from __future__ import annotations
from .fehler import swallowed

import asyncio
import email
import email.header
import email.utils
import imaplib
import json
import re
import smtplib
import ssl
import time
import uuid
from email.mime.text import MIMEText

from .config import settings
from .i18n import t as _t
from . import providers, store

STATUS: dict[str, dict] = {}
_tasks: dict[str, asyncio.Task] = {}
_sessions: dict[tuple, str] = {}
_staerke: dict = {}
_regler: dict[tuple, int] = {}
_waiting: dict[tuple, str] = {}       # (kanal, chat) -> offene Erlaubnis-ID
_asking: dict = {}
_last_chat: dict[str, str] = {}       # kanal -> letzter Chat (für Benachrichtigungen)
CHANNELS = ["discord", "slack", "matrix", "email", "ntfy", "signal"]
LABELS = {"telegram": "Telegram", "discord": "Discord", "slack": "Slack", "matrix": "Matrix", "email": "E-Mail", "ntfy": "ntfy (Handy-Push)", "signal": "Signal"}


def conf(ch: str) -> dict:
    return settings.get(f"channels.{ch}") or {}


def _st(ch, **kw):
    STATUS.setdefault(ch, {"running": False, "error": "", "info": ""}).update(kw)


# ================================================================== Gemeinsame Logik
def _allowed(ch: str, user: str) -> bool:
    if ch == "ntfy" or ch.startswith("ext_"):
        return True  # ntfy: das geheime Thema schützt; Erweiterungs-Kanäle prüfen selbst
    return str(user) in [str(x) for x in conf(ch).get("allowed", [])]


def _add_pending(ch, user, name):
    pend = settings.get("channels.pending") or []
    if not any(p["channel"] == ch and str(p["id"]) == str(user) for p in pend):
        pend.append({"channel": ch, "id": str(user), "name": name, "ts": time.time()})
        settings.set("channels.pending", pend)


def want_voice_reply(spoke: bool) -> bool:
    """Mit Sprachnachricht antworten? (wenn_sprache = nur wenn du selbst gesprochen hast)"""
    m = settings.get("voice.channel_reply") or "wenn_sprache"
    return m == "immer" or (m == "wenn_sprache" and spoke)


async def voice_note(text: str) -> bytes:
    """Antwort als Sprachnachricht (OGG/Opus) – mit der besten verfügbaren Stimme."""
    from . import speech
    data, _ = await speech.speak(text[:2500])
    return await speech.to_ogg_opus(data)


async def handle(ch: str, chat: str, user: str, name: str, text: str, reply, images: list | None = None,
                 audio: tuple | None = None, reply_voice=None):
    from .agent import Agent, resolve_approval
    from .server import broadcast
    spoke = False
    if audio:  # Sprachnachricht → Text (mit dem besten verfügbaren Weg)
        if not _allowed(ch, user):
            audio = None
        else:
            try:
                from . import speech
                heard = await speech.transcribe(audio[0], audio[1])
                if heard:
                    await reply(f"🎤 „{heard}“")
                    text, spoke = ((text + "\n") if text else "") + heard, True
            except Exception as e:
                await reply(_t("Sprachnachricht konnte nicht erkannt werden: {e}", e=str(e)[:200]))
                return
    key = (ch, str(chat))
    if not _allowed(ch, user):
        _add_pending(ch, user, name)
        await reply("👋 " + _t("Du bist noch nicht freigeschaltet. Bitte im Flexano-Dashboard unter „Kanäle“ freigeben."))
        return
    _last_chat[ch] = str(chat)
    t = (text or "").strip()
    low = t.lower()
    if key in _waiting and low in ("ja", "j", "yes", "ok", "immer", "always", "nein", "n", "no"):
        aid = _waiting.pop(key)
        ok = low not in ("nein", "n", "no")
        resolve_approval(aid, ok, low in ("immer", "always"))
        await reply("✅ " + _t("Erlaubt.") if ok else "❌ " + _t("Abgelehnt."))
        return
    from .agent import QUESTIONS, resolve_question
    qid = _asking.get(key)
    if qid and qid in QUESTIONS and t:
        _asking.pop(key, None)
        resolve_question(qid, "" if low in ("überspringen", "skip") else t)
        await reply("✅ " + _t("Danke, ich mache weiter."))
        return
    from . import befehle
    cmd = befehle.parse(t)
    if befehle.unknown(t):
        await reply(_t("Den Befehl kenne ich nicht. /hilfe zeigt alle Befehle."))
        return
    if cmd or low == "hilfe":
        await befehle.run(*(cmd or ("hilfe", "")), key, {"sessions": _sessions, "regler": _regler, "staerke": _staerke}, reply, source=ch)
        return
    if low in ("anruf", "ruf mich an", "telefonieren"):
        await befehle.run("anruf", "", key, {"sessions": _sessions, "regler": _regler, "staerke": _staerke}, reply, source=ch)
        return
    if not t and not images:
        return
    sid = store.ensure_session(_sessions.get(key), source=ch)
    _sessions[key] = sid
    from .agent import ACTIVE_RUNS
    for run in ACTIVE_RUNS.values():
        if run.get("session") == sid and run.get("ctx") is not None and run["ctx"].depth == 0 and t:
            run["ctx"].inbox.append(t)
            await reply("📝 " + _t("Nehme ich gleich mit auf."))
            return

    async def emit(ev):
        if ev["type"] == "approval":
            _waiting[key] = ev["id"]
            await reply("🔐 " + _t("Darf ich das? ({tool})", tool=ev["tool"]) + f"\n{ev['reason'][:1500]}\n\n" + _t("Antworte mit „ja“, „immer“ oder „nein“."))
        elif ev["type"] == "question":
            _asking[key] = ev["id"]
            opts = "\n".join(f"{i + 1}. {o}" for i, o in enumerate(ev.get("options") or []))
            await reply(f"❓ {ev['question']}" + (f"\n{opts}\n\n" + _t("Antworte mit der Nummer oder eigenem Text.") if opts else ""))
        elif ev["type"] == "progress" and settings.get("chat.progress_channels"):
            await reply(ev["text"][:1500])
        elif ev["type"] == "plan":
            await reply("📋 " + _t("Plan:") + "\n" + "\n".join(f"{i + 1}. {s['goal']}" for i, s in enumerate(ev["steps"])))
        if ev["type"] in ("learned", "approval", "final"):
            await broadcast({**ev, "source": ch})

    answer = await Agent(emit, source=ch, regler=_regler.get(key), strength=_staerke.get(key), voice=spoke).run(t or "Was ist auf dem Bild?", sid, images=images)
    await reply(answer)
    if reply_voice and want_voice_reply(spoke) and answer and not answer.startswith("⚠️"):
        try:
            await reply_voice(await voice_note(answer))
        except Exception as e:
            store.log(f"{ch}: Sprachantwort ging nicht: {e}", "warn")


async def deliver(title: str, text: str, target: str, sid: str = "", broadcast=None):
    """Ergebnis einer automatischen Aufgabe zustellen: dashboard, alle, oder ein Kanal-Name."""
    if target in ("dashboard", "", None):
        if broadcast:
            await broadcast({"type": "job_done", "name": title, "text": text[:1500], "session": sid})
        try:
            from . import osapi
            await asyncio.to_thread(osapi.notify, title, text[:300])
        except Exception:
            swallowed()
        return
    if broadcast:
        await broadcast({"type": "job_done", "name": title, "text": text[:1500], "session": sid})
    await notify(f"{title}\n\n{text}", None if target == "alle" else target)


async def notify(text: str, channel: str | None = None) -> str:
    from . import telegram
    targets = [channel] if channel else (settings.get("channels.notify") or [])
    done, errs = [], []
    for ch in targets:
        try:
            if ch == "telegram":
                r = await telegram.notify(text)
                (done if r == _t("Auf Telegram geschickt.") else errs).append(f"telegram: {r}")
            elif ch in SENDERS and conf(ch).get("enabled"):
                await SENDERS[ch](None, text)
                done.append(ch)
            else:
                errs.append(f"{ch}: " + _t("nicht eingerichtet"))
        except Exception as e:
            errs.append(f"{ch}: {e}")
    if not done:
        return _t("Konnte nicht benachrichtigen –") + " " + ("; ".join(errs) or _t("kein Kanal eingestellt (Dashboard → Kanäle)"))
    return _t("Benachrichtigt über:") + " " + ", ".join(d.split(":")[0] for d in done)


def _chunks(text: str, n: int):
    text = text or "(leer)"
    return [text[i:i + n] for i in range(0, len(text), n)]


async def _supervise(ch: str, coro_fn):
    """Kanal am Laufen halten, bei Fehlern neu verbinden."""
    delay = 5
    while conf(ch).get("enabled"):
        try:
            _st(ch, running=True, error="")
            await coro_fn()
            delay = 5
        except asyncio.CancelledError:
            break
        except Exception as e:
            _st(ch, running=False, error=str(e)[:300])
            store.log(f"Kanal {ch}: {e}", "warn")
            await asyncio.sleep(delay)
            delay = min(delay * 2, 300)
    _st(ch, running=False)


# ================================================================== Discord
DISCORD_API = "https://discord.com/api/v10"


async def _discord():
    import websockets
    token = settings.secret("discord_bot_token")
    if not token:
        raise RuntimeError("Kein Discord-Token")
    hdr = {"Authorization": f"Bot {token}"}
    async with websockets.connect("wss://gateway.discord.gg/?v=10&encoding=json", max_size=2 ** 24) as ws:
        hello = json.loads(await ws.recv())
        interval = hello["d"]["heartbeat_interval"] / 1000
        seq = {"s": None}

        async def beat():
            while True:
                await asyncio.sleep(interval)
                await ws.send(json.dumps({"op": 1, "d": seq["s"]}))
        hb = asyncio.create_task(beat())
        await ws.send(json.dumps({"op": 2, "d": {"token": token, "intents": (1 << 9) | (1 << 12) | (1 << 15),
                                                 "properties": {"os": "linux", "browser": "flexano", "device": "flexano"}}}))
        me = {}
        try:
            async for raw in ws:
                ev = json.loads(raw)
                if ev.get("s") is not None:
                    seq["s"] = ev["s"]
                if ev["op"] in (7, 9):
                    raise RuntimeError("Discord verlangt Neuverbindung")
                if ev["op"] != 0:
                    continue
                if ev["t"] == "READY":
                    me = ev["d"]["user"]
                    app_id = (ev["d"].get("application") or {}).get("id") or me.get("id")
                    _st("discord", info="@" + me.get("username", ""))
                    _DISCORD.update(app_id=app_id, hdr=hdr)
                    asyncio.create_task(_safe(_discord_menu(app_id, hdr)))
                elif ev["t"] == "INTERACTION_CREATE" and ev["d"].get("type") == 2:
                    asyncio.create_task(_safe(_discord_slash(ev["d"], hdr)))
                elif ev["t"] == "MESSAGE_CREATE":
                    d = ev["d"]
                    if d["author"].get("bot"):
                        continue
                    is_dm = not d.get("guild_id")
                    mentioned = any(m["id"] == me.get("id") for m in d.get("mentions", []))
                    mode = conf("discord").get("respond_in_servers", "mention")
                    if not is_dm and not (mode == "all" or (mode == "mention" and mentioned)):
                        continue
                    text = re.sub(r"<@!?\d+>", "", d.get("content", "")).strip()
                    cid = d["channel_id"]
                    images = []
                    audio = None
                    for att in d.get("attachments", [])[:3]:
                        if (att.get("content_type") or "").startswith("audio/") and not audio:
                            try:
                                audio = ((await providers.http().get(att["url"])).content, att.get("filename") or "voice.ogg")
                            except Exception:
                                swallowed()
                        if (att.get("content_type") or "").startswith("image/"):
                            try:
                                import base64
                                r = await providers.http().get(att["url"])
                                images.append({"mime": att["content_type"], "data": base64.b64encode(r.content).decode()})
                            except Exception:
                                swallowed()

                    async def reply(msg, _cid=cid):
                        for c in _chunks(msg, 1900):
                            await providers.http().post(f"{DISCORD_API}/channels/{_cid}/messages", headers=hdr, json={"content": c})

                    async def reply_voice(ogg, _cid=cid):
                        await providers.http().post(f"{DISCORD_API}/channels/{_cid}/messages", headers=hdr, files={"files[0]": ("antwort.ogg", ogg, "audio/ogg")})
                    asyncio.create_task(_safe(handle("discord", cid, d["author"]["id"], d["author"].get("username", ""), text, reply, images or None,
                                                     audio=audio, reply_voice=reply_voice)))
        finally:
            hb.cancel()


_DISCORD: dict = {}  # zuletzt verbundener Discord-Bot (für neues Menü nach Sprachwechsel)


async def register_menus():
    """Menüs neu anmelden (z. B. nach Sprachwechsel)."""
    if _DISCORD.get("app_id"):
        await _discord_menu(_DISCORD["app_id"], _DISCORD["hdr"])


async def _discord_menu(app_id: str, hdr: dict):
    """Slash-Befehle bei Discord anmelden (nur wenn sich die Liste geändert hat – Discord begrenzt das)."""
    import hashlib
    from . import befehle
    from .i18n import t
    cmds = [{"name": "frag", "description": t("Flexano etwas fragen"), "type": 1,
             "options": [{"type": 3, "name": "text", "description": t("Deine Frage oder dein Auftrag"), "required": True}]}]
    for c, d, ch in befehle.COMMANDS:
        item = {"name": c, "description": t(d)[:100], "type": 1}
        if ch:
            item["options"] = [{"type": 3, "name": "wert", "description": t("Auswählen"), "required": False,
                                "choices": [{"name": t(label)[:100], "value": v} for v, label in ch]}]
        cmds.append(item)
    h = hashlib.sha1(json.dumps(cmds, sort_keys=True).encode()).hexdigest()[:12]
    if conf("discord").get("_menu") == h:
        return
    r = await providers.http().put(f"{DISCORD_API}/applications/{app_id}/commands", headers=hdr, json=cmds)
    if r.status_code < 300:
        c = conf("discord")
        c["_menu"] = h
        settings.set("channels.discord", c)
    else:
        store.log(f"Discord-Befehle: {r.status_code} {r.text[:200]}", "warn")


async def _discord_slash(d: dict, hdr: dict):
    """Ein Slash-Befehl wurde benutzt → sofort „denkt nach …“ zeigen, dann antworten."""
    http = providers.http()
    await http.post(f"{DISCORD_API}/interactions/{d['id']}/{d['token']}/callback", json={"type": 5})
    data = d.get("data") or {}
    user = (d.get("member") or {}).get("user") or d.get("user") or {}
    opt = {o["name"]: o.get("value") for o in data.get("options") or []}
    text = str(opt.get("text") or "") if data.get("name") == "frag" else f"/{data.get('name')} {opt.get('wert') or ''}".strip()
    app_id, tok = d["application_id"], d["token"]
    first = {"done": False}

    async def reply(msg):
        for c in _chunks(msg, 1900):
            if not first["done"]:  # die „denkt nach …“-Nachricht ersetzen
                first["done"] = True
                await http.patch(f"{DISCORD_API}/webhooks/{app_id}/{tok}/messages/@original", json={"content": c})
            else:
                await http.post(f"{DISCORD_API}/webhooks/{app_id}/{tok}", json={"content": c})
    await handle("discord", d.get("channel_id") or (d.get("channel") or {}).get("id"), user.get("id", ""), user.get("username", ""), text, reply)


async def _discord_send(chat, text):
    token = settings.secret("discord_bot_token")
    hdr = {"Authorization": f"Bot {token}"}
    if not chat:
        uid = (conf("discord").get("allowed") or [None])[0]
        if not uid:
            raise RuntimeError(_t("kein freigegebener Discord-Nutzer"))
        r = await providers.http().post(f"{DISCORD_API}/users/@me/channels", headers=hdr, json={"recipient_id": str(uid)})
        chat = r.json()["id"]
    for c in _chunks(text, 1900):
        await providers.http().post(f"{DISCORD_API}/channels/{chat}/messages", headers=hdr, json={"content": c})


# ================================================================== Slack (Socket Mode – kein öffentlicher Server nötig)
async def _slack():
    import websockets
    app, bot = settings.secret("slack_app_token"), settings.secret("slack_bot_token")
    if not app or not bot:
        raise RuntimeError(_t("Slack braucht App-Token (xapp-) und Bot-Token (xoxb-)"))
    r = (await providers.http().post("https://slack.com/api/apps.connections.open", headers={"Authorization": f"Bearer {app}"})).json()
    if not r.get("ok"):
        raise RuntimeError(r.get("error"))
    _st("slack", info="verbunden")
    async with websockets.connect(r["url"], max_size=2 ** 24) as ws:
        async for raw in ws:
            msg = json.loads(raw)
            if msg.get("envelope_id"):
                await ws.send(json.dumps({"envelope_id": msg["envelope_id"]}))
            if msg.get("type") == "disconnect":
                raise RuntimeError("Slack trennt – verbinde neu")
            ev = (msg.get("payload") or {}).get("event") or {}
            if msg.get("type") != "events_api" or ev.get("bot_id") or ev.get("subtype"):
                continue
            if ev.get("type") == "app_mention" or (ev.get("type") == "message" and ev.get("channel_type") == "im"):
                text = re.sub(r"<@[A-Z0-9]+>", "", ev.get("text", "")).strip()
                ch_id = ev["channel"]

                async def reply(m, _c=ch_id):
                    for c in _chunks(m, 3500):
                        await providers.http().post("https://slack.com/api/chat.postMessage", headers={"Authorization": f"Bearer {bot}"},
                                                    json={"channel": _c, "text": c})
                asyncio.create_task(_safe(handle("slack", ch_id, ev.get("user", ""), ev.get("user", ""), text, reply)))


async def _slack_send(chat, text):
    bot = settings.secret("slack_bot_token")
    h = {"Authorization": f"Bearer {bot}"}
    if not chat:
        uid = (conf("slack").get("allowed") or [None])[0]
        if not uid:
            raise RuntimeError(_t("kein freigegebener Slack-Nutzer"))
        chat = (await providers.http().post("https://slack.com/api/conversations.open", headers=h, json={"users": uid})).json()["channel"]["id"]
    for c in _chunks(text, 3500):
        await providers.http().post("https://slack.com/api/chat.postMessage", headers=h, json={"channel": chat, "text": c})


# ================================================================== Matrix (Element)
async def _matrix():
    c = conf("matrix")
    hs, tok = c.get("homeserver", "").rstrip("/"), settings.secret("matrix_access_token")
    if not hs or not tok:
        raise RuntimeError(_t("Matrix braucht Homeserver und Access-Token"))
    h = {"Authorization": f"Bearer {tok}"}
    http = providers.http()
    me = (await http.get(f"{hs}/_matrix/client/v3/account/whoami", headers=h)).json().get("user_id")
    if not me:
        raise RuntimeError(_t("Matrix-Token ungültig"))
    _st("matrix", info=me)
    since = (await http.get(f"{hs}/_matrix/client/v3/sync", headers=h, params={"timeout": 0})).json().get("next_batch")
    while conf("matrix").get("enabled"):
        r = await http.get(f"{hs}/_matrix/client/v3/sync", headers=h, params={"since": since, "timeout": 30000}, timeout=60)
        data = r.json()
        since = data.get("next_batch", since)
        rooms = data.get("rooms", {})
        for room in rooms.get("invite", {}):
            await http.post(f"{hs}/_matrix/client/v3/join/{room}", headers=h, json={})
        for room, rd in rooms.get("join", {}).items():
            for ev in rd.get("timeline", {}).get("events", []):
                if ev.get("type") != "m.room.message" or ev.get("sender") == me:
                    continue
                cont = ev.get("content", {})
                body, audio = cont.get("body", ""), None
                if cont.get("msgtype") == "m.audio" and str(cont.get("url", "")).startswith("mxc://"):
                    try:
                        srv, mid = cont["url"][6:].split("/", 1)
                        r = await http.get(f"{hs}/_matrix/client/v1/media/download/{srv}/{mid}", headers=h, timeout=60)
                        if r.status_code != 200:
                            r = await http.get(f"{hs}/_matrix/media/v3/download/{srv}/{mid}", headers=h, timeout=60)
                        audio, body = (r.content, body or "voice.ogg"), ""
                    except Exception:
                        swallowed()

                async def reply(m, _room=room):
                    await _matrix_send(_room, m)

                async def reply_voice(ogg, _room=room):
                    up = (await http.post(f"{hs}/_matrix/media/v3/upload?filename=antwort.ogg", headers={**h, "Content-Type": "audio/ogg"}, content=ogg)).json()
                    await http.put(f"{hs}/_matrix/client/v3/rooms/{_room}/send/m.room.message/fp{int(time.time() * 1000)}", headers=h,
                                   json={"msgtype": "m.audio", "body": "antwort.ogg", "url": up["content_uri"], "info": {"mimetype": "audio/ogg", "size": len(ogg)}})
                asyncio.create_task(_safe(handle("matrix", room, ev["sender"], ev["sender"], body, reply, audio=audio, reply_voice=reply_voice)))


async def _matrix_send(chat, text):
    c = conf("matrix")
    hs, tok = c.get("homeserver", "").rstrip("/"), settings.secret("matrix_access_token")
    chat = chat or _last_chat.get("matrix") or c.get("notify_room")
    if not chat:
        raise RuntimeError(_t("noch kein Matrix-Raum bekannt – schreib Flexano einmal an"))
    for part in _chunks(text, 15000):
        await providers.http().put(f"{hs}/_matrix/client/v3/rooms/{chat}/send/m.room.message/{uuid.uuid4().hex}",
                                   headers={"Authorization": f"Bearer {tok}"}, json={"msgtype": "m.text", "body": part})


# ================================================================== E-Mail
def _mail_body(msg) -> str:
    if msg.is_multipart():
        for part in msg.walk():
            if part.get_content_type() == "text/plain" and "attachment" not in str(part.get("Content-Disposition", "")):
                return part.get_payload(decode=True).decode(part.get_content_charset() or "utf-8", "replace")
        return ""
    return msg.get_payload(decode=True).decode(msg.get_content_charset() or "utf-8", "replace")


def _strip_quote(text: str) -> str:
    out = []
    for line in text.splitlines():
        if line.startswith(">") or re.match(r"^(Am|On) .+ (schrieb|wrote).*:$", line.strip()):
            break
        out.append(line)
    return "\n".join(out).strip()


def mail_authentic(msg, sender: str) -> bool:
    """Stammt die Mail wirklich vom Absender? Die „Von“-Zeile kann jeder fälschen – deshalb zählt das Prüfergebnis,
    das DEIN Mailserver oben in die Mail schreibt (Authentication-Results: dmarc=pass bzw. dkim=pass für die Absender-Domain).
    Nur die oberste Prüfzeile zählt: Weiter unten kann ein Angreifer eigene einschmuggeln."""
    if not conf("email").get("require_auth", True):
        return True
    res = msg.get_all("Authentication-Results") or []
    if not res or "@" not in sender:
        return False
    top = re.sub(r"\s+", " ", str(res[0])).lower()
    dom = sender.rsplit("@", 1)[1].lower()

    def same(d: str) -> bool:
        d = d.strip().lstrip("@").lower()
        return bool(d) and (d == dom or dom.endswith("." + d) or d.endswith("." + dom))

    for m in re.finditer(r"dmarc=pass[^;]*?header\.from=([\w.\-]+)", top):
        if same(m.group(1)):
            return True
    for m in re.finditer(r"dkim=pass[^;]*?header\.(?:d|i)=@?([\w.\-]+)", top):
        if same(m.group(1)):
            return True
    return False


def _imap_fetch() -> list[dict]:
    c = conf("email")
    m = imaplib.IMAP4_SSL(c["imap_host"], int(c.get("imap_port", 993)))
    try:
        m.login(c["address"], settings.secret("email_password"))
        m.select("INBOX")
        _, ids = m.search(None, "UNSEEN")
        allowed = [a.lower() for a in c.get("allowed", [])]
        out = []
        for i in ids[0].split()[-20:]:
            _, data = m.fetch(i, "(BODY.PEEK[])")
            msg = email.message_from_bytes(data[0][1])
            sender = email.utils.parseaddr(msg.get("From", ""))[1].lower()
            subj = str(email.header.make_header(email.header.decode_header(msg.get("Subject", ""))))
            if sender in allowed and not mail_authentic(msg, sender):
                m.store(i, "+FLAGS", "\\Seen")
                store.log(f"E-Mail angeblich von {sender} ignoriert: Absender nicht bestätigt (DKIM/DMARC) – evtl. gefälscht", "warn")
                continue
            if sender in allowed:
                m.store(i, "+FLAGS", "\\Seen")
                out.append({"from": sender, "subject": subj, "text": _strip_quote(_mail_body(msg)), "id": msg.get("Message-ID", "")})
            elif sender and sender != c["address"].lower():
                out.append({"from": sender, "subject": subj, "pending": True})
        return out
    finally:
        try:
            m.logout()
        except Exception:
            swallowed()


def _smtp_send(to: str, subject: str, text: str, in_reply_to: str = ""):
    c = conf("email")
    msg = MIMEText(text, "plain", "utf-8")
    msg["From"], msg["To"], msg["Subject"] = c["address"], to, subject
    if in_reply_to:
        msg["In-Reply-To"] = msg["References"] = in_reply_to
    port = int(c.get("smtp_port", 465))
    if port == 465:
        s = smtplib.SMTP_SSL(c["smtp_host"], port, context=ssl.create_default_context(), timeout=30)
    else:
        s = smtplib.SMTP(c["smtp_host"], port, timeout=30)
        s.starttls(context=ssl.create_default_context())
    with s:
        s.login(c["address"], settings.secret("email_password"))
        s.send_message(msg)


async def _email():
    c = conf("email")
    if not (c.get("address") and c.get("imap_host") and c.get("smtp_host") and settings.secret("email_password")):
        raise RuntimeError(_t("E-Mail: Adresse, IMAP-/SMTP-Server und Passwort nötig"))
    _st("email", info=c["address"])
    loop = asyncio.get_running_loop()
    while conf("email").get("enabled"):
        mails = await loop.run_in_executor(None, _imap_fetch)
        for m in mails:
            if m.get("pending"):
                _add_pending("email", m["from"], m["from"])
                continue

            async def reply(text, _m=m):
                subj = _m["subject"] if _m["subject"].lower().startswith("re:") else "Re: " + _m["subject"]
                await loop.run_in_executor(None, _smtp_send, _m["from"], subj, text, _m["id"])
            body = (f"Betreff: {m['subject']}\n\n" if m["subject"] else "") + m["text"]
            asyncio.create_task(_safe(handle("email", m["from"], m["from"], m["from"], body, reply)))
        await asyncio.sleep(max(20, int(conf("email").get("interval", 60))))


async def _email_send(chat, text):
    to = chat or (conf("email").get("allowed") or [None])[0]
    if not to:
        raise RuntimeError(_t("keine freigegebene E-Mail-Adresse"))
    await asyncio.get_running_loop().run_in_executor(None, _smtp_send, to, f"{settings.get('general.name')}: Nachricht", text, "")


# ================================================================== ntfy (kostenlose Push-App, ohne Anmeldung)
def _ntfy_headers(title: str = "") -> dict:
    h = {"Tags": "flexano"}
    if title:
        h["Title"] = title.encode("utf-8").decode("latin-1", "ignore") or "Flexano"
    tok = settings.secret("ntfy_token")
    if tok:
        h["Authorization"] = f"Bearer {tok}"
    return h


async def _ntfy():
    c = conf("ntfy")
    if not c.get("topic"):
        raise RuntimeError(_t("ntfy braucht ein Thema (Topic)"))
    url = f"{c.get('server', 'https://ntfy.sh').rstrip('/')}/{c['topic']}"
    _st("ntfy", info=url)
    if not c.get("listen", True):
        while conf("ntfy").get("enabled"):
            await asyncio.sleep(60)
        return
    h = _ntfy_headers()
    h.pop("Tags", None)
    async with providers.http().stream("GET", url + "/json", headers=h, timeout=None) as r:
        async for line in r.aiter_lines():
            if not line.strip():
                continue
            ev = json.loads(line)
            if ev.get("event") != "message" or "flexano" in (ev.get("tags") or []):
                continue

            async def reply(m):
                await _ntfy_send(None, m)
            asyncio.create_task(_safe(handle("ntfy", c["topic"], "ntfy", "Handy", ev.get("message", ""), reply)))


async def _ntfy_send(chat, text):
    c = conf("ntfy")
    url = f"{c.get('server', 'https://ntfy.sh').rstrip('/')}/{c['topic']}"
    for part in _chunks(text, 3800):
        await providers.http().post(url, content=part.encode("utf-8"), headers=_ntfy_headers(settings.get("general.name", "Flexano")))


# ================================================================== Signal (über signal-cli-rest-api)
async def _signal():
    c = conf("signal")
    api, num = c.get("api_url", "").rstrip("/"), c.get("number", "")
    if not api or not num:
        raise RuntimeError(_t("Signal braucht die Adresse der signal-cli-rest-api und deine Bot-Nummer"))
    _st("signal", info=num)
    while conf("signal").get("enabled"):
        r = await providers.http().get(f"{api}/v1/receive/{num}", timeout=30)
        for item in r.json() if r.status_code == 200 else []:
            env = item.get("envelope", {})
            dm = env.get("dataMessage") or {}
            src = env.get("sourceNumber") or env.get("source")
            audio = None
            for att in dm.get("attachments") or []:
                if str(att.get("contentType", "")).startswith("audio/") and att.get("id"):
                    try:
                        audio = ((await providers.http().get(f"{api}/v1/attachments/{att['id']}", timeout=60)).content, att.get("filename") or "voice.m4a")
                    except Exception:
                        swallowed()
                    break
            if (not dm.get("message") and not audio) or not src:
                continue

            async def reply(m, _to=src):
                await _signal_send(_to, m)

            async def reply_voice(ogg, _to=src):
                import base64
                await providers.http().post(f"{api}/v2/send", json={"message": "", "number": num, "recipients": [_to],
                                            "base64_attachments": ["data:audio/ogg;filename=antwort.ogg;base64," + base64.b64encode(ogg).decode()]})
            asyncio.create_task(_safe(handle("signal", src, src, env.get("sourceName") or src, dm.get("message") or "", reply, audio=audio, reply_voice=reply_voice)))
        await asyncio.sleep(3)


async def _signal_send(chat, text):
    c = conf("signal")
    to = chat or (c.get("allowed") or [None])[0]
    if not to:
        raise RuntimeError(_t("keine freigegebene Signal-Nummer"))
    await providers.http().post(f"{c['api_url'].rstrip('/')}/v2/send", json={"message": text, "number": c["number"], "recipients": [to]})


# ================================================================== Start/Stop
RUNNERS = {"discord": _discord, "slack": _slack, "matrix": _matrix, "email": _email, "ntfy": _ntfy, "signal": _signal}
SENDERS = {"discord": _discord_send, "slack": _slack_send, "matrix": _matrix_send, "email": _email_send, "ntfy": _ntfy_send, "signal": _signal_send}


async def _safe(coro):
    try:
        await coro
    except Exception as e:
        store.log(f"Kanal-Nachricht: {e}", "error")


def restart(ch: str | None = None):
    for name in ([ch] if ch else CHANNELS):
        t = _tasks.pop(name, None)
        if t and not t.done():
            t.cancel()
        _st(name, running=False, error="", info="")
        if conf(name).get("enabled"):
            _tasks[name] = asyncio.create_task(_supervise(name, RUNNERS[name]))


def status() -> dict:
    from . import telegram
    out = {"telegram": {"running": telegram.status["running"], "error": telegram.status["error"], "info": telegram.status.get("bot", "")}}
    for ch in CHANNELS:
        out[ch] = STATUS.get(ch, {"running": False, "error": "", "info": ""})
    return out
