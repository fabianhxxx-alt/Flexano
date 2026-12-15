"""Bilder, Musik und Videos erstellen – mit mehreren Anbietern und automatischer Auswahl.

Reihenfolge je Medienart einstellbar (media.image / media.music / media.video). „auto“ probiert
der Reihe nach, was mit den vorhandenen Keys geht, und fällt am Ende auf lokale Wege zurück:
- Musik lokal: die KI komponiert eine Melodie (Noten als JSON), Flexano macht daraus eine Audiodatei.
- Video lokal: Bilder + Musik werden mit ffmpeg zu einem Video mit sanften Kamerafahrten.
"""
from __future__ import annotations
from .fehler import swallowed

import array
import asyncio
import base64
import math
import random
import time
import urllib.parse
from pathlib import Path

from .config import settings
from . import providers

KIND_DIR = {"image": "bilder", "music": "musik", "video": "videos"}
ORDER = {
    "image": ["pollinations", "pollinations_key", "nvidia", "gemini", "openai", "text_ki"],
    "music": ["pollinations_key", "gemini", "lokal"],
    "video": ["pollinations_key", "lokal", "text_ki"],
}
LABEL = {"pollinations": "Pollinations", "pollinations_key": "Pollinations mit Key", "nvidia": "NVIDIA FLUX", "gemini": "Google Gemini / Lyria",
         "openai": "OpenAI", "lokal": "Lokal (auf deinem PC)", "text_ki": "Text-KI (jedes Modell)"}
LABEL_KIND = {("music", "lokal"): "Text-KI komponiert (jedes Modell, lokal)", ("video", "lokal"): "Diashow aus KI-Bildern + Musik",
              ("image", "text_ki"): "Text-KI zeichnet (SVG, jedes Modell)", ("video", "text_ki"): "Text-KI animiert (jedes Modell)"}


def media_dir(kind: str) -> Path:
    d = Path(settings.get("tools.workdir")) / "medien" / KIND_DIR[kind]
    d.mkdir(parents=True, exist_ok=True)
    return d


def _name(kind: str, prompt: str, ext: str) -> Path:
    slug = "".join(c if c.isalnum() else "-" for c in prompt.lower())[:40].strip("-") or kind
    return media_dir(kind) / f"{time.strftime('%Y%m%d-%H%M%S')}_{slug}.{ext}"


def _key(p: str) -> str:
    ks = settings.api_keys(p)
    return ks[0] if ks else ""


def available(kind: str) -> list[dict]:
    out = []
    for p in ORDER[kind]:
        ok = {"pollinations": True, "pollinations_key": bool(_key("pollinations")), "nvidia": bool(_key("nvidia")), "gemini": bool(_key("gemini")),
              "openai": bool(_key("openai")), "lokal": True, "text_ki": True}[p]
        note = {"gemini": "braucht bei Google ein Konto mit Abrechnung", "pollinations_key": "Key auf enter.pollinations.ai",
                "lokal": "einfach, aber immer verfügbar", "openai": "kostet Geld"}.get(p, "")
        out.append({"id": p, "label": LABEL_KIND.get((kind, p), LABEL[p]), "ready": ok, "note": note})
    return out


def _order(kind: str, provider: str = "") -> list[str]:
    if provider and provider != "auto":
        return [provider]
    pref = settings.get(f"media.{kind}") or "auto"
    base = [x["id"] for x in available(kind) if x["ready"]]
    if pref != "auto" and pref in base:
        base.remove(pref)
        base.insert(0, pref)
    return base


