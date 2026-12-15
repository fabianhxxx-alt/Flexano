"""Server-Bereich: Eigene Projekte, GitHub sowie Notizen & Aufträge.

Wird am Ende von server.py geladen und hängt seine Routen an dieselbe App.
"""
from __future__ import annotations

# ruff: noqa: F401  (gemeinsame Namen aus dem Server)
from .. import github_hub
from .. import notizen
from .. import studio
from ..server import (  # noqa: E402
    HTTPException,
    _t,
    app,
    settings,
)


# ------------------------------------------------------------------ Eigene Projekte (Webseiten, Spiele, Programme)


# ------------------------------------------------------------------ GitHub
async def _gh(coro):
    try:
        return await coro
    except github_hub.GHError as e:
        raise HTTPException(400, _t(str(e)))


@app.get("/api/github/status")
async def gh_status():
    import shutil as _sh
    return {"connected": bool(github_hub.token()), "me": await github_hub.me(), "cli": bool(_sh.which("gh")),
            "watch": settings.get("github.watch", True)}


@app.post("/api/github/connect")
async def gh_connect(body: dict):
    tok = github_hub.gh_cli_token() if body.get("from_cli") else str(body.get("token") or "").strip()
    if not tok:
        raise HTTPException(400, _t("Kein Schlüssel – bei der GitHub-CLI erst „gh auth login“ ausführen.") if body.get("from_cli") else _t("Bitte den Schlüssel einfügen."))
    old = settings.secret("github_token")
    settings.set_secret("github_token", tok)
    who = await github_hub.me()
    if not who:
        settings.set_secret("github_token", old)
        raise HTTPException(400, _t("GitHub hat den Schlüssel nicht angenommen."))
    return await gh_status()


@app.post("/api/github/disconnect")
async def gh_disconnect():
    settings.set_secret("github_token", "")
    return await gh_status()


@app.get("/api/github/overview")
async def gh_overview():
    return await _gh(github_hub.overview())


@app.get("/api/github/repos")
async def gh_repos(q: str = ""):
    return {"items": await _gh(github_hub.my_repos(q))}


@app.get("/api/github/open")
async def gh_open(url: str):
    p = github_hub.parse_url(url)
    if not p:
        raise HTTPException(400, _t("Das ist kein GitHub-Link."))
    return p


@app.get("/api/github/repo/{o}/{r}")
async def gh_repo(o: str, r: str):
    return await _gh(github_hub.repo_info(o, r))


@app.get("/api/github/repo/{o}/{r}/{section}")
async def gh_section(o: str, r: str, section: str, path: str = "", ref: str = "", state: str = "open", number: int = 0):
    if section == "files":
        return await _gh(github_hub.read(o, r, path, ref))
    if section in ("issues", "prs"):
        return {"items": await _gh(github_hub.issues(o, r, state, "pr" if section == "prs" else "issue"))}
    if section == "issue":
        return await _gh(github_hub.issue(o, r, number))
    if section == "pr":
        return await _gh(github_hub.pr(o, r, number))
    if section == "runs":
        return {"items": await _gh(github_hub.runs(o, r))}
    if section == "releases":
        return {"items": await _gh(github_hub.releases(o, r))}
    raise HTTPException(404)


@app.get("/api/studio")
async def studio_status():
    m = settings.get("media") or {}
    return {"engines": studio.engines(), "models": studio.all_text_models(),
            "settings": {"image": m.get("image", "auto"), "music": m.get("music", "auto"), "video": m.get("video", "auto"),
                         "model3d": m.get("model3d", "code"), "text_model": m.get("text_model", ""), "image_edit": m.get("image_edit", "")}}


@app.post("/api/studio")
async def studio_save(body: dict):
    allowed = {"image", "music", "video", "model3d", "text_model", "image_edit"}
    for k, v in body.items():
        if k in allowed:
            settings.set(f"media.{k}", str(v or ""))
    return await studio_status()


# ------------------------------------------------------------------ Notizen & Aufträge aufbereiten
@app.get("/api/notizen")
async def notizen_liste():
    return {"items": notizen.all_notes(), "sicht": notizen.SICHT}


@app.post("/api/notizen")
async def notiz_speichern(body: dict):
    return notizen.save(body)


@app.delete("/api/notizen/{nid}")
async def notiz_loeschen(nid: str):
    return {"ok": notizen.delete(nid)}


@app.get("/api/notizen/notion")
async def notion_status():
    c = notizen.notion_conf()
    return {"enabled": bool(c.get("enabled")), "parent": c.get("parent", ""), "interval": c.get("interval", 15),
            "token": bool(notizen.notion_token()), "last": notizen.SYNC["last"], "msg": notizen.SYNC["msg"], "running": notizen.SYNC["running"]}


@app.post("/api/notizen/notion")
async def notion_setup(body: dict):
    if body.get("token"):
        settings.set_secret("notion_token", str(body["token"]).strip())
    if "parent" in body and body["parent"] and not notizen.page_id(str(body["parent"])):
        raise HTTPException(400, _t("Das ist kein Notion-Link (bitte den Link der Seite kopieren)."))
    c = {**notizen.notion_conf(), **{k: body[k] for k in ("enabled", "parent", "interval") if k in body}}
    settings.set("notizen.notion", c)
    return await notion_status()


@app.post("/api/notizen/notion/jetzt")
async def notion_jetzt():
    return await notizen.notion_sync()
