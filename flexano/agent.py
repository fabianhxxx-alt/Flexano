"""Der Agent.

Regler (0–3):
  0  Nur Standard-Modelle. Der Schlau-Booster gleicht die Schwächen aus.
  1  Standard-Modelle arbeiten. Nur wenn ein Schritt trotz Wiederholung scheitert, hilft das Premium-Modell.
  2  Premium plant und prüft, Standard-Modelle erledigen die eigentliche Arbeit.
  3  Nur Premium (Claude/ChatGPT). Ein einfacher, schneller Ablauf.

Schlau-Booster (für schwache Modelle):
  - Einordnen: einfache Frage → direkt, große Aufgabe → Plan
  - Plan: Aufgabe in kleine Schritte zerlegen
  - Jeder Schritt: eigene, kurze Werkzeug-Schleife mit klarem Ziel
  - Prüfer: kontrolliert jeden Schritt, bei Fehler gezielte Wiederholung
  - Passende Skills und Lektionen werden automatisch mitgegeben
  - Werkzeug-Aufrufe auch als Text-JSON (für Modelle ohne Werkzeug-Unterstützung), kaputtes JSON wird repariert
  - Endkontrolle und auf Wunsch mehrere Antwort-Varianten mit Auswahl der besten
  - Danach: Lernen (Skills, Gedächtnis, Lektionen)
"""
from __future__ import annotations
from .fehler import swallowed

import asyncio
import json
import re
import time
import uuid
from contextvars import ContextVar

from . import i18n, osapi
from .config import settings
from . import providers, store
from .providers import ProviderError, Reply, extract_json_objects, repair_json
from .tools import Ctx, active_tools, run_tool

NO_NATIVE_TOOLS: set[str] = set()   # Modelle, die keine API-Werkzeuge können
COOLDOWN: dict[str, float] = {}      # Modelle am Limit -> bis wann überspringen
APPROVALS: dict[str, dict] = {}     # offene Erlaubnis-Anfragen
QUESTIONS: dict[str, dict] = {}     # offene Rückfragen an den Nutzer (ask_user)
ACTIVE_RUNS: dict[str, dict] = {}

REGLER_TEXT = {0: "Standard", 1: "Standard + Notfall-Premium", 2: "Premium plant, Standard arbeitet", 3: "Nur Premium"}


# ------------------------------------------------------------------ Modelle je Rolle
def _usable(refs) -> list[str]:
    if isinstance(refs, str):
        refs = [refs]
    out = []
    provs = settings.providers()
    for r in refs or []:
        if not r or ":" not in r:
            continue
        p = provs.get(r.split(":", 1)[0])
        if p and p.get("enabled", True) and p.get("has_key"):
            out.append(r)
    return out


LOCAL_PROVIDERS = {"ollama", "lmstudio", "llamacpp", "localai", "vllm", "jan", "koboldcpp"}


def is_local_ref(ref: str) -> bool:
    p = ref.split(":", 1)[0]
    if p in LOCAL_PROVIDERS:
        return True
    url = (settings.providers().get(p, {}) or {}).get("base_url", "")
    return any(h in url for h in ("://localhost", "://127.0.0.1", "://0.0.0.0", "://[::1]"))


def auto_fallbacks(exclude: list, kind: str = "main") -> list[str]:
    """Die besten funktionierenden Modelle, die Flexano selbst gefunden hat (Modell-Scout)."""
    try:
        from .team import model_catalog
        from .features import is_free_model, budget_status
        cost = settings.get("models.fallback_cost") or "nur_gratis"
        if cost != "nur_gratis" and budget_status()["over"]:
            cost = "nur_gratis"  # Budget aufgebraucht → nur noch Gratis
        cat = [{**c, "free": is_free_model(c["ref"])} for c in model_catalog() if c["ok"] and c["ref"] not in exclude]
        if cost == "nur_gratis":
            cat = [c for c in cat if c["free"]]
    except Exception:
        return []
    quality = lambda c: -(c["score"] if c["score"] is not None else (3 if not c["free"] else 2))
    if kind == "fast":
        key = lambda c: (c["seconds"] or 99, quality(c))
    else:
        key = lambda c: (quality(c), c["seconds"] or 99)
    if cost == "gratis_zuerst":  # erst alle Gratis-Modelle, bezahlte nur als letzte Rettung
        cat.sort(key=lambda c: (not c["free"], *key(c)))
    else:
        cat.sort(key=key)
    return [c["ref"] for c in cat][:6]


def _with_fallback(own: list, kind: str = "main") -> list:
    mode = settings.get("models.fallback_mode") or "beides"
    if mode == "eigene":
        return own
    auto = auto_fallbacks(own, kind)
    if mode == "automatisch":
        return (own[:1] + [a for a in auto if a not in own[:1]]) if own else auto
    return own + [a for a in auto if a not in own]


def roles(level: int, profile: dict | None = None) -> dict:
    free = _with_fallback(_usable(settings.get("models.free_main")))
    fast = _with_fallback(_usable(settings.get("models.free_fast")), "fast") or free
    checker = _with_fallback(_usable(settings.get("models.free_checker"))) or free
    prem = _usable(settings.get("models.premium"))
    note = ""
    if settings.get("models.local_only"):
        free = [m for m in free if is_local_ref(m)] or [m for m in _usable(settings.get("models.local") or []) if is_local_ref(m)]
        fast = [m for m in fast if is_local_ref(m)] or free
        checker = [m for m in checker if is_local_ref(m)] or free
        prem = []
        if not free:
            raise ProviderError("„Nur lokal“ ist an, aber kein lokales Modell gefunden. Starte Ollama (oder LM Studio) und trage unter "
                                "„Modelle & Keys“ → Lokal ein Modell ein – oder schalte „Nur lokal“ aus.")
        note = "Nur lokal: alles läuft auf deinem PC."
    if prem and level > 0:
        from .features import budget_status
        b = budget_status()
        if b["over"]:
            prem = []
            note = f"Premium-Budget erreicht (heute ${b['today']:.2f}, Monat ${b['month']:.2f}) – arbeite nur mit Standard-Modellen."
    if profile and profile.get("model"):
        custom = _usable([profile["model"]])
        if custom:
            free = custom + free
    if not free and prem and level < 3:
        note = "Kein Standard-Modell mit API-Key eingerichtet – nutze Premium."
        level = 3
    if not prem and level > 0:
        if not settings.get("models.local_only"):
            note = note or "Kein Premium-Modell mit API-Key eingerichtet – nutze nur Standard-Modelle."
        level = 0
    if not free and not prem:
        raise ProviderError("Noch kein Modell eingerichtet. Öffne das Dashboard → 'Modelle & Keys' und trage einen API-Key ein "
                            "(z. B. bei build.nvidia.com oder openrouter.ai).")
    r = {"level": level, "note": note}
    if level == 0:
        r.update(worker=free, planner=free, checker=checker, fast=fast, escalate=[])
    elif level == 1:
        r.update(worker=free, planner=free, checker=checker, fast=fast, escalate=prem)
    elif level == 2:
        r.update(worker=free, planner=prem, checker=prem, fast=fast, escalate=prem)
    else:
        r.update(worker=prem, planner=prem, checker=prem, fast=prem, escalate=[])
    return r


def _is_free_ref(ref: str) -> bool:
    p = settings.providers().get(ref.split(":", 1)[0], {})
    return bool(p.get("free"))


# ------------------------------------------------------------------ Aufgaben, die EIN Werkzeug komplett erledigt
_BUILD = re.compile(r"\b(bau|baue|erstell|programmier|entwickel|mach|schreib|generier)\w*\b.{0,80}?\b(spiel|game|webseite|website|homepage|"
                    r"web-?app|app|programm|quiz|rechner|landingpage|portfolio|präsentation)\w*", re.I | re.S)
_CHANGE = re.compile(r"\b(änder|aender|verbesser|pass)\w*\b.{0,40}?\b(mein|das|dein)\w*\s+\S*(spiel|quiz|webseite|website|projekt|app|programm)", re.I | re.S)


_3D = re.compile(r"\b3\s*-?\s*d\b|\bstl\b|3d-druck|\bdrucken\b.{0,30}\b(teil|halter|modell)", re.I)


def whole_job_tool(text: str, tool_names: set) -> str:
    t = text or ""
    if "model3d_create" in tool_names and _3D.search(t) and re.search(r"\b(bau|erstell|mach|entwirf|entwerf|modellier|generier|änder|aender|design)", t, re.I):
        return "model3d_create"
    if "project_build" in tool_names and (_BUILD.search(t) or _CHANGE.search(t)) and "funktion" not in t.lower():
        return "project_build"
    if "feature_build" in tool_names and re.search(r"\bneue\w*\s+(funktion|fähigkeit)\b", t, re.I):
        return "feature_build"
    return ""


# ------------------------------------------------------------------ System-Anweisung
WEAK_RULES = """## Arbeitsregeln
- Benutze Werkzeuge, statt zu raten. Rechne NIE im Kopf – nimm `calculator`. Aktuelle Fakten → `web_search`/`web_fetch`.
- Datum/Uhrzeit → `now`. Dateien erst lesen, dann ändern.
- Ein Schritt nach dem anderen. Prüfe Ergebnisse, bevor du „fertig“ sagst.
- Effizient bleiben: Sobald die Antwort mit 1–2 guten Quellen belegt ist, hör auf zu suchen. Nicht dieselbe Seite zweimal laden.
- Findest du nach 3–4 Suchen keine genauen Zahlen (z. B. weil Shops Preise nicht als Text zeigen), nimm dein Allgemeinwissen
  und kennzeichne es klar als Schätzung („ca. …, Stand meines Wissens“). Nicht endlos weitersuchen.
- Wenn ein Werkzeug einen Fehler meldet: lies die Meldung und versuche es anders, nicht gleich nochmal identisch.
- Erfinde keine Ergebnisse, Links oder Dateiinhalte. Wenn etwas nicht klappt, sag es ehrlich.
- Merke dir wichtige Fakten über den Nutzer mit `memory` (target=user).
- Soll der Nutzer etwas SEHEN (Bild, Datei, Tabelle, 3D-Modell, Ergebnis-Seite) → `show`. Seiten mit Klicks/Formularen/Logins → `browser`.
  Datei mit einem bestimmten Programm öffnen → `open_with`.
- Passwörter/API-Keys NIE im Klartext verlangen oder schreiben: nutze den Tresor. Platzhalter `{{tresor:NAME}}` in Werkzeug-Argumenten
  wird automatisch durch den echten Wert ersetzt (du siehst ihn nie). Namen mit `secret_list`, Fehlendes mit `secret_request` anfordern.
- Der PC gehört zu deinen Aufgaben: Lautstärke, Helligkeit, WLAN, Bluetooth, Geräte, Fenster, Maus/Tastatur, Bildschirm ansehen,
  Kamera, Drucker, Installieren → `pc`. Fremde Programme bedienen: `pc` look → click/type/key. Admin-Rechte (Linux/macOS): `sudo …` im shell oder `pc` admin
  (Passwort kommt aus dem Tresor; fehlt es, frag mit secret_request nach „Admin-Passwort“). Sag nie „das kann ich nicht“, ohne es probiert zu haben.
- Termine/Zeitplan → `calendar`. Richte dich nach dem Kalender (Urlaub, Termine) und trag Termine ein, wenn der Nutzer welche nennt.
- Liegt eine Entscheidung wirklich beim Nutzer (Geschmack, Geld, Konto, fehlende Angabe) → `ask_user` mit 2–5 Antwort-Möglichkeiten.
  Für Kleinigkeiten nicht fragen, sondern sinnvoll selbst entscheiden."""


WOCHENTAG = ["Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag"]


def _jetzt() -> str:
    t = time.localtime()
    return f"{WOCHENTAG[t.tm_wday]}, {time.strftime('%d.%m.%Y %H:%M', t)}"


