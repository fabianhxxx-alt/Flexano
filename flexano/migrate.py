"""Umzug & Sync: Wissen und Skills zwischen Flexano, Hermes Agent und OpenClaw übertragen – in beide Richtungen,
einmalig oder dauerhaft abgeglichen.

Hermes   (~/.hermes):              memories/MEMORY.md, memories/USER.md (Einträge mit „§“ getrennt), SOUL.md,
                                    skills/<kategorie>/<name>/SKILL.md, cron/jobs.json
OpenClaw (~/.openclaw/workspace):  MEMORY.md, USER.md (Markdown-Listen), SOUL.md, memory/JJJJ-MM-TT.md (Tagebuch),
                                    skills/<name>/SKILL.md  (+ ~/.openclaw/skills)
"""
from __future__ import annotations

import json
import os
import re
import shutil
import time
from pathlib import Path

from .config import SKILLS_DIR, settings
from . import store
from .i18n import t as _t

ITEMS = {"memory": "Notizen (MEMORY.md)", "user": "Wissen über dich (USER.md)", "persona": "Persönlichkeit (SOUL.md)",
         "skills": "Skills", "diary": "Tagebuch-Notizen → Wissensbasis", "jobs": "Zeitpläne"}


def items_labels() -> dict:
    """Bezeichnungen in der Sprache der Oberfläche (für das Dashboard)."""
    return {"memory": _t("Notizen (MEMORY.md)"), "user": _t("Wissen über dich (USER.md)"), "persona": _t("Persönlichkeit (SOUL.md)"),
            "skills": _t("Skills"), "diary": _t("Tagebuch-Notizen → Wissensbasis"), "jobs": _t("Zeitpläne")}


# ------------------------------------------------------------------ Wo liegen Hermes und OpenClaw?
def default_path(kind: str) -> Path:
    if kind == "hermes":
        return Path(os.environ.get("HERMES_HOME") or Path.home() / ".hermes").expanduser()
    return Path(os.environ.get("OPENCLAW_HOME") or Path.home() / ".openclaw").expanduser()


def target_path(kind: str) -> Path:
    p = (settings.get(f"sync.{kind}.path") or "").strip()
    return Path(p).expanduser() if p else default_path(kind)


def _oc_workspace(base: Path) -> Path:
    # Man kann den OpenClaw-Ordner oder direkt den Workspace angeben
    return base if (base / "SOUL.md").exists() or (base / "MEMORY.md").exists() or base.name.startswith("workspace") else base / "workspace"


def paths(kind: str, base: Path | None = None) -> dict:
    base = base or target_path(kind)
    if kind == "hermes":
        return {"base": base, "memory": base / "memories" / "MEMORY.md", "user": base / "memories" / "USER.md", "persona": base / "SOUL.md",
                "skills": [base / "skills"], "skills_write": base / "skills" / "flexano", "jobs": base / "cron" / "jobs.json", "diary": None}
    ws = _oc_workspace(base)
    return {"base": base, "memory": ws / "MEMORY.md", "user": ws / "USER.md", "persona": ws / "SOUL.md",
            "skills": [ws / "skills", base / "skills"], "skills_write": ws / "skills", "jobs": None, "diary": ws / "memory"}


def detect() -> dict:
    out = {}
    for kind in ("hermes", "openclaw"):
        p = paths(kind)
        found = p["base"].exists()
        out[kind] = {"path": str(p["base"]), "found": found, "label": "Hermes Agent" if kind == "hermes" else "OpenClaw",
                     "sync": settings.get(f"sync.{kind}") or {}, "counts": preview(kind)["counts"] if found else {}}
    return out


