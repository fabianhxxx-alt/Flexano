"""Der Terminal-Befehl `flexano` – alles, was man im Dashboard kann, geht auch hier.

  flexano                 Hilfe (oder: starten, wenn noch nichts eingerichtet ist)
  flexano start           Flexano im Hintergrund starten (und Dashboard öffnen)
  flexano setup           Einrichtungs-Assistent (KI-Modelle, Keys, Telegram …)
  flexano doctor          Alles prüfen und reparieren
  … alle Befehle: flexano hilfe
"""
from __future__ import annotations
from .fehler import swallowed

import argparse
import asyncio
import getpass
import os
import re
import signal
import socket
import subprocess
import sys
import time
from pathlib import Path

from . import __version__, i18n, osapi
from .config import DATA, ROOT, settings
from .i18n import t as _t

PIDFILE = DATA / "flexano.pid"
LOGFILE = DATA / "logs" / "server.log"
AUTOSTART = osapi.autostart_path()

# ------------------------------------------------------------------ Farben
_TTY = bool(sys.stdout and sys.stdout.isatty()) and os.environ.get("NO_COLOR") is None
B, G, Y, R, C, D, X = (("\033[1m", "\033[32m", "\033[33m", "\033[31m", "\033[36m", "\033[2m", "\033[0m") if _TTY else ("",) * 7)
OK, WARN, FAIL = f"{G}✔{X}", f"{Y}!{X}", f"{R}✘{X}"


def say(*a):
    print("  " + " ".join(str(x) for x in a))


def head(t):
    print(f"\n  {B}{t}{X}")


def ask(q: str, default: str = "") -> str:
    try:
        a = input(f"  {C}?{X} {q}{f' {D}[{default}]{X}' if default else ''} ").strip()
    except (EOFError, KeyboardInterrupt):
        print()
        raise SystemExit(1)
    return a or default


def yes(q: str, default: bool = True) -> bool:
    a = ask(q + (_t(" (J/n)") if default else _t(" (j/N)"))).lower()
    return default if not a else a in ("j", "ja", "y", "yes")


def choose(q: str, options: list[tuple[str, str]], default: int = 1) -> str:
    """Nummern-Auswahl. options = [(wert, beschreibung)]"""
    print(f"  {C}?{X} {q}")
    for i, (_, label) in enumerate(options, 1):
        print(f"     {B}{i}{X}) {label}")
    while True:
        a = ask(_t("Nummer:"), str(default))
        if a.isdigit() and 1 <= int(a) <= len(options):
            return options[int(a) - 1][0]


# ------------------------------------------------------------------ Server: läuft er?
def port() -> int:
    return int(settings.get("server.port") or 8765)


def url() -> str:
    return f"http://localhost:{port()}"


def running() -> bool:
    with socket.socket() as s:
        s.settimeout(0.5)
        return s.connect_ex(("127.0.0.1", port())) == 0


def _server_pids() -> list[int]:
    """Alle Flexano-Server-Prozesse dieser Installation (Wächter + Server)."""
    return osapi.flexano_pids(os.environ.get("FLEXANO_HOME", ""))


def wait_up(sec: float = 40) -> bool:
    t = time.time()
    while time.time() - t < sec:
        if running():
            return True
        time.sleep(0.5)
    return False


# ------------------------------------------------------------------ Befehle: Server
def cmd_run(a=None):
    """Im Vordergrund laufen (für den Wächter, systemd, Docker oder zum Zuschauen)."""
    import uvicorn
    host = settings.get("server.host", "127.0.0.1")
    if running():
        say(_t("Flexano läuft bereits: {url}", url=url()))
        return
    say(_t("Flexano läuft. Dashboard: {url}", url=url()) + f"  {D}" + _t("(Strg+C beendet)") + X)
    if host != "0.0.0.0":
        uvicorn.run("flexano.server:app", host=host, port=port(), log_level="warning", timeout_graceful_shutdown=3)
        return
    # Im WLAN: zusätzlich eine sichere https-Adresse (Port +1) – ohne sie sperren Browser Mikrofon und Kamera
    from .remote import tls_files, lan_ip
    from .server import app
    servers = [uvicorn.Server(uvicorn.Config(app, host=host, port=port(), log_level="warning", timeout_graceful_shutdown=3))]
    try:
        crt, key = tls_files()
        servers.append(uvicorn.Server(uvicorn.Config(app, host=host, port=port() + 1, log_level="warning", ssl_certfile=crt, ssl_keyfile=key,
                                                     timeout_graceful_shutdown=3, lifespan="off")))  # nur Seiten ausliefern, nichts doppelt starten
        say(_t("Im WLAN (sicher, mit Mikrofon): https://{ip}:{port}", ip=lan_ip(), port=port() + 1))
    except Exception as e:
        say(f"{WARN} " + _t("Sichere WLAN-Adresse ging nicht: {e}", e=e))
    for sv in servers[1:]:
        sv.install_signal_handlers = lambda: None  # Signale nur einmal behandeln

    async def both():
        await asyncio.gather(*(sv.serve() for sv in servers))
    asyncio.run(both())


