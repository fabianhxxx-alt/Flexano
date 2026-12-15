"""Grundfähigkeiten, die jeder gute Assistent hat: Heimnetz/WLAN, SSH, Fire TV & Android (ADB), beliebige Web-Schnittstellen.

Bewusst schlank: nur Standardbibliothek + httpx/psutil (sind schon da). Was größer ist, kommt erst bei Bedarf – nach Rückfrage:
• SSH  → Python-Paket „asyncssh“ (~1 MB)
• ADB  → offizielle Google „platform-tools“ (~8 MB, Prüfsumme wird kontrolliert)
"""
from __future__ import annotations
from .fehler import swallowed

import asyncio
import hashlib
import ipaddress
import json
import re
import shlex
import shutil
import socket
import sys
import time
from pathlib import Path

from . import osapi, store
from .config import DATA, settings
from .tools import S, tool

TOOLS_DIR = DATA / "tools"
ADB_DIR = TOOLS_DIR / "platform-tools"
KNOWN_HOSTS = DATA / "ssh_known_hosts"


async def _run(*cmd, timeout: float = 20, binary: bool = False):
    """Programm unsichtbar starten → (Rückgabecode, Ausgabe)."""
    proc = await asyncio.create_subprocess_exec(*cmd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT,
                                                stdin=asyncio.subprocess.DEVNULL, **osapi.hidden())
    try:
        out, _ = await asyncio.wait_for(proc.communicate(), timeout)
    except asyncio.TimeoutError:
        proc.kill()
        return -1, (b"" if binary else f"(nach {int(timeout)} s abgebrochen)")
    if binary:
        return proc.returncode, out
    enc = "oem" if osapi.IS_WIN else "utf-8"
    try:
        txt = out.decode(enc, "replace")
    except LookupError:
        txt = out.decode("utf-8", "replace")
    return proc.returncode, txt.replace("\r\n", "\n").strip()


def _cut(txt: str, n: int = 8000) -> str:
    return txt if len(txt) <= n else txt[:n] + f"\n… ({len(txt) - n} Zeichen gekürzt)"


async def _ask(ctx, key: str, reason: str, args: dict | None = None) -> bool:
    return bool(getattr(ctx, "approve", None)) and bool(await ctx.approve(key, reason, args or {}))


