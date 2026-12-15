"""PC-Steuerung unter Windows und macOS (Linux nutzt pc.py direkt).

Gibt None zurück, wenn pc.py die Aktion selbst plattformneutral erledigt (z. B. Bildschirm ansehen).
"""
from __future__ import annotations
from .fehler import swallowed

import asyncio
import json
import time
from pathlib import Path

from . import osapi
from .config import settings

W, M = osapi.IS_WIN, osapi.IS_MAC


async def _t(fn, *a, **k):
    return await asyncio.to_thread(fn, *a, **k)


def _fmt_info(i: dict) -> str:
    b = i.get("battery")
    return (f"## System\n{i['system']} {i['version']} · {i['machine']} · Name: {i['name']}\n"
            f"CPU-Kerne: {i['cpus']} (Auslastung {i['cpu_percent']} %) · RAM: {i['ram_gb']} GB ({i['ram_used_percent']} % belegt)\n"
            f"Speicher: {i['disk_free_gb']} von {i['disk_gb']} GB frei\n"
            f"## Akku\n" + (f"{b['percent']} % · {'am Strom' if b['plugged'] else 'Akku'}" if b else "kein Akku"))


async def act_other(a: dict, ctx=None) -> str | None:
    act_, v = a.get("action", "status"), str(a.get("value") if a.get("value") is not None else "").strip()
    t = a.get("target") or v
    try:
        if act_ in ("devices", "status"):
            parts = [_fmt_info(await _t(osapi.system_info))]
            for title, fn in (("Lautstärke", lambda: f"{osapi.volume_get()} %"), ("WLAN", osapi.wifi_status), ("Drucker", _printers),
                              ("Bildschirme", _monitors)):
                try:
                    parts.append(f"## {title}\n" + str(await _t(fn))[:1500])
                except Exception as e:
                    parts.append(f"## {title}\n– ({e})")
            return "\n\n".join(parts)
        if act_ == "battery":
            b = osapi.battery()
            return f"Akku: {b['percent']} % · {'am Strom' if b['plugged'] else 'läuft auf Akku'}" if b else "Kein Akku gefunden."
        if act_ == "volume":
            if v in ("mute", "stumm", "aus"):
                await _t(osapi.volume_set, mute=True)
            elif v in ("unmute", "an", "laut"):
                await _t(osapi.volume_set, mute=False)
            elif v.lstrip("+-").isdigit():
                cur = await _t(osapi.volume_get) or 50
                await _t(osapi.volume_set, pct=cur + int(v) if v[0] in "+-" else int(v))
            return f"Lautstärke: {await _t(osapi.volume_get)} %"
        if act_ == "mic":
            if M:
                if v.isdigit():
                    await _t(osapi.osa, f"set volume input volume {int(v)}")
                elif v in ("mute", "aus", "stumm"):
                    await _t(osapi.osa, "set volume input volume 0")
                return "Mikrofon: " + await _t(osapi.osa, "input volume of (get volume settings)") + " %"
            osapi.nope("Mikrofon-Lautstärke")
        if act_ in ("audio_outputs", "audio_output", "bluetooth", "bluetooth_status", "bluetooth_list", "settings_get", "settings_set", "monitor_set"):
            if M and act_ in ("settings_get", "settings_set"):
                return await _t(osapi.run, ["defaults", "read" if act_ == "settings_get" else "write", *v.split()]) or "Erledigt."
            osapi.nope({"audio_outputs": "Audio-Ausgänge auflisten", "audio_output": "Audio-Ausgang wechseln", "monitor_set": "Bildschirm einstellen",
                        "settings_get": "Systemeinstellungen lesen", "settings_set": "Systemeinstellungen ändern"}.get(act_, "Bluetooth steuern")
                       + " – öffne dafür die Einstellungen")
        if act_ == "brightness":
            if W:
                if v.lstrip("+-").isdigit():
                    cur = int(await _t(osapi.ps, "(Get-CimInstance -Namespace root/WMI -ClassName WmiMonitorBrightness).CurrentBrightness") or 50)
                    val = max(1, min(100, cur + int(v) if v[0] in "+-" else int(v)))
                    await _t(osapi.ps, f"(Get-CimInstance -Namespace root/WMI -ClassName WmiMonitorBrightnessMethods) | Invoke-CimMethod -MethodName WmiSetBrightness -Arguments @{{Timeout=0;Brightness={val}}}")
                return "Helligkeit: " + await _t(osapi.ps, "(Get-CimInstance -Namespace root/WMI -ClassName WmiMonitorBrightness).CurrentBrightness") + " %"
            if osapi.has("brightness") and v.isdigit():
                await _t(osapi.run, ["brightness", str(int(v) / 100)])
                return f"Helligkeit: {v} %"
            osapi.nope("Helligkeit (auf dem Mac: „brew install brightness“)")
        if act_ == "wifi_status":
            return await _t(osapi.wifi_status)
        if act_ == "wifi_list":
            return await _t(osapi.wifi_list)
        if act_ == "wifi":
            if v in ("on", "an", "off", "aus"):
                await _t(osapi.wifi_power, v in ("on", "an"))
                return f"WLAN {'an' if v in ('on', 'an') else 'aus'}."
            await _t(osapi.wifi_connect, t, a.get("text") or "")
            return f"Verbinde mit {t} …"
        if act_ == "monitors":
            return await _t(_monitors)
        if act_ == "lock":
            await _t(osapi.lock)
            return "Bildschirm gesperrt."
        if act_ == "power":
            what = {"suspend": "sleep", "ruhezustand": "sleep", "reboot": "restart", "neustart": "restart", "shutdown": "shutdown",
                    "ausschalten": "shutdown", "logout": "logout", "screen_off": "screen_off"}.get(v)
            if not what:
                return "value: suspend, reboot, shutdown, logout oder screen_off"
            asyncio.get_running_loop().call_later(3, lambda: asyncio.ensure_future(_t(osapi.power, what)))
            return f"Wird in 3 Sekunden ausgeführt: {v}"
        if act_ == "windows":
            return "\n".join(await _t(osapi.windows)) or "keine Fenster"
        if act_ == "focus":
            await _t(osapi.window_focus, t)
            return f"„{t}“ ist vorne."
        if act_ == "close_window":
            await _t(osapi.window_close, t)
            return f"„{t}“ geschlossen."
        if act_ in ("maximize", "minimize"):
            osapi.nope("Fenster maximieren/minimieren")
        if act_ == "processes":
            rows = await _t(osapi.processes, 15)
            return "PID   CPU%  RAM%  Name\n" + "\n".join(f"{r['pid']:<6}{r['cpu']:<6}{r['mem']:<6}{r['name']}" for r in rows)
        if act_ == "kill":
            n = await _t(osapi.kill, int(t) if str(t).isdigit() else None, "" if str(t).isdigit() else t)
            return f"{n} Programm(e) beendet." if n else "Nichts gefunden."
        if act_ in ("click", "double", "move", "scroll"):
            amount = int(a.get("amount") or 3)
            kind = "scroll_up" if act_ == "scroll" and v == "up" else act_
            btn = {1: "left", 2: "middle", 3: "right"}.get(int(a.get("button") or 1), "left")
            pos = await _t(osapi.mouse, kind, a.get("x"), a.get("y"), btn, amount)
            return f"Maus bei {int(pos[0])},{int(pos[1])} – {act_} ausgeführt."
        if act_ == "type":
            await _t(osapi.type_text, a.get("text") or v)
            return "Getippt."
        if act_ == "key":
            await _t(osapi.key_combo, v or a.get("text", ""))
            return f"Taste gedrückt: {v}"
        if act_ == "media":
            await _t(osapi.key_combo, {"next": "next", "prev": "prev"}.get(v, "playpause"))
            return f"Medien-Taste: {v or 'play/pause'}"
        if act_ == "camera":
            return await _camera(v, ctx)
        if act_ == "record":
            return await _record(v)
        if act_ == "printers":
            return await _t(_printers) or "Keine Drucker eingerichtet."
        if act_ == "print":
            from .tools import _path
            p = str(_path(t))
            if W:
                await _t(osapi.ps, f"Start-Process -FilePath '{p}' -Verb Print")
            else:
                await _t(osapi.run, ["lp", p])
            return "An den Drucker geschickt."
        if act_ == "install":
            pkg = v or a.get("target", "")
            if W:
                return await _t(osapi.run, ["winget", "install", "-e", "--accept-package-agreements", "--accept-source-agreements", pkg], 900)
            if osapi.has("brew"):
                return await _t(osapi.run, ["brew", "install", pkg], 900)
            osapi.nope("Software installieren (Homebrew fehlt: https://brew.sh)")
        if act_ == "admin" and W:
            osapi.nope("Admin-Befehle (unter Windows bitte selbst „Als Administrator ausführen“)")
    except osapi.Unsupported as e:
        return f"⚠️ {e}"
    except Exception as e:
        return f"Ging nicht: {e}"
    return None  # look, screenshot, admin (macOS: sudo wie Linux) → pc.py


