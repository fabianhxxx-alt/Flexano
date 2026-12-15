"""Fähigkeiten-Check: Reichen die eingerichteten KI-Modelle für alles, was Flexano kann?

Prüft regelmäßig (und auf Knopfdruck) Denken, Prüfen, Bilder sehen, Hören, Sprechen, Telefonieren, Bilder malen,
Musik, Video … und sagt, was fehlt und welcher Anbieter helfen würde.
Einstellung „faehigkeiten.mode“:  auto = Flexano richtet selbst ein, was mit deinen Keys geht · fragen = nur Hinweis · aus
"""
from __future__ import annotations

import asyncio
import time

from .config import settings
from . import store

STATES = {"ok": "✔", "teilweise": "!", "fehlt": "✘", "optional": "·"}


def _keyed(p: str) -> bool:
    return bool(settings.api_keys(p))


def _usable(role: str) -> list[str]:
    from .agent import _usable
    return _usable(settings.get(f"models.{role}") or [])


def _prov(ref: str) -> str:
    return ref.split(":", 1)[0]


def _family(ref: str) -> str:
    m = ref.split(":", 1)[-1].lower()
    for f in ("nemotron", "gpt-oss", "gpt", "qwen", "llama", "mistral", "gemini", "claude", "deepseek", "kimi", "glm", "grok"):
        if f in m:
            return f
    return m.split("/")[-1][:8]


def _label(p: str) -> str:
    return (settings.providers().get(p) or {}).get("label", p).split(" (")[0]


def _tip(*provs: str) -> list[dict]:
    out = []
    for p in provs:
        c = settings.providers().get(p) or {}
        if not _keyed(p) and c:
            out.append({"provider": p, "label": _label(p), "url": c.get("key_url", "")})
    return out


