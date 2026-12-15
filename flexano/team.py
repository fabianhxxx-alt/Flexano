"""Team-Stammbaum: KI-Architekt, automatische Modell-Verteilung, Vorlagen."""
from __future__ import annotations

import asyncio
import json
import re

from .config import settings
from . import store

# ------------------------------------------------------------------ Vorlagen
TEMPLATES = {
    "recherche": {"label": "🔎 Recherche-Team", "agents": [
        {"name": "recherche-leitung", "icon": "🧭", "role": "Teamleitung Recherche", "parent": "",
         "description": "Zerlegt Recherche-Fragen, verteilt sie ans Team und fügt die Ergebnisse zusammen.",
         "prompt": "Du leitest ein Recherche-Team. Zerlege die Frage in Teilfragen, gib sie mit delegate an dein Team, prüfe die Ergebnisse und schreibe eine belegte Antwort mit Quellen.",
         "tools": ["delegate", "agent_list", "web_search", "web_fetch", "now", "calculator"]},
        {"name": "web-sucher", "icon": "🌐", "role": "Quellen finden", "parent": "recherche-leitung",
         "description": "Findet und liest passende Quellen im Internet.",
         "prompt": "Suche gründlich mit mehreren Suchbegriffen, lies die besten Seiten und berichte Fakten mit Links.",
         "tools": ["web_search", "web_fetch", "wikipedia", "now"]},
        {"name": "faktenpruefer", "icon": "✅", "role": "Fakten prüfen", "parent": "recherche-leitung",
         "description": "Prüft Behauptungen gegen unabhängige Quellen.",
         "prompt": "Prüfe jede Behauptung mit mindestens einer unabhängigen Quelle. Markiere klar: bestätigt, widerlegt, unklar.",
         "tools": ["web_search", "web_fetch", "calculator", "wikipedia"]},
        {"name": "zusammenfasser", "icon": "📝", "role": "Zusammenfassen", "parent": "recherche-leitung",
         "description": "Macht aus vielen Infos eine kurze, klare Zusammenfassung.",
         "prompt": "Fasse knapp, verständlich und strukturiert zusammen. Nichts erfinden, Quellen behalten.", "tools": ["read_file", "write_file"]},
    ]},
    "software": {"label": "💻 Software-Team", "agents": [
        {"name": "tech-lead", "icon": "🧑‍💼", "role": "Teamleitung Software", "parent": "",
         "description": "Plant Software-Projekte und verteilt Aufgaben an Entwickler, Tester und Doku.",
         "prompt": "Du leitest ein Software-Team. Plane die Umsetzung, gib Teilaufgaben mit delegate ab, prüfe Ergebnisse und berichte, was fertig ist.",
         "tools": ["delegate", "agent_list", "read_file", "list_dir", "shell"]},
        {"name": "entwickler", "icon": "💻", "role": "Programmieren", "parent": "tech-lead",
         "description": "Schreibt Code in Dateien und führt ihn aus.",
         "prompt": "Schreibe sauberen, kommentierten Code in Dateien, führe ihn aus und behebe Fehler, bevor du fertig meldest.",
         "tools": ["shell", "python", "read_file", "write_file", "edit_file", "list_dir", "web_search", "web_fetch"]},
        {"name": "tester", "icon": "🧪", "role": "Testen", "parent": "tech-lead",
         "description": "Testet Programme gründlich und meldet Fehler genau.",
         "prompt": "Teste das Programm mit normalen und kniffligen Eingaben. Melde jeden Fehler mit Schritten zum Nachstellen.",
         "tools": ["shell", "python", "read_file", "list_dir"]},
        {"name": "dokumentierer", "icon": "📖", "role": "Dokumentation", "parent": "tech-lead",
         "description": "Schreibt verständliche Anleitungen und README-Dateien.",
         "prompt": "Schreibe kurze, verständliche Anleitungen für Laien: Was macht es, wie startet man es, typische Fehler.",
         "tools": ["read_file", "write_file", "list_dir"]},
    ]},
    "content": {"label": "🎨 Inhalte-Team", "agents": [
        {"name": "redaktion", "icon": "🗞", "role": "Teamleitung Inhalte", "parent": "",
         "description": "Plant Texte, Posts und Bilder und verteilt sie ans Team.",
         "prompt": "Du leitest eine kleine Redaktion. Kläre Ziel und Zielgruppe, verteile Texte und Bilder mit delegate und gib das Ergebnis aus einem Guss ab.",
         "tools": ["delegate", "agent_list", "web_search"]},
        {"name": "texter", "icon": "✍️", "role": "Texte schreiben", "parent": "redaktion",
         "description": "Schreibt Texte, Posts und Werbung.", "prompt": "Schreibe lebendig, klar und passend zur Zielgruppe.", "tools": ["web_search", "write_file"]},
        {"name": "bildgestalter", "icon": "🖼", "role": "Bilder", "parent": "redaktion",
         "description": "Erstellt passende Bilder.", "prompt": "Beschreibe Bilder detailliert auf Englisch und erzeuge sie mit image_generate.",
         "tools": ["image_generate", "look_at_image"]},
        {"name": "lektor", "icon": "🔤", "role": "Korrektur", "parent": "redaktion",
         "description": "Prüft Rechtschreibung, Stil und Fakten.", "prompt": "Korrigiere Fehler, verbessere den Stil, markiere fragwürdige Aussagen.", "tools": ["web_search"]},
    ]},
    "alltag": {"label": "🏠 Alltags-Team", "agents": [
        {"name": "alltags-chef", "icon": "🏠", "role": "Teamleitung Alltag", "parent": "",
         "description": "Kümmert sich um Termine, Aufgaben, Einkäufe und Erinnerungen.",
         "prompt": "Du organisierst den Alltag des Nutzers. Verteile Planung, Recherche und Erinnerungen an dein Team.",
         "tools": ["delegate", "agent_list", "todo", "schedule", "notify", "weather", "now"]},
        {"name": "planer", "icon": "🗓", "role": "Planung", "parent": "alltags-chef",
         "description": "Pflegt Aufgabenliste und Zeitpläne.", "prompt": "Halte Aufgabenliste und Erinnerungen aktuell und realistisch.", "tools": ["todo", "schedule", "now"]},
        {"name": "alltags-rechercheur", "icon": "🔍", "role": "Infos besorgen", "parent": "alltags-chef",
         "description": "Findet Öffnungszeiten, Preise, Wetter und Verbindungen.", "prompt": "Finde schnell verlässliche Alltagsinfos mit Quelle.", "tools": ["web_search", "web_fetch", "weather"]},
    ]},
}


