"""Schlüsselbund des Betriebssystems (Windows-Anmeldeinformationen, macOS-Schlüsselbund, Linux Secret Service).

Wird nur benutzt, wenn eingeschaltet (Einstellung security.keyring) UND ein echter Schlüsselbund da ist.
Alles hier ist „weich“: Fehlt das Paket oder der Dienst, gibt jede Funktion None/False zurück – nie eine Ausnahme.
"""
from __future__ import annotations

from .fehler import swallowed

SERVICE = "Flexano"


def _kr():
    try:
        import keyring
        from keyring.backends import fail
        try:
            from keyring.backends import null
            bad = (fail.Keyring, null.Keyring)
        except Exception:
            bad = (fail.Keyring,)
        if isinstance(keyring.get_keyring(), bad):
            return None
        return keyring
    except Exception:
        return None


def available() -> bool:
    return _kr() is not None


def get(name: str) -> str | None:
    kr = _kr()
    if not kr:
        return None
    try:
        return kr.get_password(SERVICE, name)
    except Exception:
        swallowed()
        return None


def put(name: str, value: str) -> bool:
    """Speichern und sofort zurücklesen – True nur, wenn der Wert wirklich drinsteht."""
    kr = _kr()
    if not kr:
        return False
    try:
        kr.set_password(SERVICE, name, value)
        return kr.get_password(SERVICE, name) == value
    except Exception:
        swallowed()
        return False


def remove(name: str) -> None:
    kr = _kr()
    if kr:
        try:
            kr.delete_password(SERVICE, name)
        except Exception:
            swallowed()
