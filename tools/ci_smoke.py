"""Automatischer Kurztest für Linux, Windows und macOS (läuft auf GitHub nach jedem Hochladen).

Startet Flexano mit einem leeren Test-Datenordner, prüft Dashboard, API, Befehle und den Betriebssystem-Baustein,
und beendet alles wieder. Braucht keine Keys und kein Internet zu KI-Anbietern.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HOME = Path(tempfile.mkdtemp(prefix="flexano-ci-"))
PORT = 8791
(HOME / "settings.json").write_text(json.dumps({"server": {"port": PORT}}), encoding="utf-8")
ENV = {**os.environ, "FLEXANO_HOME": str(HOME), "FLEXANO_NO_BROWSER": "1", "PYTHONUTF8": "1", "FLEXANO_LANG": "de"}
FAIL = []


def fx(*args, timeout=180) -> subprocess.CompletedProcess:
    p = subprocess.run([sys.executable, "-X", "utf8", "-m", "flexano", *args], cwd=str(ROOT), env=ENV, capture_output=True,
                       text=True, encoding="utf-8", errors="replace", timeout=timeout)
    print(f"$ flexano {' '.join(args)}  → Code {p.returncode}\n{(p.stdout + p.stderr)[-1500:]}")
    return p


def check(name: str, ok: bool, info: str = ""):
    print(("✔ " if ok else "✘ ") + name + (f" – {info}" if info else ""), flush=True)
    if not ok:
        FAIL.append(name)


def get(path: str) -> tuple[int, str]:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{PORT}{path}", timeout=20) as r:
            return r.status, r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, ""
    except Exception as e:
        return 0, str(e)


# 1) Betriebssystem-Baustein
sys.path.insert(0, str(ROOT))
os.environ.update(ENV)
from flexano import osapi  # noqa: E402

print("System:", osapi.NAME, "·", osapi.describe())
info = osapi.system_info()
check("Systeminfo", info["ram_gb"] > 0 and info["cpus"] > 0, f"{info['ram_gb']} GB RAM, {info['cpus']} Kerne")
check("Prozessliste", len(osapi.processes(5)) > 0)
check("Autostart-Pfad", bool(str(osapi.autostart_path())))
check("Shell-Befehl", "hallo" in subprocess.run(osapi.shell_cmd("echo hallo"), capture_output=True, text=True).stdout)

# 2) Version & Doktor
check("Version", fx("version").returncode == 0)
d = fx("doctor", timeout=300)
check("Doktor läuft durch", d.returncode in (0, 1) and "Traceback" not in d.stdout + d.stderr)

# 3) Starten
s = fx("start", "--no-browser", timeout=120)
check("Start", s.returncode == 0, s.stdout.strip().splitlines()[-1] if s.stdout.strip() else "")
code, html = get("/")
check("Dashboard lädt", code == 200 and "Flexano" in html, f"HTTP {code}")
code, body = get("/api/state")
check("API antwortet", code in (200, 401), f"HTTP {code}")
check("Status", fx("status").returncode == 0)

# 3a) Programm-Fenster: Browser wird gefunden (öffnet kein Fenster)
ap = fx("app", "--zeigen")
check("Programm-Fenster", ap.returncode == 0 and "Traceback" not in ap.stdout + ap.stderr, (ap.stdout.strip().splitlines() or [""])[-1].strip())

# 3b) Sprachen: Übersetzung abrufbar, Englisch vollständig, Kommandozeile auf Englisch
code, body = get("/api/i18n/en")
try:
    tab = json.loads(body).get("table", {}) if code == 200 else {}
except Exception:
    tab = {}
check("Übersetzung Englisch", len(tab) > 100, f"{len(tab)} Texte")
ck = subprocess.run([sys.executable, "-X", "utf8", str(ROOT / "tools" / "i18n_check.py"), "--strict"], cwd=str(ROOT), env=ENV,
                    capture_output=True, text=True, encoding="utf-8", errors="replace")
print(ck.stdout[-1500:] + ck.stderr[-500:])
check("Übersetzungen vollständig", ck.returncode == 0)
ENV["FLEXANO_LANG"] = "en"
h = fx("help")
ENV["FLEXANO_LANG"] = "de"
check("Hilfe auf Englisch", h.returncode == 0 and "Traceback" not in h.stdout + h.stderr and tab.get("Starten & Stoppen", "-") in h.stdout)

# 4) Autostart an/aus (ohne den echten Rechner zu verändern: nur Datei anlegen und wieder löschen)
if os.environ.get("CI"):
    fx("autostart", "an")
    check("Autostart an", osapi.autostart_path().exists())
    fx("autostart", "aus")
    check("Autostart aus", not osapi.autostart_path().exists())

# 5) Stoppen
fx("stop")
time.sleep(2)
code, _ = get("/")
check("Stopp", code == 0, "Server ist aus" if code == 0 else f"läuft noch (HTTP {code})")
left = osapi.flexano_pids(str(HOME))
check("Keine Reste", not left, f"übrig: {left}" if left else "")

print("\n" + ("ALLES OK" if not FAIL else "FEHLER: " + ", ".join(FAIL)))
log = HOME / "logs" / "server.log"
if FAIL and log.exists():
    print("\n--- server.log ---\n" + log.read_text(encoding="utf-8", errors="replace")[-4000:])
sys.exit(1 if FAIL else 0)
