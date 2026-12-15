"""Kreativ-Studio: Wer erstellt (Text-KI oder Spezial-KI), Bilder/Videos mit JEDER Text-KI, Bearbeiten von Bildern, Musik und Videos.

• Text-KI zeichnet Bilder (SVG → PNG) und programmiert Animationen (→ MP4) – geht mit Nemotron, Claude, Llama … genauso.
• Spezial-KIs (Pollinations, Gemini/Lyria, NVIDIA, OpenAI, Meshy) bleiben wählbar – als Standard oder nur für einen Auftrag.
• media_edit: schneiden, kürzen, Tempo, Lautstärke, Ein-/Ausblenden, Musik drunter, zusammenfügen, Text, Logo, Filter,
  drehen, zuschneiden, GIF, Standbild, Collage … (alles mit ffmpeg, das bei Flexano dabei ist) + KI-Bildbearbeitung.
"""
from __future__ import annotations
from .fehler import swallowed

import asyncio
import base64
import contextvars
import functools
import json
import math
import re
import shutil
import tempfile
import threading
import time
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import store
from .config import settings
from .tools import S, tool

IMG = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif", ".tif", ".tiff"}
AUD = {".mp3", ".wav", ".ogg", ".m4a", ".flac", ".aac", ".opus", ".wma"}
VID = {".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v", ".wmv"}
CREATOR: contextvars.ContextVar[str] = contextvars.ContextVar("creator", default="")  # einmalig gewähltes Text-Modell
FORCE: contextvars.ContextVar[dict] = contextvars.ContextVar("force", default={})  # [provider=…] [mode=…] [model=…] aus der Nachricht


def directives(text: str) -> dict:
    """„Erstelle ein Bild [provider=text_ki] [model=…]: …“ → {"provider": "text_ki", "model": "…"} (vom „+“-Menü gesetzt)."""
    return {k.lower(): v.strip() for k, v in re.findall(r"\[(provider|mode|model)=([^\]\s]{1,80})\]", text or "", re.I)}


# ================================================================== Wer erstellt?
def creator_models() -> list[str]:
    """Text-Modell für Baupläne (3D, Spiele, SVG-Bilder, Animationen, Musik): einmalig > Einstellung > automatisch (Code-Route)."""
    from .agent import _usable
    from .devkit import _models
    first = [m for m in (CREATOR.get(), settings.get("media.text_model") or "") if m]
    return list(dict.fromkeys(_usable(first) + _models()))


def all_text_models() -> list[str]:
    from .agent import _usable
    refs = []
    for k in ("free_main", "free_fast", "premium", "local", "vision"):
        refs += settings.get(f"models.{k}") or []
    for v in (settings.get("models.routes") or {}).values():
        refs += v or []
    return list(dict.fromkeys(_usable(refs)))


def engines() -> dict:
    from . import media, modell3d
    out = {k: media.available(k) for k in media.ORDER}
    out["model3d"] = [{"id": "code", "label": "Text-KI baut nach Bauplan (jede KI)", "ready": True, "note": ""},
                      {"id": "meshy", "label": "Meshy (Spezial-KI für 3D)", "ready": bool(modell3d.meshy_key()), "note": "Schlüssel „Meshy“ im Tresor"}]
    return out


async def _ask(system: str, user: str) -> str:
    from .agent import llm
    rep = await llm(creator_models(), [{"role": "system", "content": system}, {"role": "user", "content": user}], None,
                    lambda ev: asyncio.sleep(0), "kreativ")
    return rep.text


# ================================================================== Unsichtbarer Browser (Bilder zeichnen, Animationen filmen)
def _needs_pw_ffmpeg(e: Exception) -> bool:
    s = str(e)
    return "ms-playwright" in s and "ffmpeg" in s


async def _install_pw_ffmpeg() -> None:
    """Lädt das kleine ffmpeg von Playwright nach (nötig für Bildschirm-Aufnahmen). Kostenlos, ca. 1–2 MB."""
    import sys
    from .i18n import t as _tr
    p = await asyncio.create_subprocess_exec(sys.executable, "-m", "playwright", "install", "ffmpeg",
                                             stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT)
    try:
        out, _ = await asyncio.wait_for(p.communicate(), timeout=300)
    except asyncio.TimeoutError:
        p.kill()
        raise RuntimeError(_tr("Das Video-Werkzeug ließ sich nicht laden (Zeitüberschreitung). Bitte später nochmal versuchen."))
    if p.returncode != 0:
        raise RuntimeError(_tr("Das Video-Werkzeug ließ sich nicht laden: {why}", why=(out or b"").decode("utf-8", "replace")[-300:]))


async def _browser(fn):
    from playwright.async_api import async_playwright
    from .browser import find_browser
    work = Path(tempfile.mkdtemp(prefix="flexano-studio-"))

    class H(SimpleHTTPRequestHandler):
        def log_message(self, *a):
            pass
    srv = ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(H, directory=str(work)))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_address[1]}/"
    try:
        async with async_playwright() as pw:
            kw = {"headless": True, "args": ["--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--autoplay-policy=no-user-gesture-required"]}
            exe = find_browser()
            if exe:
                kw["executable_path"] = exe
            b = await pw.chromium.launch(**kw)
            try:
                return await fn(b, work, base)
            finally:
                await b.close()
    finally:
        srv.shutdown()
        shutil.rmtree(work, ignore_errors=True)


