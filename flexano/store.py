"""Alles, was gespeichert wird: Verlauf, Gedächtnis, Skills, Agenten, Zeitplan, Statistik."""
from __future__ import annotations
from .fehler import swallowed

import json
import math
import re
import shutil
import sqlite3
import threading
import time
import uuid
from collections import Counter
from pathlib import Path

import yaml

from .config import DATA, SKILLS_DIR, settings
from . import providers

DB_FILE = DATA / "flexano.db"
_db_lock = threading.RLock()


def _conn() -> sqlite3.Connection:
    c = sqlite3.connect(DB_FILE, check_same_thread=False)
    c.row_factory = sqlite3.Row
    return c


_db = _conn()
with _db_lock:
    _db.executescript("""
    PRAGMA journal_mode=WAL;
    CREATE TABLE IF NOT EXISTS sessions(id TEXT PRIMARY KEY, title TEXT, source TEXT, created REAL, updated REAL, agent TEXT);
    CREATE TABLE IF NOT EXISTS messages(id INTEGER PRIMARY KEY AUTOINCREMENT, session_id TEXT, role TEXT, content TEXT, data TEXT, ts REAL);
    CREATE INDEX IF NOT EXISTS idx_msg_session ON messages(session_id);
    CREATE VIRTUAL TABLE IF NOT EXISTS messages_fts USING fts5(content, session_id UNINDEXED, msg_id UNINDEXED);
    CREATE TABLE IF NOT EXISTS usage(id INTEGER PRIMARY KEY AUTOINCREMENT, model TEXT, tin INTEGER, tout INTEGER, seconds REAL, ts REAL);
    CREATE TABLE IF NOT EXISTS jobs(id TEXT PRIMARY KEY, name TEXT, schedule TEXT, prompt TEXT, deliver TEXT, enabled INTEGER, last_run REAL, next_run REAL, last_result TEXT, agent TEXT);
    CREATE TABLE IF NOT EXISTS logs(id INTEGER PRIMARY KEY AUTOINCREMENT, level TEXT, msg TEXT, ts REAL);
    """)
    _db.commit()


def q(sql: str, args=(), one=False):
    with _db_lock:
        cur = _db.execute(sql, args)
        rows = cur.fetchall()
        _db.commit()
    rows = [dict(r) for r in rows]
    return (rows[0] if rows else None) if one else rows


def log(msg: str, level: str = "info"):
    q("INSERT INTO logs(level,msg,ts) VALUES(?,?,?)", (level, str(msg)[:4000], time.time()))
    q("DELETE FROM logs WHERE id < (SELECT MAX(id) - 3000 FROM logs)")


# ------------------------------------------------------------------ Statistik
for _col, _def in (("key_no", "INTEGER DEFAULT 0"), ("ok", "INTEGER DEFAULT 1"), ("err", "TEXT DEFAULT ''"), ("source", "TEXT DEFAULT ''")):
    try:
        q(f"ALTER TABLE usage ADD COLUMN {_col} {_def}")
    except Exception:
        pass  # Spalte gibt es schon
q("CREATE INDEX IF NOT EXISTS idx_usage_ts ON usage(ts)")


def _usage(model, tin, tout, secs, key_no=0, ok=1, err=""):
    q("INSERT INTO usage(model,tin,tout,seconds,ts,key_no,ok,err) VALUES(?,?,?,?,?,?,?,?)",
      (model, tin or 0, tout or 0, secs, time.time(), key_no or 0, 1 if ok else 0, (err or "")[:40]))


providers.set_usage_callback(_usage)


def usage_summary(days: int = 30):
    since = time.time() - days * 86400
    return q("""SELECT model, COUNT(*) calls, SUM(tin) tin, SUM(tout) tout, ROUND(AVG(seconds),1) avg_s
                FROM usage WHERE ts > ? AND ok = 1 GROUP BY model ORDER BY calls DESC""", (since,))