def cmd_waechter(a=None):
    """Wächter: startet den Server und bei Absturz sofort neu (nach 3 Abstürzen hilft erst der Doktor)."""
    PIDFILE.write_text(str(os.getpid()))
    child = {"p": None}

    def stop(*_):
        if child["p"] and child["p"].poll() is None:
            child["p"].terminate()
            try:
                child["p"].wait(8)
            except Exception:
                child["p"].kill()
        PIDFILE.unlink(missing_ok=True)
        raise SystemExit(0)
    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    crashes, doctor_rounds, env = 0, 0, {**os.environ, "FLEXANO_NO_BROWSER": "1"}
    from . import updater
    LOGFILE.parent.mkdir(parents=True, exist_ok=True)
    while True:
        t = time.time()
        # Ausgaben (auch Fehlermeldungen beim Absturz) ausdrücklich ins Protokoll – sonst gehen sie unter Windows verloren
        with open(LOGFILE, "a", encoding="utf-8") as log:
            child["p"] = subprocess.Popen([sys.executable, "-m", "flexano", "run"], cwd=str(ROOT), env=env,
                                          stdout=log, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, **osapi.hidden())
            code = child["p"].wait()
        if code in (0, 130, 143, -15):
            break
        if time.time() - t < 30 and running():  # Port ist belegt: ein anderes Flexano läuft schon → nicht endlos neu starten
            print("ℹ️  " + _t("Ein anderes Flexano läuft schon auf {url} – dieser Wächter beendet sich.", url=url()), flush=True)
            break
        crashes = 0 if time.time() - t > 300 else crashes + 1
        if crashes == 0:
            doctor_rounds = 0
        print("⚠️  " + _t("Flexano ist beendet (Code {code}) – starte neu …", code=code), flush=True)
        rec = updater.last()
        if crashes >= 2 and rec and time.time() - rec.get("time", 0) < 900:  # stürzt direkt nach einem Update ab → zurück
            print("↩️  " + _t("Neue Version {to} stürzt ab – gehe automatisch zurück auf {von} …", to=rec.get("to"), von=rec.get("from")), flush=True)
            subprocess.run([sys.executable, "-m", "flexano", "update", "zurück", "--ja"], cwd=str(ROOT), env=env, **osapi.hidden())
            crashes = 0
            continue
        if crashes >= 3:
            doctor_rounds += 1
            if doctor_rounds > 3:  # der Doktor konnte es dreimal nicht reparieren → aufhören statt endlos weiterzumachen
                print("🛑 " + _t("Flexano startet immer wieder nicht. Bitte „flexano doctor“ und „flexano logs“ ansehen."), flush=True)
                break
            print("🩺 " + _t("Mehrere Abstürze – der Doktor prüft und repariert …"), flush=True)
            subprocess.run([sys.executable, "-m", "flexano", "doctor"], cwd=str(ROOT), env=env, **osapi.hidden())
            crashes = 0
        time.sleep(1 if code == 3 else 5)  # Code 3 = gewollter Neustart (z. B. Fernzugriff)
    PIDFILE.unlink(missing_ok=True)


def cmd_start(a=None):
    quiet = bool(getattr(a, "leise", False))
    if running():
        if not quiet:
            say(f"{OK} " + _t("Flexano läuft schon:") + f" {B}{url()}{X}")
        if not getattr(a, "no_browser", False) and not quiet:
            _open()
        return
    if not quiet:
        say(_t("Starte Flexano …"))
    LOGFILE.parent.mkdir(parents=True, exist_ok=True)
    log = open(LOGFILE, "a", encoding="utf-8")
    log.write(f"\n===== Start {time.strftime('%Y-%m-%d %H:%M:%S')} =====\n")
    log.flush()
    subprocess.Popen([sys.executable, "-m", "flexano", "_waechter"], cwd=str(ROOT), stdout=log, stderr=log,
                     stdin=subprocess.DEVNULL, env={**os.environ, "PYTHONUTF8": "1"}, **osapi.detach())
    if wait_up():
        if not quiet:
            say(f"{OK} " + _t("Flexano läuft:") + f" {B}{url()}{X}")
            if not _has_ai():
                say(f"{WARN} " + _t("Noch keine KI eingerichtet →") + f" {B}flexano setup{X} " + _t("(oder im Dashboard)"))
        if not getattr(a, "no_browser", False) and not quiet:
            _open()
    else:
        say(f"{FAIL} " + _t("Flexano startet nicht. Schau mal: {logs} oder {doctor}", logs=f"{B}flexano logs{X}", doctor=f"{B}flexano doctor{X}"))
        raise SystemExit(1)


def cmd_stop(a=None):
    pids = _server_pids()
    if not pids and not running():
        say(_t("Flexano läuft gerade nicht."))
        return
    for p in sorted(pids, key=lambda p: p not in _waechter_pids()):  # Wächter zuerst, sonst startet er neu
        osapi.terminate(p)
    t = time.time()
    while running() and time.time() - t < 15:
        time.sleep(0.3)
    for p in _server_pids():
        osapi.terminate(p, force=True)
    PIDFILE.unlink(missing_ok=True)
    say(f"{OK} " + _t("Flexano ist gestoppt."))


def _waechter_pids() -> list[int]:
    try:
        return [int(PIDFILE.read_text())]
    except Exception:
        return []


def cmd_restart(a=None):
    cmd_stop()
    time.sleep(1)
    a = a or argparse.Namespace()
    a.no_browser = True
    cmd_start(a)


