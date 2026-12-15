"""Tests für: Gründliche Recherche und „Teilen mit Flexano“ vom Handy.

Start:  python -m pytest tests -q   (ohne Internet)
"""
from __future__ import annotations

import asyncio
import os
import sys
import tempfile
from pathlib import Path

import pytest

# ein gemeinsamer, leerer Test-Datenordner für alle Testdateien (nie dein echter Flexano-Ordner)
HOME = Path(os.environ.get("FLEXANO_TEST_HOME") or tempfile.mkdtemp(prefix="flexano-test-"))
os.environ["FLEXANO_TEST_HOME"] = os.environ["FLEXANO_HOME"] = str(HOME)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from fastapi.testclient import TestClient  # noqa: E402

from flexano import agent, research, server  # noqa: E402
from flexano.config import settings  # noqa: E402
from flexano.tools import TOOLS  # noqa: E402


# ------------------------------------------------------------------ Gründliche Recherche
@pytest.fixture
def web(monkeypatch, tmp_path):
    settings.set("tools.workdir", str(tmp_path))
    fetched = []

    async def search(a, ctx):
        q = a["query"]
        return f"1. Treffer zu {q}\n   https://a.example/{len(q)}\n   …\n2. Zweiter\n   https://b.example/x\n   …"

    async def fetch(a, ctx):
        fetched.append(a["url"])
        if "b.example" in a["url"]:
            return "Konnte Seite nicht laden: Zeitüberschreitung"
        return f"# Seite {a['url']}\n{a['url']}\n\nWärmepumpen sparen 30 % Energie. <script>alert(1)</script>"

    async def ask_json(models, system, user, emit, purpose, default):
        return {"queries": ["Wärmepumpe Kosten", "Wärmepumpe Altbau", "Wärmepumpe Förderung"]}

    class Rep:
        text = "# Wärmepumpen\n\n## Kurzfassung\nSie sparen viel Energie [1].\n\n## Details\n**Wichtig:** <script>x</script> [1]"

    async def llm(models, messages, tools, emit, purpose=""):
        assert "nur DATEN" in messages[1]["content"] or "DATEN" in messages[1]["content"]
        return Rep()
    monkeypatch.setattr(TOOLS["web_search"], "fn", search)
    monkeypatch.setattr(TOOLS["web_fetch"], "fn", fetch)
    monkeypatch.setattr(agent, "ask_json", ask_json)
    monkeypatch.setattr(agent, "llm", llm)
    monkeypatch.setattr(agent, "roles", lambda lv: {"planner": [], "worker": []})
    return fetched


def test_recherche_schreibt_bericht_mit_quellen(web, tmp_path):
    r = asyncio.run(research.research("Lohnt sich eine Wärmepumpe?"))
    assert r["summary"].startswith("Sie sparen")
    assert all("a.example" in s for s in r["sources"])  # die nicht ladbare Quelle fliegt raus
    md = Path(r["md_path"]).read_text("utf-8")
    assert "## Quellen" in md and "https://a.example/" in md
    h = Path(r["html_path"]).read_text("utf-8")
    assert "<script>" not in h and "&lt;script&gt;" in h  # nichts Ausführbares im Bericht
    assert Path(r["html_path"]).parent == tmp_path / "berichte"


def test_recherche_liest_jede_quelle_nur_einmal(web):
    asyncio.run(research.research("Wärmepumpe"))
    assert len(web) == len(set(web))


def test_recherche_ist_als_werkzeug_da():
    t = TOOLS["deep_research"]
    assert t.group == "web_search" and "topic" in t.parameters["required"]