# ------------------------------------------------------------------ Sitzungen / Verlauf
for _col, _def in (("pinned", "INTEGER DEFAULT 0"), ("archived", "INTEGER DEFAULT 0"), ("project", "TEXT DEFAULT ''"),
                   ("summary", "TEXT DEFAULT ''"), ("summary_at", "REAL DEFAULT 0"), ("early_summary", "TEXT DEFAULT ''"), ("early_upto", "INTEGER DEFAULT 0")):
    try:
        q(f"ALTER TABLE sessions ADD COLUMN {_col} {_def}")
    except Exception:
        pass
q("""CREATE TABLE IF NOT EXISTS projects(id TEXT PRIMARY KEY, name TEXT, icon TEXT, color TEXT, notes TEXT, folder TEXT,
     pinned INTEGER DEFAULT 0, created REAL, updated REAL)""")


def new_session(title="Neues Gespräch", source="dashboard", agent="", project="") -> str:
    sid = uuid.uuid4().hex[:12]
    now = time.time()
    q("INSERT INTO sessions(id,title,source,created,updated,agent,project) VALUES(?,?,?,?,?,?,?)", (sid, title, source, now, now, agent, project or ""))
    return sid


def ensure_session(sid: str | None, source="dashboard", project="") -> str:
    if sid and q("SELECT id FROM sessions WHERE id=?", (sid,), one=True):
        return sid
    return new_session(source=source, project=project)


def session_update(sid: str, **f):
    allowed = {k: v for k, v in f.items() if k in ("title", "pinned", "archived", "project", "summary", "summary_at", "early_summary", "early_upto")}
    for k, v in allowed.items():
        if k == "title":
            v = str(v)[:80]
        if k in ("pinned", "archived"):
            v = 1 if v else 0
        q(f"UPDATE sessions SET {k}=? WHERE id=?", (v, sid))
    if "project" in allowed and allowed["project"]:
        q("UPDATE projects SET updated=? WHERE id=?", (time.time(), allowed["project"]))


def session_get(sid: str) -> dict | None:
    return q("SELECT * FROM sessions WHERE id=?", (sid,), one=True)


# ------------------------------------------------------------------ Projekte
def projects_all() -> list[dict]:
    rows = q("SELECT * FROM projects ORDER BY pinned DESC, updated DESC")
    for r in rows:
        r["chats"] = q("SELECT COUNT(*) n FROM sessions WHERE project=? AND archived=0", (r["id"],), one=True)["n"]
    return rows


def project_get(pid: str) -> dict | None:
    return q("SELECT * FROM projects WHERE id=?", (pid,), one=True)


def project_save(p: dict) -> dict:
    pid = p.get("id") or uuid.uuid4().hex[:10]
    now = time.time()
    if project_get(pid):
        for k in ("name", "icon", "color", "notes", "folder", "pinned"):
            if k in p:
                q(f"UPDATE projects SET {k}=?, updated=? WHERE id=?", (p[k], now, pid))
    else:
        q("INSERT INTO projects(id,name,icon,color,notes,folder,pinned,created,updated) VALUES(?,?,?,?,?,?,?,?,?)",
          (pid, (p.get("name") or "Neues Projekt")[:80], p.get("icon") or "folder", p.get("color") or "", p.get("notes") or "", p.get("folder") or "",
           1 if p.get("pinned") else 0, now, now))
    return project_get(pid)


def project_delete(pid: str, with_chats: bool = False):
    if with_chats:
        for s in q("SELECT id FROM sessions WHERE project=?", (pid,)):
            delete_session(s["id"])
    else:
        q("UPDATE sessions SET project='' WHERE project=?", (pid,))
    q("DELETE FROM projects WHERE id=?", (pid,))


