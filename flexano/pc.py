"""Der komplette PC: Geräte, Ton, Helligkeit, WLAN, Bluetooth, Fenster, Programme, Maus & Tastatur, Bildschirm ansehen,
Kamera, Mikrofon, Drucker, Energie, Systemeinstellungen, Software installieren, Admin-Befehle (sudo über den Tresor)."""
from __future__ import annotations
from .fehler import swallowed

import asyncio
import base64
import os
import re
import shutil
import time
from pathlib import Path

from . import osapi
from .config import settings

SAFE = {"devices", "status", "volume", "mic", "audio_outputs", "brightness", "wifi_status", "wifi_list", "bluetooth_status", "bluetooth_list",
        "windows", "focus", "processes", "look", "screenshot", "media", "battery", "settings_get", "monitors", "lock", "printers"}


def approval(a: dict) -> str | None:
    act = a.get("action", "")
    if act in SAFE:
        return None
    what = {"click": "Maus klicken", "move": "Maus bewegen", "type": "Text tippen", "key": "Tasten drücken", "scroll": "scrollen",
            "close_window": "Fenster schließen", "kill": "Programm beenden", "wifi": "WLAN schalten/verbinden", "bluetooth": "Bluetooth schalten/verbinden",
            "power": "Energie (Ruhezustand/Neustart/Ausschalten)", "camera": "Kamera-Foto aufnehmen", "record": "Mikrofon aufnehmen",
            "print": "Drucken", "settings_set": "Systemeinstellung ändern", "install": "Software installieren", "admin": "Admin-Befehl (sudo)",
            "audio_output": "Audio-Ausgabe wechseln", "monitor_set": "Bildschirm-Einstellung ändern"}.get(act, act)
    detail = a.get("value") or a.get("text") or a.get("target") or ""
    return f"PC: {what} {str(detail)[:200]}".strip()


async def run(*args, inp: bytes | None = None, timeout: int = 60, shell: bool = False) -> tuple[int, str]:
    if shell:
        p = await asyncio.create_subprocess_shell(args[0], stdin=asyncio.subprocess.PIPE if inp else asyncio.subprocess.DEVNULL,
                                                  stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT)
    else:
        p = await asyncio.create_subprocess_exec(*args, stdin=asyncio.subprocess.PIPE if inp else asyncio.subprocess.DEVNULL,
                                                 stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT)
    try:
        out, _ = await asyncio.wait_for(p.communicate(inp), timeout)
    except asyncio.TimeoutError:
        p.kill()
        return 124, "Zeitlimit überschritten"
    return p.returncode, out.decode("utf-8", "replace").strip()


async def sh(cmd: str, timeout: int = 60) -> str:
    return (await run(cmd, shell=True, timeout=timeout))[1]


def has(t: str) -> bool:
    return bool(shutil.which(t))


# ------------------------------------------------------------------ Admin (sudo) über den Tresor
def admin_secret_name() -> str:
    return settings.get("access.sudo_secret") or "Admin-Passwort"


def admin_password() -> str | None:
    from . import vault
    return vault._value(admin_secret_name())


async def admin(cmd: str, timeout: int = 900) -> str:
    pw = admin_password()
    if pw is None:
        return (f"Für Admin-Befehle brauche ich dein PC-Passwort. Bitte den Nutzer mit secret_request (name='{admin_secret_name()}', "
                "kind='passwort', why='für Installationen und Systemänderungen') darum – ich sehe es nie, es kommt in den Tresor.")
    cmd = re.sub(r"^\s*sudo\s+", "", cmd)
    code, out = await run("sudo", "-S", "-p", "", "bash", "-c", cmd, inp=(pw + "\n").encode(), timeout=timeout)
    from . import vault
    out = vault.scrub(out)
    if "incorrect password" in out.lower() or "falsches passwort" in out.lower() or "sorry, try again" in out.lower():
        return "Das Admin-Passwort im Tresor stimmt nicht. Bitte den Nutzer, es im Tresor zu ersetzen."
    return f"[Exit-Code {code}]\n{out[-6000:]}"


