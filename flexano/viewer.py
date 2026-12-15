"""Anzeige: Flexano zeigt Dateien, Webseiten, HTML und 3D-Modelle im Dashboard."""
from __future__ import annotations
from .fehler import swallowed

import asyncio
import hashlib
import json
import mimetypes
import time
import uuid
from pathlib import Path

from .config import DATA, settings

FILE = DATA / "shown.json"
CACHE = DATA / "cache" / "preview"

KINDS = {
    "image": {".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp", ".svg", ".avif", ".ico"},
    "video": {".mp4", ".webm", ".mov", ".mkv", ".ogv", ".m4v"},
    "audio": {".mp3", ".wav", ".ogg", ".oga", ".flac", ".m4a", ".aac", ".opus"},
    "pdf": {".pdf"},
    "model3d": {".glb", ".gltf", ".obj", ".stl", ".ply", ".fbx", ".3mf", ".dae"},
    "markdown": {".md", ".markdown"},
    "table": {".csv", ".tsv"},
    "html": {".html", ".htm"},
    "office": {".docx", ".doc", ".odt", ".rtf", ".xlsx", ".xls", ".ods", ".pptx", ".ppt", ".odp"},
    "text": {".txt", ".log", ".py", ".js", ".ts", ".json", ".yaml", ".yml", ".toml", ".ini", ".cfg", ".sh", ".css", ".xml", ".c",
             ".cpp", ".h", ".java", ".rs", ".go", ".rb", ".php", ".sql", ".kt", ".swift", ".lua", ".r", ".tex", ".env.example", ".conf"},
}


def kind_of(path: str) -> str:
    ext = Path(path).suffix.lower()
    for k, exts in KINDS.items():
        if ext in exts:
            return k
    mt = mimetypes.guess_type(path)[0] or ""
    if mt.startswith("text/"):
        return "text"
    try:
        head = Path(path).read_bytes()[:2048]
        if b"\0" not in head:
            head.decode("utf-8")
            return "text"
    except Exception:
        swallowed()
    return "other"


def _load() -> list:
    try:
        return json.loads(FILE.read_text("utf-8"))
    except Exception:
        return []


def _save(items: list):
    FILE.parent.mkdir(parents=True, exist_ok=True)
    FILE.write_text(json.dumps(items[-150:], ensure_ascii=False, indent=1), "utf-8")


def all_items() -> list:
    return list(reversed(_load()))


def get(i: str) -> dict | None:
    return next((x for x in _load() if x["id"] == i), None)


def _forbidden(p: Path) -> bool:
    s = str(p)
    return "secrets.json" in p.name or "/.ssh/" in s or "/.gnupg/" in s or p.name in ("shadow", "id_rsa", "id_ed25519")


def register(path: str = "", url: str = "", html: str = "", title: str = "", note: str = "") -> dict:
    item = {"id": uuid.uuid4().hex[:10], "ts": time.time(), "title": title, "note": note}
    if html:
        item.update(kind="html", html=html[:500_000], title=title or "HTML")
    elif url:
        item.update(kind="url", url=url, title=title or url)
    else:
        p = Path(path).expanduser().resolve()
        if _forbidden(p):
            raise ValueError("Diese Datei ist geschützt.")
        if not p.exists():
            raise ValueError(f"Datei nicht gefunden: {p}")
        if p.is_dir():
            files = sorted(p.iterdir())[:300]
            item.update(kind="folder", path=str(p), title=title or p.name,
                        files=[{"name": f.name, "dir": f.is_dir(), "size": f.stat().st_size if f.is_file() else 0, "kind": "folder" if f.is_dir() else kind_of(str(f))} for f in files])
        else:
            item.update(kind=kind_of(str(p)), path=str(p), title=title or p.name, size=p.stat().st_size, ext=p.suffix.lower().lstrip("."),
                        mime=mimetypes.guess_type(str(p))[0] or "")
    items = _load()
    if item.get("path"):  # dieselbe Datei kurz hintereinander nochmal gezeigt → keine doppelte Karte
        for old in items[-20:]:
            if old.get("path") == item["path"] and time.time() - old.get("ts", 0) < 1800:
                items.remove(old)
                item["id"] = old["id"]
                break
    items.append(item)
    _save(items)
    return item


def text_of(item: dict, limit: int = 300_000) -> str:
    return Path(item["path"]).read_text("utf-8", "replace")[:limit]


async def office_pdf(item: dict) -> Path:
    """Word/Excel/PowerPoint → PDF (mit LibreOffice) für die Vorschau."""
    src = Path(item["path"])
    h = hashlib.sha1(f"{src}{src.stat().st_mtime}".encode()).hexdigest()[:16]
    CACHE.mkdir(parents=True, exist_ok=True)
    out = CACHE / f"{h}.pdf"
    if out.exists():
        return out
    tmp = CACHE / h
    tmp.mkdir(exist_ok=True)
    pr = await asyncio.create_subprocess_exec("soffice", "--headless", "--convert-to", "pdf", "--outdir", str(tmp), str(src),
                                              stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL)
    await asyncio.wait_for(pr.wait(), 120)
    made = next(tmp.glob("*.pdf"), None)
    if not made:
        raise RuntimeError("Umwandlung fehlgeschlagen (LibreOffice installiert?)")
    made.replace(out)
    return out


async def show(a: dict, ctx=None) -> str:
    """Vom Agenten: etwas in der Anzeige zeigen."""
    from .tools import _path
    path = a.get("path") or ""
    if path and not path.startswith(("http://", "https://")):
        path = str(_path(path))
    elif path:
        a["url"] = path
        path = ""
    item = register(path=path, url=a.get("url", ""), html=a.get("html", ""), title=a.get("title", ""), note=a.get("note", ""))
    pub = {k: v for k, v in item.items() if k != "html"}
    try:
        from .server import broadcast
        await broadcast({"type": "show", "item": pub})
    except Exception:
        swallowed()
    if ctx is not None:
        try:
            await ctx.emit({"type": "show", "item": pub, "depth": getattr(ctx, "depth", 0)})
        except Exception:
            swallowed()
        if getattr(ctx, "source", "") == "telegram" and settings.get("show.to_telegram", True) and item.get("path") and item["kind"] != "folder":
            try:
                from . import telegram
                await telegram.send_file(item["path"], item.get("title", ""))
            except Exception:
                swallowed()
    what = {"model3d": "3D-Modell (drehbar)", "image": "Bild", "video": "Video", "audio": "Audio", "pdf": "PDF", "office": "Office-Dokument",
            "table": "Tabelle", "markdown": "Dokument", "text": "Text/Code", "html": "HTML-Seite", "url": "Webseite", "folder": "Ordner"}.get(item["kind"], "Datei")
    return f"Wird jetzt im Dashboard unter „🖼️ Anzeige“ gezeigt: {what} – {item.get('title')}"
