"""Einrichtung: der Assistent im Terminal (`flexano setup`) und die Bausteine, die auch das Dashboard benutzt.

Reihenfolge wie bei OpenClaw/Hermes: erst die KI (Key eintragen → echte Test-Antwort), dann alles Weitere
(Kanäle wie Telegram, Sprechen, Rechte, Fernzugriff, Autostart). Jeder Teil geht auch einzeln: `flexano setup kanäle`.
"""
from __future__ import annotations
from .fehler import swallowed

import asyncio
import getpass
import json
import re
import secrets as _secrets
import time

from .config import DATA, settings
from .i18n import t as _t
from . import store

# Empfohlene Anbieter für den Anfang (Name, warum)
def start_providers() -> list[tuple[str, str]]:
    return [
        ("nvidia", _t("NVIDIA – starke Modelle (Nemotron, Mistral Large …)")),
        ("groq", _t("Groq – sehr schnell, hört auch Sprache (Whisper)")),
        ("gemini", _t("Google Gemini – sieht Bilder, hört, spricht")),
        ("openrouter", _t("OpenRouter – hunderte Modelle mit einem Key")),
        ("cerebras", _t("Cerebras – extrem schnell")),
        ("mistral", _t("Mistral – europäisch")),
        ("openai", _t("OpenAI (ChatGPT) – Premium")),
        ("anthropic", _t("Anthropic (Claude) – Premium")),
    ]


START_PROVIDERS = [(p, "") for p, _ in start_providers()]  # nur die Namen (Texte: start_providers())
SKIP = re.compile(r"embed|whisper|tts|speech|transcri|guard|rerank|moderat|image|audio|ocr|reward|safety|clip|dall|flux|sdxl|lyria|veo|"
                  r"imagen|aqa|parakeet|canary|orpheus|playai|retriever|nv-|bge|e5-|vila|deplot|kosmos|fuyu|neva|live|realtime|search-preview", re.I)
PREFER = ["nemotron-3-ultra", "gpt-oss-120b", "mistral-large", "qwen3", "llama-4", "deepseek-v", "gemini-3.5-flash", "kimi", "glm-",
          "claude-opus", "claude-sonnet", "gpt-6", "gpt-5", "grok"]
SMALL = re.compile(r"flash-lite|mini|small|lite|bolt|lightning|instant|(?<![\d.])[1-9]b\b|e[24]b|nano|haiku|fast|flash", re.I)
VISION = re.compile(r"vision|-vl|vl-|gemini|llama-4|scout|maverick|pixtral|gpt-4o|gpt-5|gpt-6|claude|qwen.*vl|gemma-3", re.I)
LIST_CACHE = DATA / "modell_listen.json"


# ------------------------------------------------------------------ Modelle eines Anbieters finden & wählen
async def models_of(p: str) -> list[str]:
    from . import providers
    try:
        cache = json.loads(LIST_CACHE.read_text())
    except Exception:
        cache = {}
    c = cache.get(p)
    if c and time.time() - c["ts"] < 86400:
        return c["ids"]
    ids = await asyncio.wait_for(providers.list_models(p), 20)
    if p == "openrouter":  # bei OpenRouter zählen nur die „:free“-Modelle als Standard
        ids = [i for i in ids if i.endswith(":free")] or ids
    cache[p] = {"ts": time.time(), "ids": ids}
    try:
        LIST_CACHE.write_text(json.dumps(cache))
    except Exception:
        swallowed()
    return ids


def _score(mid: str) -> float:
    m = mid.lower()
    sc = 0.0
    for i, f in enumerate(PREFER):
        if f in m:
            sc += 100 - i * 4
            break
    size = re.findall(r"(\d+(?:\.\d+)?)b\b", m)
    if size:
        sc += min(float(size[0]), 600) / 10
    if re.search(r"instruct|chat|turbo|latest", m):
        sc += 5
    if re.search(r"preview|beta|exp|test|old|legacy|-0\d{3}|base\b", m):
        sc -= 15
    return sc


