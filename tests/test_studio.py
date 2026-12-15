"""Tests: Kreativ-Studio – wer erstellt (Text-KI/Spezial-KI, dauerhaft oder einmalig), Bilder & Videos mit jeder Text-KI,
Bearbeiten von Bildern/Musik/Videos (echt mit ffmpeg), Tempo-Erkennung, Schlagzeug im Synthesizer.
"""
from __future__ import annotations

import asyncio
import os
import subprocess
import sys
import tempfile
import wave
from pathlib import Path

import pytest

HOME = Path(os.environ.get("FLEXANO_TEST_HOME") or tempfile.mkdtemp(prefix="flexano-test-"))
os.environ["FLEXANO_TEST_HOME"] = os.environ["FLEXANO_HOME"] = str(HOME)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from flexano import agent, media, projekte, studio  # noqa: E402
from flexano.config import settings  # noqa: E402
from flexano.features import ffmpeg_exe, video_info  # noqa: E402
from flexano.tools import TOOLS  # noqa: E402

FF = ffmpeg_exe()
need_ff = pytest.mark.skipif(not FF, reason="kein ffmpeg")


def run(c):
    return asyncio.run(c)


# ------------------------------------------------------------------ Wer erstellt?
def test_engines_enthalten_text_ki_und_spezial_ki():
    e = studio.engines()
    assert any(x["id"] == "text_ki" and x["ready"] for x in e["image"])
    assert any(x["id"] == "text_ki" for x in e["video"]) and any(x["id"] == "lokal" for x in e["music"])
    assert {x["id"] for x in e["model3d"]} == {"code", "meshy"}


def test_standard_wird_bevorzugt():
    settings.set("media.image", "text_ki")
    try:
        assert media._order("image")[0] == "text_ki"
        assert media._order("image", "pollinations") == ["pollinations"]  # einmalig anders
    finally:
        settings.set("media.image", "auto")


def test_text_modell_dauerhaft_und_einmalig(monkeypatch):
    monkeypatch.setattr(agent, "_usable", lambda refs: [r for r in refs if r])
    settings.set("media.text_model", "nvidia:nemotron")
    try:
        assert studio.creator_models()[0] == "nvidia:nemotron"
        tok = studio.CREATOR.set("anthropic:claude-sonnet-5-5")
        assert studio.creator_models()[0] == "anthropic:claude-sonnet-5-5"
        studio.CREATOR.reset(tok)
    finally:
        settings.set("media.text_model", "")


def test_model_parameter_gilt_nur_fuer_diesen_auftrag(monkeypatch):
    seen = []

    async def build(request, name="", kind="", emit=None, rounds=3):
        seen.append(studio.CREATOR.get())
        return {"ok": False, "error": "test"}
    monkeypatch.setattr(projekte, "build", build)
    assert "model" in TOOLS["project_build"].parameters["properties"]
    run(TOOLS["project_build"].fn({"request": "x", "model": "gemini:gemini-3-pro"}, None))
    run(TOOLS["project_build"].fn({"request": "x"}, None))
    assert seen == ["gemini:gemini-3-pro", ""]


# ------------------------------------------------------------------ Text-KI zeichnet / animiert
def _browser_ok():
    try:
        import playwright  # noqa: F401
    except ImportError:
        pytest.skip("kein Playwright")


def test_text_ki_zeichnet_bild(monkeypatch):
    _browser_ok()

    async def ask(system, user):
        return '```svg\n<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 200 100" width="200" height="100"><rect width="200" height="100" fill="#123"/><circle cx="100" cy="50" r="30" fill="orange"/></svg>\n```'
    monkeypatch.setattr(studio, "_ask", ask)
    f = run(studio.svg_image("Sonne", 200, 100))
    assert f.read_bytes()[:4] == b"\x89PNG" and f.with_suffix(".svg").exists()