# ------------------------------------------------------------------ Such- und Lese-Dienste (Exa, Serper, Firecrawl, Perplexity, Jina)
@pytest.fixture
def netz(monkeypatch):
    import httpx
    from flexano import providers, tools as tl
    seen = []

    def handler(req: httpx.Request):
        seen.append((req.url.host, dict(req.headers)))
        h = req.url.host
        if h == "api.exa.ai":
            return httpx.Response(200, json={"results": [{"title": "Exa-Treffer", "url": "https://e.example", "highlights": ["Auszug"]}]})
        if h == "google.serper.dev":
            return httpx.Response(200, json={"organic": [{"title": "Google-Treffer", "link": "https://g.example", "snippet": "S"}]})
        if h == "api.firecrawl.dev" and req.url.path.endswith("/search"):
            return httpx.Response(200, json={"data": {"web": [{"title": "FC", "url": "https://f.example", "description": "D"}]}})
        if h == "api.firecrawl.dev":
            return httpx.Response(200, json={"data": {"markdown": "Inhalt von Firecrawl", "metadata": {"title": "FC-Seite"}}})
        if h == "api.perplexity.ai":
            return httpx.Response(200, json={"choices": [{"message": {"content": "Antwort mit Quellen"}}],
                                             "search_results": [{"title": "P", "url": "https://p.example", "snippet": "x"}]})
        if h == "r.jina.ai":
            return httpx.Response(200, text="Title: Seite\n\nSauberer Text von Jina " * 5)
        if h == "spa.example":
            return httpx.Response(200, text="<html><body><div id=app></div><script>…</script></body></html>", headers={"content-type": "text/html"})
        return httpx.Response(404)
    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    monkeypatch.setattr(providers, "http", lambda: client)
    for k in ("exa_api_key", "serper_api_key", "firecrawl_api_key", "perplexity_api_key"):
        settings.set_secret(k, "test-" + k)
    yield seen
    for k in ("exa_api_key", "serper_api_key", "firecrawl_api_key", "perplexity_api_key"):
        settings.set_secret(k, "")
    settings.set("tools.web_search_engine", "duckduckgo")
    settings.set("tools.web_reader", "direkt")


@pytest.mark.parametrize("engine,expect,header", [("exa", "Exa-Treffer", "x-api-key"), ("serper", "Google-Treffer", "x-api-key"),
                                                   ("firecrawl", "FC", "authorization"), ("perplexity", "Antwort mit Quellen", "authorization")])
def test_suchdienste(netz, engine, expect, header):
    settings.set("tools.web_search_engine", engine)
    res = asyncio.run(TOOLS["web_search"].fn({"query": "Test"}, None))
    assert expect in res
    assert any(header in {k.lower() for k in h} for _host, h in netz)


def test_lesen_ueber_firecrawl(netz):
    settings.set("tools.web_reader", "firecrawl")
    assert "Inhalt von Firecrawl" in asyncio.run(TOOLS["web_fetch"].fn({"url": "https://irgendwo.example"}, None))


def test_auto_nimmt_jina_bei_javascript_seiten(netz):
    settings.set("tools.web_reader", "auto")
    res = asyncio.run(TOOLS["web_fetch"].fn({"url": "https://spa.example/"}, None))
    assert "Sauberer Text von Jina" in res


def test_direkt_fragt_keinen_fremden_dienst(netz):
    settings.set("tools.web_reader", "direkt")
    asyncio.run(TOOLS["web_fetch"].fn({"url": "https://spa.example/"}, None))
    assert all(host == "spa.example" for host, _h in netz)  # Datenschutz: kein Jina ohne Zustimmung


# ------------------------------------------------------------------ Teilen mit Flexano
def client(addr=("127.0.0.1", 50000)):
    return TestClient(server.app, base_url="http://localhost:8765", client=addr)


def test_manifest_hat_teilen_ziel():
    m = client().get("/manifest.json").json()
    assert m["share_target"]["action"] == "/api/share" and m["share_target"]["method"] == "POST"


def test_teilen_link_und_foto(tmp_path):
    settings.set("tools.workdir", str(tmp_path))
    c = client()
    r = c.post("/api/share", data={"title": "Artikel", "text": "Schau mal https://x.example/a", "url": "https://x.example/a"},
               files={"files": ("bild.png", b"\x89PNG\r\n\x1a\nfake", "image/png")}, follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"].startswith("/?share=")
    sid = r.headers["location"].split("share=")[1].split("#")[0]
    s = c.get(f"/api/share/{sid}").json()
    assert "Artikel" in s["text"] and s["text"].count("https://x.example/a") >= 1
    assert s["files"][0]["name"] == "bild.png" and Path(s["files"][0]["path"]).exists()
    assert c.get(f"/api/share/{sid}").status_code == 404  # nur einmal abholbar


def test_teilen_von_aussen_nur_mit_anmeldung():
    settings.set("server.password", "geheim")
    try:
        r = client(addr=("192.168.1.50", 50000)).post("/api/share", data={"text": "x"}, follow_redirects=False)
        assert r.status_code in (401, 403)
    finally:
        settings.set("server.password", "")


def test_service_worker_ist_da():
    r = client().get("/sw.js")
    assert r.status_code == 200 and "javascript" in r.headers["content-type"]
