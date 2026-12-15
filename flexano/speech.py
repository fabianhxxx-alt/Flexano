"""Sprache für alle Wege (Dashboard, Telegram, Discord, Anrufe …): hören (Sprache → Text) und sprechen (Text → Stimme).

Flexano richtet das selbst ein – mit dem, was gerade da ist:
- bekannte Anbieter (Groq, OpenAI, Mistral, Gemini, ElevenLabs, Deepgram, Together, DeepInfra …),
- JEDER andere Anbieter mit OpenAI-kompatibler Schnittstelle (auch eigene oder lokale Server): Flexano schaut in dessen
  Modell-Liste nach Sprach-Modellen (whisper, transcribe, voxtral, tts, speech …) und nimmt sie automatisch dazu,
- lokal: faster-whisper (hören) und Piper (sprechen), ganz ohne Internet.
Fällt einer aus (Limit, Fehler, kein Key), springt automatisch der nächste ein.
"""
from __future__ import annotations
from .fehler import swallowed

import asyncio
import base64
import json
import re
import time

from .config import DATA, settings
from . import providers

CACHE = DATA / "sprach_modelle.json"
COOLDOWN: dict[str, float] = {}
LAST: dict[str, str] = {}  # zuletzt erfolgreich (für die Anzeige)

# Bekannte Anbieter → bestes Modell. (Anbieter-Name wie in Flexano; nur wenn ein Key da ist.)
STT_KNOWN = [("groq", "whisper-large-v3-turbo"), ("openai", "gpt-4o-mini-transcribe"), ("mistral", "voxtral-mini-latest"),
             ("deepinfra", "openai/whisper-large-v3-turbo"), ("together", "openai/whisper-large-v3"), ("fireworks", "whisper-v3")]
TTS_KNOWN = [("openai", "gpt-4o-mini-tts", "alloy")]
STT_WORDS = re.compile(r"whisper|transcri|voxtral|scribe|speech-to-text|stt|parakeet|canary", re.I)
TTS_WORDS = re.compile(r"(^|[-_/])tts|text-to-speech|speech(?!.*to-text)|kokoro|orpheus|playai|aura|sonic|piper", re.I)
FOREIGN = re.compile(r"english|arabic|chinese|japanese|korean|french|spanish|hindi|portuguese|russian|italian|turkish|dutch|saudi|[-_](en|zh|ja|ar|fr|es)([-_]|$)", re.I)
LANG_OK = {"de": r"german|deutsch|multilingual|[-_]de([-_]|$)", "en": r"english|multilingual|[-_]en([-_]|$)"}
SPEECH_ONLY = {"elevenlabs": "ElevenLabs", "deepgram": "Deepgram"}  # reine Sprach-Anbieter (nur Key, keine Chat-Modelle)


def _keyed(p: str) -> bool:
    conf = settings.providers().get(p)
    if p in SPEECH_ONLY:
        return bool(settings.api_keys(p))
    return bool(conf) and conf.get("enabled", True) and (bool(settings.api_keys(p)) or bool(conf.get("no_key")))


# ------------------------------------------------------------------ Modell-Listen durchsuchen (einmal am Tag)
def _cache() -> dict:
    try:
        return json.loads(CACHE.read_text())
    except Exception:
        return {}


async def discover(force: bool = False) -> dict:
    """Schaut bei allen eingerichteten Anbietern nach Sprach-Modellen."""
    c = _cache()
    if not force and time.time() - c.get("ts", 0) < 86400:
        return c
    found = {"stt": [], "tts": [], "ts": time.time()}
    provs = settings.providers()

    async def one(p):
        conf = provs[p]
        if conf.get("kind") != "openai" or not _keyed(p) or p in ("pollinations", "llm7", "openrouter", "nvidia", "huggingface"):
            return
        try:
            ids = await asyncio.wait_for(providers.list_models(p), 12)
        except Exception:
            return
        lang = (settings.get("voice.language") or "de")[:2]
        for m in ids:
            if re.search(r"live|realtime|embed|vision", m, re.I):
                continue  # Live-Modelle brauchen eine andere Schnittstelle
            other = FOREIGN.search(m) and not re.search(LANG_OK.get(lang, "multilingual"), m, re.I)
            if STT_WORDS.search(m):
                found["stt"].append(f"{p}:{m}")
            elif TTS_WORDS.search(m) and not re.search(r"whisper", m, re.I) and not other and p != "gemini":
                found["tts"].append(f"{p}:{m}")  # Gemini-Stimmen laufen über den eigenen Gemini-Weg

    await asyncio.gather(*(one(p) for p in provs))
    try:
        CACHE.write_text(json.dumps(found))
    except Exception:
        swallowed()
    return found


