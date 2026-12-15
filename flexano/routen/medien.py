"""Server-Bereich: Medien, Galerie, lokale Modelle und 3D-Werkstatt.

Wird am Ende von server.py geladen und hängt seine Routen an dieselbe App.
"""
from __future__ import annotations

# ruff: noqa: F401  (gemeinsame Namen aus dem Server)
from .. import local as local_mod
from .. import media as media_mod
from .. import modell3d
from ..server import (  # noqa: E402
    FileResponse,
    HTTPException,
    Path,
    _t,
    app,
    asyncio,
    settings,
)
from .. import server as _srv  # noqa: E402


async def broadcast(ev):  # beim Aufruf nachschlagen (Tests können server.broadcast ersetzen)
    await _srv.broadcast(ev)


# ------------------------------------------------------------------ Medien & Galerie
@app.get("/api/media")
async def media_list(kind: str = ""):
    return {"items": media_mod.gallery(kind), "providers": {k: media_mod.available(k) for k in media_mod.ORDER},
            "settings": settings.get("media") or {}}


@app.post("/api/media/create")
async def media_create(body: dict):
    kind, prompt = body.get("kind", "image"), (body.get("prompt") or "").strip()
    if not prompt:
        raise HTTPException(400, _t("Beschreibung fehlt"))
    try:
        if kind == "music":
            r = await media_mod.music(prompt, int(body.get("seconds") or 30), body.get("provider") or "")
        elif kind == "video":
            r = await media_mod.video(prompt, int(body.get("seconds") or 8), body.get("provider") or "")
        else:
            r = await media_mod.image(prompt, int(body.get("width") or 1024), int(body.get("height") or 1024), body.get("provider") or "")
    except Exception as e:
        raise HTTPException(400, str(e)[:400])
    await broadcast({"type": "media_done", "kind": kind, **r})
    return r


@app.delete("/api/media")
async def media_delete(path: str):
    p = Path(path).resolve()
    root = (Path(settings.get("tools.workdir")) ).resolve()
    if root not in p.parents or not p.is_file():
        raise HTTPException(400, _t("Nur Dateien aus dem Arbeitsordner"))
    p.unlink()
    return {"ok": True}



# ------------------------------------------------------------------ Lokale Modelle


@app.get("/api/local")
async def local_status():
    return await local_mod.status()


@app.post("/api/local/pull")
async def local_pull(body: dict):
    asyncio.create_task(local_mod.pull(body.get("name", ""), broadcast))
    return {"ok": True}


@app.post("/api/local/use")
async def local_use(body: dict):
    return local_mod.use(body.get("ref", ""), body.get("role", "local"))


@app.delete("/api/local/{name:path}")
async def local_delete(name: str):
    return {"ok": await local_mod.delete(name)}



# ------------------------------------------------------------------ 3D-Werkstatt
@app.get("/api/modelle3d")
async def modelle3d_liste():
    return {"items": modell3d.all_models(), "meshy": bool(modell3d.meshy_key())}


@app.get("/api/modelle3d/{name}/datei/{fmt}")
async def modell3d_datei(name: str, fmt: str):
    f = {"glb": "modell.glb", "stl": "modell.stl", "obj": "modell.obj", "png": "vorschau.png"}.get(fmt)
    p = modell3d.mdir(name) / (f or "-")
    if not f or not p.is_file():
        raise HTTPException(404)
    return FileResponse(p, filename=None if fmt == "png" else f"{modell3d.mdir(name).name}.{fmt}",
                        headers={"Cache-Control": "no-cache"})


@app.post("/api/modelle3d/{name}/{action}")
async def modell3d_aktion(name: str, action: str):
    d = modell3d.mdir(name)
    if not (d / "modell.json").exists():
        raise HTTPException(404)
    if action == "zeigen":
        from .. import viewer
        await viewer.show({"path": str(d / "modell.glb"), "title": modell3d.meta(d).get("title") or d.name})
        return {"ok": True}
    if action == "zurueck":
        return {"text": _t(modell3d.rollback(d.name))}
    if action == "ordner":
        from .. import apps
        return {"text": str(await apps.tool({"action": "open", "path": str(d)}))}
    raise HTTPException(400)