# ------------------------------------------------------------------ Lesen & Schreiben der fremden Formate
def _read_entries(path: Path | None, kind: str) -> list[str]:
    if not path or not path.exists():
        return []
    txt = path.read_text("utf-8", "replace")
    if kind == "hermes":
        return [e.strip() for e in txt.split("§") if e.strip()]
    # OpenClaw: Markdown – Listenpunkte sind Einträge; Absätze ohne Liste als ganzer Eintrag
    entries, para = [], []
    for line in txt.splitlines():
        s = line.strip()
        if s.startswith("#") or s.startswith("<!--"):
            if para:
                entries.append(" ".join(para)); para = []
            continue
        m = re.match(r"^[-*+]\s+(.*)", s)
        if m:
            if para:
                entries.append(" ".join(para)); para = []
            entries.append(m.group(1).strip())
        elif s:
            para.append(s)
        elif para:
            entries.append(" ".join(para)); para = []
    if para:
        entries.append(" ".join(para))
    return [e for e in entries if len(e) > 2]


def _backup(path: Path):
    if path.exists():
        b = path.with_name(f"{path.name}.flexano-sicherung-{time.strftime('%Y%m%d-%H%M%S')}")
        if not any(path.parent.glob(f"{path.name}.flexano-sicherung-{time.strftime('%Y%m%d')}*")):  # eine Sicherung pro Tag reicht
            shutil.copy2(path, b)


def _write_entries(path: Path, entries: list[str], kind: str, title: str):
    path.parent.mkdir(parents=True, exist_ok=True)
    _backup(path)
    if kind == "hermes":
        path.write_text("\n§\n".join(entries), "utf-8")
    else:
        old = path.read_text("utf-8") if path.exists() else ""
        head = old.split("\n- ")[0].strip() if old.strip().startswith("#") else f"# {title}"
        head = "\n".join(l for l in head.splitlines() if not re.match(r"^[-*+]\s", l.strip()))
        path.write_text(head.strip() + "\n\n" + "\n".join(f"- {e}" for e in entries) + "\n", "utf-8")


def _norm(t: str) -> str:
    return re.sub(r"\W+", " ", t.lower()).strip()


def _merge(a: list[str], b: list[str]) -> list[str]:
    """Vereinigung ohne Doppelte (fast gleiche Einträge zählen als gleich)."""
    out, seen = [], []
    for e in a + b:
        n = set(_norm(e).split())
        if not n:
            continue
        if any(len(n & s) / max(len(n), 1) >= 0.85 for s in seen):
            continue
        seen.append(n)
        out.append(e.strip())
    return out


def _skill_dirs(roots: list[Path], skip: str = "") -> dict[str, Path]:
    out = {}
    for r in roots:
        if r and r.exists():
            for p in r.rglob("SKILL.md"):
                if skip and skip in p.parts:
                    continue
                s = store._parse_skill(p)
                if s and s["name"] not in out:
                    out[s["name"]] = p.parent
    return out


def _flexano_skills(exclude_from: str = "") -> dict[str, Path]:
    out = {}
    for s in store.skills_all():
        d = Path(s["path"]).parent
        if exclude_from and f"von-{exclude_from}" in d.parts:
            continue  # was von dort kam, nicht zurückschicken
        if "importiert" in d.parts:
            continue
        out[s["name"]] = d
    return out


# ------------------------------------------------------------------ Vorschau
def preview(kind: str) -> dict:
    p = paths(kind)
    flexano_mem, flexano_user = store.mem_entries("memory"), store.mem_entries("user")
    their_mem, their_user = _read_entries(p["memory"], kind), _read_entries(p["user"], kind)
    theirs = _skill_dirs(p["skills"], skip="flexano" if kind == "hermes" else "")
    mine = _flexano_skills(kind)
    have = {s["name"] for s in store.skills_all()}
    jobs = _read_jobs(p) if p["jobs"] else []
    diary = sorted(p["diary"].glob("*.md")) if p["diary"] and p["diary"].exists() else []
    new_mem = len(_merge(flexano_mem, their_mem)) - len(_merge(flexano_mem, []))
    new_user = len(_merge(flexano_user, their_user)) - len(_merge(flexano_user, []))
    return {"counts": {
        "import": {"memory": max(0, new_mem), "user": max(0, new_user), "skills": len([n for n in theirs if n not in have]),
                   "persona": 1 if p["persona"].exists() else 0, "jobs": len(jobs), "diary": len(diary)},
        "export": {"memory": max(0, len(_merge(their_mem, flexano_mem)) - len(_merge(their_mem, []))),
                   "user": max(0, len(_merge(their_user, flexano_user)) - len(_merge(their_user, []))),
                   "skills": len([n for n in mine if n not in theirs]), "persona": 1},
        "theirs": {"memory": len(their_mem), "user": len(their_user), "skills": len(theirs)}}}


