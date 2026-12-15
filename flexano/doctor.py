"""Flexano-Doktor: prüft alles und repariert selbst, was sich gefahrlos reparieren lässt.

Läuft automatisch beim Start und alle 30 Minuten, auf Knopfdruck im Dashboard
und im Terminal mit:  flexano doctor
"""
from __future__ import annotations
from .fehler import swallowed

import asyncio
import importlib
import json
import os
import shutil
import stat
import subprocess
import sys
import time
from pathlib import Path

from . import config, i18n
from .i18n import t as _t
from .config import DATA, DEFAULTS, ROOT, SKILLS_DIR, settings

LAST: dict = {"ts": 0, "findings": [], "running": False}


def F(area, name, status, detail="", fixed=False, fix=""):
    return {"area": area, "name": name, "status": status, "detail": detail, "fixed": fixed, "fix": fix}


# ================================================================== Grundlagen
def check_basics(fix: bool) -> list:
    out = []
    v = sys.version_info
    out.append(F(_t("Grundlagen"), _t("Python-Version"), "ok" if v >= (3, 10) else "fail", f"{v.major}.{v.minor}"))
    missing = []
    for mod in ("fastapi", "uvicorn", "httpx", "anthropic", "yaml", "websockets", "pypdf", "multipart"):
        try:
            importlib.import_module(mod)
        except Exception:
            missing.append(mod)
    if missing and fix:
        r = subprocess.run([sys.executable, "-m", "pip", "install", "-q", "-r", str(ROOT / "requirements.txt")], capture_output=True, text=True, timeout=600)
        out.append(F(_t("Grundlagen"), _t("Programm-Bausteine"), "ok" if r.returncode == 0 else "fail",
                     _t("fehlten: {liste} – {ergebnis}", liste=", ".join(missing), ergebnis=_t("nachinstalliert") if r.returncode == 0 else r.stderr[-300:]), fixed=r.returncode == 0))
    else:
        out.append(F(_t("Grundlagen"), _t("Programm-Bausteine"), "fail" if missing else "ok",
                     _t("fehlen: {liste}", liste=", ".join(missing)) if missing else _t("alle vorhanden"), fix="nachinstallieren" if missing else ""))
    created = []
    for d in (DATA, SKILLS_DIR, Path(settings.get("tools.workdir") or DATA / "workspace"), DATA / "memory", DATA / "agents",
              DATA / "logs", DATA / "checkpoints", DATA / "knowledge", DATA / "plugins"):
        if not d.exists():
            if fix:
                d.mkdir(parents=True, exist_ok=True)
                created.append(d.name)
    try:
        t = DATA / ".schreibtest"
        t.write_text("ok")
        t.unlink()
        out.append(F(_t("Grundlagen"), _t("Ordner"), "ok", (_t("neu angelegt:") + " " + ", ".join(created)) if created else _t("alle da und beschreibbar"), fixed=bool(created)))
    except Exception as e:
        out.append(F(_t("Grundlagen"), _t("Ordner"), "fail", _t("Datenordner nicht beschreibbar: {e}", e=e)))
    free = shutil.disk_usage(DATA).free / 1e9
    out.append(F(_t("Grundlagen"), _t("Speicherplatz"), "ok" if free > 2 else "warn" if free > 0.5 else "fail", _t("{gb} GB frei", gb=f"{free:.1f}")))
    sf = config.SECRETS_FILE
    if sf.exists() and sys.platform == "win32":  # Windows: Benutzerordner ist schon privat
        out.append(F(_t("Grundlagen"), _t("Schutz der Keys"), "ok", _t("liegt in deinem Benutzerordner")))
    elif sf.exists():
        mode = stat.S_IMODE(sf.stat().st_mode)
        if mode != 0o600 and fix:
            os.chmod(sf, 0o600)
            out.append(F(_t("Grundlagen"), _t("Schutz der Keys"), "ok", _t("Dateirechte waren zu offen – auf „nur du“ gesetzt"), fixed=True))
        else:
            out.append(F(_t("Grundlagen"), _t("Schutz der Keys"), "ok" if mode == 0o600 else "warn", _t("nur für dich lesbar") if mode == 0o600 else oct(mode)))
    for r in config.REPAIRS:
        out.append(F(_t("Grundlagen"), _t("Einstellungsdatei"), "warn", r, fixed=True))
    config.REPAIRS.clear()
    week = time.time() - 7 * 86400
    for k in sorted(DATA.glob("*.kaputt-*")):
        if k.stat().st_mtime > week:
            out.append(F(_t("Grundlagen"), _t("Wiederhergestellt"), "warn",
                         _t("{datei} war beschädigt und wurde aus der Sicherung wiederhergestellt ({zeit})", datei=k.name.split(".kaputt")[0], zeit=time.strftime("%d.%m. %H:%M", time.localtime(k.stat().st_mtime)))))
    return out


