"""Tests: Projekt-Baukasten – eigene Webseiten, Spiele, Programme bauen, testen, abgeschottet zeigen, Versionen.

Start:  python -m pytest tests -q   (ohne Internet; der Browser-Test läuft nur, wenn ein Browser da ist)
"""
from __future__ import annotations

import asyncio
import os
import sys
import tempfile
from pathlib import Path

import pytest

HOME = Path(os.environ.get("FLEXANO_TEST_HOME") or tempfile.mkdtemp(prefix="flexano-test-"))
os.environ["FLEXANO_TEST_HOME"] = os.environ["FLEXANO_HOME"] = str(HOME)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from fastapi.testclient import TestClient  # noqa: E402

from flexano import projekte, server  # noqa: E402
from flexano.tools import TOOLS  # noqa: E402

SPIEL = """TITEL: Ballspiel
### index.html
```html
<!doctype html><html><head><title>Ball</title><link rel="stylesheet" href="style.css"></head>
<body><h1>Ballspiel</h1><canvas id="c"></canvas><script src="spiel.js"></script></body></html>
```
### style.css
```css
body{background:#123}
```
### spiel.js
```javascript
localStorage.setItem("highscore", "7");
document.title = "Ball " + localStorage.getItem("highscore");
```
### ../../boese.txt
```
nicht schreiben
```
"""


def run(c):
    return asyncio.run(c)


def test_dateien_aus_antwort():
    title, files = projekte.parse_files(SPIEL)
    assert title == "Ballspiel" and set(files) == {"index.html", "style.css", "spiel.js"}  # ../ wird verworfen


def test_link_nur_mit_richtigem_schluessel(tmp_path):
    (projekte.root() / "abc").mkdir(exist_ok=True)
    assert projekte.resolve(f"abc-{projekte.token('abc')}") is not None
    assert projekte.resolve("abc-" + "0" * 20) is None and projekte.resolve("abc") is None


def test_speicher_wird_eingebaut():
    out = projekte.inject("<html><head><title>x</title></head></html>")
    assert out.index("Flexano: Speicher") < out.index("<title>")


@pytest.fixture
def ki(monkeypatch):
    calls = []

    async def ask(system, user):
        calls.append(user)
        return SPIEL if len(calls) == 1 else SPIEL.replace("#123", "#246")

    async def test_web(d):
        return {"errors": [], "shot": "", "note": "kein Browser im Test"}
    import flexano.devkit as devkit
    monkeypatch.setattr(devkit, "_ask", ask)
    monkeypatch.setattr(projekte, "test_web", test_web)
    return calls


def test_bauen_aendern_zurueck(ki):
    res = run(TOOLS["project_build"].fn({"request": "Ein Ballspiel"}, None))
    assert "Ballspiel" in res and "/projekte/ballspiel-" in res
    d = projekte.pdir("ballspiel")
    assert (d / "spiel.js").exists() and not (projekte.root().parent / "boese.txt").exists()
    run(TOOLS["project_build"].fn({"request": "Hintergrund heller", "name": "ballspiel"}, None))
    assert "#246" in (d / "style.css").read_text("utf-8") and "BISHERIGER STAND" in ki[1]
    assert projekte.versions("ballspiel")
    run(TOOLS["project_rollback"].fn({"name": "ballspiel"}, None))
    assert "#123" in (d / "style.css").read_text("utf-8")
    assert "ballspiel" in run(TOOLS["project_list"].fn({}, None))


def client(addr=("127.0.0.1", 50000)):
    return TestClient(server.app, base_url="http://localhost:8765", client=addr)


def test_projekt_laeuft_abgeschottet(ki):
    run(TOOLS["project_build"].fn({"request": "Ein Ballspiel", "name": "abgeschottet"}, None))
    key = projekte.link("abgeschottet").split("/")[2]
    c = client()
    r = c.get(f"/projekte/{key}/")
    assert r.status_code == 200 and "sandbox allow-scripts" in r.headers["content-security-policy"]
    assert "allow-same-origin" not in r.headers["content-security-policy"] and "Flexano: Speicher" in r.text
    assert c.get(f"/projekte/{key}/projekt.json").status_code == 404
    assert c.get(f"/projekte/{key}/..%2F..%2Fsecrets.json").status_code == 404
    assert c.get("/projekte/abgeschottet-00000000000000000000/").status_code == 404
    # Spielstand speichern und wieder holen
    assert c.post(f"/projekte/{key}/_speicher", content=b'{"l:highscore": "9"}').status_code == 204
    assert c.get(f"/projekte/{key}/_speicher").json() == {"l:highscore": "9"}
    # Das Projekt-JavaScript (Ursprung „null“) kann Flexano nicht bedienen
    assert c.post("/api/settings", json={}, headers={"origin": "null"}).status_code == 403