def project_context(pid: str, exclude_sid: str = "") -> str:
    """Wissen eines Projekts für die KI: Projekt-Notizen + Zusammenfassungen aller Chats darin."""
    p = project_get(pid)
    if not p:
        return ""
    parts = [f"## Projekt „{p['name']}“ – dieser Chat gehört dazu. Nutze das gesammelte Wissen des Projekts."]
    if p.get("notes"):
        parts.append("Projekt-Notizen/Anweisungen:\n" + p["notes"][:4000])
    if p.get("folder"):
        parts.append(f"Projekt-Ordner: {p['folder']}")
    chats = q("SELECT id, title, summary, updated FROM sessions WHERE project=? AND id != ? ORDER BY updated DESC LIMIT 12", (pid, exclude_sid or ""))
    lines = []
    for c in chats:
        summ = c["summary"] or ""
        if not summ:  # noch keine Zusammenfassung: die letzten Nachrichten als Notlösung
            msgs = [m for m in get_messages(c["id"]) if m["role"] in ("user", "assistant")][-4:]
            summ = " / ".join(f"{m['role']}: {m['content'][:220]}" for m in msgs)
        lines.append(f"### Chat „{c['title']}“\n{summ[:1200]}")
    if lines:
        parts.append("Wissen aus den anderen Chats dieses Projekts:\n" + "\n\n".join(lines))
    return "\n\n".join(parts)[:12000]


def add_message(sid: str, msg: dict):
    data = {k: v for k, v in msg.items() if k not in ("role", "content")}
    with _db_lock:
        cur = _db.execute("INSERT INTO messages(session_id,role,content,data,ts) VALUES(?,?,?,?,?)",
                          (sid, msg["role"], msg.get("content") or "", json.dumps(data, ensure_ascii=False), time.time()))
        if msg["role"] in ("user", "assistant") and msg.get("content"):
            _db.execute("INSERT INTO messages_fts(content,session_id,msg_id) VALUES(?,?,?)", (msg["content"], sid, cur.lastrowid))
        _db.execute("UPDATE sessions SET updated=? WHERE id=?", (time.time(), sid))
        _db.commit()


def get_messages(sid: str) -> list:
    out = []
    for r in q("SELECT role, content, data FROM messages WHERE session_id=? ORDER BY id", (sid,)):
        m = {"role": r["role"], "content": r["content"]}
        m.update(json.loads(r["data"] or "{}"))
        out.append(m)
    return out


def list_sessions(limit=100, archived: bool = False, project: str | None = None):
    sql, args = "SELECT * FROM sessions WHERE archived=?", [1 if archived else 0]
    if project is not None:
        sql += " AND project=?"
        args.append(project)
    return q(sql + " ORDER BY pinned DESC, updated DESC LIMIT ?", (*args, limit))


def rename_session(sid, title):
    q("UPDATE sessions SET title=? WHERE id=?", (title[:80], sid))


def delete_session(sid):
    q("DELETE FROM messages WHERE session_id=?", (sid,))
    q("DELETE FROM messages_fts WHERE session_id=?", (sid,))
    q("DELETE FROM sessions WHERE id=?", (sid,))


def search_sessions(query: str, limit=10):
    terms = [t for t in re.findall(r"\w+", query) if len(t) > 1]
    if not terms:
        return []
    fts = " OR ".join(f'"{t}"' for t in terms)
    try:
        return q("""SELECT f.session_id, s.title, snippet(messages_fts, 0, '[', ']', '…', 20) snip
                    FROM messages_fts f LEFT JOIN sessions s ON s.id=f.session_id
                    WHERE messages_fts MATCH ? ORDER BY rank LIMIT ?""", (fts, limit))
    except sqlite3.OperationalError:
        return []


STOP = set("""aber alle allem allen aller alles also auch auf aus bei bin bis bist da damit dann das dass dein deine dem den der des
dich die dies diese dir doch dort du durch ein eine einem einen einer eines er es etwas euch für gibt hab habe haben hat hatte hier ich
ihr im in ist ja jetzt kann kannst kein keine man mal mein meine mich mir mit muss nach nicht nichts noch nun nur ob oder schon sein
sich sie sind so soll über um und uns unter vom von vor war was weil welche wenn wer wie wieder will wir wird wo zu zum zur bitte
gerne danke mach machen sag sagen zeig wie warum heute morgen""".split())