# ================================================================== Einstellungen
def check_settings(fix: bool) -> list:
    from .tools import TOOLS
    out = []
    lv = settings.get("regler.level")
    if not isinstance(lv, int) or not 0 <= lv <= 3:
        if fix:
            settings.set("regler.level", 0)
        out.append(F(_t("Einstellungen"), _t("Regler"), "warn", _t("ungültiger Wert {wert}", wert=repr(lv)) + (" " + _t("– auf 0 gesetzt") if fix else ""), fixed=fix))
    known = {t.group for t in TOOLS.values()} | {"plugin"}
    en = settings.get("tools.enabled") or []
    bad = [g for g in en if g not in known and not str(g).startswith("mcp:")]
    if bad:
        if fix:
            settings.set("tools.enabled", [g for g in en if g not in bad])
        out.append(F(_t("Einstellungen"), _t("Werkzeug-Liste"), "warn", _t("unbekannte Einträge {liste}", liste=bad) + (" " + _t("entfernt") if fix else ""), fixed=fix))
    provs = settings.providers()
    removed, nokey = [], []
    for role in ("free_main", "free_fast", "free_checker", "premium", "vision"):
        refs = settings.get(f"models.{role}") or []
        good = []
        for r in refs:
            if not isinstance(r, str) or ":" not in r or r.split(":", 1)[0] not in provs:
                removed.append(f"{role}: {r}")
                continue
            if not provs[r.split(":", 1)[0]].get("has_key"):
                nokey.append(r)
            good.append(r)
        if len(good) != len(refs) and fix:
            settings.set(f"models.{role}", good)
    if removed:
        out.append(F(_t("Einstellungen"), _t("Modell-Einträge"), "warn", (_t("kaputte Einträge entfernt:") if fix else _t("kaputte Einträge:")) + " " + ", ".join(removed), fixed=fix))
    usable_free = [r for r in settings.get("models.free_main") or [] if provs.get(r.split(":", 1)[0], {}).get("has_key")]
    if not usable_free:
        refill = [r for r in DEFAULTS["models"]["free_main"] if provs.get(r.split(":", 1)[0], {}).get("has_key")]
        if refill and fix:
            settings.set("models.free_main", refill)
            out.append(F(_t("Einstellungen"), _t("Hauptmodell"), "warn", _t("kein nutzbares Modell eingestellt – Standardmodelle wieder eingetragen"), fixed=True))
        else:
            out.append(F(_t("Einstellungen"), _t("Hauptmodell"), "fail", _t("kein Modell mit API-Key – unter „Modelle & Keys“ einen Key eintragen")))
    else:
        out.append(F(_t("Einstellungen"), _t("Modelle"), "ok", _t("{n} Hauptmodelle nutzbar", n=len(usable_free)) +
                     (_t("; ohne Key: {n}", n=len(set(nokey))) if nokey else "")))
    wd = Path(settings.get("tools.workdir") or "")
    if not wd.is_dir():
        if fix:
            wd = DATA / "workspace"
            wd.mkdir(parents=True, exist_ok=True)
            settings.set("tools.workdir", str(wd))
        out.append(F(_t("Einstellungen"), _t("Arbeitsordner"), "warn", _t("existierte nicht") + (" " + _t("– Standardordner gesetzt") if fix else ""), fixed=fix))
    if settings.get("server.host") not in ("127.0.0.1", "localhost") and not settings.get("server.password"):
        out.append(F(_t("Einstellungen"), _t("Dashboard-Sicherheit"), "fail", _t("Dashboard ist im Netzwerk erreichbar, aber ohne Passwort! (Alle Einstellungen → Dashboard)")))
    return out


