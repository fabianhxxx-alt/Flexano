"""Automatischer Update-Test (läuft auf GitHub für Linux, Windows und macOS).

Vorher: Der Programmordner steht auf einer ÄLTEREN Version (z. B. git checkout v1.2.0) und ist installiert.
Der Test spielt das Update auf den neuesten Stand ein, prüft, dass die Daten bleiben und alles startet,
und macht das Update danach wieder rückgängig.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

ROOT = Path(os.environ.get("FLEXANO_ROOT") or Path(__file__).resolve().parent.parent)  # Programmordner (Skript liegt beim Test woanders)
HOME = Path(tempfile.mkdtemp(prefix="flexano-upd-"))
PORT = 8792
(HOME / "settings.json").write_text(json.dumps({"server": {"port": PORT}, "update": {"channel": "neueste"}}), encoding="utf-8")
(HOME / "meine-notiz.txt").write_text("Diese Datei muss das Update überleben – äöü ✔", encoding="utf-8")
ENV = {**os.environ, "FLEXANO_HOME": str(HOME), "FLEXANO_NO_BROWSER": "1", "PYTHONUTF8": "1"}
FAIL = []


def fx(*args, timeout=600):
    p = subprocess.run([sys.executable, "-X", "utf8", "-m", "flexano", *args], cwd=str(ROOT), env=ENV, capture_output=True,
                       text=True, encoding="utf-8", errors="replace", timeout=timeout)
    print(f"$ flexano {' '.join(args)}  → Code {p.returncode}\n{(p.stdout + p.stderr)[-2500:]}", flush=True)
    return p


def check(name, ok, info=""):
    print(("✔ " if ok else "✘ ") + name + (f" – {info}" if info else ""), flush=True)
    if not ok:
        FAIL.append(name)


def version_on_disk() -> str:
    m = re.search(r'__version__ = "([^"]+)"', (ROOT / "flexano" / "__init__.py").read_text(encoding="utf-8"))
    return m.group(1) if m else "?"


def head() -> str:
    return subprocess.run(["git", "rev-parse", "HEAD"], cwd=str(ROOT), capture_output=True, text=True).stdout.strip()


def up() -> bool:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{PORT}/", timeout=15) as r:
            return r.status == 200
    except Exception:
        return False


before_v, before_c = version_on_disk(), head()
target_c = subprocess.run(["git", "rev-parse", "origin/main"], cwd=str(ROOT), capture_output=True, text=True).stdout.strip()
print(f"Vorher: {before_v} ({before_c[:7]}) · Ziel: origin/main ({target_c[:7]})")
if before_c == target_c:
    print("Nichts zu aktualisieren (ältere Version = neueste) – Test übersprungen.")
    sys.exit(0)

# 1) Update einspielen
u = fx("update", "--ja")
check("Update läuft durch", u.returncode == 0 and "Traceback" not in u.stdout + u.stderr)
check("Neuer Stand", head() == target_c, f"{head()[:7]}")
check("Daten bleiben", (HOME / "meine-notiz.txt").read_text(encoding="utf-8").startswith("Diese Datei muss"))
check("Sicherung angelegt", (Path.home() / "Flexano-Backups").exists())

# 2) Neue Version startet
fx("start", "--no-browser", timeout=120)
check("Neue Version startet", up())
fx("stop")
time.sleep(2)

# 3) Rückgängig
r = fx("update", "zurück", "--ja")
check("Rückgängig läuft durch", r.returncode == 0)
check("Alter Stand zurück", head() == before_c and version_on_disk() == before_v, f"{version_on_disk()} ({head()[:7]})")
check("Daten immer noch da", (HOME / "meine-notiz.txt").exists())
fx("start", "--no-browser", timeout=120)
check("Alte Version startet wieder", up())
fx("stop")

print("\n" + ("ALLES OK" if not FAIL else "FEHLER: " + ", ".join(FAIL)))
sys.exit(1 if FAIL else 0)
