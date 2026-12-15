"""Telegram-Bot: mit Flexano vom Handy schreiben.

Einrichtung: Bei @BotFather einen Bot anlegen, Token im Dashboard eintragen, Telegram einschalten.
Dann dem Bot schreiben – beim ersten Mal erscheint im Dashboard eine Freigabe-Anfrage.
"""
from __future__ import annotations
from .fehler import swallowed

import asyncio
import re
import time

from .config import settings
from .i18n import t as _t
from . import providers, store

API = "https://api.telegram.org/bot{token}/{method}"
_task: asyncio.Task | None = None
_sessions: dict[int, str] = {}
_regler: dict[int, int] = {}
_staerke: dict[int, str] = {}
status = {"running": False, "error": "", "bot": ""}


def _token():
    return settings.secret("telegram_bot_token")


async def api(method: str, **params):
    tok = _token()
    if not tok:
        raise RuntimeError("Kein Telegram-Token")
    r = await providers.http().post(API.format(token=tok, method=method), json=params, timeout=70)
    data = r.json()
    if not data.get("ok"):
        raise RuntimeError(data.get("description", "Telegram-Fehler"))
    return data["result"]


async def send(chat_id: int, text: str, **kw):
    text = text or "(leer)"
    for i in range(0, len(text), 4000):
        chunk = text[i:i + 4000]
        try:
            await api("sendMessage", chat_id=chat_id, text=chunk, **kw)
        except Exception as e:
            store.log(f"Telegram senden: {e}", "warn")


async def notify(text: str) -> str:
    chat = settings.get("telegram.notify_chat") or (settings.get("telegram.allowed_users") or [None])[0]
    if not chat or not _token():
        return _t("Telegram ist nicht eingerichtet.")
    await send(int(chat), text)
    return _t("Auf Telegram geschickt.")


async def ask_approval(aid: str, tool: str, reason: str):
    chat = settings.get("telegram.notify_chat") or (settings.get("telegram.allowed_users") or [None])[0]
    if not chat or not _token() or not settings.get("telegram.enabled"):
        return
    try:
        await api("sendMessage", chat_id=int(chat), text="🔐 " + _t("Erlaubnis nötig ({tool}):", tool=tool) + f"\n\n{reason[:3500]}",
                  reply_markup={"inline_keyboard": [[{"text": "✅ " + _t("Erlauben"), "callback_data": f"ok:{aid}"},
                                                     {"text": "♾ " + _t("Immer"), "callback_data": f"always:{aid}"},
                                                     {"text": "❌ " + _t("Ablehnen"), "callback_data": f"no:{aid}"}]]})
    except Exception as e:
        store.log(f"Telegram-Erlaubnis: {e}", "warn")


async def ask_question(qid: str, question: str, options: list):
    chat = settings.get("telegram.notify_chat") or (settings.get("telegram.allowed_users") or [None])[0]
    if not chat or not _token() or not settings.get("telegram.enabled"):
        return
    kb = [[{"text": o[:60], "callback_data": f"q:{qid}:{i + 1}"}] for i, o in enumerate(options)]
    kb.append([{"text": "⏭ " + _t("Überspringen"), "callback_data": f"q:{qid}:-"}])
    try:
        await api("sendMessage", chat_id=int(chat), text=f"❓ {question[:3500]}" + ("\n\n" + _t("(oder einfach eine eigene Antwort schreiben)") if options else "\n\n" + _t("Schreib mir einfach deine Antwort.")),
                  reply_markup={"inline_keyboard": kb})
    except Exception as e:
        store.log(f"Telegram-Frage: {e}", "warn")


async def send_file(path: str, caption: str = ""):
    """Datei an den Nutzer schicken (Bilder als Foto, sonst als Dokument)."""
    from pathlib import Path as _P
    chat = settings.get("telegram.notify_chat") or (settings.get("telegram.allowed_users") or [None])[0]
    p = _P(path)
    if not chat or not _token() or not p.is_file() or p.stat().st_size > 45_000_000:
        return
    photo = p.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp") and p.stat().st_size < 9_000_000
    method = "sendPhoto" if photo else "sendDocument"
    r = await providers.http().post(API.format(token=_token(), method=method), data={"chat_id": str(chat), "caption": caption[:900]},
                                    files={"photo" if photo else "document": (p.name, p.read_bytes())}, timeout=120)
    if r.status_code >= 400:
        store.log(f"Telegram Datei: {r.text[:200]}", "warn")


def _allowed(uid: int) -> bool:
    return uid in [int(x) for x in settings.get("telegram.allowed_users", [])]