async def _offline(page, base: str):
    async def guard(route):  # kein Internet, kein Flexano – nur die eigene Datei
        if route.request.url.startswith(base) or route.request.url.startswith("data:"):
            await route.continue_()
        else:
            await route.abort()
    await page.route("**/*", guard)


# ---------------------------------------------------------------- Bilder: Text-KI zeichnet SVG
SVG_RULES = """Du bist Illustrator. Zeichne das gewünschte Bild als EIN vollständiges SVG (viewBox="0 0 {w} {h}", width="{w}" height="{h}").
Nutze Verläufe (linearGradient/radialGradient), Formen, Pfade, Schatten (filter), Ebenen von hinten nach vorne, stimmige Farben.
Detailreich und schön – wie eine gute Vektor-Illustration. Text nur, wenn gewünscht (font-family="Arial, sans-serif").
Keine externen Bilder/Schriften/Skripte. Antworte NUR mit dem SVG in EINEM ```svg Block."""


async def svg_image(prompt: str, w: int = 1024, h: int = 1024, out: Path | None = None) -> Path:
    w, h = max(64, min(2048, int(w))), max(64, min(2048, int(h)))
    err = ""
    for _ in range(3):
        txt = await _ask(SVG_RULES.format(w=w, h=h), f"BILD: {prompt}" + (f"\n\nLetzter Versuch war fehlerhaft: {err}" if err else ""))
        m = re.search(r"```(?:svg|xml)?\s*\n(.*?)\n```", txt or "", re.S) or re.search(r"(<svg[\s\S]*</svg>)", txt or "")
        svg = (m.group(1) if m else "").strip()
        if "<svg" not in svg:
            err = "Kein SVG gefunden."
            continue
        svg = re.sub(r"<script[\s\S]*?</script>", "", svg, flags=re.I)

        async def render(b, work, base):
            (work / "bild.svg").write_text(svg, "utf-8")
            (work / "s.html").write_text(f'<html><body style="margin:0;background:#fff"><img id="i" src="bild.svg" width="{w}" height="{h}"></body></html>', "utf-8")
            last = None
            for _ in range(3):  # der unsichtbare Browser verweigert selten ein Bildschirmfoto → frische Seite, nochmal
                page = await b.new_page(viewport={"width": w, "height": h})
                await _offline(page, base)
                await page.goto(base + "s.html", wait_until="load")
                ok = await page.evaluate("document.getElementById('i').naturalWidth > 0")
                if not ok:
                    raise ValueError("Das SVG ist kaputt und lässt sich nicht anzeigen.")
                try:
                    return await page.screenshot(type="png", animations="disabled")
                except Exception as e:
                    last = e
                    await page.close()
                    await asyncio.sleep(0.4)
            raise RuntimeError(f"Bildschirmfoto ging nicht: {last}")
        try:
            png = await _browser(render)
        except ValueError as e:
            err = str(e)
            continue
        from . import media
        out = out or media._name("image", prompt, "png")
        out.write_bytes(png)
        out.with_suffix(".svg").write_text(svg, "utf-8")
        return out
    raise RuntimeError(f"Text-KI konnte das Bild nicht zeichnen: {err}")


# ---------------------------------------------------------------- Video: Text-KI programmiert eine Animation, Flexano filmt sie
ANIM_RULES = """Du bist Motion-Designer. Programmiere das gewünschte Video als Animation in EINER HTML-Datei mit <canvas> 1280×720
(oder CSS/SVG-Animation), Dauer genau {s} Sekunden, startet sofort von selbst und läuft flüssig (requestAnimationFrame, Zeit
über performance.now()). Szenen, Kamerafahrten, Text-Einblendungen, Partikel, Übergänge – lebendig und schön, keine leere Fläche.
Keine externen Dateien, Bilder, Schriften oder Bibliotheken (Schrift: Arial, sans-serif). Kein Ton.
Antworte NUR mit dem HTML in EINEM ```html Block."""