def apply_template(key: str) -> list[str]:
    tpl = TEMPLATES.get(key)
    if not tpl:
        return ["Vorlage unbekannt"]
    have = {a["name"] for a in store.agents_all()}
    out = []
    for a in tpl["agents"]:
        if a["name"] in have:
            out.append(f"{a['name']}: gibt es schon – übersprungen")
            continue
        out.append(store.agent_save({**a, "model": "", "regler": None}))
    return out


# ------------------------------------------------------------------ Modelle für Agenten
CATS = {
    "code": r"programm|code|entwickl|software|test|debug|tech|bug|skript|app",
    "research": r"recherch|such|fakt|quelle|analys|news|nachricht|wissen|prüf",
    "creative": r"text|schreib|kreativ|bild|design|content|lektor|redaktion|post|grafik",
    "pc": r"pc|datei|system|computer|automat|ordner|planer|termin|aufgabe",
}


def category(a: dict) -> str:
    t = f"{a.get('role', '')} {a.get('description', '')} {a.get('name', '')}".lower()
    for cat, rx in CATS.items():
        if re.search(rx, t):
            return cat
    return "chat"


def model_catalog() -> list[dict]:
    """Alle nutzbaren Modelle mit dem, was wir über sie wissen (Scout-Noten, Gesundheit, Rolle)."""
    from .agent import _usable
    from .automation import BENCH, HEALTH
    m = settings.get("models")
    refs = []
    for k in ("free_main", "free_fast", "free_checker", "premium", "vision"):
        refs += m.get(k) or []
    for lst in (m.get("routes") or {}).values():
        refs += lst or []
    refs += [r["model"] for r in BENCH.get("results") or []]
    out, seen = [], set()
    for r in _usable(refs):
        if r in seen:
            continue
        seen.add(r)
        bench = next((b for b in BENCH.get("results") or [] if b["model"] == r), None)
        h = HEALTH.get(r)
        prov = settings.providers().get(r.split(":", 1)[0], {})
        out.append({"ref": r, "free": bool(prov.get("free")), "score": bench["score"] if bench else None,
                    "seconds": bench["seconds"] if bench else (h or {}).get("seconds"), "ok": (h or {}).get("ok", True),
                    "roles": [k for k in ("free_main", "free_fast", "free_checker", "premium", "vision") if r in (m.get(k) or [])]})
    return out