def recall(query: str, exclude_sid: str = "", limit: int = 3) -> list[dict]:
    """Passende Stellen aus FRÜHEREN Gesprächen (für das Gedächtnis ab Stufe 3)."""
    terms = [t for t in re.findall(r"\w+", query.lower()) if len(t) >= 4 and t not in STOP][:8]
    if not terms:
        return []
    fts = " OR ".join(f'"{t}"' for t in terms)
    try:
        rows = q("""SELECT f.session_id, s.title, s.updated, snippet(messages_fts, 0, '', '', '…', 28) snip
                    FROM messages_fts f JOIN sessions s ON s.id=f.session_id
                    WHERE messages_fts MATCH ? AND f.session_id != ? AND s.archived = 0 ORDER BY rank LIMIT ?""", (fts, exclude_sid, limit * 3))
    except Exception:
        return []
    out, seen = [], set()
    for r in rows:
        if r["session_id"] in seen:
            continue
        seen.add(r["session_id"])
        out.append(r)
        if len(out) >= limit:
            break
    return out


# ------------------------------------------------------------------ Gedächtnis (wie Hermes: MEMORY.md + USER.md)
MEM_FILES = {"memory": DATA / "memory" / "MEMORY.md", "user": DATA / "memory" / "USER.md",
             "lessons": DATA / "memory" / "LESSONS.md"}
SEP = "\n§\n"


def mem_read(target: str) -> str:
    p = MEM_FILES[target]
    return p.read_text("utf-8") if p.exists() else ""


def mem_entries(target: str) -> list[str]:
    return [e.strip() for e in mem_read(target).split("§") if e.strip()]


def mem_write(target: str, text: str):
    MEM_FILES[target].write_text(text, "utf-8")


def mem_limit(target):
    """Wie viel ins Gedächtnis passt – wächst mit dem Gedächtnis-Regler."""
    base = settings.get("learning.user_char_limit" if target == "user" else "learning.memory_char_limit", 4000)
    try:
        lvl = int(settings.get("memory.level", 2))
    except Exception:
        lvl = 2
    by_level = {"user": [1500, 2500, 4000, 7000, 12000], "memory": [2000, 4000, 6000, 9000, 14000]}.get(target)
    return max(base, by_level[lvl]) if by_level else base


def mem_add(target: str, content: str) -> str:
    content = content.strip()
    entries = mem_entries(target)
    new_words = set(_tok(content))
    for e in entries:
        old_words = set(_tok(e))
        # fast gleicher Inhalt (oder schon in einem Eintrag enthalten) -> nicht doppelt speichern
        if content.lower() == e.lower() or (new_words and len(new_words & old_words) / len(new_words) >= 0.8):
            return "Steht schon drin."
    entries.append(content)
    # zu groß -> älteste Einträge fallen raus
    while len(SEP.join(entries)) > mem_limit(target) and len(entries) > 1:
        entries.pop(0)
    mem_write(target, SEP.join(entries))
    return "Gemerkt."


def mem_replace(target: str, old: str, new: str) -> str:
    entries = mem_entries(target)
    for i, e in enumerate(entries):
        if old.strip().lower() in e.lower():
            entries[i] = new.strip()
            mem_write(target, SEP.join(entries))
            return "Ersetzt."
    return "Eintrag nicht gefunden."


def mem_remove(target: str, old: str) -> str:
    entries = mem_entries(target)
    keep = [e for e in entries if old.strip().lower() not in e.lower()]
    mem_write(target, SEP.join(keep))
    return f"{len(entries) - len(keep)} Eintrag/Einträge entfernt."


# ------------------------------------------------------------------ Skills (SKILL.md, kompatibel mit Hermes/OpenClaw/agentskills.io)
SAFE_NAME = re.compile(r"^[a-z0-9][a-z0-9._-]{0,63}$")