# ------------------------------------------------------------------ Maus & Tastatur (XTEST, ohne Zusatzprogramme)
KEYS = {"enter": "Return", "return": "Return", "esc": "Escape", "escape": "Escape", "tab": "Tab", "space": "space", "leertaste": "space",
        "backspace": "BackSpace", "entf": "Delete", "delete": "Delete", "up": "Up", "down": "Down", "left": "Left", "right": "Right",
        "home": "Home", "end": "End", "pageup": "Prior", "pagedown": "Next", "ctrl": "Control_L", "strg": "Control_L", "alt": "Alt_L",
        "shift": "Shift_L", "super": "Super_L", "win": "Super_L", "altgr": "ISO_Level3_Shift",
        "play": "XF86AudioPlay", "pause": "XF86AudioPlay", "next": "XF86AudioNext", "prev": "XF86AudioPrev", "stop": "XF86AudioStop",
        "mute": "XF86AudioMute", "volup": "XF86AudioRaiseVolume", "voldown": "XF86AudioLowerVolume", "print": "Print"}


def _x():
    from Xlib import display
    return display.Display()


def _press_combo(combo: str):
    from Xlib import X, XK
    from Xlib.ext import xtest
    d = _x()
    names = [KEYS.get(k.strip().lower(), k.strip()) for k in combo.replace(" ", "").split("+")]
    if any(len(n) == 1 and n.isupper() for n in names[-1:]):
        names = names[:-1] + ["Shift_L", names[-1].lower()]
    codes = []
    for n in names:
        ks = XK.string_to_keysym(n) or XK.string_to_keysym(n.lower())
        kc = d.keysym_to_keycode(ks)
        if not kc:
            raise ValueError(f"Taste unbekannt: {n}")
        codes.append(kc)
    for c in codes:
        xtest.fake_input(d, X.KeyPress, c)
    for c in reversed(codes):
        xtest.fake_input(d, X.KeyRelease, c)
    d.sync()


def _type(text: str):
    """Tippt beliebigen Text – unabhängig von der Tastaturbelegung: jedes Zeichen wird kurz auf eine freie Reserve-Taste gelegt."""
    from Xlib import X, XK
    from Xlib.ext import xtest
    d = _x()
    lo, hi = d.display.info.min_keycode, d.display.info.max_keycode
    mapping = d.get_keyboard_mapping(lo, hi - lo + 1)
    spare = next((lo + i for i in range(len(mapping) - 1, -1, -1) if not any(mapping[i])), 0)
    if not spare:
        raise RuntimeError("keine freie Taste zum Tippen gefunden")
    width = len(mapping[0])
    # Zeichen, die in allen Tastatur-Gruppen auf derselben Taste liegen, direkt tippen (schnell & zuverlässig)
    direct = {}
    for i, syms in enumerate(mapping):
        for idx in (0, 1):
            ks0 = syms[idx] if idx < len(syms) else 0
            if not ks0 or ks0 in direct:
                continue
            others = [syms[j] for j in range(idx + 2, len(syms), 2) if j < 4]
            if all(o in (0, ks0) for o in others):
                direct[ks0] = (lo + i, idx == 1)
    shift_kc = d.keysym_to_keycode(XK.string_to_keysym("Shift_L"))
    try:
        for ch in text:
            if ch == "\n":
                _press_combo("Return")
                continue
            if ch == "\t":
                _press_combo("Tab")
                continue
            ks = XK.string_to_keysym(ch) if ch.isascii() and ch.isalnum() else 0
            if not ks:
                ks = ord(ch) if ord(ch) < 0x100 else 0x01000000 | ord(ch)
            if ks in direct:
                kc, sh = direct[ks]
                if sh:
                    xtest.fake_input(d, X.KeyPress, shift_kc)
                xtest.fake_input(d, X.KeyPress, kc)
                xtest.fake_input(d, X.KeyRelease, kc)
                if sh:
                    xtest.fake_input(d, X.KeyRelease, shift_kc)
                d.sync()
                time.sleep(0.015)
                continue
            d.change_keyboard_mapping(spare, [(ks,) * width])
            d.sync()
            time.sleep(0.05)  # Programme wie Firefox brauchen kurz, um die neue Belegung zu übernehmen
            xtest.fake_input(d, X.KeyPress, spare)
            xtest.fake_input(d, X.KeyRelease, spare)
            d.sync()
            time.sleep(0.05)
    finally:
        d.change_keyboard_mapping(spare, [(0,) * width])
        d.sync()


