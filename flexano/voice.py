"""Sprache: Spracherkennung (Cloud oder lokal), Stimmen (Browser, Gemini, Edge, OpenAI, Piper lokal), Weckwort."""
from __future__ import annotations
from .fehler import swallowed

import asyncio
import io
import os
import re
import sys
import tempfile
import time
from pathlib import Path

from .config import DATA, settings
from . import providers, store

VOICES = {
    "browser": [],  # kommt aus dem Browser selbst
    "gemini": ["Kore", "Puck", "Charon", "Fenrir", "Aoede", "Leda", "Orus", "Zephyr", "Callirrhoe", "Autonoe", "Enceladus", "Iapetus", "Umbriel",
               "Algieba", "Despina", "Erinome", "Algenib", "Rasalgethi", "Laomedeia", "Achernar", "Alnilam", "Schedar", "Gacrux", "Pulcherrima",
               "Achird", "Zubenelgenubi", "Vindemiatrix", "Sadachbia", "Sadaltager", "Sulafat"],
    "edge": ["de-DE-KatjaNeural", "de-DE-ConradNeural", "de-DE-AmalaNeural", "de-DE-KillianNeural", "de-DE-SeraphinaMultilingualNeural",
             "de-DE-FlorianMultilingualNeural", "de-AT-IngridNeural", "de-AT-JonasNeural", "de-CH-LeniNeural", "de-CH-JanNeural"],
    "openai": ["marin", "cedar", "alloy", "ash", "ballad", "coral", "echo", "fable", "nova", "onyx", "sage", "shimmer", "verse"],
    # ElevenLabs: Liste wird live vom Konto geladen; das hier sind bekannte fertige (mehrsprachige) Stimmen als Rückfall
    "elevenlabs": [{"id": "21m00Tcm4TlvDq8ikWAM", "label": "Rachel"}, {"id": "pNInz6obpgDQGcFmaJgB", "label": "Adam"},
                   {"id": "EXAVITQu4vr4xnSDxMaL", "label": "Bella"}, {"id": "ErXwobaYiN019PkySvjV", "label": "Antoni"},
                   {"id": "TxGEqnHWrfWFTfGW9XjX", "label": "Josh"}, {"id": "onwK4e9ZLuTAKqWW03F9", "label": "Daniel"}],
    "deepgram": ["aura-2-julius-de", "aura-2-viktoria-de", "aura-2-elara-de", "aura-2-fabian-de", "aura-2-lara-de", "aura-2-kara-de"],
    "piper": ["de_DE-thorsten-medium", "de_DE-kerstin-low", "de_DE-eva_k-x_low", "de_DE-karlsson-low", "de_DE-thorsten_emotional-medium"],
}
TTS_LABEL = {"edge": "Microsoft Edge (inoffiziell, nur privat)", "gemini": "Google Gemini (sehr natürlich)", "openai": "OpenAI / ChatGPT-Stimmen",
             "elevenlabs": "ElevenLabs (sehr natürlich, viele Stimmen)", "deepgram": "Deepgram Aura", "piper": "Piper (komplett lokal, offline)",
             "browser": "Browser-Stimme (lokal, sofort)"}
OPENAI_HINT = "Stimme beschreiben möglich (z. B. „ruhig und freundlich“) – unter Sprechstil."


def voice_key(engine: str) -> str:
    """Einstellungs-Name für die gewählte Stimme eines Anbieters (ohne Punkte/Doppelpunkte)."""
    return "voice_" + re.sub(r"[^a-zA-Z0-9_]", "_", engine)


_EL_CACHE: dict = {}


async def elevenlabs_voices() -> list:
    """Alle Stimmen aus deinem ElevenLabs-Konto (eigene + fertige)."""
    keys = settings.api_keys("elevenlabs")
    if not keys:
        return VOICES["elevenlabs"]
    if _EL_CACHE.get("ts", 0) > time.time() - 3600:
        return _EL_CACHE["list"]
    try:
        r = await providers.http().get("https://api.elevenlabs.io/v1/voices", headers={"xi-api-key": keys[0]}, timeout=20)
        lst = [{"id": v["voice_id"], "label": v.get("name", v["voice_id"]) + (f" ({v.get('category')})" if v.get("category") == "cloned" else "")}
               for v in r.json().get("voices", [])]
        if lst:
            _EL_CACHE.update(ts=time.time(), list=lst)
            return lst
    except Exception:
        swallowed()
    return VOICES["elevenlabs"]
