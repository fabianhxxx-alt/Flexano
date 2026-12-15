"""Tresor: Geheimnisse (Keys, Passwörter), die Flexano benutzen kann, ohne sie zu sehen.

Die KI schreibt nur Platzhalter wie {{tresor:Shop Passwort}}. Erst direkt vor dem Ausführen
eines Werkzeugs wird der echte Wert eingesetzt – und aus jedem Ergebnis wieder herausgefiltert.
Gespeichert wird verschlüsselt (Fernet/AES) in ~/.flexano/vault.json, der Schlüssel liegt getrennt in
~/.flexano/vault.key (beide nur für dich lesbar) – oder, wenn eingeschaltet (security.keyring), im Schlüsselbund
des Betriebssystems. Umziehen in beide Richtungen passiert von selbst und erst, wenn der Schlüssel am Ziel sicher steht.
Jeder Eintrag kann an Webseiten gebunden werden („domains“) – dann wird er nirgendwo sonst eingesetzt.
"""
from __future__ import annotations

import json
import os
import re
import time
import uuid

from cryptography.fernet import Fernet

from . import schluesselbund
from .config import DATA, settings

FILE = DATA / "vault.json"
KEYFILE = DATA / "vault.key"
PH = re.compile(r"\{\{\s*tresor\s*:\s*([^}]+?)\s*\}\}", re.I)


KR_NAME = "tresor-schluessel"


def _write_keyfile(key: bytes):
    tmp = KEYFILE.with_suffix(".tmp")
    tmp.write_bytes(key)
    os.chmod(tmp, 0o600)
    tmp.replace(KEYFILE)


def _key() -> bytes:
    """Den Tresor-Schlüssel holen. Zieht ihn je nach Einstellung in den Schlüsselbund oder zurück in die Datei –
    die alte Stelle wird erst geleert, wenn der Schlüssel am neuen Ort nachweislich gelesen werden kann."""
    want_kr = bool(settings.get("security.keyring")) and schluesselbund.available()
    file_key = KEYFILE.read_bytes().strip() if KEYFILE.exists() else b""
    kr_key = (schluesselbund.get(KR_NAME) or "").encode() if schluesselbund.available() else b""
    if want_kr:
        if kr_key and (not file_key or file_key == kr_key):
            if file_key:
                KEYFILE.unlink()  # Umzug war erfolgreich
            return kr_key
        if file_key:
            if schluesselbund.put(KR_NAME, file_key.decode()):
                KEYFILE.unlink()
            return file_key
    else:
        if file_key:
            return file_key
        if kr_key:  # Schlüsselbund wurde ausgeschaltet → Schlüssel zurück in die Datei
            _write_keyfile(kr_key)
            if KEYFILE.read_bytes().strip() == kr_key:
                schluesselbund.remove(KR_NAME)
            return kr_key
    if FILE.exists() and _load():  # Einträge da, aber kein Schlüssel → NIE einen neuen erzeugen (sonst wäre alles verloren)
        raise RuntimeError("Der Tresor-Schlüssel ist nicht erreichbar (Datei vault.key fehlt oder der Schlüsselbund ist gesperrt). "
                           "Es wurde nichts verändert.")
    key = Fernet.generate_key()
    if not (want_kr and schluesselbund.put(KR_NAME, key.decode())):
        _write_keyfile(key)
    return key


def _fernet() -> Fernet:
    return Fernet(_key())


def where() -> str:
    """Wo liegt der Schlüssel gerade? „schluesselbund“, „datei“ oder „neu“ (noch keiner)."""
    if KEYFILE.exists():
        return "datei"
    return "schluesselbund" if schluesselbund.get(KR_NAME) else "neu"


def _load() -> list:
    try:
        return json.loads(FILE.read_text("utf-8"))
    except Exception:
        return []


def _save(items: list):
    tmp = FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(items, ensure_ascii=False, indent=1), "utf-8")
    os.chmod(tmp, 0o600)
    tmp.replace(FILE)


def _norm(name: str) -> str:
    return re.sub(r"\s+", " ", (name or "").strip()).lower()


def listing() -> list[dict]:
    """Nur Namen & Infos – niemals Werte."""
    return [{k: v for k, v in x.items() if k != "value"} for x in _load()]