def _mouse(action: str, x=None, y=None, button: int = 1, amount: int = 3):
    from Xlib import X
    from Xlib.ext import xtest
    d = _x()
    if x is not None and y is not None:
        xtest.fake_input(d, X.MotionNotify, x=int(x), y=int(y))
        d.sync()
        time.sleep(0.05)
    if action in ("click", "double"):
        for _ in range(2 if action == "double" else 1):
            xtest.fake_input(d, X.ButtonPress, button)
            xtest.fake_input(d, X.ButtonRelease, button)
            d.sync()
            time.sleep(0.06)
    if action == "scroll":
        b = 4 if amount > 0 else 5
        for _ in range(abs(amount)):
            xtest.fake_input(d, X.ButtonPress, b)
            xtest.fake_input(d, X.ButtonRelease, b)
            d.sync()
    p = d.screen().root.query_pointer()
    return p.root_x, p.root_y


def screen_size() -> tuple[int, int]:
    if not osapi.IS_LINUX:
        return osapi.screen_size()
    s = _x().screen()
    return s.width_in_pixels, s.height_in_pixels


async def screenshot() -> Path:
    d = Path(settings.get("tools.workdir")) / "bildschirm"
    d.mkdir(parents=True, exist_ok=True)
    f = d / f"bildschirm_{int(time.time())}.png"
    if not osapi.IS_LINUX:
        await asyncio.to_thread(osapi.screenshot, str(f))
        return f
    for cmd in (["gnome-screenshot", "-f", str(f)], ["scrot", str(f)], ["import", "-window", "root", str(f)]):
        if has(cmd[0]):
            await run(*cmd, timeout=20)
            if f.exists():
                return f
    from .features import ffmpeg_exe
    w, h = screen_size()
    await run(ffmpeg_exe(), "-y", "-loglevel", "error", "-f", "x11grab", "-video_size", f"{w}x{h}", "-i", os.environ.get("DISPLAY", ":0"), "-frames:v", "1", str(f))
    return f