# ================================================================== Netzwerk / WLAN
def own_ip() -> str:
    """Die eigene Adresse im Heimnetz (es wird dabei nichts gesendet)."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("192.0.2.1", 9))
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()


def own_network(ip: str = "") -> ipaddress.IPv4Network | None:
    ip = ip or own_ip()
    try:
        import psutil
        for addrs in psutil.net_if_addrs().values():
            for a in addrs:
                if a.family == socket.AF_INET and a.address == ip and a.netmask:
                    net = ipaddress.ip_network(f"{ip}/{a.netmask}", strict=False)
                    # große Netze nicht komplett absuchen – nur die eigene /24-Nachbarschaft
                    return net if net.prefixlen >= 22 else ipaddress.ip_network(f"{ip}/24", strict=False)
    except Exception:
        swallowed()
    return ipaddress.ip_network(f"{ip}/24", strict=False) if not ip.startswith("127.") else None


async def gateway() -> str:
    if osapi.IS_WIN:
        _, out = await _run("route", "print", "-4", "0.0.0.0")
        m = re.search(r"^\s*0\.0\.0\.0\s+0\.0\.0\.0\s+(\d+\.\d+\.\d+\.\d+)", out, re.M)
    elif sys.platform == "darwin":
        _, out = await _run("route", "-n", "get", "default")
        m = re.search(r"gateway:\s*(\S+)", out)
    else:
        _, out = await _run("ip", "route", "show", "default")
        m = re.search(r"default via (\S+)", out)
    return m.group(1) if m else ""


async def arp_table() -> dict[str, str]:
    """IP → MAC aller Geräte, die der PC zuletzt im Netz gesehen hat."""
    if osapi.IS_WIN:
        _, out = await _run("arp", "-a")
        pairs = re.findall(r"(\d+\.\d+\.\d+\.\d+)\s+([0-9a-fA-F]{2}(?:-[0-9a-fA-F]{2}){5})", out)
    elif sys.platform == "darwin":
        _, out = await _run("arp", "-an")
        pairs = re.findall(r"\((\d+\.\d+\.\d+\.\d+)\) at ([0-9a-fA-F:]{11,17})", out)
    else:
        _, out = await _run("ip", "neigh")
        pairs = re.findall(r"(\d+\.\d+\.\d+\.\d+) .*?lladdr ([0-9a-fA-F:]{17})", out)
    res = {}
    for ip, mac in pairs:
        mac = mac.lower().replace("-", ":")
        first = int(ip.split(".")[0])
        if mac in ("ff:ff:ff:ff:ff:ff", "00:00:00:00:00:00") or 224 <= first <= 239 or ip.endswith(".255"):
            continue
        res[ip] = mac
    return res


HINTS = {5555: "Android/Fire TV (ADB an)", 8008: "Chromecast/Smart-TV", 8009: "Chromecast/Smart-TV", 62078: "iPhone/iPad",
         8123: "Home Assistant", 1883: "MQTT (Smart Home)", 554: "Kamera (RTSP)", 9100: "Drucker", 631: "Drucker",
         445: "Windows-PC/NAS", 22: "SSH (Linux/NAS/Raspberry Pi)", 80: "Weboberfläche", 443: "Weboberfläche (https)",
         8080: "Weboberfläche", 32400: "Plex"}
SCAN_PORTS = list(HINTS)


async def _port_open(ip: str, port: int, timeout: float = 0.6) -> bool | None:
    """True = offen, False = Gerät da, Port zu, None = keine Antwort."""
    try:
        _, w = await asyncio.wait_for(asyncio.open_connection(ip, port), timeout)
        w.close()
        return True
    except ConnectionRefusedError:
        return False
    except (OSError, asyncio.TimeoutError):
        return None


async def _names(ips: list[str], wait: float = 4) -> dict[str, str]:
    from concurrent.futures import ThreadPoolExecutor
    loop = asyncio.get_running_loop()
    ex = ThreadPoolExecutor(max_workers=min(64, max(1, len(ips))))

    def look(ip):
        try:
            return socket.gethostbyaddr(ip)[0]
        except Exception:
            return ""
    futs = {ip: loop.run_in_executor(ex, look, ip) for ip in ips}
    await asyncio.wait(list(futs.values()), timeout=wait)
    ex.shutdown(wait=False, cancel_futures=True)
    return {ip: f.result() for ip, f in futs.items() if f.done() and not f.cancelled() and f.result()}


def _guess(name: str, ports: list[int]) -> str:
    n = name.lower()
    if any(k in n for k in ("fire", "amazon", "aftm", "aftt", "afts", "aftk")):
        return "Fire TV / Amazon-Gerät" + (" (ADB an)" if 5555 in ports else "")
    if any(k in n for k in ("fritz", "speedport", "router", "gateway")):
        return "Router"
    for p in (5555, 8123, 62078, 8009, 8008, 32400, 554, 9100, 631, 1883, 445, 22, 80, 443, 8080):
        if p in ports:
            return HINTS[p]
    return ""


async def scan(ports: list[int] | None = None) -> list[dict]:
    """Heimnetz absuchen: kurze Verbindungsversuche (füllen nebenbei die ARP-Tabelle) + ARP + Gerätenamen."""
    net = own_network()
    if not net:
        return []
    ports = ports or SCAN_PORTS
    gw = await gateway()
    hosts = [str(h) for h in net.hosts()][:1024]
    nets = [net]
    try:  # großes Netz, Router liegt außerhalb der eigenen /24 → seine Nachbarschaft auch absuchen
        if gw and ipaddress.ip_address(gw) not in net:
            gnet = ipaddress.ip_network(f"{gw}/24", strict=False)
            nets.append(gnet)
            hosts += [str(h) for h in gnet.hosts()][:254]
    except ValueError:
        pass
    sem = asyncio.Semaphore(300)
    found: dict[str, list[int]] = {}

    async def probe(ip, port):
        async with sem:
            r = await _port_open(ip, port)
        if r is not None:
            found.setdefault(ip, [])
            if r:
                found[ip].append(port)
    await asyncio.gather(*(probe(ip, p) for ip in hosts for p in ports))
    arp = await arp_table()
    me = own_ip()
    ips = sorted({*found, *[i for i in arp if any(ipaddress.ip_address(i) in n for n in nets)]} | {me} | ({gw} if gw else set()),
                 key=lambda i: ipaddress.ip_address(i))
    names = await _names(ips)
    out = []
    for ip in ips:
        p = sorted(found.get(ip, []))
        kind = "Dieser PC" if ip == me else "Router" if ip == gw else _guess(names.get(ip, ""), p)
        out.append({"ip": ip, "mac": arp.get(ip, ""), "name": names.get(ip, ""), "ports": p, "art": kind})
    return out


def _parse_ports(spec: str) -> list[int]:
    out: list[int] = []
    for part in re.split(r"[,\s]+", str(spec or "").strip()):
        if not part:
            continue
        if "-" in part:
            a, b = (int(x) for x in part.split("-", 1))
            out += range(max(1, a), min(65535, b) + 1)
        else:
            out.append(int(part))
    return sorted(set(p for p in out if 0 < p < 65536))[:2048]


def wake_on_lan(mac: str) -> str:
    raw = re.sub(r"[^0-9a-fA-F]", "", mac)
    if len(raw) != 12:
        raise ValueError(f"„{mac}“ ist keine MAC-Adresse (z. B. AA:BB:CC:DD:EE:FF)")
    packet = b"\xff" * 6 + bytes.fromhex(raw) * 16
    targets = {"255.255.255.255"}
    net = own_network()
    if net:
        targets.add(str(net.broadcast_address))
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        for t in targets:
            for port in (9, 7):
                s.sendto(packet, (t, port))
    return ":".join(raw[i:i + 2] for i in range(0, 12, 2)).upper()


@tool("network", "system",
      "Heimnetz & WLAN: info (eigene IP, Router, WLAN, Internet), scan (alle Geräte im Heimnetz finden: IP, Name, MAC, Art – "
      "z. B. Fire TV, Drucker, Kamera, NAS, Home Assistant), ping (host), ports (host + ports='22,80,8000-8010'), "
      "dns (host → Adressen bzw. IP → Name), wol (Wake-on-LAN: mac=…, weckt PC/NAS auf), public_ip. "
      "WLAN ein/aus/verbinden geht mit dem Werkzeug pc (wifi…).",
      {"action": S("info | scan | ping | ports | dns | wol | public_ip"), "host": S("Name oder IP"),
       "ports": S("Ports, z. B. '22,80,443' oder '8000-8100'"), "mac": S("MAC-Adresse für wol")}, ["action"])
async def t_network(a, ctx):
    act = str(a.get("action") or "").strip().lower()
    host = str(a.get("host") or "").strip()
    if act == "info":
        ip, gw = own_ip(), await gateway()
        lines = [f"Diese PC: {socket.gethostname()} – IP {ip}" + (f" (Netz {own_network(ip)})" if own_network(ip) else ""),
                 f"Router: {gw or 'unbekannt'}"]
        try:
            from .tools import TOOLS
            w = await TOOLS["pc"].fn({"action": "wifi_status"}, ctx)
            lines.append("WLAN: " + _cut(str(w), 600))
        except Exception:
            swallowed()
        r = await _port_open("1.1.1.1", 443, 2)
        lines.append("Internet: " + ("erreichbar ✅" if r else "NICHT erreichbar ❌"))
        return "\n".join(lines)
    if act == "scan":
        t0 = time.time()
        devs = await scan(_parse_ports(a.get("ports")) or None)
        if not devs:
            return "Kein Heimnetz gefunden (keine Netzwerkverbindung?)."
        rows = [f"- {d['ip']}" + (f" „{d['name']}“" if d["name"] else "") + (f" [{d['mac']}]" if d["mac"] else "")
                + (f" – {d['art']}" if d["art"] else "") + (f" · offene Ports {', '.join(map(str, d['ports']))}" if d["ports"] else "")
                for d in devs]
        tip = ""
        if not any(5555 in d["ports"] for d in devs):
            tip = ("\nTipp Fire TV: Damit Flexano ihn steuern kann, am Fire TV „Einstellungen → Mein Fire TV → Entwickleroptionen → "
                   "ADB-Debugging“ einschalten (Entwickleroptionen erscheinen nach 7× Tippen auf „Info → Name“). Dann adb connect.")
        return (f"{len(devs)} Geräte im Heimnetz ({int(time.time() - t0)} s, vollständig – nicht zusätzlich per shell suchen):\n"
                + "\n".join(rows) + tip)
    if act == "ping":
        if not host:
            return "Bitte host angeben."
        cmd = ["ping", "-n", "3", "-w", "1500", host] if osapi.IS_WIN else ["ping", "-c", "3", "-W", "2", host]
        code, out = await _run(*cmd, timeout=15)
        return ("✅ erreichbar\n" if code == 0 else "❌ keine Antwort\n") + _cut(out, 1500)
    if act == "ports":
        if not host:
            return "Bitte host angeben."
        ports = _parse_ports(a.get("ports") or "21,22,23,53,80,443,445,554,1883,3389,5000,5555,8080,8123,8443,9000")
        sem = asyncio.Semaphore(200)

        async def one(p):
            async with sem:
                return p, await _port_open(host, p, 1.0)
        res = await asyncio.gather(*(one(p) for p in ports))
        opened = [p for p, r in res if r]
        return (f"{host}: offen {', '.join(f'{p} ({HINTS[p]})' if p in HINTS else str(p) for p in opened)}" if opened
                else f"{host}: keiner der {len(ports)} Ports ist offen" + (" – Gerät antwortet aber" if any(r is False for _, r in res) else ""))
    if act == "dns":
        if not host:
            return "Bitte host angeben."
        try:
            ipaddress.ip_address(host)
            names = await _names([host])
            return f"{host} → {names.get(host) or 'kein Name bekannt'}"
        except ValueError:
            pass
        try:
            infos = await asyncio.get_running_loop().getaddrinfo(host, None)
        except socket.gaierror as e:
            return f"„{host}“ nicht gefunden: {e}"
        return f"{host} → " + ", ".join(sorted({i[4][0] for i in infos}))
    if act == "wol":
        try:
            mac = wake_on_lan(str(a.get("mac") or host))
        except ValueError as e:
            return str(e)
        store.log(f"Wake-on-LAN an {mac} gesendet")
        return f"Weck-Signal an {mac} gesendet. Das Gerät braucht meist 10–60 s (Wake-on-LAN muss dort eingeschaltet sein)."
    if act == "public_ip":
        import httpx
        async with httpx.AsyncClient(timeout=10) as c:
            return "Öffentliche IP: " + (await c.get("https://api.ipify.org")).text.strip()
    return "Unbekannte Aktion. Möglich: info, scan, ping, ports, dns, wol, public_ip."


# ================================================================== HTTP – jede Schnittstelle (REST, Smart-Home-Geräte …)
SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}


def _http_approval(a):
    m = str(a.get("method") or "GET").upper()
    if m in SAFE_METHODS:
        return None
    return f"Web-Anfrage {m} an {a.get('url')}\n(kann dort etwas verändern, z. B. Daten senden oder ein Gerät schalten)"


def _is_flexano(url: str) -> bool:
    """Eigene Flexano-Schnittstelle? (Die KI darf sich nicht selbst Rechte geben.)"""
    from urllib.parse import urlparse
    u = urlparse(url)
    port = u.port or (443 if u.scheme == "https" else 80)
    if port != int(settings.get("server.port") or 8765):
        return False
    h = (u.hostname or "").lower()
    if h in ("localhost", "0.0.0.0", socket.gethostname().lower()) or h.endswith(".localhost"):
        return True
    try:
        ip = ipaddress.ip_address(h)
    except ValueError:
        try:
            ip = ipaddress.ip_address(socket.gethostbyname(h))
        except OSError:
            return False
    if ip.is_loopback or ip.is_unspecified or str(ip) == own_ip():
        return True
    try:
        import psutil
        return any(x.address == str(ip) for xs in psutil.net_if_addrs().values() for x in xs)
    except Exception:
        return False


@tool("http_request", "system",
      "Ruft JEDE Web-Schnittstelle auf (REST/JSON-APIs, Smart-Home-Geräte im Heimnetz wie Shelly/Tasmota/Hue/WLED, Webhooks, "
      "eigene Server) – mit beliebiger Methode, Kopfzeilen und Inhalt. Schlüssel nie direkt hineinschreiben, sondern "
      "{{tresor:NAME}} (z. B. headers={'Authorization': 'Bearer {{tresor:MeinDienst}}'}). Nur zum Lesen einer Webseite: web_fetch.",
      {"url": S("Adresse, z. B. http://192.168.1.40/relay/0?turn=on"), "method": S("GET (Standard), POST, PUT, PATCH, DELETE …"),
       "headers": S("Kopfzeilen als Objekt", "object"), "json": S("JSON-Inhalt als Objekt (statt body)", "object"),
       "body": S("Inhalt als Text"), "timeout": S("Sekunden (Standard 30)", "integer")}, ["url"], _http_approval)
async def t_http_request(a, ctx):
    import httpx
    url = str(a.get("url") or "").strip()
    if "://" not in url:
        url = "http://" + url
    if not url.lower().startswith(("http://", "https://")):
        return "Nur http:// und https:// sind möglich."
    if _is_flexano(url):
        return "Blockiert: Das ist Flexano' eigene Schnittstelle – darüber darf sich die KI keine Rechte geben."
    m = str(a.get("method") or "GET").upper()
    if not re.fullmatch(r"[A-Z]{3,10}", m):
        return "Ungültige Methode."
    headers = {str(k): str(v) for k, v in (a.get("headers") or {}).items()} if isinstance(a.get("headers"), dict) else {}
    headers.setdefault("User-Agent", "Flexano")
    kw = {}
    if a.get("json") is not None:
        kw["json"] = a["json"]
    elif a.get("body") is not None:
        kw["content"] = str(a["body"]).encode("utf-8")
    t = max(1, min(300, int(a.get("timeout") or 30)))
    try:
        async with httpx.AsyncClient(timeout=t, follow_redirects=m in SAFE_METHODS, verify=True) as c:
            r = await c.request(m, url, headers=headers, **kw)
    except httpx.HTTPError as e:
        return f"Fehler: {type(e).__name__}: {e}"
    ct = r.headers.get("content-type", "")
    head = f"HTTP {r.status_code} {r.reason_phrase} · {ct or 'ohne Typ'} · {len(r.content)} Bytes"
    if r.headers.get("location"):
        head += f"\nWeiterleitung nach: {r.headers['location']}"
    if not r.content:
        return head
    if "json" in ct:
        try:
            return head + "\n\n" + _cut(json.dumps(r.json(), ensure_ascii=False, indent=1), 10000)
        except ValueError:
            pass
    if ct.startswith(("text/", "application/xml", "application/javascript")) or not ct:
        txt = r.text
        if "html" in ct:  # Webseite → lesbarer Text
            txt = re.sub(r"(?is)<(script|style).*?</\1>", " ", txt)
            txt = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", txt))
        return head + "\n\n" + _cut(txt.strip(), 10000)
    return head + "\n(Binärdaten – zum Speichern lieber shell/python oder web_fetch benutzen)"


# ================================================================== SSH
def _ssh_target(a) -> tuple[str, str, int]:
    host = str(a.get("host") or "").strip()
    user = str(a.get("user") or "").strip()
    port = int(a.get("port") or 22)
    if "@" in host:
        user, host = host.rsplit("@", 1)
    if host.count(":") == 1:
        host, p = host.split(":")
        port = int(p)
    return user, host, port


def _ssh_approval(a):
    act = str(a.get("action") or "run").lower()
    user, host, port = _ssh_target(a)
    who = f"{user + '@' if user else ''}{host}{':' + str(port) if port != 22 else ''}"
    if act == "run":
        return f"Befehl per SSH auf {who} ausführen:\n{a.get('command')}"
    if act == "upload":
        return f"Datei per SSH hochladen: {a.get('local')} → {who}:{a.get('remote')}"
    if act == "download":
        return f"Datei per SSH herunterladen: {who}:{a.get('remote')} → {a.get('local') or 'Arbeitsordner'}"
    return None


async def _need_package(ctx, pkg: str, why: str) -> str:
    """Leeres Ergebnis = Paket ist da. Sonst Meldung."""
    from importlib import util
    if util.find_spec(pkg):
        return ""
    if not await _ask(ctx, "pakete", f"{why} braucht das Python-Paket „{pkg}“ (klein, aus dem offiziellen PyPI).\n"
                                    "Darf Flexano es in seine eigene Umgebung installieren? (Dein Windows bleibt unberührt.)",
                      {"packages": [pkg]}):
        return f"Ohne das Paket „{pkg}“ geht {why} nicht – der Nutzer hat es nicht erlaubt."
    from . import featurebau
    ok, out = await featurebau.install_packages([pkg])
    if not ok:
        return f"„{pkg}“ ließ sich nicht installieren: {out[-300:]}"
    import importlib
    importlib.invalidate_caches()
    return ""


def _known_for(hid: str) -> list[str]:
    try:
        return [l for l in KNOWN_HOSTS.read_text("utf-8").splitlines() if l.split(" ", 1)[0] == hid]
    except OSError:
        return []


async def _ssh_connect(a):
    import asyncssh
    user, host, port = _ssh_target(a)
    if not host:
        raise ValueError("Bitte host angeben (z. B. pi@192.168.1.20).")
    hid = host if port == 22 else f"[{host}]:{port}"
    known = _known_for(hid)
    kw = {"port": port, "known_hosts": asyncssh.import_known_hosts("\n".join(known)) if known else None,
          "connect_timeout": 15}
    if user:
        kw["username"] = user
    if a.get("password"):
        kw["password"] = str(a["password"])
    if a.get("key_file"):
        kw["client_keys"] = [str(Path(str(a["key_file"])).expanduser())]
    conn = await asyncssh.connect(host, **kw)
    note = ""
    if not known:  # erster Kontakt: Schlüssel merken (wie „ssh“ beim ersten Mal) – ab dann wird er geprüft
        key = conn.get_server_host_key()
        if key:
            KNOWN_HOSTS.parent.mkdir(parents=True, exist_ok=True)
            with open(KNOWN_HOSTS, "a", encoding="utf-8") as f:
                f.write(f"{hid} {key.export_public_key('openssh').decode().strip()}\n")
            note = f"(Neues Gerät – Fingerabdruck gemerkt: {key.get_fingerprint()})\n"
    return conn, note


@tool("ssh", "system",
      "SSH: Befehle auf einem anderen Rechner ausführen (Raspberry Pi, NAS, Server, Linux-PC) und Dateien hoch-/herunterladen. "
      "action: test (verbinden & Systeminfo), run (command), upload (local → remote), download (remote → local). "
      "Anmeldung: Passwort NIE im Klartext – password='{{tresor:NAME}}' (fehlt es, mit secret_request holen) oder key_file, "
      "sonst werden die normalen SSH-Schlüssel (~/.ssh) benutzt.",
      {"action": S("test | run | upload | download"), "host": S("Rechner, z. B. 192.168.1.20 oder pi@raspberrypi.local"),
       "user": S("Benutzername"), "port": S("Port (Standard 22)", "integer"), "password": S("{{tresor:NAME}}"),
       "key_file": S("Pfad zum privaten Schlüssel (optional)"), "command": S("Befehl für run"),
       "local": S("Datei/Ordner auf diesem PC"), "remote": S("Pfad auf dem anderen Rechner"),
       "timeout": S("Sekunden für run (Standard 60)", "integer")}, ["action", "host"], _ssh_approval)
async def t_ssh(a, ctx):
    msg = await _need_package(ctx, "asyncssh", "SSH")
    if msg:
        return msg
    import asyncssh
    act = str(a.get("action") or "run").lower()
    if act not in ("test", "run", "upload", "download"):
        return "Unbekannte Aktion. Möglich: test, run, upload, download."
    try:
        conn, note = await _ssh_connect(a)
    except asyncssh.HostKeyNotVerifiable:
        user, host, port = _ssh_target(a)
        return (f"⚠️ ACHTUNG: Der Schlüssel von {host} hat sich geändert! Entweder wurde das Gerät neu aufgesetzt – oder jemand gibt "
                f"sich dafür aus. Verbindung abgebrochen. Ist es wirklich neu aufgesetzt, kann der Nutzer die Zeile für {host} in "
                f"{KNOWN_HOSTS} löschen.")
    except asyncssh.PermissionDenied:
        return "Anmeldung abgelehnt – Benutzer, Passwort oder Schlüssel stimmen nicht."
    except (OSError, asyncssh.Error, ValueError, asyncio.TimeoutError) as e:
        return f"Keine Verbindung: {type(e).__name__}: {e}"
    try:
        async with conn:
            if act == "test":
                r = await conn.run("uname -a 2>/dev/null || ver; uptime 2>/dev/null", check=False, timeout=20)
                return note + "✅ Verbunden.\n" + _cut(str(r.stdout or r.stderr), 1500)
            if act == "run":
                cmd = str(a.get("command") or "").strip()
                if not cmd:
                    return "Bitte command angeben."
                r = await conn.run(cmd, check=False, timeout=max(1, min(1800, int(a.get("timeout") or 60))))
                store.log(f"SSH {_ssh_target(a)[1]}: {cmd[:120]}")
                out = (str(r.stdout or "") + (("\n[Fehlerausgabe]\n" + str(r.stderr)) if r.stderr else "")).strip()
                return note + f"Exit-Code {r.exit_status}\n" + _cut(out or "(keine Ausgabe)", 12000)
            from .tools import _path
            async with conn.start_sftp_client() as sftp:
                if act == "upload":
                    local = _path(str(a.get("local") or ""))
                    if not local.exists():
                        return f"„{local}“ gibt es nicht."
                    remote = str(a.get("remote") or local.name)
                    await sftp.put(str(local), remote, recurse=local.is_dir())
                    return note + f"✅ Hochgeladen: {local} → {remote}"
                remote = str(a.get("remote") or "")
                if not remote:
                    return "Bitte remote angeben."
                local = _path(str(a.get("local") or (Path(settings.get("tools.workdir")) / Path(remote).name)))
                local.parent.mkdir(parents=True, exist_ok=True)
                await sftp.get(remote, str(local), recurse=await sftp.isdir(remote))
                return note + f"✅ Heruntergeladen: {remote} → {local}"
    except asyncssh.TimeoutError:
        return "Der Befehl dauerte zu lange und wurde abgebrochen (timeout erhöhen?)."
    except (OSError, asyncssh.Error) as e:
        return f"Fehler: {type(e).__name__}: {e}"


# ================================================================== Fire TV / Android (ADB)
KEYS = {"home": 3, "back": 4, "zurück": 4, "zurueck": 4, "up": 19, "hoch": 19, "down": 20, "runter": 20, "left": 21, "links": 21,
        "right": 22, "rechts": 22, "ok": 23, "enter": 23, "select": 23, "menu": 82, "menü": 82, "play": 85, "pause": 85,
        "playpause": 85, "next": 87, "weiter": 87, "prev": 88, "zurückspulen": 89, "rewind": 89, "forward": 90, "vorspulen": 90,
        "volume_up": 24, "lauter": 24, "volume_down": 25, "leiser": 25, "mute": 164, "stumm": 164, "power": 26, "sleep": 223,
        "aus": 223, "wakeup": 224, "an": 224, "search": 84, "suche": 84, "settings": 176, "einstellungen": 176, "delete": 67}
APPS = {"netflix": "com.netflix.ninja", "prime": "com.amazon.avod", "prime video": "com.amazon.avod",
        "youtube": "com.amazon.firetv.youtube", "disney": "com.disney.disneyplus", "disney+": "com.disney.disneyplus",
        "spotify": "com.spotify.tv.android", "twitch": "tv.twitch.android.viewer", "plex": "com.plexapp.android",
        "kodi": "org.xbmc.kodi", "dazn": "com.dazn", "joyn": "de.prosiebensat1digital.seventv", "zdf": "com.zdf.android.mediathek",
        "ard": "de.swr.avp.ard.tv", "wow": "de.sky.online", "apple tv": "com.apple.atve.amazon.appletv",
        "rtl+": "de.cbc.vp2gen.rtlplus", "waipu": "de.exaring.waipu.firetv.live", "zattoo": "com.zattoo.player",
        "einstellungen": "com.amazon.tv.settings.v2", "settings": "com.amazon.tv.settings.v2"}


def adb_path() -> str:
    exe = ADB_DIR / ("adb.exe" if osapi.IS_WIN else "adb")
    return str(exe) if exe.exists() else (shutil.which("adb") or "")


async def install_adb() -> str:
    """Offizielle Android platform-tools von Google laden (Prüfsumme aus Googles Verzeichnis)."""
    import xml.etree.ElementTree as ET
    import zipfile
    import tempfile
    import httpx
    base = "https://dl.google.com/android/repository/"
    os_name = "windows" if osapi.IS_WIN else "macosx" if sys.platform == "darwin" else "linux"
    async with httpx.AsyncClient(timeout=60, follow_redirects=True, headers={"User-Agent": "Flexano"}) as c:
        root = ET.fromstring((await c.get(base + "repository2-1.xml")).content)

        def tag(e):
            return e.tag.rsplit("}", 1)[-1]
        pick = None
        for pkg in root.iter():
            if tag(pkg) != "remotePackage" or pkg.get("path") != "platform-tools":
                continue
            if not any(tag(x) == "channelRef" and x.get("ref") == "channel-0" for x in pkg):  # nur die stabile Version
                continue
            for arch in pkg.iter():
                if tag(arch) != "archive":
                    continue
                host = next((x.text for x in arch.iter() if tag(x) == "host-os"), "")
                if host != os_name:
                    continue
                comp = next(x for x in arch.iter() if tag(x) == "complete")
                vals = {tag(x): (x.text or "").strip() for x in comp}
                pick = vals
                break
            if pick:
                break
        if not pick or not re.fullmatch(r"platform-tools_r[\w.-]+\.zip", pick.get("url", "")):
            raise RuntimeError("platform-tools im Google-Verzeichnis nicht gefunden")
        tmp = Path(tempfile.mkdtemp(prefix="flexano-adb-"))
        f = tmp / pick["url"]
        h = hashlib.sha1()
        async with c.stream("GET", base + pick["url"]) as r:
            r.raise_for_status()
            with open(f, "wb") as out:
                async for chunk in r.aiter_bytes(1 << 20):
                    out.write(chunk)
                    h.update(chunk)
    if h.hexdigest() != pick.get("checksum") or (pick.get("size") and f.stat().st_size != int(pick["size"])):
        shutil.rmtree(tmp, ignore_errors=True)
        raise RuntimeError("Prüfsumme stimmt nicht – Download verworfen")
    if ADB_DIR.exists():
        shutil.rmtree(ADB_DIR, ignore_errors=True)
    TOOLS_DIR.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(f) as z:
        z.extractall(TOOLS_DIR)  # enthält den Ordner „platform-tools/“
    shutil.rmtree(tmp, ignore_errors=True)
    if not osapi.IS_WIN:
        for n in ("adb", "fastboot"):
            p = ADB_DIR / n
            if p.exists():
                p.chmod(0o755)
    if not adb_path():
        raise RuntimeError("entpackt, aber adb fehlt")
    store.log(f"Android platform-tools installiert ({pick['url']})")
    return pick["url"]


def _adb_approval(a):
    act = str(a.get("action") or "").lower()
    if act == "shell":
        return f"Befehl auf dem Fire TV/Android-Gerät ausführen:\n{a.get('command')}"
    if act == "install":
        return f"App auf dem Fire TV/Android-Gerät installieren: {a.get('target')}"
    if act == "uninstall":
        return f"App vom Fire TV/Android-Gerät entfernen: {a.get('target')}"
    return None


def _serial(dev: str) -> str:
    dev = (dev or "").strip()
    if dev and re.fullmatch(r"[\w.-]+", dev) and ("." in dev) and ":" not in dev:
        return dev + ":5555"
    return dev


async def _ensure_connected(dev: str):
    """Fire TV übers WLAN: nach Neustart/Standby ist die Verbindung oft weg – leise neu verbinden."""
    s = _serial(dev)
    if ":" not in s:
        return
    _, st = await _run(adb_path(), "-s", s, "get-state", timeout=8)
    if st.strip() != "device":
        await _run(adb_path(), "connect", s, timeout=12)


async def _adb(dev: str, *args, timeout: float = 20, binary: bool = False):
    cmd = [adb_path()] + (["-s", _serial(dev)] if dev else []) + list(args)
    return await _run(*cmd, timeout=timeout, binary=binary)


def _adb_hint(out: str) -> str:
    o = out.lower()
    if "unauthorized" in o or "failed to authenticate" in o:
        return ("\n➡ Auf dem Fernseher erscheint eine Frage „USB-Debugging zulassen?“ – mit der Fernbedienung „Immer von diesem "
                "Computer zulassen“ anhaken und OK drücken. Danach nochmal versuchen.")
    if "more than one device" in o:
        return "\n➡ Mehrere Geräte verbunden – bitte device angeben (IP des Fire TV)."
    if "no devices" in o or "device not found" in o or "cannot connect" in o or "connection refused" in o or "failed to connect" in o:
        return ("\n➡ Nicht verbunden. Erst action=connect mit target=IP des Fire TV (findest du mit network scan). Am Fire TV muss "
                "„Einstellungen → Mein Fire TV → Entwickleroptionen → ADB-Debugging“ an sein.")
    return ""


async def _package(dev: str, name: str) -> str:
    n = name.strip()
    if re.fullmatch(r"[a-zA-Z][\w]*(\.[\w]+)+", n):
        return n
    if n.lower() in APPS:
        return APPS[n.lower()]
    _, out = await _adb(dev, "shell", "pm", "list", "packages")
    pk = [l.split(":", 1)[1].strip() for l in out.splitlines() if l.startswith("package:")]
    key = re.sub(r"[^a-z0-9]", "", n.lower())
    hits = [p for p in pk if key and key in p.lower().replace(".", "")]
    return min(hits, key=len) if hits else ""


@tool("adb", "system",
      "Fire TV, Android-TV, Android-Handy/-Tablet steuern (über WLAN). action: connect (target=IP, findest du mit network scan), "
      "devices, info (Modell, laufende App), key (value=home/back/up/down/left/right/ok/play/pause/next/prev/lauter/leiser/stumm/"
      "an/aus/menu/search – mehrere mit Leerzeichen), text (text tippen), apps (installierte Apps), open (target=App-Name wie "
      "netflix/youtube/prime/disney/spotify/zdf/ard oder Paketname), stop (target=App), url (target=Link öffnen), screenshot, "
      "install (target=.apk-Datei), uninstall (target=App), shell (command), disconnect, default (target=IP als Standard-Fernseher merken). "
      "Ohne device wird der Standard-Fernseher benutzt (automatisch neu verbunden).",
      {"action": S("connect | devices | info | key | text | apps | open | stop | url | screenshot | install | uninstall | shell | disconnect | default"),
       "target": S("IP, App, Link oder .apk – je nach Aktion"), "value": S("Taste(n) für key"), "text": S("Text für text"),
       "command": S("Befehl für shell"), "device": S("Welches Gerät (IP), wenn mehrere verbunden sind")}, ["action"], _adb_approval)
async def t_adb(a, ctx):
    act = str(a.get("action") or "").strip().lower()
    dev = str(a.get("device") or "").strip()
    target = str(a.get("target") or "").strip()
    if not adb_path():
        if not await _ask(ctx, "adb_install", "Zum Steuern von Fire TV/Android braucht Flexano einmalig die offiziellen Android-"
                                             "Werkzeuge von Google („platform-tools“, ca. 8 MB, Prüfsumme wird kontrolliert).\n"
                                             f"Ziel: {ADB_DIR}\nJetzt herunterladen?"):
            return "Ohne die Android-Werkzeuge (platform-tools) geht das nicht – der Nutzer hat den Download nicht erlaubt."
        try:
            await install_adb()
        except Exception as e:
            return f"Die Android-Werkzeuge ließen sich nicht laden: {e}"
    if act == "default":
        tgt = _serial(target or dev)
        settings.set("tv.device", tgt)
        return f"✅ {tgt} ist jetzt der Standard-Fernseher – „Mach Netflix an“ geht ab jetzt ohne IP."
    if not dev and act not in ("connect", "disconnect", "devices"):
        dev = str(settings.get("tv.device") or "")
    if dev and act not in ("connect", "disconnect", "devices"):
        await _ensure_connected(dev)
    if act == "connect":
        tgt = _serial(target or dev)
        if not tgt:
            return "Bitte target=IP des Geräts angeben (mit network scan finden)."
        _, out = await _run(adb_path(), "connect", tgt, timeout=25)
        _, state = await _run(adb_path(), "-s", tgt, "get-state", timeout=10)
        ok = "connected" in out.lower() and state.strip() == "device"
        if ok and not settings.get("tv.device"):
            settings.set("tv.device", tgt)
            return f"✅ Verbunden mit {tgt} – als Standard-Fernseher gemerkt (Sprachbefehle wie „Mach Netflix an“ gehen jetzt direkt)."
        return ("✅ Verbunden mit " + tgt if ok else out + "\n" + state) + ("" if ok else _adb_hint(out + state))
    if act == "disconnect":
        _, out = await _run(adb_path(), "disconnect", *([_serial(target or dev)] if (target or dev) else []))
        return out
    if act == "devices":
        _, out = await _run(adb_path(), "devices", "-l")
        return out + _adb_hint(out if "\tdevice" not in out and " device " not in out else "")
    if act == "info":
        code, out = await _adb(dev, "shell", "getprop ro.product.manufacturer; getprop ro.product.model; "
                                             "getprop ro.build.version.release; dumpsys window | grep -m1 mCurrentFocus")
        if code != 0:
            return out + _adb_hint(out)
        p = (out.splitlines() + ["", "", "", ""])[:4]
        app = re.search(r"\s([\w.]+)/", p[3])
        return f"Gerät: {p[0]} {p[1]} (Android {p[2]})\nLäuft gerade: {app.group(1) if app else 'unbekannt'}"
    if act == "key":
        codes = []
        for k in re.split(r"[\s,]+", str(a.get("value") or target).strip().lower()):
            if not k:
                continue
            if k.isdigit():
                codes.append(k)
            elif k.upper().startswith("KEYCODE_"):
                codes.append(k.upper())
            elif k in KEYS:
                codes.append(str(KEYS[k]))
            else:
                return f"Unbekannte Taste „{k}“. Möglich: {', '.join(sorted(KEYS))} oder KEYCODE_…"
        if not codes:
            return "Bitte value angeben, z. B. 'home' oder 'down down ok'."
        code, out = await _adb(dev, "shell", "input", "keyevent", *codes[:30])
        return ("✅ gedrückt" if code == 0 else out + _adb_hint(out))
    if act == "text":
        txt = str(a.get("text") or target)
        safe = txt.replace(" ", "%s")
        code, out = await _adb(dev, "shell", "input text " + shlex.quote(safe))
        return "✅ getippt" if code == 0 else out + _adb_hint(out)
    if act == "apps":
        code, out = await _adb(dev, "shell", "pm", "list", "packages", "-3")
        if code != 0:
            return out + _adb_hint(out)
        pk = sorted(l.split(":", 1)[1].strip() for l in out.splitlines() if l.startswith("package:"))
        names = {v: k for k, v in APPS.items()}
        return f"{len(pk)} installierte Apps:\n" + "\n".join(f"- {p}" + (f" ({names[p]})" if p in names else "") for p in pk)
    if act in ("open", "stop", "uninstall"):
        if not target:
            return "Bitte target=App angeben."
        pkg = await _package(dev, target)
        if not pkg:
            return f"App „{target}“ nicht gefunden – mit action=apps nachsehen."
        if act == "stop":
            code, out = await _adb(dev, "shell", "am", "force-stop", pkg)
            return f"✅ {pkg} beendet" if code == 0 else out + _adb_hint(out)
        if act == "uninstall":
            code, out = await _adb(dev, "uninstall", pkg, timeout=60)
            return out + _adb_hint(out)
        for cat in ("android.intent.category.LEANBACK_LAUNCHER", "android.intent.category.LAUNCHER"):
            code, out = await _adb(dev, "shell", "monkey", "-p", pkg, "-c", cat, "1")
            if code == 0 and "No activities found" not in out and "aborted" not in out.lower():
                return f"✅ {pkg} geöffnet"
        return f"„{pkg}“ ließ sich nicht öffnen: {out[-300:]}" + _adb_hint(out)
    if act == "url":
        if not re.match(r"^[a-zA-Z][\w+.-]*:", target):
            return "Bitte target=Link angeben (z. B. https://… oder ein App-Link)."
        code, out = await _adb(dev, "shell", "am start -a android.intent.action.VIEW -d " + shlex.quote(target))
        return "✅ geöffnet" if code == 0 and "Error" not in out else out + _adb_hint(out)
    if act == "screenshot":
        code, img = await _adb(dev, "exec-out", "screencap", "-p", timeout=30, binary=True)
        if code != 0 or not img.startswith(b"\x89PNG"):
            txt = img.decode("utf-8", "replace") if isinstance(img, bytes) else str(img)
            return "Kein Bildschirmfoto möglich. " + txt[:300] + _adb_hint(txt)
        d = Path(settings.get("tools.workdir")) / "Bildschirmfotos"
        d.mkdir(parents=True, exist_ok=True)
        f = d / f"tv-{time.strftime('%Y%m%d-%H%M%S')}.png"
        f.write_bytes(img)
        return f"Bildschirmfoto gespeichert: {f} (zum Ansehen: show bzw. read_file mit diesem Pfad)"
    if act == "install":
        from .tools import _path
        p = _path(target)
        if p.suffix.lower() != ".apk" or not p.exists():
            return "Bitte target=Pfad zu einer vorhandenen .apk-Datei."
        code, out = await _adb(dev, "install", "-r", str(p), timeout=300)
        return out + _adb_hint(out)
    if act == "shell":
        cmd = str(a.get("command") or "").strip()
        if not cmd:
            return "Bitte command angeben."
        code, out = await _adb(dev, "shell", cmd, timeout=60)
        store.log(f"ADB {dev or '(Gerät)'}: {cmd[:120]}")
        return f"Exit-Code {code}\n" + _cut(out or "(keine Ausgabe)", 10000) + _adb_hint(out if code else "")
    return "Unbekannte Aktion. Möglich: connect, devices, info, key, text, apps, open, stop, url, screenshot, install, uninstall, shell, disconnect."



# ------------------------------------------------------------------ Schnellbefehle für den Fernseher (ohne KI – sofort)
_TV = r"(?:fernseher|fernsehen|tv|fire\s*tv|firetv|glotze)"
_APP_NAMES = sorted(APPS, key=len, reverse=True)
_APP_RE = "|".join(re.escape(a) for a in _APP_NAMES)
_Q_OPEN = re.compile(rf"^(?:bitte\s+)?(?:mach|öffne|oeffne|starte?|schalte?|spiel|zeig)\s+(?:mir\s+)?(?:(?:auf\s+)?(?:dem|den|am)\s+{_TV}\s+)?"
                     rf"({_APP_RE})\s*(?:an|auf|ein)?(?:\s+(?:auf|am)\s+(?:dem\s+)?{_TV})?(?:\s+an)?\s*(?:bitte)?\s*[.!]?$", re.I)
_Q_KEY = [
    (re.compile(rf"^(?:bitte\s+)?(?:(?:mach|schalte?)\s+)?(?:den\s+)?{_TV}\s+(aus|an|ein)\s*(?:bitte)?\s*[.!]?$", re.I), None),
    (re.compile(rf"^(?:bitte\s+)?(?:mach\s+)?(?:den\s+)?{_TV}\s+(lauter|leiser|stumm)\s*(?:bitte)?\s*[.!]?$", re.I), None),
    (re.compile(rf"^(?:bitte\s+)?(?:mach\s+)?(?:den\s+)?{_TV}\s+(?:auf\s+)?(pause|weiter|play)\s*[.!]?$", re.I), None),
    (re.compile(rf"^(?:bitte\s+)?(pause|weiter)\s+(?:auf\s+dem\s+|am\s+)?{_TV}\s*[.!]?$", re.I), None),
]
_KEY_OF = {"aus": "aus", "an": "an", "ein": "an", "lauter": "lauter lauter lauter", "leiser": "leiser leiser leiser", "stumm": "stumm",
           "pause": "pause", "weiter": "play", "play": "play"}


async def tv_quick(text: str, ctx) -> str | None:
    """„Mach Netflix an“, „Fernseher aus“, „TV lauter“ → direkt ausführen (kein KI-Modell nötig). None = kein Schnellbefehl."""
    if not settings.get("tv.device") or not settings.get("tv.quick", True):
        return None
    t = re.sub(r"\s+", " ", (text or "").strip())
    if len(t) > 80:
        return None
    if not (_Q_OPEN.match(t) or any(rx.match(t) for rx, _ in _Q_KEY)):
        return None
    dev = _serial(str(settings.get("tv.device")))
    if ":" in dev:  # schnell prüfen, ob er überhaupt erreichbar ist (sonst hängen mehrere Zeitlimits hintereinander)
        host, port = dev.rsplit(":", 1)
        if await _port_open(host, int(port), 1.5) is not True:
            return (f"📺 Der Fernseher ({host}) antwortet gerade nicht – ist er am Strom und im selben WLAN? "
                    "(Fernseher-Seite → Verbinden)")
    from .tools import run_tool
    m = _Q_OPEN.match(t)
    if m:
        app = m.group(1).lower()
        await run_tool("adb", {"action": "key", "value": "an"}, ctx)  # aufwecken, falls im Standby
        res, err = await run_tool("adb", {"action": "open", "target": app}, ctx)
        return (f"📺 {app.capitalize()} läuft auf dem Fernseher." if "✅" in res and not err else f"📺 Ging nicht: {res}")
    for rx, _ in _Q_KEY:
        m = rx.match(t)
        if m:
            word = m.group(1).lower()
            res, err = await run_tool("adb", {"action": "key", "value": _KEY_OF[word]}, ctx)
            nice = {"aus": "Fernseher aus", "an": "Fernseher an", "ein": "Fernseher an", "lauter": "Lauter", "leiser": "Leiser",
                    "stumm": "Stumm", "pause": "Pause", "weiter": "Weiter", "play": "Weiter"}[word]
            return f"📺 {nice}." if "✅" in res and not err else f"📺 Ging nicht: {res}"
    return None
