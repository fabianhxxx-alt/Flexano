"""GitHub direkt in Flexano – für dich (eigene Seite) und für die KI (EIN Werkzeug „github“ mit wenigen, starken Befehlen).

Ideen dahinter:
• Jeden GitHub-Link einfach in den Chat werfen → „open“ erkennt Repo/Issue/PR/Datei/Commit/Actions-Lauf und holt alles Wichtige.
• „overview“ = was liegt bei mir an (Review-Anfragen, zugewiesene Issues, eigene PRs mit CI, Benachrichtigungen) – ein Aufruf.
• „change“ = Dateien ändern → ein Commit auf neuem Branch → auf Wunsch gleich PR („Fixes #12“) – ohne Klonen.
• „ci“ = warum ist der Build rot? → fehlgeschlagene Schritte + die wichtigen Log-Zeilen.
Öffentliche Repos gehen ohne Anmeldung. Schlüssel: Tresor „GitHub“ (oder GitHub-CLI übernehmen).
"""
from __future__ import annotations

import asyncio
import base64
import io
import re
import shutil
import subprocess
import time
import zipfile
from pathlib import Path

from . import store
from .config import settings
from .tools import S, tool

API = "https://api.github.com"
HTTP_TRANSPORT = None  # nur für Tests
WRITE = {"issue_create", "comment", "close", "reopen", "label", "review", "merge", "change", "rerun", "release_create", "create_repo"}
WATCH = {"last": 0.0, "seen": set()}


class GHError(Exception):
    pass


# ------------------------------------------------------------------ Verbindung
def token() -> str:
    from . import vault
    from .mcp import secret_key
    return (vault._value("GitHub") or settings.secret("github_token") or settings.secret(secret_key("github", "token")) or "").strip()


def gh_cli_token() -> str:
    """Token aus der GitHub-CLI („gh auth login“), falls installiert und angemeldet."""
    exe = shutil.which("gh")
    if not exe:
        return ""
    try:
        from . import osapi
        r = subprocess.run([exe, "auth", "token"], capture_output=True, text=True, timeout=15,
                           **({"creationflags": 0x08000000} if osapi.IS_WIN else {}))
        return r.stdout.strip() if r.returncode == 0 else ""
    except Exception:
        return ""


def _client():
    import httpx
    h = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "Flexano"}
    t = token()
    if t:
        h["Authorization"] = f"Bearer {t}"
    kw = {"transport": HTTP_TRANSPORT} if HTTP_TRANSPORT else {}
    return httpx.AsyncClient(base_url=API, headers=h, timeout=30, follow_redirects=True, **kw)


async def call(method: str, path: str, raw: bool = False, **kw):
    async with _client() as c:
        r = await c.request(method, path, **kw)
    if r.status_code == 401:
        raise GHError("GitHub: Schlüssel ungültig oder abgelaufen – auf der GitHub-Seite neu verbinden.")
    if r.status_code == 403 and r.headers.get("x-ratelimit-remaining") == "0":
        raise GHError("GitHub: Abfrage-Limit erreicht" + ("" if token() else " (ohne Anmeldung nur 60 pro Stunde – verbinde GitHub für 5000)") + ".")
    if r.status_code == 403:
        raise GHError(f"GitHub: keine Berechtigung ({r.json().get('message', '')[:150] if r.content else ''}) – braucht der Schlüssel mehr Rechte?")
    if r.status_code == 404:
        raise GHError("GitHub: nicht gefunden" + ("" if token() else " (oder privat – dann GitHub verbinden)") + ".")
    if r.status_code == 422:
        j = r.json() if r.content else {}
        raise GHError("GitHub lehnt ab: " + (j.get("message", "") + " " + "; ".join(str(e.get("message") or e) for e in j.get("errors") or []))[:300])
    if r.status_code >= 400:
        raise GHError(f"GitHub meldet {r.status_code}: {r.text[:200]}")
    if raw:
        return r.text
    return r.json() if r.content else {}


def split_repo(repo: str) -> tuple[str, str]:
    p = parse_url(repo) if "github.com" in (repo or "") else {}
    if p.get("owner"):
        return p["owner"], p["repo"]
    m = re.fullmatch(r"\s*([\w.-]+)/([\w.-]+?)(?:\.git)?\s*", repo or "")
    if not m:
        raise GHError("Repository bitte als „besitzer/name“ oder GitHub-Link angeben.")
    return m.group(1), m.group(2)