def names() -> list[str]:
    return [x["name"] for x in _load()]


def norm_domains(domains) -> list[str]:
    """„shop.de, https://www.bank.de/login“ → ["shop.de", "www.bank.de"]"""
    if isinstance(domains, str):
        domains = re.split(r"[,;\s]+", domains)
    out = []
    for d in domains or []:
        d = str(d).strip().lower()
        d = re.sub(r"^[a-z]+://", "", d).split("/")[0].split(":")[0].lstrip("*.").strip(".")
        if d and d not in out:
            out.append(d)
    return out


def domains_of(name: str) -> list[str]:
    for x in _load():
        if _norm(x["name"]) == _norm(name):
            return x.get("domains") or []
    return []


def host_allowed(name: str, host: str) -> bool:
    """Darf dieses Geheimnis an diese Adresse? Ohne Einschränkung: ja (dann wird pro Ziel nachgefragt)."""
    doms = domains_of(name)
    if not doms:
        return True
    host = (host or "").lower().strip(".")
    return bool(host) and any(host == d or host.endswith("." + d) for d in doms)


def put(name: str, value: str, kind: str = "passwort", note: str = "", domains=None) -> dict:
    name = re.sub(r"[{}]", "", (name or "").strip())[:80]
    if not name or not value:
        raise ValueError("Name und Wert sind nötig.")
    items = _load()
    enc = _fernet().encrypt(value.encode()).decode()
    for x in items:
        if _norm(x["name"]) == _norm(name):
            x.update(value=enc, kind=kind or x.get("kind"), note=note or x.get("note", ""), changed=time.time())
            if domains is not None:
                x["domains"] = norm_domains(domains)
            _save(items)
            return {k: v for k, v in x.items() if k != "value"}
    item = {"id": uuid.uuid4().hex[:8], "name": name, "kind": kind, "note": note, "created": time.time(), "changed": time.time(),
            "used": 0, "last_used": 0, "domains": norm_domains(domains), "value": enc}
    items.append(item)
    _save(items)
    return {k: v for k, v in item.items() if k != "value"}


def delete(i: str) -> bool:
    items = _load()
    rest = [x for x in items if x["id"] != i]
    _save(rest)
    return len(rest) != len(items)


def _value(name: str) -> str | None:
    for x in _load():
        if _norm(x["name"]) == _norm(name):
            return _fernet().decrypt(x["value"].encode()).decode()
    return None


def _touch(used: set):
    if not used:
        return
    items = _load()
    for x in items:
        if _norm(x["name"]) in used:
            x["used"] = x.get("used", 0) + 1
            x["last_used"] = time.time()
    _save(items)


def find_placeholders(obj) -> set[str]:
    out = set()
    if isinstance(obj, str):
        out |= {m.group(1) for m in PH.finditer(obj)}
    elif isinstance(obj, dict):
        for v in obj.values():
            out |= find_placeholders(v)
    elif isinstance(obj, list):
        for v in obj:
            out |= find_placeholders(v)
    return out


def fill(obj, missing: list):
    """Setzt echte Werte für die Platzhalter ein (nur direkt vor dem Ausführen)."""
    if isinstance(obj, str):
        def rep(m):
            v = _value(m.group(1))
            if v is None:
                missing.append(m.group(1))
                return m.group(0)
            return v
        return PH.sub(rep, obj)
    if isinstance(obj, dict):
        return {k: fill(v, missing) for k, v in obj.items()}
    if isinstance(obj, list):
        return [fill(v, missing) for v in obj]
    return obj


def scrub(text: str, used: set[str] | None = None) -> str:
    """Filtert echte Werte aus Texten wieder heraus (Werkzeug-Ergebnisse, Protokoll)."""
    if not isinstance(text, str) or not text:
        return text
    for x in _load():
        if used is not None and _norm(x["name"]) not in used:
            continue
        try:
            v = _fernet().decrypt(x["value"].encode()).decode()
        except Exception:
            continue
        if len(v) >= 4 and v in text:
            text = text.replace(v, "{{tresor:" + x["name"] + "}}")
    return text


def mark_used(names_: set[str]):
    _touch({_norm(n) for n in names_})
