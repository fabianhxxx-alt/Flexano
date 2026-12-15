"""Server-Bereich: Handy-App, Fernzugriff und Fernbedienung.

Wird am Ende von server.py geladen und hängt seine Routen an dieselbe App.
"""
from __future__ import annotations

# ruff: noqa: F401  (gemeinsame Namen aus dem Server)
from .. import projekte
from .. import remote as remote_mod
from .. import widgets
from ..server import (  # noqa: E402
    FileResponse,
    HTTPException,
    Request,
    StreamingResponse,
    _LOGIN_FAILS,
    _client_id,
    _global_fail,
    _global_locked,
    _load_sessions,
    _new_session,
    _save_sessions,
    _t,
    _token,
    _tunnel_password_allowed,
    _via_tunnel,
    app,
    asyncio,
    extensions,
    grundlagen,
    handy,
    hashlib,
    settings,
    time,
)
from .. import server as _srv  # noqa: E402


async def broadcast(ev):  # beim Aufruf nachschlagen (Tests können server.broadcast ersetzen)
    await _srv.broadcast(ev)


def _security_alert(*a, **k):  # beim Aufruf nachschlagen
    return _srv._security_alert(*a, **k)


# ------------------------------------------------------------------ Fernzugriff


@app.get("/api/remote")
async def remote_status():
    st = remote_mod.status()
    st["password"] = settings.get("server.password") or ""
    st["password_weak"] = remote_mod.weak_password(st["password"]) if st["password"] else False
    st["tunnel_password"] = _tunnel_password_allowed()
    st["devices"] = len(handy.devices())
    return st


@app.post("/api/remote/lan")
async def remote_lan(body: dict):
    return remote_mod.set_lan(bool(body.get("on")))


@app.post("/api/remote/tunnel")
async def remote_tunnel(body: dict):
    return await (remote_mod.start_tunnel() if body.get("on") else remote_mod.stop_tunnel())


@app.post("/api/remote/password")
async def remote_password(body: dict):
    pw = (body.get("password") or "").strip()
    if body.get("new"):
        settings.set("server.password", "")
        pw = remote_mod.ensure_password()
    elif len(pw) >= 6:
        settings.set("server.password", pw)
    else:
        raise HTTPException(400, _t("Mindestens 6 Zeichen"))
    return {"password": pw}



# ------------------------------------------------------------------ Handy-App
def _session_hash(request: Request) -> str:
    tok = request.headers.get("x-flexano-token") or request.cookies.get("flexano_auth") or ""
    return hashlib.sha256(tok.encode()).hexdigest() if tok else ""


@app.post("/api/handy/koppeln")
async def handy_koppeln():
    return handy.new_pair_code()


@app.post("/api/handy/verbinden")
async def handy_verbinden(body: dict, request: Request):
    """Die App tauscht den einmaligen Kopplungs-Code gegen ein eigenes Geräte-Token."""
    who, now = _client_id(request), time.time()
    fails = [x for x in _LOGIN_FAILS.get("handy:" + who, []) if now - x < 900]
    if len(fails) >= 10 or _global_locked():
        raise HTTPException(429, _t("Zu viele Versuche. Bitte in 15 Minuten nochmal."))
    if not _token() or not handy.take_pair_code(str(body.get("code") or "")):
        _LOGIN_FAILS["handy:" + who] = fails + [now]
        _global_fail("Kopplungs-Code", request)
        await asyncio.sleep(1)
        raise HTTPException(401, _t("Der Kopplungs-Code ist ungültig oder abgelaufen – bitte am PC einen neuen QR-Code zeigen."))
    tok = _new_session(request, "device")
    dev = handy.add_device(str(body.get("device") or ""), hashlib.sha256(tok.encode()).hexdigest(), request.headers.get("user-agent", ""))
    await broadcast({"type": "handy_changed"})
    _security_alert("📱 Neues Handy gekoppelt", f"„{dev['name']}“ ({'über den Tunnel' if _via_tunnel(request) else 'im Heimnetz'}). "
                                               "Warst du das nicht: am PC unter Handy-App abmelden.")
    return {"token": tok, "device": dev["id"], **handy.hello()}


@app.get("/api/handy/hallo")
async def handy_hallo(request: Request):
    d = handy.touch(_session_hash(request), request.headers.get("user-agent", ""))
    return {**handy.hello(), "device": d["id"] if d else ""}


@app.get("/api/handy/geraete")
async def handy_geraete():
    from .. import remote as _remote, updater as _upd
    dl = f"https://github.com/{_upd.repo()}/releases/latest"
    return {"items": [handy.public(d) for d in handy.devices()], **handy.addresses(), "download_url": dl, "download_qr": _remote.qr_svg(dl)}


@app.delete("/api/handy/geraete/{did}")
async def handy_geraet_weg(did: str):
    h = handy.remove_device(did)
    if h is None:
        raise HTTPException(404)
    d = _load_sessions()
    d.pop(h, None)
    _save_sessions(d)
    await broadcast({"type": "handy_changed"})
    return {"ok": True}