def parse_url(url: str) -> dict:
    """github.com/o/r[/issues/1|/pull/2|/blob/ref/path|/tree/ref/path|/commit/sha|/actions/runs/9|/releases]"""
    m = re.search(r"github\.com/([\w.-]+)/([\w.-]+?)(?:\.git)?(?:/(issues|pull|pulls|blob|tree|commit|actions/runs|releases)(?:/([^/?#]+))?(/[^?#]*)?)?(?:[?#].*)?$",
                  (url or "").strip())
    if not m:
        return {}
    o, r, kind, a, rest = m.groups()
    out = {"owner": o, "repo": r, "kind": "repo"}
    if kind in ("issues", "pull", "pulls") and a and a.isdigit():
        out.update(kind="issue" if kind == "issues" else "pr", number=int(a))
    elif kind in ("blob", "tree") and a:
        out.update(kind="file", ref=a, path=(rest or "").lstrip("/"))
    elif kind == "commit" and a:
        out.update(kind="commit", sha=a)
    elif kind == "actions/runs" and a and a.isdigit():
        out.update(kind="run", run=int(a))
    elif kind == "releases":
        out.update(kind="releases")
    return out


async def me() -> dict:
    if not token():
        return {}
    try:
        u = await call("GET", "/user")
        return {"login": u.get("login"), "name": u.get("name"), "avatar": u.get("avatar_url"), "url": u.get("html_url")}
    except GHError:
        return {}


# ------------------------------------------------------------------ Lesen
def _issue(i: dict) -> dict:
    return {"number": i.get("number"), "title": i.get("title"), "state": i.get("state"), "user": (i.get("user") or {}).get("login"),
            "labels": [l.get("name") for l in i.get("labels") or []], "comments": i.get("comments", 0), "url": i.get("html_url"),
            "updated": i.get("updated_at"), "pr": "pull_request" in i,
            "repo": "/".join((i.get("repository_url") or "").split("/")[-2:]) if i.get("repository_url") else ""}


async def overview() -> dict:
    if not token():
        raise GHError("Für die Übersicht bitte GitHub verbinden (GitHub-Seite → Verbinden).")
    async def s(q):
        try:
            return [_issue(i) for i in (await call("GET", "/search/issues", params={"q": q, "per_page": 15, "sort": "updated"}))["items"]]
        except GHError:
            return []
    reviews, assigned, mine, notes, repos = await asyncio.gather(
        s("is:open is:pr review-requested:@me archived:false"), s("is:open is:issue assignee:@me archived:false"),
        s("is:open is:pr author:@me archived:false"), notifications(), my_repos())
    for p in mine[:8]:  # CI-Status der eigenen PRs
        try:
            o, r = p["repo"].split("/")
            pr = await call("GET", f"/repos/{o}/{r}/pulls/{p['number']}")
            p["ci"] = await ci_state(o, r, pr["head"]["sha"])
        except Exception:
            p["ci"] = ""
    return {"reviews": reviews, "assigned": assigned, "mine": mine, "notifications": notes[:15], "repos": repos[:12]}


async def notifications() -> list:
    if not token():
        return []
    try:
        ns = await call("GET", "/notifications", params={"per_page": 30})
    except GHError:
        return []
    return [{"id": n["id"], "reason": n.get("reason"), "title": (n.get("subject") or {}).get("title"), "type": (n.get("subject") or {}).get("type"),
             "repo": (n.get("repository") or {}).get("full_name"), "updated": n.get("updated_at"),
             "url": _html((n.get("subject") or {}).get("url") or "", (n.get("repository") or {}).get("html_url", ""))} for n in ns]


def _html(api_url: str, fallback: str) -> str:
    m = re.search(r"/repos/([^/]+/[^/]+)/(issues|pulls)/(\d+)", api_url or "")
    if m:
        return f"https://github.com/{m.group(1)}/{'pull' if m.group(2) == 'pulls' else 'issues'}/{m.group(3)}"
    return fallback


async def my_repos(q: str = "") -> list:
    if q:
        items = (await call("GET", "/search/repositories", params={"q": q, "per_page": 20}))["items"]
    elif token():
        items = await call("GET", "/user/repos", params={"sort": "pushed", "per_page": 40})
    else:
        return []
    return [{"full": r["full_name"], "desc": r.get("description") or "", "private": r.get("private"), "stars": r.get("stargazers_count"),
             "lang": r.get("language"), "pushed": r.get("pushed_at"), "issues": r.get("open_issues_count"), "url": r.get("html_url")} for r in items]