# ------------------------------------------------------------------ Reihenfolge festlegen
def stt_chain() -> list[str]:
    """Alle Wege, Sprache zu verstehen – bester zuerst."""
    from .voice import installed
    out = []
    own = settings.get("models.speech_to_text") or ""
    if settings.get("models.local_only") or settings.get("voice.stt") == "lokal":
        out.append("lokal")
    if own and own != "auto" and _keyed(own.split(":", 1)[0]):
        out.append(own)
    out += [f"{p}:{m}" for p, m in STT_KNOWN if _keyed(p)]
    if _keyed("elevenlabs"):
        out.append("elevenlabs:scribe_v1")
    if _keyed("deepgram"):
        out.append("deepgram:nova-3")
    out += [r for r in _cache().get("stt", []) if _keyed(r.split(":", 1)[0])]
    if _keyed("gemini"):
        out.append("gemini:" + _gemini_model())
    if installed().get("faster_whisper"):
        out.append("lokal")
    if settings.get("models.local_only"):
        out = [r for r in out if r == "lokal" or r.split(":", 1)[0] in ("ollama", "lmstudio", "llamacpp", "vllm", "jan")]
    return list(dict.fromkeys(out))


def tts_chain(preferred: str = "") -> list[str]:
    """Alle Wege zu sprechen – die eingestellte Stimme zuerst."""
    from .voice import installed
    out = []
    pref = preferred or settings.get("voice.tts") or "browser"
    if pref != "browser":
        out.append(pref)  # Edge nur, wenn selbst ausgewählt (inoffizieller Dienst, nie automatisch)
    if _keyed("gemini"):
        out.append("gemini")
    if _keyed("openai"):
        out.append("openai")
    if _keyed("elevenlabs"):
        out.append("elevenlabs")
    if _keyed("deepgram"):
        out.append("deepgram")
    out += ["compat:" + r for r in _cache().get("tts", []) if _keyed(r.split(":", 1)[0])]
    if installed().get("piper"):
        out.append("piper")
    if settings.get("models.local_only"):
        out = [e for e in out if e == "piper" or (e.startswith("compat:") and e.split(":")[1] in ("ollama", "lmstudio", "llamacpp", "vllm", "jan"))]
    return list(dict.fromkeys(out))


def _gemini_model() -> str:
    for k in ("vision", "free_main", "free_fast"):
        for r in settings.get(f"models.{k}") or []:
            if r.startswith("gemini:"):
                return r.split(":", 1)[1]
    return "gemini-2.5-flash"


# ------------------------------------------------------------------ Hören
async def transcribe(audio: bytes, filename: str = "sprache.webm") -> str:
    """Sprache → Text. Probiert der Reihe nach alle verfügbaren Wege."""
    errs = []
    now = time.time()
    chain = stt_chain()
    if not chain:
        raise RuntimeError("Keine Spracherkennung verfügbar – trag z. B. einen Groq-, OpenAI- oder Gemini-Key ein oder installiere die lokale Erkennung.")
    empty = []
    for ref in sorted(chain, key=lambda r: COOLDOWN.get(r, 0) > now)[:4]:
        try:
            text = (await _stt_one(ref, audio, filename) or "").strip()
            if not text:  # nichts verstanden → zur Sicherheit noch den nächsten Weg fragen
                empty.append(ref)
                if len(empty) >= 2:
                    return ""  # zwei sagen „nichts“ → da war wohl wirklich nichts
                continue
            for r in empty:  # dieser Weg hat versagt, obwohl gesprochen wurde → einen Tag aussortieren
                COOLDOWN[r] = time.time() + 86400
            LAST["stt"] = ref
            return text
        except Exception as e:
            msg = str(e)
            errs.append(f"{ref}: {msg[:120]}")
            if re.search(r"429|rate|limit|quota|401|403|404", msg, re.I):
                COOLDOWN[ref] = time.time() + (3600 if re.search(r"401|403|404", msg) else 300)
    if empty:
        return ""
    raise RuntimeError("Spracherkennung fehlgeschlagen – " + " · ".join(errs[:4]))