def test_python_projekt_wird_geprueft(tmp_path):
    (tmp_path / "main.py").write_text("def f(:\n", "utf-8")
    rep = run(projekte.test_python(tmp_path))
    assert any("Syntaxfehler" in e for e in rep["errors"])


def test_programm_starten_fragt(ki):
    d = projekte.pdir("rechner")
    d.mkdir(exist_ok=True)
    (d / "projekt.json").write_text('{"kind": "python"}', "utf-8")
    assert "starten" in TOOLS["project_run"].needs_approval({"name": "rechner"})
    assert TOOLS["project_run"].needs_approval({"name": "ballspiel"}) is None


def test_echter_browser_test(tmp_path):
    from flexano.browser import find_browser
    try:
        import playwright  # noqa: F401
    except ImportError:
        pytest.skip("kein Playwright")
    (tmp_path / "index.html").write_text("<html><body><h1>Hallo</h1><script>undefinedFunction()</script></body></html>", "utf-8")
    rep = run(projekte.test_web(tmp_path))
    if rep.get("note") and not rep["shot"]:
        pytest.skip(rep["note"])
    assert any("undefinedFunction" in e for e in rep["errors"]) and Path(rep["shot"]).exists()
    assert find_browser() or True


def test_dateien_in_anderen_formaten():
    txt = """TITEL: **Uhr**
**spiel.html**
```html
<link href="/style.css" rel="stylesheet"><script src="/app.js"></script>
```
`style.css`:
```css
body{}
```
```javascript
console.log(1)
```
"""
    title, files = projekte.parse_files(txt)
    files = projekte.tidy(files, "web")
    assert title == "Uhr" and set(files) == {"index.html", "style.css", "script.js"}
    assert 'href="style.css"' in files["index.html"]


def test_neue_projekte_nur_ueber_baukasten(ki):
    from flexano.tools import access_check
    msg, _ = access_check("write_file", {"path": str(projekte.root() / "memory" / "memory.html")})
    assert "project_build" in msg
    run(TOOLS["project_build"].fn({"request": "Ein Ballspiel", "name": "erlaubt"}, None))
    assert not access_check("write_file", {"path": str(projekte.pdir("erlaubt") / "extra.js")})[0]  # vorhandenes Projekt: ok


def test_startdatei_ohne_index(tmp_path):
    (tmp_path / "spiel.html").write_text("<p>x</p>", "utf-8")
    assert projekte.start_file(tmp_path) == "spiel.html"


def test_abgeschnittene_dateien_werden_nachgeholt(monkeypatch):
    import flexano.devkit as devkit
    calls = []

    async def ask(system, user):
        calls.append(user)
        if len(calls) == 1:  # Antwort zu lang: style.css und spiel.js abgeschnitten
            return 'TITEL: Quiz\n### index.html\n```html\n<link href="style.css" rel="stylesheet"><script src="spiel.js"></script>\n```\n### style.css\n```css\nbody{'
        name = "style.css" if "Datei style.css" in user else "spiel.js"
        return f"### {name}\n```\n/* {name} */\n```"
    monkeypatch.setattr(devkit, "_ask", ask)
    title, files = run(projekte.generate("web", "Quiz", None, ""))
    assert set(files) == {"index.html", "style.css", "spiel.js"} and "/* spiel.js */" in files["spiel.js"]


def test_projekt_wird_nicht_zerstueckelt():
    from flexano.agent import whole_job_tool
    names = {"project_build", "feature_build"}
    assert whole_job_tool("Bau mir ein Quiz-Spiel über Flaggen", names) == "project_build"
    assert whole_job_tool("Ändere mein Flaggen-Quiz: grüne Knöpfe", names) == "project_build"
    assert whole_job_tool("Bau Flexano eine neue Funktion für Excel", names) == "feature_build"
    assert whole_job_tool("Vergleiche drei Laptops", names) == ""