# ================================================================== Daten
def check_data(fix: bool) -> list:
    from . import store, features
    out = []
    try:
        res = store.q("PRAGMA integrity_check", one=True)
        val = list(res.values())[0] if res else "?"
        if val == "ok":
            out.append(F(_t("Daten"), _t("Datenbank"), "ok", _t("in Ordnung")))
        else:
            if fix:
                shutil.copy(store.DB_FILE, store.DB_FILE.with_name(f"flexano.db.sicherung-{int(time.time())}"))
                store.q("REINDEX")
            out.append(F(_t("Daten"), _t("Datenbank"), "fail", _t("Fehler: {fehler}", fehler=str(val)[:200]) + (" " + _t("– Sicherung angelegt, Index neu aufgebaut") if fix else ""), fixed=fix))
    except Exception as e:
        out.append(F(_t("Daten"), _t("Datenbank"), "fail", str(e)[:200]))
    try:
        n = store.q("SELECT COUNT(*) n FROM usage", one=True)["n"]
        if n > 200000 and fix:
            store.q("DELETE FROM usage WHERE ts < ?", (time.time() - 120 * 86400,))
            out.append(F(_t("Daten"), _t("Statistik"), "ok", _t("alte Einträge (über 4 Monate) aufgeräumt"), fixed=True))
    except Exception:
        swallowed()
    cps = sorted((DATA / "checkpoints").iterdir()) if (DATA / "checkpoints").exists() else []
    if len(cps) > 300 and fix:
        for d in cps[:-300]:
            shutil.rmtree(d, ignore_errors=True)
        out.append(F(_t("Daten"), _t("Sicherungspunkte"), "ok", _t("{n} alte entfernt", n=len(cps) - 300), fixed=True))
    broken_skills = []
    for p in SKILLS_DIR.rglob("SKILL.md"):
        txt = p.read_text("utf-8", "replace")
        ok = txt.startswith("---")
        if ok:
            try:
                import yaml
                meta = yaml.safe_load(txt.split("---", 2)[1]) or {}
                ok = isinstance(meta, dict) and bool(meta.get("description"))
            except Exception:
                ok = False
        if not ok and not (p.parent / ".disabled").exists():
            broken_skills.append(p.parent.name)
            if fix:
                (p.parent / ".disabled").touch()
    out.append(F(_t("Daten"), _t("Skills"), "warn" if broken_skills else "ok",
                 ((_t("ausgeschaltet (fehlerhafter Kopf):") if fix else _t("fehlerhaft:")) + " " + ", ".join(broken_skills)) if broken_skills else _t("{n} in Ordnung", n=len(store.skills_all())),
                 fixed=bool(broken_skills) and fix))
    bad_plugins = [p for p in features.plugins_all() if p.get("error")]
    for p in bad_plugins:
        if fix:
            src = features.PDIR / p["file"]
            if src.exists():
                src.rename(src.with_name(src.name + ".kaputt"))
    out.append(F(_t("Daten"), _t("Eigene Werkzeuge"), "warn" if bad_plugins else "ok",
                 ((_t("beiseitegelegt:") if fix else _t("fehlerhaft:")) + " " + ", ".join(p["name"] for p in bad_plugins)) if bad_plugins else _t("in Ordnung"),
                 fixed=bool(bad_plugins) and fix))
    bad_agents = []
    for p in (DATA / "agents").glob("*.json"):
        try:
            json.loads(p.read_text("utf-8"))
        except Exception:
            bad_agents.append(p.name)
            if fix:
                p.rename(p.with_name(p.name + ".kaputt"))
    if bad_agents:
        out.append(F(_t("Daten"), _t("Agenten-Profile"), "warn", _t("kaputte Dateien beiseitegelegt:") + " " + ", ".join(bad_agents), fixed=fix))
    for tgt in ("user", "memory"):
        size = len(store.mem_read(tgt))
        lim = store.mem_limit(tgt)
        if size > lim * 1.5:
            out.append(F(_t("Daten"), _t("Gedächtnis"), "warn", _t("{tgt}: {size} Zeichen (Grenze {lim}) – beim Schlafen räumt Flexano auf", tgt=tgt, size=size, lim=lim)))
    return out


