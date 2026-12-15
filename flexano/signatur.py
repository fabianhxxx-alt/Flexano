"""Signierte Updates: Nur Versionen, die mit dem Flexano-Schlüssel unterschrieben sind, werden eingespielt.

Zu jedem Release gehören zwei kleine Dateien:
  Flexano-<version>.manifest      – Liste aller Programm-Dateien mit SHA-256 („<hash>  <pfad>“, sortiert)
  Flexano-<version>.manifest.sig  – Ed25519-Unterschrift dieser Liste (Base64)
Flexano prüft vor dem Austausch: Unterschrift echt? Stimmt JEDE Datei des Downloads mit der Liste überein (keine fehlt,
keine zusätzlich)? Sonst wird nichts verändert. Der private Schlüssel liegt nur beim Betreuer, nie im Repository.
"""
from __future__ import annotations

import base64
import hashlib
import io
import tarfile
from pathlib import Path

# Öffentlicher Teil des Update-Schlüssels (darf jeder sehen)
PUBLIC_KEY = "fSU12QAer2maE2xvEWQAwGLai8oixwGfO2KEPfY1Xv0="


def render(entries: dict[str, str]) -> str:
    return "".join(f"{h}  {p}\n" for p, h in sorted(entries.items()))


def parse(text: str) -> dict[str, str]:
    out = {}
    for line in text.splitlines():
        if line.strip():
            h, _, p = line.partition("  ")
            if len(h) != 64 or not p:
                raise ValueError("Manifest ist kaputt")
            out[p] = h
    return out


def from_dir(root: Path, skip: set[str] | None = None) -> dict[str, str]:
    """Alle Dateien unter root (Pfade mit „/“). skip = Ordnernamen, die nicht dazugehören (z. B. .git, .venv)."""
    skip = skip or set()
    out = {}
    for p in sorted(root.rglob("*")):
        rel = p.relative_to(root)
        if any(part in skip or part == "__pycache__" for part in rel.parts):
            continue
        if p.is_file():
            out[rel.as_posix()] = hashlib.sha256(p.read_bytes()).hexdigest()
    return out


def from_tar(data: bytes, strip_root: bool = False) -> dict[str, str]:
    """Aus einem (unkomprimierten oder gz-)Tar, z. B. `git archive`. strip_root = obersten Ordner weglassen."""
    out = {}
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:*") as t:
        for m in t.getmembers():
            if not m.isfile():
                continue
            name = m.name.split("/", 1)[1] if strip_root and "/" in m.name else m.name
            out[name] = hashlib.sha256(t.extractfile(m).read()).hexdigest()
    return out


def verify(manifest: bytes, sig_b64: bytes, public_key: str | None = None) -> bool:
    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
    try:
        key = Ed25519PublicKey.from_public_bytes(base64.b64decode(public_key or PUBLIC_KEY))
        key.verify(base64.b64decode(sig_b64.strip()), manifest)
        return True
    except (InvalidSignature, ValueError):
        return False


def differences(expected: dict[str, str], actual: dict[str, str]) -> list[str]:
    """Was passt nicht? (leer = alles gleich)"""
    bad = [f"fehlt: {p}" for p in expected if p not in actual]
    bad += [f"zusätzlich: {p}" for p in actual if p not in expected]
    bad += [f"verändert: {p}" for p in expected if p in actual and actual[p] != expected[p]]
    return bad