STT_LABEL = {"cloud": "Cloud (schnell, z. B. Groq Whisper)", "lokal": "Lokal (faster-whisper, offline & privat)"}
PIPER_DIR = DATA / "voices" / "piper"
_WHISPER = {"model": None, "name": ""}


def installed() -> dict:
    def has(m):
        try:
            __import__(m)
            return True
        except Exception:
            return False
    return {"edge": has("edge_tts"), "faster_whisper": has("faster_whisper"), "piper": has("piper"),
            "piper_voices": sorted(p.stem for p in PIPER_DIR.glob("*.onnx")) if PIPER_DIR.exists() else []}


def options() -> dict:
    inst = installed()
    tts = []
    for k, label in TTS_LABEL.items():
        ready = {"browser": True, "gemini": bool(settings.api_keys("gemini")), "edge": inst["edge"], "openai": bool(settings.api_keys("openai")),
                 "elevenlabs": bool(settings.api_keys("elevenlabs")), "deepgram": bool(settings.api_keys("deepgram")),
                 "piper": inst["piper"] and bool(inst["piper_voices"])}[k]
        need = {"gemini": "Gemini-Key", "openai": "OpenAI-Key", "elevenlabs": "ElevenLabs-Key", "deepgram": "Deepgram-Key", "piper": "Installation (unten)"}.get(k, "")
        tts.append({"id": k, "label": label, "ready": ready, "voices": VOICES.get(k, []), "local": k in ("browser", "piper"), "key": voice_key(k),
                    "need": need, "free_text": k in ("elevenlabs",)})
    try:  # automatisch gefundene Stimm-Modelle anderer Anbieter (jeder OpenAI-kompatible Anbieter)
        from . import speech
        for r in speech._cache().get("tts", []):
            p, model = r.split(":", 1)
            prov = (settings.providers().get(p) or {}).get("label", p).split(" (")[0]
            tts.append({"id": "compat:" + r, "label": f"{prov}: {model.split('/')[-1]}", "ready": speech._keyed(p), "voices": ["alloy", "nova", "echo", "onyx"],
                        "key": voice_key("compat:" + r), "need": f"{prov}-Key", "free_text": True})
    except Exception:
        swallowed()
    tts.append({"id": "anthropic", "label": "Anthropic (Claude) – bietet keine Stimme an", "ready": False, "voices": [], "key": "", "info": True,
                "need": "Claude kann denken, aber nicht sprechen – nimm eine andere Stimme dazu"})
    stt = [{"id": "cloud", "label": STT_LABEL["cloud"], "ready": bool(settings.get("models.speech_to_text")), "model": settings.get("models.speech_to_text")},
           {"id": "lokal", "label": STT_LABEL["lokal"], "ready": inst["faster_whisper"], "local": True}]
    return {"tts": tts, "stt": stt, "installed": inst, "settings": settings.get("voice") or {}}


# ------------------------------------------------------------------ Spracherkennung
def _whisper():
    from faster_whisper import WhisperModel
    name = settings.get("voice.local_stt_model") or "base"
    if _WHISPER["model"] is None or _WHISPER["name"] != name:
        _WHISPER["model"] = WhisperModel(name, device="cpu", compute_type="int8", download_root=str(DATA / "voices" / "whisper"))
        _WHISPER["name"] = name
    return _WHISPER["model"]


