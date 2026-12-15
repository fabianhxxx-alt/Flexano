"""Server-Bereich: Persönlicher Assistent, Kalender, Tresor und Nebenfrage.

Wird am Ende von server.py geladen und hängt seine Routen an dieselbe App.
"""
from __future__ import annotations

# ruff: noqa: F401  (gemeinsame Namen aus dem Server)
from .. import assistent
from .. import kalender as kal_mod
from .. import notizen
from .. import projekte
from .. import vault as vault_mod
from ..server import (  # noqa: E402
    FileResponse,
    HTMLResponse,
    HTTPException,
    Request,
    _t,
    agent_mod,
    app,
    i18n,
    json,
    providers,
    settings,
    store,
    time,
)
from .. import server as _srv  # noqa: E402


async def broadcast(ev):  # beim Aufruf nachschlagen (Tests können server.broadcast ersetzen)
    await _srv.broadcast(ev)


# ------------------------------------------------------------------ Kalender


@app.get("/api/calendar")
async def cal_list(start: float, end: float):
    return {"events": kal_mod.between(start, end), "jobs": kal_mod.jobs_between(start, end), "kinds": kal_mod.KINDS}


@app.post("/api/calendar")
async def cal_save(body: dict):
    try:
        e = kal_mod.save(body)
    except (ValueError, KeyError) as ex:
        raise HTTPException(400, str(ex))
    await broadcast({"type": "calendar_changed"})
    return e


@app.delete("/api/calendar/{eid}")
async def cal_del(eid: str):
    kal_mod.delete(eid)
    await broadcast({"type": "calendar_changed"})
    return {"ok": True}


# ------------------------------------------------------------------ Tresor
@app.get("/api/vault")
async def vault_list():
    return vault_mod.listing()


@app.post("/api/vault")
async def vault_put(body: dict):
    try:
        return vault_mod.put(body.get("name", ""), body.get("value", ""), body.get("kind", "passwort"), body.get("note", ""),
                             body.get("domains"))
    except ValueError as e:
        raise HTTPException(400, str(e))


@app.delete("/api/vault/{vid}")
async def vault_del(vid: str):
    return {"ok": vault_mod.delete(vid)}


@app.post("/api/vault/answer")
async def vault_answer(body: dict):
    """Antwort auf eine Tresor-Anfrage aus dem Chat: Wert in den Tresor, die KI bekommt nur den Platzhalter."""
    q = agent_mod.QUESTIONS.get(body.get("qid", ""))
    name = (body.get("name") or ((q or {}).get("secret") or {}).get("name") or "Geheimnis").strip()
    try:
        vault_mod.put(name, body.get("value", ""), body.get("kind") or "passwort", ((q or {}).get("secret") or {}).get("why", ""))
    except ValueError as e:
        raise HTTPException(400, str(e))
    if q and q.get("secret"):
        q["secret"]["name"] = name
    ok = agent_mod.resolve_question(body.get("qid", ""), "Gespeichert als {{tresor:" + name + "}}", from_vault=True) if q else False
    return {"ok": True, "answered": ok, "name": name}



# ------------------------------------------------------------------ Nebenfrage (/btw) & Wenn-dann-Merker
@app.post("/api/chat/btw")
async def chat_btw(body: dict):
    """Schnelle Nebenfrage zum aktuellen Gespräch – wird nicht gespeichert und stört die laufende Arbeit nicht."""
    q = (body.get("message") or "").strip()
    hist = [m for m in store.get_messages(body.get("session_id") or "") if m["role"] in ("user", "assistant")][-10:]
    ctx = "\n".join(f"{m['role']}: {m['content'][:1500]}" for m in hist)[-8000:]
    models = agent_mod._usable(settings.get("models.free_fast")) + agent_mod._usable(settings.get("models.free_main"))
    for ref in models[:4]:
        try:
            rep = await providers.chat(ref, [{"role": "system", "content": "Beantworte kurz eine Nebenfrage zum folgenden Gespräch. Nur Text, keine Werkzeuge. " + i18n.reply_language()},
                                             {"role": "user", "content": f"Gespräch bisher:\n{ctx or '(leer)'}\n\nNebenfrage: {q}"}], max_tokens=1200)
            if rep.text.strip():
                return {"text": rep.text.strip(), "model": ref}
        except Exception:
            continue
    raise HTTPException(503, _t("Gerade kein Modell frei"))


@app.get("/api/intents")
async def intents_list():
    return store.q("SELECT * FROM intents ORDER BY created DESC")


