"""Chat-Befehle – EINE Liste für alle Wege (Telegram-Menü, Discord-Slash-Befehle, Dashboard-„/“-Menü, Signal, Matrix …).

Telegram und Discord bekommen das Menü automatisch angemeldet (wie bei BotFather, nur ohne Abtippen).
Wo es kein Menü gibt (Signal, Matrix, Slack, E-Mail), funktionieren die Befehle trotzdem, und /hilfe zeigt sie.
"""
from __future__ import annotations

import re

from .config import settings
from .i18n import t as _t

# (Befehl, Beschreibung, Auswahl für den Wert oder None)
COMMANDS = [
    ("anruf", "Mit Flexano telefonieren", None),
    ("neu", "Neues Gespräch starten", None),
    ("stopp", "Laufende Aufgabe abbrechen", None),
    ("regler", "KI-Stufe: 0 Standard … 3 nur Premium", [("0", "0 – Standard"), ("1", "1 – Premium im Notfall"), ("2", "2 – Premium plant"), ("3", "3 – nur Premium")]),
    ("staerke", "Wie gründlich: schnell, medium, stark, ultra", [("schnell", "Schnell"), ("medium", "Medium"), ("stark", "Stark"), ("ultra", "Ultra")]),
    ("gedaechtnis", "Was ich mir merke – und wie viel", [("0", "0 – nichts merken"), ("1", "1 – wenig"), ("2", "2 – normal"), ("3", "3 – viel"), ("4", "4 – alles")]),
    ("sprache", "Antwort als Sprachnachricht: an, aus, auto", [("auto", "Auto – wenn ich spreche"), ("an", "Immer"), ("aus", "Nie")]),
    ("status", "Was gerade eingestellt ist", None),
    ("check", "Reichen die KI-Modelle?", None),
    ("hilfe", "Was ich kann und alle Befehle", None),
]
# Nur im Dashboard
DASHBOARD_ONLY = [
    ("nebenbei", "Kurze Nebenfrage, stört die laufende Arbeit nicht", None),
    ("inkognito", "Gespräch, das nicht gespeichert wird", None),
    ("vorlesen", "Antworten laut vorlesen an/aus", None),
]
ALIASES = {"start": "hilfe", "help": "hilfe", "stop": "stopp", "abbrechen": "stopp", "stärke": "staerke", "gedächtnis": "gedaechtnis",
           "memory": "gedaechtnis", "merken": "gedaechtnis", "call": "anruf", "new": "neu", "voice": "sprache", "btw": "nebenbei"}
MEMORY_LEVELS = {0: "nichts merken", 1: "wenig", 2: "normal", 3: "viel", 4: "alles"}


def menu(where: str = "kanal") -> list[dict]:
    items = COMMANDS + (DASHBOARD_ONLY if where == "dashboard" else [])
    return [{"command": c, "description": _t(d), "choices": [{"value": v, "label": _t(l)} for v, l in (ch or [])]} for c, d, ch in items]


def help_text() -> str:
    lines = [f"/{c} – {_t(d)}" for c, d, _x in COMMANDS]
    return (_t("Ich bin Flexano. Schreib mir einfach, schick eine Sprachnachricht oder ruf mich an.") + "\n\n" + "\n".join(lines))


def unknown(text: str) -> bool:
    """„/irgendwas“ ohne bekannten Befehl (dann Hinweis statt an die KI schicken)."""
    s = (text or "").strip()
    return bool(re.fullmatch(r"/[A-Za-zÄÖÜäöüß_]+(@\w+)?", s)) and parse(s) is None


def parse(text: str) -> tuple[str, str] | None:
    """„/regler@meinbot 2“ → ("regler", "2"). Kein Befehl → None."""
    s = (text or "").strip()
    if not s.startswith("/"):
        return None
    head, _x, arg = s[1:].partition(" ")
    name = head.split("@", 1)[0].lower()
    name = ALIASES.get(name, name)
    if name not in {c for c, _x, _y in COMMANDS}:
        return None
    return name, arg.strip()