async def repo_info(o: str, r: str) -> dict:
    info, langs, commits, readme = await asyncio.gather(
        call("GET", f"/repos/{o}/{r}"), call("GET", f"/repos/{o}/{r}/languages"),
        call("GET", f"/repos/{o}/{r}/commits", params={"per_page": 6}),
        call("GET", f"/repos/{o}/{r}/readme", raw=True, headers={"Accept": "application/vnd.github.raw+json"}), return_exceptions=True)
    if isinstance(info, Exception):
        raise info
    try:
        top = await call("GET", f"/repos/{o}/{r}/contents", params={"ref": info.get("default_branch")})
    except GHError:
        top = []
    return {"full": info["full_name"], "desc": info.get("description") or "", "branch": info.get("default_branch"), "private": info.get("private"),
            "stars": info.get("stargazers_count"), "forks": info.get("forks_count"), "issues": info.get("open_issues_count"),
            "topics": info.get("topics") or [], "url": info.get("html_url"), "langs": list(langs)[:6] if isinstance(langs, dict) else [],
            "commits": [{"sha": c["sha"][:7], "msg": c["commit"]["message"].split("\n")[0][:100], "who": (c["commit"]["author"] or {}).get("name"),
                         "date": (c["commit"]["author"] or {}).get("date")} for c in commits] if isinstance(commits, list) else [],
            "files": [{"name": f["name"], "type": f["type"]} for f in top] if isinstance(top, list) else [],
            "readme": readme[:4000] if isinstance(readme, str) else ""}


async def read(o: str, r: str, path: str = "", ref: str = "") -> dict:
    j = await call("GET", f"/repos/{o}/{r}/contents/{path.strip('/')}", params={"ref": ref} if ref else None)
    if isinstance(j, list):
        return {"dir": path or "/", "items": sorted(({"name": f["name"], "type": f["type"], "size": f.get("size", 0), "path": f["path"]} for f in j),
                                                    key=lambda x: (x["type"] != "dir", x["name"].lower()))}
    if j.get("encoding") == "base64" and j.get("content") is not None:
        data = base64.b64decode(j["content"])
        try:
            return {"file": j["path"], "size": j.get("size"), "text": data.decode("utf-8"), "sha": j.get("sha")}
        except UnicodeDecodeError:
            return {"file": j["path"], "size": j.get("size"), "binary": True, "url": j.get("html_url")}
    return {"file": j.get("path"), "size": j.get("size"), "binary": True, "url": j.get("html_url"), "note": "zu groß zum Anzeigen"}


async def issues(o: str, r: str, state: str = "open", kind: str = "issue", labels: str = "") -> list:
    q = f"repo:{o}/{r} is:{'pr' if kind == 'pr' else 'issue'}" + ("" if state == "all" else f" is:{state or 'open'}") + \
        "".join(f' label:"{l.strip()}"' for l in labels.split(",") if l.strip())
    return [_issue(i) for i in (await call("GET", "/search/issues", params={"q": q, "per_page": 30, "sort": "updated"}))["items"]]


async def issue(o: str, r: str, n: int) -> dict:
    i, comments = await asyncio.gather(call("GET", f"/repos/{o}/{r}/issues/{n}"),
                                       call("GET", f"/repos/{o}/{r}/issues/{n}/comments", params={"per_page": 30}))
    d = _issue(i)
    d.update(body=(i.get("body") or "")[:6000], repo=f"{o}/{r}",
             thread=[{"user": (c.get("user") or {}).get("login"), "body": (c.get("body") or "")[:1500], "date": c.get("created_at")} for c in comments[-20:]])
    return d


async def ci_state(o: str, r: str, sha: str) -> str:
    """grün / rot / läuft / '' – aus Checks und Status zusammen."""
    try:
        cr, st = await asyncio.gather(call("GET", f"/repos/{o}/{r}/commits/{sha}/check-runs", params={"per_page": 50}),
                                      call("GET", f"/repos/{o}/{r}/commits/{sha}/status"))
    except GHError:
        return ""
    runs = cr.get("check_runs") or []
    concl = [c.get("conclusion") for c in runs]
    if any(c in ("failure", "timed_out", "cancelled", "action_required") for c in concl) or st.get("state") == "failure":
        return "rot"
    if any(c.get("status") != "completed" for c in runs) or (st.get("state") == "pending" and st.get("total_count")):
        return "läuft"
    return "grün" if runs or st.get("total_count") else ""


async def pr(o: str, r: str, n: int) -> dict:
    p, files, reviews, comments = await asyncio.gather(
        call("GET", f"/repos/{o}/{r}/pulls/{n}"), call("GET", f"/repos/{o}/{r}/pulls/{n}/files", params={"per_page": 100}),
        call("GET", f"/repos/{o}/{r}/pulls/{n}/reviews"), call("GET", f"/repos/{o}/{r}/issues/{n}/comments", params={"per_page": 20}))
    budget, fl = 30000, []
    for f in files:
        patch = f.get("patch") or ""
        take = patch[:max(0, min(len(patch), budget, 6000))]
        budget -= len(take)
        fl.append({"file": f["filename"], "status": f["status"], "add": f["additions"], "del": f["deletions"], "patch": take,
                   "cut": len(take) < len(patch)})
    return {"number": n, "title": p["title"], "state": "merged" if p.get("merged") else p["state"], "draft": p.get("draft"),
            "user": p["user"]["login"], "head": p["head"]["ref"], "base": p["base"]["ref"], "body": (p.get("body") or "")[:5000],
            "mergeable": p.get("mergeable"), "url": p["html_url"], "ci": await ci_state(o, r, p["head"]["sha"]),
            "files": fl, "reviews": [{"user": v["user"]["login"], "state": v["state"]} for v in reviews][-10:],
            "thread": [{"user": c["user"]["login"], "body": (c.get("body") or "")[:1200]} for c in comments][-10:]}


