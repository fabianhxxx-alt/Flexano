#!/usr/bin/env python3
"""Release signieren (nur für den Betreuer): erzeugt die signierte Dateiliste für eine Version.

  python tools/release_signieren.py v2.0.1 <pfad/zu/update-signatur.pem>

Ergebnis in dist/:  Flexano-2.0.1.manifest  +  Flexano-2.0.1.manifest.sig
Beide Dateien beim GitHub-Release mit hochladen. Flexano spielt fertige Versionen nur ein, wenn sie dazu passen.
Der private Schlüssel gehört NIE ins Repository.
"""
from __future__ import annotations

import base64
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from flexano import signatur  # noqa: E402  (nur die Hilfsfunktionen, startet nichts)


def main() -> int:
    if len(sys.argv) != 3:
        print(__doc__)
        return 2
    tag, keyfile = sys.argv[1], Path(sys.argv[2])
    from cryptography.hazmat.primitives import serialization
    key = serialization.load_pem_private_key(keyfile.read_bytes(), password=None)
    pub = base64.b64encode(key.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)).decode()
    if pub != signatur.PUBLIC_KEY:
        print("Dieser Schlüssel passt nicht zum öffentlichen Schlüssel in flexano/signatur.py – abgebrochen.")
        return 1
    # ohne Zeilenende-Umwandlung (Windows: core.autocrlf) – genau wie der Download von GitHub
    tar = subprocess.run(["git", "-C", str(ROOT), "-c", "core.autocrlf=false", "-c", "core.eol=lf", "archive", "--format=tar", tag],
                         capture_output=True, check=True).stdout
    manifest = signatur.render(signatur.from_tar(tar)).encode("utf-8")
    sig = base64.b64encode(key.sign(manifest))
    assert signatur.verify(manifest, sig)
    out = ROOT / "dist"
    out.mkdir(exist_ok=True)
    v = tag.lstrip("v")
    (out / f"Flexano-{v}.manifest").write_bytes(manifest)
    (out / f"Flexano-{v}.manifest.sig").write_bytes(sig + b"\n")
    n = len(manifest.splitlines())
    print(f"OK: {n} Dateien signiert → dist/Flexano-{v}.manifest(.sig)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
