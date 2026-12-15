"""Test: Daten aus dem alten Ordner ~/.flexplus (früherer Name) werden einmalig nach ~/.flexano kopiert.

Läuft in einem eigenen Python-Prozess mit einem leeren, erfundenen Benutzerordner – echte Daten werden nie angefasst.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _start(home: Path) -> subprocess.CompletedProcess:
    env = {k: v for k, v in os.environ.items() if k not in ("FLEXANO_HOME", "FLEXANO_SKILLS")}
    env.update(HOME=str(home), USERPROFILE=str(home))
    return subprocess.run([sys.executable, "-c", "import flexano.config"], cwd=str(ROOT), env=env,
                          capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)


def test_alte_daten_werden_kopiert():
    home = Path(tempfile.mkdtemp(prefix="flexano-umzug-"))
    old = home / ".flexplus"
    (old / "memory").mkdir(parents=True)
    (old / "memory" / "notiz.md").write_text("hallo", encoding="utf-8")
    (old / "flexplus.db").write_bytes(b"db")
    (old / "settings.json").write_text(json.dumps({"general": {"name": "FlexPlus"},
                                                   "x": {"pfad": str(old / "workspace")}}), encoding="utf-8")
    r = _start(home)
    assert r.returncode == 0, r.stderr
    new = home / ".flexano"
    s = json.loads((new / "settings.json").read_text(encoding="utf-8"))
    assert s["general"]["name"] == "Flexano"
    assert s["x"]["pfad"] == str(new / "workspace")
    assert (new / "memory" / "notiz.md").read_text(encoding="utf-8") == "hallo"
    assert (new / "flexano.db").read_bytes() == b"db"
    assert (old / "settings.json").exists() and (old / "flexplus.db").exists()  # Original bleibt


def test_vorhandene_flexano_daten_bleiben():
    home = Path(tempfile.mkdtemp(prefix="flexano-umzug-"))
    (home / ".flexplus").mkdir()
    (home / ".flexplus" / "settings.json").write_text('{"general": {"name": "Alt"}}', encoding="utf-8")
    (home / ".flexano").mkdir()
    (home / ".flexano" / "settings.json").write_text('{"general": {"name": "Neu"}}', encoding="utf-8")
    assert _start(home).returncode == 0
    assert json.loads((home / ".flexano" / "settings.json").read_text(encoding="utf-8"))["general"]["name"] == "Neu"