def auto_models(keep_set: bool = False) -> list[dict]:
    """Schlägt für jeden Agenten ein passendes Modell vor."""
    from .agent import _usable
    cat_models = model_catalog()
    level = int(settings.get("regler.level", 0))
    free = [c for c in cat_models if c["free"] and c["ok"]]
    prem = [c for c in cat_models if not c["free"] and c["ok"]]
    by_quality = sorted(free, key=lambda c: (-(c["score"] if c["score"] is not None else (3 if "free_main" in c["roles"] else 2)), c["seconds"] or 99))
    by_speed = sorted([c for c in free if (c["score"] or 3) >= 3], key=lambda c: c["seconds"] or 99)
    routes = settings.get("models.routes") or {}
    out = []
    agents = store.agents_all()
    # Gleich gute Modelle reihum verteilen, damit nicht alle Agenten
    # gleichzeitig ins Gratis-Limit desselben Anbieters laufen.
    def top(pool):
        if not pool:
            return []
        best = pool[0]["score"]
        same = [c for c in pool if c["score"] == best] if best is not None else pool[:3]
        out_, seen = [], set()
        for c in same:  # möglichst verschiedene Anbieter
            prov = c["ref"].split(":")[0]
            if prov not in seen:
                out_.append(c); seen.add(prov)
        return out_[:3] or pool[:1]
    q_top, s_top, turn = top(by_quality), top(by_speed), {"q": 0, "s": 0}
    def pick(kind):
        pool = q_top if kind == "q" else s_top
        c = pool[turn[kind] % len(pool)]; turn[kind] += 1
        return c
    for a in agents:
        if keep_set and a.get("model"):
            continue
        cat = category(a)
        leads = any(x.get("parent") == a["name"] for x in agents)
        route = _usable(routes.get(cat) or [])
        if leads and prem and level >= 2:
            new, why = prem[0]["ref"], "Teamleitung plant und prüft – Premium-Modell (Regler ≥ 2)"
        elif route:
            new, why = route[0], f"eigenes Modell für „{cat}“ unter Regler & Booster eingestellt"
        elif leads and by_quality:
            c = by_quality[0]
            new, why = c["ref"], "Teamleitung – das gründlichste Modell" + (f" (Scout-Note {c['score']}/4)" if c["score"] is not None else "")
        elif cat in ("code", "research") and q_top:
            c = pick("q")
            new, why = c["ref"], "eines der gründlichsten Modelle" + (f" (Scout-Note {c['score']}/4)" if c["score"] is not None else "") + (" – verteilt, damit Limits nicht gleichzeitig greifen" if len(q_top) > 1 else "")
        elif cat in ("pc", "chat") and s_top:
            new, why = pick("s")["ref"], "schnelles, zuverlässiges Modell"
        else:
            vis = [c for c in free if "vision" in c["roles"]]
            new, why = (pick("q")["ref"], "gutes Allround-Modell") if q_top else ("", "")
            if "bild" in f"{a.get('role', '')} {a.get('description', '')}".lower() and vis:
                new, why = vis[0]["ref"], "kann Bilder verstehen"
        if new and new != a.get("model"):
            out.append({"name": a["name"], "icon": a.get("icon", "🤖"), "old": a.get("model", ""), "new": new, "why": why, "category": cat})
    return out