def pick(ids: list[str], kind: str = "main") -> list[str]:
    chat = [i for i in ids if not SKIP.search(i)]
    if kind == "fast":
        chat = [i for i in chat if SMALL.search(i)] or chat
        def size(i):
            m = re.findall(r"(?<![\d.])(\d+(?:\.\d+)?)b\b", i.lower())
            return float(m[0]) if m else 20.0
        return sorted(chat, key=lambda i: (size(i) - (15 if re.search(r"instant|bolt|lightning|flash|lite", i, re.I) else 0) - _score(i) / 20))[:3]
    if kind == "vision":
        chat = [i for i in chat if VISION.search(i)]
    return sorted(chat, key=_score, reverse=True)[:3]


async def test_provider(p: str, verbose: bool = False) -> dict:
    """Key prüfen: Modelle laden, bestes wählen, echte Test-Antwort holen."""
    from . import providers
    from .cli import say, OK, FAIL, B, X, D
    label = (settings.providers().get(p) or {}).get("label", p)
    try:
        ids = await models_of(p)
    except Exception as e:
        if verbose:
            say(f"{FAIL} " + _t("{label}: Modelle konnten nicht geladen werden – {fehler}", label=label, fehler=str(e)[:160]))
        return {"ok": False, "error": str(e)[:300]}
    last = ""
    for mid in pick(ids)[:2]:
        ref = f"{p}:{mid}"
        r = await providers.test(ref)
        last = r.get("error") or last
        if r.get("ok"):
            if verbose:
                say(f"{OK} " + _t("{label} funktioniert: {modell} antwortet ({s} s).", label=label, modell=f"{B}{mid}{X}", s=r["seconds"]) + f" {D}" + _t("{n} Modelle verfügbar.", n=len(ids)) + X)
            return {"ok": True, "ref": ref, "models": len(ids)}
    if verbose:
        say(f"{FAIL} " + _t("{label}: Key gespeichert, aber kein Modell hat geantwortet. Später nochmal: flexano models test", label=label))
    return {"ok": False, "models": len(ids), "error": last[:300]}


AUTH_ERR = re.compile(r"401|403|invalid.{0,20}key|unauthori[sz]ed|forbidden|incorrect api key|authentication", re.I)


async def add_and_test(p: str, key: str, verbose: bool = False) -> dict:
    """Key speichern und testen. Lehnt der Anbieter den Key ab, wird er gleich wieder entfernt."""
    before = len(settings.api_keys(p))
    settings.add_api_key(p, key)
    r = await test_provider(p, verbose=False)
    if not r.get("ok") and AUTH_ERR.search(r.get("error") or "") and len(settings.api_keys(p)) > before:
        settings.remove_api_key(p, len(settings.api_keys(p)) - 1)
        r["error"] = _t("Der Anbieter hat den Key abgelehnt – ist er vollständig kopiert? (Er wurde nicht gespeichert.)")
        r["rejected"] = True
    if verbose:
        from .cli import say, OK, FAIL, B, X, D
        label = (settings.providers().get(p) or {}).get("label", p)
        if r.get("ok"):
            say(f"{OK} " + _t("{label} funktioniert: {modell} hat geantwortet.", label=label, modell=f"{B}{r['ref'].split(':', 1)[1]}{X}") + f" {D}" + _t("{n} Modelle verfügbar.", n=r.get("models", 0)) + X)
        else:
            say(f"{FAIL} {label}: {r.get('error') or _t('kein Modell hat geantwortet – später nochmal: flexano models test')}")
    return r