# ================================================================== Laufzeit (nur wenn der Server läuft)
def _flexano_pids() -> list[int]:
    """Nur der Server selbst („python -m flexano run“) dieser Installation – nicht „flexano doctor“ oder der Wächter."""
    try:
        import psutil
    except Exception:
        return []
    pids, home = [], os.environ.get("FLEXANO_HOME", "")
    for p in psutil.process_iter(["pid", "cmdline"]):
        try:
            cmd = [c for c in (p.info["cmdline"] or []) if not c.startswith("-X") and c != "utf8"]
            if len(cmd) >= 3 and (cmd[-2:] == ["-m", "flexano"] or cmd[-3:] == ["-m", "flexano", "run"]):
                if Path(p.cwd()).resolve() != ROOT:
                    continue
                try:
                    same = p.environ().get("FLEXANO_HOME", "") == home
                except Exception:
                    same = True
                if same:
                    pids.append(p.pid)
        except Exception:
            swallowed()
    return pids


async def check_runtime(fix: bool) -> list:
    try:
        from .fehler import summary
        n, top = summary(24)
        if n:
            where = " · ".join(f"{w} ×{k}" for w, k, _x in top)
            out_fehler = F(_t("Laufzeit"), _t("Abgefangene Fehler (24 h)"), "ok" if n < 100 else "warn",
                           _t("{n} kleinere Fehler abgefangen – häufigste Stellen: {wo}", n=n, wo=where))
        else:
            out_fehler = F(_t("Laufzeit"), _t("Abgefangene Fehler (24 h)"), "ok", _t("keine"))
    except Exception as e:
        out_fehler = F(_t("Laufzeit"), _t("Abgefangene Fehler (24 h)"), "warn", str(e)[:200])
    from . import agent as agent_mod, channels, mcp, scheduler, store, telegram
    from .automation import triggers_all
    out = []
    from .osapi import own_family
    fam = own_family()  # venv unter Windows: Starter-Prozess + echter Prozess gehören zusammen
    others = [p for p in _flexano_pids() if p not in fam]
    if others:
        if fix:
            from .osapi import terminate
            for p in others:
                terminate(p, force=True)
        out.append(F(_t("Laufzeit"), _t("Doppelte Flexano-Prozesse"), "warn", _t("{n} alte(r) Prozess(e)", n=len(others)) + (" " + _t("beendet") if fix else ""), fixed=fix))
    else:
        out.append(F(_t("Laufzeit"), _t("Prozesse"), "ok", _t("Flexano läuft genau einmal")))
    stuck = [r for r in agent_mod.ACTIVE_RUNS.values() if time.time() - r["started"] > 30 * 60]
    for r in stuck:
        if fix:
            r["ctx"].stats["cancel"] = True
    if stuck:
        out.append(F(_t("Laufzeit"), _t("Hängende Aufgaben"), "warn", _t("{n} läuft länger als 30 Min.", n=len(stuck)) + (" " + _t("– abgebrochen") if fix else ""), fixed=fix))
    old = [a for a in agent_mod.APPROVALS.values() if time.time() - a["ts"] > float(settings.get("tools.approval_timeout", 300)) + 60]
    for a in old:
        if fix:
            agent_mod.resolve_approval(a["id"], False)
    if old:
        out.append(F(_t("Laufzeit"), _t("Offene Erlaubnis-Fragen"), "warn", _t("{n} veraltet", n=len(old)) + (" " + _t("– abgelehnt") if fix else ""), fixed=fix))
    from . import extensions
    for x in extensions.all_info():
        if x["enabled"] and x["error"]:
            if fix:
                await extensions.load(x["name"])
            again = extensions.LOADED.get(x["name"], {}).get("error")
            out.append(F("Laufzeit", _t("Erweiterung {name}", name=x["title"]), "fail" if again else "ok",
                         (again or _t("nach Neuladen wieder in Ordnung"))[:200] + (" " + _t("– in der Werkstatt „🩹 Fehler von KI reparieren lassen“") if again else ""), fixed=fix and not again))
    for m in mcp.status():
        if m["error"]:
            if fix:
                await mcp.start_all()
            out.append(F("Laufzeit", _t("MCP-Server {name}", name=m["name"]), "fail", m["error"][:200] + (" " + _t("– Neustart versucht") if fix else ""), fixed=fix))
    st = channels.status()
    for ch, s in st.items():
        enabled = settings.get("telegram.enabled") if ch == "telegram" else settings.get(f"channels.{ch}.enabled")
        if not enabled:
            continue
        if s.get("running") and not s.get("error"):
            out.append(F("Laufzeit", _t("Kanal {name}", name=channels.LABELS.get(ch, ch)), "ok", _t("verbunden") + " " + (s.get("info") or "")))
        else:
            if fix:
                telegram.restart() if ch == "telegram" else channels.restart(ch)
            out.append(F("Laufzeit", _t("Kanal {name}", name=channels.LABELS.get(ch, ch)), "fail", (s.get("error") or _t("nicht verbunden"))[:200] + (" " + _t("– neu verbunden") if fix else ""), fixed=fix))
    for j in store.jobs_all():
        if j["enabled"] and not j["next_run"]:
            nr = scheduler.next_run(j["schedule"], time.time())
            if fix:
                store.q("UPDATE jobs SET next_run=?, enabled=? WHERE id=?", (nr, 1 if nr else 0, j["id"]))
            out.append(F("Laufzeit", _t("Zeitplan „{name}“", name=j["name"]), "warn", (_t("Zeitplan neu berechnet") if nr else _t("Zeitplan ungültig – ausgeschaltet")) if fix else _t("kein nächster Termin"), fixed=fix))
    for t in triggers_all():
        if t["enabled"] and t["type"] == "folder" and not Path(t["config"].get("path", "")).is_dir():
            out.append(F("Laufzeit", _t("Auslöser „{name}“", name=t["name"]), "warn", _t("Ordner gibt es nicht: {pfad}", pfad=t["config"].get("path"))))
    out.append(out_fehler)
    return out