def _read_jobs(p) -> list[dict]:
    try:
        data = json.loads(p["jobs"].read_text("utf-8"))
        jobs = data.get("jobs", data) if isinstance(data, dict) else data
        if isinstance(jobs, dict):
            jobs = [{**v, "id": v.get("id") or k} for k, v in jobs.items()]
        return [j for j in jobs if isinstance(j, dict) and j.get("prompt")]
    except Exception:
        return []


# ------------------------------------------------------------------ Übertragen
def import_from(kind: str, items: list[str]) -> list[str]:
    from . import features
    p = paths(kind)
    label = "Hermes" if kind == "hermes" else "OpenClaw"
    log = []
    for tgt in ("memory", "user"):
        if tgt in items:
            mine = store.mem_entries(tgt)
            merged = _merge(mine, _read_entries(p[tgt], kind))
            if len(merged) > len(mine):
                features.checkpoint(store.MEM_FILES[tgt], f"Import von {label}")
                store.mem_write(tgt, store.SEP.join(merged))
            log.append(_t("{name}: {n} neue Einträge", name=items_labels()[tgt], n=len(merged) - len(mine)))
    if "persona" in items and p["persona"].exists():
        soul = p["persona"].read_text("utf-8").strip()
        if soul:
            settings.set("general.persona", soul[:6000])
            log.append(_t("Persönlichkeit übernommen (SOUL.md)"))
    if "skills" in items:
        n = 0
        have = {s["name"] for s in store.skills_all()}
        for name, d in _skill_dirs(p["skills"], skip="flexano" if kind == "hermes" else "").items():
            if name in have:
                continue
            dest = SKILLS_DIR / f"von-{kind}" / store._slug(name)
            shutil.copytree(d, dest, dirs_exist_ok=True, ignore=shutil.ignore_patterns("*.pyc", "__pycache__", "node_modules", ".git"))
            n += 1
        log.append(_t("Skills: {n} übernommen", n=n))
    if "diary" in items and p["diary"] and p["diary"].exists():
        n = 0
        known = {d["name"] for d in features.knowledge_list()}
        for f in sorted(p["diary"].glob("*.md")):
            nm = f"{label}-Tagebuch {f.stem}"
            if nm not in known:
                features.knowledge_add(f, nm)
                n += 1
        log.append(_t("Tagebuch: {n} Tage in die Wissensbasis", n=n))
    if "jobs" in items and p["jobs"]:
        from .scheduler import next_run
        n = 0
        names = {j["name"] for j in store.jobs_all()}
        for j in _read_jobs(p):
            sch = j.get("schedule") or {}
            expr = sch.get("expr") if isinstance(sch, dict) else str(sch)
            if isinstance(sch, dict) and sch.get("kind") == "interval":
                mins = sch.get("minutes") or (sch.get("seconds") or 0) / 60 or sch.get("every")
                expr = f"every {int(mins)}m" if mins else None
            name = f"{j.get('name') or j['id']} ({label})"
            if not expr or name in names or next_run(expr, time.time()) is None:
                continue
            store.job_save({"name": name, "schedule": expr, "prompt": j["prompt"], "deliver": "dashboard", "enabled": False,
                            "next_run": next_run(expr, time.time())})
            n += 1
        log.append(_t("Zeitpläne: {n} übernommen (ausgeschaltet, damit nichts doppelt läuft)", n=n))
    store.log(f"Import von {label}: " + "; ".join(log))
    return log