# ------------------------------------------------------------------ Das Werkzeug
async def act(a: dict, ctx=None) -> str:
    if not osapi.IS_LINUX:  # Windows/macOS: eigener Weg, gemeinsame Teile (Bildschirm ansehen) laufen unten weiter
        from .pc_other import act_other
        r = await act_other(a, ctx)
        if r is not None:
            return r
    act_, v = a.get("action", "status"), str(a.get("value") if a.get("value") is not None else "").strip()
    if act_ in ("devices", "status"):
        parts = []
        parts.append("## System\n" + await sh("hostnamectl 2>/dev/null | grep -E 'Operating|Kernel|Hardware' ; echo; nproc | sed 's/^/CPU-Kerne: /'; free -h | head -2"))
        parts.append("## Akku\n" + await sh("upower -i $(upower -e | grep BAT | head -1) 2>/dev/null | grep -E 'state|percentage|time to' || echo 'kein Akku'"))
        parts.append("## Temperaturen\n" + (await sh("sensors 2>/dev/null | grep -E '°C' | head -6") or "-"))
        parts.append("## Bildschirme\n" + await sh("xrandr --query | grep ' connected'"))
        parts.append("## Ton-Ausgänge\n" + await sh("pactl list short sinks") + "\nStandard: " + await sh("pactl get-default-sink"))
        parts.append("## Mikrofone\n" + await sh("pactl list short sources | grep -v monitor"))
        parts.append("## Kameras\n" + (await sh("ls /dev/video* 2>/dev/null; cat /sys/class/video4linux/*/name 2>/dev/null") or "keine"))
        parts.append("## USB-Geräte\n" + await sh("lsusb | grep -v 'root hub'"))
        parts.append("## Laufwerke\n" + await sh("lsblk -o NAME,SIZE,TYPE,MOUNTPOINT,MODEL -e7 | head -20"))
        parts.append("## Netzwerk\n" + await sh("nmcli -t -f DEVICE,TYPE,STATE,CONNECTION device | head -10"))
        parts.append("## Bluetooth\n" + await sh("bluetoothctl show 2>/dev/null | grep -E 'Powered|Name' ; bluetoothctl devices Connected 2>/dev/null"))
        parts.append("## Drucker\n" + (await sh("lpstat -p -d 2>/dev/null") or "keine eingerichtet"))
        return "\n\n".join(parts)
    if act_ == "battery":
        return await sh("upower -i $(upower -e | grep BAT | head -1) 2>/dev/null | grep -E 'state|percentage|time to|energy-rate' || echo 'kein Akku'")
    if act_ == "volume":
        from .tools import t_desktop
        return await t_desktop({"action": "volume", "value": v}, ctx)
    if act_ == "mic":
        src = "@DEFAULT_SOURCE@"
        if v in ("mute", "aus", "stumm"):
            await run("pactl", "set-source-mute", src, "1")
        elif v in ("unmute", "an"):
            await run("pactl", "set-source-mute", src, "0")
        elif v.lstrip("+-").isdigit():
            await run("pactl", "set-source-volume", src, f"{v}%")
        return "Mikrofon: " + await sh("pactl get-source-volume @DEFAULT_SOURCE@ | grep -o '[0-9]*%' | head -1; pactl get-source-mute @DEFAULT_SOURCE@")
    if act_ == "audio_outputs":
        return await sh("pactl list short sinks") + "\nStandard: " + await sh("pactl get-default-sink")
    if act_ == "audio_output":
        await run("pactl", "set-default-sink", v)
        return "Ausgabe jetzt: " + await sh("pactl get-default-sink")
    if act_ == "brightness":
        base = ["gdbus", "call", "--session", "--dest", "org.cinnamon.SettingsDaemon.Power", "--object-path", "/org/cinnamon/SettingsDaemon/Power"]
        if v:
            if v.lstrip("+-").isdigit() and v[0] in "+-":
                cur = int((re.search(r"(\d+)", (await run(*base, "--method", "org.cinnamon.SettingsDaemon.Power.Screen.GetPercentage"))[1]) or [0, 50])[1])
                v = str(max(1, min(100, cur + int(v))))
            code, out = await run(*base, "--method", "org.cinnamon.SettingsDaemon.Power.Screen.SetPercentage", str(int(v)))
            if code:
                mon = (await sh("xrandr --query | grep ' connected' | head -1 | cut -d' ' -f1"))
                await run("xrandr", "--output", mon, "--brightness", str(max(0.2, int(v) / 100)))
        out = (await run(*base, "--method", "org.cinnamon.SettingsDaemon.Power.Screen.GetPercentage"))[1]
        m = re.search(r"(\d+)", out)
        return f"Helligkeit: {m.group(1) if m else '?'} %"
    if act_ == "wifi_status":
        return await sh("LC_ALL=C nmcli radio wifi; LC_ALL=C nmcli -t -f ACTIVE,SSID,SIGNAL dev wifi | grep '^yes' | sed 's/^yes:/verbunden mit: /' || echo 'nicht verbunden'")
    if act_ == "wifi_list":
        return await sh("nmcli -f SSID,SIGNAL,SECURITY,IN-USE dev wifi list --rescan yes | head -25", timeout=30)
    if act_ == "wifi":
        if v in ("on", "an", "off", "aus"):
            return await sh(f"nmcli radio wifi {'on' if v in ('on', 'an') else 'off'}; nmcli radio wifi")
        ssid, pw = a.get("target") or v, a.get("text") or ""
        return await sh(f"nmcli dev wifi connect {shlex_q(ssid)}" + (f" password {shlex_q(pw)}" if pw else ""), timeout=45)
    if act_ == "bluetooth_status":
        return await sh("bluetoothctl show | grep -E 'Powered|Discoverable|Name'; echo Verbunden:; bluetoothctl devices Connected")
    if act_ == "bluetooth_list":
        await run("bluetoothctl", "--timeout", "8", "scan", "on", timeout=15)
        return await sh("bluetoothctl devices")
    if act_ == "bluetooth":
        if v in ("on", "an", "off", "aus"):
            on = v in ("on", "an")
            if on:
                await run("rfkill", "unblock", "bluetooth")
            return await sh(f"bluetoothctl power {'on' if on else 'off'}")
        mac, cmd = a.get("target") or "", v or "connect"
        if not re.match(r"^[0-9A-F:]{17}$", mac, re.I):
            devs = await sh("bluetoothctl devices")
            m = next((ln.split()[1] for ln in devs.splitlines() if mac.lower() in ln.lower()), "")
            mac = m or mac
        return await sh(f"bluetoothctl {cmd} {mac}", timeout=30)
    if act_ == "monitors":
        return await sh("xrandr --query | grep -E ' connected|\\*'")
    if act_ == "monitor_set":
        return await sh(f"xrandr {v}")
    if act_ == "lock":
        return await sh("cinnamon-screensaver-command -l 2>/dev/null || loginctl lock-session || xdg-screensaver lock") or "Bildschirm gesperrt."
    if act_ == "power":
        cmd = {"suspend": "systemctl suspend", "ruhezustand": "systemctl suspend", "reboot": "systemctl reboot", "neustart": "systemctl reboot",
               "shutdown": "systemctl poweroff", "ausschalten": "systemctl poweroff", "logout": "cinnamon-session-quit --logout --no-prompt",
               "screen_off": "xset dpms force off"}.get(v)
        if not cmd:
            return "value: suspend, reboot, shutdown, logout oder screen_off"
        asyncio.get_running_loop().call_later(3, lambda: asyncio.ensure_future(sh(cmd)))
        return f"Wird in 3 Sekunden ausgeführt: {v}"
    if act_ == "windows":
        return await sh("wmctrl -lx | awk '{$2=\"\"; $4=\"\"; print}'") or "keine Fenster"
    if act_ in ("focus", "close_window", "maximize", "minimize"):
        t = a.get("target") or v
        cmd = {"focus": f"wmctrl -a {shlex_q(t)}", "close_window": f"wmctrl -c {shlex_q(t)}",
               "maximize": f"wmctrl -r {shlex_q(t)} -b add,maximized_vert,maximized_horz", "minimize": f"wmctrl -r {shlex_q(t)} -b add,hidden"}[act_]
        code, out = await run(cmd, shell=True)
        return out or ("Erledigt." if code == 0 else f"Fenster „{t}“ nicht gefunden – erst action=windows ansehen.")
    if act_ == "processes":
        return await sh("ps -eo pid,comm,%cpu,%mem --sort=-%cpu | head -15")
    if act_ == "kill":
        t = a.get("target") or v
        return await sh(f"kill {t}" if t.isdigit() else f"pkill -f -- {shlex_q(t)} && echo beendet || echo 'nichts gefunden'")
    if act_ in ("click", "double", "move", "scroll"):
        x, y = a.get("x"), a.get("y")
        pos = await asyncio.to_thread(_mouse, act_, x, y, int(a.get("button") or 1), int(a.get("amount") or (3 if act_ == "scroll" else 0)) * (-1 if v == "down" else 1))
        return f"Maus bei {pos[0]},{pos[1]} – {act_} ausgeführt."
    if act_ == "type":
        await asyncio.to_thread(_type, a.get("text") or v)
        return "Getippt."
    if act_ == "key":
        await asyncio.to_thread(_press_combo, v or a.get("text", ""))
        return f"Taste gedrückt: {v}"
    if act_ == "media":
        await asyncio.to_thread(_press_combo, {"play": "play", "pause": "play", "next": "next", "prev": "prev", "stop": "stop"}.get(v, "play"))
        return f"Medien-Taste: {v or 'play/pause'}"
    if act_ in ("look", "screenshot"):
        f = await screenshot()
        w, h = screen_size()
        if act_ == "screenshot":
            try:
                from . import viewer
                await viewer.show({"path": str(f), "title": "Bildschirm"}, ctx)
            except Exception:
                swallowed()
            return f"Bildschirmfoto: {f} ({w}x{h})"
        from .features import describe_images
        q = (a.get("text") or "") + (f"\nDer Bildschirm ist {w}x{h} Pixel groß. Nenne für die wichtigen Fenster, Knöpfe und Felder ungefähre "
                                     "Mittelpunkt-Koordinaten als (x, y) in Pixeln, damit man sie anklicken kann.")
        desc = await describe_images([{"mime": "image/png", "data": base64.b64encode(f.read_bytes()).decode()}], q)
        return f"Bildschirm ({w}x{h}):\n{desc}"
    if act_ == "camera":
        from .features import ffmpeg_exe
        d = Path(settings.get("tools.workdir")) / "kamera"
        d.mkdir(parents=True, exist_ok=True)
        f = d / f"foto_{int(time.time())}.jpg"
        await run(ffmpeg_exe(), "-y", "-loglevel", "error", "-f", "v4l2", "-video_size", "1280x720", "-i", v or "/dev/video0", "-frames:v", "1", str(f), timeout=20)
        if not f.exists():
            return "Kamera konnte kein Foto machen."
        try:
            from . import viewer
            await viewer.show({"path": str(f), "title": "Kamera-Foto"}, ctx)
        except Exception:
            swallowed()
        return f"Foto gespeichert und gezeigt: {f}"
    if act_ == "record":
        secs = max(1, min(120, int(v or 5)))
        f = Path(settings.get("tools.workdir")) / f"aufnahme_{int(time.time())}.wav"
        await run("arecord", "-q", "-d", str(secs), "-f", "S16_LE", "-r", "16000", "-c", "1", str(f), timeout=secs + 10)
        from . import voice
        try:
            text = await voice.stt(f.read_bytes(), f.name)
        except Exception as e:
            text = f"(Erkennung ging nicht: {e})"
        return f"Aufnahme {secs}s gespeichert: {f}\nErkannter Text: {text}"
    if act_ == "printers":
        return await sh("lpstat -p -d 2>/dev/null") or "Keine Drucker eingerichtet."
    if act_ == "print":
        from .tools import _path
        p = _path(a.get("target") or v)
        return await sh(f"lp {shlex_q(str(p))}")
    if act_ == "settings_get":
        return await sh(f"gsettings get {v}" if v else "gsettings list-schemas | grep -E 'cinnamon|gnome.desktop' | head -40")
    if act_ == "settings_set":
        return await sh(f"gsettings set {v}") or "Gesetzt."
    if act_ == "install":
        pkg = v or a.get("target", "")
        if a.get("text") == "flatpak" or pkg.count(".") >= 2:
            return await sh(f"flatpak install -y --user flathub {shlex_q(pkg)}", timeout=900)
        return await admin(f"DEBIAN_FRONTEND=noninteractive apt-get install -y {pkg}")
    if act_ == "admin":
        return await admin(a.get("text") or v)
    return "Unbekannte Aktion."


def shlex_q(s: str) -> str:
    import shlex
    return shlex.quote(str(s))
