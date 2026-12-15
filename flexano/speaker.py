"""Stimmerkennung: Flexano reagiert (wenn eingeschaltet) nur auf deine Stimme.

Du sprichst beim Einrichten ein paar Sätze. Daraus entsteht ein „Stimm-Fingerabdruck“ (256 Zahlen).
Später wird jeder gehörte Satz damit verglichen – passt er nicht, wird er ignoriert (andere Leute, Fernseher).
Alles läuft lokal auf dem PC (Modell: WeSpeaker ResNet34, CC-BY-4.0, ca. 26 MB). Es werden keine Aufnahmen gespeichert,
nur der Fingerabdruck.
"""
from __future__ import annotations

import asyncio
import json
import time

from .config import DATA, settings
from . import store

DIR = DATA / "voice_id"
MODEL = DIR / "speaker.onnx"
PROFILE = DIR / "profil.json"
MODEL_URL = "https://huggingface.co/Wespeaker/wespeaker-voxceleb-resnet34-LM/resolve/main/voxceleb_resnet34_LM.onnx"
STATE = {"install": ""}
_SESSION = None


def ready() -> bool:
    return MODEL.exists() and MODEL.stat().st_size > 1_000_000


def profile() -> dict | None:
    try:
        return json.loads(PROFILE.read_text())
    except Exception:
        return None


def status() -> dict:
    p = profile()
    return {"model": ready(), "installing": STATE["install"], "enrolled": bool(p), "samples": len((p or {}).get("samples", [])),
            "since": (p or {}).get("created"), "on": bool(settings.get("voice.speaker_lock")),
            "threshold": float(settings.get("voice.speaker_threshold") or 0.45)}


async def install() -> str:
    if ready():
        return "ok"
    STATE["install"] = "läuft"
    try:
        import httpx
        DIR.mkdir(parents=True, exist_ok=True)
        tmp = MODEL.with_suffix(".part")
        async with httpx.AsyncClient(follow_redirects=True, timeout=300) as c:
            async with c.stream("GET", MODEL_URL) as r:
                r.raise_for_status()
                with open(tmp, "wb") as f:
                    async for chunk in r.aiter_bytes(1 << 16):
                        f.write(chunk)
        tmp.rename(MODEL)
        STATE["install"] = ""
        return "ok"
    except Exception as e:
        STATE["install"] = f"Fehler: {e}"[:200]
        return STATE["install"]