def build_system(task_text: str, profile: dict | None, weak: bool, tools: list) -> str:
    g = settings.get("general")
    boss = g.get("name") or "Flexano"
    if profile:  # Ein Agent aus dem Team: zuerst SEINE Identität, nicht die von Flexano
        who = f"Du bist {profile['name']}" + (f", zuständig für {profile['role']}" if profile.get("role") else "") + f", ein Spezialist im Team von {boss}."
        parts = [who + (f" Deine Aufgabe: {profile['description']}" if profile.get("description") else "")
                 + "\nWenn man fragt, wer du bist, stellst du dich mit diesem Namen und dieser Rolle vor (nicht als " + boss + ")."]
        if profile.get("prompt"):
            parts.append("## Wer du bist und wie du arbeitest\n" + profile["prompt"])
        parts.append("## Allgemeine Art\n" + (g.get("persona", "").replace(f"Du bist {boss}, ein persönlicher KI-Assistent", "Ihr seid ein persönliches KI-Team") or ""))
    else:
        parts = [g.get("persona", "")]
    try:  # Regeln des Nutzers (Plan & Regeln) – gelten immer
        from .plan import rules_text
        rules = rules_text()
        if rules:
            parts.append("## Regeln des Nutzers (IMMER befolgen – sie gehen allem anderen vor, nur Sicherheit geht vor)\n" + rules)
    except Exception:
        swallowed()
    team = store.agent_children(profile["name"] if profile else "")
    try:
        from .tools_extra import intents_matching, intents_fired
        hits = intents_matching(task_text)
        if hits:
            parts.append("## Wenn-dann-Merker, die JETZT greifen (unbedingt umsetzen/erwähnen)\n" + "\n".join(f"- Anlass „{h['trigger']}“: {h['action']}" for h in hits))
            intents_fired([h["id"] for h in hits])
    except Exception:
        swallowed()
    try:
        from .kalender import upcoming_text, paused_now
        cal = upcoming_text(3)
        if cal:
            parts.append("## Kalender des Nutzers (nächste 3 Tage – richte dich danach)\n" + cal)
        if paused_now():
            parts.append("Hinweis: Laut Kalender hat der Nutzer gerade frei/Urlaub – keine unnötigen Störungen.")
    except Exception:
        swallowed()
    if team and any(t.name == "delegate" for t in tools):
        parts.append("## Dein Team (gib passende Teilaufgaben mit delegate an sie ab)\n" +
                     "\n".join(f"- {c.get('icon', '🤖')} {c['name']} ({c.get('role') or '-'}): {c['description']}" for c in team))
    parts.append(f"Nutzer: {g.get('user_name')}. {i18n.reply_language()} Jetzt: {_jetzt()}. "
                 f"Arbeitsordner: {settings.get('tools.workdir')}. {osapi.describe()}.")
    u = store.mem_read("user").strip()
    m = store.mem_read("memory").strip()
    lessons = store.mem_read("lessons").strip()
    if u:
        parts.append("## Was du über den Nutzer weißt\n" + u.replace("\n§\n", "\n- "))
    try:
        from .notizen import for_prompt
        parts.append(for_prompt())
    except Exception:
        swallowed()
    try:
        from .assistent import for_prompt as assist_prompt
        ap = assist_prompt()
        if ap:
            parts.append(ap)
    except Exception:
        swallowed()
    if m:
        parts.append("## Deine Notizen\n" + m.replace("\n§\n", "\n- "))
    if lessons:
        parts.append("## Lektionen aus früheren Fehlern\n" + lessons.replace("\n§\n", "\n- ")[-3000:])
    k = settings.get("boost.inject_skills", 3) if weak else 2
    rel = store.skills_relevant(task_text, k)
    if rel:
        parts.append("## Passende Skills (deine gespeicherten Anleitungen – befolge sie!)\n" +
                     "\n\n".join(f"### Skill: {s['name']}\n{s['body'][:4000]}" for s in rel))
    names = [s["name"] for s in store.skills_all() if s["enabled"] and s not in rel]
    if names and any(t.name == "skill_view" for t in tools):
        parts.append("Weitere Skills (mit skill_view laden, wenn passend): " + ", ".join(names[:60]))
    names_t = {t.name for t in tools}
    hints = []
    if "feature_build" in names_t:
        hints.append("- Will der Nutzer eine NEUE Funktion/Fähigkeit für Flexano → IMMER `feature_build` (testet, fragt nach Zusatzpaketen, "
                     "schaltet ohne Neustart ein). Schreib NIE selbst Dateien in den extensions-Ordner und installiere keine Pakete per shell/pip.")
    if "project_build" in names_t:
        hints.append("- Will der Nutzer eine Webseite, Web-App, ein Spiel, einen Rechner, ein Quiz oder ein Programm FÜR SICH → `project_build` "
                     "(baut, testet im Browser, zeigt Vorschau, sichert Versionen). Ändern: project_build mit name. Nicht von Hand mit write_file.")
    if "widget" in names_t:
        hints.append("- Will der Nutzer ein Widget für den Handy-Startbildschirm → `widget` action=add mit einem LESENDEN Werkzeug als Quelle "
                     "(bei Bedarf vorher ein passendes Werkzeug mit feature_build bauen). Danach erklären, wie man es am Handy hinzufügt.")
    if "github" in names_t:
        hints.append("- GitHub: EIN Werkzeug `github`. Links einfach mit action=open url=… öffnen. „Was liegt an?“ → overview. Code ändern → "
                     "change (alle Dateien in einem Commit + PR, issue=Nr.). Roter Build → ci. Für Code-Änderungen erst lesen (read/search), dann change.")
    if "media_edit" in names_t:
        hints.append("- Bild, Musik oder Video BEARBEITEN (auch Anhänge) → `media_edit` (schneiden, mischen, Text, Filter, Formate, KI-Bildänderung). "
                     "Ein bestimmter Anbieter/ein bestimmtes Modell nur, wenn der Nutzer es nennt (provider/mode/model) – sonst Standard.")
    if "model3d_create" in names_t:
        hints.append("- 3D-Modell, 3D-Druck-Teil, Objekt zum Drehen → `model3d_create` (baut, prüft 4 Ansichten, GLB/STL/OBJ). "
                     "Angehängte 3D-Dateien: einbauen mit attach, umwandeln mit `model3d_convert`.")
    if names_t & {"network", "ssh", "adb", "http_request"}:
        hints.append("- Heimnetz & Geräte: `network` (Geräte finden, ping, Ports, Wake-on-LAN), Fire TV/Android → `adb`, "
                     "andere Rechner/Raspberry Pi/NAS → `ssh`, Web-Schnittstellen & Smart-Home-Geräte → `http_request`.")
    lvl = settings.get("access.level") or "nachfragen"
    hints.append("- Zugriffsstufe gerade: " + {
        "aus": "KOMPLETT GESCHÜTZT – keine Datei- und PC-Werkzeuge. Sag dem Nutzer, wenn du dafür Zugriff bräuchtest.",
        "nur_lesen": "NUR LESEN – nichts verändern oder ausführen.",
        "nachfragen": "NACHFRAGEN – Veränderndes wird vorher bestätigt.",
        "ohne_loeschen": "BEARBEITEN, NICHTS LÖSCHEN – anlegen/ändern ja, LÖSCHEN ist gesperrt (lieber umbenennen oder verschieben).",
        "klug": "AUTO – Harmloses selbst, Riskantes wird geprüft/gefragt.",
        "voll": "VOLLER ZUGRIFF – trotzdem umsichtig, nichts Unnötiges löschen."}.get(lvl, lvl))
    if hints:
        parts.append("## Wichtig\n" + "\n".join(hints))
    if weak:
        parts.append(WEAK_RULES)
    return "\n\n".join(p for p in parts if p)


def _checker_note() -> str:
    return (f"Heute ist der {time.strftime('%d.%m.%Y')}. Dein eigenes Wissen kann veraltet sein – neue Modelle, Produkte und "
            "Ereignisse, die du nicht kennst, sind NICHT automatisch erfunden. Urteile anhand der Belege (Werkzeug-Ergebnisse). "
            "Klar als Schätzung gekennzeichnete Werte sind in Ordnung, wenn sie plausibel sind. ")


def junk_answer(text: str) -> bool:
    """True, wenn eine 'Antwort' eigentlich ein (kaputter) Werkzeug-Aufruf ist statt Text für den Nutzer."""
    s = (text or "").strip()
    if not s:
        return True
    if re.search(r"<tool_call>|<function=|<\|tool_call|<invoke |\[TOOL_CALLS\]", s):
        return True
    tool_json = "{" in s and re.search(r'"(query|tool|args|arguments|url|expression|command|path|name)"\s*:', s)
    rest = re.sub(r"```\w*|```", "", re.sub(r"\{[\s\S]*\}", "", s))
    words = re.findall(r"[A-Za-zÄÖÜäöüß]{3,}", rest)
    return bool(tool_json) and len(words) < 12


def evidence_from(msgs: list) -> str:
    return "\n".join(f"[{m.get('name')}] {str(m.get('content'))[:1500]}" for m in msgs if m.get("role") == "tool")


def json_tool_instructions(tools: list) -> str:
    lines = ["## Werkzeuge",
             "Um ein Werkzeug zu benutzen, antworte NUR mit einem JSON-Block in genau dieser Form:",
             '```json\n{"tool": "werkzeugname", "args": {"parameter": "wert"}}\n```',
             "Du bekommst dann das Ergebnis. Mehrere Werkzeuge = mehrere Blöcke. "
             "Wenn du fertig bist, antworte normal OHNE JSON-Block.", "", "Verfügbare Werkzeuge:"]
    for t in tools:
        props = t.parameters.get("properties", {})
        req = set(t.parameters.get("required", []))
        args = ", ".join(f"{k}{'' if k in req else '?'}: {v.get('type', 'string')}" for k, v in props.items())
        lines.append(f"- {t.name}({args}) – {t.description}")
    return "\n".join(lines)


XML_CALL = re.compile(r"<function=([\w.-]+)>(.*?)(?:</function>|$)", re.S)
XML_PARAM = re.compile(r"<parameter=([\w.-]+)>\s*(.*?)\s*</parameter>", re.S)


def parse_text_tool_calls(text: str, tool_names: set) -> list:
    calls = []
    # Format von Qwen/Hermes: <tool_call><function=name><parameter=x>wert</parameter></function></tool_call>
    for name, body in XML_CALL.findall(text or ""):
        if name in tool_names:
            args = {}
            for k, v in XML_PARAM.findall(body):
                v = v.strip()
                try:
                    args[k] = json.loads(v) if v[:1] in "[{" or v in ("true", "false") or re.fullmatch(r"-?\d+(\.\d+)?", v) else v
                except Exception:
                    args[k] = v
            calls.append({"id": "t_" + uuid.uuid4().hex[:10], "name": name, "arguments": args})
    if calls:
        return calls
    # Format <tool_call>{"name": ..., "arguments": ...}</tool_call> wird unten über das JSON erkannt
    for obj in extract_json_objects(text or ""):
        if not isinstance(obj, dict):
            continue
        name = obj.get("tool") or obj.get("name") or obj.get("function") or obj.get("action")
        args = obj.get("args", obj.get("arguments", obj.get("parameters", obj.get("input", {}))))
        if isinstance(args, str):
            args = repair_json(args) or {}
        if isinstance(name, dict):  # {"function": {"name":..,"arguments":..}}
            args = name.get("arguments", {})
            name = name.get("name")
        if name in tool_names and isinstance(args, dict):
            calls.append({"id": "t_" + uuid.uuid4().hex[:10], "name": name, "arguments": args})
    return calls