@app.delete("/api/intents/{iid}")
async def intents_del(iid: str):
    store.q("DELETE FROM intents WHERE id=?", (iid,))
    return {"ok": True}



@app.get("/api/fallbacks")
async def fallbacks():
    """Vorschau: welche Modelle Flexano nacheinander probiert (eigene + automatisch gewählte)."""
    from ..features import is_free_model
    out = {}
    for role, key, kind in (("main", "free_main", "main"), ("fast", "free_fast", "fast"), ("checker", "free_checker", "main")):
        own = agent_mod._usable(settings.get(f"models.{key}"))
        chain = agent_mod._with_fallback(own, kind)
        out[role] = [{"ref": r, "own": r in own, "free": is_free_model(r), "local": agent_mod.is_local_ref(r)} for r in chain]
    return out


# ------------------------------------------------------------------ Persönlicher Assistent
def _assist_item(i: dict) -> dict:
    return {**{k: v for k, v in i.items() if k not in ("key",)}, "can_send": assistent.can_send(i)}


@app.get("/api/assistent")
async def assistent_status(alle: bool = False):
    from ..channels import conf as ch_conf
    e = ch_conf("email")
    items = assistent.inbox() if alle else [i for i in assistent.inbox() if i["status"] in ("neu", "offen") or time.time() - i["ts"] < 3 * 86400]
    d = assistent._load()
    return {"conf": assistent.conf(), "items": [_assist_item(i) for i in items[:150]], "style": d.get("style") or "",
            "examples": len(d.get("examples") or []), "learning": assistent.learning_allowed(),
            "mail_ready": bool(e.get("address") and e.get("imap_host") and settings.secret("email_password")),
            "mail_msg": assistent.STATE["mail_msg"], "telegram": bool(settings.secret("telegram_bot_token"))}


@app.post("/api/assistent/einstellungen")
async def assistent_conf(body: dict):
    return assistent.set_conf(body)


@app.post("/api/assistent/nachricht")
async def assistent_nachricht(body: dict):
    try:
        it = assistent.add_message(str(body.get("text") or ""), str(body.get("sender") or ""), str(body.get("subject") or ""), "manuell")
    except ValueError:
        raise HTTPException(400, _t("Bitte zuerst eine Nachricht einfügen."))
    return _assist_item(await assistent.analyze(it["id"], str(body.get("hint") or "")))


@app.post("/api/assistent/{mid}/auswerten")
async def assistent_auswerten(mid: str, body: dict):
    try:
        return _assist_item(await assistent.analyze(mid, str(body.get("hint") or "")))
    except KeyError:
        raise HTTPException(404)


@app.post("/api/assistent/{mid}/termin/{idx}")
async def assistent_termin(mid: str, idx: int):
    try:
        ev = assistent.add_event(mid, idx)
    except (KeyError, IndexError, TypeError):
        raise HTTPException(404)
    except ValueError as e:
        raise HTTPException(400, str(e))
    await broadcast({"type": "calendar_changed"})
    return {"event": ev, "item": _assist_item(assistent.get(mid))}


@app.post("/api/assistent/{mid}/aufgabe/{idx}")
async def assistent_aufgabe(mid: str, idx: int):
    try:
        tid = assistent.add_task(mid, idx)
    except (KeyError, IndexError, TypeError):
        raise HTTPException(404)
    return {"todo": tid, "item": _assist_item(assistent.get(mid))}


@app.post("/api/assistent/{mid}/status")
async def assistent_status_setzen(mid: str, body: dict):
    st = str(body.get("status") or "")
    if st not in ("neu", "offen", "erledigt", "beantwortet", "ignoriert"):
        raise HTTPException(400)
    if st == "beantwortet":
        it = await assistent.mark_answered(mid, str(body.get("text") or ""))
    else:
        it = assistent._update(mid, status=st)
    if not it:
        raise HTTPException(404)
    return _assist_item(it)


@app.post("/api/assistent/{mid}/senden")
async def assistent_senden(mid: str, body: dict):
    text = str(body.get("text") or "").strip()
    if not text:
        raise HTTPException(400, _t("Die Antwort ist leer."))
    try:
        msg = await assistent.send_reply(mid, text)
    except KeyError:
        raise HTTPException(404)
    except Exception as e:
        raise HTTPException(400, str(e))
    return {"msg": msg, "item": _assist_item(assistent.get(mid))}


@app.delete("/api/assistent/{mid}")
async def assistent_loeschen(mid: str):
    return {"ok": assistent.delete(mid)}


