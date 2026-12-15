"""Handy-App (Android): koppeln per QR-Code, gekoppelte Geräte verwalten, App-Updates bereitstellen.

Ablauf: Am PC „Handy koppeln“ → einmaliger Kopplungs-Code (10 Minuten gültig, nur einmal benutzbar) im QR-Code,
zusammen mit der WLAN-Adresse, dem Fingerabdruck des WLAN-Zertifikats und – falls an – der Tunnel-Adresse.
Die App tauscht den Code gegen ein eigenes Geräte-Token (wie eine Anmeldung, 90 Tage, wird bei Benutzung verlängert).
Am PC lässt sich jedes Gerät einzeln wieder abmelden. Ein neues Fernzugriff-Passwort meldet alle ab.
"""
from __future__ import annotations
from .fehler import swallowed

import hashlib
import hmac
import re
import secrets
import time
from urllib.parse import urlencode

from . import __version__, store
from .config import DATA, settings

PAIR_TTL = 600
_PAIRS: dict[str, float] = {}  # Hash des Kopplungs-Codes → Ablaufzeit
APK_RX = re.compile(r"^Flexano-Android-(\d+(?:\.\d+){1,3})\.apk$")


def _h(s: str) -> str:
    return hashlib.sha256(s.encode()).hexdigest()


def cert_fingerprint() -> str:
    """SHA-256 des WLAN-Zertifikats (die App vertraut genau diesem Zertifikat – kein „unsicher“-Klick nötig)."""
    try:
        from cryptography import x509
        from cryptography.hazmat.primitives import hashes
        from .remote import tls_files
        crt, _ = tls_files()
        c = x509.load_pem_x509_certificate(open(crt, "rb").read())
        return c.fingerprint(hashes.SHA256()).hex()
    except Exception:
        return ""


def addresses() -> dict:
    from . import remote
    st = remote.status()
    return {"lan": st.get("lan_url") or "", "fp": cert_fingerprint() if st.get("lan_url") else "", "tunnel": st.get("tunnel_url") or "",
            "vpn": st.get("vpn_url") or "", "lan_on": bool(st.get("lan")), "tunnel_on": bool(st.get("tunnel"))}


def new_pair_code() -> dict:
    from . import remote
    remote.ensure_password()  # ohne Passwort gibt es keinen Zugriff von außen – und keine Geräte-Tokens
    now = time.time()
    for k, exp in list(_PAIRS.items()):
        if exp < now:
            _PAIRS.pop(k, None)
    code = secrets.token_urlsafe(24)
    _PAIRS[_h(code)] = now + PAIR_TTL
    a = addresses()
    payload = "flexano://koppeln?" + urlencode({"v": 1, "code": code, "lan": a["lan"], "fp": a["fp"], "tunnel": a["tunnel"], "vpn": a.get("vpn", ""),
                                                 "name": settings.get("general.name") or "Flexano"})
    return {"code": code, "payload": payload, "qr": remote.qr_svg(payload), "expires": now + PAIR_TTL, **a}


def take_pair_code(code: str) -> bool:
    """Code prüfen und sofort verbrauchen (nur einmal benutzbar)."""
    code = str(code or "")
    if not code or len(code) > 200:
        return False
    hit = None
    for k, exp in list(_PAIRS.items()):
        if hmac.compare_digest(k, _h(code)):
            hit = (k, exp)
    if not hit:
        return False
    _PAIRS.pop(hit[0], None)
    return hit[1] >= time.time()


def devices() -> list[dict]:
    return list(settings.get("handy.geraete") or [])


def add_device(name: str, session_hash: str, user_agent: str = "") -> dict:
    d = {"app": app_version(user_agent), "id": secrets.token_hex(5), "name": (re.sub(r"[\x00-\x1f<>]", "", str(name or "")) or "Android-Handy")[:60],
         "created": time.time(), "last": time.time(), "session": session_hash}
    settings.set("handy.geraete", devices() + [d])
    store.log(f"Handy-App gekoppelt: {d['name']}")
    return d


def app_version(user_agent: str) -> str:
    m = re.search(r"FlexanoApp/(\d+(?:\.\d+){1,3})", user_agent or "")
    return m.group(1) if m else ""


def touch(session_hash: str, user_agent: str = "") -> dict | None:
    devs = devices()
    for d in devs:
        if d.get("session") == session_hash:
            v = app_version(user_agent)
            if time.time() - float(d.get("last") or 0) > 60 or (v and v != d.get("app")):
                d["last"] = time.time()
                if v:
                    d["app"] = v
                settings.set("handy.geraete", devs)
            return d
    return None


def remove_device(did: str) -> str | None:
    """Gerät entfernen – gibt den Sitzungs-Hash zurück, damit der Server die Anmeldung löscht."""
    devs = devices()
    hit = next((d for d in devs if d["id"] == did), None)
    if not hit:
        return None
    settings.set("handy.geraete", [d for d in devs if d["id"] != did])
    return hit.get("session")