@need_ff
def test_text_ki_animiert_video(monkeypatch):
    _browser_ok()

    async def ask(system, user):
        return ('```html\n<canvas id=c width=1280 height=720></canvas><script>const x=c.getContext("2d");function f(t){x.fillStyle="#123";'
                'x.fillRect(0,0,1280,720);x.fillStyle="orange";x.beginPath();x.arc(200+t/5%900,360,80,0,7);x.fill();requestAnimationFrame(f)}'
                'requestAnimationFrame(f)</script>\n```')
    monkeypatch.setattr(studio, "_ask", ask)
    try:
        f = run(studio.anim_video("Ball rollt", 3, music=False))
    except Exception as e:  # Video-Aufnahme braucht das ffmpeg von Playwright (playwright install chromium)
        if "ms-playwright" in str(e) and "ffmpeg" in str(e):
            pytest.skip("Playwright-ffmpeg nicht installiert")
        raise
    assert f.exists() and 2 <= run(video_info(str(f))).get("seconds", 0) <= 4.5
    assert run(studio._has_video(f))  # wirklich Bild drin, nicht nur Ton
    png = f.with_suffix(".png")
    subprocess.run([FF, "-y", "-loglevel", "error", "-ss", "1.5", "-i", str(f), "-frames:v", "1", str(png)], timeout=60)
    assert png.exists() and png.stat().st_size > 1000