def _pcm16k(audio: bytes, filename: str):
    """Beliebiges Audio → 16 kHz Mono (über ffmpeg), als Zahlenreihe für Whisper."""
    import subprocess
    import numpy as np
    from .features import ffmpeg_exe
    fd, name = tempfile.mkstemp(suffix=Path(filename).suffix or ".webm")  # unter Windows darf die Datei nicht offen bleiben
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(audio)
        raw = subprocess.run([ffmpeg_exe(), "-loglevel", "error", "-i", name, "-ac", "1", "-ar", "16000", "-f", "s16le", "-"],
                             capture_output=True, timeout=120).stdout
    finally:
        Path(name).unlink(missing_ok=True)
    return np.frombuffer(raw, np.int16).astype(np.float32) / 32768.0


def _local_stt(audio: bytes, filename: str) -> str:
    pcm = _pcm16k(audio, filename)
    if len(pcm) < 1600:
        return ""
    hint = ", ".join(wake_names()[:4])
    segs, _ = _whisper().transcribe(pcm, language=(settings.get("voice.language") or "de")[:2], vad_filter=True, beam_size=1,
                                    initial_prompt=f"{hint}.", hotwords=hint)
    return " ".join(s.text.strip() for s in segs).strip()


async def stt(audio: bytes, filename: str = "sprache.webm", engine: str = "") -> str:
    engine = engine or settings.get("voice.stt") or "cloud"
    if settings.get("models.local_only"):
        engine = "lokal"
    if engine == "lokal":
        if not installed()["faster_whisper"]:
            raise RuntimeError("Lokale Spracherkennung ist nicht installiert (unter „Sprechen“ → Einstellungen installieren).")
        return await asyncio.to_thread(_local_stt, audio, filename)
    from . import speech
    return await speech.transcribe(audio, filename)


# ------------------------------------------------------------------ Stimme
def _clean(text: str) -> str:
    t = re.sub(r"```.*?```", " (Code) ", text, flags=re.S)
    t = re.sub(r"[#*_`>|]+", "", t)
    t = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", t)
    t = re.sub(r"https?://\S+", "", t)
    t = re.sub("[\U0001F000-\U0001FAFF\u2600-\u27BF\u2B00-\u2BFF\uFE0F\u200D\u2190-\u21FF\u2300-\u23FF]", "", t)  # Emojis & Symbole nicht vorlesen
    t = re.sub(r"\s*\|\s*", ", ", t)
    return re.sub(r"\s+", " ", t).strip()[:3000]


async def tts(text: str, engine: str = "", voice: str = "") -> tuple[bytes, str]:
    engine = engine or settings.get("voice.tts") or "browser"
    if engine in ("elevenlabs", "deepgram") or engine.startswith("compat:"):
        from . import speech
        return await speech._tts_extra(engine, _clean(text), voice)
    voice = voice or settings.get(f"voice.{voice_key(engine)}") or settings.get(f"voice.voice_{engine}") or (VOICES.get(engine) or [""])[0]
    if settings.get("models.local_only") and engine not in ("browser", "piper"):
        raise RuntimeError("Nur-lokal ist an – bitte Browser- oder Piper-Stimme wählen.")
    text = _clean(text)
    if not text:
        raise RuntimeError("kein Text")
    if engine == "gemini":
        key = settings.api_keys("gemini")[0]
        style = settings.get("voice.style") or ""
        r = await providers.http().post(f"https://generativelanguage.googleapis.com/v1beta/models/{settings.get('voice.gemini_model') or 'gemini-3.8-flash-tts'}:generateContent?key={key}",
                                        json={"contents": [{"parts": [{"text": (style + ": " if style else "") + text}]}],
                                              "generationConfig": {"responseModalities": ["AUDIO"], "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": voice}}}}},
                                        timeout=120)
        if r.status_code != 200:
            raise RuntimeError(f"Gemini-Stimme: {r.status_code} {r.text[:150]}")
        import base64
        d = r.json()["candidates"][0]["content"]["parts"][0]["inlineData"]
        data, mime = base64.b64decode(d["data"]), d["mimeType"]
        if not data[:4] == b"RIFF":  # rohes PCM → WAV
            import wave
            rate = int((re.search(r"rate=(\d+)", mime) or [0, 24000])[1])
            buf = io.BytesIO()
            with wave.open(buf, "wb") as w:
                w.setnchannels(1); w.setsampwidth(2); w.setframerate(rate); w.writeframes(data)
            data = buf.getvalue()
        return data, "audio/wav"
    if engine == "edge":
        import edge_tts
        rate = settings.get("voice.rate") or "+0%"
        com = edge_tts.Communicate(text, voice, rate=rate)
        out = bytearray()
        async for chunk in com.stream():
            if chunk["type"] == "audio":
                out += chunk["data"]
        return bytes(out), "audio/mpeg"
    if engine == "openai":
        body = {"model": settings.get("voice.openai_model") or "gpt-4o-mini-tts", "voice": voice, "input": text, "response_format": "mp3"}
        if settings.get("voice.style"):
            body["instructions"] = settings.get("voice.style")  # z. B. „ruhig und freundlich sprechen“
        r = await providers.http().post("https://api.openai.com/v1/audio/speech", headers={"Authorization": f"Bearer {settings.api_keys('openai')[0]}"},
                                        json=body, timeout=120)
        if r.status_code != 200:
            raise RuntimeError(f"OpenAI-Stimme: {r.status_code} {r.text[:150]}")
        return r.content, "audio/mpeg"
    if engine == "piper":
        model = PIPER_DIR / f"{voice}.onnx"
        if not model.exists():
            raise RuntimeError(f"Piper-Stimme {voice} ist nicht installiert.")
        def run():
            import wave
            from piper import PiperVoice
            pv = PiperVoice.load(str(model))
            buf = io.BytesIO()
            with wave.open(buf, "wb") as w:
                pv.synthesize_wav(text, w)
            return buf.getvalue()
        return await asyncio.to_thread(run), "audio/wav"
    raise RuntimeError("Browser-Stimme läuft im Browser selbst.")