# ------------------------------------------------------------------ Bilder
async def _img_pollinations(prompt, w, h, key=""):
    if key:
        url = f"https://gen.pollinations.ai/image/{urllib.parse.quote(prompt)}?width={w}&height={h}&nologo=true&seed={random.randint(1, 10**6)}"
        r = await providers.http().get(url, headers={"Authorization": f"Bearer {key}"}, timeout=180)
    else:
        url = f"https://image.pollinations.ai/prompt/{urllib.parse.quote(prompt)}?width={w}&height={h}&nologo=true&seed={random.randint(1, 10**6)}"
        r = await providers.http().get(url, timeout=180)
    if r.status_code != 200 or not r.headers.get("content-type", "").startswith("image"):
        raise RuntimeError(f"{r.status_code}: {r.text[:150]}")
    return r.content, "jpg"


async def _img_nvidia(prompt, w, h):
    r = await providers.http().post("https://ai.api.nvidia.com/v1/genai/black-forest-labs/flux.1-schnell",
                                    headers={"Authorization": f"Bearer {_key('nvidia')}", "Accept": "application/json"},
                                    json={"prompt": prompt, "steps": 4, "seed": random.randint(1, 10**6), "width": min(w, 1344), "height": min(h, 1344)}, timeout=150)
    if r.status_code != 200:
        raise RuntimeError(f"{r.status_code}: {r.text[:150]}")
    art = (r.json().get("artifacts") or [{}])[0]
    return base64.b64decode(art["base64"]), "jpg"


async def _gemini(model: str, prompt: str, modal: list, extra: dict | None = None):
    r = await providers.http().post(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={_key('gemini')}",
                                    json={"contents": [{"parts": [{"text": prompt}]}], "generationConfig": {"responseModalities": modal, **(extra or {})}}, timeout=200)
    if r.status_code != 200:
        msg = r.json().get("error", {}).get("message", r.text)[:160] if r.headers.get("content-type", "").startswith("application/json") else r.text[:160]
        raise RuntimeError(f"{r.status_code}: {msg}")
    for p in r.json()["candidates"][0]["content"]["parts"]:
        if "inlineData" in p:
            d = p["inlineData"]
            return base64.b64decode(d["data"]), d["mimeType"]
    raise RuntimeError("keine Datei in der Antwort")


async def _img_openai(prompt, w, h):
    r = await providers.http().post("https://api.openai.com/v1/images/generations", headers={"Authorization": f"Bearer {_key('openai')}"},
                                    json={"model": settings.get("media.openai_image_model") or "gpt-image-1", "prompt": prompt, "size": "1024x1024"}, timeout=200)
    if r.status_code != 200:
        raise RuntimeError(f"{r.status_code}: {r.text[:150]}")
    return base64.b64decode(r.json()["data"][0]["b64_json"]), "png"


async def image(prompt: str, width: int = 1024, height: int = 1024, provider: str = "") -> dict:
    errs = []
    for p in _order("image", provider):
        try:
            if p == "pollinations":
                data, ext = await _img_pollinations(prompt, width, height)
            elif p == "pollinations_key":
                data, ext = await _img_pollinations(prompt, width, height, _key("pollinations"))
            elif p == "nvidia":
                data, ext = await _img_nvidia(prompt, width, height)
            elif p == "gemini":
                data, mime = await _gemini(settings.get("media.gemini_image_model") or "gemini-3.1-flash-image", prompt, ["IMAGE", "TEXT"])
                ext = "png" if "png" in mime else "jpg"
            elif p == "openai":
                data, ext = await _img_openai(prompt, width, height)
            elif p == "text_ki":
                from .studio import svg_image
                f = await svg_image(prompt, width, height)
                return {"path": str(f), "provider": LABEL_KIND[("image", "text_ki")]}
            else:
                continue
            f = _name("image", prompt, ext)
            f.write_bytes(data)
            return {"path": str(f), "provider": LABEL.get(p, p)}
        except Exception as e:
            errs.append(f"{LABEL.get(p, p)}: {str(e)[:120]}")
    raise RuntimeError("Kein Bild-Anbieter hat geklappt – " + " | ".join(errs))