# ------------------------------------------------------------------ Bearbeiten (echt mit ffmpeg)
@pytest.fixture(scope="module")
def clips(tmp_path_factory):
    if not FF:
        pytest.skip("kein ffmpeg")
    d = tmp_path_factory.mktemp("medien")

    def mk(name, *args):
        subprocess.run([FF, "-y", "-loglevel", "error", *args, str(d / name)], check=True, timeout=120)
        return d / name
    return {
        "video": mk("clip.mp4", "-f", "lavfi", "-i", "testsrc=size=640x360:rate=25:duration=4", "-f", "lavfi", "-i", "sine=f=440:d=4",
                    "-shortest", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac"),
        "video2": mk("clip2.mp4", "-f", "lavfi", "-i", "testsrc2=size=320x240:rate=25:duration=2", "-c:v", "libx264", "-pix_fmt", "yuv420p"),
        "bild": mk("bild.png", "-f", "lavfi", "-i", "testsrc=size=400x300:duration=1", "-frames:v", "1"),
        "logo": mk("logo.png", "-f", "lavfi", "-i", "color=c=red:s=100x100:d=1", "-frames:v", "1"),
        "musik": mk("musik.mp3", "-f", "lavfi", "-i", "sine=f=330:d=6"),
        "klick": mk("klick.wav", "-f", "lavfi", "-i", "aevalsrc='if(lt(mod(t\\,0.5)\\,0.03)\\,sin(2*PI*1500*t)\\,0)':s=44100:d=12"),
    }


def dauer(p):
    return run(video_info(str(p))).get("seconds", 0)


@pytest.mark.parametrize("ops,check", [
    ([{"op": "trim", "start": 1, "end": 3}], lambda f: 1.7 < dauer(f) < 2.4),
    ([{"op": "speed", "factor": 2}], lambda f: 1.7 < dauer(f) < 2.4),
    ([{"op": "cut", "start": 1, "end": 2}], lambda f: 2.6 < dauer(f) < 3.4),
    ([{"op": "text", "text": "Hallo „Welt“: 100 %", "pos": "unten", "box": True}, {"op": "filter", "name": "grau"}, {"op": "fade", "in": 0.5, "out": 0.5}],
     lambda f: f.suffix == ".mp4" and 3.5 < dauer(f) < 4.5),
    ([{"op": "crop", "aspect": "9:16"}, {"op": "resize", "height": 640}], lambda f: f.exists()),
    ([{"op": "gif", "fps": 8, "width": 200}], lambda f: f.suffix == ".gif" and f.read_bytes()[:3] == b"GIF"),
    ([{"op": "frame", "time": 1}], lambda f: f.suffix == ".png"),
    ([{"op": "extract_audio"}], lambda f: f.suffix == ".mp3" and dauer(f) > 3),
])
def test_video_bearbeiten(clips, ops, check):
    f = run(studio.edit(clips["video"], ops))
    assert check(f), (ops, f)
    assert clips["video"].exists()  # Original bleibt


def test_musik_drunter_logo_und_zusammenfuegen(clips):
    f = run(studio.edit(clips["video"], [{"op": "music", "file": str(clips["musik"]), "volume": 0.3},
                                          {"op": "overlay", "file": str(clips["logo"]), "pos": "oben-rechts", "scale": 0.15}]))
    assert 3.5 < dauer(f) < 4.6
    f = run(studio.edit(clips["video"], [{"op": "concat", "files": [str(clips["video2"])]}]))  # zweiter Clip ohne Ton, andere Größe
    assert 5.5 < dauer(f) < 6.6


def test_bild_bearbeiten(clips):
    f = run(studio.edit(clips["bild"], [{"op": "rotate", "deg": 90}, {"op": "filter", "name": "sepia"}, {"op": "border", "size": 10},
                                         {"op": "text", "text": "Flexano"}, {"op": "convert", "format": "jpg"}]))
    assert f.suffix == ".jpg" and f.read_bytes()[:2] == b"\xff\xd8"
    f = run(studio.edit(clips["bild"], [{"op": "concat", "files": [str(clips["logo"])], "layout": "nebeneinander"}]))
    assert f.suffix == ".png"


def test_musik_bearbeiten_und_tempo(clips):
    f = run(studio.edit(clips["musik"], [{"op": "trim", "start": 0, "end": 4}, {"op": "pitch", "semitones": 3}, {"op": "volume", "factor": 0.5},
                                          {"op": "fade", "out": 1}, {"op": "concat", "files": [str(clips["musik"])]}]))
    assert 9 < dauer(f) < 11
    info = run(studio.audio_info(clips["klick"]))
    assert info.get("bpm") == 120 and 11 < info["seconds"] < 13


def test_fehler_werden_verstaendlich(clips):
    with pytest.raises(ValueError):
        run(studio.edit(clips["bild"], [{"op": "zaubern"}]))
    with pytest.raises(ValueError):
        run(studio.edit(clips["bild"], [{"op": "trim", "start": 1}]))
    res = run(TOOLS["media_edit"].fn({"path": str(clips["bild"]), "ops": [{"op": "ki", "prompt": "Himmel blau"}]}, None))
    assert "Gemini" in res or "Bearbeiten ging nicht" in res


def test_media_info(clips):
    r = run(TOOLS["media_info"].fn({"path": str(clips["video"])}, None))
    assert "640×360" in r and '"ton": true' in r


# ------------------------------------------------------------------ Schlagzeug
def test_synthesizer_mit_schlagzeug(tmp_path):
    f = tmp_path / "beat.wav"
    media.synth({"bpm": 120, "melody": [{"n": "C4", "d": 1}] * 4, "drums": [{"n": "k h", "d": 0.5}, {"n": "h", "d": 0.5}, {"n": "s h", "d": 0.5}, {"n": "h", "d": 0.5}] * 4}, f)
    with wave.open(str(f)) as w:
        assert w.getnframes() / w.getframerate() > 4


def test_wahl_aus_dem_plus_menue_wird_erzwungen():
    assert studio.directives("Erstelle ein Bild [provider=text_ki] [model=nvidia:nemotron]: Haus") == {"provider": "text_ki", "model": "nvidia:nemotron"}
    tok = studio.FORCE.set({"provider": "text_ki", "mode": "meshy"})
    try:
        assert studio._forced("image_generate", {"prompt": "x"})["provider"] == "text_ki"
        assert "provider" not in studio._forced("music_create", {"prompt": "x"})  # text_ki gibt es für Musik nicht
        assert studio._forced("model3d_create", {"request": "x"})["mode"] == "meshy"
    finally:
        studio.FORCE.reset(tok)


def test_musik_wird_auf_laenge_gebracht():
    song = media.fill_song({"bpm": 120, "melody": [{"n": "C4", "d": 4}] * 2, "drums": [{"n": "k", "d": 1}] * 4}, 20)
    assert sum(x["d"] for x in song["melody"]) >= 40 and sum(x["d"] for x in song["drums"]) >= 40  # 20 s bei 120 BPM = 40 Schläge


@need_ff
def test_musik_genau_so_lang_wie_gewuenscht(tmp_path):
    f = tmp_path / "x.wav"
    media.synth(media.fill_song({"bpm": 120, "melody": [{"n": "C4", "d": 3}] * 5}, 6), f)
    mp3 = run(media._to_mp3(f, 6))
    assert 5.5 < dauer(mp3) < 6.5