def _parse_skill(path: Path) -> dict | None:
    try:
        txt = path.read_text("utf-8")
    except Exception:
        return None
    meta, body = {}, txt
    m = re.match(r"^---\s*\n(.*?)\n---\s*\n?(.*)$", txt, re.S)
    if m:
        try:
            meta = yaml.safe_load(m.group(1)) or {}
        except Exception:
            meta = {}
        body = m.group(2)
    name = str(meta.get("name") or path.parent.name)
    return {"name": name, "description": str(meta.get("description", "")).strip(), "body": body.strip(),
            "path": str(path), "dir": path.parent.name, "meta": meta, "text": txt,
            "enabled": not (path.parent / ".disabled").exists(),
            "created_by": ((meta.get("metadata") or {}).get("flexano") or (meta.get("metadata") or {}).get("nova") or {}).get("created_by", "") if isinstance(meta.get("metadata"), dict) else ""}


def skills_all() -> list[dict]:
    out = []
    for p in sorted(SKILLS_DIR.rglob("SKILL.md")):
        s = _parse_skill(p)
        if s:
            out.append(s)
    return out


def skill_get(name: str) -> dict | None:
    for s in skills_all():
        if s["name"] == name or s["dir"] == name:
            return s
    return None


def _slug(name: str) -> str:
    s = re.sub(r"[^a-z0-9._-]+", "-", name.lower()).strip("-")
    return s[:64] or "skill"


def skill_save(name: str, description: str, body: str, created_by: str = "flexano", tags: list | None = None) -> str:
    slug = _slug(name)
    if not description.strip() or not body.strip():
        return "Name, Beschreibung und Inhalt sind nötig."
    existing = skill_get(slug)
    d = Path(existing["path"]).parent if existing else SKILLS_DIR / slug
    d.mkdir(parents=True, exist_ok=True)
    meta = {"name": slug, "description": description.strip()[:300], "version": "1.0.0",
            "metadata": {"flexano": {"created_by": created_by, "updated": time.strftime("%Y-%m-%d %H:%M"), "tags": tags or []}}}
    if existing and isinstance(existing["meta"].get("version"), str):
        try:
            a, b, c = existing["meta"]["version"].split(".")
            meta["version"] = f"{a}.{int(b) + 1}.0"
        except Exception:
            swallowed()
    text = "---\n" + yaml.safe_dump(meta, allow_unicode=True, sort_keys=False) + "---\n\n" + body.strip() + "\n"
    (d / "SKILL.md").write_text(text, "utf-8")
    return ("Skill aktualisiert: " if existing else "Skill angelegt: ") + slug


def skill_save_raw(name: str, text: str) -> str:
    d = SKILLS_DIR / _slug(name)
    d.mkdir(parents=True, exist_ok=True)
    (d / "SKILL.md").write_text(text, "utf-8")
    return "Gespeichert."


def skill_delete(name: str) -> str:
    s = skill_get(name)
    if not s:
        return "Skill nicht gefunden."
    shutil.rmtree(Path(s["path"]).parent)
    return "Skill gelöscht."


def skill_toggle(name: str, enabled: bool):
    s = skill_get(name)
    if s:
        flag = Path(s["path"]).parent / ".disabled"
        if enabled:
            flag.unlink(missing_ok=True)
        else:
            flag.touch()


def skills_import(src: str) -> int:
    """Skills aus einem Ordner übernehmen (z. B. Hermes- oder OpenClaw-skills)."""
    n = 0
    for p in Path(src).expanduser().rglob("SKILL.md"):
        target = SKILLS_DIR / "importiert" / _slug(p.parent.name)
        if target.exists():
            continue
        shutil.copytree(p.parent, target, ignore=shutil.ignore_patterns("*.pyc", "__pycache__", "node_modules"))
        (target / ".disabled").touch()  # erst mal aus – du schaltest sie im Dashboard ein
        n += 1
    return n


def _tok(s: str) -> list[str]:
    return [w for w in re.findall(r"[a-zäöüß0-9]+", s.lower()) if len(w) > 2]