def _open(force_browser: bool = False):
    if os.environ.get("FLEXANO_NO_BROWSER"):
        return
    if not force_browser and (settings.get("general.window") or "programm") == "programm":
        try:
            from . import desktop
            if desktop.open_window(url()):
                return
            say(f"{WARN} " + _t("Kein passender Browser für das Programm-Fenster gefunden – öffne das Dashboard im Browser."))
        except Exception as e:
            say(f"{WARN} " + _t("Programm-Fenster ging nicht ({fehler}) – öffne das Dashboard im Browser.", fehler=e))
    try:
        osapi.open_path(url())
    except Exception:
        import webbrowser
        webbrowser.open(url())


def cmd_open(a=None):
    if not running():
        cmd_start(argparse.Namespace(no_browser=True))
    _open(force_browser=True)
    if running():
        say(_t("Dashboard: {url}", url=url()))


def cmd_app(a=None):
    """flexano app – Flexano als eigenes Programm-Fenster öffnen (startet es vorher, falls nötig)."""
    from . import desktop
    if getattr(a, "zeigen", False):
        exe = desktop.find_browser()
        if exe:
            say(f"{OK} " + _t("Programm-Fenster über: {pfad}", pfad=exe))
        else:
            say(f"{WARN} " + _t("Kein passender Browser gefunden – das Dashboard öffnet sich dann im normalen Browser."))
        return
    if not running():
        cmd_start(argparse.Namespace(no_browser=True))
    if os.environ.get("FLEXANO_NO_BROWSER"):
        return
    if not desktop.open_window(url()):
        say(f"{WARN} " + _t("Kein passender Browser für das Programm-Fenster gefunden – öffne das Dashboard im Browser."))
        _open(force_browser=True)


def _has_ai() -> bool:
    provs = settings.providers()
    return any(settings.api_keys(p) for p in provs) or bool(settings.get("models.local"))


def cmd_status(a=None):
    from . import faehigkeiten
    head(f"Flexano {__version__}")
    say(f"{OK if running() else FAIL} " + _t("Server:") + " " + (_t("läuft –") + f" {B}{url()}{X}" if running() else _t("aus") + f"  {D}" + _t("(starten: flexano start)") + X))
    provs = settings.providers()
    keyed = [provs[p]["label"].split(" (")[0] for p in provs if settings.api_keys(p)]
    say(f"{OK if keyed else FAIL} " + _t("KI-Anbieter:") + " " + (", ".join(keyed) if keyed else _t("keiner eingerichtet → flexano setup")))
    main = (settings.get("models.free_main") or ["-"])[0]
    say("   " + _t("Regler {level} · Stärke {strength} · Hauptmodell {main}", level=settings.get("regler.level"), strength=settings.get("boost.strength"), main=main))
    ch = []
    if settings.get("telegram.enabled"):
        ch.append("Telegram")
    ch += [k for k in ("discord", "slack", "matrix", "email", "ntfy", "signal") if (settings.get(f"channels.{k}") or {}).get("enabled")]
    say(f"{OK if ch else D + '·' + X} " + _t("Kanäle:") + " " + (", ".join(ch) if ch else _t("nur Dashboard  (flexano channels)")))
    say(f"{OK if AUTOSTART.exists() else D + '·' + X} " + _t("Autostart:") + " " + (_t("an") if AUTOSTART.exists() else _t("aus  (flexano autostart an)")))
    gaps = [c for c in faehigkeiten.check() if c["status"] in ("fehlt", "teilweise")]
    say(f"{OK if not gaps else WARN} " + _t("Fähigkeiten:") + " " + (_t("alles da") if not gaps else _t("{n} mit Lücken → flexano check", n=len(gaps))))
    say(f"{D}" + _t("Daten: {pfad}", pfad=DATA) + f"{X}\n")


def cmd_logs(a=None):
    from . import store
    n = int(getattr(a, "n", 40) or 40)
    rows = store.q("SELECT id, ts, level, msg FROM logs ORDER BY id DESC LIMIT ?", (n,))[::-1]
    col = {"error": R, "warn": Y}
    last = 0
    for r in rows:
        print(f"  {D}{time.strftime('%d.%m %H:%M:%S', time.localtime(r['ts']))}{X} {col.get(r['level'], '')}{r['msg'][:300]}{X}")
        last = r["id"]
    if getattr(a, "follow", False):
        try:
            while True:
                time.sleep(1)
                for r in store.q("SELECT id, ts, level, msg FROM logs WHERE id > ? ORDER BY id", (last,)):
                    print(f"  {D}{time.strftime('%d.%m %H:%M:%S', time.localtime(r['ts']))}{X} {col.get(r['level'], '')}{r['msg'][:300]}{X}")
                    last = r["id"]
        except KeyboardInterrupt:
            print()


# ------------------------------------------------------------------ Befehle: Prüfen & Einrichten
def cmd_doctor(a=None):
    from .doctor import cli
    cli()


def cmd_setup(a=None):
    from .einrichtung import wizard
    wizard(section=getattr(a, "bereich", None) or None)


def cmd_check(a=None):
    from . import faehigkeiten
    faehigkeiten.cli(fix=bool(getattr(a, "fix", False)))


def cmd_chat(a=None):
    from .einrichtung import terminal_chat
    terminal_chat()


