"""Lokale KI-Modelle (Ollama, LM Studio, llama.cpp, Jan): erkennen, empfehlen, herunterladen, fest eintragen."""
from __future__ import annotations
from .fehler import swallowed

import json
import os
import platform
import shutil

from .config import settings
from . import providers, store

ENGINES = {"ollama": "http://localhost:11434", "lmstudio": "http://localhost:1234", "llamacpp": "http://localhost:8080", "jan": "http://localhost:1337"}
PULLS: dict = {}


def hardware() -> dict:
    from . import osapi
    ram = osapi.ram_gb()
    gpu = ""
    if shutil.which("nvidia-smi"):
        gpu = "NVIDIA"
    elif osapi.IS_MAC and platform.machine() == "arm64":
        gpu = "Apple Silicon"
    return {"ram_gb": round(ram, 1), "cpus": os.cpu_count() or 1, "gpu": gpu}


def recommend(ram: float) -> dict:
    if ram < 4:
        return {"level": "sehr klein", "models": [("qwen3:0.6b", "0,5 GB", "winzig, für einfache Sachen"), ("gemma3:1b", "0,8 GB", "klein, ordentlich auf Deutsch"),
                                                  ("llama3.2:1b", "1,3 GB", "klein")],
                "hint": "Dein PC hat wenig Arbeitsspeicher. Lokale Modelle laufen, sind aber langsam und deutlich schwächer als die Cloud-Modelle. "
                        "Gut für: Datenschutz-Notfall, einfache Fragen, Weckwort/Sprache. Für richtige Arbeit lieber Cloud."}
    if ram < 9:
        return {"level": "klein", "models": [("qwen3:4b", "2,6 GB", "gute Allround-Wahl"), ("gemma3:4b", "3,3 GB", "kann auch Bilder sehen"), ("llama3.2:3b", "2 GB", "schnell")],
                "hint": "Kleine Modelle laufen flüssig. Für schwierige Aufgaben sind Cloud-Modelle besser."}
    if ram < 17:
        return {"level": "mittel", "models": [("qwen3:8b", "5,2 GB", "stark für die Größe"), ("gemma3:12b", "8 GB", "sehr gut, kann Bilder sehen"), ("mistral-nemo", "7 GB", "gut auf Deutsch")],
                "hint": "Mittlere Modelle sind brauchbar für die meisten Alltagsaufgaben."}
    return {"level": "groß", "models": [("qwen3:14b", "9 GB", "sehr stark"), ("gpt-oss:20b", "14 GB", "offenes OpenAI-Modell"), ("gemma3:27b", "17 GB", "sehr gut")],
            "hint": "Dein PC schafft auch große Modelle."}


async def status() -> dict:
    out = {"engines": {}, "hardware": hardware()}
    out["recommend"] = recommend(out["hardware"]["ram_gb"])
    for name, base in ENGINES.items():
        info = {"running": False, "models": [], "installed": bool(shutil.which(name)) if name == "ollama" else None}
        try:
            if name == "ollama":
                r = await providers.http().get(base + "/api/tags", timeout=3)
                if r.status_code == 200:
                    info["running"] = True
                    info["models"] = [{"name": m["name"], "size_gb": round(m.get("size", 0) / 1e9, 1)} for m in r.json().get("models", [])]
            else:
                r = await providers.http().get(base + "/v1/models", timeout=3)
                if r.status_code == 200:
                    info["running"] = True
                    info["models"] = [{"name": m.get("id"), "size_gb": None} for m in r.json().get("data", [])]
        except Exception:
            swallowed()
        out["engines"][name] = info
    out["local_only"] = bool(settings.get("models.local_only"))
    out["pulls"] = PULLS
    out["in_roles"] = {k: [m for m in (settings.get(f"models.{k}") or []) if m.split(":", 1)[0] in ENGINES] for k in ("free_main", "free_fast", "free_checker", "vision", "local")}
    return out


async def pull(name: str, broadcast=None):
    PULLS[name] = {"status": "startet", "pct": 0}
    try:
        async with providers.http().stream("POST", ENGINES["ollama"] + "/api/pull", json={"name": name}, timeout=None) as r:
            async for line in r.aiter_lines():
                if not line.strip():
                    continue
                d = json.loads(line)
                pct = int(100 * d["completed"] / d["total"]) if d.get("total") and d.get("completed") else PULLS[name]["pct"]
                PULLS[name] = {"status": d.get("status", ""), "pct": pct}
                if broadcast:
                    await broadcast({"type": "local_pull", "name": name, **PULLS[name]})
        PULLS[name] = {"status": "fertig", "pct": 100}
        use(f"ollama:{name}", "local")
    except Exception as e:
        PULLS[name] = {"status": f"Fehler: {str(e)[:120]}", "pct": 0}
    if broadcast:
        await broadcast({"type": "local_pull", "name": name, **PULLS[name]})


def use(ref: str, role: str) -> dict:
    """Lokales Modell fest eintragen (Hauptmodell, Ersatz, Schnellmodell, Bild-Modell oder Lokal-Liste)."""
    key = {"main": "free_main", "fallback": "free_main", "fast": "free_fast", "checker": "free_checker", "vision": "vision", "local": "local"}.get(role, "local")
    lst = [m for m in (settings.get(f"models.{key}") or []) if m != ref]
    lst = [ref] + lst if role in ("main", "fast", "checker", "vision", "local") else lst + [ref]
    settings.set(f"models.{key}", lst)
    if key != "local":
        loc = [m for m in (settings.get("models.local") or []) if m != ref]
        settings.set("models.local", [ref] + loc)
    store.log(f"Lokales Modell {ref} eingetragen als {role}")
    return {"ok": True, key: lst}


async def delete(name: str) -> bool:
    r = await providers.http().request("DELETE", ENGINES["ollama"] + "/api/delete", json={"name": name}, timeout=30)
    for key in ("free_main", "free_fast", "free_checker", "vision", "local"):
        settings.set(f"models.{key}", [m for m in (settings.get(f"models.{key}") or []) if m != f"ollama:{name}"])
    return r.status_code == 200