# ------------------------------------------------------------------ Einzelner Modell-Aufruf mit Ersatzmodellen
USED: ContextVar = ContextVar("flexano_used_models", default=None)  # welche Modelle in diesem Durchgang wirklich geantwortet haben


async def llm(models: list[str], messages: list, tools: list | None, emit, purpose: str = "", json_hint: bool = False) -> Reply:
    try:
        return await _llm_once(models, messages, tools, emit, purpose)
    except ProviderError as e:
        if not _is_limit(str(e)) or providers.FAST_FAIL.get():
            raise
        await emit({"type": "warn", "text": "Alle Modelle sind gerade am Limit – warte 25 Sekunden und versuche es nochmal …"})
        await asyncio.sleep(25)
        for m in models:  # Pause für diesen zweiten Versuch aufheben
            COOLDOWN.pop(m, None)
        try:
            return await _llm_once(models, messages, tools, emit, purpose)
        except ProviderError as e2:
            if _is_limit(str(e2)):
                raise ProviderError("Alle eingestellten Modelle sind gerade am Limit (zu viele Anfragen). "
                                    "Versuch es in ein paar Minuten nochmal – oder trag unter „Modelle & Keys“ weitere Anbieter "
                                    "ein (z. B. Cerebras, SambaNova, Mistral), dann hat Flexano mehr Ausweichmöglichkeiten.") from e2
            raise


def _is_limit(msg: str) -> bool:
    m = msg.lower()
    return (msg.startswith(("429", "402", "503", "413")) or "quota" in m or "rate limit" in m or "limit erreicht" in m or "am limit" in m
            or "zeitüberschreitung" in m)


async def _llm_once(models: list[str], messages: list, tools: list | None, emit, purpose: str = "") -> Reply:
    last_err = None
    mode = settings.get("boost.tool_mode", "auto")
    now = time.time()
    ready = [r for r in models if COOLDOWN.get(r, 0) <= now]
    # Modelle am Limit kommen ans Ende (nur falls alle anderen auch scheitern)
    for ref in ready + [r for r in models if r not in ready]:
        native = bool(tools) and mode != "json" and ref not in NO_NATIVE_TOOLS
        msgs = messages
        if tools and not native:
            msgs = [dict(m) for m in messages]
            msgs[0] = {"role": "system", "content": msgs[0]["content"] + "\n\n" + json_tool_instructions(tools)}
        temp = settings.get("models.temperature_free", 0.3) if _is_free_ref(ref) else None
        try:
            await emit({"type": "model", "model": ref, "purpose": purpose})
            rep = await providers.chat(ref, msgs, [t.schema() for t in tools] if native else None, temperature=temp)
        except ProviderError as e:
            if e.tools_unsupported and tools:
                NO_NATIVE_TOOLS.add(ref)
                store.log(f"{ref}: keine API-Werkzeuge → Text-JSON-Modus")
                try:
                    msgs = [dict(m) for m in messages]
                    msgs[0] = {"role": "system", "content": msgs[0]["content"] + "\n\n" + json_tool_instructions(tools)}
                    rep = await providers.chat(ref, msgs, None, temperature=temp)
                    native = False
                except ProviderError as e2:
                    last_err = e2
                    continue
            else:
                last_err = e
                msg = str(e)
                if _is_limit(msg):
                    # am Limit: eine Weile überspringen (Tageslimit länger)
                    pause = 3600 if ("quota" in msg.lower() or msg.startswith("402")) else 300
                    first = COOLDOWN.get(ref, 0) <= time.time()
                    COOLDOWN[ref] = time.time() + pause
                    if first:
                        store.log(f"{ref} am Limit – {pause // 60} Min. Pause: {msg[:200]}", "warn")
                        await emit({"type": "warn", "text": f"{ref} ist gerade am Limit – nehme {pause // 60} Min. lang ein Ersatzmodell"})
                else:
                    store.log(f"{ref} fehlgeschlagen ({purpose}): {e}", "warn")
                    await emit({"type": "warn", "text": f"{ref}: {msg[:200]} – versuche Ersatzmodell"})
                continue
        if tools and not rep.tool_calls:
            names = {t.name for t in tools}
            rep.tool_calls = parse_text_tool_calls(rep.text, names)
            if rep.tool_calls:
                rep.raw = None  # Text-Aufrufe nicht als Original zurückgeben
        if not rep.text and not rep.tool_calls and not rep.raw:
            last_err = ProviderError(f"{ref} gab eine leere Antwort")
            continue
        used = USED.get()
        if used is not None:
            used.append({"ref": ref, "purpose": purpose, "helper": False})
        return rep
    raise last_err or ProviderError("Kein Modell verfügbar")


# ------------------------------------------------------------------ Kontext klein halten
async def compact(messages: list, models: list, emit) -> list:
    limit = settings.get("boost.context_chars", 60000)
    size = sum(len(str(m.get("content") or "")) + len(json.dumps(m.get("tool_calls") or [])) for m in messages)
    if size <= limit or len(messages) < 8:
        return messages
    sys, rest = messages[0], messages[1:]
    # Schnitt bei einer Nutzer-Nachricht, damit keine Werkzeug-Ergebnisse verwaisen
    keep_from = len(rest) - 6
    while keep_from > 0 and rest[keep_from]["role"] != "user":
        keep_from -= 1
    if keep_from <= 0:
        # nur Werkzeug-Ergebnisse kürzen
        for m in rest[:-4]:
            if m["role"] == "tool" and len(m["content"]) > 800:
                m["content"] = m["content"][:800] + " …[gekürzt]"
        return messages
    old, new = rest[:keep_from], rest[keep_from:]
    text = "\n".join(f"{m['role']}: {str(m.get('content') or '')[:1500]}" for m in old)[-30000:]
    try:
        rep = await llm(models, [{"role": "system", "content": "Fasse den bisherigen Verlauf knapp zusammen: Ziele, Ergebnisse, offene Punkte, wichtige Fakten/Dateien."},
                                 {"role": "user", "content": text}], None, emit, "zusammenfassen")
        summary = rep.text
    except Exception:
        summary = text[-4000:]
    await emit({"type": "status", "text": "Älterer Verlauf zusammengefasst"})
    return [sys, {"role": "user", "content": "[Zusammenfassung des bisherigen Verlaufs]\n" + summary}] + new


# ------------------------------------------------------------------ Werkzeug-Schleife
async def tool_loop(models: list, messages: list, tools: list, ctx: Ctx, max_rounds: int, purpose="arbeiten") -> tuple[str, list]:
    seen: dict[str, int] = {}
    for rnd in range(max_rounds):
        limit = min(x for x in (ctx.stats.get("deadline"), ctx.stats.get("step_deadline"), float("inf")) if x)
        if time.time() > limit:
            await ctx.emit({"type": "warn", "text": "Zeit für diesen Teil ist um – fasse zusammen, was ich habe."})
            break
        if ctx.inbox and ctx.depth == 0:  # Nutzer hat während der Arbeit etwas geschrieben
            extra = list(ctx.inbox)
            ctx.inbox.clear()
            messages.append({"role": "user", "content": "[Nachricht des Nutzers, während du arbeitest – berücksichtige sie ab jetzt:]\n" + "\n".join(extra)})
            ctx.stats.setdefault("steer_notes", []).extend(extra)
            await ctx.emit({"type": "steer", "texts": extra, "consumed": True})
        messages = await compact(messages, models, ctx.emit)
        rep = await llm(models, messages, tools, ctx.emit, purpose)
        if rep.thinking:
            await ctx.emit({"type": "thinking", "text": rep.thinking[:3000]})
        if not rep.tool_calls:
            if junk_answer(rep.text) and not ctx.stats.get("_junk_warned_" + str(id(messages))):
                ctx.stats["_junk_warned_" + str(id(messages))] = True
                messages.append({"role": "assistant", "content": rep.text})
                messages.append({"role": "user", "content": "Das war weder eine gültige Werkzeug-Benutzung noch eine Antwort. "
                                                           "Benutze die Werkzeuge über die Werkzeug-Funktion – oder antworte jetzt in normalem Text."})
                continue
            messages.append({"role": "assistant", "content": rep.text})
            return rep.text, messages
        visible = rep.text if rep.raw is not None else _strip_json_blocks(rep.text)
        if visible.strip():
            await ctx.emit({"type": "text", "text": visible[:2000]})
        amsg = {"role": "assistant", "content": rep.text if rep.raw is not None else visible, "tool_calls": rep.tool_calls}
        if rep.raw is not None:
            amsg["raw"], amsg["raw_model"] = rep.raw, providers.split_ref(rep.model)[1]
        messages.append(amsg)

        async def do(tc):
            key = tc["name"] + json.dumps(tc["arguments"], sort_keys=True)
            seen[key] = seen.get(key, 0) + 1
            await ctx.emit({"type": "tool_call", "id": tc["id"], "name": tc["name"], "args": tc["arguments"]})
            if seen[key] >= 3:
                res, err = "Du rufst dieses Werkzeug zum 3. Mal genauso auf. Ändere dein Vorgehen oder antworte mit dem, was du hast.", True
            else:
                res, err = await run_tool(tc["name"], tc["arguments"], ctx)
            await ctx.emit({"type": "tool_result", "id": tc["id"], "name": tc["name"], "result": res[:3000], "error": err})
            return {"role": "tool", "tool_call_id": tc["id"], "name": tc["name"], "content": res, "is_error": err}

        results = await asyncio.gather(*(do(tc) for tc in rep.tool_calls))
        messages.extend(results)
        if ctx.stats.get("cancel"):
            return "Abgebrochen.", messages
    # Runden aufgebraucht → ohne Werkzeuge abschließen
    messages.append({"role": "user", "content": "Du hast die maximale Anzahl an Werkzeug-Runden erreicht. Fasse jetzt zusammen, was du erreicht hast und was fehlt."})
    rep = await llm(models, messages, None, ctx.emit, "abschließen")
    text = rep.text if not junk_answer(rep.text) else "Ich konnte diesen Teil nicht abschließen. Gefunden habe ich:\n" + evidence_from(messages)[-2500:]
    messages.append({"role": "assistant", "content": text})
    return text, messages


def _strip_json_blocks(text: str) -> str:
    import re
    return re.sub(r"```(?:json)?\s*\{.*?\}\s*```", "", text or "", flags=re.S).strip()


async def ask_json(models: list, system: str, user: str, emit, purpose: str, default: dict) -> dict:
    """Fragt ein Modell nach JSON und repariert die Antwort. Zwei Versuche."""
    msgs = [{"role": "system", "content": system + "\n\nAntworte NUR mit gültigem JSON, ohne Erklärung."},
            {"role": "user", "content": user}]
    for _ in range(2):
        try:
            rep = await llm(models, msgs, None, emit, purpose)
        except ProviderError:
            return default
        used = USED.get()
        if used:
            used[-1]["helper"] = True  # Hilfsaufgabe (Plan, Prüfen …), nicht die Antwort selbst
        objs = extract_json_objects(rep.text)
        if objs and isinstance(objs[0], dict):
            return objs[0]
        msgs.append({"role": "assistant", "content": rep.text})
        msgs.append({"role": "user", "content": "Das war kein gültiges JSON. Bitte NUR das JSON-Objekt."})
    return default


# ------------------------------------------------------------------ Stärke-Regler
STRENGTH = {
    "schnell": {"label": "Schnell", "effort": "low", "over": {"plan": False, "verify_steps": False, "final_check": False, "council": 0,
                                                              "self_consistency": 1, "max_step_retries": 0, "max_tool_rounds": 8, "max_task_minutes": 4}},
    "medium": {"label": "Medium", "effort": "medium", "over": {"plan": True, "verify_steps": True, "final_check": False, "council": 0,
                                                              "self_consistency": 1, "max_step_retries": 1, "max_tool_rounds": 10, "max_task_minutes": 6}},
    "stark": {"label": "Stark", "effort": "high", "over": {"plan": True, "verify_steps": True, "final_check": True, "council": 0,
                                                          "self_consistency": 1, "max_step_retries": 2, "max_tool_rounds": 12, "max_task_minutes": 8}},
    "ultra": {"label": "Ultra", "effort": "max", "over": {"plan": True, "verify_steps": True, "final_check": True, "council": 3,
                                                         "self_consistency": 2, "max_step_retries": 3, "max_tool_rounds": 18, "max_task_minutes": 15}},
    "eigene": {"label": "Eigene", "effort": "", "over": {}},
}