def cmd_ask(a):
    """Eine Frage stellen, Antwort ausgeben (gut für Skripte)."""
    from .agent import Agent

    async def emit(ev):
        if ev["type"] == "approval":
            from .agent import resolve_approval
            resolve_approval(ev["id"], False)
            print(f"  {WARN} " + _t("Abgelehnt (braucht Erlaubnis): {grund}", grund=ev.get("reason", "")[:200]), file=sys.stderr)
    print(asyncio.run(Agent(emit, source="terminal").run(" ".join(a.frage), _session("terminal-fragen"))))


def _session(name: str) -> str:
    from . import store
    return store.ensure_session(None, source="terminal")


# ------------------------------------------------------------------ Modelle & Keys
def cmd_models(a):
    from .agent import roles, _usable
    from . import providers
    act = (a.aktion or "liste").lower()
    if act in ("liste", "list", "ls"):
        head(_t("Modelle je Rolle (das erste zuerst, die anderen springen ein)"))
        names = {"free_main": _t("Hauptmodell"), "free_fast": _t("Schnell (kleine Entscheidungen)"), "free_checker": _t("Prüfer"),
                 "premium": _t("Premium (Regler 1–3)"), "vision": _t("Bilder verstehen")}
        for k, lab in names.items():
            lst = settings.get(f"models.{k}") or []
            use = _usable(lst)
            say(f"{B}{lab}{X}  {D}(models.{k}){X}")
            for r in lst:
                say(f"   {OK if r in use else D + '·' + X} {r}" + ("" if r in use else f"  {D}" + _t("(kein Key)") + X))
        r = roles(int(settings.get("regler.level", 0)))
        say("\n  " + _t("Gerade aktiv:") + f" {B}{(r.get('worker') or ['-'])[0]}{X}  {D}" + _t("(Regler {level})", level=r["level"]) + f"{X}\n")
    elif act in ("setzen", "set"):
        if not a.wert or len(a.wert) < 2:
            say(_t("Nutzung: flexano models setzen ROLLE ANBIETER:MODELL   (Rollen: free_main, free_fast, free_checker, premium, vision)"))
            return
        role, ref = a.wert[0], a.wert[1]
        lst = [ref] + [x for x in (settings.get(f"models.{role}") or []) if x != ref]
        settings.set(f"models.{role}", lst)
        say(f"{OK} " + _t("{role}: {ref} steht jetzt an erster Stelle.", role=role, ref=ref))
    elif act == "test":
        refs = a.wert or [(settings.get("models.free_main") or [""])[0]]
        for ref in refs:
            r = asyncio.run(providers.test(ref))
            say(f"{OK if r['ok'] else FAIL} {ref}: " + (f"{r.get('answer', '')[:60]} ({r['seconds']} s)" if r["ok"] else r.get("error", "")[:200]))
    elif act in ("verfuegbar", "verfügbar", "available"):
        p = (a.wert or [""])[0]
        if not p:
            say(_t("Nutzung: flexano models verfügbar ANBIETER   (z. B. groq)"))
            return
        for m in asyncio.run(providers.list_models(p)):
            print(f"  {p}:{m}")
    elif act in ("auto", "automatisch"):
        from .einrichtung import auto_assign
        for line in asyncio.run(auto_assign(verbose=True)):
            say(line)
    else:
        say(_t("Nutzung: flexano models [liste | setzen ROLLE MODELL | test [MODELL] | verfügbar ANBIETER | auto]"))


def cmd_keys(a):
    act = (a.aktion or "liste").lower()
    provs = settings.providers()
    if act in ("liste", "list", "ls"):
        head(_t("API-Keys  (Werte werden nie angezeigt)"))
        for p, c in provs.items():
            n = len(settings.api_keys(p))
            if n or c.get("no_key"):
                say(f"{OK} {c['label']:<32} " + (_t("{n} Keys", n=n) if n > 1 else _t("1 Key") if n else f"{D}" + _t("ohne Key nutzbar") + X))
        missing = [p for p, c in provs.items() if not settings.api_keys(p) and not c.get("no_key")]
        say("\n  " + D + _t("Noch ohne Key: {liste}", liste=", ".join(missing[:14]) + (" …" if len(missing) > 14 else "")) + X)
        say("  " + D + _t("Key eintragen: flexano keys add ANBIETER") + X + "\n")
    elif act in ("add", "neu", "hinzufügen"):
        p = (a.wert or [""])[0] or ask(_t("Welcher Anbieter? (z. B. groq, nvidia, openrouter, gemini, openai, anthropic)"))
        if p not in provs:
            say(f"{FAIL} " + _t("Unbekannter Anbieter „{p}“. Bekannt: {liste}", p=p, liste=", ".join(provs)))
            return
        if provs[p].get("key_url"):
            say(_t("Key holen:") + f" {B}{provs[p]['key_url']}{X}")
        k = getpass.getpass(f"  {C}?{X} " + _t("Key für {anbieter} (wird nicht angezeigt):", anbieter=provs[p]["label"]) + " ").strip()
        if not k:
            return
        from .einrichtung import add_and_test
        say(_t("Prüfe den Key mit einer echten Anfrage …"))
        asyncio.run(add_and_test(p, k, verbose=True))
    elif act in ("entfernen", "remove", "rm"):
        p = (a.wert or [""])[0]
        if p not in provs or not settings.api_keys(p):
            say(_t("Nutzung: flexano keys entfernen ANBIETER [NUMMER]"))
            return
        idx = int(a.wert[1]) - 1 if len(a.wert) > 1 else 0
        settings.remove_api_key(p, idx)
        say(f"{OK} " + _t("Key {nr} von {anbieter} entfernt.", nr=idx + 1, anbieter=provs[p]["label"]))
    else:
        say(_t("Nutzung: flexano keys [liste | add ANBIETER | entfernen ANBIETER [NR]]"))