def check() -> list[dict]:
    from . import speech, media, remote
    out = []

    def add(cid, name, status, uses, tip="", fix=None, add_keys=()):
        out.append({"id": cid, "name": name, "status": status, "uses": uses, "tip": tip, "fix": fix, "add": _tip(*add_keys)})

    main, prem = _usable("free_main"), _usable("premium")
    provs = sorted({_prov(r) for r in main})
    if not main and not prem:
        add("denken", "Denken & Antworten", "fehlt", "kein Modell", "Ohne KI-Anbieter geht nichts. Am schnellsten: ein Key von NVIDIA, Groq oder Google Gemini.",
            {"action": "setup", "label": "Einrichten"}, ("nvidia", "groq", "gemini", "openrouter"))
    elif len(provs) < 2:
        add("denken", "Denken & Antworten", "teilweise", f"nur {', '.join(_label(p) for p in provs) or 'Premium'}",
            "Nur ein Anbieter: ist der am Limit oder gestört, steht Flexano still. Ein zweiter Anbieter springt dann ein.",
            None, ("groq", "nvidia", "gemini", "openrouter", "cerebras", "mistral"))
    else:
        add("denken", "Denken & Antworten", "ok", f"{len(main)} Modelle bei {len(provs)} Anbietern (mit Ersatz)")

    fast = _usable("free_fast")
    add("schnell", "Schnelle Entscheidungen", "ok" if fast else ("teilweise" if main else "fehlt"),
        fast[0] if fast else "nimmt das Hauptmodell (langsamer)", "" if fast else "Ein kleines, schnelles Modell macht Flexano flotter.",
        None if fast else {"action": "auto_models", "label": "Automatisch wählen"}, () if fast else ("groq", "cerebras", "gemini"))

    chk = _usable("free_checker")
    other = [r for r in chk if main and _family(r) != _family(main[0])]
    add("pruefer", "Prüfer (zweite Meinung)", "ok" if other else ("teilweise" if chk or main else "fehlt"),
        other[0] if other else (chk[0] if chk else "keiner"),
        "" if other else "Am besten prüft ein Modell aus einer ANDEREN Familie – es sieht andere Fehler.",
        None if other else {"action": "auto_models", "label": "Automatisch wählen"}, () if other else ("groq", "gemini", "nvidia"))

    vis = _usable("vision")
    add("sehen", "Bilder verstehen", "ok" if vis else "fehlt", vis[0] if vis else "kein Bild-Modell",
        "" if vis else "Damit Flexano Fotos, Screenshots und Dokumente sieht.", None if vis else {"action": "auto_models", "label": "Automatisch suchen"},
        () if vis else ("gemini", "openrouter", "groq"))

    stt = speech.stt_chain()
    cloud = [r for r in stt if r != "lokal"]
    add("hoeren", "Hören (Sprache verstehen)", "ok" if len(stt) >= 2 else ("teilweise" if stt else "fehlt"),
        " → ".join(stt[:3]) or "nichts",
        "" if len(stt) >= 2 else ("Nur ein Weg – fällt der aus, versteht Flexano dich nicht. Tipp: lokale Erkennung installieren (offline)." if stt
                                  else "Für Sprechen, Telefonieren und Sprachnachrichten. Groq oder OpenAI liefern Whisper."),
        None if "lokal" in stt else {"action": "install_whisper", "label": "Lokale Erkennung installieren (~150 MB)"},
        () if cloud else ("groq", "openai", "gemini"))

    tts = speech.tts_chain()
    add("sprechen", "Sprechen (Stimme)", "ok" if len(tts) >= 2 else ("teilweise" if tts else "fehlt"), " → ".join(tts[:3]) or "nur Browser",
        "" if len(tts) >= 2 else "Eine zweite Stimme springt ein, wenn die erste ausfällt.", None, () if len(tts) >= 2 else ("gemini", "openai"))

    try:
        rs = remote.status()
    except Exception:
        rs = {}
    away = bool(rs.get("tunnel_url") or rs.get("lan"))
    ring = bool(settings.get("telegram.enabled")) or any((settings.get(f"channels.{k}") or {}).get("enabled") for k in ("ntfy", "discord", "signal", "matrix"))
    if not stt:
        st, tip = "fehlt", "Telefonieren braucht Spracherkennung (siehe „Hören“)."
    elif not away or not ring:
        st = "teilweise"
        tip = " ".join(x for x in ("Geht nur am PC – fürs Handy den Fernzugriff einschalten." if not away else "",
                                   "Kein Handy-Kanal zum Klingeln – am einfachsten Telegram oder ntfy." if not ring else "") if x)
    else:
        st, tip = "ok", ""
    add("telefon", "Telefonieren", st, ("PC + Handy" if away else "nur am PC") + (" · klingelt über Kanäle" if ring else ""), tip,
        {"action": "page:remote", "label": "Fernzugriff einrichten"} if not away else ({"action": "page:channels", "label": "Kanal einrichten"} if not ring else None))

    img = [x for x in media.available("image") if x["ready"]]
    add("malen", "Bilder malen", "ok" if img else "fehlt", ", ".join(x["label"] for x in img[:2]) or "nichts")
    for cid, name, kind in (("musik", "Musik machen", "music"), ("video", "Videos machen", "video")):
        ready = [x for x in media.available(kind) if x["ready"] and x["id"] != "lokal"]
        real = [x for x in ready if x["id"] != "gemini"]  # Gemini/Lyria geht nur mit Google-Abrechnung
        gem = any(x["id"] == "gemini" for x in ready)
        what = "Musik" if kind == "music" else "Videos"
        add(cid, name, "ok" if real else "teilweise", real[0]["label"] if real else ("Gemini (nur mit Google-Abrechnung)" if gem else "nur einfach (selbst gebaut)"),
            "" if real else f"Echte KI-{what} mit einem Pollinations-Key (enter.pollinations.ai)" + (" – oder Abrechnung bei Google einschalten." if gem else "."),
            None if real else {"action": "page:gallery", "label": "Key eintragen"})

    eng = settings.get("tools.web_search_engine") or "duckduckgo"
    good = (eng == "brave" and settings.secret("brave_api_key")) or (eng == "tavily" and settings.secret("tavily_api_key"))
    add("suche", "Im Internet suchen", "ok" if good else "optional", "Brave/Tavily" if good else "DuckDuckGo & Co. (geht, manchmal ungenau)",
        "" if good else "Bessere Treffer mit einem Brave- oder Tavily-Key.")

    add("premium", "Premium-KI (für sehr schwere Aufgaben)", "ok" if prem else "optional", prem[0] if prem else "keine",
        "" if prem else "Optional: Claude oder ChatGPT für Regler 1–3.", None, () if prem else ("anthropic", "openai"))

    loc = settings.get("models.local") or []
    add("offline", "Ohne Internet", "ok" if loc else "optional", loc[0] if loc else "nein",
        "" if loc else "Optional: mit Ollama läuft Flexano auch ohne Internet (auf diesem PC eher langsam).",
        None if loc else {"action": "page:local", "label": "Lokale KI ansehen"})
    return out