# ------------------------------------------------------------------ Weckwort
def wake_names() -> list[str]:
    names = settings.get("voice.wake_words") or []
    if isinstance(names, str):
        names = [n.strip() for n in names.split(",")]
    base = (settings.get("general.name") or "Flexano").strip()
    return [n for n in dict.fromkeys([*names, base, "flexano", "flex ano", "flexanno"]) if n]


def _norm(t: str) -> str:
    return re.sub(r"[^a-zäöüß0-9]", " ", t.lower())  # gleiche Länge wie das Original


def find_wake(text: str) -> tuple[bool, str]:
    """Kommt das Weckwort vor (auch ähnlich klingend)? Gibt (ja/nein, Befehl danach) zurück."""
    import difflib
    n = _norm(text)
    for w in sorted(wake_names(), key=len, reverse=True):
        letters = _norm(w).replace(" ", "")
        if not letters:
            continue
        m = re.search(r"\s*".join(map(re.escape, letters)), n)
        if m:
            return True, text[m.end():].strip(" ,.!?:-")
    # unscharf: eines der ersten Wörter klingt wie ein Weckwort („Jörvis“, „Flexplas“ …)
    words = [(mm.group(), mm.end()) for mm in re.finditer(r"[a-zäöüß0-9]+", n)][:5]
    sens = float(settings.get("voice.sensitivity") or 0.5)
    for i in range(len(words)):
        for j in (1, 2):
            if i + j > len(words):
                continue
            cand = "".join(x[0] for x in words[i:i + j])
            for w in wake_names():
                if difflib.SequenceMatcher(None, cand, _norm(w).replace(" ", "")).ratio() >= 0.75 - 0.2 * sens:
                    return True, text[words[i + j - 1][1]:].strip(" ,.!?:-")
    return False, ""


# ------------------------------------------------------------------ Installation auf Wunsch
INSTALL_STATE: dict = {}