async def runs(o: str, r: str) -> list:
    j = await call("GET", f"/repos/{o}/{r}/actions/runs", params={"per_page": 15})
    return [{"id": x["id"], "name": x.get("name"), "title": x.get("display_title"), "status": x.get("status"), "result": x.get("conclusion"),
             "branch": x.get("head_branch"), "url": x.get("html_url"), "date": x.get("created_at")} for x in j.get("workflow_runs") or []]


_ERR = re.compile(r"error|fail|exception|traceback|assert|denied|not found|cannot|fatal|✗|❌", re.I)


async def ci_doctor(o: str, r: str, run_id: int = 0) -> dict:
    """Warum ist der Build rot? Fehlgeschlagene Jobs/Schritte + die wichtigen Log-Zeilen."""
    if not run_id:
        rs = [x for x in await runs(o, r) if x["result"] in ("failure", "timed_out", "cancelled")]
        if not rs:
            return {"ok": True, "text": "Kein fehlgeschlagener Lauf in letzter Zeit. 🎉"}
        run_id = rs[0]["id"]
    run = await call("GET", f"/repos/{o}/{r}/actions/runs/{run_id}")
    jobs = (await call("GET", f"/repos/{o}/{r}/actions/runs/{run_id}/jobs", params={"per_page": 50})).get("jobs") or []
    out = []
    for jb in jobs:
        if jb.get("conclusion") not in ("failure", "timed_out", "cancelled"):
            continue
        steps = [s["name"] for s in jb.get("steps") or [] if s.get("conclusion") == "failure"]
        try:
            log = await call("GET", f"/repos/{o}/{r}/actions/jobs/{jb['id']}/logs", raw=True)
        except GHError as e:
            log = f"(Log nicht lesbar: {e})"
        lines = [re.sub(r"^\S+Z\s", "", l) for l in log.splitlines()]
        hits = [i for i, l in enumerate(lines) if _ERR.search(l)]
        pick = []
        for i in hits[-12:]:
            pick += lines[max(0, i - 2):i + 3]
        tail = "\n".join(dict.fromkeys(pick))[-5000:] or "\n".join(lines[-60:])[-5000:]
        out.append({"job": jb["name"], "steps": steps, "log": tail, "url": jb.get("html_url")})
    return {"ok": False, "run": run_id, "name": run.get("name"), "branch": run.get("head_branch"), "commit": (run.get("head_commit") or {}).get("message", "")[:120],
            "url": run.get("html_url"), "jobs": out}


async def releases(o: str, r: str) -> list:
    return [{"tag": x["tag_name"], "name": x.get("name"), "draft": x.get("draft"), "pre": x.get("prerelease"), "date": x.get("published_at"),
             "url": x.get("html_url"), "assets": [a["name"] for a in x.get("assets") or []]} for x in await call("GET", f"/repos/{o}/{r}/releases", params={"per_page": 10})]


async def search(q: str, kind: str = "code") -> list:
    kind = kind if kind in ("code", "issues", "repositories", "commits") else "code"
    items = (await call("GET", f"/search/{kind}", params={"q": q, "per_page": 20}))["items"]
    if kind == "code":
        return [{"repo": i["repository"]["full_name"], "path": i["path"], "url": i["html_url"]} for i in items]
    if kind == "issues":
        return [_issue(i) for i in items]
    if kind == "repositories":
        return [{"full": i["full_name"], "desc": i.get("description") or "", "stars": i.get("stargazers_count")} for i in items]
    return [{"repo": i["repository"]["full_name"], "sha": i["sha"][:7], "msg": i["commit"]["message"].split("\n")[0]} for i in items]


