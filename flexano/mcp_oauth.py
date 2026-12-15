"""Anmelden per Klick für Apps im Netz (OAuth 2.1 nach der MCP-Autorisierungs-Spezifikation).

Ablauf:
 1. Die App antwortet ohne Anmeldung mit 401 und verweist auf ihre „Protected Resource Metadata“ (RFC 9728).
 2. Daraus: Anmelde-Server → dessen Metadaten (RFC 8414 / OpenID).
 3. Flexano meldet sich als App an – per Selbst-Registrierung (RFC 7591), sonst mit seiner Adresse als Kennung
    (Client-ID-Metadaten, z. B. Home Assistant).
 4. Du meldest dich im Browser beim Dienst an (mit PKCE S256, „resource“ nach RFC 8707).
 5. Der Dienst schickt dich zurück zu Flexano; Flexano tauscht den Code gegen Token und erneuert sie selbst.
Die Token liegen im Schlüsselspeicher (nie in den Einstellungen).
"""
from __future__ import annotations

import base64
import hashlib
import json
import re
import secrets
import time
from urllib.parse import urlencode, urlsplit, urlunsplit

import httpx

from .config import settings

CALLBACK = "/api/apps/oauth/callback"
_PENDING: dict[str, dict] = {}  # state → laufende Anmeldung (10 Minuten gültig, nur einmal benutzbar)


class LoginNeeded(RuntimeError):
    """Die App braucht eine Anmeldung (401 mit Hinweis auf OAuth)."""

    def __init__(self, metadata_url: str = ""):
        super().__init__("Anmeldung nötig – unter Apps auf „Anmelden“ drücken.")
        self.metadata_url = metadata_url


def _key(app: str) -> str:
    from .mcp import secret_key
    return secret_key(app, "oauth")


def _load(app: str) -> dict:
    try:
        return json.loads(settings.secret(_key(app)) or "{}")
    except Exception:
        return {}


def _save(app: str, data: dict):
    settings.set_secret(_key(app), json.dumps(data) if data else "")


def logged_in(app: str) -> bool:
    return bool(_load(app).get("access_token"))


def logout(app: str):
    _save(app, {})


def metadata_url_from(www_authenticate: str) -> str:
    m = re.search(r'resource_metadata="([^"]+)"', www_authenticate or "")
    return m.group(1) if m else ""


def _origin(url: str) -> str:
    p = urlsplit(url)
    return urlunsplit((p.scheme, p.netloc, "", "", ""))


def _check_url(url: str, base: str):
    """Nur http(s); http nur, wenn auch die App selbst über http läuft (z. B. Home Assistant im Heimnetz)."""
    p = urlsplit(url)
    if p.scheme not in ("http", "https") or not p.netloc:
        raise RuntimeError(f"Ungültige Adresse vom Anmelde-Server: {url}")
    if p.scheme == "http" and urlsplit(base).scheme == "https":
        raise RuntimeError("Der Anmelde-Server will unverschlüsselt (http) arbeiten – abgelehnt.")


async def discover(server_url: str, metadata_url: str = "") -> dict:
    """Anmelde-Server und seine Adressen herausfinden."""
    async with httpx.AsyncClient(timeout=20, follow_redirects=True) as c:
        if not metadata_url:
            r = await c.post(server_url, json={"jsonrpc": "2.0", "id": 0, "method": "initialize", "params": {}},
                             headers={"Accept": "application/json, text/event-stream"})
            metadata_url = metadata_url_from(r.headers.get("www-authenticate", ""))
        prm = {}
        cands = [metadata_url] if metadata_url else []
        path = urlsplit(server_url).path.rstrip("/")
        cands += [f"{_origin(server_url)}/.well-known/oauth-protected-resource{path}", f"{_origin(server_url)}/.well-known/oauth-protected-resource"]
        for u in cands:
            try:
                r = await c.get(u)
                if r.status_code == 200:
                    prm = r.json()
                    break
            except Exception:
                continue
        issuer = ((prm.get("authorization_servers") or [None])[0]) or _origin(server_url)
        _check_url(issuer, server_url)
        ip = urlsplit(issuer)
        ipath = ip.path.rstrip("/")
        meta = {}
        for u in (f"{_origin(issuer)}/.well-known/oauth-authorization-server{ipath}", f"{_origin(issuer)}/.well-known/openid-configuration{ipath}",
                  f"{issuer.rstrip('/')}/.well-known/oauth-authorization-server", f"{issuer.rstrip('/')}/.well-known/openid-configuration"):
            try:
                r = await c.get(u)
                if r.status_code == 200 and "authorization_endpoint" in r.text:
                    meta = r.json()
                    break
            except Exception:
                continue
    if not meta.get("authorization_endpoint") or not meta.get("token_endpoint"):
        raise RuntimeError("Diese App bietet keine Anmeldung per Klick an – bitte einen Token eintragen.")
    for k in ("authorization_endpoint", "token_endpoint", "registration_endpoint"):
        if meta.get(k):
            _check_url(meta[k], server_url)
    if "S256" not in (meta.get("code_challenge_methods_supported") or ["S256"]):
        raise RuntimeError("Der Anmelde-Server unterstützt kein sicheres PKCE (S256).")
    return {"resource": prm.get("resource") or server_url, "issuer": issuer, **{k: meta.get(k) for k in (
        "authorization_endpoint", "token_endpoint", "registration_endpoint", "scopes_supported", "client_id_metadata_document_supported")}}