def cmd_channels(a):
    act = (a.aktion or "status").lower()
    if act == "status":
        from . import channels
        head(_t("Kanäle"))
        tg = settings.get("telegram.enabled") and settings.secret("telegram_bot_token")
        say(f"{OK if tg else D + '·' + X} Telegram" + ("" if tg else f"  {D}" + _t("(einrichten: flexano channels telegram)") + X))
        for k, lab in channels.LABELS.items():
            if k == "telegram":
                continue
            on = (settings.get(f"channels.{k}") or {}).get("enabled")
            say(f"{OK if on else D + '·' + X} {lab}" + ("" if on else f"  {D}(" + ("flexano channels ntfy" if k == "ntfy" else _t("im Dashboard: Einstellungen → Kanäle")) + f"){X}"))
        print()
    elif act == "telegram":
        from .einrichtung import setup_telegram
        setup_telegram()
    elif act == "ntfy":
        from .einrichtung import setup_ntfy
        setup_ntfy()
    else:
        say(_t("Nutzung: flexano channels [status | telegram | ntfy]   – alle anderen im Dashboard unter Kanäle"))


# ------------------------------------------------------------------ Autostart, Update, Backup
def cmd_autostart(a):
    act = (a.aktion or "status").lower()
    if act in ("an", "on", "ein"):
        osapi.autostart_on([sys.executable, "-m", "flexano", "start", "--leise"], str(ROOT / "flexano" / "web" / "brand" / "flexano-512.png"))
        say(f"{OK} " + _t("Autostart ist an – Flexano startet nach jeder Anmeldung im Hintergrund."))
    elif act in ("aus", "off"):
        AUTOSTART.unlink(missing_ok=True)
        say(f"{OK} " + _t("Autostart ist aus."))
    else:
        say(_t("Autostart:") + f" {B}{_t('an') if AUTOSTART.exists() else _t('aus')}{X}   {D}" + _t("(flexano autostart an | aus)") + X)


def cmd_update(a=None):
    """flexano update [prüfen | zurück | kanal stabil|neueste | repo NAME/Flexano] [--ja]"""
    from . import updater
    act = (getattr(a, "aktion", None) or "").lower()
    wert = getattr(a, "wert", None) or []
    if act in ("kanal", "channel"):
        if wert and wert[0] in ("stabil", "neueste"):
            settings.set("update.channel", wert[0])
        say(_t("Update-Kanal:") + f" {B}{settings.get('update.channel') or 'stabil'}{X}  {D}" + _t("(stabil = fertige Versionen · neueste = jede Änderung)") + X)
        return
    if act == "repo":
        if wert:
            settings.set("update.repo", wert[0])
        say(_t("Repository:") + f" {B}{updater.repo() or _t('– nicht eingestellt –')}{X}")
        return
    if act in ("zurück", "zurueck", "rollback", "undo"):
        rec = updater.last()
        if not rec:
            say(_t("Es gibt kein Update, das man rückgängig machen könnte."))
            return
        if not getattr(a, "ja", False) and not yes(_t("Zurück von {to} auf {von}?", to=rec.get("to"), von=rec.get("from"))):
            return
        try:
            updater.rollback(log=lambda m: say(m))
        except Exception as e:
            say(f"{FAIL} {e}")
            raise SystemExit(1)
        if running():
            cmd_restart()
        return
    say(_t("Suche nach Updates …"))
    info = updater.check(force=True)
    say(_t("Installiert:") + f" {B}{info['current']}{X}  ·  " + _t("Weg:") + " " + (_t("Git") if info["mode"] == "git" else _t("Download von GitHub")) + "  ·  " + _t("Kanal:") + f" {info['channel']}"
        + (f"  ·  {info['repo']}" if info['repo'] else ""))
    if info["error"]:
        say(f"{WARN} {info['error']}")
        return
    if not info["available"]:
        say(f"{OK} " + _t("Du hast die neueste Version."))
        return
    say(f"{B}" + _t("Neu: {version}", version=info["latest"]) + X)
    if info["notes"]:
        print("  " + info["notes"][:1500].replace("\n", "\n  "))
    if act in ("prüfen", "pruefen", "check"):
        say(_t("Einspielen mit:") + f" {B}flexano update{X}")
        return
    if not getattr(a, "ja", False) and not yes(_t("Jetzt aktualisieren? (Deine Daten bleiben, vorher wird gesichert)")):
        return
    try:
        res = updater.apply(log=lambda m: say(m), info=info)
    except Exception as e:
        say(f"{FAIL} {e}")
        raise SystemExit(1)
    say(f"{OK} " + _t("Update fertig: {von} → {nach}", von=res["from"], nach=res["to"]) + f"   {D}" + _t("(rückgängig: flexano update zurück)") + X)
    if running():
        cmd_restart()



