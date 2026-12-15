"""Tests für Updates: Flexano muss Updates auch finden, wenn Git nicht installiert ist (Installation als ZIP).

Start:  python -m pytest tests -q
Läuft mit einem leeren, eigenen Datenordner (FLEXANO_HOME) – deine echten Daten werden nicht angefasst. Kein Internet nötig.
"""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

# ein gemeinsamer, leerer Test-Datenordner für alle Testdateien (nie dein echter Flexano-Ordner)
HOME = Path(os.environ.get("FLEXANO_TEST_HOME") or tempfile.mkdtemp(prefix="flexano-test-"))
os.environ["FLEXANO_TEST_HOME"] = os.environ["FLEXANO_HOME"] = str(HOME)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from flexano.config import settings  # noqa: E402
from flexano import updater  # noqa: E402


def _ohne_git(monkeypatch):
    def kein_git(*a, **k):
        raise FileNotFoundError("git")
    monkeypatch.setattr(updater.subprocess, "run", kein_git)
    monkeypatch.setattr(updater.shutil, "which", lambda name: None)
    settings.set("update.repo", "")
    updater.CACHE.clear()


def test_repo_ohne_git(monkeypatch):
    _ohne_git(monkeypatch)
    assert updater.repo() == updater.DEFAULT_REPO


def test_update_pruefen_ohne_git_stuerzt_nicht_ab(monkeypatch):
    _ohne_git(monkeypatch)
    monkeypatch.setattr(updater, "_http_json", lambda url: [{"tag_name": "v99.0.0", "body": "neu", "prerelease": False, "draft": False,
                                                              "tarball_url": "https://example.invalid/x.tar.gz", "zipball_url": ""}])
    info = updater.check(force=True)
    assert info["mode"] == "download"
    assert info["repo"] == updater.DEFAULT_REPO


def test_repository_nicht_erreichbar_klare_meldung(monkeypatch):
    _ohne_git(monkeypatch)

    def nicht_da(url):
        raise FileNotFoundError(url)
    monkeypatch.setattr(updater, "_http_json", nicht_da)
    info = updater.check(force=True)
    assert "nicht erreichbar" in info["error"] and "api.github.com" not in info["error"]


def test_git_befehl_ohne_git(monkeypatch):
    _ohne_git(monkeypatch)
    assert updater._git("status", check=False) == ""
    try:
        updater._git("status")
    except RuntimeError as e:
        assert "nicht installiert" in str(e)
    else:
        raise AssertionError("hätte einen Fehler melden müssen")



def test_update_trotz_umgeschriebener_historie(tmp_path, monkeypatch):
    """„Diverging branches“: alter Stand wird als Zweig aufgehoben, dann wird gewechselt – nichts geht verloren."""
    import shutil as _sh
    import subprocess as _sp

    import pytest
    if not _sh.which("git"):
        pytest.skip("kein git")

    def g(cwd, *a):
        return _sp.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *a], cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()
    origin, local = tmp_path / "origin", tmp_path / "local"
    origin.mkdir()
    g(origin, "init", "-q", "-b", "main")
    (origin / "a.txt").write_text("alt", "utf-8")
    g(origin, "add", "-A")
    g(origin, "commit", "-q", "-m", "alt")
    g(tmp_path, "clone", "-q", str(origin), str(local))
    g(origin, "checkout", "-q", "--orphan", "neu")  # Historie neu geschrieben
    (origin / "a.txt").write_text("neu", "utf-8")
    g(origin, "add", "-A")
    g(origin, "commit", "-q", "-m", "neu")
    g(origin, "branch", "-M", "main")
    g(origin, "tag", "v9.0.0")
    g(local, "fetch", "-q", "--tags", "origin")
    old = g(local, "rev-parse", "HEAD")
    monkeypatch.setattr(updater, "ROOT", local)
    kept = updater.git_switch("v9.0.0", old)
    assert kept.startswith("flexano-vorher-") and (local / "a.txt").read_text("utf-8") == "neu"
    assert g(local, "rev-parse", kept) == old  # alter Stand ist noch da



def test_update_mit_eigenen_aenderungen_und_ohne_git_weg(tmp_path, monkeypatch):
    """Von Hand geänderte Dateien → beiseitelegen (stash) statt Abbruch; Git kaputt → direkt als Paket laden."""
    calls = []

    def fake_git(*a, check=True):
        calls.append(a)
        if a[0] == "status":
            return " M flexano/agent.py"
        if a[0] == "rev-parse":
            return "abc123"
        if a[0] == "merge":
            raise RuntimeError("fatal: Not possible to fast-forward")
        if a[0] == "reset":
            raise RuntimeError("kaputt")
        return ""
    monkeypatch.setattr(updater, "_git", fake_git)
    got = {}

    def fake_tar(url, log):
        got["url"] = url
        return tmp_path / "alt"
    monkeypatch.setattr(updater, "_replace_from_tarball", fake_tar)
    monkeypatch.setattr(updater, "_backup", lambda: tmp_path / "backup")
    monkeypatch.setattr(updater, "selftest", lambda: (True, ""))
    monkeypatch.setattr(updater.subprocess, "run", lambda *a, **k: type("R", (), {"returncode": 0, "stdout": "", "stderr": ""})())
    monkeypatch.setattr(updater, "LAST", tmp_path / "last.json")
    info = {"mode": "git", "target": "v9.9.9", "channel": "stabil", "available": True, "latest": "9.9.9", "current": "1.0.0", "url": ""}
    try:
        updater.apply(log=lambda *_: None, info=info)
    except Exception:
        pass  # Neustart-Teil braucht echte Umgebung – hier zählt nur der Weg dorthin
    assert any(c[0] == "stash" for c in calls)  # eigene Änderungen beiseitegelegt
    assert got.get("url", "").endswith("/tarball/v9.9.9")  # Ersatzweg: als Paket geladen