async def _handle(msg: dict):
    from .agent import Agent
    chat_id = msg["chat"]["id"]
    user = msg.get("from", {})
    uid = user.get("id")
    if not _allowed(uid):
        pending = settings.get("telegram.pending", [])
        if not any(p["id"] == uid for p in pending):
            pending.append({"id": uid, "name": (user.get("first_name", "") + " " + user.get("last_name", "")).strip(),
                            "username": user.get("username", ""), "ts": time.time()})
            settings.set("telegram.pending", pending)
        await send(chat_id, "👋 " + _t("Hallo! Du bist noch nicht freigeschaltet. Bitte im Flexano-Dashboard unter 'Telegram' freigeben."))
        return
    text = msg.get("text") or msg.get("caption") or ""
    spoke = False
    voice = msg.get("voice") or msg.get("audio") or msg.get("video_note")
    if voice and settings.get("telegram.voice", True):
        try:
            f = await api("getFile", file_id=voice["file_id"])
            r = await providers.http().get(f"https://api.telegram.org/file/bot{_token()}/{f['file_path']}")
            text = await providers.transcribe(r.content, "voice.ogg")
            if not text.strip():
                await send(chat_id, "🎤 " + _t("Ich habe leider nichts verstanden – sag's bitte nochmal."))
                return
            spoke = True
            await send(chat_id, f"🎤 „{text}“")
        except Exception as e:
            await send(chat_id, _t("Sprachnachricht konnte nicht erkannt werden: {e}", e=e))
            return
    images = []
    photo = (msg.get("photo") or [None])[-1] or (msg.get("document") if str((msg.get("document") or {}).get("mime_type", "")).startswith("image/") else None)
    if photo:
        try:
            import base64
            f = await api("getFile", file_id=photo["file_id"])
            r = await providers.http().get(f"https://api.telegram.org/file/bot{_token()}/{f['file_path']}")
            images.append({"mime": photo.get("mime_type", "image/jpeg"), "data": base64.b64encode(r.content).decode()})
        except Exception as e:
            await send(chat_id, _t("Bild konnte nicht geladen werden: {e}", e=e))
    if not text and not images:
        return
    from .agent import latest_question, resolve_question
    q = latest_question()
    if q and text and not text.startswith("/") and q["source"] in ("telegram", "dashboard", "scheduler", "helper"):
        if resolve_question(q["id"], text):
            if q.get("secret"):
                try:
                    await api("deleteMessage", chat_id=chat_id, message_id=msg.get("message_id"))
                except Exception:
                    swallowed()
                await send(chat_id, "🔐 " + _t("Sicher im Tresor gespeichert (deine Nachricht habe ich gelöscht). Ich mache weiter."))
            else:
                await send(chat_id, "✅ " + _t("Danke, ich mache weiter."))
            return
    from . import assistent
    fwd = assistent.forwarded_sender(msg)
    if fwd is not None and text and assistent.conf()["enabled"] and assistent.conf()["telegram_forward"]:
        await api("sendChatAction", chat_id=chat_id, action="typing")
        try:
            it = assistent.add_message(text, fwd, "", "telegram", {"message_id": f"tg-{chat_id}-{msg.get('message_id')}"})
            it = await assistent.analyze(it["id"])
            await send(chat_id, assistent.telegram_reply_text(it))
        except Exception as e:
            await send(chat_id, _t("Konnte die Nachricht nicht auswerten: {e}", e=e))
        return
    from . import befehle
    cmd = befehle.parse(text) or (("anruf", "") if text.strip().lower() in ("ruf mich an", "anruf", "telefonieren") else None)
    if cmd:
        await run_command(chat_id, *cmd)
        return
    if befehle.unknown(text):
        await send(chat_id, _t("Den Befehl kenne ich nicht. Tipp auf ☰ Menü oder /hilfe."))
        return
    if not settings.get("telegram.notify_chat"):
        settings.set("telegram.notify_chat", chat_id)
    sid = _sessions.get(chat_id)
    sid = store.ensure_session(sid, source="telegram")
    _sessions[chat_id] = sid
    from .agent import ACTIVE_RUNS
    for run in ACTIVE_RUNS.values():  # läuft gerade ein Auftrag? Dann die Nachricht dort einbauen
        if run.get("session") == sid and run.get("ctx") is not None and run["ctx"].depth == 0 and text:
            run["ctx"].inbox.append(text)
            await send(chat_id, "📝 " + _t("Nehme ich gleich mit auf."))
            return
    await api("sendChatAction", chat_id=chat_id, action="typing")

    draft = {"id": None, "steps": [], "state": {}, "head": _t("Ich arbeite daran …")}

    def draft_text():
        icon = {"done": "✅", "fail": "⚠️", "run": "▸"}
        lines = [f"{icon.get(draft['state'].get(i), '▢')} {s['goal'][:120]}" for i, s in enumerate(draft["steps"])]
        return draft["head"] + ("\n\n" + "\n".join(lines) if lines else "")

    async def draft_update():
        # Eine Nachricht, die sich live aktualisiert (wie die „Progress drafts“ bei OpenClaw)
        try:
            if draft["id"] is None:
                m = await api("sendMessage", chat_id=chat_id, text=draft_text())
                draft["id"] = m.get("message_id")
            else:
                await api("editMessageText", chat_id=chat_id, message_id=draft["id"], text=draft_text())
        except Exception:
            swallowed()

    async def emit(ev):
        if ev.get("depth"):
            return
        if ev["type"] == "plan" and settings.get("chat.checklist", True):
            draft["steps"] = ev["steps"]
            await draft_update()
        elif ev["type"] == "step" and draft["steps"]:
            draft["state"][ev["index"]] = "run" if ev["state"] == "start" else ("done" if ev.get("ok") else "fail")
            done = sum(1 for v in draft["state"].values() if v in ("done", "fail"))
            draft["head"] = _t("Ich arbeite daran …") + f" ({done}/{len(draft['steps'])})"
            await draft_update()
        elif ev["type"] == "final" and draft["id"]:
            draft["head"] = _t("Fertig") + " ✔"
            await draft_update()
        elif ev["type"] == "progress" and settings.get("chat.progress_channels"):
            await send(chat_id, ev["text"][:1500])
        elif ev["type"] in ("tool_call", "step", "model"):
            try:
                await api("sendChatAction", chat_id=chat_id, action="typing")
            except Exception:
                swallowed()
    from .server import broadcast

    async def both(ev):
        await emit(ev)
        await broadcast({**ev, "source": "telegram"})
    answer = await Agent(both, source="telegram", regler=_regler.get(chat_id), strength=_staerke.get(chat_id), voice=spoke).run(text or "Was ist auf dem Bild?", sid, images=images or None)
    await send(chat_id, answer)
    from .channels import want_voice_reply
    if want_voice_reply(spoke) and answer and not answer.startswith("⚠️"):
        await send_voice(chat_id, answer)