def _printers() -> str:
    if W:
        return osapi.ps("Get-Printer | Select-Object Name,Default,PrinterStatus | Format-Table -AutoSize | Out-String -Width 200")
    return osapi.run(["lpstat", "-p", "-d"])


def _monitors() -> str:
    if W:
        return osapi.ps("Get-CimInstance Win32_VideoController | ForEach-Object { \"$($_.Name): $($_.CurrentHorizontalResolution)x$($_.CurrentVerticalResolution)\" }")
    out = json.loads(osapi.run(["system_profiler", "-json", "SPDisplaysDataType"], timeout=30))
    rows = []
    for gpu in out.get("SPDisplaysDataType", []):
        for d in gpu.get("spdisplays_ndrvs", []):
            rows.append(f"{d.get('_name', '?')}: {d.get('_spdisplays_resolution', d.get('spdisplays_resolution', '?'))}")
    return "\n".join(rows) or "keine Angaben"


def _dshow_devices(kind: str) -> list[str]:
    """Windows: Namen der Kameras („video“) oder Mikrofone („audio“) für ffmpeg."""
    import re
    import subprocess
    from .features import ffmpeg_exe
    p = subprocess.run([ffmpeg_exe(), "-hide_banner", "-list_devices", "true", "-f", "dshow", "-i", "dummy"], capture_output=True, text=True,
                       encoding="utf-8", errors="replace", **osapi.hidden())
    return re.findall(r'"([^"]+)"\s*\(' + kind + r'\)', p.stderr)