async def install(what: str, voice: str = "") -> str:
    INSTALL_STATE[what] = "läuft"
    try:
        if what in ("edge", "faster_whisper", "piper"):
            pkg = {"edge": "edge-tts", "faster_whisper": "faster-whisper", "piper": "piper-tts"}[what]
            p = await asyncio.create_subprocess_exec(sys.executable, "-m", "pip", "install", "-q", pkg, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT)
            out, _ = await p.communicate()
            if p.returncode:
                raise RuntimeError(out.decode()[-300:])
            if what == "faster_whisper":  # Modell einmal laden (Download ~75–150 MB)
                await asyncio.to_thread(_whisper)
        if what == "piper_voice" or (what == "piper" and not installed()["piper_voices"]):
            v = voice or "de_DE-thorsten-medium"
            lang, name, q = v.split("-")[0], v.split("-")[1], v.split("-")[2]
            base = f"https://huggingface.co/rhasspy/piper-voices/resolve/main/{lang.split('_')[0]}/{lang}/{name}/{q}/{v}"
            PIPER_DIR.mkdir(parents=True, exist_ok=True)
            for ext in (".onnx", ".onnx.json"):
                r = await providers.http().get(base + ext, timeout=600, follow_redirects=True)
                if r.status_code != 200:
                    raise RuntimeError(f"Download {v}{ext}: {r.status_code}")
                (PIPER_DIR / f"{v}{ext}").write_bytes(r.content)
        INSTALL_STATE[what] = "fertig"
        return "Fertig installiert."
    except Exception as e:
        INSTALL_STATE[what] = "fehler"
        store.log(f"Installation {what}: {e}", "error")
        return f"Fehler: {str(e)[:200]}"


# ------------------------------------------------------------------ War ich gemeint? (beim Dazwischenreden)
STOP_RE = re.compile(r"^\s*(stopp|stop|halt|abbrechen|aufhören|hör auf|sei still|ruhe|lass es|vergiss es)\b", re.I)


async def addressed(text: str, said: str = "", question: str = "", working: bool = False) -> dict:
    """Prüft, ob ein dazwischen gesagter Satz an Flexano gerichtet ist – oder an jemand anderen im Raum."""
    import difflib
    text = (text or "").strip()
    if not text:
        return {"to_me": False, "how": "leer", "reason": "nichts verstanden"}
    wake, cmd = find_wake(text)
    if wake:
        return {"to_me": True, "how": "weckwort", "reason": "Weckwort gehört", "command": cmd or text}
    if STOP_RE.search(text):
        return {"to_me": True, "how": "stopp", "reason": "Stopp-Wort", "command": text}
    if said and difflib.SequenceMatcher(None, _norm(text), _norm(said)).find_longest_match().size >= max(12, len(_norm(text)) * 0.6):
        return {"to_me": False, "how": "echo", "reason": "war nur meine eigene Stimme (Echo)"}
    from . import agent
    name = settings.get("general.name") or "Flexano"
    R = agent.roles(0)
    sys = (f"Du bist der Zuhör-Filter des Sprachassistenten „{name}“. Das Mikrofon hört alles im Raum. Entscheide, ob der neue Satz "
           f"AN DEN ASSISTENTEN gerichtet ist (Ergänzung, Korrektur, Rückfrage oder neuer Auftrag) oder ob die Person mit jemand anderem redet, "
           f"telefoniert, mit sich selbst murmelt oder ob es Hintergrund ist (Fernseher, Radio). Im Zweifel, wenn der Satz gut zum Thema passt "
           f"oder wie ein Befehl an den Assistenten klingt: an_mich=true. Persönliche Anrede an andere Menschen (Namen, „Schatz“, „Mama“), "
           f"Smalltalk ohne Bezug, oder Sätze über den Assistenten in der dritten Person: an_mich=false.")
    usr = (f"Letzte Frage an den Assistenten: {question[:400] or '(keine)'}\n"
           f"Was der Assistent gerade {'bearbeitet' if working else 'sagt'}: {said[:400] or '(arbeitet noch)'}\n"
           f"Neuer Satz vom Mikrofon: {text[:400]}\n\n"
           'Antworte als JSON: {"an_mich": true oder false, "grund": "kurz auf Deutsch"}')
    j = await agent.ask_json(R["fast"], sys, usr, _noemit, "zuhören", {"an_mich": True, "grund": "nicht sicher – lieber reagieren"})
    return {"to_me": bool(j.get("an_mich", True)), "how": "ki", "reason": str(j.get("grund") or "")[:160], "command": text}


async def _noemit(ev):
    pass