CHECKER = {
    "aus": "",
    "locker": ("Du bist ein wohlwollender Prüfer. Lehne NUR ab, wenn das Ergebnis eindeutig falsch ist, die verlangte Aktion gar nicht "
               "ausgeführt wurde oder offensichtlich etwas Wichtiges fehlt. Kleinigkeiten, Formulierungen und fehlende Extras sind ok. Im Zweifel: ok."),
    "normal": ("Du bist ein sorgfältiger Prüfer. Prüfe, ob der Schritt erledigt ist. Achte auf erfundene Fakten, Rechenfehler, nicht ausgeführte "
               "Aktionen und Fehler in den Werkzeug-Ergebnissen. Wenn die Werkzeug-Ergebnisse das Ziel belegen, ist es ok – auch wenn die "
               "Antwort nicht jede Zahl wiederholt."),
    "streng": ("Du bist ein strenger Prüfer. Prüfe, ob der Schritt wirklich vollständig erledigt ist. Achte auf erfundene Fakten, "
               "Rechenfehler, nicht ausgeführte Aktionen, Lücken und Fehler in den Werkzeug-Ergebnissen."),
}


def boost_for(strength: str | None) -> dict:
    s = (strength or settings.get("boost.strength") or "stark").lower()
    b = {**(settings.get("boost") or {}), **STRENGTH.get(s, STRENGTH["stark"])["over"]}
    chk = settings.get("boost.checker") or "normal"
    if chk == "aus":
        b["verify_steps"] = False
    elif chk == "locker":
        b["max_step_retries"] = min(int(b.get("max_step_retries", 1)), 1)
    elif chk == "streng":
        b["max_step_retries"] = int(b.get("max_step_retries", 2)) + 1
        b["final_check"] = True
    b["checker"] = chk
    return b


def _short(text: str, n: int = 220) -> str:
    t = re.sub(r"[#*`>|]+", "", (text or "")).strip()
    t = re.sub(r"\s+", " ", t)
    return (t[:n].rsplit(" ", 1)[0] + " …") if len(t) > n else t


# ------------------------------------------------------------------ Hauptablauf

# ------------------------------------------------------------------ Gedächtnis-Regler (0 = nichts … 4 = alles)
MEMORY = {
    0: {"label": "Nichts merken", "window": 10, "facts": 0, "recall": 0},
    1: {"label": "Wenig", "window": 20, "facts": 0, "recall": 0},
    2: {"label": "Normal", "window": 40, "facts": 4, "recall": 0},
    3: {"label": "Viel", "window": 80, "facts": 6, "recall": 3},
    4: {"label": "Alles", "window": 150, "facts": 10, "recall": 6},
}
MEMORY_PROMPT = {
    2: ("Merke dir wichtige, dauerhafte Dinge aus diesem Austausch. 'user' = über den Nutzer: Name, Familie & Freunde (mit Namen), Wohnort, Beruf, "
        "Vorlieben und Abneigungen, Gewohnheiten, Geräte, Hobbys, laufende Projekte und Ziele, Wünsche, wie er angesprochen werden will. "
        "'memory' = gleichbleibendes Wissen über seinen PC/seine Umgebung (Programme, Ordner, Konten, Abläufe). "
        "KEINE Momentaufnahmen (Wetter, Preise, Nachrichten, Speicher, Rechenergebnisse)."),
    3: ("Merke dir alles, was später nützlich sein kann. 'user' = über den Nutzer: Name, Familie & Freunde (mit Namen), Wohnort, Beruf, Vorlieben, "
        "Abneigungen, Gewohnheiten, Geräte, Hobbys, laufende Projekte, Ziele, Pläne, Entscheidungen und Absprachen mit dir, Meinungen. "
        "'memory' = Wissen über seinen PC/seine Umgebung und wichtige Ergebnisse aus Aufgaben (wo etwas gespeichert ist, was eingerichtet wurde). "
        "Bei Plänen mit Datum das Datum dazuschreiben. KEINE Momentaufnahmen wie Wetter oder Preise."),
    4: ("Merke dir alles Erwähnenswerte aus diesem Austausch, was du später wissen solltest: Fakten über den Nutzer und die Menschen in seinem Leben, "
        "Vorlieben, Pläne (mit Datum), Entscheidungen, Absprachen, Projekte, Ergebnisse von Aufgaben (wo etwas liegt, was gemacht wurde), "
        "Wissen über PC und Umgebung. Lieber ein Fakt zu viel als zu wenig – aber keine reinen Wiederholungen."),
}
MEMORY_PROMPT[0] = MEMORY_PROMPT[1] = MEMORY_PROMPT[2]
MEMORY_PROMPT_TAIL = (" Jeder Fakt als kurzer, eigenständiger Satz (z. B. „Der Hund des Nutzers heißt Bello.“). Nichts aus Test- oder Beispiel-Aufträgen. "
                      "NICHTS über dich selbst (deinen Namen, dass du eine KI bist, welches Modell gerade läuft). Nichts, was schon bekannt ist. "
                      "Wenn es nichts Neues gibt, leere Listen.\n" + 'Format: {"user": ["…"], "memory": ["…"]}')


def memory_level() -> int:
    try:
        return max(0, min(4, int(settings.get("memory.level", 2))))
    except Exception:
        return 2


def memory_context(mem: int, session_id: str, earlier: list, user_text: str, incognito: bool = False) -> str:
    """Zusatz für die Anweisung: wie Flexano mit dem Gedächtnis umgeht, früher im Gespräch, frühere Gespräche."""
    out = ["\n\n## Gedächtnis (Stufe %d von 4: %s)" % (mem, MEMORY[mem]["label"])]
    if mem == 0:
        out.append("Der Nutzer möchte, dass du dir nichts dauerhaft merkst. Speichere nichts mit dem memory-Werkzeug.")
    else:
        out.append("Sagt der Nutzer „merk dir …“, „vergiss nicht …“ oder Ähnliches, speichere es SOFORT mit dem memory-Werkzeug (target user oder memory) "
                   "und bestätige kurz. Fragt er, was du über ihn weißt, antworte aus „Was du über den Nutzer weißt“. "
                   "Sagt er „vergiss …“, entferne es mit dem memory-Werkzeug.")
    if earlier:
        sess = store.session_get(session_id) or {}
        summ = (sess.get("early_summary") or "").strip()
        if summ:
            out.append(f"## Früher in diesem Gespräch (Zusammenfassung von {len(earlier)} älteren Nachrichten)\n{summ[:4000]}")
        else:
            out.append("## Früher in diesem Gespräch (Auszug)\n" + "\n".join(f"{m['role']}: {str(m['content'])[:200]}" for m in earlier[-8:]))
    if MEMORY[mem]["recall"] and not incognito:
        hits = store.recall(user_text, session_id, MEMORY[mem]["recall"])
        if hits:
            out.append("## Aus früheren Gesprächen (nur nutzen, wenn es zur Frage passt)\n" + "\n".join(
                f"- „{h['title'] or 'Gespräch'}“ ({time.strftime('%d.%m.%Y', time.localtime(h['updated'] or 0))}): {h['snip']}" for h in hits))
    return "\n".join(out)


async def summarize_earlier(sid: str, earlier: list):
    """Den älteren Teil eines langen Gesprächs zusammenfassen (wird bei den nächsten Antworten mitgegeben)."""
    sess = store.session_get(sid) or {}
    if len(earlier) - int(sess.get("early_upto") or 0) < 6 and sess.get("early_summary"):
        return  # erst wieder, wenn genug Neues dazugekommen ist
    old = sess.get("early_summary") or ""
    new = earlier[int(sess.get("early_upto") or 0):] if old else earlier
    text = "\n".join(f"{m['role']}: {str(m['content'])[:1200]}" for m in new)[-12000:]
    models = _usable(settings.get("models.free_fast")) + _usable(settings.get("models.free_main"))
    for ref in models[:3]:
        try:
            rep = await providers.chat(ref, [{"role": "system", "content": "Du pflegst die Zusammenfassung eines langen Gesprächs. Ergänze die bisherige Zusammenfassung um "
                                              "die neuen Nachrichten. Behalte ALLE wichtigen Fakten, Namen, Zahlen, Entscheidungen, Ergebnisse und offenen Punkte. "
                                              "Höchstens 15 knappe Stichpunkte, " + i18n.reply_language_name() + "."},
                                             {"role": "user", "content": f"Bisherige Zusammenfassung:\n{old or '(noch keine)'}\n\nNeue Nachrichten:\n{text}"}], max_tokens=900)
            if rep.text.strip():
                store.session_update(sid, early_summary=rep.text.strip()[:4000], early_upto=len(earlier))
                return
        except Exception:
            continue



# ------------------------------------------------------------------ Sprechen/Anruf: schnelles Modell vorne, großes im Hintergrund
HEAVY = re.compile(r"recherchier|such (mir )?(alles|ausführlich)|vergleich|analysier|programmier|code |skript|erstell\w* (mir )?(eine?n? )?(datei|programm|website|webseite|"
                   r"präsentation|tabelle|bericht|dokument|app)|schreib\w* (mir )?(einen|eine) (bericht|text|artikel|brief|aufsatz)|install|einricht|"
                   r"fass\w* .*(datei|pdf|dokument|ordner) zusammen|plan(e|ung) .* (reise|woche|projekt)|bau\w* (mir )?", re.I)


VOICE_TOOLS = {"now", "calculator", "weather", "web_search", "wikipedia", "pc", "desktop", "calendar", "memory", "todo", "notify_user",
               "call_user", "open_with", "schedule_create", "ask_user", "secret_list", "show", "image_generate"}
VOICE_FAST = ["groq:openai/gpt-oss-120b", "cerebras:gpt-oss-120b", "groq:qwen/qwen3.8-27b", "sambanova:Meta-Llama-3.3-70B-Instruct",
              "gemini:gemini-3.1-flash-lite"]


async def voice_is_heavy(R: dict, text: str, history: list) -> bool:
    """Braucht das länger (Recherche, mehrere Schritte, Dateien, Code)? Dann lieber im Hintergrund."""
    if len(text) > 300 or HEAVY.search(text):
        return True
    j = await ask_json(R.get("fast") or R["worker"],
                       "Entscheide für einen Sprachassistenten im Telefongespräch: Ist die Bitte schnell erledigt (Smalltalk, Wissensfrage, kurze Rechnung, "
                       "Uhrzeit, Wetter, kleine PC-Aktion wie Lautstärke oder ein Programm öffnen) oder eine SCHWERE Aufgabe (Recherche über mehrere Quellen, "
                       "mehrere Arbeitsschritte, Dateien oder Programme erstellen/bearbeiten, Code, dauert länger als ca. 20 Sekunden)?",
                       f"Bitte: {text[:600]}\n\nAntworte als JSON: {{\"schwer\": true oder false}}", lambda ev: asyncio.sleep(0), "einordnen", {"schwer": False})
    return bool(j.get("schwer"))