# ================================================================== Verbindungen
async def check_connections(fix: bool, test_models: bool) -> list:
    from . import providers
    out = []
    try:
        r = await providers.http().get("https://www.google.com/generate_204", timeout=8)
        out.append(F(_t("Verbindungen"), _t("Internet"), "ok" if r.status_code in (204, 200) else "warn", _t("erreichbar")))
    except Exception as e:
        out.append(F(_t("Verbindungen"), _t("Internet"), "fail", _t("nicht erreichbar ({fehler}) – Flexano kann ohne Internet nur lokale Modelle nutzen", fehler=type(e).__name__)))
        return out
    provs = settings.providers()
    for p, conf in provs.items():
        keys = settings.api_keys(p)
        if not keys or conf.get("no_key") or not conf.get("enabled", True):
            continue
        results = []
        for i, k in enumerate(keys):
            try:
                if conf["kind"] == "anthropic":
                    r = await providers.http().get(conf["base_url"].rstrip("/") + "/v1/models", timeout=12,
                                                   headers={"x-api-key": k, "anthropic-version": "2023-06-01"})
                else:
                    r = await providers.http().get(conf["base_url"].rstrip("/") + "/models", timeout=12, headers={"Authorization": f"Bearer {k}"})
                code = r.status_code
            except Exception as e:
                code = type(e).__name__
            results.append(code)
            if code in (401, 403):
                providers.KEY_COOLDOWN[(p, i)] = time.time() + 6 * 3600
        bad = [i + 1 for i, c in enumerate(results) if c in (401, 403)]
        other = [_t("Key {nr}: {code}", nr=i + 1, code=c) for i, c in enumerate(results) if c not in (200, 401, 403)]
        if bad:
            status, detail = ("warn" if len(bad) < len(keys) else "fail"), _t("Key {nr} ungültig oder gesperrt – neuen Key eintragen", nr=", ".join(map(str, bad)))
            if len(bad) < len(keys):
                detail += " " + _t("(Flexano benutzt solange die anderen)")
        elif other:
            status, detail = "warn", "; ".join(other)
        else:
            status, detail = "ok", _t("{n} Key(s) gültig", n=len(keys))
        out.append(F("Verbindungen", conf["label"], status, detail))
    if test_models:
        from .automation import health_check, HEALTH
        await health_check()
        for role in ("free_main", "free_fast", "free_checker", "vision"):
            refs = settings.get(f"models.{role}") or []
            tested = [r for r in refs if r in HEALTH]
            dead = [r for r in tested if not HEALTH[r].get("ok") and ("404" in str(HEALTH[r].get("error")) or "not found" in str(HEALTH[r].get("error")).lower())]
            failing = [r for r in tested if not HEALTH[r].get("ok") and r not in dead]
            if fix and (dead or (refs and refs[0] in failing)):
                working = [r for r in refs if r not in dead and r not in failing]
                new = working + [r for r in failing if r in refs]
                settings.set(f"models.{role}", new)
            if dead:
                out.append(F("Verbindungen", _t("Rolle {role}", role=role), "warn", (_t("Modelle gibt es nicht mehr – entfernt:") if fix else _t("Modelle gibt es nicht mehr:")) + " " + ", ".join(dead), fixed=fix))
            if failing:
                out.append(F("Verbindungen", _t("Rolle {role}", role=role), "warn", _t("gerade gestört") + (" " + _t("(nach hinten sortiert)") if fix else "") + ": " + ", ".join(failing), fixed=fix))
            if tested and not dead and not failing:
                out.append(F("Verbindungen", _t("Rolle {role}", role=role), "ok", _t("{n} Modelle antworten", n=len(tested))))
    return out