def summary() -> dict:
    caps = check()
    gaps = [c for c in caps if c["status"] in ("fehlt", "teilweise")]
    return {"caps": caps, "gaps": len(gaps), "missing": sum(c["status"] == "fehlt" for c in caps),
            "mode": settings.get("faehigkeiten.mode") or "fragen", "checked": time.time()}


async def auto_fix(include_downloads: bool = False) -> list[str]:
    """Was sich mit den vorhandenen Keys selbst einrichten lässt, einrichten."""
    from .einrichtung import auto_assign
    from . import speech
    done = []
    await speech.discover(force=True)
    done += await auto_assign()
    if include_downloads:
        from . import voice
        if not voice.installed().get("faster_whisper"):
            await voice.install("faster_whisper")
            done.append("Lokale Spracherkennung installiert")
    return done


async def periodic(broadcast=None):
    """Einmal am Tag: Lücken suchen; je nach Einstellung selbst beheben oder Bescheid geben."""
    mode = settings.get("faehigkeiten.mode") or "fragen"
    if mode == "aus":
        return
    s = summary()
    gaps = sorted(c["id"] for c in s["caps"] if c["status"] in ("fehlt", "teilweise"))
    before = settings.get("_cap_gaps") or []
    fixed = []
    if mode == "auto" and gaps:
        try:
            fixed = await auto_fix()
        except Exception as e:
            store.log(f"Fähigkeiten automatisch einrichten: {e}", "warn")
        s = summary()
        gaps = sorted(c["id"] for c in s["caps"] if c["status"] in ("fehlt", "teilweise"))
    new = [g for g in gaps if g not in before]
    settings.set("_cap_gaps", gaps)
    if fixed:
        store.log("Fähigkeiten: " + "; ".join(fixed))
    if (new or fixed) and broadcast:
        names = [c["name"] for c in s["caps"] if c["id"] in new]
        await broadcast({"type": "capabilities", "new": names, "fixed": fixed, "gaps": s["gaps"]})


# ------------------------------------------------------------------ Terminal
def cli(fix: bool = False):
    from .cli import B, D, X, G, Y, R, say, head, yes
    col = {"ok": G + "✔" + X, "teilweise": Y + "!" + X, "fehlt": R + "✘" + X, "optional": D + "·" + X}
    if fix:
        say("Richte ein, was mit deinen Keys geht …")
        for line in asyncio.run(auto_fix()) or ["Nichts zu tun."]:
            say("  " + line)
    head("Reichen deine KI-Modelle? (Fähigkeiten-Check)")
    for c in check():
        say(f"{col[c['status']]} {B}{c['name']:<34}{X} {c['uses']}")
        if c["tip"]:
            say(f"    {D}{c['tip']}{X}")
        if c["add"]:
            say(f"    {D}Würde helfen: " + ", ".join(f"{a['label']} ({a['url']})" for a in c["add"][:3]) + X)
    print()
    s = summary()
    if s["gaps"] and not fix:
        say(f"Automatisch einrichten, was mit deinen Keys geht: {B}flexano check --fix{X}")
        say(f"Neuen Key eintragen: {B}flexano keys add ANBIETER{X}   ·   Modus: {s['mode']} (auto · fragen · aus) → flexano setup ki\n")