async def anim_video(prompt: str, seconds: int = 8, out: Path | None = None, music: bool = True) -> Path:
    from .features import _run, ffmpeg_exe
    exe = ffmpeg_exe()
    if not exe:
        raise RuntimeError("ffmpeg fehlt")
    seconds = max(2, min(60, int(seconds)))
    err = ""
    for _ in range(3):
        txt = await _ask(ANIM_RULES.format(s=seconds), f"VIDEO: {prompt}" + (f"\n\nLetzter Versuch war fehlerhaft: {err}" if err else ""))
        m = re.search(r"```html\s*\n(.*?)\n```", txt or "", re.S)
        html = (m.group(1) if m else "").strip()
        if "<" not in html:
            err = "Kein HTML gefunden."
            continue

        async def film(b, work, base):
            (work / "a.html").write_text(html, "utf-8")
            ctx = await b.new_context(viewport={"width": 1280, "height": 720}, record_video_dir=str(work / "rec"),
                                      record_video_size={"width": 1280, "height": 720})
            page = await ctx.new_page()
            await _offline(page, base)
            errs = []
            page.on("pageerror", lambda e: errs.append(str(e)))
            await page.goto(base + "a.html", wait_until="load")
            await page.wait_for_timeout(int(seconds * 1000) + 400)
            empty = await page.evaluate("""() => { const c = document.querySelector('canvas'); if (!c) return document.body.innerText.trim().length === 0 && document.body.querySelectorAll('*').length < 3;
                try { const d = c.getContext('2d').getImageData(0, 0, c.width, c.height).data; let v = 0; for (let i = 0; i < d.length; i += 4000) v += d[i] + d[i+1] + d[i+2]; return v === 0; } catch (e) { return false; } }""")
            await ctx.close()
            vids = list((work / "rec").glob("*.webm"))
            if errs:
                raise ValueError("JavaScript-Fehler: " + errs[0][:300])
            if empty or not vids:
                raise ValueError("Die Animation zeigt nichts an.")
            dst = work / "video.mp4"
            from .features import video_info
            total = (await video_info(str(vids[0]))).get("seconds") or 0
            lead = max(0.0, total - seconds - 0.4) if total else 0.0  # Ladezeit vorne abschneiden (nur so viel, wie wirklich da ist)
            await _run(exe, "-y", "-loglevel", "error", "-ss", f"{lead:.2f}", "-i", str(vids[0]), "-t", str(seconds),
                       "-c:v", "libx264", "-preset", "veryfast", "-crf", "22", "-pix_fmt", "yuv420p", str(dst), timeout=300)
            if not dst.exists() or not await _has_video(dst):
                raise ValueError("Die Aufnahme enthält kein Bild – bitte die Animation einfacher machen.")
            return dst.read_bytes()
        try:
            try:
                data = await _browser(film)
            except ValueError:
                raise
            except Exception as e:
                if not _needs_pw_ffmpeg(e):
                    raise
                await _install_pw_ffmpeg()  # Video-Aufnahme braucht Playwrights eigenes ffmpeg – einmalig nachladen
                data = await _browser(film)
        except ValueError as e:
            err = str(e)
            continue
        from . import media
        out = out or media._name("video", prompt, "mp4")
        tmp = out.with_suffix(".stumm.mp4")
        tmp.write_bytes(data)
        out.with_suffix(".html").write_text(html, "utf-8")
        if music:
            try:
                mus = await media.music(f"Hintergrundmusik passend zu: {prompt}", seconds, "lokal")
                await _run(exe, "-y", "-loglevel", "error", "-i", str(tmp), "-i", mus["path"], "-c:v", "copy", "-c:a", "aac", "-shortest", str(out), timeout=300)
            except Exception:
                swallowed()
        if out.exists():
            tmp.unlink(missing_ok=True)
        else:
            tmp.replace(out)
        return out
    raise RuntimeError(f"Text-KI konnte das Video nicht erstellen: {err}")