async def _stt_one(ref: str, audio: bytes, filename: str) -> str:
    if ref == "lokal":
        from .voice import _local_stt
        return await asyncio.to_thread(_local_stt, audio, filename)
    p, model = ref.split(":", 1)
    model = model.removeprefix("models/")
    http = providers.http()
    lang = (settings.get("voice.language") or "de")[:2]
    if p == "elevenlabs":
        r = await http.post("https://api.elevenlabs.io/v1/speech-to-text", headers={"xi-api-key": settings.api_keys(p)[0]},
                            files={"file": (filename, audio)}, data={"model_id": model, "language_code": lang}, timeout=120)
        if r.status_code != 200:
            raise RuntimeError(f"{r.status_code} {r.text[:150]}")
        return r.json().get("text", "")
    if p == "deepgram":
        r = await http.post(f"https://api.deepgram.com/v1/listen?model={model}&language={lang}&smart_format=true",
                            headers={"Authorization": f"Token {settings.api_keys(p)[0]}", "Content-Type": "application/octet-stream"},
                            content=audio, timeout=120)
        if r.status_code != 200:
            raise RuntimeError(f"{r.status_code} {r.text[:150]}")
        return r.json()["results"]["channels"][0]["alternatives"][0]["transcript"]
    if p == "gemini":  # Gemini hört direkt zu (Audio im Gespräch)
        from .voice import _pcm16k
        import io
        import wave
        import numpy as np
        pcm = await asyncio.to_thread(_pcm16k, audio, filename)
        buf = io.BytesIO()
        with wave.open(buf, "wb") as w:
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(16000); w.writeframes((np.clip(pcm, -1, 1) * 32767).astype(np.int16).tobytes())
        r = await http.post(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={settings.api_keys('gemini')[0]}",
                            json={"contents": [{"parts": [{"text": "Schreib genau auf, was gesagt wird (wörtlich, ohne Kommentar). Wenn nichts gesagt wird, antworte leer."},
                                                          {"inline_data": {"mime_type": "audio/wav", "data": base64.b64encode(buf.getvalue()).decode()}}]}],
                                  "generationConfig": {"temperature": 0}}, timeout=120)
        if r.status_code != 200:
            raise RuntimeError(f"{r.status_code} {r.text[:150]}")
        parts = r.json()["candidates"][0]["content"].get("parts") or [{}]
        return parts[0].get("text", "")
    conf = providers.provider_conf(p)  # jeder OpenAI-kompatible Anbieter
    base = conf["base_url"].rstrip("/")
    if p == "fireworks":
        base = "https://audio-prod.us-virginia-1.direct.fireworks.ai/v1"
    r = await http.post(base + "/audio/transcriptions", headers={"Authorization": f"Bearer {conf['key']}"} if conf.get("key") else {},
                        files={"file": (filename, audio)}, data={"model": model, "language": lang}, timeout=120)
    if r.status_code != 200:
        raise RuntimeError(f"{r.status_code} {r.text[:150]}")
    try:
        return r.json().get("text", "")
    except Exception:
        return r.text