def _home_rel(p) -> str:
    """Pfad mit ~ statt dem eigenen Home-Ordner (für Anleitungen)."""
    try:
        rel = str(Path(p).resolve().relative_to(Path.home()))
        return "~" if rel == "." else "~/" + rel
    except ValueError:
        return str(p)

def cmd_backup(a=None):
    """Sicherung: eigener Ordner mit Backup (Programm + Daten) und Anleitung mit gleichem Namen. Keys & Tresor bleiben draußen."""
    import sqlite3
    import tarfile
    import tempfile
    import shutil
    name = f"Flexano-Backup-{time.strftime('%Y-%m-%d_%H%M')}"
    base = Path(getattr(a, "ziel", "") or (Path.home() / "Flexano-Backups")).expanduser()
    folder = base / name
    folder.mkdir(parents=True, exist_ok=True)
    dest = folder / f"{name}.tar.gz"
    skip = {"browser-profile", "cache", "voices", "checkpoints", "tls", "bin", "flexano.pid", "flexano.db", "flexano.db-wal", "flexano.db-shm",
            "secrets.json", "secrets.json.bak", "vault.json", "vault.key"}  # Keys & Tresor aus Sicherheit nie im Backup
    say(_t("Sichere Programm und Daten …"))
    tmp = Path(tempfile.mkdtemp())
    try:
        has_db = (DATA / "flexano.db").exists()
        if has_db:
            src = sqlite3.connect(f"file:{DATA / 'flexano.db'}?mode=ro", uri=True)
            dst = sqlite3.connect(tmp / "flexano.db")
            src.backup(dst)  # Datenbank sauber kopieren, auch wenn Flexano läuft
            dst.close()
            src.close()
        with tarfile.open(dest, "w:gz") as t:
            t.add(ROOT, arcname="Flexano", filter=lambda ti: None if any(x in (".venv", "__pycache__") for x in Path(ti.name).parts) else ti)
            for p in DATA.iterdir():
                if p.name in skip:
                    continue
                if p.name == "voice_id":
                    for f in p.glob("*.json"):
                        t.add(f, arcname=f".flexano/voice_id/{f.name}")
                    continue
                t.add(p, arcname=f".flexano/{p.name}")
            if has_db:
                t.add(tmp / "flexano.db", arcname=".flexano/flexano.db")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    osapi.chmod_private(dest)
    (folder / f"{name} - ANLEITUNG Wiederherstellen.txt").write_text(f"""Flexano – Backup wiederherstellen ({name})
===================================

Inhalt: Flexano/ = das Programm · .flexano/ = deine Daten (Einstellungen, Chats, Gedächtnis, Skills, Erweiterungen, Kalender, Team)
NICHT enthalten: API-Keys, Tresor, Stimmen-Modelle, Browser-Zwischenspeicher (aus Sicherheit bzw. neu ladbar)

1. Falls Flexano läuft:            flexano stop
2. Programm zurück:                 tar -xzf {name}.tar.gz -C {_home_rel(ROOT.parent)} Flexano
3. Daten zurück:                    tar -xzf {name}.tar.gz -C ~ .flexano
4. Installieren:                    {_home_rel(ROOT.parent)}/Flexano/{'install.ps1' if osapi.IS_WIN else 'install.sh'}
5. Starten:                         flexano start   (oder Doppelklick auf „Flexano“)
6. API-Keys & Telegram neu:         Dashboard → Einrichtung / Kanäle  (oder: flexano keys add ANBIETER)

Achtung: Schritt 3 überschreibt die aktuellen Daten in ~/.flexano.
""")
    say(f"{OK} " + _t("Gespeichert im Ordner:") + f" {B}{folder}{X}  ({dest.stat().st_size // 1024} KB)")
    say("   " + _t("Darin: das Backup und „{datei}“", datei=f"{name} - ANLEITUNG Wiederherstellen.txt"))
    say(f"{WARN} " + _t("API-Keys und Tresor sind aus Sicherheit NICHT dabei."))


def cmd_dev(a):
    os.execv(sys.executable, [sys.executable, str(ROOT / "tools" / "flexano-dev.py"), *a.rest])


def cmd_nach_update(a=None):
    """Läuft nach einem Update mit dem NEUEN Code: Daten an die neue Version anpassen (Migrationen), dann prüfen.
    Spätere Versionen tragen hier ihre Umstellungen ein (vorherige Version steht in a.von)."""
    von = (getattr(a, "von", None) or "0").strip()
    from .doctor import run as doctor_run
    asyncio.run(doctor_run(fix=True, live=False, test_models=False, runtime=False))
    _desktop_symbole_auffrischen()
    say(_t("Nach-Update-Schritt erledigt (von {von} auf {version}).", von=von, version=__version__))