@app.post("/api/assistent/tag")
async def assistent_tag(body: dict):
    return await assistent.plan_day(str(body.get("date") or "") or None, str(body.get("hint") or ""))


@app.post("/api/assistent/tag/eintragen")
async def assistent_tag_eintragen(body: dict):
    n = assistent.apply_blocks(str(body.get("date") or ""), body.get("blocks") or [])
    await broadcast({"type": "calendar_changed"})
    return {"n": n}


@app.post("/api/assistent/briefing")
async def assistent_briefing(body: dict):
    if body.get("senden"):
        return {"text": await assistent.send_briefing(broadcast)}
    return {"text": assistent.briefing_text(str(body.get("date") or "") or None)}


@app.post("/api/assistent/stil")
async def assistent_stil(body: dict):
    if body.get("neu"):
        return {"style": await assistent.rebuild_style(force=True)}
    assistent.set_style(str(body.get("style") or ""))
    return {"style": assistent.style()}


@app.delete("/api/assistent/stil")
async def assistent_stil_vergessen():
    assistent.forget_style()
    return {"ok": True}


@app.post("/api/assistent/postfach")
async def assistent_postfach():
    if assistent.STATE["running"]:
        return {"msg": _t("Läuft schon …")}
    return await assistent.mail_check(broadcast)


@app.post("/api/auftrag/aufbereiten")
async def auftrag_aufbereiten(body: dict):
    text = str(body.get("text") or "").strip()
    if not text:
        raise HTTPException(400, _t("Bitte zuerst etwas hineinschreiben."))
    return await notizen.refine(text, body.get("antworten") or [], body.get("bisher") or None)


@app.post("/api/auftrag/planen")
async def auftrag_planen(body: dict):
    try:
        return await notizen.plan_job(body, broadcast)
    except ValueError as e:
        raise HTTPException(400, _t(str(e)))

# Abgeschottet: eigener „leerer“ Ursprung → das Projekt-JavaScript kann Flexano' Schnittstelle nicht bedienen
_PROJ_CSP = ("sandbox allow-scripts allow-forms allow-modals allow-popups allow-popups-to-escape-sandbox allow-pointer-lock "
             "allow-downloads allow-orientation-lock allow-presentation")


@app.get("/projekte/{key}/{path:path}")
async def projekt_datei(key: str, path: str = ""):
    from fastapi.responses import Response
    d = projekte.resolve(key)
    if not d:
        raise HTTPException(404)
    if path == "_speicher":
        f = d / "_speicher.json"
        data = f.read_text("utf-8") if f.exists() else "{}"
        return Response(data, media_type="application/json", headers={"Access-Control-Allow-Origin": "*", "Cache-Control": "no-store"})
    f = (d / (path or projekte.start_file(d) or "index.html")).resolve()
    if f.is_dir():
        f = f / (projekte.start_file(f) or "index.html")
    rel = f.relative_to(d.resolve()).as_posix() if d.resolve() in f.parents else ""
    if not rel or rel.startswith(".") or rel in ("projekt.json", "_speicher.json") or not f.is_file():
        raise HTTPException(404)
    hdr = {"Content-Security-Policy": _PROJ_CSP, "X-Content-Type-Options": "nosniff", "Cache-Control": "no-cache",
           "Referrer-Policy": "no-referrer"}
    if f.suffix.lower() in (".html", ".htm"):
        return HTMLResponse(projekte.inject(f.read_text("utf-8", "replace")), headers=hdr)
    return FileResponse(f, headers=hdr)


@app.get("/projekte/{key}")
async def projekt_start(key: str):
    from fastapi.responses import RedirectResponse
    if not projekte.resolve(key):
        raise HTTPException(404)
    return RedirectResponse(f"/projekte/{key}/")


@app.post("/projekte/{key}/_speicher")
async def projekt_speicher(key: str, request: Request):
    """Spielstände/Einstellungen eines Projekts (sein localStorage). Nur für dieses eine Projekt, max. 1 MB."""
    from fastapi.responses import Response
    d = projekte.resolve(key)
    if not d:
        raise HTTPException(404)
    body = await request.body()
    if len(body) > projekte.STORE_MAX:
        raise HTTPException(413)
    try:
        data = json.loads(body or b"{}")
        assert isinstance(data, dict)
    except Exception:
        raise HTTPException(400)
    (d / "_speicher.json").write_text(json.dumps(data, ensure_ascii=False), "utf-8")
    return Response(status_code=204, headers={"Access-Control-Allow-Origin": "*"})