# ------------------------------------------------------------------ Sprechen
async def speak(text: str, preferred: str = "") -> tuple[bytes, str]:
    """Text → Stimme (Audio-Bytes, MIME). Probiert der Reihe nach alle verfügbaren Stimmen."""
    from . import voice
    errs = []
    now = time.time()
    for eng in sorted(tts_chain(preferred), key=lambda e: COOLDOWN.get("tts:" + e, 0) > now):
        try:
            if eng in ("edge", "gemini", "openai", "piper"):
                data, mime = await voice.tts(text, eng)
            else:
                data, mime = await _tts_extra(eng, voice._clean(text))
            if data:
                LAST["tts"] = eng
                return data, mime
        except Exception as e:
            msg = str(e)
            errs.append(f"{eng}: {msg[:100]}")
            if re.search(r"429|rate|limit|quota|401|403|404", msg, re.I):
                COOLDOWN["tts:" + eng] = time.time() + 600
    raise RuntimeError("Keine Stimme verfügbar – " + " · ".join(errs[:4]))


async def _tts_extra(eng: str, text: str, voice: str = "") -> tuple[bytes, str]:
    from .voice import voice_key
    http = providers.http()
    voice = voice or settings.get(f"voice.{voice_key(eng)}") or ""
    if eng == "elevenlabs":
        vid = voice or "21m00Tcm4TlvDq8ikWAM"
        r = await http.post(f"https://api.elevenlabs.io/v1/text-to-speech/{vid}", headers={"xi-api-key": settings.api_keys("elevenlabs")[0]},
                            json={"text": text, "model_id": "eleven_multilingual_v2"}, timeout=120)
        if r.status_code != 200:
            raise RuntimeError(f"{r.status_code} {r.text[:150]}")
        return r.content, "audio/mpeg"
    if eng == "deepgram":
        model = voice or "aura-2-julius-de"
        r = await http.post(f"https://api.deepgram.com/v1/speak?model={model}", headers={"Authorization": f"Token {settings.api_keys('deepgram')[0]}"},
                            json={"text": text}, timeout=120)
        if r.status_code != 200:
            raise RuntimeError(f"{r.status_code} {r.text[:150]}")
        return r.content, r.headers.get("content-type", "audio/mpeg")
    if eng.startswith("compat:"):  # jeder OpenAI-kompatible Anbieter mit einem TTS-Modell
        _, p, model = eng.split(":", 2)
        conf = providers.provider_conf(p)
        r = await http.post(conf["base_url"].rstrip("/") + "/audio/speech", headers={"Authorization": f"Bearer {conf['key']}"} if conf.get("key") else {},
                            json={"model": model, "input": text, "voice": voice or "alloy", "response_format": "mp3"}, timeout=120)
        if r.status_code != 200:
            raise RuntimeError(f"{r.status_code} {r.text[:150]}")
        return r.content, r.headers.get("content-type", "audio/mpeg")
    raise RuntimeError("unbekannte Stimme")


async def to_ogg_opus(data: bytes) -> bytes:
    """Für Sprachnachrichten (Telegram & Co. wollen OGG/Opus)."""
    from .features import ffmpeg_exe
    p = await asyncio.create_subprocess_exec(ffmpeg_exe(), "-loglevel", "error", "-i", "pipe:0", "-ac", "1", "-c:a", "libopus", "-b:a", "32k",
                                             "-f", "ogg", "pipe:1", stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE)
    out, _ = await p.communicate(data)
    return out


def overview() -> dict:
    labels = {"lokal": "Lokal (faster-whisper)", "edge": "Microsoft Edge", "gemini": "Google Gemini", "openai": "OpenAI",
              "elevenlabs": "ElevenLabs", "deepgram": "Deepgram", "piper": "Piper (lokal)"}
    nice = lambda r: labels.get(r) or (r.replace("compat:", "").replace("models/", "").replace(":", " · "))
    return {"stt": [{"ref": r, "label": nice(r)} for r in stt_chain()], "tts": [{"ref": r, "label": nice(r)} for r in tts_chain()],
            "last": LAST, "searched": _cache().get("ts"),
            "speech_only": {k: {"label": v, "set": bool(settings.api_keys(k))} for k, v in SPEECH_ONLY.items()}}