# ------------------------------------------------------------------ Schreiben
async def change(o: str, r: str, files: dict, message: str, branch: str = "", base: str = "", open_pr: bool = True,
                 title: str = "", body: str = "", issue_no: int = 0) -> dict:
    """Mehrere Dateien in EINEM Commit ändern (Inhalt = None → Datei löschen), auf neuem Branch, optional PR."""
    if not files:
        raise GHError("Keine Dateien angegeben.")
    info = await call("GET", f"/repos/{o}/{r}")
    base = base or info["default_branch"]
    branch = branch or ("flexano/" + re.sub(r"[^\w-]+", "-", (title or message).lower())[:40].strip("-") + "-" + time.strftime("%m%d%H%M"))
    head_sha = None
    try:  # Branch gibt es schon? → darauf weiter committen
        head_sha = (await call("GET", f"/repos/{o}/{r}/git/ref/heads/{branch}"))["object"]["sha"]
        new_branch = False
    except GHError:
        head_sha = (await call("GET", f"/repos/{o}/{r}/git/ref/heads/{base}"))["object"]["sha"]
        new_branch = True
    base_tree = (await call("GET", f"/repos/{o}/{r}/git/commits/{head_sha}"))["tree"]["sha"]
    tree = []
    for path, content in files.items():
        path = str(path).strip("/")
        if not path or ".." in path.split("/"):
            raise GHError(f"Ungültiger Pfad: {path}")
        tree.append({"path": path, "mode": "100644", "type": "blob", "sha": None} if content is None
                    else {"path": path, "mode": "100644", "type": "blob", "content": str(content)})
    t = await call("POST", f"/repos/{o}/{r}/git/trees", json={"base_tree": base_tree, "tree": tree})
    msg = message + (f"\n\nFixes #{issue_no}" if issue_no and open_pr is False else "")
    cm = await call("POST", f"/repos/{o}/{r}/git/commits", json={"message": msg, "tree": t["sha"], "parents": [head_sha]})
    if new_branch:
        await call("POST", f"/repos/{o}/{r}/git/refs", json={"ref": f"refs/heads/{branch}", "sha": cm["sha"]})
    else:
        await call("PATCH", f"/repos/{o}/{r}/git/refs/heads/{branch}", json={"sha": cm["sha"]})
    out = {"branch": branch, "commit": cm["sha"][:7], "commit_url": f"https://github.com/{o}/{r}/commit/{cm['sha']}", "pr": None}
    if open_pr and branch != base:
        try:
            p = await call("POST", f"/repos/{o}/{r}/pulls", json={"title": title or message.split("\n")[0][:120], "head": branch, "base": base,
                                                                  "body": (body or "") + (f"\n\nFixes #{issue_no}" if issue_no else "") + "\n\n— erstellt mit Flexano"})
            out["pr"] = {"number": p["number"], "url": p["html_url"]}
        except GHError as e:
            if "already exists" not in str(e):
                raise
    store.log(f"GitHub: {o}/{r} – {len(files)} Datei(en) auf {branch} committet" + (f", PR #{out['pr']['number']}" if out["pr"] else ""))
    return out


async def clone(o: str, r: str, ref: str = "") -> str:
    dest_root = Path(settings.get("tools.workdir") or Path.home()) / "GitHub"
    dest_root.mkdir(parents=True, exist_ok=True)
    dest = dest_root / r
    if dest.exists():
        return str(dest) + " (war schon da)"
    info = await call("GET", f"/repos/{o}/{r}")
    if shutil.which("git") and not info.get("private"):
        from .features import _run
        code, out = await _run(shutil.which("git"), "clone", "--depth", "50", f"https://github.com/{o}/{r}.git", str(dest), timeout=600)
        if code == 0:
            return str(dest)
    import httpx
    kw = {"transport": HTTP_TRANSPORT} if HTTP_TRANSPORT else {}
    h = {"User-Agent": "Flexano", **({"Authorization": f"Bearer {token()}"} if token() else {})}
    async with httpx.AsyncClient(timeout=300, follow_redirects=True, headers=h, **kw) as c:
        z = await c.get(f"{API}/repos/{o}/{r}/zipball/{ref or info.get('default_branch')}")
    if z.status_code != 200:
        raise GHError(f"Herunterladen ging nicht ({z.status_code}).")
    with zipfile.ZipFile(io.BytesIO(z.content)) as zf:
        tmp = dest_root / f".tmp-{r}"
        zf.extractall(tmp)
        inner = next(tmp.iterdir())
        inner.rename(dest)
        shutil.rmtree(tmp, ignore_errors=True)
    return str(dest)


# ------------------------------------------------------------------ Wächter (Push bei Wichtigem)
async def watch(broadcast=None):
    if not token() or not settings.get("github.watch", True):
        return
    WATCH["last"] = time.time()
    important = {"review_requested": "👀 Review-Anfrage", "mention": "💬 Erwähnt", "assign": "📌 Zugewiesen", "ci_activity": "🔴 Build",
                 "security_alert": "🛡 Sicherheit", "team_mention": "💬 Team erwähnt"}
    new = [n for n in await notifications() if n["reason"] in important and f"{n['id']}|{n['updated']}" not in WATCH["seen"]]
    first = not WATCH["seen"]
    for n in await notifications():
        WATCH["seen"].add(f"{n['id']}|{n['updated']}")
    if first or not new:  # beim Start nicht alles Alte melden
        return
    from . import channels
    text = "\n".join(f"{important[n['reason']]}: {n['title']} ({n['repo']})\n{n['url']}" for n in new[:6])
    await channels.deliver("🐙 GitHub", text, settings.get("github.watch_target") or "dashboard", "", broadcast)