# ------------------------------------------------------------------ KI-Team-Architekt
async def design(goal: str) -> dict:
    from .agent import ask_json, roles
    from .tools import TOOLS
    R = roles(int(settings.get("regler.level", 0)))
    agents = store.agents_all()
    tools = sorted({t.name for t in TOOLS.values()})
    models = [f"{c['ref']}" + (f" (Note {c['score']}/4, {c['seconds']}s)" if c["score"] is not None else "") + (" [Premium]" if not c["free"] else "")
              for c in model_catalog()]
    current = [{k: a.get(k) for k in ("name", "icon", "role", "parent", "description", "model", "tools")} for a in agents]
    sys = ("Du bist ein Team-Architekt für den KI-Assistenten Flexano. Flexano ist der Chef; darunter kann es Agenten geben, "
           "die wiederum eigene Untergebene haben (Stammbaum). Ein Agent mit Untergebenen ist Teamleitung und braucht das Werkzeug "
           "'delegate'. Plane ein sinnvolles, schlankes Team (meist 3–10 Agenten) für das Ziel des Nutzers. Behalte gute bestehende "
           "Agenten, verbessere schwache, Das neue Ziel kommt zum bestehenden Team DAZU – lösche Agenten nur, wenn sie das neue Team direkt stören oder der Nutzer es ausdrücklich will (im Zweifel behalten). Gib jedem Agenten genau die Werkzeuge, die er braucht, "
           "und ein passendes Modell aus der Liste (oder leer = Standard). Namen: klein-mit-bindestrichen. Texte auf Deutsch.\n"
           'Format: {"summary": "1–3 Sätze als Vorschlag formuliert („Ich schlage vor …“)", "agents": [{"action": "neu|ändern|behalten", "name": "", '
           '"icon": "Emoji", "role": "1–3 Wörter", "parent": "Name oder leer", "description": "1 Satz", "prompt": "Anweisung", '
           '"tools": ["…"], "model": "anbieter:modell oder leer"}], "remove": ["Name", …]}')
    user = (f"Ziel des Nutzers: {goal or 'Verbessere das bestehende Team (Rollen, Aufbau, Werkzeuge, Modelle).'}\n\n"
            f"Aktuelles Team:\n{json.dumps(current, ensure_ascii=False)[:6000]}\n\nVerfügbare Werkzeuge: {', '.join(tools)}\n\n"
            f"Verfügbare Modelle:\n" + "\n".join(models))
    quiet = lambda ev: asyncio.sleep(0)
    j = await ask_json(R["planner"], sys, user, quiet, "team-architekt", {})
    return _clean_plan(j, agents, tools, [c["ref"] for c in model_catalog()])


def _clean_plan(j: dict, agents: list, tools: list, models: list) -> dict:
    have = {a["name"]: a for a in agents}
    plan = []
    names = set()
    for a in j.get("agents") or []:
        if not isinstance(a, dict) or not a.get("name"):
            continue
        n = store._slug(a["name"])
        if n in names:
            continue
        names.add(n)
        action = str(a.get("action") or ("ändern" if n in have else "neu")).lower()
        if n not in have:
            action = "neu"
        model = a.get("model") or ""
        model = model if model in models else ""
        plan.append({"action": "behalten" if action.startswith("behalt") else action, "name": n, "icon": (a.get("icon") or "🤖")[:4],
                     "role": str(a.get("role") or "")[:40], "parent": store._slug(a.get("parent") or "") if a.get("parent") else "",
                     "description": str(a.get("description") or "")[:300], "prompt": str(a.get("prompt") or "")[:3000],
                     "tools": [t for t in (a.get("tools") or []) if t in tools], "model": model,
                     "old": {k: have[n].get(k) for k in ("icon", "role", "parent", "description", "model", "tools")} if n in have else None})
    final = names | {n for n in have if n not in {store._slug(r) for r in (j.get("remove") or [])}}
    for p in plan:  # Vorgesetzte müssen existieren
        if p["parent"] and p["parent"] not in final:
            p["parent"] = ""
        if any(q["parent"] == p["name"] for q in plan) and "delegate" not in p["tools"] and p["tools"]:
            p["tools"].append("delegate")
    remove = [store._slug(r) for r in (j.get("remove") or []) if store._slug(r) in have and store._slug(r) not in names]
    return {"summary": str(j.get("summary") or ""), "agents": plan, "remove": remove}


def apply_plan(plan: dict, only: list[str] | None = None) -> list[str]:
    """Übernimmt einen Vorschlag. only = nur diese Namen (Häkchen im Dashboard)."""
    log = []
    todo = [a for a in plan.get("agents") or [] if a.get("action") != "behalten" and (only is None or a["name"] in only)]
    # Vorgesetzte zuerst anlegen
    names = {a["name"] for a in todo}
    todo.sort(key=lambda a: 1 if a.get("parent") in names else 0)
    for a in todo:
        old = store.agent_get(a["name"]) or {}
        merged = {**old, **{k: v for k, v in a.items() if k in ("name", "icon", "role", "parent", "description", "prompt", "tools", "model")}}
        if not merged.get("prompt"):
            merged["prompt"] = old.get("prompt", "")
        log.append(store.agent_save(merged))
    for r in plan.get("remove") or []:
        if only is None or r in only:
            store.agent_delete(r)
            log.append(f"Agent '{r}' entfernt")
    return log


def stats() -> dict:
    """Wie oft wurde welcher Agent eingesetzt?"""
    out = {}
    for r in store.q("SELECT agent, COUNT(*) n, MAX(updated) last FROM sessions WHERE agent != '' GROUP BY agent"):
        out[r["agent"]] = {"runs": r["n"], "last": r["last"]}
    return out