# ------------------------------------------------------------------ Musik
NOTE = {"C": -9, "C#": -8, "Db": -8, "D": -7, "D#": -6, "Eb": -6, "E": -5, "F": -4, "F#": -3, "Gb": -3, "G": -2, "G#": -1, "Ab": -1, "A": 0, "A#": 1, "Bb": 1, "B": 2, "H": 2}


def _freq(n: str) -> float:
    n = n.strip()
    if not n or n.upper() in ("R", "P", "-"):
        return 0.0
    name, octv = (n[:2], n[2:]) if len(n) > 2 and n[1] in "#b" else (n[:1], n[1:])
    try:
        return 440.0 * 2 ** ((NOTE[name.upper() if len(name) == 1 else name[0].upper() + name[1]] + (int(octv or 4) - 4) * 12) / 12)
    except Exception:
        return 0.0


def synth(song: dict, path: Path, rate: int = 22050):
    """Kleiner Synthesizer: Melodie + Bass + Akkorde, Klavier-ähnliche Hüllkurve, in reinem Python."""
    bpm = max(50, min(200, float(song.get("bpm") or 100)))
    beat = 60.0 / bpm
    tracks = []
    for key, vol, wave in (("melody", 0.32, "piano"), ("bass", 0.22, "soft"), ("chords", 0.12, "pad")):
        notes = song.get(key) or []
        t, ev = 0.0, []
        for item in notes:
            if isinstance(item, dict):
                n, d = item.get("n") or item.get("note") or "R", float(item.get("d") or item.get("beats") or 1)
            elif isinstance(item, (list, tuple)) and item:
                n, d = item[0], float(item[1] if len(item) > 1 else 1)
            else:
                n, d = str(item), 1.0
            ev.append((t, d * beat, [_freq(x) for x in str(n).replace(",", " ").split()]))
            t += d * beat
        tracks.append((ev, vol, wave, t))
    # Schlagzeug: k = Kick, s = Snare, h = Hi-Hat, o = offene Hi-Hat (mehrere gleichzeitig mit Leerzeichen)
    hits, t = [], 0.0
    for item in song.get("drums") or []:
        if isinstance(item, dict):
            n, d = str(item.get("n") or "R"), float(item.get("d") or 1)
        elif isinstance(item, (list, tuple)) and item:
            n, d = str(item[0]), float(item[1] if len(item) > 1 else 1)
        else:
            n, d = str(item), 1.0
        hits += [(t, x) for x in n.lower().split() if x in ("k", "s", "h", "o")]
        t += d * beat
    total = min(90.0, max([x[3] for x in tracks] + [t, 2.0]) + 0.8)
    buf = array.array("f", [0.0]) * int(total * rate)
    import random as _r
    rnd = _r.Random(7)
    for start, x in hits:
        s0 = int(start * rate)
        n = int({"k": 0.35, "s": 0.22, "h": 0.06, "o": 0.25}[x] * rate)
        ph = 0.0
        for i in range(n):
            j = s0 + i
            if j >= len(buf):
                break
            tt = i / rate
            if x == "k":  # Bassdrum: abfallender Sinus
                f = 50 + 90 * math.exp(-tt * 30)
                ph += 2 * math.pi * f / rate
                v = 0.55 * math.sin(ph) * math.exp(-tt * 9)
            elif x == "s":  # Snare: Rauschen + Körper
                v = 0.22 * (rnd.uniform(-1, 1) * math.exp(-tt * 22) + 0.6 * math.sin(2 * math.pi * 185 * tt) * math.exp(-tt * 30))
            else:  # Hi-Hat: kurzes, helles Rauschen
                v = 0.07 * rnd.uniform(-1, 1) * math.exp(-tt * (60 if x == "h" else 9))
            buf[j] += v
    for ev, vol, wave, _ in tracks:
        for start, dur, freqs in ev:
            for f in freqs:
                if not f:
                    continue
                s0, n = int(start * rate), int(min(dur + 0.25, total - start) * rate)
                w = 2 * math.pi * f / rate
                for i in range(max(0, n)):
                    tt = i / rate
                    env = (min(1.0, tt / 0.01) * math.exp(-tt * (3.0 if wave == "piano" else 1.2))) if wave != "pad" else min(1.0, tt / 0.15) * max(0.0, 1 - tt / (dur + 0.25))
                    x = math.sin(w * i) + (0.35 * math.sin(2 * w * i) + 0.15 * math.sin(3 * w * i) if wave == "piano" else 0.1 * math.sin(2 * w * i))
                    j = s0 + i
                    if j < len(buf):
                        buf[j] += vol * env * x / max(1, len(freqs) ** 0.5)
    peak = max(1e-6, max(abs(x) for x in buf))
    pcm = array.array("h", (int(max(-1, min(1, x / peak * 0.9)) * 32767) for x in buf))
    import wave as _w
    with _w.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(rate)
        wf.writeframes(pcm.tobytes())