def watch_due() -> bool:
    return bool(token()) and settings.get("github.watch", True) and time.time() - WATCH["last"] > 60 * max(5, int(settings.get("github.watch_minutes") or 10))


# ------------------------------------------------------------------ Werkzeug für die KI: EIN Werkzeug, wenige Befehle
def _fmt_issue(i: dict) -> str:
    return (f"#{i['number']} {'[PR] ' if i.get('pr') else ''}{i['title']} – {i.get('user')}" + (f" [{', '.join(i['labels'])}]" if i.get("labels") else "")
            + (f" · {i['repo']}" if i.get("repo") else "") + (f" · CI {i['ci']}" if i.get("ci") else ""))


def _approval(a):
    act = str(a.get("action") or "").lower()
    if act not in WRITE:
        return None
    where = a.get("repo") or a.get("url") or ""
    what = {"issue_create": f"Issue anlegen: {a.get('title')}", "comment": f"Kommentar zu #{a.get('number')} schreiben",
            "close": f"#{a.get('number')} schließen", "reopen": f"#{a.get('number')} wieder öffnen", "label": f"Labels an #{a.get('number')}: {a.get('labels')}",
            "review": f"PR #{a.get('number')} bewerten: {a.get('event') or 'COMMENT'}", "merge": f"PR #{a.get('number')} MERGEN ({a.get('method') or 'squash'})",
            "change": f"{len(a.get('files') or {})} Datei(en) committen auf Branch „{a.get('branch') or 'neu'}“" + (" + PR öffnen" if a.get("pr", True) else ""),
            "rerun": f"Fehlgeschlagene Jobs von Lauf {a.get('run')} neu starten", "release_create": f"Release {a.get('tag')} veröffentlichen",
            "create_repo": f"Repository „{a.get('name')}“ anlegen ({'privat' if a.get('private', True) else 'öffentlich'})"}[act]
    return f"GitHub {where}: {what}" + (f"\n\n{str(a.get('body') or '')[:400]}" if a.get("body") else "")


@tool("github", "apps",
      "GITHUB – alles in einem Werkzeug. Wirf einfach Links rein: action=open url=<jeder GitHub-Link> (Repo, Issue, PR, Datei, Commit, "
      "Actions-Lauf) holt alles Wichtige. Weitere Aktionen: overview (was liegt bei mir an), repos (query), repo, read (path, ref), "
      "search (query, kind code/issues/repositories/commits), issues (state, labels, kind=pr für PRs), issue (number), pr (number: Diff, "
      "Checks, Reviews), ci (warum ist der Build rot? optional run), runs, releases, notifications, clone. Schreiben (fragt vorher): "
      "issue_create (title, body, labels), comment (number, body), close/reopen (number), label (number, labels), review (number, "
      "event APPROVE/COMMENT/REQUEST_CHANGES, body), merge (number, method), change (files={pfad: neuer Inhalt} → EIN Commit auf neuem "
      "Branch + PR; issue=Nr. für „Fixes #Nr“; pr=false nur Branch), rerun (run), release_create (tag, name, body), create_repo (name, private). "
      "Repo als „besitzer/name“ oder Link.",
      {"action": S("open | overview | repos | repo | read | search | issues | issue | pr | ci | runs | releases | notifications | clone | "
                   "issue_create | comment | close | reopen | label | review | merge | change | rerun | release_create | create_repo"),
       "url": S("GitHub-Link"), "repo": S("besitzer/name"), "number": S("Issue/PR-Nummer", "integer"), "path": S("Datei/Ordner"),
       "ref": S("Branch/Tag/Commit"), "query": S("Suche"), "kind": S("Art"), "state": S("open/closed/all"), "labels": S("Labels, Komma-getrennt"),
       "title": S("Titel"), "body": S("Text (Markdown)"), "event": S("APPROVE, COMMENT oder REQUEST_CHANGES"), "method": S("squash/merge/rebase"),
       "files": S("Für change: {\"pfad\": \"kompletter neuer Inhalt\"} – null löscht", "object"), "message": S("Commit-Nachricht"),
       "branch": S("Branch für change"), "base": S("Ziel-Branch (Standard: Haupt-Branch)"), "pr": S("Für change: PR öffnen (Standard ja)", "boolean"),
       "issue": S("Für change: Issue-Nummer, die damit erledigt ist", "integer"), "run": S("Actions-Lauf-ID", "integer"), "tag": S("Tag"),
       "name": S("Name"), "private": S("privat", "boolean")}, ["action"], _approval)