async def background_task(task: str, history: list, voice_sid: str):
    """Das große Modell erledigt die Aufgabe in Ruhe; danach erfährst du das Ergebnis im Gespräch (oder per Push)."""
    from . import push
    ctxt = "\n".join(f"{m['role']}: {str(m['content'])[:300]}" for m in history[-6:])
    bsid = store.new_session(source="hintergrund")
    store.rename_session(bsid, "🔧 " + task.strip().split("\n")[0][:55])

    async def quiet(ev):
        pass
    full = task + (f"\n\n(Kommt aus einem Sprachgespräch. Bisheriger Verlauf:\n{ctxt})" if ctxt else "")
    providers.FAST_FAIL.set(False)  # im Hintergrund darf gewartet werden
    try:
        ans = await Agent(quiet, source="hintergrund").run(full, bsid)
    except Exception as e:
        ans = f"⚠️ Das hat nicht geklappt: {e}"
    short = ans
    try:
        R = roles(int(settings.get("regler.level", 0)))
        rep = await llm(R.get("fast") or R["worker"], [{"role": "system", "content": "Fasse das Ergebnis für ein Telefongespräch in 1 bis 3 kurzen, gesprochenen Sätzen "
                                                       "zusammen. Ohne Markdown, ohne Aufzählungen, ohne Links. Nenne das Wichtigste."},
                                                      {"role": "user", "content": f"Aufgabe: {task[:500]}\n\nErgebnis:\n{ans[:4000]}"}], None, lambda ev: asyncio.sleep(0), "zusammenfassen")
        short = rep.text.strip() or ans
    except Exception:
        short = ans[:400]
    store.add_message(voice_sid, {"role": "assistant", "content": "Ergebnis aus dem Hintergrund: " + short, "meta": {"background": bsid}})
    if push.BROADCAST:
        await push.BROADCAST({"type": "bg_done", "voice_session": voice_sid, "session": bsid, "text": short, "title": task[:80]})
    if not push.watching():
        await push.send("✅ Hintergrund-Aufgabe fertig", short[:300], "done", bsid)