@app.get("/api/handy/app-update")
async def handy_app_update():
    info, err = await handy.best_apk()
    if not info and err:
        if "404" in err:
            raise HTTPException(502, _t("GitHub zeigt die Releases gerade nicht an (Konto oder Repository nicht sichtbar). Leg die neue App-Datei am PC unter Einstellungen → Handy-App ab – oder trag unter Updates deinen GitHub-Zugang ein."))
        raise HTTPException(502, _t("GitHub gerade nicht erreichbar: {e}", e=err))
    return {k: v for k, v in (info or {}).items() if k not in ("api_url", "path")} or {"version": ""}


@app.get("/api/handy/widgets")
async def handy_widgets():
    return {"items": widgets.available()}


@app.get("/api/handy/widget/{key}")
async def handy_widget(key: str, force: int = 0):
    return await widgets.content(key, bool(force))


@app.delete("/api/handy/widgets/{key}")
async def handy_widget_weg(key: str):
    ok = widgets.remove_custom(key)
    await broadcast({"type": "widgets_changed"})
    return {"ok": ok}


@app.post("/api/handy/update-anstossen")
async def handy_update_anstossen():
    """Allen gekoppelten Handys melden: neue App-Version bereit – ein Tipp auf die Benachrichtigung installiert sie."""
    info, _ = await handy.best_apk()
    if not info:
        raise HTTPException(404, _t("Noch keine Android-App gefunden – lege die App-Datei ab oder warte, bis GitHub erreichbar ist."))
    await broadcast({"type": "app_update", "version": info["version"]})
    return {"version": info["version"], "devices": len(handy.devices())}


@app.get("/api/handy/app-dateien")
async def handy_app_dateien():
    info, err = await handy.best_apk()
    return {"local": [{k: v for k, v in i.items() if k != "path"} for i in handy.local_apks()],
            "best": {k: v for k, v in (info or {}).items() if k not in ("api_url", "path")}, "github_error": err,
            "devices": [handy.public(d) for d in handy.devices()]}


@app.post("/api/handy/app-datei")
async def handy_app_datei(request: Request):
    form = await request.form()
    f = form.get("file")
    if not getattr(f, "filename", None):
        raise HTTPException(400, _t("Bitte eine .apk-Datei wählen."))
    try:
        i = handy.save_local_apk(f.filename, await f.read())
    except ValueError as e:
        raise HTTPException(400, _t(str(e)))
    return {k: v for k, v in i.items() if k != "path"}


@app.get("/api/handy/app-update/apk")
async def handy_app_apk():
    info, _ = await handy.best_apk()
    if not info:
        raise HTTPException(404, _t("Noch keine Android-App veröffentlicht."))
    return StreamingResponse(handy.stream_apk(info), media_type="application/vnd.android.package-archive",
                             headers={"Content-Disposition": f'attachment; filename="{info["name"]}"', "Content-Length": str(info["size"]),
                                      "X-Apk-Sha256": info.get("sha256") or "", "X-Apk-Version": info["version"]})


# ------------------------------------------------------------------ Fernbedienung (Fire TV / Android-TV)
_TV_OK = {"key", "open", "stop", "connect", "default", "devices", "info", "apps", "text", "url"}


@app.get("/api/tv")
async def tv_status():
    return {"device": settings.get("tv.device") or "", "apps": sorted({k for k in grundlagen.APPS if k not in ("settings",)}),
            "adb": bool(grundlagen.adb_path())}


@app.post("/api/tv")
async def tv_action(body: dict):
    from ..tools import run_tool
    act = str(body.get("action") or "")
    if act not in _TV_OK:
        raise HTTPException(400, _t("Diese Aktion geht hier nicht – bitte im Chat."))
    args = {k: str(v) for k, v in body.items() if k in ("action", "value", "target", "text", "device") and v not in (None, "")}
    res, err = await run_tool("adb", args, extensions._dashboard_ctx("Fernbedienung"))
    return {"text": res, "error": err, "device": settings.get("tv.device") or ""}


@app.get("/api/projekte")
async def projekte_liste():
    return {"items": projekte.all_projects(), "lan": (settings.get("server.host") or "") in ("0.0.0.0", "::")}


@app.get("/api/projekte/{name}/vorschau")
async def projekt_vorschau(name: str):
    f = projekte.pdir(name) / ".vorschau.png"
    if not f.exists():
        raise HTTPException(404)
    return FileResponse(f, media_type="image/png", headers={"Cache-Control": "no-cache"})


@app.post("/api/projekte/{name}/{action}")
async def projekt_aktion(name: str, action: str):
    from ..tools import TOOLS
    d = projekte.pdir(name)
    if not (d / "projekt.json").exists():
        raise HTTPException(404)
    if action == "zurueck":
        return {"text": _t(projekte.rollback(d.name))}
    if action == "zip":
        return {"text": _t(await TOOLS["project_export"].fn({"name": d.name, "format": "zip"}, None))}
    if action == "ordner":
        from .. import apps
        return {"text": str(await apps.tool({"action": "open", "path": str(d)}))}
    if action == "link":
        return {"link": projekte.link(d.name), "lan": projekte.link(d.name, True)}
    raise HTTPException(400)