async def _camera(v: str, ctx) -> str:
    from .features import ffmpeg_exe
    d = Path(settings.get("tools.workdir")) / "kamera"
    d.mkdir(parents=True, exist_ok=True)
    f = d / f"foto_{int(time.time())}.jpg"
    if W:
        cams = v and [v] or await _t(_dshow_devices, "video")
        if not cams:
            return "Keine Kamera gefunden."
        src = ["-f", "dshow", "-i", f"video={cams[0]}"]
    else:
        src = ["-f", "avfoundation", "-framerate", "30", "-i", v or "0"]
    await _t(osapi.run, [ffmpeg_exe(), "-y", "-loglevel", "error", *src, "-frames:v", "1", str(f)], 25)
    if not f.exists():
        return "Kamera konnte kein Foto machen (Kamera-Zugriff in den Systemeinstellungen erlauben?)."
    try:
        from . import viewer
        await viewer.show({"path": str(f), "title": "Kamera-Foto"}, ctx)
    except Exception:
        swallowed()
    return f"Foto gespeichert und gezeigt: {f}"


async def _record(v: str) -> str:
    from .features import ffmpeg_exe
    secs = max(1, min(120, int(v or 5)))
    f = Path(settings.get("tools.workdir")) / f"aufnahme_{int(time.time())}.wav"
    if W:
        mics = await _t(_dshow_devices, "audio")
        if not mics:
            return "Kein Mikrofon gefunden."
        src = ["-f", "dshow", "-i", f"audio={mics[0]}"]
    else:
        src = ["-f", "avfoundation", "-i", ":0"]
    await _t(osapi.run, [ffmpeg_exe(), "-y", "-loglevel", "error", *src, "-t", str(secs), "-ac", "1", "-ar", "16000", str(f)], secs + 15)
    from . import voice
    try:
        text = await voice.stt(f.read_bytes(), f.name)
    except Exception as e:
        text = f"(Erkennung ging nicht: {e})"
    return f"Aufnahme {secs}s gespeichert: {f}\nErkannter Text: {text}"