async def auto_assign(verbose: bool = False) -> list[str]:
    """Rollen ohne funktionierendes Modell füllen – mit dem, was deine Keys hergeben (jeder Anbieter, auch eigene)."""
    from .agent import _usable
    from . import providers
    done = []
    provs = settings.providers()
    keyed = [p for p, c in provs.items() if settings.api_keys(p) and c.get("enabled", True) and c.get("kind") in ("openai", "anthropic")]
    free = [p for p in keyed if provs[p].get("free")]
    paid = [p for p in keyed if not provs[p].get("free")]

    async def first_ok(cands: list[str]) -> str:
        for ref in cands:
            r = await providers.test(ref)
            if r.get("ok"):
                return ref
        return ""

    async def fill(role: str, kind: str, from_provs: list[str], label: str, want_other_family: str = ""):
        cur = settings.get(f"models.{role}") or []
        have = _usable(cur)
        if have and not (role == "free_main" and len({h.split(':')[0] for h in have}) < 2 and len(from_provs) > 1):
            return
        for p in from_provs:
            if have and any(h.startswith(p + ":") for h in have):
                continue  # dieser Anbieter ist schon dabei
            try:
                ids = await models_of(p)
            except Exception:
                continue
            cands = [f"{p}:{m}" for m in pick(ids, kind)]
            if want_other_family:
                cands = [c for c in cands if want_other_family not in c.lower()] or cands
            ref = await first_ok(cands[:2])
            if ref:
                settings.set(f"models.{role}", (cur + [ref]) if have else [ref] + cur)
                done.append(f"{label}: {ref}")
                if verbose:
                    from .cli import OK
                    print(f"  {OK} {label}: {ref}")
                return

    await fill("free_main", "main", free, _t("Hauptmodell"))
    main = _usable(settings.get("models.free_main") or [])
    fam = main[0].split(":", 1)[1].split("/")[-1].split("-")[0].lower() if main else ""
    await fill("free_fast", "fast", free, _t("Schnell-Modell"))
    await fill("free_checker", "main", free[::-1], _t("Prüfer"), want_other_family=fam)
    await fill("vision", "vision", free + paid, _t("Bilder verstehen"))
    if paid and not _usable(settings.get("models.premium") or []):
        await fill("premium", "main", paid, _t("Premium"))
    if not done and verbose:
        from .cli import say
        say(_t("Alles schon eingerichtet – nichts zu tun."))
    return done


# ------------------------------------------------------------------ Kanäle
def setup_telegram():
    import httpx
    from .cli import say, yes, head, OK, FAIL, WARN, B, X, D, running
    head(_t("Telegram einrichten"))
    say(_t("1. Öffne in Telegram den Chat mit @BotFather und schreib /newbot"))
    say(_t("2. Gib deinem Bot einen Namen (z. B. „Mein Flexano“) und einen Benutzernamen, der auf „bot“ endet"))
    say(_t("3. BotFather schickt dir einen Token (sieht aus wie 123456:ABC-…) – den hier einfügen") + "\n")
    tok = getpass.getpass("  ? " + _t("Bot-Token (wird nicht angezeigt):") + " ").strip()
    if not tok:
        return
    try:
        me = httpx.get(f"https://api.telegram.org/bot{tok}/getMe", timeout=20).json()
    except Exception as e:
        say(f"{FAIL} " + _t("Telegram nicht erreichbar: {e}", e=e))
        return
    if not me.get("ok"):
        say(f"{FAIL} " + _t("Der Token stimmt nicht ({grund}).", grund=me.get("description", "")))
        return
    bot = "@" + me["result"]["username"]
    settings.set_secret("telegram_bot_token", tok)
    say(f"{OK} " + _t("Verbunden mit {bot}", bot=f"{B}{bot}{X}"))
    say("\n  " + _t("Jetzt koppeln: Schreib deinem Bot {bot} in Telegram eine Nachricht (z. B. „Hallo“). Ich warte bis zu 2 Minuten …", bot=f"{B}{bot}{X}"))
    uid = None
    try:
        httpx.get(f"https://api.telegram.org/bot{tok}/deleteWebhook", timeout=20)
        t0, off = time.time(), 0
        while time.time() - t0 < 120 and not uid:
            r = httpx.get(f"https://api.telegram.org/bot{tok}/getUpdates", params={"timeout": 25, "offset": off}, timeout=35).json()
            for u in r.get("result", []):
                off = u["update_id"] + 1
                m = u.get("message") or {}
                fr = m.get("from") or {}
                if fr.get("id"):
                    name = (fr.get("first_name", "") + " " + fr.get("last_name", "")).strip()
                    if yes(_t("Nachricht von {name} (@{user}): „{text}“ – bist das du?", name=f"{B}{name}{X}", user=fr.get("username", "-"), text=(m.get("text") or "")[:40])):
                        uid = fr["id"]
                        break
            if r.get("result"):
                httpx.get(f"https://api.telegram.org/bot{tok}/getUpdates", params={"offset": off, "timeout": 0}, timeout=20)
    except KeyboardInterrupt:
        print()
    if not uid:
        say(f"{WARN} " + _t("Keine Nachricht gekommen. Kein Problem: Schreib dem Bot später – im Dashboard unter Kanäle kannst du dich freigeben."))
    else:
        users = [int(x) for x in settings.get("telegram.allowed_users") or []]
        settings.set("telegram.allowed_users", sorted(set(users + [uid])))
        settings.set("telegram.notify_chat", uid)
        httpx.post(f"https://api.telegram.org/bot{tok}/sendMessage", json={"chat_id": uid, "text": "✅ " + _t("Gekoppelt! Ich bin Flexano. Schreib mir oder schick eine Sprachnachricht. /anruf = telefonieren.")}, timeout=20)
        say(f"{OK} " + _t("Gekoppelt – nur du darfst Flexano über Telegram benutzen."))
    settings.set("telegram.enabled", True)
    notify = settings.get("channels.notify") or []
    if "telegram" not in notify:
        settings.set("channels.notify", notify + ["telegram"])
    if running():
        try:
            from .cli import url
            httpx.post(url() + "/api/telegram/restart", timeout=20)
        except Exception:
            swallowed()
    say(f"{D}" + _t("Telegram startet mit Flexano. Tipp: /anruf im Telegram-Chat = telefonieren.") + X)