def public(d: dict) -> dict:
    return {**{k: d[k] for k in ("id", "name", "created", "last")}, "app": d.get("app", "")}


# ------------------------------------------------------------------ App-Updates (aus den GitHub-Releases)
def _ver(v: str) -> tuple:
    return tuple(int(x) for x in re.findall(r"\d+", v or "0")[:4])


LOCAL_DIR = DATA / "handy-app"
MAX_APK = 150 * 1024 * 1024


def local_apks() -> list[dict]:
    """App-Dateien, die am PC abgelegt wurden (Weg ohne GitHub)."""
    out = []
    for f in (LOCAL_DIR.glob("*.apk") if LOCAL_DIR.exists() else []):
        m = APK_RX.match(f.name)
        if m:
            out.append({"version": m.group(1), "name": f.name, "size": f.stat().st_size, "path": str(f), "source": "pc",
                        "sha256": _file_sha(f), "notes": "", "release": ""})
    return sorted(out, key=lambda i: _ver(i["version"]))


_SHA_CACHE: dict[str, tuple] = {}


def _file_sha(f) -> str:
    st = f.stat()
    key = (st.st_size, st.st_mtime)
    c = _SHA_CACHE.get(str(f))
    if c and c[0] == key:
        return c[1]
    h = hashlib.sha256()
    with open(f, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    _SHA_CACHE[str(f)] = (key, h.hexdigest())
    return h.hexdigest()


def save_local_apk(filename: str, data: bytes) -> dict:
    """Neue App-Version am PC ablegen. Name muss „Flexano-Android-x.y.z.apk“ sein (daran erkennt die App die Version).
    Sicher, weil Android ein Update nur installiert, wenn es mit demselben Schlüssel signiert ist wie die installierte App."""
    import os
    name = os.path.basename(str(filename or ""))
    m = APK_RX.match(name)
    if not m:
        raise ValueError("Der Dateiname muss so aussehen: Flexano-Android-1.0.1.apk")
    if not data.startswith(b"PK") or len(data) < 10_000 or len(data) > MAX_APK:
        raise ValueError("Das ist keine gültige Android-App (.apk).")
    LOCAL_DIR.mkdir(parents=True, exist_ok=True)
    (LOCAL_DIR / name).write_bytes(data)
    store.log(f"Handy-App {m.group(1)} am PC abgelegt")
    return next(i for i in local_apks() if i["name"] == name)


async def best_apk() -> tuple[dict | None, str]:
    """Neueste App aus GitHub-Releases UND vom PC. Gibt (Info, Fehlertext von GitHub) zurück."""
    err, gh = "", None
    try:
        gh = await latest_apk()
        if gh:
            gh["source"] = "github"
    except Exception as e:
        err = str(e)
    loc = (local_apks() or [None])[-1]
    cands = [x for x in (gh, loc) if x]
    best = max(cands, key=lambda i: _ver(i["version"])) if cands else None
    return best, err


async def latest_apk() -> dict | None:
    """Neueste Android-App aus den Releases (über den PC – klappt auch, wenn GitHub fürs Handy gerade nicht erreichbar ist)."""
    from . import providers, updater
    hdr = {"Accept": "application/vnd.github+json"}
    tok = ""
    try:
        from . import github_hub
        tok = github_hub.token()
    except Exception:
        swallowed()
    if tok:
        hdr["Authorization"] = f"Bearer {tok}"
    r = await providers.http().get(f"https://api.github.com/repos/{updater.repo()}/releases?per_page=30", headers=hdr, timeout=20)
    r.raise_for_status()
    best = None
    for rel in r.json():
        if rel.get("draft"):
            continue
        for a in rel.get("assets") or []:
            m = APK_RX.match(a.get("name") or "")
            if m and (not best or _ver(m.group(1)) > _ver(best["version"])):
                dig = str(a.get("digest") or "")
                best = {"version": m.group(1), "name": a["name"], "size": a.get("size") or 0, "api_url": a.get("url"),
                        "sha256": dig.split(":", 1)[1] if dig.startswith("sha256:") else "", "notes": (rel.get("body") or "")[:3000],
                        "release": rel.get("tag_name")}
    return best


async def stream_apk(info: dict):
    """Die APK-Datei durchreichen – vom PC oder vom GitHub-Release."""
    if info.get("path"):
        with open(info["path"], "rb") as fh:
            for chunk in iter(lambda: fh.read(65536), b""):
                yield chunk
        return
    from . import providers
    hdr = {"Accept": "application/octet-stream"}
    try:
        from . import github_hub
        tok = github_hub.token()
        if tok:
            hdr["Authorization"] = f"Bearer {tok}"
    except Exception:
        swallowed()
    async with providers.http().stream("GET", info["api_url"], headers=hdr, follow_redirects=True, timeout=120) as r:
        r.raise_for_status()
        async for chunk in r.aiter_bytes(65536):
            yield chunk


def hello() -> dict:
    return {"ok": True, "version": __version__, "name": settings.get("general.name") or "Flexano", **addresses()}