async def start(app: str, server_url: str, flexano_base: str) -> str:
    """Anmeldung beginnen. Gibt die Adresse zurück, die im Browser geöffnet wird."""
    meta = await discover(server_url)
    redirect = flexano_base.rstrip("/") + CALLBACK
    client_id, client_secret = "", ""
    if meta.get("registration_endpoint"):
        async with httpx.AsyncClient(timeout=20) as c:
            r = await c.post(meta["registration_endpoint"], json={
                "client_name": "Flexano", "redirect_uris": [redirect], "grant_types": ["authorization_code", "refresh_token"],
                "response_types": ["code"], "token_endpoint_auth_method": "none"})
            if r.status_code >= 400:
                raise RuntimeError(f"Registrierung beim Dienst fehlgeschlagen ({r.status_code})")
            reg = r.json()
            client_id, client_secret = reg.get("client_id", ""), reg.get("client_secret", "")
    else:
        client_id = flexano_base.rstrip("/") + "/"  # Adresse als Kennung (z. B. Home Assistant / IndieAuth)
    if not client_id:
        raise RuntimeError("Der Dienst hat Flexano keine Kennung gegeben.")
    verifier = secrets.token_urlsafe(48)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    state = secrets.token_urlsafe(24)
    for s, p in list(_PENDING.items()):
        if time.time() - p["ts"] > 600:
            _PENDING.pop(s, None)
    _PENDING[state] = {"app": app, "verifier": verifier, "redirect": redirect, "client_id": client_id,
                       "client_secret": client_secret, "token_endpoint": meta["token_endpoint"], "resource": meta["resource"], "ts": time.time()}
    q = {"response_type": "code", "client_id": client_id, "redirect_uri": redirect, "state": state,
         "code_challenge": challenge, "code_challenge_method": "S256", "resource": meta["resource"]}
    if meta.get("scopes_supported"):
        q["scope"] = " ".join(meta["scopes_supported"])
    sep = "&" if "?" in meta["authorization_endpoint"] else "?"
    return meta["authorization_endpoint"] + sep + urlencode(q)


async def _token_request(endpoint: str, data: dict) -> dict:
    async with httpx.AsyncClient(timeout=20) as c:
        r = await c.post(endpoint, data=data, headers={"Accept": "application/json"})
    if r.status_code >= 400:
        raise RuntimeError(f"Der Dienst hat die Anmeldung abgelehnt ({r.status_code})")
    tok = r.json()
    if not tok.get("access_token"):
        raise RuntimeError("Der Dienst hat keinen Zugangs-Token geschickt.")
    return tok


async def finish(state: str, code: str) -> str:
    """Rückkehr vom Dienst: Code gegen Token tauschen. Gibt den App-Namen zurück."""
    p = _PENDING.pop(state, None)  # nur einmal benutzbar
    if not p or time.time() - p["ts"] > 600:
        raise RuntimeError("Diese Anmeldung ist abgelaufen oder unbekannt – bitte noch einmal auf „Anmelden“ drücken.")
    data = {"grant_type": "authorization_code", "code": code, "redirect_uri": p["redirect"], "client_id": p["client_id"],
            "code_verifier": p["verifier"], "resource": p["resource"]}
    if p["client_secret"]:
        data["client_secret"] = p["client_secret"]
    tok = await _token_request(p["token_endpoint"], data)
    _save(p["app"], {"access_token": tok["access_token"], "refresh_token": tok.get("refresh_token", ""),
                     "expires_at": time.time() + float(tok.get("expires_in") or 3600), "token_endpoint": p["token_endpoint"],
                     "client_id": p["client_id"], "client_secret": p["client_secret"], "resource": p["resource"]})
    return p["app"]


async def access_token(app: str, force_refresh: bool = False) -> str:
    """Gültigen Zugangs-Token liefern – bei Bedarf selbst erneuern."""
    d = _load(app)
    if not d.get("access_token"):
        raise LoginNeeded()
    if force_refresh or time.time() > float(d.get("expires_at") or 0) - 60:
        if not d.get("refresh_token"):
            logout(app)
            raise LoginNeeded()
        data = {"grant_type": "refresh_token", "refresh_token": d["refresh_token"], "client_id": d["client_id"], "resource": d.get("resource", "")}
        if d.get("client_secret"):
            data["client_secret"] = d["client_secret"]
        try:
            tok = await _token_request(d["token_endpoint"], data)
        except Exception:
            logout(app)
            raise LoginNeeded()
        d.update(access_token=tok["access_token"], expires_at=time.time() + float(tok.get("expires_in") or 3600),
                 refresh_token=tok.get("refresh_token") or d["refresh_token"])
        _save(app, d)
    return d["access_token"]