def setup_ntfy():
    from .cli import say, head, ask, OK, B, X, D
    head(_t("ntfy einrichten (Push aufs Handy, ohne Anmeldung)"))
    topic = (settings.get("channels.ntfy") or {}).get("topic") or "flexano-" + _secrets.token_hex(10)
    say(_t("1. Installiere die App {app} (Android/iPhone)", app=f"{B}ntfy{X}"))
    say(_t("2. In der App „+“ tippen und dieses Thema abonnieren: {thema}", thema=f"{B}{topic}{X}"))
    say(f"   {D}" + _t("(Das Thema ist dein geheimes Passwort – nicht weitergeben)") + X)
    c = settings.get("channels.ntfy") or {}
    c.update({"enabled": True, "topic": topic, "server": c.get("server") or "https://ntfy.sh"})
    settings.set("channels.ntfy", c)
    notify = settings.get("channels.notify") or []
    if "ntfy" not in notify:
        settings.set("channels.notify", notify + ["ntfy"])
    if ask(_t("Fertig abonniert? Dann Enter für eine Test-Nachricht (oder „n“):"), "").lower() != "n":
        import httpx
        try:
            httpx.post(f"{c['server'].rstrip('/')}/{topic}", content=("✅ " + _t("Flexano kann dir jetzt Push-Nachrichten schicken.")).encode(),
                       headers={"Title": "Flexano"}, timeout=20)
            say(f"{OK} " + _t("Test geschickt – ist sie angekommen?"))
        except Exception as e:
            say(_t("Test ging nicht: {e}", e=e))