async def run(name: str, arg: str, key, state: dict, reply, source: str = "", reply_call=None) -> bool:
    """Befehl ausführen. state = {"sessions": {}, "regler": {}, "staerke": {}} je Kanal. Gibt True zurück, wenn erledigt."""
    from .agent import REGLER_TEXT, STRENGTH, cancel, ACTIVE_RUNS
    sessions, regler, staerke = state.setdefault("sessions", {}), state.setdefault("regler", {}), state.setdefault("staerke", {})
    if name == "hilfe":
        await reply(help_text())
    elif name == "neu":
        sessions.pop(key, None)
        await reply("🆕 " + _t("Neues Gespräch."))
    elif name == "stopp":
        sid = sessions.get(key)
        running = sid and any(r.get("session") == sid for r in ACTIVE_RUNS.values())
        if running:
            cancel(session_id=sid)
        await reply("⏹ " + _t("Abgebrochen.") if running else _t("Gerade läuft nichts."))
    elif name == "regler":
        if arg[:1].isdigit():
            lv = max(0, min(3, int(arg[:1])))
            regler[key] = lv
            await reply("🎚 " + _t("Regler {lv}: {info}", lv=lv, info=_t(REGLER_TEXT[lv])))
        else:
            lv = regler.get(key, settings.get("regler.level"))
            await reply("🎚 " + _t("Regler {lv}: {info}", lv=lv, info=_t(REGLER_TEXT[lv])) + "\n" + _t("Ändern: /regler 0 (Standard) … 3 (nur Premium)"))
    elif name == "staerke":
        a = arg.lower().replace("ä", "ae")
        if a in STRENGTH:
            staerke[key] = a
            await reply("💪 " + _t("Stärke: {name}", name=_t(STRENGTH[a].get("label", a))))
        else:
            cur = staerke.get(key) or settings.get("boost.strength") or "stark"
            await reply("💪 " + _t("Stärke: {name}", name=_t(STRENGTH.get(cur, {}).get("label", cur))) + "\n" + _t("Ändern: /staerke schnell · medium · stark · ultra"))
    elif name == "gedaechtnis":
        from . import store
        if arg[:1].isdigit():
            lv = max(0, min(4, int(arg[:1])))
            settings.set("memory.level", lv)
            await reply("🧠 " + _t("Gedächtnis: {lv} – {info}", lv=lv, info=_t(MEMORY_LEVELS[lv])))
        else:
            lv = int(settings.get("memory.level", 2))
            facts = [f for f in store.mem_entries("user") if f.strip()]
            await reply("🧠 " + _t("Gedächtnis: {lv} – {info}", lv=lv, info=_t(MEMORY_LEVELS[lv])) + "  " + _t("(ändern: /gedaechtnis 0 … 4)") + "\n\n"
                        + (_t("Das weiß ich über dich:") + "\n" + "\n".join(f"• {f}" for f in facts[:25]) if facts else _t("Über dich habe ich mir noch nichts gemerkt.")))
    elif name == "sprache":
        m = {"an": "immer", "ein": "immer", "aus": "nie", "auto": "wenn_sprache"}.get(arg.lower())
        if m:
            settings.set("voice.channel_reply", m)
        cur = settings.get("voice.channel_reply") or "wenn_sprache"
        await reply("🔊 " + _t("Sprachnachrichten:") + " " + {"immer": _t("immer"), "nie": _t("nie (nur Text)"), "wenn_sprache": _t("wenn du selbst sprichst")}[cur]
                    + ("" if m else "\n" + _t("Ändern: /sprache an · aus · auto")))
    elif name == "status":
        lv = regler.get(key, settings.get("regler.level"))
        st = staerke.get(key) or settings.get("boost.strength") or "stark"
        await reply("🎚 " + _t("Regler {lv}: {info}", lv=lv, info=_t(REGLER_TEXT[lv])) + "\n💪 " + _t("Stärke: {name}", name=_t(STRENGTH.get(st, {}).get("label", st))) + "\n"
                    + "🧠 " + _t("Gedächtnis: {info}", info=_t(MEMORY_LEVELS[int(settings.get("memory.level", 2))])) + "\n"
                    + "🤖 " + _t("Modell: {name}", name=(settings.get("models.free_main") or ["-"])[0]))
    elif name == "check":
        from . import faehigkeiten
        sym = {"ok": "✅", "teilweise": "⚠️", "fehlt": "❌", "optional": "▫️"}
        await reply(_t("Fähigkeiten-Check:") + "\n" + "\n".join(f"{sym[c['status']]} {c['name']}" + (f" – {c['tip']}" if c["tip"] and c["status"] != "optional" else "")
                                                     for c in faehigkeiten.check()))
    elif name == "anruf":
        from . import call
        link = await call.start("Du wolltest telefonieren.", source=source, incoming=True)
        if reply_call:
            await reply_call(link)
        else:
            await reply("📞 " + _t("Hier geht's zum Anruf – einfach antippen:") + f"\n{link['url']}" + (f"\n\n⚠️ {link['hint']}" if link.get("hint") else ""))
    else:
        return False
    return True