async def t_github(a, ctx):
    act = str(a.get("action") or "").lower().strip()
    try:
        if act == "open":
            p = parse_url(str(a.get("url") or a.get("repo") or ""))
            if not p:
                return "Das ist kein GitHub-Link."
            a = {**a, "repo": f"{p['owner']}/{p['repo']}", "number": p.get("number"), "path": p.get("path"), "ref": p.get("ref"), "run": p.get("run")}
            act = {"repo": "repo", "issue": "issue", "pr": "pr", "file": "read", "run": "ci", "releases": "releases", "commit": "commit"}[p["kind"]]
            if act == "commit":
                c = await call("GET", f"/repos/{p['owner']}/{p['repo']}/commits/{p['sha']}")
                files = "\n".join(f"- {f['filename']} (+{f['additions']}/-{f['deletions']})\n{(f.get('patch') or '')[:3000]}" for f in c.get("files") or [])
                return f"Commit {c['sha'][:7]} von {c['commit']['author']['name']}: {c['commit']['message']}\n{files[:20000]}"
        if act == "overview":
            ov = await overview()
            parts = []
            for key, label in (("reviews", "👀 Warten auf dein Review"), ("assigned", "📌 Dir zugewiesen"), ("mine", "🔀 Deine offenen PRs")):
                if ov[key]:
                    parts.append(label + ":\n" + "\n".join("- " + _fmt_issue(i) for i in ov[key][:10]))
            if ov["notifications"]:
                parts.append("🔔 Benachrichtigungen:\n" + "\n".join(f"- [{n['reason']}] {n['title']} ({n['repo']})" for n in ov["notifications"][:10]))
            return "\n\n".join(parts) or "Nichts offen – alles erledigt. 🎉"
        if act == "notifications":
            ns = await notifications()
            return "\n".join(f"- [{n['reason']}] {n['type']}: {n['title']} ({n['repo']}) {n['url']}" for n in ns) or "Keine Benachrichtigungen."
        if act == "repos":
            rs = await my_repos(str(a.get("query") or ""))
            return "\n".join(f"- {x['full']}{' 🔒' if x['private'] else ''} ⭐{x['stars']} {x['lang'] or ''} – {x['desc'][:100]}" for x in rs) or "Keine Repositories."
        if act == "search":
            res = await search(str(a.get("query") or ""), str(a.get("kind") or "code"))
            return "\n".join("- " + (_fmt_issue(x) if "number" in x else " ".join(str(v) for v in x.values())) for x in res) or "Nichts gefunden."
        if act == "create_repo":
            j = await call("POST", "/user/repos", json={"name": a.get("name"), "private": bool(a.get("private", True)), "description": a.get("body") or "",
                                                        "auto_init": True})
            return f"✅ Repository angelegt: {j['html_url']}"
        o, r = split_repo(str(a.get("repo") or a.get("url") or ""))
        n = int(a.get("number") or 0)
        if act == "repo":
            d = await repo_info(o, r)
            return (f"{d['full']}{' 🔒' if d['private'] else ''} – {d['desc']}\n⭐{d['stars']} · Forks {d['forks']} · offene Issues/PRs {d['issues']} · "
                    f"Haupt-Branch {d['branch']} · Sprachen {', '.join(d['langs'])}\nDateien: {', '.join(f['name'] + ('/' if f['type'] == 'dir' else '') for f in d['files'])}\n"
                    "Letzte Commits:\n" + "\n".join(f"- {c['sha']} {c['msg']} ({c['who']})" for c in d["commits"]) + f"\n\nREADME:\n{d['readme'][:3000]}")
        if act == "read":
            d = await read(o, r, str(a.get("path") or ""), str(a.get("ref") or ""))
            if "items" in d:
                return f"{o}/{r}/{d['dir']}:\n" + "\n".join(f"- {x['name']}{'/' if x['type'] == 'dir' else ''}" for x in d["items"])
            if d.get("binary"):
                return f"{d['file']}: Binärdatei/zu groß ({d.get('size')} Bytes) – {d.get('url')}"
            return f"{d['file']} ({d['size']} Bytes):\n{d['text'][:25000]}"
        if act == "issues":
            items = await issues(o, r, str(a.get("state") or "open"), str(a.get("kind") or "issue"), str(a.get("labels") or ""))
            return "\n".join("- " + _fmt_issue(i) for i in items) or "Keine."
        if act == "issue":
            d = await issue(o, r, n)
            return (f"{'PR' if d['pr'] else 'Issue'} #{n}: {d['title']} [{d['state']}] von {d['user']} {d['labels']}\n{d['url']}\n\n{d['body']}\n\n"
                    + "\n\n".join(f"— {c['user']}: {c['body']}" for c in d["thread"]))
        if act == "pr":
            d = await pr(o, r, n)
            files = "\n\n".join(f"### {f['file']} ({f['status']}, +{f['add']}/-{f['del']})\n{f['patch']}" + (" …(gekürzt)" if f["cut"] else "") for f in d["files"])
            return (f"PR #{n}: {d['title']} [{d['state']}{', Entwurf' if d['draft'] else ''}] von {d['user']} · {d['head']} → {d['base']} · CI: {d['ci'] or '–'} · "
                    f"mergebar: {d['mergeable']}\n{d['url']}\nReviews: {', '.join(v['user'] + '=' + v['state'] for v in d['reviews']) or 'keine'}\n\n{d['body']}\n\n"
                    f"GEÄNDERTE DATEIEN:\n{files}")
        if act == "ci":
            d = await ci_doctor(o, r, int(a.get("run") or 0))
            if d.get("ok"):
                return d["text"]
            return (f"🔴 Lauf {d['run']} „{d['name']}“ auf {d['branch']} ({d['commit']})\n{d['url']}\n\n" +
                    "\n\n".join(f"Job „{j['job']}“ – fehlgeschlagen bei: {', '.join(j['steps']) or '?'}\n```\n{j['log']}\n```" for j in d["jobs"]))
        if act == "runs":
            return "\n".join(f"- {x['id']} {x['name']}: {x['title']} [{x['status']}/{x['result'] or '…'}] {x['branch']}" for x in await runs(o, r)) or "Keine Läufe."
        if act == "releases":
            return "\n".join(f"- {x['tag']} {x['name'] or ''}{' (Entwurf)' if x['draft'] else ''} {x['date'] or ''} {x['assets']}" for x in await releases(o, r)) or "Keine Releases."
        if act == "clone":
            return "✅ Liegt jetzt in: " + await clone(o, r, str(a.get("ref") or ""))
        if act == "issue_create":
            labels = [l.strip() for l in str(a.get("labels") or "").split(",") if l.strip()]
            j = await call("POST", f"/repos/{o}/{r}/issues", json={"title": a.get("title"), "body": a.get("body") or "", **({"labels": labels} if labels else {})})
            return f"✅ Issue #{j['number']} angelegt: {j['html_url']}"
        if act == "comment":
            j = await call("POST", f"/repos/{o}/{r}/issues/{n}/comments", json={"body": a.get("body") or ""})
            return f"✅ Kommentiert: {j['html_url']}"
        if act in ("close", "reopen"):
            await call("PATCH", f"/repos/{o}/{r}/issues/{n}", json={"state": "closed" if act == "close" else "open"})
            return f"✅ #{n} {'geschlossen' if act == 'close' else 'wieder offen'}."
        if act == "label":
            await call("POST", f"/repos/{o}/{r}/issues/{n}/labels", json={"labels": [l.strip() for l in str(a.get("labels") or "").split(",") if l.strip()]})
            return f"✅ Labels an #{n} gesetzt."
        if act == "review":
            ev = str(a.get("event") or "COMMENT").upper()
            await call("POST", f"/repos/{o}/{r}/pulls/{n}/reviews", json={"event": ev, "body": a.get("body") or ""})
            return f"✅ Review für PR #{n} abgegeben ({ev})."
        if act == "merge":
            j = await call("PUT", f"/repos/{o}/{r}/pulls/{n}/merge", json={"merge_method": str(a.get("method") or "squash")})
            return f"✅ PR #{n} gemergt ({j.get('sha', '')[:7]})."
        if act == "change":
            files = a.get("files") or {}
            if not isinstance(files, dict):
                return "files muss ein Objekt {pfad: inhalt} sein."
            res = await change(o, r, files, str(a.get("message") or a.get("title") or "Änderung von Flexano"), str(a.get("branch") or ""),
                               str(a.get("base") or ""), a.get("pr", True) is not False, str(a.get("title") or ""), str(a.get("body") or ""), int(a.get("issue") or 0))
            return (f"✅ Commit {res['commit']} auf Branch „{res['branch']}“: {res['commit_url']}" +
                    (f"\nPR #{res['pr']['number']}: {res['pr']['url']}" if res["pr"] else ""))
        if act == "rerun":
            await call("POST", f"/repos/{o}/{r}/actions/runs/{int(a.get('run') or 0)}/rerun-failed-jobs")
            return "✅ Fehlgeschlagene Jobs laufen neu."
        if act == "release_create":
            j = await call("POST", f"/repos/{o}/{r}/releases", json={"tag_name": a.get("tag"), "name": a.get("name") or a.get("tag"), "body": a.get("body") or "",
                                                                    "generate_release_notes": not a.get("body")})
            return f"✅ Release veröffentlicht: {j['html_url']}"
        return "Unbekannte Aktion."
    except GHError as e:
        return str(e)
    except KeyError as e:
        return f"Unbekannte Art von Link/Aktion ({e})."