def fill_song(song: dict, seconds: int) -> dict:
    """KI-Kompositionen sind oft kürzer als gewünscht → Stück wiederholen (wie Strophe/Refrain), bis die Länge passt."""
    bpm = max(50, min(200, float(song.get("bpm") or 100)))
    want = min(90, max(4, int(seconds))) * bpm / 60  # Schläge

    def beats(xs):
        tot = 0.0
        for it in xs:
            d = it.get("d") or it.get("beats") or 1 if isinstance(it, dict) else (it[1] if isinstance(it, (list, tuple)) and len(it) > 1 else 1)
            try:
                tot += float(d)
            except (TypeError, ValueError):
                tot += 1
        return tot
    out = dict(song)
    for k in ("melody", "bass", "chords", "drums"):
        xs = list(song.get(k) or [])
        b = beats(xs)
        if not xs or b <= 0:
            continue
        res, tot = [], 0.0
        while tot < want and len(res) < 4000:
            res += xs
            tot += b
        out[k] = res
    return out


async def _compose(prompt: str, seconds: int) -> dict:
    from .agent import ask_json
    from .studio import creator_models
    return await ask_json(creator_models(), "Du bist Komponist. Schreibe ein kurzes Musikstück als JSON für einen einfachen Synthesizer. "
                          "Noten wie C4, D#4, Bb3, R = Pause; Akkord = mehrere Noten mit Leerzeichen ('C3 E3 G3'). d = Dauer in Schlägen. "
                          "Melodie eingängig, passende Basslinie und Akkorde, Tonart und Tempo passend zur Stimmung. Schlagzeug (drums) passend zum Stil – "
                          "k = Bassdrum, s = Snare, h = Hi-Hat, o = offene Hi-Hat, gleichzeitig mit Leerzeichen ('k h'), R = Pause; bei ruhiger "
                          "Musik wenig oder keins. Zeige Struktur (Intro, Strophe, Refrain) durch Wiederholung und Variation. "
                          f"Länge etwa {seconds} Sekunden.\n"
                          'Format: {"title": "…", "bpm": 100, "melody": [{"n": "E4", "d": 1}, …], "bass": [{"n": "C2", "d": 2}, …], "chords": [{"n": "C3 E3 G3", "d": 4}, …], '
                          '"drums": [{"n": "k h", "d": 0.5}, {"n": "h", "d": 0.5}, {"n": "s h", "d": 0.5}, …]}',
                          prompt, lambda ev: asyncio.sleep(0), "komponieren", {})


async def _to_mp3(wav: Path, seconds: float = 0) -> Path:
    from .features import ffmpeg_exe, _run
    exe = ffmpeg_exe()
    if not exe:
        return wav
    mp3 = wav.with_suffix(".mp3")
    cut = ["-t", f"{seconds:.2f}", "-af", f"afade=t=out:st={max(0.0, seconds - 1.5):.2f}:d=1.5"] if seconds else []  # genau so lang wie gewünscht
    await _run(exe, "-y", "-loglevel", "error", "-i", str(wav), *cut, "-b:a", "160k", str(mp3), timeout=120)
    if mp3.exists():
        wav.unlink(missing_ok=True)
        return mp3
    return wav