# ------------------------------------------------------------------ Der Assistent
def _section_ki():
    from .cli import say, ask, yes, head, choose, OK, WARN, B, X, D
    from . import faehigkeiten
    head("1 · " + _t("KI verbinden"))
    say(_t("Flexano braucht mindestens einen KI-Anbieter (API-Key). Mehrere Anbieter = ausfallsicher, weil einer für den anderen einspringt."))
    provs = settings.providers()
    while True:
        have = [p for p in provs if settings.api_keys(p)]
        if have:
            say(f"{OK} " + _t("Eingerichtet:") + " " + ", ".join((provs[p]["label"].split(" (")[0]) for p in have))
        opts = [(p, lab + ("  ✔" if p in have else "")) for p, lab in start_providers() if p in provs]
        opts += [("_andere", _t("Anderer Anbieter aus der Liste (35 bekannte)")), ("_eigen", _t("Eigener Anbieter (OpenAI-kompatible Adresse)")),
                 ("_lokal", _t("Lokal auf diesem PC (Ollama, LM Studio …)")), ("_fertig", _t("Fertig") + ("" if have else " " + _t("(ohne KI geht wenig)")))]
        p = choose(_t("Welchen Anbieter einrichten?"), opts, default=len(opts) if have else 1)
        if p == "_fertig":
            break
        if p == "_andere":
            rest = [(k, c["label"]) for k, c in provs.items() if not c.get("no_key") and k not in dict(START_PROVIDERS)]
            p = choose(_t("Welcher?"), rest)
        if p == "_eigen":
            name = re.sub(r"[^a-z0-9_-]", "", ask(_t("Kurzer Name (z. B. meinserver):")).lower())
            base = ask(_t("Adresse (endet meist auf /v1):"))
            if not name or not base:
                continue
            cp = settings.get("custom_providers", {}) or {}
            cp[name] = {"label": name, "base_url": base.rstrip("/"), "kind": "openai", "free": yes(_t("Zählt als Standard (ohne Nutzungskosten)?")),
                        "no_key": not yes(_t("Braucht er einen Key?")), "enabled": True}
            settings.set("custom_providers", cp)
            provs = settings.providers()
            p = name
            if cp[name]["no_key"]:
                asyncio.run(test_provider(p, verbose=True))
                continue
        if p == "_lokal":
            from . import local
            say(_t("Suche lokale KI-Server …"))
            try:
                st = asyncio.run(local.status())
            except Exception:
                st = {}
            servers = [k for k, v in (st.get("engines") or {}).items() if (v or {}).get("running")] if isinstance(st, dict) else []
            say((f"{OK} " + _t("Läuft: {liste} – Modelle wählst du im Dashboard unter „Lokale KI“.", liste=", ".join(servers))) if servers
                else f"{WARN} " + _t("Nichts gefunden. Ollama installieren: https://ollama.com – dann im Dashboard unter „Lokale KI“."))
            continue
        c = provs[p]
        if c.get("key_url"):
            say(_t("Key holen:") + f" {B}{c['key_url']}{X}  {D}" + _t("(anmelden → „API Keys“ → neuen Key erstellen → kopieren)") + X)
        k = getpass.getpass("  ? " + _t("Key für {anbieter} (wird nicht angezeigt, Enter = überspringen):", anbieter=c["label"]) + " ").strip()
        if not k:
            continue
        asyncio.run(add_and_test(p, k, verbose=True))
    if any(settings.api_keys(p) for p in provs):
        say("\n" + _t("Wähle passende Modelle für jede Aufgabe aus (mit Test) …"))
        asyncio.run(auto_assign(verbose=True))
        if any(settings.api_keys(p) for p in provs if not provs[p].get("free")):
            lv = choose(_t("Wie viel Premium-KI benutzen? (Regler)"), [("0", _t("0 – nur Standard-Modelle")), ("1", _t("1 – Premium nur im Notfall")),
                                                                    ("2", _t("2 – Premium plant, Standard arbeitet")), ("3", _t("3 – nur Premium"))], 1)
            settings.set("regler.level", int(lv))
    head(_t("Fähigkeiten-Check"))
    gaps = [c for c in faehigkeiten.check() if c["status"] in ("fehlt", "teilweise")]
    for c in gaps:
        say(f"{WARN} {c['name']}: {c['tip'] or c['uses']}")
    if not gaps:
        say(f"{OK} " + _t("Deine Modelle reichen für alles."))
    m = choose(_t("Soll Flexano regelmäßig prüfen, ob die Modelle reichen?"), [
        ("auto", _t("Ja – und selbst einrichten, was mit meinen Keys geht")), ("fragen", _t("Ja – aber nur Bescheid geben")), ("aus", _t("Nein"))], 2)
    settings.set("faehigkeiten.mode", m)