# ================================================================== Gesamt
async def run(fix: bool = True, live: bool = True, test_models: bool = False, runtime: bool = True) -> dict:
    from . import store
    if LAST["running"]:
        return LAST
    LAST["running"] = True
    findings = []
    try:
        for fn in (check_basics, check_settings, check_data):
            try:
                findings += fn(fix)
            except Exception as e:
                findings.append(F(_t("Doktor"), fn.__name__, "fail", _t("Prüfung abgestürzt: {e}", e=e)))
        if runtime:
            try:
                findings += await check_runtime(fix)
            except Exception as e:
                findings.append(F(_t("Doktor"), _t("Laufzeit"), "fail", _t("Prüfung abgestürzt: {e}", e=e)))
        if live:
            try:
                findings += await check_connections(fix, test_models)
            except Exception as e:
                findings.append(F(_t("Doktor"), _t("Verbindungen"), "fail", _t("Prüfung abgestürzt: {e}", e=e)))
    finally:
        LAST.update(ts=time.time(), findings=findings, running=False)
    fixed = [f for f in findings if f["fixed"]]
    for f in fixed:
        store.log(f"Doktor repariert: {f['name']} – {f['detail']}")
    return LAST


async def explain(models_level: int | None = None) -> str:
    """Die KI liest Doktor-Bericht und Fehlerprotokoll und erklärt verständlich, was los ist."""
    from . import store
    from .agent import llm, roles
    probs = [f for f in LAST.get("findings", []) if f["status"] != "ok"]
    logs = store.q("SELECT level, msg, ts FROM logs WHERE level IN ('error','warn') ORDER BY id DESC LIMIT 40")
    text = ("Doktor-Bericht (nur Probleme):\n" + ("\n".join(f"- [{f['status']}] {f['area']} / {f['name']}: {f['detail']}" for f in probs) or "keine") +
            "\n\nLetzte Fehler/Warnungen im Protokoll:\n" + "\n".join(f"- {time.strftime('%d.%m. %H:%M', time.localtime(l['ts']))} {l['msg'][:300]}" for l in logs))
    R = roles(int(settings.get("regler.level", 0)) if models_level is None else models_level)
    quiet = lambda ev: asyncio.sleep(0)
    rep = await llm(R["planner"], [
        {"role": "system", "content": "Du bist der Techniker von Flexano, einem KI-Assistenten. Erkläre einem Laien auf " + i18n.reply_language_name() + ", kurz und freundlich: "
                                      "1) Was ist los (wichtigstes zuerst, Wiederholungen zusammenfassen), 2) Was Flexano schon selbst repariert hat, "
                                      "3) Was der Nutzer konkret tun soll (Schritt für Schritt, mit den Namen der Dashboard-Seiten). "
                                      "Wenn alles gut ist, sag das in einem Satz. Keine Fachbegriffe ohne Erklärung.\n\n"
                                      "FAKTEN über Flexano (nur diese benutzen, nichts erfinden):\n"
                                      "- Dashboard-Seiten heißen genau: Übersicht, Chat, Regler & Booster, Modelle & Keys, Modell-Scout, Agenten, Skills, "
                                      "Eigene Werkzeuge, Werkzeuge & MCP, Gedächtnis, Wissensbasis, Zeitplan & Auslöser, Aufgabenliste, Kanäle, Doktor, "
                                      "Rückgängig, Kosten & Logs, Alle Einstellungen.\n"
                                      "- Keys trägt man unter „Modelle & Keys“ ein; pro Anbieter sind mehrere Keys möglich (automatischer Wechsel).\n"
                                      "- Modelle für Rollen findet und testet man unter „Modell-Scout“ und weist sie dort oder unter „Regler & Booster“ zu. "
                                      "Nenne KEINE konkreten Modellnamen, die nicht im Bericht stehen.\n"
                                      "- Anbieter-Limits (429, quota, per day) erholen sich von selbst (Minuten bis zum nächsten Tag); Flexano weicht solange auf andere "
                                      "Modelle aus. Mehr Anbieter eintragen (z. B. Cerebras, SambaNova, Mistral) gibt mehr Ausweichmöglichkeiten.\n"
                                      "- „413 Request too large“ bei Groq betrifft Flexano' interne Arbeitsschritte, nicht die Länge der Nutzer-Nachrichten; "
                                      "Flexano weicht dann automatisch aus. Der Nutzer muss dafür nichts tun."},
        {"role": "user", "content": text[:12000]}], None, quiet, "doktor")
    return rep.text