def skills_relevant(text: str, k: int = 3) -> list[dict]:
    """Einfache BM25-Suche: welche Skills passen zur Aufgabe?"""
    skills = [s for s in skills_all() if s["enabled"]]
    if not skills or k <= 0:
        return []
    docs = [_tok(s["name"].replace("-", " ") + " " + s["description"] + " " + s["description"] + " " + s["body"][:1500]) for s in skills]
    qt = set(_tok(text))
    if not qt:
        return []
    N = len(docs)
    avg = sum(len(d) for d in docs) / max(N, 1)
    df = Counter(t for d in docs for t in set(d))
    scored = []
    for s, d in zip(skills, docs):
        tf = Counter(d)
        score, hits = 0.0, 0
        name_terms = set(_tok(s["name"].replace("-", " ")))
        for t in qt:
            if t in tf:
                hits += 1
                idf = math.log(1 + (N - df[t] + 0.5) / (df[t] + 0.5))
                score += idf * tf[t] * 2.2 / (tf[t] + 1.2 * (0.25 + 0.75 * len(d) / avg))
                if t in name_terms:
                    score += 0.5
        if hits >= min(2, len(qt)) and score > 0.3:
            scored.append((score, s))
    scored.sort(key=lambda x: -x[0])
    return [s for _, s in scored[:k]]


# ------------------------------------------------------------------ Agenten-Profile
AGENTS_DIR = DATA / "agents"

DEFAULT_AGENTS = {
    "forscher": {"name": "forscher", "role": "Recherche", "icon": "🔎", "parent": "", "description": "Recherchiert im Internet und fasst Quellen zusammen.",
                 "prompt": "Du bist ein gründlicher Rechercheur. Suche mehrere Quellen, vergleiche sie und nenne die Links.",
                 "tools": ["web_search", "web_fetch", "write_file", "read_file", "now"], "model": "", "regler": None},
    "programmierer": {"name": "programmierer", "role": "Programmieren", "icon": "💻", "parent": "", "description": "Schreibt, testet und repariert Code.",
                      "prompt": "Du bist ein sorgfältiger Programmierer. Schreibe Code in Dateien, führe ihn aus und teste ihn, bevor du fertig meldest.",
                      "tools": ["shell", "read_file", "write_file", "edit_file", "list_dir", "python", "web_search", "web_fetch"], "model": "", "regler": None},
    "pruefer": {"name": "pruefer", "role": "Qualitätskontrolle", "icon": "🔍", "parent": "", "description": "Prüft Ergebnisse kritisch auf Fehler.",
                "prompt": "Du bist ein strenger Prüfer. Suche Fehler, Lücken und falsche Behauptungen. Sei konkret.",
                "tools": ["read_file", "list_dir", "web_search", "web_fetch", "python"], "model": "", "regler": None},
}


def agents_all(create_defaults: bool = True) -> list[dict]:
    if create_defaults and not any(AGENTS_DIR.glob("*.json")):
        for a in DEFAULT_AGENTS.values():
            agent_save(a)
    out = []
    for p in sorted(AGENTS_DIR.glob("*.json")):
        try:
            a = json.loads(p.read_text("utf-8"))
            d = DEFAULT_AGENTS.get(a.get("name", ""), {})
            a.setdefault("parent", "")
            if not a.get("role"):
                a["role"] = d.get("role", "")
            if not a.get("icon") or (a["icon"] == "🤖" and d.get("icon")):
                a["icon"] = d.get("icon", "🤖")
            out.append(a)
        except Exception:
            swallowed()
    return out


def agent_get(name: str) -> dict | None:
    p = AGENTS_DIR / f"{_slug(name)}.json"
    if not p.exists():
        return None
    a = json.loads(p.read_text("utf-8"))
    d = DEFAULT_AGENTS.get(a.get("name", ""), {})  # wie in agents_all: fehlende Angaben aus den Standard-Agenten
    a.setdefault("parent", "")
    if not a.get("role"):
        a["role"] = d.get("role", "")
    if not a.get("icon") or (a["icon"] == "🤖" and d.get("icon")):
        a["icon"] = d.get("icon", "🤖")
    return a