def _section_kanaele():
    from .cli import say, head, choose
    head("2 · " + _t("Kanäle (optional)"))
    say(_t("Über Kanäle schreibst du Flexano vom Handy, schickst Sprachnachrichten, bekommst Push und Anrufe."))
    while True:
        c = choose(_t("Was einrichten?"), [("telegram", _t("Telegram (empfohlen: schreiben, Sprachnachrichten, Anrufe)")),
                                      ("ntfy", _t("ntfy (nur Push aufs Handy, ohne Anmeldung)")),
                                      ("andere", _t("Discord, Signal, Matrix, Slack, E-Mail → im Dashboard unter Kanäle")), ("fertig", _t("Weiter"))], 4)
        if c == "telegram":
            setup_telegram()
        elif c == "ntfy":
            setup_ntfy()
        elif c == "andere":
            say(_t("Die findest du im Dashboard: Einstellungen → Kanäle (mit Anleitung)."))
        else:
            break


def _section_sprechen():
    from .cli import say, head, yes, OK, WARN
    from . import speech, voice
    head("3 · " + _t("Sprechen"))
    asyncio.run(speech.discover(force=True))
    o = speech.overview()
    say(f"{OK if o['stt'] else WARN} " + _t("Hören:") + " " + (" → ".join(x["label"] for x in o["stt"][:3]) or _t("nichts gefunden")))
    say(f"{OK} " + _t("Sprechen:") + " " + " → ".join(x["label"] for x in o["tts"][:3]))
    if not voice.installed().get("faster_whisper") and yes(_t("Lokale Spracherkennung installieren (offline, ~150 MB)?"), False):
        say(_t("Installiere … (1–3 Minuten)"))
        say(asyncio.run(voice.install("faster_whisper")))
    say(_t("Weckwort: „Flexano“ – weitere eigene Namen im Dashboard unter Sprechen."))


def _section_rechte():
    from .cli import head, choose, say
    head("4 · " + _t("Was darf Flexano auf diesem PC?"))
    lv = choose(_t("Rechte"), [("nachfragen", _t("Sicher – fragt vor allem, was etwas verändert (empfohlen)")),
                           ("klug", _t("Klug – Harmloses selbst, Riskantes fragt nach")),
                           ("voll", _t("Volle Kontrolle – darf alles ohne Nachfrage")), ("nur_lesen", _t("Nur lesen – verändert nichts"))], 1)
    settings.set("access.level", lv)
    if lv == "voll":
        settings.set("access.scope", "ganzer_pc")
    say(_t("Änderbar jederzeit im Dashboard unter Zugriff & Rechte."))


def _section_fernzugriff():
    from .cli import head, choose, say, OK, WARN, B, X
    head("5 · " + _t("Vom Handy aus benutzen (Fernzugriff)"))
    m = choose(_t("Fernzugriff"), [("aus", _t("Aus – nur an diesem PC")), ("lan", _t("Im WLAN (Handy im selben Netz)")),
                              ("tunnel", _t("Von überall (sicherer Tunnel, lädt einmalig cloudflared)"))], 1)
    if m == "aus":
        return
    if not settings.get("server.password"):
        pw = getpass.getpass("  ? " + _t("Passwort fürs Handy festlegen (mind. 6 Zeichen):") + " ").strip()
        if len(pw) < 6:
            say(f"{WARN} " + _t("Zu kurz – Fernzugriff bleibt aus."))
            return
        settings.set("server.password", pw)
    if m == "lan":
        settings.set("server.host", "0.0.0.0")
        say(f"{OK} " + _t("Im WLAN an. Die Adresse mit QR-Code zum Abscannen zeigt das Dashboard unter Fernzugriff."))
    else:
        from .cli import running, url
        if running():
            import httpx
            say(_t("Starte den Tunnel … (lädt beim ersten Mal cloudflared, ca. 30 MB)"))
            try:
                r = httpx.post(url() + "/api/remote/tunnel", json={"on": True}, timeout=120).json()
                say(f"{OK} " + _t("Erreichbar unter:") + f" {B}{r.get('url') or r.get('tunnel_url') or _t('siehe Dashboard → Fernzugriff')}{X}")
            except Exception as e:
                say(f"{WARN} " + _t("Tunnel ging nicht: {e} – im Dashboard unter Fernzugriff nochmal probieren.", e=e))
        else:
            say(f"{WARN} " + _t("Dafür muss Flexano laufen. Nach dem Start im Dashboard: Einstellungen → Fernzugriff → „Von überall“."))