async def music(prompt: str, seconds: int = 30, provider: str = "") -> dict:
    errs = []
    for p in _order("music", provider):
        try:
            if p == "pollinations_key":
                model = settings.get("media.pollinations_music_model") or "elevenlabs/music-v2"
                r = await providers.http().get(f"https://gen.pollinations.ai/audio/{urllib.parse.quote(prompt)}?model={urllib.parse.quote(model)}&duration={seconds}",
                                               headers={"Authorization": f"Bearer {_key('pollinations')}"}, timeout=300)
                if r.status_code != 200 or not r.headers.get("content-type", "").startswith("audio"):
                    raise RuntimeError(f"{r.status_code}: {r.text[:150]}")
                f = _name("music", prompt, "mp3")
                f.write_bytes(r.content)
                return {"path": str(f), "provider": LABEL[p]}
            if p == "gemini":
                data, mime = await _gemini(settings.get("media.gemini_music_model") or "lyria-3-clip-preview", prompt, ["AUDIO"])
                f = _name("music", prompt, "mp3" if "mpeg" in mime else "wav")
                f.write_bytes(data)
                return {"path": str(f), "provider": LABEL[p]}
            if p == "lokal":
                song = await _compose(prompt, seconds)
                if not song.get("melody"):
                    raise RuntimeError("Komposition fehlgeschlagen")
                song = fill_song(song, seconds)
                f = _name("music", song.get("title") or prompt, "wav")
                await asyncio.to_thread(synth, song, f)
                f = await _to_mp3(f, min(90, max(4, int(seconds))))
                return {"path": str(f), "provider": LABEL[p], "title": song.get("title", "")}
        except Exception as e:
            errs.append(f"{LABEL.get(p, p)}: {str(e)[:120]}")
    raise RuntimeError("Keine Musik-Erzeugung hat geklappt – " + " | ".join(errs))


# ------------------------------------------------------------------ Videos
async def _slideshow(prompt: str, seconds: int) -> Path:
    from .features import ffmpeg_exe, _run
    from .agent import ask_json, roles
    exe = ffmpeg_exe()
    if not exe:
        raise RuntimeError("ffmpeg fehlt")
    R = roles(int(settings.get("regler.level", 0)))
    plan = await ask_json(R["worker"], "Plane ein kurzes Video aus 3–5 Standbildern. Für jede Szene eine detaillierte englische Bildbeschreibung "
                          "(gleicher Stil in allen Szenen) und eine kurze deutsche Bildunterschrift. Dazu eine Musik-Stimmung.\n"
                          'Format: {"scenes": [{"image": "…", "caption": "…"}], "music": "…"}', prompt, lambda ev: asyncio.sleep(0), "video planen",
                          {"scenes": [{"image": prompt, "caption": ""}], "music": "calm ambient"})
    scenes = (plan.get("scenes") or [])[:5] or [{"image": prompt, "caption": ""}]
    imgs = []
    for sc in scenes:
        try:
            imgs.append((await image(str(sc.get("image") or prompt), 1280, 720))["path"])
        except Exception:
            swallowed()
    if not imgs:
        raise RuntimeError("keine Bilder für das Video")
    per = max(2.5, seconds / len(imgs))
    out = _name("video", prompt, "mp4")
    tmp = out.with_suffix(".tmp.mp4")
    inputs, filt = [], []
    for i, im in enumerate(imgs):
        inputs += ["-loop", "1", "-t", f"{per:.2f}", "-i", im]
        filt.append(f"[{i}:v]scale=1120:630:force_original_aspect_ratio=increase,crop=1120:630,"
                    f"zoompan=z='min(zoom+0.0012,1.12)':d={int(per * 20)}:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s=960x540:fps=20,setsar=1[v{i}]")
    filt.append("".join(f"[v{i}]" for i in range(len(imgs))) + f"concat=n={len(imgs)}:v=1:a=0,format=yuv420p[v]")
    code, log = await _run(exe, "-y", "-loglevel", "error", *inputs, "-filter_complex", ";".join(filt), "-map", "[v]", "-c:v", "libx264", "-preset", "veryfast", "-crf", "26", str(tmp), timeout=900)
    if not tmp.exists():
        raise RuntimeError("ffmpeg: " + log.decode(errors="replace")[-200:])
    try:  # Musik drunterlegen
        mus = await music(str(plan.get("music") or "calm background music"), int(per * len(imgs)), "lokal")
        await _run(exe, "-y", "-loglevel", "error", "-i", str(tmp), "-i", mus["path"], "-c:v", "copy", "-c:a", "aac", "-shortest", str(out), timeout=300)
    except Exception:
        swallowed()
    if out.exists():
        tmp.unlink(missing_ok=True)
    else:
        tmp.replace(out)
    return out


