#!/usr/bin/env python3
"""Übersetzungen prüfen: sammelt alle Texte, die übersetzt werden, und zeigt pro Sprache, was fehlt.

  python tools/i18n_check.py            Übersicht (fehlend / veraltet / Platzhalter-Fehler)
  python tools/i18n_check.py --strict   Fehlercode 1, wenn Englisch unvollständig ist oder Platzhalter nicht stimmen
  python tools/i18n_check.py --list     alle Schlüssel ausgeben

Quellen: t("…") in Python und app.js, feste Texte in index.html (wie translateStatic in app.js),
Einstellungs-Bezeichnungen (config.SCHEMA) und Chat-Befehle (befehle.py).
"""
from __future__ import annotations

import ast
import json
import re
import sys
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PKG = ROOT / "flexano"
I18N = PKG / "i18n"
sys.path.insert(0, str(ROOT))

PH = re.compile(r"\{(\w+)\}")
TAG = re.compile(r"</?([a-zA-Z][\w-]*)")


# ------------------------------------------------------------------ Python
def py_keys() -> set[str]:
    out: set[str] = set()
    for f in PKG.rglob("*.py"):
        if "vendor" in f.parts:
            continue
        try:
            tree = ast.parse(f.read_text("utf-8"))
        except SyntaxError as e:
            print(f"Syntaxfehler in {f}: {e}")
            continue
        for n in ast.walk(tree):
            if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in ("t", "_t", "_tr") and n.args:
                a = n.args[0]
                if isinstance(a, ast.Constant) and isinstance(a.value, str):
                    out.add(a.value)
    from flexano import befehle
    from flexano.config import SCHEMA
    for label, help_, _typ, _opts in SCHEMA.values():
        out.update(x for x in (label, help_) if x)
    for lst in (befehle.COMMANDS, befehle.DASHBOARD_ONLY):
        for _c, d, ch in lst:
            out.add(d)
            out.update(lbl for _v, lbl in (ch or []))
    out.update(getattr(befehle, "MEMORY_LEVELS", {}).values())
    from flexano.agent import REGLER_TEXT, STRENGTH
    out.update(REGLER_TEXT.values())
    out.update(v["label"] for v in STRENGTH.values() if v.get("label"))
    return out


# ------------------------------------------------------------------ JavaScript
JS_CALL = re.compile(r"""(?<![\w.$])t\(\s*("(?:[^"\\\n]|\\.)*"|'(?:[^'\\\n]|\\.)*'|`(?:[^`\\$]|\\.)*`)\s*[,)]""")


def _js_str(lit: str) -> str:
    q, body = lit[0], lit[1:-1]
    if q == '"':
        return json.loads(lit, strict=False)
    body = body.replace('\\' + q, q)
    return json.loads('"' + body.replace('"', '\\"') + '"', strict=False) if "\\" in body else body


def js_keys() -> set[str]:
    out: set[str] = set()
    for f in [PKG / "web" / "app.js", *sorted((PKG / "web" / "js").glob("*.js")), PKG / "web" / "index.html", PKG / "web" / "viewer3d.html"]:
        if f.exists():
            for m in JS_CALL.finditer(f.read_text("utf-8")):
                try:
                    out.add(_js_str(m.group(1)))
                except Exception:
                    pass
    return out


# ------------------------------------------------------------------ index.html (feste Texte)
SKIP_TAGS = {"script", "style", "textarea", "pre", "code"}
SKIP_IDS = {"msgs", "chatlog"}
ATTRS = ("title", "placeholder", "aria-label", "data-tip", "data-l")
VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr", "use", "path", "circle", "rect", "line", "polyline", "polygon"}


class _P(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack: list[bool] = []
        self.out: set[str] = set()

    def _skip(self) -> bool:
        return any(self.stack)

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        skip = tag in SKIP_TAGS or "data-no-i18n" in a or a.get("id") in SKIP_IDS or "contenteditable" in a
        if not (self._skip() or skip):
            for k in ATTRS:
                v = (a.get(k) or "").strip()
                if v and _wordy(v):
                    self.out.add(v)
        if tag not in VOID:
            self.stack.append(skip)

    def handle_startendtag(self, tag, attrs):
        a = dict(attrs)
        if not self._skip():
            for k in ATTRS:
                v = (a.get(k) or "").strip()
                if v and _wordy(v):
                    self.out.add(v)

    def handle_endtag(self, tag):
        if tag not in VOID and self.stack:
            self.stack.pop()

    def handle_data(self, data):
        k = data.strip()
        if k and not self._skip() and _wordy(k):
            self.out.add(k)


def _wordy(s: str) -> bool:
    """Nur Texte mit Buchstaben (keine reinen Zahlen/Symbole)."""
    return bool(re.search(r"[A-Za-zÄÖÜäöüß]{2,}", s))


def html_keys() -> set[str]:
    out: set[str] = set()
    for name in ("index.html", "viewer3d.html"):
        p = _P()
        p.feed((PKG / "web" / name).read_text("utf-8"))
        out |= p.out
    return out


def all_keys() -> set[str]:
    return py_keys() | js_keys() | html_keys()


# ------------------------------------------------------------------ Prüfen
def check_pair(src: str, dst: str) -> str | None:
    """Platzhalter und HTML-Tags müssen gleich bleiben."""
    if sorted(PH.findall(src)) != sorted(PH.findall(dst)):
        return "Platzhalter"
    if sorted(TAG.findall(src)) != sorted(TAG.findall(dst)):
        return "HTML-Tags"
    return None


def langs() -> list[str]:
    from flexano.i18n import LANGS
    return [k for k in LANGS if k != "de"]


def main():
    keys = all_keys()
    if "--list" in sys.argv:
        for k in sorted(keys):
            print(json.dumps(k, ensure_ascii=False))
        return
    print(f"{len(keys)} Texte zum Übersetzen")
    bad_en = False
    for lang in langs():
        f = I18N / f"{lang}.json"
        tab = json.loads(f.read_text("utf-8")) if f.exists() else {}
        missing = [k for k in keys if not tab.get(k)]
        stale = [k for k in tab if k not in keys]
        wrong = [k for k, v in tab.items() if v and check_pair(k, v)]
        print(f"  {lang}: {len(keys) - len(missing)}/{len(keys)} übersetzt · {len(stale)} veraltet · {len(wrong)} Platzhalter/Tag-Fehler")
        for k in wrong[:5]:
            print(f"     ✘ {check_pair(k, tab[k])}: {k[:70]!r} → {tab[k][:70]!r}")
        if lang == "en" and (missing or wrong):
            bad_en = True
        if wrong and lang != "en":
            bad_en = bad_en or "--strict-all" in sys.argv
    if "--strict" in sys.argv and bad_en:
        print("Englisch ist unvollständig oder fehlerhaft.")
        sys.exit(1)


if __name__ == "__main__":
    main()