def _section_autostart():
    from .cli import head, yes, cmd_autostart
    import argparse
    head("6 · " + _t("Autostart"))
    cmd_autostart(argparse.Namespace(aktion="an" if yes(_t("Flexano nach der Anmeldung automatisch im Hintergrund starten?")) else "aus"))


SECTIONS = {"ki": _section_ki, "kanäle": _section_kanaele, "kanaele": _section_kanaele, "sprechen": _section_sprechen,
            "rechte": _section_rechte, "fernzugriff": _section_fernzugriff, "autostart": _section_autostart}


def wizard(section: str | None = None):
    from .cli import say, ask, yes, B, X, D, running, cmd_start, cmd_restart
    import argparse
    if section:
        fn = SECTIONS.get(section.lower())
        if not fn:
            say(_t("Bereiche: {liste}", liste=", ".join(k for k in SECTIONS if k != "kanaele")))
            return
        fn()
        return
    print(f"\n  {B}" + _t("Willkommen bei Flexano!") + f"{X}  " + _t("Ich richte alles mit dir ein – dauert etwa 3 Minuten."))
    print(f"  {D}" + _t("Abbrechen geht jederzeit mit Strg+C. Alles lässt sich später ändern (Dashboard oder flexano setup BEREICH).") + X)
    name = ask(_t("Wie heißt du?"), settings.get("general.user_name") or "")
    if name:
        settings.set("general.user_name", name)
    for fn in (_section_ki, _section_kanaele, _section_sprechen, _section_rechte, _section_fernzugriff, _section_autostart):
        fn()
    settings.set("setup.done", True)
    print(f"\n  {B}" + _t("Fertig!") + f"{X} 🎉")
    if running():
        cmd_restart()
    elif yes(_t("Flexano jetzt starten und das Dashboard öffnen?")):
        cmd_start(argparse.Namespace(no_browser=False))
    say(f"{D}" + _t("Wichtige Befehle: flexano status · flexano doctor · flexano hilfe") + f"{X}\n")


# ------------------------------------------------------------------ Im Terminal chatten
def terminal_chat():
    from .agent import Agent, resolve_approval

    sid = store.new_session(source="terminal")
    print(_t("Flexano im Terminal. /neu = neues Gespräch, /regler 0-3, /exit = beenden") + "\n")
    regler = None

    async def emit(ev):
        t = ev["type"]
        if t == "plan":
            print("📋 " + _t("Plan:"), *[f"  {i + 1}. {s['goal']}" for i, s in enumerate(ev["steps"])], sep="\n")
        elif t == "tool_call":
            print(f"  🔧 {ev['name']} {str(ev['args'])[:120]}")
        elif t == "check" and not ev["ok"]:
            print("  🔍 " + _t("Prüfer:") + f" {ev['problem']}")
        elif t in ("warn", "error"):
            print(f"  ⚠️ {ev['text']}")
        elif t == "approval":
            ans = await asyncio.get_running_loop().run_in_executor(None, input, f"  🔐 {ev['reason']}\n  " + _t("Erlauben? [j/N]") + " ")
            resolve_approval(ev["id"], ans.strip().lower() in ("j", "ja", "y", "yes"))
        elif t == "learned":
            print("  🧠 " + _t("gelernt ({was}):", was=ev["what"]) + f" {ev['text'][:120]}")

    async def loop():
        nonlocal sid, regler
        while True:
            try:
                msg = (await asyncio.get_running_loop().run_in_executor(None, input, _t("Du:") + " ")).strip()
            except (EOFError, KeyboardInterrupt):
                break
            if not msg:
                continue
            if msg in ("/exit", "/ende", "exit"):
                break
            if msg == "/neu":
                sid = store.new_session(source="terminal")
                print(_t("Neues Gespräch.") + "\n")
                continue
            if msg.startswith("/regler"):
                try:
                    regler = int(msg.split()[1])
                    print(f"Regler = {regler}\n")
                except Exception:
                    print(_t("Nutzung: /regler 0..3"))
                continue
            ans = await Agent(emit, source="terminal", regler=regler).run(msg, sid)
            print(f"\nFlexano: {ans}\n")

    asyncio.run(loop())