async def video(prompt: str, seconds: int = 8, provider: str = "") -> dict:
    errs = []
    for p in _order("video", provider):
        try:
            if p == "pollinations_key":
                model = settings.get("media.pollinations_video_model") or "alibaba/wan-2.2-fast"
                h = {"Authorization": f"Bearer {_key('pollinations')}", "Prefer": "respond-async"}
                url = f"https://gen.pollinations.ai/video/{urllib.parse.quote(prompt)}?model={urllib.parse.quote(model)}&duration={min(seconds, 10)}"
                r = await providers.http().get(url, headers=h, timeout=120)
                if r.status_code == 202:
                    jid = r.json().get("id")
                    for _ in range(120):
                        await asyncio.sleep(5)
                        j = await providers.http().get(f"https://gen.pollinations.ai/v1/jobs/{jid}", headers=h, timeout=30)
                        st = j.json().get("status")
                        if st == "succeeded":
                            r = await providers.http().get(f"https://gen.pollinations.ai/v1/jobs/{jid}/result", headers=h, timeout=300)
                            break
                        if st == "failed":
                            raise RuntimeError("Anbieter meldet Fehler")
                if r.status_code != 200 or not r.headers.get("content-type", "").startswith("video"):
                    raise RuntimeError(f"{r.status_code}: {r.text[:150]}")
                f = _name("video", prompt, "mp4")
                f.write_bytes(r.content)
                return {"path": str(f), "provider": LABEL[p]}
            if p == "lokal":
                f = await _slideshow(prompt, seconds)
                return {"path": str(f), "provider": LABEL[p]}
            if p == "text_ki":
                from .studio import anim_video
                f = await anim_video(prompt, seconds)
                return {"path": str(f), "provider": LABEL_KIND[("video", "text_ki")]}
        except Exception as e:
            errs.append(f"{LABEL.get(p, p)}: {str(e)[:120]}")
    raise RuntimeError("Keine Video-Erzeugung hat geklappt – " + " | ".join(errs))


# ------------------------------------------------------------------ Galerie
def gallery(kind: str = "") -> list[dict]:
    work = Path(settings.get("tools.workdir"))
    ext = {"image": (".jpg", ".jpeg", ".png", ".webp", ".gif"), "music": (".mp3", ".wav", ".ogg", ".m4a", ".flac"), "video": (".mp4", ".webm", ".mov")}
    out = []
    for k in ([kind] if kind else list(KIND_DIR)):
        dirs = [media_dir(k)] + ([work / "bilder"] if k == "image" else [])
        for d in dirs:
            if not d.is_dir():
                continue
            for f in d.iterdir():
                if f.is_file() and f.suffix.lower() in ext[k] and ".tmp." not in f.name:
                    out.append({"kind": k, "path": str(f), "name": f.name, "size": f.stat().st_size, "ts": f.stat().st_mtime})
    return sorted(out, key=lambda x: -x["ts"])
