"""Tests für signierte Updates: echte Signatur wird angenommen, veränderte Dateien oder fehlende Signatur nicht.

Läuft mit einem leeren, eigenen Datenordner (FLEXANO_HOME) – deine echten Daten werden nicht angefasst. Kein Internet nötig.
"""
from __future__ import annotations

import base64
import io
import os
import sys
import tarfile
import tempfile
from pathlib import Path

import pytest

HOME = Path(os.environ.get("FLEXANO_TEST_HOME") or tempfile.mkdtemp(prefix="flexano-test-"))
os.environ["FLEXANO_TEST_HOME"] = os.environ["FLEXANO_HOME"] = str(HOME)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from cryptography.hazmat.primitives import serialization  # noqa: E402
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey  # noqa: E402

from flexano import signatur, updater  # noqa: E402
from flexano.config import settings  # noqa: E402

FILES = {"flexano/__init__.py": b'__version__ = "9.9.9"\n', "README.md": b"hallo\n", "docs/a.txt": b"a"}


def _key():
    k = Ed25519PrivateKey.generate()
    pub = base64.b64encode(k.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)).decode()
    return k, pub


def _tar(files: dict, root: str = "") -> bytes:
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as t:
        for name, data in files.items():
            info = tarfile.TarInfo((root + "/" if root else "") + name)
            info.size = len(data)
            t.addfile(info, io.BytesIO(data))
    return buf.getvalue()


def test_signatur_echt_und_falsch():
    k, pub = _key()
    man = signatur.render(signatur.from_tar(_tar(FILES))).encode()
    sig = base64.b64encode(k.sign(man))
    assert signatur.verify(man, sig, pub)
    assert not signatur.verify(man + b"x", sig, pub)  # Liste verändert
    assert not signatur.verify(man, sig, _key()[1])  # anderer Schlüssel
    assert signatur.parse(man.decode()) == signatur.from_tar(_tar(FILES))


def test_dateiliste_aus_ordner_gleich_wie_aus_tar(tmp_path):
    for name, data in FILES.items():
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_bytes(data)
    assert signatur.from_dir(tmp_path) == signatur.from_tar(_tar(FILES))
    assert signatur.from_tar(_tar(FILES, "Flexano-abc123"), strip_root=True) == signatur.from_dir(tmp_path)


def _fake_download(monkeypatch, data: bytes):
    class R:
        content = data
    monkeypatch.setattr("httpx.get", lambda *a, **k: R())


def test_veraenderter_download_wird_abgelehnt(tmp_path, monkeypatch):
    expect = signatur.from_tar(_tar(FILES))
    boese = dict(FILES, **{"flexano/__init__.py": b"import os; os.system('boese')\n"})
    _fake_download(monkeypatch, _tar(boese, "Flexano-x"))
    monkeypatch.setattr(updater, "ROOT", tmp_path / "programm")
    (tmp_path / "programm").mkdir()
    with pytest.raises(updater.UpdateRefused):
        updater._replace_from_tarball("https://example.invalid/x.tar.gz", lambda *_: None, expect=expect)
    assert not any((tmp_path / "programm").iterdir())  # nichts verändert


def test_zusaetzliche_datei_wird_abgelehnt():
    expect = signatur.from_tar(_tar(FILES))
    with pytest.raises(updater.UpdateRefused):
        updater._check_files(expect, dict(expect, **{"flexano/extra.py": "0" * 64}))


def test_offizielles_repo_ohne_signatur_gesperrt(monkeypatch):
    settings.set("update.repo", "")
    monkeypatch.setattr(updater, "repo", lambda: updater.DEFAULT_REPO)
    info = {"repo": updater.DEFAULT_REPO, "available": True, "error": ""}
    updater._signed_list(info, "v9.9.9", {"tag_name": "v9.9.9", "assets": []})
    assert info["available"] is False and "nicht signiert" in info["error"]


def test_signiertes_release_wird_angenommen(monkeypatch):
    k, pub = _key()
    monkeypatch.setattr(signatur, "PUBLIC_KEY", pub)
    monkeypatch.setattr(updater, "repo", lambda: updater.DEFAULT_REPO)
    man = signatur.render(signatur.from_tar(_tar(FILES))).encode()
    sig = base64.b64encode(k.sign(man))
    monkeypatch.setattr(updater, "_download", lambda url: man if url.endswith(".manifest") else sig)
    rel = {"tag_name": "v9.9.9", "assets": [{"name": "Flexano-9.9.9.manifest", "url": "u/Flexano-9.9.9.manifest"},
                                             {"name": "Flexano-9.9.9.manifest.sig", "url": "u/Flexano-9.9.9.manifest.sig"}]}
    info = {"repo": updater.DEFAULT_REPO, "available": True, "error": ""}
    updater._signed_list(info, "v9.9.9", rel)
    assert info["signed"] and info["expect"] == signatur.from_tar(_tar(FILES)) and not info["error"]


def test_fork_darf_unsigniert(monkeypatch):
    monkeypatch.setattr(updater, "repo", lambda: "jemand/mein-fork")
    info = {"repo": "jemand/mein-fork", "available": True, "error": ""}
    updater._signed_list(info, "v9.9.9", {"tag_name": "v9.9.9", "assets": []})
    assert info["available"] and not info["error"]


def test_git_archiv_ohne_zeilenende_umwandlung(tmp_path, monkeypatch):
    """Windows mit core.autocrlf=true: die Prüfung muss trotzdem die Original-Dateien (wie auf GitHub) sehen."""
    import shutil as _sh
    import subprocess as _sp
    if not _sh.which("git"):
        pytest.skip("kein git")

    def g(*a):
        return _sp.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *a], cwd=tmp_path, check=True, capture_output=True).stdout
    g("init", "-q")
    (tmp_path / "a.txt").write_bytes(b"zeile1\nzeile2\n")
    g("add", "-A")
    g("commit", "-q", "-m", "x")
    g("tag", "v1.0.0")
    g("config", "core.autocrlf", "true")
    expect = signatur.from_tar(g("-c", "core.autocrlf=false", "archive", "--format=tar", "v1.0.0"))
    monkeypatch.setattr(updater, "ROOT", tmp_path)
    updater._verify_git("v1.0.0", expect)  # darf nicht abgelehnt werden


def test_fruehere_adresse_gilt_als_offiziell(monkeypatch):
    # Installationen bis 2.0.0 kennen noch die alte Adresse – sie müssen weiter signierte Updates verlangen
    monkeypatch.setattr(updater.settings, "get", lambda k, d=None: "https://github.com/fabianhxxx-alt/Flexano.git" if k == "update.repo" else d)
    assert updater.repo() == updater.DEFAULT_REPO
    assert updater.official()


def test_alte_git_adresse_gilt_als_offiziell(monkeypatch):
    monkeypatch.setattr(updater.settings, "get", lambda k, d=None: "" if k == "update.repo" else d)
    monkeypatch.setattr(updater, "is_git", lambda: True)
    monkeypatch.setattr(updater, "_git", lambda *a, **k: "https://github.com/fabianhxxx-alt/Flexano.git\n")
    assert updater.repo() == updater.DEFAULT_REPO and updater.official()
    monkeypatch.setattr(updater, "_git", lambda *a, **k: "https://github.com/jemand/Flexano.git\n")
    assert updater.repo() == "jemand/Flexano" and not updater.official()