class Agent:
    def __init__(self, emit, source="dashboard", profile: dict | None = None, depth: int = 0, regler: int | None = None,
                 incognito: bool = False, strength: str | None = None, voice: bool = False):
        self.incognito = incognito
        self.voice = voice
        self.strength = (strength or settings.get("boost.strength") or "stark").lower()
        if self.strength not in STRENGTH:
            self.strength = "stark"
        self.emit_cb = emit
        self.source = source
        self.profile = profile
        self.depth = depth
        self.regler = regler
        self.run_id = uuid.uuid4().hex[:10]

    async def emit(self, ev: dict):
        ev.setdefault("ts", time.time())
        if self.depth:
            ev["depth"] = self.depth
        # Live-Anzeige: was macht Flexano gerade?
        run = ACTIVE_RUNS.get(self.run_id)
        if run is not None and ev["type"] in ("status", "plan", "step", "tool_call", "check", "model", "warn", "subagent"):
            desc = {"tool_call": lambda: f"🔧 {ev.get('name')} {json.dumps(ev.get('args'), ensure_ascii=False)[:80]}",
                    "step": lambda: f"Schritt {ev.get('index', 0) + 1}: {ev.get('goal', '')[:80]}",
                    "model": lambda: f"denkt mit {ev.get('model')} ({ev.get('purpose')})",
                    "plan": lambda: f"Plan mit {len(ev.get('steps', []))} Schritten"}.get(ev["type"], lambda: str(ev.get("text") or ev.get("problem") or ev["type"])[:100])()
            run["activity"] = desc
            run["log"] = (run.get("log", []) + [f"{time.strftime('%H:%M:%S')} {desc}"])[-40:]
        try:
            await self.emit_cb(ev)
        except Exception:
            swallowed()
        if ev["type"] in ("subagent", "start", "final"):
            try:
                from .server import broadcast
                await broadcast({"type": "team_live", "event": ev["type"], "agent": ev.get("agent") if ev["type"] == "subagent" else (self.profile or {}).get("name", ""),
                                 "state": ev.get("state") or ev["type"], "depth": self.depth, "task": (ev.get("task") or "")[:120]})
            except Exception:
                swallowed()

    async def approve(self, tool: str, reason: str, args: dict | None = None) -> bool:
        aid = uuid.uuid4().hex[:8]
        fut = asyncio.get_running_loop().create_future()
        APPROVALS[aid] = {"id": aid, "tool": tool, "reason": reason, "args": args or {}, "future": fut,
                          "source": self.source, "ts": time.time()}
        await self.emit({"type": "approval", "id": aid, "tool": tool, "reason": reason})
        if self.source == "telegram" or settings.get("telegram.enabled"):
            from . import telegram
            asyncio.create_task(telegram.ask_approval(aid, tool, reason))
        try:
            return await asyncio.wait_for(fut, settings.get("tools.approval_timeout", 300))
        except asyncio.TimeoutError:
            await self.emit({"type": "status", "text": "Keine Antwort auf Erlaubnis – abgelehnt."})
            return False
        finally:
            APPROVALS.pop(aid, None)

    async def ask(self, question: str, options: list | None = None, multi: bool = False, secret: dict | None = None) -> str | None:
        """Stellt dem Nutzer eine Frage und wartet auf die Antwort (None = keine Antwort)."""
        qid = uuid.uuid4().hex[:8]
        fut = asyncio.get_running_loop().create_future()
        opts = [str(o)[:80] for o in (options or [])][:8]
        QUESTIONS[qid] = {"id": qid, "question": question, "options": opts, "multi": multi, "future": fut,
                          "source": self.source, "ts": time.time(), "secret": secret}
        await self.emit({"type": "question", "id": qid, "question": question, "options": opts, "multi": multi, "secret": secret})
        try:
            from .server import broadcast
            await broadcast({"type": "question", "id": qid, "question": question, "options": opts, "multi": multi, "source": self.source, "secret": secret})
        except Exception:
            swallowed()
        if self.source == "telegram" or settings.get("telegram.enabled"):
            from . import telegram
            asyncio.create_task(telegram.ask_question(qid, question + ("\n\n🔐 Schick mir den Wert als Antwort – ich lege ihn sofort in den Tresor und lösche deine Nachricht." if secret else ""), opts))
        try:
            return await asyncio.wait_for(fut, float(settings.get("ask.timeout", 600) or 600))
        except asyncio.TimeoutError:
            return None
        finally:
            QUESTIONS.pop(qid, None)
            try:
                from .server import broadcast
                await broadcast({"type": "question_done", "id": qid})
            except Exception:
                swallowed()

    async def spawn(self, task: str, agent_name: str, parent: Ctx) -> str:
        prof = store.agent_get(agent_name) if agent_name else None
        sub = Agent(self.emit_cb, source="subagent", profile=prof, depth=self.depth + 1,
                    regler=(prof or {}).get("regler") if (prof or {}).get("regler") is not None else self.regler)
        sid = store.new_session(title=f"Sub-Agent: {task[:50]}", source="subagent", agent=agent_name)
        return await sub.run(task, sid)

    async def run(self, user_text: str, session_id: str, images: list | None = None, files: list | None = None) -> str:
        used_tok = USED.set([])
        try:
            return await self._run(user_text, session_id, images, files)
        finally:
            USED.reset(used_tok)

    async def _run(self, user_text: str, session_id: str, images: list | None = None, files: list | None = None) -> str:
        level = self.regler if self.regler is not None else int(settings.get("regler.level", 0))
        R = roles(level, self.profile)
        if R["note"]:
            await self.emit({"type": "warn", "text": R["note"]})
        level = R["level"]
        weak = level < 3 and settings.get("boost.enabled", True)
        allowed = (self.profile or {}).get("tools") or None
        tools = active_tools(allowed)
        if self.depth >= settings.get("agents.max_depth", 2):
            tools = [t for t in tools if t.name != "delegate"]
        if self.incognito:  # nichts merken, nichts lernen
            tools = [t for t in tools if t.name not in ("memory", "skill_save", "session_search")]
        # Anhänge (Video, Musik, Dateien) in Text + Bilder umwandeln
        if files:
            from .features import prepare_attachments
            extra, more = await prepare_attachments(files, user_text, self.emit)
            if extra:
                user_text = (user_text or "Schau dir den Anhang an.") + "\n\n" + extra
            images = (images or []) + more
        # Bilder: direkt ans Hauptmodell (wenn es sehen kann) oder ein Bild-Modell beschreibt sie für jedes Textmodell
        self._imgs = None
        vm = settings.get("models.vision_mode") or "automatisch"
        can_see = bool(R["worker"]) and (R["worker"][0] in _usable(settings.get("models.vision") or []) or R["level"] == 3)
        if images and (vm == "direkt" or (vm == "automatisch" and can_see)):
            self._imgs = images
            await self.emit({"type": "status", "text": f"Gebe {len(images)} Bild(er) direkt an {R['worker'][0]}"})
            images = None
        if images:
            from .features import describe_images
            await self.emit({"type": "status", "text": f"Schaue mir {len(images)} Bild(er) an …"})
            desc = await describe_images(images, user_text)
            await self.emit({"type": "text", "text": "👁 " + desc[:1500]})
            user_text = (user_text or "Was ist auf dem Bild?") + f"\n\n[Angehängte Bilder – Beschreibung durch das Bild-Modell]\n{desc}"
        ctx = Ctx(emit=self.emit, approve=self.approve, ask=self.ask if self.depth == 0 and self.source != "subagent" else None,
                  session_id=session_id, depth=self.depth,
                  spawn=self.spawn, allowed=allowed, source=self.source, agent=(self.profile or {}).get("name", ""))
        ACTIVE_RUNS[self.run_id] = {"session": session_id, "ctx": ctx, "started": time.time(), "task": user_text[:200], "activity": "startet",
                                     "aio": asyncio.current_task() if self.depth == 0 and self.source == "dashboard" else None}
        from .providers import EFFORT
        EFFORT.set(STRENGTH[self.strength]["effort"])
        ctx.stats["strength"] = self.strength
        minutes = float(boost_for(self.strength).get("max_task_minutes", 8) or 0)
        if minutes and self.depth == 0:
            ctx.stats["deadline"] = time.time() + minutes * 60
        await self.emit({"type": "start", "run_id": self.run_id, "level": level, "level_text": REGLER_TEXT[level],
                         "worker": R["worker"][:1], "session": session_id, "strength": self.strength,
                         "strength_label": STRENGTH[self.strength]["label"]})

        from . import extensions
        hinfo = {"source": self.source, "session": session_id, "depth": self.depth}
        if self.depth == 0:
            user_text = await extensions.hook_message(user_text, hinfo)
        raw = [m for m in store.get_messages(session_id) if m["role"] in ("user", "assistant")]
        history = []
        for m in raw:  # abgebrochene Aufträge (und ihre Frage) nicht weiter bearbeiten
            if m["role"] == "assistant" and str(m.get("content", "")).startswith("⏹ Abgebrochen"):
                if history and history[-1]["role"] == "user":
                    history.pop()
                continue
            history.append(m)
        if history and history[-1]["role"] == "user" and self.depth == 0:  # unbeantwortete Frage (z. B. nach Absturz) nicht doppelt bearbeiten
            history.pop()
        mem = memory_level()
        win = MEMORY[mem]["window"]
        earlier, history = (history[:-win], history[-win:]) if len(history) > win else ([], history)
        store.add_message(session_id, {"role": "user", "content": user_text})
        if not history and not earlier:
            store.rename_session(session_id, user_text.strip().split("\n")[0][:60] or "Gespräch")
        system = build_system(user_text, self.profile, weak, tools)
        if self.depth == 0 and R.get("worker"):
            ref = R["worker"][0]
            prov = (settings.providers().get(ref.split(":", 1)[0]) or {}).get("label", ref.split(":", 1)[0])
            system += (f"\n\n## Technik (wenn der Nutzer fragt)\nDu bist {(self.profile or {}).get('name') or settings.get('general.name') or 'Flexano'}. Gerade denkst du mit dem KI-Modell „{ref.split(':', 1)[1]}“ über {prov} "
                       f"(Regler {R['level']}, Stärke {STRENGTH.get(self.strength, {}).get('label', self.strength)}). Bei Ausfällen springen automatisch Ersatz-Modelle ein.")
        if self.depth == 0:
            system += memory_context(mem, session_id, earlier, user_text, self.incognito)
        if getattr(self, "extra_context", ""):
            system += "\n\n## Situation\n" + self.extra_context
        if self.voice:
            system += ("\n\n## Sprechmodus\nDeine Antwort wird laut vorgelesen. Antworte wie im Gespräch: kurz (meist 1–3 Sätze), natürlich, "
                       "ohne Markdown, ohne Sternchen, ohne Tabellen, ohne Aufzählungszeichen, ohne Emojis und ohne Links. Zahlen und Uhrzeiten so, "
                       "wie man sie spricht. Kommentiere nie deine eigenen Emojis oder Formatierungen.")
        sess = store.session_get(session_id) or {}
        if sess.get("project") and self.depth == 0:
            system += "\n\n" + store.project_context(sess["project"], session_id)
        trace = {"steps": [], "level": level}
        fast_voice = self.voice and self.depth == 0 and self.source == "dashboard" and (settings.get("voice.call_model") or "schnell") == "schnell"
        ff_tok = providers.FAST_FAIL.set(True) if fast_voice else None
        try:
            quick = None
            if self.depth == 0:
                try:
                    from .studio import FORCE, directives
                    FORCE.set(directives(user_text))  # „diesmal mit …“ aus dem „+“-Menü
                except Exception:
                    swallowed()
            if self.depth == 0 and not files and not self._imgs:
                try:
                    from .grundlagen import tv_quick
                    quick = await tv_quick(user_text, ctx)
                except Exception as e:
                    store.log(f"Fernseher-Schnellbefehl: {e}", "warn")
            if quick is not None:  # „Mach Netflix an“ & Co.: sofort, ohne auf ein KI-Modell zu warten
                answer = quick
            elif fast_voice:  # Sprechen/Anruf „Schnell“: kleines Modell antwortet sofort, Schweres läuft im Hintergrund mit dem großen
                if await voice_is_heavy(R, user_text, history):
                    asyncio.create_task(background_task(user_text, history, session_id))
                    answer = "Alles klar, darum kümmere ich mich im Hintergrund. Ich sag dir Bescheid, sobald ich fertig bin."
                    await self.emit({"type": "status", "text": "Schwere Aufgabe → läuft im Hintergrund mit dem großen Modell"})
                else:
                    tools = [t for t in tools if t.name in VOICE_TOOLS]  # kleine Anfrage = schnell (Schweres läuft ja im Hintergrund)
                    quick = _usable(settings.get("voice.fast_models") or VOICE_FAST)  # große Modelle auf sehr schneller Hardware zuerst
                    R = {**R, "worker": list(dict.fromkeys(quick + (R.get("fast") or []) + (R.get("worker") or [])))}
                    self.strength = "schnell"
                    system += (f"\n\nDu führst gerade ein lockeres Gespräch: plaudere, erzähle Witze, beantworte Fragen, gib Tipps – du bist nicht nur zum "
                               f"Ausführen von Befehlen da. Antworte freundlich und natürlich in 1–3 Sätzen.\n"
                               f"WICHTIG – genau jetzt ist: {_jetzt()} Uhr. Nutze genau diese Zeit, rate nie.")
                    answer = await self._direct(R, system, history, user_text, tools, ctx)
            elif not weak:
                answer = await self._direct(R, system, history, user_text, tools, ctx)
            else:
                answer = await self._boosted(R, system, history, user_text, tools, ctx, trace)
        except asyncio.CancelledError:
            if ff_tok:
                providers.FAST_FAIL.reset(ff_tok)
            store.add_message(session_id, {"role": "assistant", "content": "⏹ Abgebrochen.", "meta": {"cancelled": True}})
            ACTIVE_RUNS.pop(self.run_id, None)
            raise
        except ProviderError as e:
            answer = f"⚠️ {e}"
            await self.emit({"type": "error", "text": str(e)})
        except Exception as e:
            store.log(f"Agent-Fehler: {e!r}", "error")
            answer = f"⚠️ Interner Fehler: {e}"
            await self.emit({"type": "error", "text": str(e)})
        finally:
            ACTIVE_RUNS.pop(self.run_id, None)
            if ff_tok and providers.FAST_FAIL.get():
                try:
                    providers.FAST_FAIL.reset(ff_tok)
                except ValueError:
                    pass
        if self.depth == 0:
            answer = await extensions.hook_answer(answer, {**hinfo, "question": user_text})
        used = USED.get() or []
        main = [u["ref"] for u in used if not u["helper"]]
        answered_by = main[-1] if main else (used[-1]["ref"] if used else "")
        helpers = list(dict.fromkeys(u["ref"] for u in used if u["ref"] != answered_by))
        store.add_message(session_id, {"role": "assistant", "content": answer,
                                       "meta": {"level": level, "tools": ctx.stats["tools"][-50:], "steps": trace["steps"],
                                                "model": answered_by, "helpers": helpers}})
        leftover = list(ctx.inbox)
        ctx.inbox.clear()
        await self.emit({"type": "final", "text": answer, "session": session_id, "pending": leftover, "model": answered_by, "helpers": helpers})
        if self.incognito:
            store.delete_session(session_id)
        elif not answer.startswith("⚠️") and self.depth == 0:
            asyncio.create_task(self._learn(R, user_text, answer, ctx, trace))
            if earlier and mem >= 2:
                asyncio.create_task(summarize_earlier(session_id, earlier))
            if (store.session_get(session_id) or {}).get("project"):
                asyncio.create_task(summarize_session(session_id))
        return answer

    # ---------------- Direkter Ablauf (Premium oder Booster aus)
    async def _direct(self, R, system, history, user_text, tools, ctx):
        msgs = [{"role": "system", "content": system}] + history + [{"role": "user", "content": user_text, **({"images": self._imgs} if getattr(self, "_imgs", None) else {})}]
        rounds = boost_for(self.strength).get("max_tool_rounds", 15) * 2
        answer, msgs = await tool_loop(R["worker"], msgs, tools, ctx, rounds)
        answer, _ = await self._follow_inbox(R["worker"], msgs, answer, tools, ctx, rounds)
        return answer

    async def _follow_inbox(self, models, msgs, answer, tools, ctx, rounds):
        """Kam während der Arbeit noch eine Nachricht? Dann gleich weiterarbeiten statt aufzuhören."""
        for _ in range(3):
            if not ctx.inbox or self.depth:
                break
            await self.emit({"type": "status", "text": "Baue deine Zusatz-Nachricht noch ein …"})
            msgs = msgs + [{"role": "assistant", "content": answer}]
            answer, msgs = await tool_loop(models, msgs, tools, ctx, rounds)
        return answer, msgs

    # ---------------- Schlau-Booster
    async def _boosted(self, R, system, history, user_text, tools, ctx, trace):
        b = boost_for(self.strength)
        # 1) Einordnen
        kind = "task"
        if b.get("triage", True):
            convo = "\n".join(f"{m['role']}: {m['content'][:300]}" for m in history[-4:])
            j = await ask_json(R["fast"], "Ordne die letzte Nachricht ein. 'simple' = Smalltalk, Wissensfrage, Rechnung, Systeminfo abfragen, "
                                          "eine Websuche oder bis zu 3 einfache Aktionen. 'complex' = viele Schritte, die aufeinander aufbauen: "
                                          "Programme schreiben und testen, mehrere Dateien bearbeiten, gründliche Vergleiche/Berichte.\n"
                                          "category: code (Programmieren), research (Recherche/Fakten), pc (Computer bedienen/Dateien), "
                                          "creative (Texte, Ideen, Bilder), chat (Rest).\n"
                                          'Format: {"kind": "simple" oder "complex", "category": "code|research|pc|creative|chat"}',
                               f"Verlauf:\n{convo}\n\nLetzte Nachricht:\n{user_text}", self.emit, "einordnen", {"kind": "complex"})
            kind = "simple" if str(j.get("kind", "")).lower().startswith("simple") else "task"
            cat = str(j.get("category", "chat")).lower()
            route = _usable((settings.get("models.routes") or {}).get(cat) or [])
            if route and R["level"] < 3:
                R = {**R, "worker": route + [m for m in R["worker"] if m not in route]}
                await self.emit({"type": "status", "text": f"Aufgabe der Art „{cat}“ – nehme dafür {route[0]}"})
        await self.emit({"type": "status", "text": "Einfache Anfrage – antworte direkt" if kind == "simple" else "Größere Aufgabe – erstelle Plan"})

        if self._imgs and kind != "simple" and b.get("plan", True):  # große Aufgabe: Schritte brauchen eine Beschreibung
            from .features import describe_images
            user_text += "\n\n[Angehängte Bilder – Beschreibung]\n" + await describe_images(self._imgs, user_text)
            self._imgs = None
        if kind == "simple" or not b.get("plan", True):
            msgs = [{"role": "system", "content": system}] + history + [{"role": "user", "content": user_text, **({"images": self._imgs} if self._imgs else {})}]
            answer, msgs = await tool_loop(R["worker"], msgs, tools, ctx, b.get("max_tool_rounds", 15))
            answer, msgs = await self._follow_inbox(R["worker"], msgs, answer, tools, ctx, b.get("max_tool_rounds", 15))
            if b.get("final_check") and ctx.stats["tool_calls"] > 0:
                answer = await self._final_check(R, system, history, user_text, answer, "", ctx, msgs=msgs, tools=tools)
            return answer

        # 2) Planen
        convo = "\n".join(f"{m['role']}: {m['content'][:600]}" for m in history[-6:])
        tool_list = ", ".join(t.name for t in tools)
        plan = await ask_json(R["planner"],
                              "Du planst Aufgaben für einen KI-Assistenten mit Werkzeugen. Zerlege die Aufgabe in SO WENIGE Schritte wie nötig "
                              "(meist 1–5). Jeder Schritt muss für ein kleines Modell allein machbar sein und etwas NEUES erledigen. "
                              "KEINE Schritte zum Überprüfen, Verifizieren oder Zusammenfassen – das passiert danach automatisch. "
                              "Eine Recherche zu einer Frage ist EIN Schritt. Geht die ganze Aufgabe mit EINEM Komplett-Werkzeug "
                              "(project_build = Webseite/Spiel/App/Programm bauen oder ändern, feature_build = neue Flexano-Funktion, "
                              "deep_research = gründliche Recherche), ist das EIN einziger Schritt mit der KOMPLETTEN Aufgabe – nie nach "
                              "HTML/CSS/JavaScript o. Ä. aufteilen. "
                              f"Schreibe die Schritte auf {i18n.reply_language_name()}. Verfügbare Werkzeuge: {tool_list}.\n"
                              'Format: {"steps": [{"goal": "was genau tun", "done_when": "woran man sieht, dass es fertig ist"}]}',
                              f"Bisheriger Verlauf:\n{convo}\n\nAufgabe:\n{user_text}", self.emit, "planen",
                              {"steps": [{"goal": user_text, "done_when": "Die Aufgabe ist erledigt."}]})
        steps = [s for s in (plan.get("steps") or []) if isinstance(s, dict) and s.get("goal")][: b.get("max_steps_per_task", 12)]
        whole = whole_job_tool(user_text, {t.name for t in tools})
        if whole and len(steps) > 1:  # Projekt/Funktion am Stück bauen lassen – sonst bekommt das Werkzeug nur ein Teilstück
            steps = [{"goal": f"{user_text}\n(Komplett mit {whole} in EINEM Aufruf erledigen.)", "done_when": "Fertig gebaut und getestet."}]
        if not steps:
            steps = [{"goal": user_text, "done_when": "Die Aufgabe ist erledigt."}]
        await self.emit({"type": "plan", "steps": steps})

        # 3) Schritte ausführen
        results = []
        for i, step in enumerate(steps):
            if ctx.stats.get("cancel") or (ctx.stats.get("deadline") and time.time() > ctx.stats["deadline"]):
                break
            if ctx.stats.get("deadline"):  # fairer Zeitanteil pro Schritt, 90 s Reserve fürs Zusammenfassen
                left = ctx.stats["deadline"] - 90 - time.time()
                ctx.stats["step_deadline"] = time.time() + max(60, left / (len(steps) - i))
            res = await self._run_step(R, system, user_text, steps, i, results, tools, ctx)
            results.append(res)
            trace["steps"].append({"goal": step["goal"], "ok": res["ok"], "tries": res["tries"], "model": res["model"]})

        # 4) Antwort zusammenstellen
        summary = "\n\n".join(f"### Schritt {i + 1}: {steps[i]['goal']}\n{'✓' if r['ok'] else '✗'} {r['result']}" for i, r in enumerate(results))
        if ctx.stats.get("steer_notes") and self.depth == 0:
            user_text += "\n\n[Nachträgliche Wünsche des Nutzers – in der Antwort berücksichtigen:]\n" + "\n".join(f"- {n}" for n in ctx.stats["steer_notes"])
        if ctx.inbox and self.depth == 0:
            extra = list(ctx.inbox)
            ctx.inbox.clear()
            await self.emit({"type": "steer", "texts": extra, "consumed": True})
            user_text += "\n\n[Während der Arbeit hat der Nutzer noch geschrieben – unbedingt mit berücksichtigen/beantworten:]\n" + "\n".join(f"- {t}" for t in extra)
        synth_models = R["planner"] if R["level"] >= 2 else R["worker"]
        prompt = (f"Ursprüngliche Anfrage:\n{user_text}\n\nErgebnisse der Arbeitsschritte:\n{summary}\n\n"
                  "Schreibe jetzt die Antwort an den Nutzer. Nur auf Basis der Ergebnisse oben – nichts erfinden. "
                  "Wenn etwas nicht geklappt hat, sag es klar. Kurz und verständlich.")
        council = int(b.get("council", 0) or 0)
        try:
            return await self._synthesize(R, system, history, user_text, prompt, summary, council, synth_models, b, ctx)
        except ProviderError as e:
            await self.emit({"type": "warn", "text": str(e)[:300]})
            return f"⚠️ {e}\n\nDas habe ich bis dahin herausgefunden:\n\n{summary}"

    async def _synthesize(self, R, system, history, user_text, prompt, summary, council, synth_models, b, ctx):
        if council >= 2:
            answer = await self._council(R, system, history, user_text, prompt, summary, council)
        else:
            n = max(1, int(b.get("self_consistency", 1)))
            cands = []
            for _ in range(n):
                rep = await llm(synth_models, [{"role": "system", "content": system}] + history[-4:] + [{"role": "user", "content": prompt}], None, self.emit, "antwort schreiben")
                if junk_answer(rep.text):  # nochmal, diesmal ausdrücklich ohne Werkzeuge
                    rep = await llm(synth_models, [{"role": "system", "content": "Schreibe nur Text für den Nutzer. Du hast KEINE Werkzeuge."},
                                                   {"role": "user", "content": prompt}], None, self.emit, "antwort schreiben")
                cands.append(rep.text if not junk_answer(rep.text) else summary)
            answer = cands[0] if n == 1 else await self._pick_best(R, user_text, cands, summary)
        if b.get("final_check"):
            answer = await self._final_check(R, system, history, user_text, answer, summary, ctx)
        return answer

    async def _run_step(self, R, system, task, steps, i, prev, tools, ctx) -> dict:
        b = boost_for(self.strength)
        step = steps[i]
        plan_txt = "\n".join(f"{'✓' if j < i else ('→' if j == i else ' ')} {j + 1}. {s['goal']}" for j, s in enumerate(steps))
        prev_txt = "\n".join(f"Schritt {j + 1}: {r['result'][:1500]}" for j, r in enumerate(prev)) or "(noch keine)"
        await self.emit({"type": "step", "index": i, "goal": step["goal"], "state": "start"})
        notes = ctx.stats.get("steer_notes") or []
        if notes:
            task = task + "\n\nNachträgliche Wünsche des Nutzers (unbedingt mit einbauen):\n" + "\n".join(f"- {n}" for n in notes)
        user = (f"Gesamtaufgabe: {task}\n\nPlan:\n{plan_txt}\n\nErgebnisse bisher:\n{prev_txt}\n\n"
                f"Erledige JETZT NUR Schritt {i + 1}: {step['goal']}\nFertig, wenn: {step.get('done_when', '')}\n"
                "Benutze die Werkzeuge. Am Ende: schreibe kurz das konkrete Ergebnis dieses Schritts (Fakten, Pfade, Zahlen).")
        msgs = [{"role": "system", "content": system}, {"role": "user", "content": user}]
        models = R["worker"]
        tries, ok, result, problem = 0, False, "", ""
        max_tries = 1 + int(b.get("max_step_retries", 2))
        escalated = False
        while tries < max_tries + (1 if R["escalate"] else 0):
            if tries and time.time() > min(x for x in (ctx.stats.get("deadline"), ctx.stats.get("step_deadline"), float("inf")) if x):
                break
            tries += 1
            calls_before = ctx.stats["tool_calls"]
            result, msgs = await tool_loop(models, msgs, tools, ctx, b.get("max_tool_rounds", 15))
            if not b.get("verify_steps", True):
                ok = True
                break
            used = ctx.stats["tools"][calls_before:]
            tool_log = "\n".join(f"- {m['name']}: {str(m['content'])[:400]}" for m in msgs if m["role"] == "tool")[-4000:]
            j = await ask_json(R["checker"],
                               _checker_note() + (CHECKER.get(b.get("checker", "normal")) or CHECKER["normal"]) + "\n"
                               'Format: {"ok": true/false, "problem": "was fehlt/falsch ist", "hint": "konkreter Tipp, wie es geht"}',
                               f"Schritt: {step['goal']}\nFertig, wenn: {step.get('done_when', '')}\n\nBenutzte Werkzeuge: {used}\n"
                               f"Werkzeug-Ergebnisse:\n{tool_log}\n\nErgebnis des Assistenten:\n{result[:3000]}",
                               self.emit, "prüfen", {"ok": True})
            ok = bool(j.get("ok", True)) and str(j.get("ok")).lower() != "false"
            problem = str(j.get("problem", ""))
            await self.emit({"type": "check", "index": i, "ok": ok, "problem": problem[:300], "try": tries})
            if ok:
                break
            if tries >= max_tries and R["escalate"] and not escalated:
                escalated = True
                models = R["escalate"]
                await self.emit({"type": "status", "text": f"Schritt {i + 1} klappt mit dem Standard-Modell nicht – Premium-Modell hilft"})
            elif tries >= max_tries:
                break
            msgs.append({"role": "user", "content": f"Prüfer: Noch nicht erledigt. Problem: {problem}\nTipp: {j.get('hint', '')}\n"
                                                    "Korrigiere das jetzt mit den Werkzeugen."})
        await self.emit({"type": "step", "index": i, "goal": step["goal"], "state": "done", "ok": ok, "result": result[:600]})
        mode = settings.get("chat.progress", "normal")
        if mode != "aus" and self.depth == 0:
            head = f"{'✓' if ok else '⚠️'} Schritt {i + 1} von {len(steps)}{' erledigt' if ok else ' nur teilweise geschafft'}: {step['goal']}"
            await self.emit({"type": "progress", "index": i, "total": len(steps), "ok": ok,
                             "text": head if mode == "kurz" else head + (f"\n{_short(result)}" if _short(result) else "")})
        return {"result": result, "ok": ok, "tries": tries, "model": models[0] if models else "", "problem": problem}

    async def _council(self, R, system, history, task, prompt, evidence, n) -> str:
        """Rat der Modelle: verschiedene Modelle antworten parallel, ein Richter vereint das Beste."""
        pool = []
        for key in ("free_main", "free_checker", "free_fast"):
            for ref in _usable(settings.get(f"models.{key}")):
                if ref.split(":", 1)[1].split(":")[0] not in [p.split(":", 1)[1].split(":")[0] for p in pool] and COOLDOWN.get(ref, 0) < time.time():
                    pool.append(ref)
        pool = pool[:n] or R["worker"][:1]
        await self.emit({"type": "status", "text": f"Rat der Modelle: {len(pool)} Modelle antworten gleichzeitig"})

        async def ask(ref):
            try:
                rep = await llm([ref], [{"role": "system", "content": system}] + history[-4:] + [{"role": "user", "content": prompt}], None, self.emit, "rat")
                return ref, rep.text
            except Exception:
                return ref, ""
        answers = [(r, t) for r, t in await asyncio.gather(*(ask(r) for r in pool)) if t.strip() and not junk_answer(t)]
        if len(answers) <= 1:
            return answers[0][1] if answers else "Keine Antwort erhalten."
        listing = "\n\n".join(f"### Antwort von Modell {i + 1}\n{t}" for i, (_, t) in enumerate(answers))
        judge = R["planner"] if R["level"] >= 2 else (R["checker"] or R["worker"])
        rep = await llm(judge, [{"role": "system", "content": system},
                                {"role": "user", "content": f"Anfrage: {task}\n\nBelege:\n{evidence[:6000]}\n\nMehrere Modelle haben geantwortet:\n{listing}\n\n"
                                                            "Schreibe daraus die BESTE endgültige Antwort an den Nutzer: übernimm, was richtig und durch die "
                                                            "Belege gedeckt ist, lass Widersprüchliches/Erfundenes weg. Nur die Antwort, ohne Kommentar zu den Modellen."}],
                        None, self.emit, "richter")
        return rep.text if not junk_answer(rep.text) else max((t for _, t in answers), key=len)

    async def _pick_best(self, R, task, cands, evidence) -> str:
        listing = "\n\n".join(f"### Antwort {i + 1}\n{c}" for i, c in enumerate(cands))
        j = await ask_json(R["checker"], 'Wähle die beste Antwort: korrekt, vollständig, belegt durch die Ergebnisse, verständlich. Format: {"best": Nummer}',
                           f"Anfrage: {task}\n\nErgebnisse:\n{evidence[:6000]}\n\n{listing}", self.emit, "beste wählen", {"best": 1})
        try:
            return cands[max(0, min(len(cands) - 1, int(j.get("best", 1)) - 1))]
        except Exception:
            return cands[0]

    async def _final_check(self, R, system, history, task, answer, evidence, ctx, msgs=None, tools=None) -> str:
        if ctx.stats.get("deadline") and time.time() > ctx.stats["deadline"]:
            return answer  # Zeitbremse: keine Endkontrolle mehr
        try:
            return await self._final_check_inner(R, system, history, task, answer, evidence, ctx, msgs, tools)
        except ProviderError:
            return answer  # Kontrolle nicht möglich (z. B. Limit) – die fertige Antwort trotzdem liefern

    async def _final_check_inner(self, R, system, history, task, answer, evidence, ctx, msgs=None, tools=None) -> str:
        if msgs is not None and not evidence:
            evidence = evidence_from(msgs)
        j = await ask_json(R["checker"],
                           _checker_note() + "Prüfe die Antwort an den Nutzer. Beantwortet sie die Anfrage? Ist etwas erfunden oder "
                           "widersprüchlich zu den Belegen? Was durch die Belege gedeckt ist, gilt als richtig.\n"
                           'Format: {"ok": true/false, "problem": "…"}',
                           f"Anfrage: {task}\n\nBelege (Werkzeug-Ergebnisse):\n{evidence[-8000:] or '(keine Werkzeuge benutzt)'}\n\nAntwort:\n{answer[:4000]}",
                           self.emit, "endkontrolle", {"ok": True})
        if j.get("ok", True) and str(j.get("ok")).lower() != "false":
            return answer
        await self.emit({"type": "check", "index": -1, "ok": False, "problem": str(j.get("problem", ""))[:300]})
        critique = f"Ein Prüfer hat deine Antwort bemängelt: {j.get('problem')}\nKorrigiere das (bei Bedarf mit Werkzeugen) und gib dann die endgültige Antwort."
        if msgs is not None and tools:
            msgs.append({"role": "user", "content": critique})
            new, _ = await tool_loop(R["worker"] if R["level"] < 2 else R["planner"], msgs, tools, ctx, 6, "verbessern")
        else:
            rep = await llm(R["worker"] if R["level"] < 2 else R["planner"],
                            [{"role": "system", "content": system}] + history[-4:] +
                            [{"role": "user", "content": f"Anfrage: {task}\n\nBelege:\n{evidence[-6000:]}\n\nEntwurf:\n{answer}\n\n{critique}\n"
                                                         "Antworte direkt mit dem Text für den Nutzer, ohne Werkzeuge."}],
                            None, self.emit, "verbessern")
            new = rep.text
        # Werkzeug-Befehle als Text oder leere Antwort -> lieber die ursprüngliche Antwort behalten
        if not new.strip() or parse_text_tool_calls(new, {t.name for t in active_tools()}) or new.strip().startswith("{"):
            return answer
        return new

    # ---------------- Lernen (läuft im Hintergrund)
    async def _learn(self, R, task, answer, ctx, trace):
        L = dict(settings.get("learning") or {})
        mode = L.get("mode", "alles")
        mem = memory_level()
        if mode == "nichts":
            return
        if mem == 0:  # Gedächtnis aus: nichts dauerhaft merken (Skills richten sich weiter nach „Lernen“)
            L["auto_memory"] = False
            L["learn_from_mistakes"] = False
        elif mem == 1:  # nur wenn der Nutzer ausdrücklich „merk dir“ sagt (das macht das memory-Werkzeug)
            L["auto_memory"] = False
        if mode == "nur_skills":
            L["auto_memory"] = False
            L["learn_from_mistakes"] = False
        if not L.get("remember_user", True) and not L.get("remember_env", True):
            L["auto_memory"] = False
        quiet = lambda ev: asyncio.sleep(0)
        learner = R["planner"] if R["level"] >= 2 else R["worker"]
        try:
            if L.get("auto_memory", True):
                j = await ask_json(R["worker"] if mem >= 3 else R["fast"], MEMORY_PROMPT[mem] + MEMORY_PROMPT_TAIL,
                                   f"Bekannt (Nutzer):\n{store.mem_read('user')[:1500]}\n\nBekannt (Notizen):\n{store.mem_read('memory')[:1500]}\n\nNutzer: {task[:2000]}\nAssistent: {answer[:1500]}",
                                   quiet, "merken", {"user": [], "memory": []})
                for tgt in [t for t, k in (("user", "remember_user"), ("memory", "remember_env")) if L.get(k, True)]:
                    for fact in (j.get(tgt) or [])[:MEMORY[mem]["facts"]]:
                        if isinstance(fact, str) and 5 < len(fact) < 300:
                            if store.mem_add(tgt, fact) != "Steht schon drin.":  # nur wirklich Neues melden
                                await self.emit({"type": "learned", "what": tgt, "text": fact})
            failed = [s for s in trace["steps"] if not s["ok"] or s["tries"] > 1]
            if L.get("learn_from_mistakes", True) and (failed or ctx.stats["errors"]):
                j = await ask_json(learner, "Formuliere aus den Problemen EINE kurze, allgemeine Lektion für die Zukunft (1 Satz, beginnt mit 'Bei …'). "
                                            'Wenn nichts Allgemeines zu lernen ist: {"lesson": ""}. Format: {"lesson": "…"}',
                                   f"Aufgabe: {task[:1500]}\nProbleme: {json.dumps(failed, ensure_ascii=False)[:2000]}\nWerkzeug-Fehler: {ctx.stats['errors']}",
                                   quiet, "lektion", {"lesson": ""})
                if j.get("lesson"):
                    if store.mem_add("lessons", str(j["lesson"])[:300]) != "Steht schon drin.":
                        await self.emit({"type": "learned", "what": "lesson", "text": j["lesson"]})
            if L.get("auto_skills", True) and ctx.stats["tool_calls"] >= L.get("skill_min_tool_calls", 3):
                existing = "\n".join(f"- {s['name']}: {s['description']}" for s in store.skills_all())[:3000]
                rel = store.skills_relevant(task, 1)
                info = (f"Aufgabe: {task[:2000]}\nBenutzte Werkzeuge (Reihenfolge): {ctx.stats['tools'][:40]}\n"
                        f"Schritte: {json.dumps(trace['steps'], ensure_ascii=False)[:2500]}\nErgebnis: {answer[:2000]}")
                # 1) Entscheiden (kleines JSON – das schaffen auch schwache Modelle zuverlässig)
                j = await ask_json(learner,
                                   "Du pflegst eine Sammlung wiederverwendbarer Skills (Schritt-für-Schritt-Anleitungen für Aufgaben-ARTEN). "
                                   "Diese Aufgabe brauchte mehrere Werkzeug-Schritte. Wenn eine ähnliche Art von Aufgabe wieder vorkommen kann "
                                   "(z. B. 'Programm schreiben und testen', 'Wetter vergleichen', 'Datei auswerten'), lege einen Skill an – im Zweifel JA. "
                                   "Gibt es schon einen passenden Skill, nimm dessen Namen (er wird verbessert). Nicht für reinen Smalltalk.\n"
                                   'Format: {"create": true/false, "name": "kurzer-name-mit-bindestrichen", "description": "Wann der Skill nützlich ist (1 Satz)"}',
                                   f"Vorhandene Skills:\n{existing or '(keine)'}\n\n{info}", quiet, "skill entscheiden", {"create": False})
                store.log(f"Skill-Entscheidung: {json.dumps(j, ensure_ascii=False)[:200]}")
                if j.get("create") and j.get("name"):
                    name = rel[0]["name"] if rel and _same(rel[0]["name"], str(j["name"])) else str(j["name"])
                    old = store.skill_get(name)
                    # 2) Anleitung als normalen Markdown-Text schreiben lassen
                    rep = await llm(learner, [
                        {"role": "system", "content": "Schreibe eine kurze, allgemeine Skill-Anleitung in Markdown (auf Deutsch) mit den Abschnitten: "
                                                      "## Wann benutzen, ## Schritte (nummeriert, mit konkreten Werkzeugen/Befehlen), ## Fallstricke, ## Prüfen. "
                                                      "Allgemein formulieren (für ähnliche Aufgaben), nicht nur für diesen Einzelfall. Nur die Anleitung, kein JSON."},
                        {"role": "user", "content": (f"Bisherige Version (verbessern, Bewährtes behalten):\n{old['body'][:3000]}\n\n" if old else "")
                                                    + f"Skill: {name} – {j.get('description', '')}\n\n{info}"}], None, quiet, "skill schreiben")
                    body = re.sub(r"^```(?:markdown|md)?\s*|\s*```$", "", rep.text.strip())
                    if len(body) > 80 and not body.startswith("{"):
                        r = store.skill_save(name, str(j.get("description") or (old or {}).get("description", "")), body, created_by="auto")
                        await self.emit({"type": "learned", "what": "skill", "text": r})
        except Exception as e:
            store.log(f"Lernen fehlgeschlagen: {e}", "warn")


