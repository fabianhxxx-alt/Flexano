#!/usr/bin/env python3
"""Fehlende Übersetzungen mit Flexano' eigenen KI-Modellen erzeugen.

  python tools/i18n_translate.py                 alle Sprachen, nur fehlende Texte
  python tools/i18n_translate.py en fr           nur diese Sprachen
  python tools/i18n_translate.py --model groq:llama-3.3-70b-versatile en
  python tools/i18n_translate.py --clean         veraltete Schlüssel entfernen
  python tools/i18n_translate.py --redo fr       eine Sprache komplett neu übersetzen

Benutzt die in Flexano eingerichteten Modelle (wie der Agent, Regler-Stufe aus den Einstellungen).
Jede Antwort wird geprüft: Platzhalter {…} und HTML-Tags müssen gleich bleiben, sonst wird der Text nochmal versucht
und notfalls ausgelassen (dann bleibt dort Englisch bzw. Deutsch). Fortschritt wird nach jedem Stapel gespeichert.
"""
from __future__ import annotations

import asyncio
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

from i18n_check import I18N, all_keys, check_pair, langs  # noqa: E402

BATCH = 40

NOTE = ("Du übersetzt die Oberfläche von Flexano, einem persönlichen KI-Assistenten für den PC, für ganz normale Nutzer. "
        "Übersetze jeden deutschen Text ins {name}. Regeln:\n"
        "- Kurz, natürlich und einfach, wie in bekannten Apps – keine wörtliche Übersetzung, keine Fachsprache.\n"
        "- Ansprache wie im Deutschen (Du-Form → die übliche informelle Form der Zielsprache; im Englischen einfach „you“).\n"
        "- Platzhalter in geschweiften Klammern wie {{n}} oder {{name}} genau so übernehmen, nicht übersetzen.\n"
        "- HTML-Tags (<b>, <br>, <a …>) und Emojis/Symbole unverändert lassen.\n"
        "- Namen nicht übersetzen: Flexano, Telegram, Discord, Slack, Matrix, Signal, Ollama, API, Key, MCP, Werte in Anführungszeichen, "
        "Befehle mit / (z. B. /hilfe), Dateinamen, Tastenkürzel.\n"
        "- Satzzeichen und Groß-/Kleinschreibung am Anfang wie im Original (Knöpfe bleiben Knöpfe, Sätze bleiben Sätze).\n"
        "Antworte NUR mit einem JSON-Objekt {{\"<Nummer>\": \"<Übersetzung>\", …}} mit denselben Nummern.")


def load(lang: str) -> dict:
    f = I18N / f"{lang}.json"
    return json.loads(f.read_text("utf-8")) if f.exists() else {}


def save(lang: str, tab: dict):
    f = I18N / f"{lang}.json"
    f.write_text(json.dumps(dict(sorted(tab.items())), ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


async def ask(models: list[str], lang: str, items: list[str], en: dict) -> dict:
    from flexano.agent import llm
    from flexano.i18n import NAMES_DE
    from flexano.providers import extract_json_objects

    lines = []
    for i, k in enumerate(items):
        hint = f"   (Englisch: {en[k]})" if lang != "en" and en.get(k) else ""
        lines.append(f"{i}: {json.dumps(k, ensure_ascii=False)}{hint}")
    msgs = [{"role": "system", "content": NOTE.format(name=NAMES_DE.get(lang, lang))},
            {"role": "user", "content": "\n".join(lines)}]
    rep = await llm(models, msgs, None, lambda ev: asyncio.sleep(0), purpose="Übersetzen", json_hint=True)
    objs = extract_json_objects(rep.text or "")
    data = next((o for o in objs if isinstance(o, dict)), {})
    out = {}
    for i, k in enumerate(items):
        v = data.get(str(i))
        if isinstance(v, str) and v.strip() and not check_pair(k, v):
            out[k] = v
    return out


async def run(lang: str, keys: set[str], models: list[str], redo: bool, clean: bool):
    tab = {} if redo else load(lang)
    if clean:
        tab = {k: v for k, v in tab.items() if k in keys}
    en = load("en")
    todo = sorted(k for k in keys if not tab.get(k))
    print(f"{lang}: {len(todo)} von {len(keys)} fehlen", flush=True)
    for tries in range(2):  # zweiter Durchgang für ausgelassene Texte
        rest = [k for k in todo if not tab.get(k)]
        for i in range(0, len(rest), BATCH):
            part = rest[i:i + BATCH]
            t0 = time.time()
            try:
                got = await ask(models, lang, part, en)
            except Exception as e:
                print(f"  ! Stapel {i // BATCH + 1}: {e}", flush=True)
                got = {}
            tab.update(got)
            save(lang, tab)
            print(f"  {lang} {min(i + BATCH, len(rest))}/{len(rest)} · {len(got)} ok · {time.time() - t0:.0f}s", flush=True)
    left = [k for k in keys if not tab.get(k)]
    if left:
        print(f"  {lang}: {len(left)} Texte ohne Übersetzung (bleiben Englisch/Deutsch)")
    save(lang, tab)


async def main():
    args = [a for a in sys.argv[1:]]
    model = None
    if "--model" in args:
        i = args.index("--model")
        model = args[i + 1]
        del args[i:i + 2]
    redo, clean = "--redo" in args, "--clean" in args
    sel = [a for a in args if not a.startswith("--")] or langs()
    from flexano.agent import roles
    from flexano.config import settings
    R = roles(int(settings.get("regler.level", 0)))
    models = [model] if model else list(dict.fromkeys((R.get("planner") or []) + (R.get("worker") or [])))
    print("Modelle:", ", ".join(models))
    keys = all_keys()
    if "en" in sel:  # Englisch zuerst – dient den anderen als Hilfe
        sel = ["en"] + [x for x in sel if x != "en"]
    for lang in sel:
        await run(lang, keys, models, redo, clean)


if __name__ == "__main__":
    asyncio.run(main())