async def send_voice(chat_id, text: str):
    """Antwort als Sprachnachricht (runde Sprachblase in Telegram)."""
    try:
        await api("sendChatAction", chat_id=chat_id, action="record_voice")
        from .channels import voice_note
        ogg = await voice_note(text)
        r = await providers.http().post(API.format(token=_token(), method="sendVoice"), data={"chat_id": str(chat_id)},
                                        files={"voice": ("antwort.ogg", ogg, "audio/ogg")}, timeout=120)
        if r.status_code >= 400:
            store.log(f"Telegram Sprachnachricht: {r.text[:200]}", "warn")
    except Exception as e:
        store.log(f"Telegram Sprachnachricht: {e}", "warn")


async def send_call_button(chat_id, text: str, link: dict):
    """„📞 Anrufen“-Knopf: öffnet den Anruf DIREKT IN TELEGRAM (Mini-App). Geht nur mit sicherer Adresse (Fernzugriff „Von überall“)."""
    url = link["url"]
    if url.startswith("https://") and not re.match(r"https://\d+\.\d+\.\d+\.\d+", url):  # echte https-Adresse (nicht das WLAN-Zertifikat)
        kb = {"inline_keyboard": [[{"text": "📞 " + _t("Anrufen – direkt hier in Telegram"), "web_app": {"url": url + "&tg=1"}}]]}
        try:
            await api("sendMessage", chat_id=chat_id, text=text, reply_markup=kb)
            return
        except Exception as e:
            store.log(f"Telegram-Anrufknopf: {e}", "warn")
    kb = {"inline_keyboard": [[{"text": "🌐 " + _t("Fernzugriff einschalten (einmalig ca. 30 MB laden)"), "callback_data": "tunnel:on"}]]}
    await api("sendMessage", chat_id=chat_id, reply_markup=kb,
              text=text.split("\n")[0] + "\n\n" + _t("Damit der Anruf direkt hier in Telegram klappt, braucht Flexano eine sichere Internet-Adresse (Fernzugriff „Von überall“). Tipp auf den Knopf – danach kommt der Anrufen-Knopf."))


async def run_command(chat_id, name: str, arg: str = ""):
    """Ein Menü-Befehl (/regler, /anruf …) – bei Auswahl-Befehlen ohne Wert mit Knöpfen zum Antippen."""
    from . import befehle

    async def reply(t):
        await send(chat_id, t)

    async def reply_call(link):
        await send_call_button(chat_id, "📞 " + _t("Hier geht's zum Anruf:"), link)
    await befehle.run(name, arg, chat_id, {"sessions": _sessions, "regler": _regler, "staerke": _staerke}, reply, "telegram", reply_call)
    choices = next((ch for c, _, ch in befehle.COMMANDS if c == name), None)
    if choices and not arg:
        rows = [[{"text": label, "callback_data": f"cmd:{name}:{v}"}] for v, label in choices]
        try:
            await api("sendMessage", chat_id=chat_id, text=_t("Antippen zum Ändern:"), reply_markup={"inline_keyboard": rows})
        except Exception:
            swallowed()