def _same(a: str, b: str) -> bool:
    a, b = a.lower().replace("_", "-"), b.lower().replace("_", "-")
    return a == b or a in b or b in a


def resolve_question(qid: str, answer: str, from_vault: bool = False) -> bool:
    q = QUESTIONS.get(qid)
    if not q or q["future"].done():
        return False
    a = str(answer or "").strip()
    if q.get("secret") and a and not from_vault:  # Geheimnis nie im Klartext an die KI: erst in den Tresor
        from . import vault
        sec = q["secret"]
        vault.put(sec.get("name") or "Geheimnis", a, sec.get("kind") or "passwort", sec.get("why") or "")
        a = "Gespeichert als {{tresor:" + (sec.get("name") or "Geheimnis") + "}}"
    # Nummern („2“ oder „1,3“) in Antwort-Texte übersetzen
    if q["options"] and a and all(x.strip().isdigit() for x in a.split(",")):
        idx = [int(x) - 1 for x in a.split(",")]
        if all(0 <= i < len(q["options"]) for i in idx):
            a = ", ".join(q["options"][i] for i in idx)
    q["future"].set_result(a)
    return True


def latest_question(source: str = "") -> dict | None:
    qs = [q for q in QUESTIONS.values() if not source or q["source"] == source]
    return max(qs, key=lambda q: q["ts"]) if qs else None


