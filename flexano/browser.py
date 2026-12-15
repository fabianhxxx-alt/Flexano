"""Flexano' eigener Browser.

Ein getrenntes Browser-Profil (data/browser-profile), das nur Flexano benutzt.
Der Agent liest Seiten als nummerierte Liste von Bedienelementen und klickt/tippt
über diese Nummern. Im Dashboard sieht man den Browser live und kann selbst
eingreifen (z. B. zum Einloggen).
"""
from __future__ import annotations
from .fehler import swallowed

import asyncio
import base64
import re
import shutil
import time
from pathlib import Path

from .config import DATA, settings
from . import store

PROFILE = DATA / "browser-profile"
CANDIDATES = ["google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "brave-browser", "microsoft-edge", "microsoft-edge-stable"]
RISKY = re.compile(r"kaufen|bestell|bezahl|zahlungspflichtig|jetzt zahlen|checkout|\bbuy\b|\border\b|\bpay\b|absenden|senden|\bsend\b|"
                   r"submit|spende|donate|löschen|delete|entfernen|abonnieren|subscribe|überweis|transfer|bestätigen|confirm|veröffentlich|publish|posten|\bpost\b",
                   re.I)

SNAP_JS = r"""() => {
  const sel = 'a[href],button,input:not([type=hidden]),select,textarea,summary,[role=button],[role=link],[role=tab],[role=menuitem],[role=checkbox],[role=radio],[role=option],[role=switch],[role=combobox],[contenteditable=""],[contenteditable=true],[onclick]';
  document.querySelectorAll('[data-fp]').forEach(e => e.removeAttribute('data-fp'));
  const out = [], later = []; let n = 0;
  for (const el of document.querySelectorAll(sel)) {
    const r = el.getBoundingClientRect(), st = getComputedStyle(el);
    if (r.width < 2 || r.height < 2 || st.visibility === 'hidden' || st.display === 'none' || st.opacity === '0') continue;
    n++; el.setAttribute('data-fp', n);
    const tag = el.tagName.toLowerCase(), type = (el.getAttribute('type') || '').toLowerCase(), role = el.getAttribute('role') || '';
    let label = (el.getAttribute('aria-label') || el.innerText || (type !== 'password' ? el.value : '') || el.getAttribute('placeholder') ||
                 el.getAttribute('title') || el.getAttribute('alt') || el.getAttribute('name') || '').trim().replace(/\s+/g, ' ').slice(0, 80);
    if (!label) { const img = el.querySelector('img'); if (img) label = 'Bild: ' + (img.alt || ''); }
    if (!label && el.id) { const l = document.querySelector('label[for="' + el.id + '"]'); if (l) label = l.innerText.trim().slice(0, 80); }
    const kind = tag === 'a' ? 'Link' : (tag === 'button' || role === 'button') ? 'Knopf' : tag === 'input' ? ('Eingabe' + (type ? '(' + type + ')' : '')) :
                 tag === 'select' ? 'Auswahl' : tag === 'textarea' ? 'Textfeld' : (role || tag);
    let extra = '';
    if (tag === 'input' && type !== 'password' && el.value && !['submit', 'button'].includes(type)) extra = ' = "' + el.value.slice(0, 40) + '"';
    if (tag === 'select') extra = ' Optionen: ' + [...el.options].slice(0, 12).map(o => o.text.trim()).join(' | ');
    if (el.checked) extra += ' [angehakt]';
    if (el.disabled) extra += ' [gesperrt]';
    const off = (r.bottom < 0 || r.top > innerHeight);
    (off ? later : out).push('[' + n + '] ' + kind + ' "' + label + '"' + extra);
    if (n >= 300) break;
  }
  if (later.length) {
    out.push('— weiter unten/oben auf der Seite (scrollen oder direkt anklicken) —');
    out.push(...later.slice(0, Math.max(30, 150 - out.length)));
    if (later.length > Math.max(30, 150 - out.length)) out.push('… (' + later.length + ' Elemente außerhalb – mit find gezielt suchen)');
  }
  return out;
}"""


class _B:
    pw = None
    ctx = None
    cur = 0
    last_use = 0.0
    lock: asyncio.Lock | None = None
    watcher = None
    log: list = []


B = _B()


def find_browser() -> str | None:
    p = (settings.get("browser.path") or "").strip()
    if p:
        return shutil.which(p) or (p if Path(p).exists() else None)
    for c in CANDIDATES:
        w = shutil.which(c)
        if w:
            return w
    for f in _fixed_paths():  # Windows/macOS: Browser liegen nicht im PATH
        if f.exists():
            return str(f)
    return None


def _fixed_paths() -> list[Path]:
    import os
    import sys
    if sys.platform == "darwin":
        return [Path(f"{base}/{app}.app/Contents/MacOS/{app}") for base in ("/Applications", str(Path.home() / "Applications"))
                for app in ("Google Chrome", "Chromium", "Brave Browser", "Microsoft Edge")]
    if sys.platform == "win32":
        roots = [os.environ.get(k, "") for k in ("PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA")]
        rel = [r"Google\Chrome\Application\chrome.exe", r"Microsoft\Edge\Application\msedge.exe",
               r"BraveSoftware\Brave-Browser\Application\brave.exe", r"Chromium\Application\chrome.exe"]
        return [Path(r) / x for r in roots if r for x in rel]
    return []


def status() -> dict:
    pages = _pages()
    return {"running": bool(B.ctx), "browser": find_browser() or "", "visible": bool(settings.get("browser.visible")),
            "tabs": [{"i": i, "url": p.url, "active": i == B.cur} for i, p in enumerate(pages)],
            "log": B.log[-30:]}


def _pages():
    if not B.ctx:
        return []
    try:
        return [p for p in B.ctx.pages if not p.is_closed()]
    except Exception:
        return []


def _note(text: str):
    B.log.append({"ts": time.time(), "text": text[:200]})
    B.log = B.log[-60:]


async def _ensure():
    if B.lock is None:
        B.lock = asyncio.Lock()
    if B.ctx:
        try:
            _ = B.ctx.pages
            return
        except Exception:
            B.ctx = None
    from playwright.async_api import async_playwright
    exe = find_browser()
    B.pw = B.pw or await async_playwright().start()
    PROFILE.mkdir(parents=True, exist_ok=True)
    kw = dict(headless=not settings.get("browser.visible"), viewport={"width": 1280, "height": 800}, locale="de-DE",
              accept_downloads=True, args=["--disable-blink-features=AutomationControlled", "--no-first-run", "--no-default-browser-check"])
    if exe:
        kw["executable_path"] = exe
    try:
        B.ctx = await B.pw.chromium.launch_persistent_context(str(PROFILE), **kw)
    except Exception as e:
        if not exe:
            raise RuntimeError("Kein Browser gefunden. Installiere Chrome/Chromium oder klicke im Dashboard unter „Browser“ auf „Browser einrichten“.") from e
        raise
    B.ctx.on("page", _on_new_page)
    if not B.ctx.pages:
        await B.ctx.new_page()
    B.cur = 0
    _note("Browser gestartet")
    if not B.watcher:
        B.watcher = asyncio.create_task(_idle_watch())


def _on_new_page(page):
    # Neue Tabs (z. B. Links mit target=_blank) automatisch nach vorne holen
    pages = _pages()
    if page in pages:
        B.cur = pages.index(page)
        _note(f"Neuer Tab: {page.url}")
    page.on("download", lambda d: asyncio.create_task(_download(d)))


async def _download(d):
    dest = Path(settings.get("tools.workdir")) / "downloads"
    dest.mkdir(parents=True, exist_ok=True)
    f = dest / d.suggested_filename
    await d.save_as(f)
    _note(f"Download gespeichert: {f}")


async def _idle_watch():
    while True:
        await asyncio.sleep(60)
        mins = settings.get("browser.idle_minutes", 20) or 0
        if B.ctx and mins and time.time() - B.last_use > mins * 60:
            await close()


async def close():
    if B.ctx:
        try:
            await B.ctx.close()
        except Exception:
            swallowed()
    B.ctx = None
    _note("Browser geschlossen")
    await _push()


def page():
    pages = _pages()
    if not pages:
        return None
    B.cur = max(0, min(B.cur, len(pages) - 1))
    return pages[B.cur]


async def _page():
    await _ensure()
    B.last_use = time.time()
    p = page()
    if not p:
        p = await B.ctx.new_page()
        p.on("download", lambda d: asyncio.create_task(_download(d)))
        B.cur = len(_pages()) - 1
    return p


async def frame(quality: int = 60) -> bytes | None:
    p = page()
    if not p:
        return None
    try:
        return await p.screenshot(type="jpeg", quality=quality, timeout=5000)
    except Exception:
        return None


async def _push():
    """Aktuelles Bild an das Dashboard schicken."""
    try:
        from .server import broadcast
        img = await frame(55)
        p = page()
        await broadcast({"type": "browser_frame", "img": base64.b64encode(img).decode() if img else "",
                         "url": p.url if p else "", "title": (await p.title()) if p else "", "tabs": status()["tabs"]})
    except Exception:
        swallowed()


async def _settle(p):
    try:
        await p.wait_for_load_state("domcontentloaded", timeout=8000)
    except Exception:
        swallowed()
    await asyncio.sleep(0.6)


async def snapshot(p, query: str = "") -> str:
    try:
        els = await p.evaluate(SNAP_JS)
    except Exception as e:
        els = [f"(Seite noch nicht bereit: {e})"]
    if query:
        toks = query.lower().split()
        els = [e for e in els if all(t in e.lower() for t in toks)] or ["(nichts passendes gefunden)"]
    try:
        text = await p.evaluate("() => (document.querySelector('main,article') || document.body).innerText.replace(/\\n{3,}/g, '\\n\\n').slice(0, 2500)")
    except Exception:
        text = ""
    title = ""
    try:
        title = await p.title()
    except Exception:
        swallowed()
    tabs = _pages()
    head = f"🌐 {title}\n{p.url}" + (f"\nTabs: {len(tabs)} (aktiv: {B.cur + 1})" if len(tabs) > 1 else "")
    from .features import untrusted
    return head + "\n\nBedienelemente (Nummer für click/type benutzen):\n" + "\n".join(els) + "\n\nSeitentext (Anfang):\n" + untrusted(text, "Webseite")


async def _el(p, ref):
    loc = p.locator(f'[data-fp="{int(ref)}"]')
    if await loc.count() == 0:
        await p.evaluate(SNAP_JS)
        if await loc.count() == 0:
            raise ValueError(f"Element [{ref}] gibt es nicht (mehr). Erst 'snapshot' machen und die neue Nummer nehmen.")
    return loc.first


async def act(a: dict, ctx=None) -> str:
    """Eine Browser-Aktion ausführen (vom Agenten)."""
    await _ensure()
    async with B.lock:
        try:
            return await _act(a, ctx)
        finally:
            asyncio.create_task(_push())


async def _act(a: dict, ctx) -> str:
    action = a.get("action", "snapshot")
    p = await _page()
    if action in ("open", "navigate"):
        url = (a.get("url") or "").strip()
        if not url:
            return "url fehlt."
        if not re.match(r"^[a-z]+:", url):
            url = "https://" + url
        if a.get("new_tab"):
            p = await B.ctx.new_page()
            B.cur = len(_pages()) - 1
        _note(f"öffnet {url}")
        try:
            await p.goto(url, timeout=30000, wait_until="domcontentloaded")
        except Exception as e:
            if "Timeout" not in str(e):
                return f"Konnte {url} nicht öffnen: {str(e)[:200]}"
        await _settle(p)
        return await snapshot(p)
    if action == "snapshot":
        return await snapshot(p)
    if action == "find":
        return await snapshot(p, a.get("text") or a.get("query") or "")
    if action == "text":
        from .features import untrusted
        t = await p.evaluate("() => (document.querySelector('main,article') || document.body).innerText")
        return f"🌐 {p.url}\n" + untrusted(t[: int(a.get("max_chars") or 15000)], "Webseite")
    if action == "click":
        el = await _el(p, a.get("ref"))
        label = ((await el.inner_text(timeout=2000)) if await el.count() else "") or (await el.get_attribute("value") or "") or (await el.get_attribute("aria-label") or "")
        if settings.get("browser.confirm_words", True) and RISKY.search(label or "") and ctx and ctx.approve:
            mode = settings.get("tools.approval", "ask")
            if mode == "deny":
                return "Abgelehnt: solche Klicks sind in den Einstellungen verboten."
            if mode == "ask" and "browser" not in (settings.get("tools.always_tools") or []):
                if not await ctx.approve("browser", f"Im Browser auf „{label.strip()[:80]}“ klicken\nSeite: {p.url}", a):
                    return "Der Nutzer hat diesen Klick NICHT erlaubt."
        _note(f"klickt [{a.get('ref')}] {label.strip()[:60]}")
        await el.scroll_into_view_if_needed(timeout=5000)
        await el.click(timeout=8000)
        await _settle(page() or p)
        return await snapshot(page() or p)
    if action == "type":
        el = await _el(p, a.get("ref"))
        if (await el.get_attribute("type") or "").lower() == "password" and not a.get("_from_vault"):
            return ("Passwörter nur aus dem Tresor: schreibe text=\"{{tresor:NAME}}\" (secret_list zeigt die Namen; fehlt es, frag mit secret_request). "
                    "Oder der Nutzer tippt es selbst im Dashboard unter „Browser“.")
        text = str(a.get("text", ""))
        _note(f"tippt in [{a.get('ref')}]" + (" (Geheimnis aus dem Tresor)" if a.get("_from_vault") else ""))
        try:
            await el.fill(text, timeout=8000)
        except Exception:
            await el.click(timeout=5000)
            await p.keyboard.type(text, delay=15)
        if a.get("enter"):
            await el.press("Enter")
            await _settle(p)
        return await snapshot(p)
    if action == "select":
        el = await _el(p, a.get("ref"))
        val = str(a.get("text") or a.get("value") or "")
        try:
            await el.select_option(label=val, timeout=5000)
        except Exception:
            await el.select_option(val, timeout=5000)
        return await snapshot(p)
    if action == "press":
        await p.keyboard.press(a.get("key") or "Enter")
        await _settle(p)
        return await snapshot(p)
    if action == "scroll":
        dy = -700 if (a.get("direction") or "down") == "up" else 700
        await p.mouse.wheel(0, dy)
        await asyncio.sleep(0.5)
        return await snapshot(p)
    if action in ("back", "forward", "reload"):
        try:
            await getattr(p, {"back": "go_back", "forward": "go_forward", "reload": "reload"}[action])(timeout=15000)
        except Exception:
            swallowed()
        await _settle(p)
        return await snapshot(p)
    if action == "screenshot" or action == "look":
        d = Path(settings.get("tools.workdir")) / "browser"
        d.mkdir(parents=True, exist_ok=True)
        f = d / f"seite_{int(time.time())}.png"
        await p.screenshot(path=str(f), full_page=bool(a.get("full_page")))
        from . import viewer
        await viewer.show({"path": str(f), "title": f"Browser: {(await p.title())[:60]}"}, ctx)
        if action == "look":
            from .features import describe_images
            desc = await describe_images([{"data": base64.b64encode(f.read_bytes()).decode(), "mime": "image/png"}], a.get("text") or "")
            return f"Bildschirmfoto der Seite ({p.url}) – Beschreibung:\n{desc}"
        return f"Bildschirmfoto gespeichert und in der Anzeige gezeigt: {f}"
    if action == "tabs":
        return "\n".join(f"{'→' if i == B.cur else ' '} [{i + 1}] {x.url}" for i, x in enumerate(_pages())) or "Keine Tabs."
    if action == "tab":
        i = int(a.get("ref") or 1) - 1
        pages = _pages()
        if not 0 <= i < len(pages):
            return f"Tab {i + 1} gibt es nicht."
        B.cur = i
        await pages[i].bring_to_front()
        return await snapshot(pages[i])
    if action == "close_tab":
        if len(_pages()) > 1:
            await p.close()
            B.cur = max(0, B.cur - 1)
            return await snapshot(page())
        return "Das ist der letzte Tab."
    if action == "close":
        await close()
        return "Browser geschlossen."
    if action == "wait":
        await asyncio.sleep(min(30, float(a.get("seconds") or 2)))
        return await snapshot(p)
    return "Unbekannte Aktion."


# ------------------------------------------------------------------ Eingriffe vom Dashboard (der Nutzer selbst)
async def user_input(b: dict) -> dict:
    await _ensure()
    B.last_use = time.time()
    k = b.get("kind")
    async with B.lock:
        p = await _page()
        try:
            if k == "goto":
                url = b.get("url", "").strip()
                if url and not re.match(r"^[a-z]+:", url):
                    url = ("https://" + url) if "." in url and " " not in url else "https://duckduckgo.com/?q=" + url
                await p.goto(url, timeout=30000, wait_until="domcontentloaded")
            elif k == "click":
                await p.mouse.click(float(b["x"]), float(b["y"]))
            elif k == "type":
                await p.keyboard.type(b.get("text", ""), delay=10)
            elif k == "key":
                await p.keyboard.press(b.get("key", "Enter"))
            elif k == "scroll":
                await p.mouse.wheel(0, float(b.get("dy", 500)))
            elif k in ("back", "forward", "reload"):
                await getattr(p, {"back": "go_back", "forward": "go_forward", "reload": "reload"}[k])(timeout=15000)
            elif k == "newtab":
                await B.ctx.new_page()
                B.cur = len(_pages()) - 1
            elif k == "tab":
                B.cur = int(b.get("i", 0))
            elif k == "closetab":
                if len(_pages()) > 1:
                    await p.close()
                    B.cur = max(0, B.cur - 1)
            elif k == "close":
                await close()
                return status()
            await asyncio.sleep(0.4)
        except Exception as e:
            _note(f"Fehler: {str(e)[:120]}")
    await _push()
    return status()


async def setup() -> str:
    """Lädt einen eigenen Chromium herunter, falls kein Browser installiert ist."""
    import sys
    pr = await asyncio.create_subprocess_exec(sys.executable, "-m", "playwright", "install", "chromium",
                                              stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT)
    out, _ = await pr.communicate()
    store.log("Browser einrichten: " + out.decode()[-300:], "info")
    return "Fertig." if pr.returncode == 0 else "Fehlgeschlagen: " + out.decode()[-300:]