# ------------------------------------------------------------------ Merkmale (Kaldi-artige Filterbank, 80 Bänder)
def _fbank(pcm):
    import numpy as np
    x = pcm.astype(np.float32) * 32768.0
    win, hop, nfft, nmel, sr = 400, 160, 512, 80, 16000
    if len(x) < win:
        return None
    n = 1 + (len(x) - win) // hop
    idx = np.arange(win)[None, :] + hop * np.arange(n)[:, None]
    fr = x[idx]
    fr = fr - fr.mean(axis=1, keepdims=True)
    fr = np.concatenate([fr[:, :1] - 0.97 * fr[:, :1], fr[:, 1:] - 0.97 * fr[:, :-1]], axis=1)
    fr = fr * (np.power(0.5 - 0.5 * np.cos(2 * np.pi * np.arange(win) / (win - 1)), 0.85))[None, :]
    spec = np.abs(np.fft.rfft(fr, nfft)) ** 2
    mel = lambda f: 1127.0 * np.log(1 + f / 700.0)
    lo, hi = mel(20.0), mel(sr / 2)
    pts = np.linspace(lo, hi, nmel + 2)
    bins = mel(np.arange(nfft // 2 + 1) * sr / nfft)
    fb = np.zeros((nmel, nfft // 2 + 1), np.float32)
    for m in range(nmel):
        l, c, r = pts[m], pts[m + 1], pts[m + 2]
        up = (bins - l) / (c - l)
        down = (r - bins) / (r - c)
        fb[m] = np.maximum(0, np.minimum(up, down))
    feats = np.log(np.maximum(spec @ fb.T, 1.1920929e-07))
    # nur Stellen mit Sprache (leise Pausen raus), dann Mittelwert abziehen
    energy = np.log(np.maximum((fr ** 2).sum(axis=1), 1e-10))
    keep = energy > (energy.max() - 9.0)
    if keep.sum() > 50:
        feats = feats[keep]
    return (feats - feats.mean(axis=0, keepdims=True)).astype(np.float32)


def _embed(pcm):
    import numpy as np
    global _SESSION
    if _SESSION is None:
        import onnxruntime as ort
        o = ort.SessionOptions()
        o.intra_op_num_threads = 2
        _SESSION = ort.InferenceSession(str(MODEL), o, providers=["CPUExecutionProvider"])
    f = _fbank(pcm)
    if f is None or len(f) < 60:  # unter ~0,6 s Sprache: zu kurz
        return None
    e = _SESSION.run(None, {"feats": f[None]})[0][0]
    return e / (np.linalg.norm(e) + 1e-9)


def _pcm(audio: bytes, filename: str):
    from .voice import _pcm16k
    return _pcm16k(audio, filename)


async def embed_audio(audio: bytes, filename: str):
    return await asyncio.to_thread(lambda: _embed(_pcm(audio, filename)))


async def enroll(samples: list[tuple[bytes, str]]) -> dict:
    """Aus mehreren Sprachproben den Stimm-Fingerabdruck bauen."""
    import numpy as np
    if not ready():
        raise RuntimeError("Das Stimm-Modell ist noch nicht installiert.")
    embs = []
    for audio, name in samples:
        e = await embed_audio(audio, name)
        if e is not None:
            embs.append(e)
    if len(embs) < 2:
        raise RuntimeError("Zu wenig deutliche Sprache – bitte jede Probe ein paar Sekunden lang sprechen.")
    mean = np.mean(embs, axis=0)
    mean = mean / np.linalg.norm(mean)
    # wie ähnlich sind die Proben untereinander? (zeigt, wie zuverlässig das Profil ist)
    sims = [float(np.dot(e, mean)) for e in embs]
    DIR.mkdir(parents=True, exist_ok=True)
    PROFILE.write_text(json.dumps({"mean": mean.tolist(), "samples": [e.tolist() for e in embs], "created": time.time()}))
    store.log(f"Stimmprofil eingerichtet ({len(embs)} Proben, Übereinstimmung {min(sims):.2f}–{max(sims):.2f})")
    return {"ok": True, "samples": len(embs), "quality": round(min(sims), 2)}


async def score(audio: bytes, filename: str) -> float | None:
    """Wie sehr klingt das nach dir? 1 = sicher du, um 0 = jemand anderes. None = zu kurz zum Prüfen."""
    import numpy as np
    p = profile()
    if not p or not ready():
        return None
    e = await embed_audio(audio, filename)
    if e is None:
        return None
    best = max([float(np.dot(e, np.array(p["mean"])))] + [float(np.dot(e, np.array(x))) for x in p.get("samples", [])])
    return round(best, 3)


async def check(audio: bytes, filename: str) -> dict:
    """Für /api/voice/hear: Ist das der eingerichtete Nutzer? (Nur wenn Stimmerkennung an ist.)"""
    if not settings.get("voice.speaker_lock") or not profile() or not ready():
        return {"checked": False, "ok": True}
    s = await score(audio, filename)
    thr = float(settings.get("voice.speaker_threshold") or 0.45)
    if s is None:  # sehr kurz („Stopp“, „ja“) → durchlassen
        return {"checked": False, "ok": True, "score": None}
    return {"checked": True, "ok": s >= thr, "score": s, "threshold": thr}


def forget():
    try:
        PROFILE.unlink()
    except FileNotFoundError:
        pass