def export_to(kind: str, items: list[str]) -> list[str]:
    p = paths(kind)
    label = "Hermes" if kind == "hermes" else "OpenClaw"
    log = []
    for tgt in ("memory", "user"):
        if tgt in items:
            theirs = _read_entries(p[tgt], kind)
            mine = store.mem_entries(tgt)
            if tgt == "memory":
                mine = mine + [f"Lektion: {l}" for l in store.mem_entries("lessons")]
            merged = _merge(theirs, mine)
            if len(merged) > len(theirs) or not p[tgt].exists():
                _write_entries(p[tgt], merged, kind, "Erinnerungen" if tgt == "memory" else "Über den Nutzer")
            log.append(_t("{name}: {n} neue Einträge", name=items_labels()[tgt], n=len(merged) - len(theirs)))
    if "persona" in items:
        _backup(p["persona"]) if p["persona"].exists() else p["persona"].parent.mkdir(parents=True, exist_ok=True)
        p["persona"].write_text(settings.get("general.persona", "") + "\n", "utf-8")
        log.append(_t("Persönlichkeit geschrieben (SOUL.md)"))
    if "skills" in items:
        n = 0
        theirs = _skill_dirs(p["skills"])
        for name, d in _flexano_skills(kind).items():
            if name in theirs:
                continue
            dest = p["skills_write"] / store._slug(name)
            shutil.copytree(d, dest, dirs_exist_ok=True, ignore=shutil.ignore_patterns(".disabled", "__pycache__"))
            n += 1
        log.append(_t("Skills: {n} übertragen", n=n))
    store.log(f"Export zu {label}: " + "; ".join(log))
    return log


def sync(kind: str) -> list[str]:
    """Abgleich in beide Richtungen: Notizen & Nutzerwissen zusammenführen, neue Skills auf beiden Seiten, bei gleichen
    Skills gewinnt die neuere Fassung."""
    items = (settings.get(f"sync.{kind}.items") or ["memory", "user", "skills"])
    log = import_from(kind, [i for i in items if i in ("memory", "user", "skills")])
    log += export_to(kind, [i for i in items if i in ("memory", "user", "skills")])
    if "skills" in items:
        p = paths(kind)
        updated = 0
        theirs = _skill_dirs(p["skills"])
        for s in store.skills_all():
            mine = Path(s["path"])
            other = theirs.get(s["name"])
            if not other:
                continue
            o = other / "SKILL.md"
            if not o.exists() or o.read_text("utf-8") == mine.read_text("utf-8"):
                continue
            if o.stat().st_mtime > mine.stat().st_mtime + 2:
                shutil.copy2(o, mine)
            else:
                _backup(o)
                shutil.copy2(mine, o)
            updated += 1
        log.append(_t("Skills abgeglichen: {n} aktualisiert", n=updated))
    settings.set(f"sync.{kind}.last", time.time())
    return log


async def loop():
    """Läuft im Hintergrund: Abgleich alle X Minuten, wenn eingeschaltet."""
    import asyncio
    while True:
        for kind in ("hermes", "openclaw"):
            c = settings.get(f"sync.{kind}") or {}
            if c.get("enabled") and time.time() - float(c.get("last") or 0) > float(c.get("interval") or 30) * 60:
                if paths(kind)["base"].exists():
                    try:
                        await asyncio.get_running_loop().run_in_executor(None, sync, kind)
                    except Exception as e:
                        store.log(f"Sync mit {kind}: {e}", "warn")
                        settings.set(f"sync.{kind}.last", time.time())
        await asyncio.sleep(60)