def _desktop_symbole_auffrischen():
    """Ab 1.4.0: Linux-Symbole zeigen das Programm-Fenster in der Taskleiste mit Flexano-Symbol (ältere Installationen nachrüsten)."""
    if not osapi.IS_LINUX:
        return
    desk = Path.home() / "Desktop"
    try:
        out = subprocess.run(["xdg-user-dir", "DESKTOP"], capture_output=True, text=True, timeout=5).stdout.strip()
        desk = Path(out) if out else desk
    except Exception:
        swallowed()
    # Symbol als App-Symbol installieren. Mit einem Dateipfad als Icon
    # zeichnet der Desktop (z. B. Nemo) das Bild mit weißen Ecken.
    icon_ok = False
    try:
        import shutil
        for s in (64, 192, 512):
            d = Path.home() / f".local/share/icons/hicolor/{s}x{s}/apps"
            d.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / "flexano" / "web" / "brand" / f"flexano-{s}.png", d / "flexano.png")
        subprocess.run(["gtk-update-icon-cache", "-q", "-t", str(Path.home() / ".local/share/icons/hicolor")],
                       capture_output=True, timeout=10)
        icon_ok = True
    except Exception:
        swallowed()
    for f in (Path.home() / ".local/share/applications/flexano.desktop", desk / "Flexano.desktop"):
        try:
            s = f.read_text("utf-8")
        except Exception:
            continue
        if "[Desktop Entry]" not in s:
            continue
        neu = s
        if "StartupWMClass=" not in neu:
            neu = neu.replace("Terminal=false\n", "Terminal=false\nStartupWMClass=Flexano\n", 1)
        if icon_ok:
            neu = re.sub(r"(?m)^Icon=/.*flexano-512\.png$", "Icon=flexano", neu)
        if neu == s:
            continue
        try:
            f.write_text(neu, encoding="utf-8")
        except Exception:
            swallowed()


def cmd_version(a=None):
    print(f"Flexano {__version__}  ·  Programm: {ROOT}  ·  Daten: {DATA}")


# ------------------------------------------------------------------ Hilfe & Verteilung
def _help() -> str:
    def l(cmd: str, text: str, alias: str = "") -> str:
        return f"    {cmd:<23} {text}" + (f"  {D}({alias}){X}" if alias else "")
    return "\n".join([
        "",
        f"  {B}Flexano{X} – " + _t("dein KI-Agent") + f"  {D}(" + _t("Version {v}", v=__version__) + f"){X}",
        "",
        f"  {B}" + _t("Starten & Stoppen") + X,
        l("flexano start", _t("im Hintergrund starten und Flexano öffnen"), "starten"),
        l("flexano stop", _t("beenden"), "stopp"),
        l("flexano restart", _t("neu starten"), "neustart"),
        l("flexano status", _t("läuft alles? was ist eingerichtet?")),
        l("flexano app", _t("als eigenes Programm-Fenster öffnen"), "programm"),
        l("flexano open", _t("Dashboard im Browser öffnen"), "öffnen"),
        l("flexano run", _t("im Vordergrund laufen lassen (Strg+C beendet)")),
        "",
        f"  {B}" + _t("Einrichten") + X,
        l("flexano setup", _t("Einrichtungs-Assistent: KI, Keys, Telegram, Rechte …"), "einrichten, onboard"),
        l("flexano setup ki", _t("nur einen Teil:") + " ki · kanäle · sprechen · rechte · fernzugriff · autostart"),
        l("flexano keys [add X]", _t("API-Keys anzeigen / eintragen (Werte bleiben geheim)")),
        l("flexano models", _t("Modelle je Rolle") + " · setzen · test · verfügbar ANBIETER · auto", "modelle"),
        l("flexano channels", _t("Kanäle") + " · telegram · ntfy", "kanäle"),
        l("flexano check [--fix]", _t("reichen die Modelle für Telefonieren, Bilder, Sprechen …?"), "fähigkeiten"),
        l("flexano autostart an", _t("nach der Anmeldung automatisch starten") + " (aus = " + _t("abschalten") + ")"),
        l("flexano language [XX]", _t("Sprache der Oberfläche zeigen / ändern") + " (auto, " + ", ".join(i18n.LANGS) + ")", "sprache"),
        "",
        f"  {B}" + _t("Benutzen") + X,
        l("flexano chat", _t("im Terminal chatten")),
        l("flexano ask \"" + _t("Frage") + "\"", _t("eine Frage stellen, Antwort ausgeben"), "frag"),
        "",
        f"  {B}" + _t("Wartung") + X,
        l("flexano doctor", _t("alles prüfen und reparieren"), "doktor"),
        l("flexano logs [-f]", _t("Protokoll ansehen (-f = live mitlesen)")),
        l("flexano update", _t("neue Version von GitHub holen (Daten bleiben)"), "aktualisieren"),
        l("flexano update prüfen", _t("nur nachsehen") + " · update zurück = " + _t("rückgängig") + " · update kanal stabil|neueste"),
        l("flexano backup [ORT]", _t("Sicherung deiner Daten"), "sicherung"),
        l("flexano version", ""),
        l("flexano dev …", _t("Werkzeuge für Entwickler (Erweiterungen bauen)")),
        "",
        f"  {D}" + _t("Daten: {pfad}", pfad=DATA) + "   ·   " + _t("Dashboard: {url}", url=url()) + X,
        "",
    ])