def print_report(rep: dict):
    icons = {"ok": "\033[32m✔\033[0m", "warn": "\033[33m!\033[0m", "fail": "\033[31m✘\033[0m"}
    area = None
    for f in rep["findings"]:
        if f["area"] != area:
            area = f["area"]
            print(f"\n\033[1m{area}\033[0m")
        print(f"  {icons.get(f['status'], '?')} {f['name']}: {f['detail']}" + ("  \033[36m(" + _t("repariert") + ")\033[0m" if f["fixed"] else ""))
    n = {s: sum(1 for f in rep["findings"] if f["status"] == s) for s in ("ok", "warn", "fail")}
    print("\n  " + _t("{ok} in Ordnung · {warn} Hinweise · {fail} Probleme · {fixed} repariert", ok=n["ok"], warn=n["warn"], fail=n["fail"], fixed=sum(f["fixed"] for f in rep["findings"])) + "\n")


def cli():
    """flexano doctor – funktioniert auch, wenn das Dashboard nicht startet."""
    print("\n  🩺 " + _t("Flexano-Doktor prüft alles …"))
    for p in _flexano_pids():
        if p != os.getpid():
            print("  " + _t("(Flexano läuft gerade als Prozess {pid} – Laufzeit-Prüfungen bitte im Dashboard)", pid=p))
            break
    rep = asyncio.run(run(fix=True, live=True, test_models=True, runtime=False))
    print_report(rep)
