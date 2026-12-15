"""Mehrsprachigkeit – klein und ohne Zusatzpakete.

Der deutsche Text ist selbst der Schlüssel: t("Gespeichert") sucht in <sprache>.json nach "Gespeichert".
Fehlt eine Übersetzung, kommt Englisch, sonst der deutsche Text. Platzhalter: t("Hallo {name}", name="Ada").
"""
from __future__ import annotations
from ..fehler import swallowed

import contextvars
import json
import locale
import os
import subprocess
import sys
from pathlib import Path

DIR = Path(__file__).resolve().parent

# Kürzel -> Name in der eigenen Sprache. Weitere Sprache: hier eintragen, dann tools/i18n_translate.py <kürzel>
LANGS = {"de": "Deutsch", "en": "English"}
# schon vorbereitet: "fr": "Français", "es": "Español", "it": "Italiano", "pt": "Português", "tr": "Türkçe",
# "pl": "Polski", "ru": "Русский", "zh": "中文", "ja": "日本語"
# Name der Sprache auf Deutsch (für Anweisungen an das Modell)
NAMES_DE = {
    "de": "Deutsch", "en": "Englisch", "fr": "Französisch", "es": "Spanisch", "it": "Italienisch", "pt": "Portugiesisch",
    "tr": "Türkisch", "pl": "Polnisch", "ru": "Russisch", "zh": "Chinesisch", "ja": "Japanisch",
}
# Windows nennt Sprachen beim Namen („German_Germany“)
_WIN = {"german": "de", "english": "en", "french": "fr", "spanish": "es", "italian": "it", "portuguese": "pt", "turkish": "tr",
        "polish": "pl", "russian": "ru", "chinese": "zh", "japanese": "ja"}

_cache: dict[str, dict] = {}
# Sprache der laufenden Dashboard-Anfrage (vom Browser mitgeschickt), damit Server-Texte zur Oberfläche passen
REQUEST_LANG: contextvars.ContextVar[str | None] = contextvars.ContextVar("flexano_lang", default=None)


def norm(code: str | None) -> str | None:
    """'en_US.UTF-8', 'en-GB', 'English_United States' -> 'en' (nur unterstützte Sprachen)."""
    if not code:
        return None
    c = str(code).strip().lower().replace("-", "_").split(".")[0]
    if c in ("c", "posix", ""):
        return None
    for k in LANGS:  # auch „Deutsch“, „English“, „Englisch“
        if c in (LANGS[k].lower(), NAMES_DE.get(k, "").lower()):
            return k
    first = c.split("_")[0]
    if first in LANGS:
        return first
    w = _WIN.get(first)
    return w if w in LANGS else None


def system_lang() -> str:
    """Sprache des Systems erkennen. Rückfall: Deutsch."""
    for var in ("FLEXANO_LANG", "LC_ALL", "LC_MESSAGES", "LANG", "LANGUAGE"):
        v = os.environ.get(var)
        if v:
            n = norm(v.split(":")[0])
            if n:
                return n
    if sys.platform == "darwin":
        try:
            out = subprocess.run(["defaults", "read", "-g", "AppleLocale"], capture_output=True, text=True, timeout=3).stdout
            n = norm(out)
            if n:
                return n
        except Exception:
            swallowed()
    if sys.platform == "win32":
        try:
            import ctypes
            n = norm(locale.windows_locale.get(ctypes.windll.kernel32.GetUserDefaultUILanguage()))
            if n:
                return n
        except Exception:
            swallowed()
    try:
        n = norm(locale.getlocale()[0])
        if n:
            return n
    except Exception:
        swallowed()
    return "de"


def current() -> str:
    """Sprache der Oberfläche: Einstellung general.ui_language, 'auto' = System."""
    env = norm(os.environ.get("FLEXANO_LANG"))
    if env:
        return env
    req = REQUEST_LANG.get()
    if req:
        return req
    try:
        from ..config import settings
        v = settings.get("general.ui_language") or "auto"
    except Exception:
        v = "auto"
    return norm(v) or system_lang()


def table(lang: str) -> dict:
    """Übersetzungen einer Sprache (ohne Rückfall)."""
    if lang not in _cache:
        f = DIR / f"{lang}.json"
        try:
            _cache[lang] = json.loads(f.read_text("utf-8")) if f.exists() else {}
        except Exception:
            _cache[lang] = {}
    return _cache[lang]


def merged(lang: str) -> dict:
    """Für die Oberfläche: Sprache + Englisch als Rückfall (Deutsch = leeres Wörterbuch)."""
    lang = norm(lang) or "de"
    if lang == "de":
        return {}
    out = dict(table("en"))
    if lang != "en":
        out.update({k: v for k, v in table(lang).items() if v})
    return out


def t(text: str, lang: str | None = None, **kw) -> str:
    lang = lang or current()
    s = text
    if lang != "de":
        s = table(lang).get(text) or table("en").get(text) or text
    if kw:
        try:
            s = s.format(**kw)
        except Exception:
            try:
                s = text.format(**kw)
            except Exception:
                swallowed()
    return s


def reply_language() -> str:
    """Anweisung für das Modell, in welcher Sprache es antwortet."""
    try:
        from ..config import settings
        v = (settings.get("general.language") or "auto").strip()
    except Exception:
        v = "auto"
    if v.lower() in ("auto", ""):
        return ("Antworte immer in der Sprache, in der der Nutzer gerade schreibt oder spricht "
                f"(wenn unklar: {NAMES_DE.get(current(), 'Deutsch')}).")
    return f"Antworte auf {NAMES_DE.get(norm(v) or '', v)}."


def reply_language_name() -> str:
    """Kurzer Name der Antwortsprache (für Zusammenfassungen u. Ä.)."""
    try:
        from ..config import settings
        v = (settings.get("general.language") or "auto").strip()
    except Exception:
        v = "auto"
    if v.lower() in ("auto", ""):
        return NAMES_DE.get(current(), "Deutsch")
    return NAMES_DE.get(norm(v) or "", v)