def _parent_chain(name: str, agents: dict) -> list[str]:
    chain, cur = [], agents.get(name, {}).get("parent", "")
    while cur and cur not in chain and cur in agents:
        chain.append(cur)
        cur = agents[cur].get("parent", "")
    return chain


def agent_save(a: dict, old_name: str = "") -> str:
    """Speichert ein Agenten-Profil. parent = Vorgesetzter (leer = direkt unter Flexano)."""
    name = _slug(a.get("name", ""))
    if not name:
        return "Name fehlt."
    agents = {x["name"]: x for x in agents_all(create_defaults=False)}
    parent = _slug(a.get("parent") or "") if a.get("parent") else ""
    if parent == name:
        return "Ein Agent kann nicht sein eigener Vorgesetzter sein."
    if parent and parent not in agents and parent != _slug(old_name or ""):
        return f"Vorgesetzter „{parent}“ existiert nicht."
    # Kreis verhindern: der neue Vorgesetzte darf nicht unter diesem Agenten stehen
    test = dict(agents)
    test[name] = {"parent": parent}
    if name in _parent_chain(parent, test) if parent else False:
        return "Das würde einen Kreis ergeben (Vorgesetzter steht unter diesem Agenten)."
    out = {"name": name, "role": a.get("role", ""), "icon": a.get("icon") or "🤖", "parent": parent,
           "description": a.get("description", ""), "prompt": a.get("prompt", ""),
           "tools": a.get("tools") or [], "model": a.get("model", ""), "regler": a.get("regler")}
    (AGENTS_DIR / f"{name}.json").write_text(json.dumps(out, indent=2, ensure_ascii=False), "utf-8")
    old = _slug(old_name or "")
    if old and old != name:  # umbenannt: alte Datei weg, Untergebene umhängen
        (AGENTS_DIR / f"{old}.json").unlink(missing_ok=True)
        for x in agents.values():
            if x.get("parent") == old:
                x["parent"] = name
                (AGENTS_DIR / f"{x['name']}.json").write_text(json.dumps(x, indent=2, ensure_ascii=False), "utf-8")
    return f"Agent '{name}' gespeichert."


def agent_children(name: str) -> list[dict]:
    return [a for a in agents_all() if (a.get("parent") or "") == (name or "")]


def agent_delete(name: str):
    """Löscht einen Agenten; seine Untergebenen rücken eine Ebene nach oben."""
    a = agent_get(name)
    if not a:
        return
    for c in agent_children(a["name"]):
        c["parent"] = a.get("parent", "")
        (AGENTS_DIR / f"{c['name']}.json").write_text(json.dumps(c, indent=2, ensure_ascii=False), "utf-8")
    (AGENTS_DIR / f"{a['name']}.json").unlink(missing_ok=True)


# ------------------------------------------------------------------ Zeitplan-Aufgaben
# Zeitpläne mit Gedächtnis: „nur melden, wenn sich etwas geändert hat“
try:
    q("ALTER TABLE jobs ADD COLUMN only_changes INTEGER DEFAULT 0")
except Exception:
    pass


def jobs_all():
    return q("SELECT * FROM jobs ORDER BY name")


def job_save(job: dict) -> str:
    jid = job.get("id") or uuid.uuid4().hex[:8]
    q("""INSERT INTO jobs(id,name,schedule,prompt,deliver,enabled,last_run,next_run,last_result,agent,only_changes)
         VALUES(?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET name=excluded.name, schedule=excluded.schedule,
         prompt=excluded.prompt, deliver=excluded.deliver, enabled=excluded.enabled, next_run=excluded.next_run, agent=excluded.agent,
         only_changes=excluded.only_changes""",
      (jid, job.get("name", "Aufgabe"), job["schedule"], job["prompt"], job.get("deliver", "dashboard"),
       1 if job.get("enabled", True) else 0, None, job.get("next_run"), "", job.get("agent", ""), 1 if job.get("only_changes") else 0))
    return jid


def job_delete(jid: str):
    q("DELETE FROM jobs WHERE id=?", (jid,))