# ================================================================== Musik verstehen (Tempo, Lautstärke, Länge)
async def audio_info(path: Path) -> dict:
    """Länge, Lautstärke und geschätztes Tempo (BPM) – ohne Zusatzpakete."""
    import array
    from .features import _run, ffmpeg_exe, video_info
    exe = ffmpeg_exe()
    info = await video_info(str(path))
    if not exe:
        return info
    code, raw = await _run(exe, "-v", "error", "-i", str(path), "-t", "90", "-ac", "1", "-ar", "8000", "-f", "s16le", "-", timeout=120)
    if not isinstance(raw, (bytes, bytearray)) or len(raw) < 16000:
        return info
    pcm = array.array("h")
    pcm.frombytes(bytes(raw[: len(raw) // 2 * 2]))
    hop = 80  # 100 Werte pro Sekunde
    env = [math.sqrt(sum(x * x for x in pcm[i:i + hop:4]) / max(1, len(pcm[i:i + hop:4]))) for i in range(0, len(pcm) - hop, hop)]
    peak = max(env) or 1
    info["lautstaerke"] = round(20 * math.log10(max(1e-6, sum(env) / len(env) / 32768)), 1)
    onset = [max(0.0, env[i] - env[i - 1]) / peak for i in range(1, len(env))]
    best, bpm = 0.0, 0
    for lag in range(30, 101):  # 60–200 BPM
        s = sum(onset[i] * onset[i - lag] for i in range(lag, len(onset)))
        if s > best:
            best, bpm = s, round(6000 / lag)
    if bpm:
        while bpm < 70:
            bpm *= 2
        while bpm > 180:
            bpm //= 2
        info["bpm"] = bpm
    return info


# ================================================================== Bearbeiten (ffmpeg)
def _kind(p: Path) -> str:
    e = p.suffix.lower()
    return "image" if e in IMG else "audio" if e in AUD else "video" if e in VID else ""


def _t(v) -> float:
    """Zeit: 12, 12.5, '1:30', '00:01:30'."""
    if isinstance(v, (int, float)):
        return float(v)
    parts = [float(x) for x in str(v).strip().replace(",", ".").split(":")]
    return sum(p * 60 ** i for i, p in enumerate(reversed(parts)))


def _font() -> str:
    for f in ("C:/Windows/Fonts/arialbd.ttf", "C:/Windows/Fonts/arial.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
              "/usr/share/fonts/TTF/DejaVuSans-Bold.ttf", "/System/Library/Fonts/Supplemental/Arial Bold.ttf", "/Library/Fonts/Arial.ttf"):
        if Path(f).exists():
            return f
    return ""


def _esc(p: str) -> str:
    """Pfad für ffmpeg-Filter (Doppelpunkte/Backslashes maskieren)."""
    return str(p).replace("\\", "/").replace(":", "\\:").replace("'", "\\'")


POS = {"oben": ("(w-text_w)/2", "h*0.06"), "mitte": ("(w-text_w)/2", "(h-text_h)/2"), "unten": ("(w-text_w)/2", "h-text_h-h*0.06"),
       "oben-links": ("w*0.04", "h*0.05"), "oben-rechts": ("w-text_w-w*0.04", "h*0.05"), "unten-links": ("w*0.04", "h-text_h-h*0.05"),
       "unten-rechts": ("w-text_w-w*0.04", "h-text_h-h*0.05")}
OPOS = {"oben-links": ("W*0.03", "H*0.03"), "oben-rechts": ("W-w-W*0.03", "H*0.03"), "unten-links": ("W*0.03", "H-h-H*0.03"),
        "unten-rechts": ("W-w-W*0.03", "H-h-H*0.03"), "mitte": ("(W-w)/2", "(H-h)/2"), "oben": ("(W-w)/2", "H*0.03"), "unten": ("(W-w)/2", "H-h-H*0.03")}
FILTERS = {"grau": "hue=s=0", "schwarzweiss": "hue=s=0", "sepia": "colorchannelmixer=.393:.769:.189:0:.349:.686:.168:0:.272:.534:.131",
           "invertieren": "negate", "unscharf": "boxblur=6:1", "weich": "boxblur=2:1", "scharf": "unsharp=5:5:1.2", "vignette": "vignette=PI/4",
           "warm": "colorbalance=rs=.12:gs=.04:bs=-.1", "kalt": "colorbalance=rs=-.1:gs=0:bs=.12", "kraeftig": "eq=saturation=1.5:contrast=1.1",
           "blass": "eq=saturation=0.6", "hell": "eq=brightness=0.08", "dunkel": "eq=brightness=-0.08", "kontrast": "eq=contrast=1.3",
           "spiegeln": "hflip", "kopfueber": "vflip", "pixel": "scale=iw/12:-2:flags=neighbor,scale=iw*12:-2:flags=neighbor"}


def _atempo(f: float) -> str:
    parts = []
    while f > 2.0:
        parts.append("atempo=2.0")
        f /= 2.0
    while f < 0.5:
        parts.append("atempo=0.5")
        f /= 0.5
    parts.append(f"atempo={f:.4f}")
    return ",".join(parts)


async def _has_video(path: Path) -> bool:
    from .features import _run, ffmpeg_exe
    _, out = await _run(ffmpeg_exe(), "-hide_banner", "-i", str(path), timeout=30)
    return "Video:" in (out.decode("utf-8", "replace") if isinstance(out, bytes) else str(out))


async def _has_audio(path: Path) -> bool:
    from .features import _run, ffmpeg_exe
    _, out = await _run(ffmpeg_exe(), "-hide_banner", "-i", str(path), timeout=30)
    return "Audio:" in (out.decode("utf-8", "replace") if isinstance(out, bytes) else str(out))


async def _dims(path: Path) -> tuple[int, int]:
    from .features import _run, ffmpeg_exe
    _, out = await _run(ffmpeg_exe(), "-hide_banner", "-i", str(path), timeout=30)
    m = re.search(r"Video:.*?(\d{2,5})x(\d{2,5})", out.decode("utf-8", "replace") if isinstance(out, bytes) else str(out))
    return (int(m.group(1)), int(m.group(2))) if m else (1280, 720)


async def apply_op(src: Path, op: dict, work: Path, n: int) -> Path:
    """Einen Bearbeitungs-Schritt ausführen → neue Datei (Original bleibt immer unberührt)."""
    from .features import _run, ffmpeg_exe, video_info
    exe = ffmpeg_exe()
    if not exe:
        raise RuntimeError("ffmpeg fehlt")
    k = _kind(src)
    name = str(op.get("op") or "").lower().replace("-", "_")
    ext = src.suffix.lower()
    if name == "convert":
        ext = "." + str(op.get("format") or "mp4").lower().strip(".")
    elif name in ("extract_audio", "ton"):
        ext = ".mp3"
    elif name == "gif":
        ext = ".gif"
    elif name in ("frame", "standbild"):
        ext = ".png"
    dst = work / f"schritt{n}{ext}"
    pre, post, vf, af, extra_in, fc = [], [], [], [], [], ""
    a_ok = k == "audio" or (k == "video" and await _has_audio(src))
    dur = (await video_info(str(src))).get("seconds", 0) if k in ("audio", "video") else 0

    if name in ("trim", "kuerzen", "zuschneiden_zeit"):
        if k == "image":
            raise ValueError("Kürzen geht nur bei Musik und Videos.")
        s = _t(op.get("start", 0))
        pre += ["-ss", f"{s}"]
        if op.get("end") not in (None, ""):
            post += ["-t", f"{max(0.1, _t(op['end']) - s)}"]
    elif name in ("cut", "herausschneiden"):
        s, e = _t(op.get("start", 0)), _t(op.get("end", 0))
        sel = f"not(between(t,{s},{e}))"
        if k == "video":
            vf.append(f"select='{sel}',setpts=N/FRAME_RATE/TB")
        if a_ok:
            af.append(f"aselect='{sel}',asetpts=N/SR/TB")
    elif name in ("speed", "tempo"):
        f = max(0.25, min(4.0, float(op.get("factor") or 1)))
        if k == "video":
            vf.append(f"setpts=PTS/{f}")
        if a_ok:
            af.append(_atempo(f))
    elif name in ("volume", "lautstaerke"):
        af.append(f"volume={float(op.get('factor') or 1):.3f}")
    elif name in ("normalize", "normalisieren"):
        af.append("loudnorm=I=-14:TP=-1.5:LRA=11")
    elif name in ("fade", "blenden"):
        fi, fo = float(op.get("in") or 0), float(op.get("out") or 0)
        if k == "video":
            if fi:
                vf.append(f"fade=t=in:st=0:d={fi}")
            if fo and dur:
                vf.append(f"fade=t=out:st={max(0, dur - fo)}:d={fo}")
        if a_ok:
            if fi:
                af.append(f"afade=t=in:st=0:d={fi}")
            if fo and dur:
                af.append(f"afade=t=out:st={max(0, dur - fo)}:d={fo}")
    elif name in ("mute", "stumm"):
        post += ["-an"]
    elif name in ("extract_audio", "ton"):
        post += ["-vn", "-b:a", "192k"]
    elif name in ("reverse", "rueckwaerts"):
        if dur > 120:
            raise ValueError("Rückwärts geht nur bei Stücken bis 2 Minuten.")
        if k == "video":
            vf.append("reverse")
        if a_ok:
            af.append("areverse")
    elif name in ("pitch", "tonhoehe"):
        st = float(op.get("semitones") or 0)
        r = 2 ** (st / 12)
        af += ["aresample=44100", f"asetrate=44100*{r:.5f}", "aresample=44100", _atempo(1 / r)]
    elif name in ("loop", "wiederholen"):
        pre += ["-stream_loop", str(max(0, min(20, int(op.get("times") or 2)) - 1))]
    elif name in ("resize", "groesse"):
        w, h = op.get("width"), op.get("height")
        vf.append(f"scale={int(w) if w else -2}:{int(h) if h else -2}")
    elif name in ("crop", "zuschneiden"):
        if op.get("aspect"):
            a, b = [float(x) for x in str(op["aspect"]).split(":")]
            vf.append(f"crop='min(iw,ih*{a}/{b})':'min(ih,iw*{b}/{a})'")
        else:
            vf.append(f"crop={int(op['w'])}:{int(op['h'])}:{int(op.get('x', 0))}:{int(op.get('y', 0))}")
    elif name in ("rotate", "drehen"):
        d = int(op.get("deg") or 90) % 360
        vf.append({90: "transpose=1", 180: "transpose=1,transpose=1", 270: "transpose=2"}.get(d, "null"))
    elif name in ("flip", "spiegeln"):
        vf.append("vflip" if str(op.get("dir") or "h").startswith("v") else "hflip")
    elif name == "filter":
        f = FILTERS.get(str(op.get("name") or "").lower().replace("ä", "ae").replace("ö", "oe").replace("ü", "ue").replace("ß", "ss"))
        if not f:
            raise ValueError("Unbekannter Filter. Möglich: " + ", ".join(FILTERS))
        vf.append(f)
    elif name in ("text", "titel", "untertitel"):
        tf = work / f"text{n}.txt"
        tf.write_text(str(op.get("text") or ""), "utf-8")
        x, y = POS.get(str(op.get("pos") or "unten"), POS["unten"])
        size = op.get("size") or "h/14"
        dt = (f"drawtext=textfile='{_esc(tf)}':fontcolor={op.get('color') or 'white'}:fontsize={size}:x={x}:y={y}"
              f":borderw=3:bordercolor=black@0.7:expansion=none" + (f":fontfile='{_esc(_font())}'" if _font() else ""))
        if op.get("box"):
            dt += ":box=1:boxcolor=black@0.45:boxborderw=18"
        if k == "video" and (op.get("start") is not None or op.get("end") is not None):
            dt += f":enable='between(t,{_t(op.get('start', 0))},{_t(op.get('end', 99999))})'"
        vf.append(dt)
    elif name in ("border", "rahmen"):
        s = int(op.get("size") or 20)
        vf.append(f"pad=iw+{2 * s}:ih+{2 * s}:{s}:{s}:color={op.get('color') or 'white'}")
    elif name in ("overlay", "logo", "wasserzeichen"):
        f = Path(str(op.get("file") or ""))
        if not f.is_file():
            raise ValueError("Für overlay bitte file= (Bild/Logo) angeben.")
        extra_in += ["-i", str(f)]
        x, y = OPOS.get(str(op.get("pos") or "unten-rechts"), OPOS["unten-rechts"])
        sc = float(op.get("scale") or 0.2)
        op_ = float(op.get("opacity") or 1)
        fc = (f"[1:v][0:v]scale2ref=w=iw*{sc}:h=ow/mdar[lg][base];[lg]format=rgba,colorchannelmixer=aa={op_}[lg2];"
              f"[base][lg2]overlay={x}:{y}[v]")
    elif name in ("music", "musik"):
        f = Path(str(op.get("file") or ""))
        if not f.is_file():
            raise ValueError("Für music bitte file= (Musikdatei) angeben.")
        vol = float(op.get("volume") or 0.35)
        extra_in += ["-stream_loop", "-1", "-i", str(f)]
        if a_ok and not op.get("replace"):  # mischen (Video mit Ton oder Musik + Musik)
            fc = f"[1:a]volume={vol}[m];[0:a][m]amix=inputs=2:duration=first:dropout_transition=2:normalize=0[a]"
        else:  # Video ohne Ton oder „ersetzen“: nur die neue Musik
            fc = "[1:a]volume=1[a]"
        post += ["-shortest"]
    elif name in ("concat", "zusammenfuegen", "collage"):
        files = [src] + [Path(str(x)) for x in (op.get("files") or [])]
        if len(files) < 2 or not all(f.is_file() for f in files):
            raise ValueError("Bitte files=[weitere Dateien] angeben (müssen existieren).")
        for f in files[1:]:
            extra_in += ["-i", str(f)]
        nn = len(files)
        if k == "image":
            lay = str(op.get("layout") or "nebeneinander")
            h = 720
            parts = "".join(f"[{i}:v]scale=-2:{h},setsar=1[i{i}];" for i in range(nn))
            if lay.startswith("unter"):
                parts = "".join(f"[{i}:v]scale=1080:-2,setsar=1[i{i}];" for i in range(nn))
                fc = parts + "".join(f"[i{i}]" for i in range(nn)) + f"vstack=inputs={nn}[v]"
            else:
                fc = parts + "".join(f"[i{i}]" for i in range(nn)) + f"hstack=inputs={nn}[v]"
        elif k == "audio":
            fc = "".join(f"[{i}:a]" for i in range(nn)) + f"concat=n={nn}:v=0:a=1[a]"
        else:
            w, h = await _dims(src)
            w, h = w // 2 * 2, h // 2 * 2
            all_a = all([await _has_audio(f) for f in files])
            parts = "".join(f"[{i}:v]scale={w}:{h}:force_original_aspect_ratio=decrease,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2,setsar=1,fps=30[v{i}];"
                            for i in range(nn))
            if all_a:
                parts += "".join(f"[{i}:a]aresample=44100[a{i}];" for i in range(nn))
                fc = parts + "".join(f"[v{i}][a{i}]" for i in range(nn)) + f"concat=n={nn}:v=1:a=1[v][a]"
            else:
                fc = parts + "".join(f"[v{i}]" for i in range(nn)) + f"concat=n={nn}:v=1:a=0[v]"
    elif name == "gif":
        fps, w = int(op.get("fps") or 12), int(op.get("width") or 480)
        fc = f"[0:v]fps={fps},scale={w}:-2:flags=lanczos,split[s0][s1];[s0]palettegen[p];[s1][p]paletteuse[v]"
    elif name in ("frame", "standbild"):
        pre += ["-ss", str(_t(op.get("time", 0)))]
        post += ["-frames:v", "1"]
    elif name in ("compress", "verkleinern"):
        crf = {"hoch": 23, "mittel": 28, "niedrig": 33}.get(str(op.get("quality") or "mittel"), 28)
        post += ["-crf", str(crf)] if k == "video" else (["-b:a", "96k"] if k == "audio" else ["-q:v", "6"])
    elif name == "convert":
        pass
    else:
        raise ValueError(f"Unbekannter Schritt „{name}“.")

    cmd = [exe, "-y", "-loglevel", "error", *pre, "-i", str(src), *extra_in]
    if fc:
        if vf and "[v]" in fc:
            raise ValueError("Bitte diesen Schritt einzeln ausführen.")
        maps = []
        if "[v]" in fc:
            maps += ["-map", "[v]"]
        elif k == "video" and name not in ("music", "musik") or (name in ("music", "musik") and k == "video"):
            maps += ["-map", "0:v"]
        if "[a]" in fc:
            maps += ["-map", "[a]"]
        elif a_ok and name in ("overlay", "logo", "wasserzeichen"):
            maps += ["-map", "0:a?"]
        cmd += ["-filter_complex", fc, *maps]
    else:
        if vf:
            cmd += ["-vf", ",".join(vf)]
        if af:
            cmd += ["-af", ",".join(af)]
    if ext in (".mp4", ".m4v", ".mov") and name not in ("frame", "standbild"):
        cmd += ["-c:v", "libx264", "-preset", "veryfast", "-pix_fmt", "yuv420p"] + (["-crf", "21"] if "-crf" not in post else [])
        if a_ok or name in ("music", "musik"):
            cmd += ["-c:a", "aac", "-b:a", "160k"]
    if k == "image" and ext in (".jpg", ".jpeg") and "-q:v" not in post:
        cmd += ["-q:v", "2"]
    if k == "image" or name in ("frame", "standbild"):
        cmd += ["-frames:v", "1"] if "-frames:v" not in post else []
    cmd += [*post, str(dst)]
    code, log = await _run(*cmd, timeout=1200)
    if not dst.exists() or dst.stat().st_size == 0:
        txt = log.decode("utf-8", "replace") if isinstance(log, bytes) else str(log)
        raise RuntimeError(f"Schritt „{name}“ ging nicht: {txt[-400:]}")
    return dst


# ---------------------------------------------------------------- KI-Bildbearbeitung (Gemini / OpenAI)
async def ai_image_edit(src: Path, prompt: str, engine: str = "") -> Path:
    from . import media, providers
    engine = engine or settings.get("media.image_edit") or ("gemini" if media._key("gemini") else "openai" if media._key("openai") else "")
    mime = "image/png" if src.suffix.lower() == ".png" else "image/jpeg" if src.suffix.lower() in (".jpg", ".jpeg") else "image/webp"
    if engine == "gemini" and media._key("gemini"):
        model = settings.get("media.gemini_image_model") or "gemini-3.1-flash-image"
        r = await providers.http().post(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={media._key('gemini')}",
                                        json={"contents": [{"parts": [{"inlineData": {"mimeType": mime, "data": base64.b64encode(src.read_bytes()).decode()}},
                                                                      {"text": prompt}]}],
                                              "generationConfig": {"responseModalities": ["IMAGE", "TEXT"]}}, timeout=200)
        if r.status_code != 200:
            raise RuntimeError(f"Gemini {r.status_code}: {r.text[:200]}")
        for p in r.json()["candidates"][0]["content"]["parts"]:
            if "inlineData" in p:
                out = media._name("image", "bearbeitet-" + src.stem, "png")
                out.write_bytes(base64.b64decode(p["inlineData"]["data"]))
                return out
        raise RuntimeError("Gemini hat kein Bild zurückgegeben.")
    if engine == "openai" and media._key("openai"):
        r = await providers.http().post("https://api.openai.com/v1/images/edits", headers={"Authorization": f"Bearer {media._key('openai')}"},
                                        data={"model": settings.get("media.openai_image_model") or "gpt-image-1", "prompt": prompt},
                                        files={"image": (src.name, src.read_bytes(), mime)}, timeout=300)
        if r.status_code != 200:
            raise RuntimeError(f"OpenAI {r.status_code}: {r.text[:200]}")
        out = media._name("image", "bearbeitet-" + src.stem, "png")
        out.write_bytes(base64.b64decode(r.json()["data"][0]["b64_json"]))
        return out
    raise RuntimeError("Für KI-Bildbearbeitung („mach den Himmel blau“) braucht es einen Gemini- oder OpenAI-Schlüssel (Modelle & Keys). "
                       "Ohne Schlüssel gehen alle normalen Bearbeitungen (zuschneiden, Filter, Text, Logo …).")


async def edit(path: Path, ops: list, name: str = "") -> Path:
    if not path.is_file() or not _kind(path):
        raise ValueError("Bitte eine vorhandene Bild-, Musik- oder Videodatei angeben.")
    if not ops:
        raise ValueError("Keine Schritte angegeben.")
    from . import media
    work = Path(tempfile.mkdtemp(prefix="flexano-edit-"))
    try:
        cur = path
        for i, op in enumerate(ops[:20], 1):
            if not isinstance(op, dict):
                raise ValueError(f"Schritt {i} ist kein Objekt.")
            if str(op.get("op")).lower() in ("ki", "ai"):
                if _kind(cur) != "image":
                    raise ValueError("KI-Bearbeitung geht nur bei Bildern.")
                nxt = await ai_image_edit(cur, str(op.get("prompt") or ""), str(op.get("engine") or ""))
                tmp = work / f"schritt{i}{nxt.suffix}"
                shutil.move(str(nxt), tmp)
                cur = tmp
            else:
                cur = await apply_op(cur, op, work, i)
        kind = _kind(cur) or "video"
        d = media.media_dir({"image": "image", "audio": "music", "video": "video"}.get(kind, "video")).parent / "bearbeitet"
        d.mkdir(parents=True, exist_ok=True)
        slug = re.sub(r"[^\w-]+", "-", name or path.stem)[:40]
        out = d / f"{time.strftime('%Y%m%d-%H%M%S')}_{slug}{cur.suffix}"
        shutil.copy2(cur, out)
        store.log(f"Medien bearbeitet: {path.name} → {out.name} ({', '.join(str(o.get('op')) for o in ops[:8])})")
        return out
    finally:
        shutil.rmtree(work, ignore_errors=True)


# ================================================================== Werkzeuge
@tool("media_edit", "media",
      "BEARBEITET Bilder, Musik und Videos (auch vom Nutzer angehängte) – Original bleibt unverändert, Ergebnis wird gezeigt. "
      "ops = Liste von Schritten, nacheinander, z. B. [{op:'trim',start:'0:10',end:'0:45'},{op:'fade',in:1,out:2}]. Schritte: "
      "trim(start,end) · cut(start,end: Stück herausschneiden) · speed(factor) · volume(factor) · normalize · fade(in,out) · mute · "
      "extract_audio · reverse · pitch(semitones) · loop(times) · music(file,volume,replace: Musik unterlegen) · "
      "concat(files: anhängen; bei Bildern Collage mit layout nebeneinander/untereinander) · resize(width,height) · "
      "crop(aspect '9:16'/'1:1' oder x,y,w,h) · rotate(deg) · flip(dir h/v) · filter(name: " + ", ".join(FILTERS) + ") · "
      "text(text,pos oben/mitte/unten/…,size,color,box,start,end) · overlay(file,pos,scale,opacity: Logo/Wasserzeichen) · "
      "border(size,color) · gif(fps,width) · frame(time: Standbild) · compress(quality hoch/mittel/niedrig) · convert(format) · "
      "ki(prompt: KI-Bildbearbeitung wie „mach den Himmel blau“, braucht Gemini/OpenAI).",
      {"path": S("Datei (Bild, Musik oder Video)"), "ops": {"type": "array", "items": {"type": "object"}, "description": "Schritte"},
       "name": S("Name für das Ergebnis (optional)")}, ["path", "ops"])
async def t_media_edit(a, ctx):
    from .tools import _path
    src = _path(str(a["path"]))
    ops = a.get("ops") or []
    if isinstance(ops, str):
        try:
            ops = json.loads(ops)
        except ValueError:
            return "ops muss eine Liste von Schritten sein, z. B. [{\"op\": \"trim\", \"start\": 0, \"end\": 30}]."
    for op in ops:  # Pfade in Schritten (Musik, Logo, weitere Clips) auflösen
        if isinstance(op, dict):
            if op.get("file"):
                op["file"] = str(_path(str(op["file"])))
            if op.get("files"):
                op["files"] = [str(_path(str(f))) for f in op["files"]]
    try:
        out = await edit(src, ops, str(a.get("name") or ""))
    except Exception as e:
        return f"Bearbeiten ging nicht: {e}"
    try:
        from . import viewer
        await viewer.show({"path": str(out), "title": "Bearbeitet: " + src.name}, ctx)
    except Exception:
        swallowed()
    info = ""
    if _kind(out) in ("audio", "video"):
        from .features import video_info
        s = (await video_info(str(out))).get("seconds")
        info = f" ({int(s // 60)}:{int(s % 60):02d} Min.)" if s else ""
    return f"✅ Fertig: {out}{info}"


@tool("media_info", "media", "Infos zu einer Bild-, Musik- oder Videodatei: Länge, Größe, Tempo (BPM), Lautstärke, Tonspur.",
      {"path": S("Datei")}, ["path"])
async def t_media_info(a, ctx):
    from .tools import _path
    p = _path(str(a["path"]))
    if not p.is_file():
        return "Datei nicht gefunden."
    k = _kind(p)
    out = {"datei": p.name, "art": {"image": "Bild", "audio": "Musik/Audio", "video": "Video"}.get(k, "?"), "groesse_mb": round(p.stat().st_size / 1e6, 2)}
    if k in ("image", "video"):
        out["pixel"] = "×".join(map(str, await _dims(p)))
    if k in ("audio", "video"):
        out.update(await audio_info(p))
        if k == "video":
            out["ton"] = await _has_audio(p)
    return json.dumps(out, ensure_ascii=False)



# ================================================================== „model“ (einmalig anderes Text-Modell) für alle Kreativ-Werkzeuge
CREATIVE = ("model3d_create", "project_build", "image_generate", "music_create", "video_create", "feature_build")


KIND_OF = {"image_generate": "image", "music_create": "music", "video_create": "video"}


def _forced(name: str, a: dict) -> dict:
    """Was der Nutzer im „+“-Menü für DIESE Nachricht gewählt hat, gilt – auch wenn die KI es vergisst."""
    f = FORCE.get() or {}
    if not f:
        return a
    a = dict(a)
    if f.get("model"):
        a["model"] = f["model"]
    if name in KIND_OF and f.get("provider"):
        from . import media
        if f["provider"] in media.ORDER[KIND_OF[name]]:
            a["provider"] = f["provider"]
    if name == "model3d_create" and f.get("mode") in ("code", "meshy"):
        a["mode"] = f["mode"]
    return a


def _with_model():
    from .tools import TOOLS
    import importlib
    for m in ("tools_extra", "projekte", "modell3d", "featurebau"):  # Werkzeuge zuerst anmelden – egal, wer studio zuerst lädt
        try:
            importlib.import_module("." + m, __package__)
        except Exception:
            swallowed()
    for n in CREATIVE:
        t = TOOLS.get(n)
        if not t or getattr(t.fn, "_creator", False):
            continue
        t.parameters["properties"]["model"] = S("Nur auf ausdrücklichen Wunsch: anderes Text-Modell für diesen einen Auftrag, z. B. "
                                                "'anthropic:claude-sonnet-5-5' (Liste: Galerie & Medien → Wer erstellt?)")
        orig = t.fn

        async def fn(a, ctx, _orig=orig, _name=n):
            a = _forced(_name, a)
            tok = CREATOR.set(str(a.get("model") or "")) if a.get("model") else None
            try:
                return await _orig({k: v for k, v in a.items() if k != "model"}, ctx)
            finally:
                if tok:
                    CREATOR.reset(tok)
        fn._creator = True
        t.fn = fn


_with_model()