def resolve_approval(aid: str, ok: bool, always: bool = False) -> bool:
    a = APPROVALS.get(aid)
    if not a or a["future"].done():
        return False
    if ok and always:
        remember_allowed(a["tool"], a.get("args") or {})
    a["future"].set_result(ok)
    return True


def remember_allowed(tool: str, args: dict):
    """'Immer erlauben': bei Befehlen die Programmnamen merken, sonst das ganze Werkzeug."""
    import re as _re, shlex as _shlex, os as _os
    if tool == "shell":
        allow = list(settings.get("tools.auto_allow") or [])
        for part in _re.split(r"&&|\|\||;|\|", args.get("command", "")):
            try:
                first = _os.path.basename(_shlex.split(part.strip())[0])
            except Exception:
                continue
            if first and first not in allow and first not in ("sudo", "rm", "dd", "mkfs"):
                allow.append(first)
        settings.set("tools.auto_allow", allow)
    else:
        al = list(settings.get("tools.always_tools") or [])
        if tool not in al:
            al.append(tool)
        settings.set("tools.always_tools", al)
    store.log(f"Immer erlaubt: {tool} {args.get('command', '')[:80]}")


def cancel(run_id: str | None = None, session_id: str | None = None, hard: bool = True):
    for rid, r in list(ACTIVE_RUNS.items()):
        if rid == run_id or r["session"] == session_id:
            r["ctx"].stats["cancel"] = True
            t = r.get("aio")
            if hard and t and not t.done():
                t.cancel()  # sofort beenden – auch mitten in einer KI-Antwort


async def summarize_session(sid: str, force: bool = False) -> bool:
    """Kurze Zusammenfassung eines Chats (für das Projekt-Wissen). Höchstens alle 2 Minuten neu."""
    s = store.session_get(sid)
    if not s or (not force and time.time() - (s.get("summary_at") or 0) < 120):
        return False
    msgs = [m for m in store.get_messages(sid) if m["role"] in ("user", "assistant")]
    if not msgs:
        return False
    text = "\n".join(f"{m['role']}: {m['content'][:1500]}" for m in msgs[-16:])[-9000:]
    models = _usable(settings.get("models.free_fast")) + _usable(settings.get("models.free_main"))
    for ref in models[:3]:
        try:
            rep = await providers.chat(ref, [{"role": "system", "content": "Fasse dieses Gespräch in 3–8 Stichpunkten zusammen: Ziel, wichtige Fakten, "
                                                                          "Entscheidungen, Ergebnisse (Dateien, Zahlen), offene Punkte. " + i18n.reply_language_name() + ", knapp, nur Fakten."},
                                             {"role": "user", "content": text}], max_tokens=700)
            if rep.text.strip():
                store.session_update(sid, summary=rep.text.strip()[:2000], summary_at=time.time())
                return True
        except Exception:
            continue
    return False
