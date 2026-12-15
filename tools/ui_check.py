#!/usr/bin/env python3
"""Oberflächen-Test: öffnet jede Seite des laufenden Dashboards in einem unsichtbaren Browser und meldet JavaScript-Fehler.

  python tools/ui_check.py [http://localhost:8765]

Braucht ein laufendes Flexano und Chromium von Playwright (python -m playwright install chromium).
Fehlercode 1, wenn auf irgendeiner Seite ein Fehler auftritt.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

URL = (sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8765").rstrip("/")
APP = Path(__file__).resolve().parent.parent / "flexano" / "web" / "app.js"
# alle Seiten aus PAGES in app.js (z. B.  home: ["🏠", …)
PAGES = re.findall(r"(?:^|[{,])\s*(\w+): \[\"[^\"]+\", t\(", APP.read_text("utf-8").split("const PAGES = {", 1)[1].split("};", 1)[0])


OVERLAP_JS = """(name) => {
  const out = [];
  for (const i of document.querySelectorAll('#p-' + name + ' input, #p-' + name + ' textarea')) {
    if (!i.offsetParent || ['checkbox', 'radio', 'range', 'file', 'hidden'].includes(i.type) || i.classList.contains('fx-hidden')) continue;
    const r = i.getBoundingClientRect();
    for (const b of i.parentElement.children) {
      if (b === i || !b.offsetParent || !(b.matches('button, .btn, a.btn'))) continue;
      const q = b.getBoundingClientRect();
      const ox = Math.min(r.right, q.right) - Math.max(r.left, q.left), oy = Math.min(r.bottom, q.bottom) - Math.max(r.top, q.top);
      if (ox > 2 && oy > 2) out.push((i.id || i.placeholder || 'Feld').slice(0, 40) + ' <-> ' + b.textContent.trim().slice(0, 20));
    }
  }
  return out;
}"""


NARROW_JS = """(name) => {
  const out = [];
  for (const i of document.querySelectorAll('#p-' + name + ' textarea, #p-' + name + ' input')) {
    if (!i.offsetParent || i.classList.contains('fx-hidden')) continue;
    if (i.tagName === 'INPUT' && !['text', 'search', 'email', 'url', 'password', ''].includes(i.getAttribute('type') || '')) continue;
    const w = i.getBoundingClientRect().width, min = i.tagName === 'TEXTAREA' ? 220 : 140;
    if (w > 0 && w < min) out.push((i.id || i.placeholder || 'Feld').slice(0, 40) + ' (' + Math.round(w) + ' px)');
  }
  return out;
}"""


def narrow(page, name: str) -> list[str]:
    """Design-Regel (Handy): Text-Felder dürfen nicht zusammengequetscht sein (man müsste darin scrollen)."""
    return ["Eingabefeld zu schmal: " + x for x in page.evaluate(NARROW_JS, name)]


SEG_JS = """(name) => [...document.querySelectorAll('#p-' + name + ' .seg')].filter((s) => s.offsetParent).filter((s) => {
  const kids = [...s.children].filter((c) => c.offsetParent);
  const r = s.getBoundingClientRect();
  return s.scrollWidth > s.clientWidth + 2 || r.right > innerWidth + 1 || kids.some((c) => c.getBoundingClientRect().right > r.right + 1);
}).map((s) => (s.id || s.textContent.trim()).slice(0, 50))"""


def segs(page, name: str) -> list[str]:
    """Design-Regel (Handy): Auswahl-Schalter dürfen nicht umbrechen oder überstehen."""
    return ["Auswahl-Schalter bricht um/steht über: " + x for x in page.evaluate(SEG_JS, name)]


WIDE_JS = """(name) => {
  // Steht irgendetwas seitlich über den Bildschirm? (Ursache für seitliches Scrollen / abgeschnittenen Text)
  const W = document.documentElement.clientWidth, out = [];
  const clipped = (el) => { for (let p = el.parentElement; p && p !== document.body; p = p.parentElement) { const o = getComputedStyle(p).overflowX; if (o !== 'visible') return p.getBoundingClientRect().right <= W + 1; } return false; };
  for (const el of document.querySelectorAll('#p-' + name + ' *, .composer *, header *, .topbar *')) {
    if (!el.offsetParent) continue;
    const r = el.getBoundingClientRect();
    if (r.width === 0 || r.right <= W + 1 || clipped(el)) continue;
    if ([...el.children].some((c) => c.offsetParent && c.getBoundingClientRect().right > W + 1)) continue;  // nur das innerste Element melden
    out.push(el.tagName.toLowerCase() + (el.id ? '#' + el.id : '') + (typeof el.className === 'string' && el.className ? '.' + el.className.trim().split(/\\s+/)[0] : '') + ' (bis ' + Math.round(r.right) + ' px)');
  }
  return [...new Set(out)].slice(0, 6);
}"""


def wide(page, name: str) -> list[str]:
    """Design-Regel (Handy): Nichts darf seitlich über den Bildschirm hinausragen."""
    return ["Ragt über den Bildschirmrand: " + x for x in page.evaluate(WIDE_JS, name)]


FIT_JS = """(name) => {
  const out = [];
  const cv = document.createElement('canvas').getContext('2d');
  for (const el of document.querySelectorAll('#p-' + name + ' textarea, #p-' + name + ' input, .composer textarea')) {
    if (!el.offsetParent || !el.placeholder || el.value || el.classList.contains('fx-hidden')) continue;
    if (el.tagName === 'INPUT' && !['text', 'search', 'email', 'url', 'password', ''].includes(el.getAttribute('type') || '')) continue;
    const cs = getComputedStyle(el); cv.font = cs.fontWeight + ' ' + cs.fontSize + ' ' + cs.fontFamily;
    const room = el.clientWidth - parseFloat(cs.paddingLeft) - parseFloat(cs.paddingRight);
    if (el.tagName === 'TEXTAREA' && el.rows <= 1 && cv.measureText(el.placeholder).width > room + 2) out.push('Platzhalter zu lang: ' + (el.id || '') + ' „' + el.placeholder.slice(0, 40) + '“');
  }
  for (const bar of document.querySelectorAll('.chatbar, .composer .tools')) {
    if (!bar.offsetParent || (name !== 'chat' && !bar.closest('#p-' + name))) continue;
    const tops = new Set([...bar.children].filter((c) => c.offsetParent && getComputedStyle(c).position !== 'absolute').map((c) => Math.round((c.getBoundingClientRect().top + c.getBoundingClientRect().bottom) / 20)));
    if (tops.size > 1) out.push('Leiste bricht in 2 Zeilen um: ' + bar.className);
  }
  return out;
}"""


def fits(page, name: str) -> list[str]:
    """Design-Regel (Handy): Platzhalter passen ins Feld, Kopf- und Eingabeleiste bleiben einzeilig."""
    return page.evaluate(FIT_JS, name)


def overlaps(page, name: str) -> list[str]:
    """Design-Regel: Ein Knopf darf nie über einem Eingabefeld liegen (sonst läuft der Text unter den Knopf)."""
    return ["Knopf liegt über dem Eingabefeld: " + x for x in page.evaluate(OVERLAP_JS, name)]


def main() -> int:
    bad = 0
    with sync_playwright() as p:
        b = p.chromium.launch()
        page = b.new_page()
        errors: list[str] = []
        page.on("pageerror", lambda e: errors.append(f"JS-Fehler: {e}"))
        page.on("console", lambda m: errors.append(f"Konsole: {m.text}") if m.type == "error" else None)
        page.goto(URL + "/", wait_until="networkidle")
        page.wait_for_timeout(1600)  # frische Installation springt nach 1,2 s zum Einrichtungs-Assistenten
        if errors:
            print("Start:", *errors, sep="\n  ")
            return 1
        for name in PAGES:
            errors.clear()
            page.evaluate(f"show({name!r})")
            page.wait_for_timeout(700)
            visible = page.evaluate(f"!!document.querySelector('#p-{name}.on')")
            if not visible:
                errors.append("Seite wird nicht angezeigt")
            # Design-Regel: keine System-Dropdowns/-Kalender (eckig, je nach Betriebssystem anders) – alles muss Flexano-Optik haben
            raw = page.evaluate(f"[...document.querySelectorAll('#p-{name} select')].filter(s => !s.multiple && !s.classList.contains('fx-hidden') && s.offsetParent).map(s => s.id || s.name || s.outerHTML.slice(0, 60))")
            if raw:
                errors.append("System-Dropdown ohne Flexano-Optik: " + ", ".join(raw[:5]))
            errors += overlaps(page, name)
            raw = page.evaluate(f"[...document.querySelectorAll('#p-{name} input')].filter(i => ['date', 'time', 'datetime-local', 'month', 'week'].includes(i.type) && !i.classList.contains('fx-hidden') && i.offsetParent).map(i => i.id || i.name || i.outerHTML.slice(0, 60))")
            if raw:
                errors.append("System-Kalender/-Uhrzeit ohne Flexano-Optik: " + ", ".join(raw[:5]))
            print(("OK   " if not errors else "FEHL ") + name)
            for e in errors:
                print("     " + e[:300])
            bad += bool(errors)
        # dieselbe Prüfung in Handy-Breite (dort wird es eng)
        page.set_viewport_size({"width": 390, "height": 844})
        page.reload(wait_until="networkidle")
        for name in PAGES:
            page.evaluate(f"show({name!r})")
            page.wait_for_timeout(400)
            o = overlaps(page, name) + narrow(page, name) + segs(page, name) + wide(page, name) + fits(page, name)
            if o:
                print("FEHL " + name + " (Handy)")
                for e in o:
                    print("     " + e[:300])
                bad += 1
        b.close()
    print(f"{len(PAGES) - bad}/{len(PAGES)} Seiten ohne Fehler")
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