async def _tunnel_then_call(chat_id):
    from . import remote, call
    await send(chat_id, "🌐 " + _t("Schalte den Fernzugriff ein (beim ersten Mal 30–60 Sekunden) …"))
    st = await remote.start_tunnel()
    if not st.get("tunnel_url"):
        await send(chat_id, _t("Das hat leider nicht geklappt: {fehler}. Im Dashboard unter Fernzugriff nochmal probieren.", fehler=st.get("error") or _t("unbekannter Fehler")))
        return
    link = await call.start("Du wolltest telefonieren.", source="telegram", incoming=True)
    await send_call_button(chat_id, "✅ " + _t("Fernzugriff ist an.") + " 📞 " + _t("Jetzt anrufen:"), link)


async def register_menu():
    """Befehls-Menü bei Telegram anmelden (das „/“-Menü wie bei BotFather)."""
    from . import befehle
    from .i18n import t
    cmds = [{"command": c, "description": t(d)[:256]} for c, d, _ in befehle.COMMANDS]
    try:
        await api("setMyCommands", commands=cmds)
        await api("setChatMenuButton", menu_button={"type": "commands"})
        await api("setMyShortDescription", short_description=t("Dein persönlicher KI-Assistent – schreiben, sprechen, telefonieren."))
    except Exception as e:
        store.log(f"Telegram-Menü: {e}", "warn")


async def _poll():
    offset = 0
    status.update(running=True, error="")
    try:
        me = await api("getMe")
        status["bot"] = "@" + me.get("username", "")
        store.log(f"Telegram verbunden als {status['bot']}")
        await register_menu()
    except Exception as e:
        status.update(running=False, error=str(e))
        store.log(f"Telegram: {e}", "error")
        return
    while settings.get("telegram.enabled"):
        try:
            ups = await api("getUpdates", offset=offset, timeout=50, allowed_updates=["message", "callback_query"])
            for u in ups:
                offset = u["update_id"] + 1
                if "callback_query" in u:
                    cq = u["callback_query"]
                    if _allowed(cq["from"]["id"]) and cq.get("data") == "tunnel:on":
                        await api("answerCallbackQuery", callback_query_id=cq["id"], text=_t("Schalte ein …"))
                        asyncio.create_task(_safe(_tunnel_then_call(cq["message"]["chat"]["id"])))
                        continue
                    if _allowed(cq["from"]["id"]) and cq.get("data", "").startswith("cmd:"):
                        _, name, val = cq["data"].split(":", 2)
                        await api("answerCallbackQuery", callback_query_id=cq["id"], text="✔")
                        asyncio.create_task(_safe(run_command(cq["message"]["chat"]["id"], name, val)))
                        continue
                    if _allowed(cq["from"]["id"]) and cq.get("data", "").startswith("q:"):
                        from .agent import resolve_question, QUESTIONS
                        _, qid, ans = cq["data"].split(":", 2)
                        q = QUESTIONS.get(qid)
                        done = resolve_question(qid, "" if ans == "-" else ans)
                        await api("answerCallbackQuery", callback_query_id=cq["id"], text=_t("Danke!") if done else _t("Schon beantwortet"))
                        if done and q:
                            await send(cq["message"]["chat"]["id"], "✅ " + (_t("übersprungen") if ans == "-" else q["options"][int(ans) - 1]))
                        continue
                    if _allowed(cq["from"]["id"]):
                        from .agent import resolve_approval
                        act, aid = cq.get("data", ":").split(":", 1)
                        done = resolve_approval(aid, act in ("ok", "always"), act == "always")
                        await api("answerCallbackQuery", callback_query_id=cq["id"],
                                  text={"ok": _t("Erlaubt"), "always": _t("Ab jetzt immer erlaubt"), "no": _t("Abgelehnt")}.get(act, "") if done else _t("Schon erledigt"))
                    continue
                if "message" in u:
                    asyncio.create_task(_safe(_handle(u["message"])))
        except asyncio.CancelledError:
            break
        except Exception as e:
            status["error"] = str(e)
            await asyncio.sleep(5)
    status["running"] = False


async def _safe(coro):
    try:
        await coro
    except Exception as e:
        store.log(f"Telegram-Nachricht: {e}", "error")


def restart():
    global _task
    if _task and not _task.done():
        _task.cancel()
    status.update(running=False, error="", bot="")
    if settings.get("telegram.enabled") and _token():
        _task = asyncio.create_task(_poll())