def cmd_language(a=None):
    """flexano language [auto|de|en|…] – Sprache der Oberfläche zeigen oder ändern."""
    from . import i18n
    code = (getattr(a, "kuerzel", None) or "").strip().lower()
    cur = settings.get("general.ui_language") or "auto"
    if not code:
        head(_t("Sprache der Oberfläche"))
        say(_t("Eingestellt: {sprache}", sprache=f"{B}{cur}{X}") + f"  {D}(" + _t("gerade aktiv: {sprache}", sprache=i18n.current()) + f"){X}")
        say(f"{B}auto{X}  {D}" + _t("wie dein Computer") + X)
        for k, name in i18n.LANGS.items():
            say(f"{B}{k}{X}  {name}")
        say("\n  " + D + _t("Ändern: flexano language KÜRZEL") + X + "\n")
        return
    if code != "auto" and code not in i18n.LANGS:
        say(f"{FAIL} " + _t("Unbekannte Sprache „{code}“. Möglich: auto, {liste}", code=code, liste=", ".join(i18n.LANGS)))
        raise SystemExit(1)
    settings.set("general.ui_language", code)
    say(f"{OK} " + _t("Sprache der Oberfläche: {sprache}", sprache=code))


ALIASES = {"starten": "start", "stopp": "stop", "beenden": "stop", "neustart": "restart", "öffnen": "open", "oeffnen": "open",
           "dashboard": "open", "einrichten": "setup", "onboard": "setup", "configure": "setup", "konfigurieren": "setup",
           "doktor": "doctor", "modelle": "models", "model": "models", "key": "keys", "schlüssel": "keys", "kanäle": "channels",
           "kanaele": "channels", "fähigkeiten": "check", "faehigkeiten": "check", "frag": "ask", "frage": "ask",
           "aktualisieren": "update", "sicherung": "backup", "log": "logs", "protokoll": "logs", "hilfe": "help", "sprache": "language", "programm": "app", "fenster": "app", "-h": "help",
           "--help": "help", "--version": "version", "-v": "version", "serve": "run", "gateway": "start"}


def main(argv: list[str] | None = None):
    for s in (sys.stdout, sys.stderr):  # Umlaute und ✔ auch in der Windows-Konsole
        try:
            s.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            swallowed()
    if osapi.IS_WIN and _TTY:
        os.system("")  # Farben (ANSI) in der Windows-Konsole einschalten
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv:
        argv[0] = ALIASES.get(argv[0].lower(), argv[0].lower())
    if not argv:
        print(_help())
        if not _has_ai():
            say(f"{WARN} " + _t("Noch nichts eingerichtet. Los geht's mit:") + f" {B}flexano setup{X}\n")
        return
    p = argparse.ArgumentParser(prog="flexano", add_help=False)
    sub = p.add_subparsers(dest="cmd")
    for name in ("stop", "restart", "status", "open", "run", "doctor", "chat", "version", "help", "_waechter"):
        sub.add_parser(name, add_help=False)
    s = sub.add_parser("start", add_help=False)
    s.add_argument("--no-browser", action="store_true")
    s.add_argument("--leise", action="store_true")
    s = sub.add_parser("setup", add_help=False)
    s.add_argument("bereich", nargs="?")
    s = sub.add_parser("check", add_help=False)
    s.add_argument("--fix", action="store_true")
    s = sub.add_parser("logs", add_help=False)
    s.add_argument("-f", "--follow", action="store_true")
    s.add_argument("-n", type=int, default=40)
    s = sub.add_parser("ask", add_help=False)
    s.add_argument("frage", nargs="+")
    for name in ("models", "keys", "channels", "autostart"):
        s = sub.add_parser(name, add_help=False)
        s.add_argument("aktion", nargs="?")
        s.add_argument("wert", nargs="*")
    s = sub.add_parser("app", add_help=False)
    s.add_argument("--zeigen", action="store_true")
    s = sub.add_parser("language", add_help=False)
    s.add_argument("kuerzel", nargs="?")
    s = sub.add_parser("backup", add_help=False)
    s.add_argument("ziel", nargs="?")
    s = sub.add_parser("_nach_update", add_help=False)
    s.add_argument("von", nargs="?")
    s = sub.add_parser("dev", add_help=False)
    s.add_argument("rest", nargs=argparse.REMAINDER)
    s = sub.add_parser("update", add_help=False)
    s.add_argument("aktion", nargs="?")
    s.add_argument("wert", nargs="*")
    s.add_argument("--ja", "-y", action="store_true")
    try:
        a = p.parse_args(argv)
    except SystemExit:
        print("\n  " + _t("Unbekannter Befehl. {cmd} zeigt alle Befehle.", cmd=f"{B}flexano hilfe{X}") + "\n")
        raise
    fn = {"start": cmd_start, "stop": cmd_stop, "restart": cmd_restart, "status": cmd_status, "open": cmd_open, "run": cmd_run,
          "_waechter": cmd_waechter, "doctor": cmd_doctor, "setup": cmd_setup, "check": cmd_check, "chat": cmd_chat, "ask": cmd_ask,
          "models": cmd_models, "keys": cmd_keys, "channels": cmd_channels, "autostart": cmd_autostart, "update": cmd_update,
          "backup": cmd_backup, "dev": cmd_dev, "_nach_update": cmd_nach_update, "version": cmd_version, "logs": cmd_logs,
          "language": cmd_language, "app": cmd_app, "help": lambda a: print(_help())}.get(a.cmd)
    if not fn:
        print(_help())
        return
    fn(a)


if __name__ == "__main__":
    main()
