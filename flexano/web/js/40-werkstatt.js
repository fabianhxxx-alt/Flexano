// Flexano Dashboard – Teil: Werkstatt, Werkzeuge, Gedächtnis, Automatik, Kanäle, Doktor, Push
// Alle Teile werden in Reihenfolge (app.js, dann js/*.js nach Namen) zu EINEM Skript zusammengesetzt –
// gemeinsame Namen (S, $, t, api …) kommen aus app.js.

// ================================================================ WERKSTATT
let ED = null;   // {kind, name, files, active, error}
let EXTS = [];
async function loadPlugins() { await Promise.all([loadExtList(), loadToolList(), loadDevInfo()]); updateNav(); }
let DEV = null, DEVTOK = "";
async function loadDevInfo() {
  DEV = await api("GET", "/api/devkit/info");
  $("devEditor").innerHTML = `<option value="auto">${t("Automatisch (erster gefundener)")}</option>` + DEV.editors.map((e) => `<option value="${e.id}">${esc(e.label)}</option>`).join("") + `<option value="custom">${t("Eigener Befehl …")}</option>`;
  $("devEditor").value = DEV.editor; $("devCmd").value = DEV.editor_cmd; $("devCmdRow").classList.toggle("hide", DEV.editor !== "custom");
  $("tokState").innerHTML = DEVTOK ? `<b>${t("Neuer Schlüssel (nur jetzt sichtbar):")}</b><br><code style="word-break:break-all">${esc(DEVTOK)}</code>` : DEV.dev_token_set ? `<span class="badge ok">${t("Schlüssel ist gesetzt")}</span>` : `<span class="badge">${t("noch keiner")}</span>`;
  drawSnips(SNIP || "terminal");
}
async function saveEditor() { await api("POST", "/api/devkit/editor", { editor: $("devEditor").value, editor_cmd: $("devCmd").value }); toast(t("Editor gespeichert")); }
async function linkFolder() { const r = await api("POST", "/api/devkit/link", { path: $("linkPath").value, template: $("linkTpl").value }); toast(t("„{name}“ eingebunden – jetzt einschalten und loslegen", { name: r.name })); loadExtList(); }
async function makeToken() { if (DEV.dev_token_set && !await fxConfirm(t("Neuen Schlüssel erzeugen? Der alte gilt dann nicht mehr."))) return; DEVTOK = (await api("POST", "/api/devkit/token")).token; loadDevInfo(); toast(t("Schlüssel erzeugt – jetzt kopieren, er wird nur einmal angezeigt"), 8000); }
async function delToken() { if (!await fxConfirm(t("Schlüssel löschen?"), { danger: true, ok: t("Ja") })) return; DEVTOK = ""; await api("POST", "/api/devkit/token", { delete: true }); loadDevInfo(); }
let SNIP = null;
function drawSnips(which) {
  SNIP = which; if (!DEV) return;
  const py = `${DEV.root}/tools/flexano-dev.py`, url = `http://localhost:${DEV.port}`, tok = DEVTOK || (DEV.dev_token_set ? "DEIN-ENTWICKLER-SCHLÜSSEL" : "");
  const env = tok ? `,
        "env": { "FLEXANO_URL": "${url}", "FLEXANO_DEV_TOKEN": "${tok}" }` : `,
        "env": { "FLEXANO_URL": "${url}" }`;
  const json = (key, extra = "") => `{
  "${key}": {
    "flexano": {${extra}
        "command": "python3",
        "args": ["${py}", "mcp"]${env}
    }
  }
}`;
  const S = {
    terminal: ["⌨️ " + t("Terminal"), t("Auf diesem PC, in jedem Terminal (auch im Terminal von PyCharm, VS Code, Zed …):"), `cd ${DEV.root}
flexano dev liste
flexano dev holen systemmonitor ~/Projekte/systemmonitor
flexano dev beobachten ~/Projekte/systemmonitor     # speichern = automatisch hochladen + testen
flexano dev testen systemmonitor systemstatus '{}'
flexano dev bauen erweiterung "Wetter-Warnung aufs Handy" ~/Projekte/wetter
flexano dev logs`],
    remote: ["🌍 " + t("Anderer Rechner / Online-IDE"), t("Auf einem anderen Rechner im Heimnetz oder in einer Online-Entwicklungsumgebung (nur Python nötig). Dafür muss das Dashboard im Netzwerk erreichbar sein (Alle Einstellungen → Dashboard-Adresse 0.0.0.0 + Passwort) und ein Entwickler-Schlüssel gesetzt sein."), `curl -O http://${DEV.ip}:${DEV.port}/flexano-dev.py
python3 flexano-dev.py einrichten http://${DEV.ip}:${DEV.port} ${tok || "DEIN-ENTWICKLER-SCHLÜSSEL"}
python3 flexano-dev.py holen systemmonitor
python3 flexano-dev.py beobachten systemmonitor`],
    claude: ["🤖 Claude Code", t("Claude Code kann dann Flexano-Erweiterungen selbst bauen, hochladen, testen und Logs lesen:"), `claude mcp add flexano ${tok ? `-e FLEXANO_DEV_TOKEN=${tok} ` : ""}-e FLEXANO_URL=${url} -- python3 ${py} mcp`],
    cursor: ["Cursor", t("In die Datei ~/.cursor/mcp.json (oder .cursor/mcp.json im Projekt):"), json("mcpServers")],
    windsurf: ["Windsurf", t("In die Datei ~/.codeium/windsurf/mcp_config.json:"), json("mcpServers")],
    vscode: ["VS Code (Copilot/Cline)", t("VS Code: Datei .vscode/mcp.json im Projekt. Für Cline: dieselben Werte unter „MCP Servers → Configure“ (Schlüssel mcpServers)."), json("servers", `
        "type": "stdio",`)],
    zed: ["Zed", t("In Zeds settings.json (Format kann je nach Zed-Version leicht abweichen):"), `"context_servers": {
  "flexano": {
    "source": "custom",
    "command": "python3",
    "args": ["${py}", "mcp"]${tok ? `,
    "env": { "FLEXANO_URL": "${url}", "FLEXANO_DEV_TOKEN": "${tok}" }` : ""}
  }
}`],
    jetbrains: ["PyCharm / JetBrains", t("Ordner öffnen (oben Editor wählen) oder als eigenes Projekt einbinden. flexano_stub.py sorgt für Autovervollständigung, lokal_testen.py lässt sich direkt mit ▶ ausführen. Für den KI-Assistenten von JetBrains: Einstellungen → Tools → AI Assistant → MCP → Hinzufügen:"), json("mcpServers")],
    other: [t("Alle anderen"), t("Jedes Werkzeug, das MCP versteht (Continue, Goose, Open Interpreter, LM Studio …) – Standard-Eintrag:"), json("mcpServers")],
  };
  $("snipTabs").innerHTML = Object.entries(S).map(([k, v]) => `<button class="btn sm ${k === which ? "on" : ""}" onclick="drawSnips('${k}')">${v[0]}</button>`).join("");
  $("snipHelp").textContent = S[which][1]; $("snipCode").textContent = S[which][2];
}
async function buildExtNav() {
  try { EXTS = await api("GET", "/api/extensions"); } catch (e) { return; }
  const pages = EXTS.filter((x) => x.enabled && x.loaded && x.has_page);
  $("extGrp").classList.toggle("hide", !pages.length);
  $("extNav").innerHTML = pages.map((x) => `<button class="nb" title="${esc(x.title)}" onclick="openExtPage('${x.name}')"><span class="nic">${esc(x.icon)}</span><span class="lbl">${esc(x.title)}</span></button>`).join("");
}
function openExtPage(n) { show("ext"); $("extFrame").src = `/ext/${n}/page?t=${Date.now()}`; document.querySelectorAll("#extNav .nb").forEach((b) => b.classList.toggle("on", b.textContent.includes((EXTS.find((x) => x.name === n) || {}).title))); }
async function extRollback(n) {
  if (!await fxConfirm(t("„{name}“ auf die vorige Version zurücksetzen?", { name: n }))) return;
  const r = await api("POST", `/api/extensions/${encodeURIComponent(n)}/zurueck`); toast(r.text, 6000); loadExtList();
}
function featureWish() {
  const w = $("featureWish").value.trim(); if (!w) return $("featureWish").focus();
  show("chat"); $("input").value = t("Bau Flexano eine neue Funktion:") + " " + w; send(); $("featureWish").value = "";
}
async function loadExtList() {
  EXTS = await api("GET", "/api/extensions");
  $("extList").innerHTML = EXTS.map((x) => `<div class="card ${x.pending ? "hl" : ""}">
    <div class="row between"><b>${esc(x.icon)} ${esc(x.title)}</b><label class="row small"><span class="switch"><input type="checkbox" ${x.enabled ? "checked" : ""} onchange="extToggle('${x.name}',this.checked)"><i></i></span></label></div>
    <p class="muted small" style="margin:6px 0">${esc(x.description)}</p>${x.linked ? `<p class="small" style="margin:0 0 6px">🔗 <code>${esc(x.linked)}</code></p>` : ""}
    <div class="row" style="gap:4px">${x.pending ? `<span class="badge warn">${t("neu – erst ansehen, dann einschalten")}</span>` : ""}${x.enabled && x.loaded && !x.error ? `<span class="badge ok">${t("läuft")}</span>` : ""}${x.provides.map((p) => `<span class="badge">${esc(p)}</span>`).join("")}</div>
    ${x.error ? `<details style="margin-top:6px"><summary class="small" style="color:var(--bad);cursor:pointer">⚠️ ${esc(x.error)}</summary><pre class="mono" style="white-space:pre-wrap;font-size:11px">${esc(x.trace)}</pre></details>` : ""}
    <div class="row" style="margin-top:10px;gap:4px">
      <button class="btn sm" onclick="editExt('${x.name}')">✏️ Code</button>
      ${Object.keys(x.settings_schema).length ? `<button class="btn sm" onclick="extSettings('${x.name}')">⚙️ ${t("Einstellungen")}</button>` : ""}
      ${x.has_page && x.enabled && x.loaded ? `<button class="btn sm" onclick="openExtPage('${x.name}')">📄 ${t("Seite")}</button>` : ""}
      <button class="btn sm" title="${t("Im Editor öffnen")}" onclick="api('POST','/api/extensions/${x.name}/open').then(r=>toast(r.msg))">📂 ${t("Editor")}</button>
      <a class="btn sm" title="${t("Als ZIP herunterladen")}" href="/api/extensions/${x.name}/export" style="text-decoration:none;color:inherit">📦 ZIP</a>
      ${x.versions ? `<button class="btn sm" title="${t("{n} ältere Versionen gesichert", { n: x.versions })}" onclick="extRollback('${x.name}')">↩️ ${t("Vorige Version")}</button>` : ""}
      <button class="btn sm bad" title="${t("Löschen")}" onclick="delExt('${x.name}')">✕</button></div>
    <div id="es_${x.name}" class="hide" style="margin-top:10px"></div></div>`).join("") || `<div class="card muted">${t("Noch keine Erweiterungen.")}</div>`;
}
async function extToggle(n, on) {
  const r = await api("POST", `/api/extensions/${n}/enable`, { on });
  toast(r.error ? `⚠️ ${r.error}` : on ? "🧩 " + t("Eingeschaltet") : t("Ausgeschaltet"), r.error ? 9000 : 3000);
  loadExtList(); buildExtNav();
}
async function delExt(n) { if (await fxConfirm(t("Erweiterung „{name}“ löschen?", { name: n }), { danger: true, ok: t("Ja") })) { await api("DELETE", "/api/extensions/" + n); loadExtList(); buildExtNav(); } }
function extSettings(n) {
  const x = EXTS.find((e) => e.name === n); const box = $("es_" + n);
  if (!box.classList.contains("hide")) { box.classList.add("hide"); return; }
  box.classList.remove("hide");
  box.innerHTML = Object.entries(x.settings_schema).map(([k, s]) => {
    const v = x.settings[k] ?? s.default ?? "";
    const id = `est_${n}_${k}`;
    const inp = s.type === "bool" ? `<span class="switch"><input type="checkbox" id="${id}" ${v ? "checked" : ""}><i></i></span>`
      : s.type === "textarea" ? `<textarea id="${id}" rows="3">${esc(String(v).replace(/\\n/g, "\n"))}</textarea>`
      : `<input type="${s.type === "number" ? "number" : "text"}" id="${id}" value="${esc(v)}">`;
    return `<label class="f"><span>${esc(s.label || k)}</span>${inp}${s.help ? `<small>${esc(s.help)}</small>` : ""}</label>`;
  }).join("") + `<button class="btn sm pri" onclick="saveExtSettings('${n}')">${t("Speichern")}</button>`;
}
async function saveExtSettings(n) {
  const x = EXTS.find((e) => e.name === n); const data = {};
  for (const [k, s] of Object.entries(x.settings_schema)) { const el = $(`est_${n}_${k}`); data[k] = s.type === "bool" ? el.checked : s.type === "number" ? +el.value : el.value; }
  await api("POST", `/api/extensions/${n}/settings`, { data }); toast(t("Gespeichert")); loadExtList();
}
async function newExt() {
  const r = await api("POST", "/api/extensions/new", { name: $("tplName").value || "meine-erweiterung", template: $("tplSel").value });
  toast(t("Erweiterung angelegt")); await loadExtList(); editExt(r.name);
}
async function importZip(f) { if (!f) return; const fd = new FormData(); fd.append("file", f); const r = await api("POST", "/api/extensions/import", fd); toast(t("„{name}“ importiert – ansehen und einschalten", { name: r.name })); loadExtList(); }
async function devOpen(what) { const r = await api("POST", "/api/devkit/open", { what }); toast(r.msg, 6000); }

async function loadToolList() {
  const ps = await api("GET", "/api/plugins");
  $("pluginList").innerHTML = ps.map((p) => `<div class="card ${p.approved ? "" : "hl"}"><div class="row between"><b>🔧 plugin_${esc(p.name)}</b><span>${p.error ? `<span class="badge bad">${esc(p.error)}</span>` : p.approved ? `<span class="badge ok">${t("aktiv")}</span>` : `<span class="badge warn">${t("von Flexano gebaut – wartet auf Freigabe")}</span>`}</span></div>
    <p class="muted small" style="margin:6px 0">${esc(p.description || "")}</p>
    <div class="row" style="gap:4px"><button class="btn sm" onclick="editTool('${esc(p.file)}')">✏️ ${t("Code ansehen / bearbeiten")}</button>
      ${p.approved ? "" : `<button class="btn sm pri" onclick="approvePlugin('${esc(p.file)}',true)">✓ ${t("Freigeben")}</button><button class="btn sm bad" onclick="approvePlugin('${esc(p.file)}',false)">✕ ${t("Ablehnen")}</button>`}
      <button class="btn sm bad" onclick="delPlugin('${esc(p.file)}')">${t("Löschen")}</button></div></div>`).join("") || `<div class="card muted small">${t("Noch keine.")}</div>`;
}
async function approvePlugin(f, ok) { await api("POST", "/api/plugins/approve", { file: f, ok }); toast(ok ? t("Freigegeben") : t("Abgelehnt")); loadToolList(); updateNav(); }
async function delPlugin(f) { if (await fxConfirm(t("Werkzeug löschen?"), { danger: true, ok: t("Ja") })) { await api("DELETE", "/api/plugins/" + encodeURIComponent(f)); loadToolList(); } }

// ---- Editor
const TOOL_TPL = `"""Mein Werkzeug"""
NAME = "mein_werkzeug"
DESCRIPTION = "Was das Werkzeug macht – so, dass die KI weiß, wann sie es benutzen soll"
PARAMETERS = {"text": {"type": "string", "description": "Eingabe"}}
REQUIRED = ["text"]


def run(args):
    text = args.get("text", "")
    return f"Du hast geschrieben: {text}"
`;
function openEditor(kind, name, files, hint = "") {
  ED = { kind, name, files: { ...files }, active: Object.keys(files)[0], error: "" };
  $("editor").classList.remove("hide");
  $("edTitle").textContent = { tool: "🔧 " + t("Werkzeug"), extension: "🧩 " + t("Erweiterung"), skill: "📚 " + t("Skill") }[kind] + (name ? `: ${name}` : "");
  $("edHint").textContent = hint;
  $("edTestRow").classList.toggle("hide", kind !== "tool");
  $("edOpenBtn").classList.toggle("hide", kind !== "extension" || !name);
  $("edOut").classList.add("hide"); $("edFixBtn").classList.add("hide");
  drawTabs(); $("editor").scrollIntoView({ behavior: "smooth" });
}
function drawTabs() {
  const add = ED.kind === "extension" && !ED.files["page.html"] ? `<button class="btn sm" onclick="ED.files['page.html']='<!doctype html><html><body>Meine Seite</body></html>';switchTab('page.html')">＋ page.html</button>` : "";
  $("edTabs").innerHTML = Object.keys(ED.files).map((f) => `<button class="btn sm ${f === ED.active ? "on" : ""}" onclick="switchTab('${f}')">${esc(f)}</button>`).join("") + add;
  $("edCode").value = ED.files[ED.active] || "";
}
function switchTab(f) { ED.files[ED.active] = $("edCode").value; ED.active = f; drawTabs(); }
function closeEditor() { $("editor").classList.add("hide"); ED = null; }
$("edCode").addEventListener("keydown", (e) => { if (e.key === "Tab") { e.preventDefault(); const t = e.target, s = t.selectionStart; t.setRangeText("    ", s, t.selectionEnd, "end"); } });
function edOutput(text, bad) { const o = $("edOut"); o.classList.remove("hide"); o.textContent = text; o.style.color = bad ? "var(--bad)" : ""; ED.error = bad ? text : ""; $("edFixBtn").classList.toggle("hide", !bad); }

async function edSave() {
  ED.files[ED.active] = $("edCode").value;
  try {
    if (ED.kind === "tool") { const r = await api("POST", "/api/devkit/tool/save", { code: ED.files[ED.active] }); ED.name = r.name; toast("🔧 " + t("plugin_{name} gespeichert und aktiv", { name: r.name })); loadToolList(); edOutput(t("Gespeichert ✓ – Flexano kann das Werkzeug jetzt benutzen (plugin_{name}).", { name: r.name }), false); }
    else if (ED.kind === "skill") { const txt = ED.files["SKILL.md"]; const n = (txt.match(/name:\s*(\S+)/) || [])[1] || "skill"; await api("POST", "/api/skills", { name: n, text: txt }); toast("📚 " + t("Skill gespeichert")); edOutput(t("Gespeichert ✓ – Skill ist aktiv."), false); }
    else {
      if (!ED.name) { try { ED.name = JSON.parse(ED.files["extension.json"] || "{}").name; } catch (e) {} ED.name = ED.name || await fxPrompt(t("Name der Erweiterung:"), "meine-erweiterung"); }
      const r = await api("POST", `/api/extensions/${ED.name}/files`, { files: ED.files }); ED.name = r.name;
      $("edOpenBtn").classList.remove("hide"); $("edTitle").textContent = "🧩 " + t("Erweiterung:") + " " + r.name;
      edOutput(r.error ? `${t("Gespeichert, aber Fehler beim Laden:")}\n${r.error}\n\n${r.trace || ""}` : t("Gespeichert ✓") + (EXTS.find((x) => x.name === r.name)?.enabled ? " " + t("und neu geladen.") : " – " + t("zum Benutzen in der Liste einschalten.")), !!r.error);
      loadExtList(); buildExtNav();
    }
  } catch (e) { edOutput(t("Nicht gespeichert:") + " " + e.message, true); }
}
async function edTest() {
  await edSave(); if (ED.error) return;
  if (ED.kind === "tool") {
    let args = {}; try { args = JSON.parse($("edArgs").value || "{}"); } catch (e) { return edOutput(t("Test-Argumente sind kein gültiges JSON"), true); }
    edOutput(t("Teste …"), false);
    const r = await api("POST", "/api/plugins/test", { name: ED.name, args });
    const bad = /Traceback|Error|Fehler/.test(r.result); edOutput(r.result, bad);
  } else if (ED.kind === "extension") {
    const x = EXTS.find((e) => e.name === ED.name);
    if (!x?.enabled) await api("POST", `/api/extensions/${ED.name}/enable`, { on: true });
    const r = await api("POST", `/api/extensions/${ED.name}/reload`);
    edOutput(r.error ? `${r.error}\n\n${r.trace || ""}` : `${t("Läuft ✓")}  ${t("Bietet:")} ${(r.provides || []).join(", ") || t("nichts (noch leer)")}`, !!r.error);
    loadExtList(); buildExtNav();
  }
}
async function aiGenerate(kind, description, current, error, btn) {
  const old = btn ? btn.textContent : ""; if (btn) { btn.disabled = true; btn.textContent = "🤖 " + t("Die KI arbeitet …"); }
  try { return await api("POST", "/api/devkit/generate", { kind, description, current, error }); }
  finally { if (btn) { btn.disabled = false; btn.textContent = old; } }
}
function nameFromFiles(kind, files) {
  try { if (kind === "extension") return JSON.parse(files["extension.json"] || "{}").name || ""; } catch (e) {}
  return "";
}
async function generate() {
  const kind = $("genKind").value, desc = $("genDesc").value.trim(); if (!desc) return toast(t("Erst beschreiben, was gebaut werden soll"));
  const r = await aiGenerate(kind, desc, null, "", $("genBtn"));
  const files = kind === "tool" ? { "plugin.py": r.files["plugin.py"] } : r.files;
  openEditor(kind, nameFromFiles(kind, files), files, r.warning ? "⚠️ " + r.warning : t("Von der KI gebaut – ansehen, testen, speichern"));
}
function genIdea(el, kind) { $("genKind").value = kind; $("genDesc").value = el.textContent; }
async function edChangeAI() {
  const c = $("edChange").value.trim(); if (!c) return toast(t("Schreib, was geändert werden soll"));
  ED.files[ED.active] = $("edCode").value;
  const r = await aiGenerate(ED.kind, c, ED.files, "", event?.target);
  ED.files = ED.kind === "tool" ? { "plugin.py": r.files["plugin.py"] } : { ...ED.files, ...r.files }; ED.active = Object.keys(ED.files)[0];
  drawTabs(); $("edChange").value = ""; edOutput(r.warning ? "⚠️ " + r.warning : t("Geändert – jetzt testen oder speichern."), !!r.warning);
}
async function edFixAI() {
  ED.files[ED.active] = $("edCode").value;
  const r = await aiGenerate(ED.kind, "Repariere den Fehler, ohne die Funktion zu verändern.", ED.files, ED.error, $("edFixBtn"));
  ED.files = ED.kind === "tool" ? { "plugin.py": r.files["plugin.py"] } : { ...ED.files, ...r.files }; ED.active = Object.keys(ED.files)[0];
  drawTabs(); edOutput(t("Repariert – zum Prüfen „Testen“ klicken."), false);
}
async function edOpen() { const r = await api("POST", `/api/extensions/${ED.name}/open`); toast(r.msg + " – " + t("Speichern dort lädt automatisch neu"), 7000); }
function newTool() { openEditor("tool", "", { "plugin.py": TOOL_TPL }, t("Vorlage – anpassen, testen, speichern")); }
async function editTool(file) { const ps = await api("GET", "/api/plugins"); const p = ps.find((x) => x.file === file); openEditor("tool", p.name, { "plugin.py": p.code }, p.approved ? "" : t("Von Flexano gebaut – prüfen, dann speichern = freigeben")); }
async function editExt(n) { const files = await api("GET", `/api/extensions/${n}/files`); delete files["README.md"]; openEditor("extension", n, files, t("Speichern lädt die Erweiterung neu")); }

// ---- Skill-Galerie
let GAL = [];
function openGallery() { $("gallery").classList.remove("hide"); loadGallery(); }
async function loadGallery() {
  if (!$("galSrc").value) { try { $("galSrc").value = localStorage.getItem("flexano-galsrc") || "~/.hermes/skills"; } catch (e) { $("galSrc").value = "~/.hermes/skills"; } }
  try { localStorage.setItem("flexano-galsrc", $("galSrc").value); } catch (e) {}
  $("galList").innerHTML = `<div>${t("Lade …")}</div>`; try { GAL = await api("GET", "/api/skillgallery?path=" + encodeURIComponent($("galSrc").value)); } catch (e) { GAL = []; } drawGallery(); }
function drawGallery() {
  const f = ($("galFilter").value || "").toLowerCase();
  const list = GAL.filter((g) => !f || (g.name + g.description + g.category).toLowerCase().includes(f));
  $("galCount").textContent = t("{a} von {b}", { a: list.length, b: GAL.length });
  $("galList").innerHTML = list.slice(0, 400).map((g) => `<div style="align-items:flex-start"><label class="row" style="gap:8px;align-items:flex-start;flex:1;flex-wrap:nowrap"><input type="checkbox" class="gsel" value="${esc(g.path)}" ${g.installed ? "disabled" : ""}>
    <span><b style="font-family:var(--font)">${esc(g.name)}</b> ${g.category ? `<span class="badge">${esc(g.category)}</span>` : ""}<br><span class="muted" style="font-family:var(--font)">${esc(g.description)}</span></span></label>${g.installed ? `<span class="badge ok">${t("schon da")}</span>` : ""}</div>`).join("") || `<div>${t("Keine Skills gefunden.")}</div>`;
}
async function importGallery() {
  const paths = [...document.querySelectorAll(".gsel:checked")].map((x) => x.value); if (!paths.length) return toast(t("Erst Skills anhaken"));
  const r = await api("POST", "/api/skillgallery/import", { paths }); toast("📚 " + t("{n} Skill(s) übernommen und eingeschaltet", { n: r.count })); loadSkills(); loadGallery();
}

// ================================================================ WERKZEUGE & MCP
async function renderTools() {
  await refresh(); const en = new Set(get("tools.enabled"));
  const groups = {}; S.tools.forEach((t) => (groups[t.group] = groups[t.group] || []).push(t));
  $("toolSafety").innerHTML = fields("tools.") + fields("security.") + `<label class="f"><span>${t("Ohne Nachfrage erlaubte Befehle")}</span><input type="text" value="${esc(get("tools.auto_allow").join(" "))}" onchange="setSetting('tools.auto_allow',this.value.split(/\\s+/).filter(Boolean))"><small>${t("Leerzeichen-getrennt. „Immer erlauben“ im Chat ergänzt diese Liste.")}</small></label>
    <label class="f"><span>${t("Werkzeuge ohne Nachfrage")}</span><input type="text" value="${esc((get("tools.always_tools") || []).join(" "))}" onchange="setSetting('tools.always_tools',this.value.split(/\\s+/).filter(Boolean))"><small>${t("Z. B. python, write_file.")}</small></label>
    <label class="f"><span>${t("Immer verbotene Befehlsteile")}</span><input type="text" value="${esc(get("tools.blocked").join(" | "))}" onchange="setSetting('tools.blocked',this.value.split('|').map(s=>s.trim()).filter(Boolean))"><small>${t("Mit | getrennt.")}</small></label>`;
  $("toolList").innerHTML = Object.entries(groups).map(([g, ts]) => `<div class="card"><label class="row between"><b>${esc(g)}</b><span class="switch"><input type="checkbox" ${en.has(g) ? "checked" : ""} onchange="toggleTool('${g}',this.checked)"><i></i></span></label>
    ${ts.map((t) => `<div class="small muted" style="margin-top:6px"><code>${esc(t.name)}</code> ${esc(t.description.slice(0, 150))}</div>`).join("")}</div>`).join("")
    + `<div class="card"><label class="row between"><b>plugin</b><span class="switch"><input type="checkbox" ${en.has("plugin") ? "checked" : ""} onchange="toggleTool('plugin',this.checked)"><i></i></span></label><div class="small muted" style="margin-top:6px">${t("Deine freigegebenen eigenen Werkzeuge (siehe „Eigene Werkzeuge“).")}</div></div>`;
  const ss = S.secrets;
  const SEARCH_LINKS = { brave_api_key: "https://brave.com/search/api/", tavily_api_key: "https://app.tavily.com", exa_api_key: "https://dashboard.exa.ai/api-keys",
    serper_api_key: "https://serper.dev/api-keys", firecrawl_api_key: "https://www.firecrawl.dev/app/api-keys", jina_api_key: "https://jina.ai/api-dashboard/",
    perplexity_api_key: "https://www.perplexity.ai/settings/api", searxng_url: "https://docs.searxng.org" };
  $("searchCard").innerHTML = `<p class="muted small" style="margin-top:0">${t("Ohne Key: DuckDuckGo, Bing, Mojeek (automatisch). Mit Key oft besser – trag einen ein und wähl den Dienst oben aus. Webseiten mit viel JavaScript liest Flexano auf Wunsch über Jina oder Firecrawl.")}</p>
    <div class="grid">${field("tools.web_search_engine")}${field("tools.web_reader")}</div>
    ${Object.keys(SEARCH_LINKS).filter((k) => ss[k]).map((k) => `<div class="row" style="margin-bottom:8px"><span style="width:250px">${esc(ss[k].label)} <a class="small" href="${SEARCH_LINKS[k]}" target="_blank" rel="noopener">${t("Key holen")}</a></span><input type="password" id="s_${k}" placeholder="${ss[k].set ? t("gespeichert") : ""}" style="flex:1"><button class="btn sm" onclick="setSecret('${k}',$('s_${k}').value).then(renderTools)">${t("Speichern")}</button></div>`).join("")}`;
  $("mcpJson").value = JSON.stringify(get("mcp.servers"), null, 2);
  $("mcpStatus").textContent = S.mcp.map((m) => `${m.name}: ${m.error ? t("Fehler –") + " " + m.error : t("{n} Werkzeuge", { n: m.tools.length })}`).join(" · ") || t("keine MCP-Server aktiv");
}
async function toggleTool(g, on) { const s = new Set(get("tools.enabled")); on ? s.add(g) : s.delete(g); await setSetting("tools.enabled", [...s]); }
async function saveMcp() {
  let v; try { v = JSON.parse($("mcpJson").value || "[]"); } catch (e) { return toast(t("Kein gültiges JSON:") + " " + e.message); }
  await setSetting("mcp.servers", v); const st = await api("POST", "/api/mcp/restart");
  $("mcpStatus").textContent = st.map((m) => `${m.name}: ${m.error ? t("Fehler –") + " " + m.error : t("{n} Werkzeuge", { n: m.tools.length })}`).join(" · ") || t("keine");
}

// ================================================================ GEDÄCHTNIS & WISSEN
const MEM_LV = [[t("Nichts merken"), t("Merkt sich nichts dauerhaft. Im Gespräch: die letzten 10 Nachrichten.")],
  [t("Wenig"), t("Nur wenn du „merk dir …“ sagst. Im Gespräch: die letzten 20 Nachrichten.")],
  [t("Normal"), t("Merkt sich wichtige Dinge über dich (Namen, Vorlieben, Projekte). Lange Gespräche werden zusammengefasst.")],
  [t("Viel"), t("Dazu Pläne, Entscheidungen und Ergebnisse – und passende Stellen aus früheren Gesprächen fließen mit ein.")],
  [t("Alles"), t("Merkt sich alles Erwähnenswerte, bezieht am meisten aus früheren Gesprächen ein. Braucht etwas mehr Tokens.")]];
function drawMemRegler() {
  const lv = +(get("memory.level") ?? 3);
  $("memRegler").innerHTML = `<div class="row between" style="flex-wrap:wrap;gap:8px"><b>${ic("brain", "ic sm")} ${t("Wie viel soll sich Flexano merken?")}</b><span class="badge free">${lv} · ${MEM_LV[lv][0]}</span></div>
    <input type="range" min="0" max="4" step="1" value="${lv}" style="width:100%;margin:14px 0 4px" oninput="this.nextElementSibling.querySelectorAll('span').forEach((x,i)=>x.style.fontWeight=i==this.value?800:400)" onchange="setSetting('memory.level',+this.value).then(drawMemRegler)">
    <div class="row between small muted">${MEM_LV.map(([l], i) => `<span style="font-weight:${i === lv ? 800 : 400}">${i} ${l}</span>`).join("")}</div>
    <p class="small" style="margin:10px 0 0">${MEM_LV[lv][1]}</p>
    <p class="small muted" style="margin:6px 0 0">${t("Tipp: Sag einfach „Merk dir, dass …“ oder „Vergiss …“. Im Chat: <code>/gedaechtnis</code> zeigt, was Flexano über dich weiß.")}</p>`;
}
async function loadMemory() {
  await refresh(); learnCard(); drawMemRegler(); const m = await api("GET", "/api/memory"); $("memUser").value = m.user; $("memMemory").value = m.memory; $("memLessons").value = m.lessons; }
async function saveMem(tg) { await api("POST", "/api/memory", { target: tg, text: $({ user: "memUser", memory: "memMemory", lessons: "memLessons" }[tg]).value }); toast(t("Gespeichert")); }
async function loadKnowledge() {
  const docs = await api("GET", "/api/knowledge");
  $("kTable").innerHTML = `<tr><th>${t("Dokument")}</th><th>${t("Größe")}</th><th>${t("Hinzugefügt")}</th><th></th></tr>` + docs.map((d) => `<tr><td>📄 ${esc(d.name)}</td><td class="muted">${t("{n}k Zeichen", { n: Math.round(d.chars / 1000) })}</td><td class="muted">${fmtTime(d.added)}</td><td><button class="btn sm bad" onclick="kDel('${d.id}')">✕</button></td></tr>`).join("")
    + (docs.length ? "" : `<tr><td colspan="4" class="muted">${t("Noch leer.")}</td></tr>`);
  const z = $("kDrop");
  z.ondragover = (e) => e.preventDefault(); z.ondrop = (e) => { e.preventDefault(); kUpload(e.dataTransfer.files); };
}
async function kUpload(files) {
  for (const f of files) { const fd = new FormData(); fd.append("file", f); toast(t("Lade {name} …", { name: f.name })); const r = await api("POST", "/api/upload?knowledge=1", fd); toast(r.msg || t("Hochgeladen"), 6000); }
  loadKnowledge();
}
async function kDel(id) { if (await fxConfirm(t("Aus der Wissensbasis entfernen?"), { danger: true, ok: t("Ja") })) { await api("DELETE", "/api/knowledge/" + id); loadKnowledge(); } }
async function kSearch() { const r = await api("GET", "/api/knowledge/search?q=" + encodeURIComponent($("kQuery").value)); $("kResults").innerHTML = r.map((h) => `<div class="card"><b>📄 ${esc(h.name)}</b><p class="small" style="white-space:pre-wrap">${esc(h.content.slice(0, 600))}</p></div>`).join("") || `<p class="muted">${t("Nichts gefunden.")}</p>`; }

// ================================================================ AUTOMATIK
async function loadAuto() {
  await refresh();
  loadHelper().catch(() => {});
  const jobs = await api("GET", "/api/jobs");
  $("jobTable").innerHTML = `<tr><th>${t("Name")}</th><th>${t("Zeitplan")}</th><th>${t("Nächster Lauf")}</th><th>${t("Letztes Ergebnis")}</th><th></th></tr>` + jobs.map((j) => `<tr>
    <td><b>${esc(j.name)}</b><div class="small muted">${esc(j.prompt.slice(0, 120))}</div></td><td><code>${esc(j.schedule)}</code><div class="small muted">→ ${esc(j.deliver)}</div>${j.only_changes ? `<div class="small muted">🔔 ${t("nur bei Änderungen")}</div>` : ""}</td>
    <td>${j.enabled ? fmtTime(j.next_run) : `<span class="badge">${t("aus")}</span>`}</td><td class="small muted">${esc((j.last_result || "").slice(0, 160))}</td>
    <td style="white-space:nowrap"><button class="btn sm" onclick="runJob('${j.id}')">▶ ${t("Jetzt")}</button> <button class="btn sm bad" onclick="delJob('${j.id}')">✕</button></td></tr>`).join("") + (jobs.length ? "" : `<tr><td colspan="5" class="muted">${t("Noch nichts geplant.")}</td></tr>`);
  const trig = await api("GET", "/api/triggers");
  const port = get("server.port");
  $("trigTable").innerHTML = `<tr><th>${t("Name")}</th><th>${t("Art")}</th><th>${t("Zuletzt ausgelöst")}</th><th>${t("Ergebnis")}</th><th></th></tr>` + trig.map((tr) => `<tr>
    <td><b>${esc(tr.name)}</b><div class="small muted">${esc(tr.prompt.slice(0, 100))}</div></td>
    <td class="small">${{ folder: "📁 " + esc(tr.config.path) + " " + esc(tr.config.pattern || ""), web: "🌐 " + esc(tr.config.url) + (tr.config.contains ? ` (${t("wartet auf „{text}“", { text: esc(tr.config.contains) })})` : ""), webhook: `🔗 <code>POST http://localhost:${port}/api/hook/${tr.id}?secret=…</code>` }[tr.type]}</td>
    <td class="small">${fmtTime(tr.last_fired)}</td><td class="small muted">${esc((tr.last_result || "").slice(0, 140))}</td>
    <td><button class="btn sm bad" onclick="delTrigger('${tr.id}')">✕</button></td></tr>`).join("") + (trig.length ? "" : `<tr><td colspan="5" class="muted">${t("Noch keine Auslöser.")}</td></tr>`);
  $("whSecret").placeholder = S.secrets.webhook_secret?.set ? t("gespeichert") : t("noch keins");
  $("nightForm").innerHTML = fields("nightshift.") + `<p class="small muted">${t("Zuletzt:")} ${esc(get("nightshift.last_run") || t("noch nie"))}</p>`;
  loadSleepDiary();
}
function jobPreset() { $("jName").value = t("Morgen-Briefing"); $("jSched").value = "0 7 * * *"; $("jPrompt").value = t("Erstelle mein Morgen-Briefing: Wetter heute für meinen Ort, meine offenen Aufgaben von der Aufgabenliste, und die 3 wichtigsten Nachrichten des Tages (Deutschland/Technik). Kurz und freundlich."); }
async function saveJob() { await api("POST", "/api/jobs", { name: $("jName").value || t("Aufgabe"), schedule: $("jSched").value, prompt: $("jPrompt").value, deliver: $("jDeliver").value, agent: $("jAgent").value, only_changes: $("jOnly")?.checked || false }); toast(t("Aufgabe angelegt")); loadAuto(); }
async function runJob(id) { await api("POST", `/api/jobs/${id}/run`); toast(t("Läuft im Hintergrund – Ergebnis kommt als Meldung")); setTimeout(loadAuto, 4000); }
async function delJob(id) { if (await fxConfirm(t("Löschen?"), { danger: true, ok: t("Ja") })) { await api("DELETE", "/api/jobs/" + id); loadAuto(); } }
function tFields() { const t = $("tType").value; document.querySelectorAll(".tf").forEach((e) => e.classList.toggle("hide", !e.classList.contains("tf-" + t))); }
async function saveTrigger() {
  const type = $("tType").value; const cfg = {};
  if (type === "folder") { cfg.path = $("tPath").value; if ($("tPattern").value) cfg.pattern = $("tPattern").value; }
  if (type === "web") { cfg.url = $("tUrl").value; if ($("tContains").value) cfg.contains = $("tContains").value; cfg.interval = Math.max(1, +$("tInterval").value || 30) * 60; }
  await api("POST", "/api/triggers", { type, name: $("tName").value || t("Auslöser"), prompt: $("tPrompt").value, deliver: $("tDeliver").value, config: cfg });
  toast(t("Auslöser angelegt")); loadAuto();
}
async function delTrigger(id) { if (await fxConfirm(t("Löschen?"), { danger: true, ok: t("Ja") })) { await api("DELETE", "/api/triggers/" + id); loadAuto(); } }
async function saveWh() { await setSecret("webhook_secret", $("whSecret").value); $("whSecret").value = ""; loadAuto(); }
function genWh() { const a = new Uint8Array(18); crypto.getRandomValues(a); $("whSecret").type = "text"; $("whSecret").value = [...a].map((x) => x.toString(36)).join("").slice(0, 24); toast(t("Erzeugt – jetzt Speichern klicken und das Wort notieren")); }

// ================================================================ AUFGABENLISTE
async function loadTodos() {
  const ts = await api("GET", "/api/todos");
  const cols = [["offen", "📝 " + t("Offen")], ["in_arbeit", "⚙️ " + t("In Arbeit")], ["erledigt", "✅ " + t("Erledigt")]];
  $("kanban").innerHTML = cols.map(([st, cl]) => `<div class="col"><h3>${cl} (${ts.filter((x) => x.status === st).length})</h3>${ts.filter((x) => x.status === st).map((x) => `<div class="todo">
    <div ${st === "erledigt" ? 'style="text-decoration:line-through;opacity:.6"' : ""}>${esc(x.text)}</div>${x.due ? `<div class="small muted">📅 ${esc(x.due)}</div>` : ""}${x.note ? `<div class="small muted">${esc(x.note)}</div>` : ""}
    <div class="row">${cols.filter(([s]) => s !== st).map(([s, l]) => `<button class="btn sm" onclick="todoStatus(${x.id},'${s}').then(loadTodos)">${l.split(" ")[0]}</button>`).join("")}<button class="btn sm bad" onclick="todoDel(${x.id})">✕</button></div></div>`).join("")}</div>`).join("");
}
async function addTodo() { if (!$("todoText").value.trim()) return; await api("POST", "/api/todos", { text: $("todoText").value, due: $("todoDue").value }); $("todoText").value = ""; $("todoDue").value = ""; loadTodos(); }
async function todoStatus(id, status) { await api("POST", "/api/todos", { id, status }); }
async function todoDel(id) { await api("DELETE", "/api/todos/" + id); loadTodos(); }

// ================================================================ KANÄLE
const CH_DEF = {
  telegram: { label: "Telegram", icon: "✈️", base: "telegram", secrets: ["telegram_bot_token"], fields: [["enabled", "bool", t("An")], ["voice", "bool", t("Sprachnachrichten verstehen")]],
    help: t("In Telegram <b>@BotFather</b> → <code>/newbot</code> → Token hier eintragen → einschalten → deinem Bot schreiben → hier freigeben. Fotos & Sprachnachrichten gehen auch.") },
  ntfy: { label: t("ntfy (Handy-Push)"), icon: "🔔", base: "channels.ntfy", secrets: ["ntfy_token"], fields: [["enabled", "bool", t("An")], ["server", "text", t("Server")], ["topic", "text", t("Thema (geheim halten!)")], ["listen", "bool", t("Auch Nachrichten vom Handy annehmen")]],
    help: t("Ohne Anmeldung: App <b>ntfy</b> installieren (Android/iPhone), ein schwer zu erratendes Thema abonnieren (Knopf „Zufällig“) und hier eintragen. Flexano schickt Meldungen dorthin – und du kannst zurückschreiben."), rand: "topic" },
  discord: { label: "Discord", icon: "🎮", base: "channels.discord", secrets: ["discord_bot_token"], fields: [["enabled", "bool", t("An")], ["respond_in_servers", "select:mention,all,never", t("In Servern antworten")]],
    help: t("<a href='https://discord.com/developers/applications' target='_blank'>Discord Developer Portal</a> → Neue App → Bot → Token kopieren, <b>Message Content Intent</b> einschalten → Bot in deinen Server einladen. Dann dem Bot eine DM schreiben und hier freigeben.") },
  slack: { label: "Slack", icon: "💼", base: "channels.slack", secrets: ["slack_bot_token", "slack_app_token"], fields: [["enabled", "bool", t("An")]],
    help: t("<a href='https://api.slack.com/apps' target='_blank'>Slack-App anlegen</a> → <b>Socket Mode</b> an (App-Token xapp-…) → Bot-Scopes <code>chat:write, im:history, app_mentions:read</code> → Events <code>message.im, app_mention</code> → installieren (Bot-Token xoxb-…).") },
  matrix: { label: "Matrix / Element", icon: "🟩", base: "channels.matrix", secrets: ["matrix_access_token"], fields: [["enabled", "bool", t("An")], ["homeserver", "text", t("Homeserver")]],
    help: t("Eigenes Bot-Konto anlegen (z. B. auf matrix.org), in Element unter Einstellungen → Hilfe → <b>Access-Token</b> kopieren. Den Bot in einen Raum einladen – er tritt automatisch bei.") },
  email: { label: t("E-Mail"), icon: "✉️", base: "channels.email", secrets: ["email_password"], fields: [["enabled", "bool", t("An")], ["address", "text", t("E-Mail-Adresse von Flexano")], ["imap_host", "text", t("IMAP-Server")], ["imap_port", "number", t("IMAP-Port")], ["smtp_host", "text", t("SMTP-Server")], ["smtp_port", "number", t("SMTP-Port")], ["interval", "number", t("Abruf alle … Sekunden")]],
    help: t("Am besten eine eigene Adresse für Flexano (z. B. Gmail mit <b>App-Passwort</b>: imap.gmail.com / smtp.gmail.com, Port 993/465). Flexano beantwortet nur Mails von freigegebenen Absendern.") },
  signal: { label: "Signal", icon: "🔵", base: "channels.signal", secrets: [], fields: [["enabled", "bool", t("An")], ["api_url", "text", t("Adresse signal-cli-rest-api")], ["number", "text", t("Bot-Telefonnummer (+49…)")]],
    help: t("Braucht <a href='https://github.com/bbernhard/signal-cli-rest-api' target='_blank'>signal-cli-rest-api</a> (Docker) mit einer eigenen Nummer für Flexano.") },
};
async function renderChannels() {
  await refresh(); const st = S.channels;
  const notif = new Set(get("channels.notify") || []);
  $("notifyChs").innerHTML = Object.entries(CH_DEF).map(([k, d]) => `<label class="row small" style="margin-right:12px"><input type="checkbox" ${notif.has(k) ? "checked" : ""} onchange="toggleNotify('${k}',this.checked)"> ${d.icon} ${d.label}</label>`).join("") + `<button class="btn sm" onclick="testCh()">${t("Test an alle")}</button>`;
  const pend = [...(get("channels.pending") || []), ...(get("telegram.pending") || []).map((p) => ({ channel: "telegram", ...p }))];
  $("chPending").innerHTML = "<b>🔔 " + t("Möchten mit Flexano schreiben:") + "</b>" + pend.map((p) => `<div class="row" style="margin-top:8px">${CH_DEF[p.channel]?.icon || ""} <b>${esc(p.name || p.id)}</b> <span class="muted small">${esc(p.channel)} · ${esc(p.id)}</span>
    <button class="btn sm pri" onclick="chPending('${p.channel}','${esc(p.id)}',true)">${t("Freigeben")}</button><button class="btn sm bad" onclick="chPending('${p.channel}','${esc(p.id)}',false)">${t("Ablehnen")}</button></div>`).join("");
  $("chPending").classList.toggle("hide", !pend.length);
  $("chList").innerHTML = Object.entries(CH_DEF).map(([k, d]) => {
    const s = st[k] || {}; const allowedPath = k === "telegram" ? "telegram.allowed_users" : `${d.base}.allowed`;
    return `<div class="card ${s.running ? "hl" : ""}"><div class="row between"><b>${d.icon} ${d.label}</b><span class="badge ${s.running ? "ok" : s.error ? "bad" : ""}"><span class="dot ${s.running ? "ok" : s.error ? "bad" : ""}"></span> ${s.running ? t("verbunden") + " " + esc(s.info || "") : s.error ? t("Fehler") : t("aus")}</span></div>
      ${s.error ? `<p class="small" style="color:var(--bad)">${esc(s.error)}</p>` : ""}
      <p class="small muted">${d.help}</p>
      ${d.secrets.map((n) => `<div class="row" style="margin-bottom:8px"><input type="password" id="cs_${n}" placeholder="${esc(S.secrets[n].label)}${S.secrets[n].set ? " (" + t("gespeichert") + ")" : ""}" style="flex:1"><button class="btn sm" onclick="setSecret('${n}',$('cs_${n}').value).then(()=>chRestart('${k}'))">${t("Speichern")}</button></div>`).join("")}
      ${d.fields.map(([f, ty, l]) => chField(`${d.base}.${f}`, ty, l, k, d.rand === f)).join("")}
      ${k !== "ntfy" ? `<label class="f"><span>${t("Freigegeben (IDs/Adressen)")}</span><input type="text" value="${esc((get(allowedPath) || []).join(", "))}" onchange="setSetting('${allowedPath}',this.value.split(',').map(s=>s.trim()).filter(Boolean)${k === "telegram" ? ".map(Number)" : ""})"></label>` : ""}
      <div class="row"><button class="btn sm" onclick="chRestart('${k}')">↻ ${t("Neu verbinden")}</button><button class="btn sm" onclick="testCh('${k}')">✉ ${t("Testnachricht")}</button></div></div>`;
  }).join("");
}
function chField(path, type, label, ch, rand) {
  const v = get(path);
  if (type === "bool") return `<label class="row" style="margin-bottom:10px"><span class="switch"><input type="checkbox" ${v ? "checked" : ""} onchange="setSetting('${path}',this.checked).then(()=>chRestart('${ch}'))"><i></i></span> ${esc(label)}</label>`;
  if (type.startsWith("select:")) return `<label class="f"><span>${esc(label)}</span><select onchange="setSetting('${path}',this.value)">${type.slice(7).split(",").map((o) => `<option ${o === v ? "selected" : ""}>${o}</option>`).join("")}</select></label>`;
  return `<label class="f"><span>${esc(label)}</span><div class="row" style="flex-wrap:nowrap"><input type="${type === "number" ? "number" : "text"}" id="cf_${path.replace(/\./g, "_")}" value="${esc(v ?? "")}" onchange="setSetting('${path}',${type === "number" ? "+this.value" : "this.value"})">${rand ? `<button class="btn sm" onclick="randTopic('${path}')">${t("Zufällig")}</button>` : ""}</div></label>`;
}
async function randTopic(path) { const a = new Uint8Array(10); crypto.getRandomValues(a); const v = "flexano-" + [...a].map((x) => x.toString(36)).join("").slice(0, 16); await setSetting(path, v); $("cf_" + path.replace(/\./g, "_")).value = v; toast(t("Thema: {name} – genau so in der ntfy-App abonnieren", { name: v }), 9000); }
async function chRestart(ch) { toast(t("Verbinde …")); await api("POST", "/api/channels/restart", { channel: ch }); renderChannels(); updateNav(); }
async function testCh(ch) { const r = await api("POST", "/api/channels/test", { channel: ch }); toast(r.msg, 8000); }
async function chPending(ch, id, allow) { if (ch === "telegram") await api("POST", "/api/telegram/pending", { id, allow }); else await api("POST", "/api/channels/pending", { channel: ch, id, allow }); renderChannels(); updateNav(); }
async function toggleNotify(k, on) { const s = new Set(get("channels.notify") || []); on ? s.add(k) : s.delete(k); await setSetting("channels.notify", [...s]); }

// ================================================================ UMZUG & SYNC
let MIG = null;
async function loadMigrate() {
  MIG = await api("GET", "/api/migrate");
  $("migCards").innerHTML = Object.entries(MIG.targets).map(([k, tg]) => {
    const c = tg.counts || {}, im = c.import || {}, ex = c.export || {}, th = c.theirs || {};
    const sel = (tg.sync.items || ["memory", "user", "skills"]);
    const items = Object.entries(MIG.items).filter(([i]) => k === "hermes" ? i !== "diary" : i !== "jobs");
    return `<div class="card ${tg.found ? "hl" : ""}"><div class="row between"><b>${k === "hermes" ? "☤" : "🦞"} ${esc(tg.label)}</b>${tg.found ? `<span class="badge ok">${t("gefunden")}</span>` : `<span class="badge">${t("nicht gefunden")}</span>`}</div>
      <label class="f" style="margin-top:10px"><span>${t("Ordner")}</span><input type="text" id="mp_${k}" value="${esc(tg.path)}" onchange="migSet('${k}',{path:this.value}).then(loadMigrate)"><small>${k === "hermes" ? t("Standard: ~/.hermes") : t("Standard: ~/.openclaw (oder direkt der workspace-Ordner)")}</small></label>
      ${!tg.found ? `<p class="small" style="margin:0 0 8px;color:var(--warn)">${t("{name} ist auf diesem PC nicht unter diesem Ordner installiert. Liegt es woanders, oben den Ordner eintragen. „Schicken“ legt die Dateien trotzdem an – praktisch, wenn du {name} später installierst.", { name: esc(tg.label) })}</p>` : ""}
      ${tg.found ? `<p class="small muted" style="margin:0 0 8px">${t("Dort: {a} Notizen · {b} Einträge über dich · {c} Skills", { a: th.memory || 0, b: th.user || 0, c: th.skills || 0 })}</p>` : ""}
      <div class="small" style="margin-bottom:6px"><b>${t("Was?")}</b></div>
      ${items.map(([i, l]) => `<label class="row small" style="margin:3px 0"><input type="checkbox" class="mi_${k}" value="${i}" ${sel.includes(i) ? "checked" : ""}> ${esc(l)}
        ${tg.found ? `<span class="muted">${im[i] ? "· " + t("{n} neu für Flexano", { n: im[i] }) : ""}${ex[i] && i !== "persona" ? " · " + t("{n} neu für {name}", { n: ex[i], name: tg.label }) : ""}</span>` : ""}</label>`).join("")}
      <div class="row" style="margin-top:12px"><button class="btn pri" onclick="migRun('${k}','import',this)" ${tg.found ? "" : "disabled"}>⬇ ${t("Zu Flexano holen")}</button>
        <button class="btn" onclick="migRun('${k}','export',this)">⬆ ${t("Zu {name} schicken", { name: esc(tg.label) })}</button>
        <button class="btn" onclick="migRun('${k}','sync',this)" ${tg.found ? "" : "disabled"}>🔄 ${t("Jetzt abgleichen")}</button></div>
      <hr style="border:none;border-top:1px solid var(--line);margin:14px 0">
      <label class="row"><span class="switch"><input type="checkbox" ${tg.found ? "" : "disabled"} ${tg.sync.enabled ? "checked" : ""} onchange="migSet('${k}',{enabled:this.checked}).then(()=>toast(this.checked?${esc(JSON.stringify(t("Dauer-Abgleich an")))}:${esc(JSON.stringify(t("Dauer-Abgleich aus")))}))"><i></i></span> <b>${t("Dauerhaft abgleichen")}</b></label>
      <div class="row small" style="margin-top:6px">${t("alle")} <input type="number" value="${tg.sync.interval || 30}" style="width:70px" onchange="migSet('${k}',{interval:+this.value})"> ${t("Minuten")} · ${t("zuletzt {wann}", { wann: tg.sync.last ? ago(tg.sync.last) : t("noch nie") })}</div>
      <p class="small muted" style="margin-bottom:0">${t("Beim Abgleich wandern neue Notizen und Skills in beide Richtungen; ändert sich ein Skill auf einer Seite, gewinnt die neuere Fassung.")}</p></div>`;
  }).join("");
}
async function migSet(k, data) { await api("POST", `/api/migrate/${k}/einstellungen`, data); }
async function migRun(k, action, btn) {
  const items = [...document.querySelectorAll(".mi_" + k + ":checked")].map((x) => x.value);
  if (!items.length && action !== "sync") return toast(t("Erst auswählen, was übertragen werden soll"));
  await migSet(k, { items });
  const label = { import: t("zu Flexano holen"), export: t("dorthin schicken"), sync: t("abgleichen") }[action];
  if (action === "import" && items.includes("persona") && !await fxConfirm(t("Die Persönlichkeit von Flexano wird durch die SOUL.md ersetzt. Fortfahren?"))) return;
  const oldTxt = btn.textContent; btn.disabled = true; btn.textContent = "…";
  try {
    const r = await api("POST", `/api/migrate/${k}/${action}`, { items, path: $("mp_" + k).value });
    $("migLog").classList.remove("hide"); $("migLog").innerHTML = `<b>✔ ${t("Erledigt ({name})", { name: label })}</b><ul>${r.log.map((l) => `<li>${esc(l)}</li>`).join("")}</ul>`;
    toast("✔ " + t("Übertragung fertig"));
  } finally { btn.disabled = false; btn.textContent = oldTxt; loadMigrate(); }
}

// ================================================================ DOKTOR
async function loadDoctor() { drawDoctor(await api("GET", "/api/doctor")); }
function drawDoctor(d) {
  const f = d.findings || [];
  $("docTime").textContent = d.running ? t("prüft gerade …") : d.ts ? t("zuletzt geprüft {wann}", { wann: ago(d.ts) }) : "";
  const n = (s) => f.filter((x) => x.status === s).length;
  $("docStats").innerHTML = [["✔ " + t("In Ordnung"), n("ok")], ["! " + t("Hinweise"), n("warn")], ["✘ " + t("Probleme"), n("fail")], ["🔧 " + t("Selbst repariert"), f.filter((x) => x.fixed).length]]
    .map(([k, v]) => `<div class="stat"><div class="k">${k}</div><div class="v">${v}</div></div>`).join("");
  const areas = [...new Set(f.map((x) => x.area))];
  const ic = { ok: '<span class="dot ok"></span>', warn: '<span class="badge warn">!</span>', fail: '<span class="badge bad">✘</span>' };
  $("docList").innerHTML = areas.map((a) => `<div class="card"><b>${esc(a)}</b>${f.filter((x) => x.area === a).sort((x, y) => (x.status === "ok") - (y.status === "ok")).map((x) =>
    `<div class="row between small" style="padding:5px 0;border-bottom:1px solid var(--line)"><span class="row" style="gap:8px">${ic[x.status] || ""} <b>${esc(x.name)}</b></span><span class="muted" style="text-align:right;max-width:65%">${esc(x.detail)} ${x.fixed ? `<span class="badge ok">${t("repariert")}</span>` : ""}</span></div>`).join("")}</div>`).join("")
    || `<div class="card muted">${t("Noch nicht geprüft – auf „Prüfen & reparieren“ klicken.")}</div>`;
  const bad = n("fail"); $("cntDoctor").textContent = bad; $("cntDoctor").classList.toggle("hide", !bad);
}
async function runDoctor(thorough, btn) {
  const oldTxt = btn ? btn.textContent : ""; if (btn) btn.textContent = thorough ? t("Teste alle Modelle …") : t("Prüfe …");
  try { const d = await api("POST", "/api/doctor/run", { thorough }); drawDoctor(d); const fx = d.findings.filter((x) => x.fixed).length; toast(fx ? "🩺 " + t("{n} Problem(e) selbst repariert", { n: fx }) : "🩺 " + t("Prüfung fertig")); }
  finally { if (btn) btn.textContent = oldTxt; }
}
async function explainDoctor(btn) {
  const oldTxt = btn.textContent; btn.textContent = t("Denke nach …");
  try { const r = await api("POST", "/api/doctor/explain"); $("docExplain").classList.remove("hide"); $("docExplain").innerHTML = `<b>🤖 ${t("Was ist los?")}</b><div class="md">${md(r.text)}</div>`; loadDoctor(); }
  finally { btn.textContent = oldTxt; }
}

// ================================================================ RÜCKGÄNGIG
async function loadUndo() {
  const cps = await api("GET", "/api/checkpoints");
  $("cpTable").innerHTML = `<tr><th>${t("Wann")}</th><th>${t("Datei")}</th><th>${t("Anlass")}</th><th></th></tr>` + cps.map((c) => `<tr><td class="small">${fmtTime(c.ts)}</td><td class="mono">${esc(c.path)}</td><td class="small muted">${esc(c.reason || "")}${c.existed ? "" : " " + t("(war neu)")}</td>
    <td><button class="btn sm" onclick="restoreCp('${c.id}')">↩ ${t("Diesen Stand wiederherstellen")}</button></td></tr>`).join("") + (cps.length ? "" : `<tr><td colspan="4" class="muted">${t("Noch keine Sicherungen.")}</td></tr>`);
}
async function restoreCp(id) { if (!await fxConfirm(t("Datei auf diesen Stand zurücksetzen? (Der aktuelle Stand wird vorher gesichert.)"))) return; const r = await api("POST", `/api/checkpoints/${id}/restore`); toast(r.msg, 7000); loadUndo(); }

// ================================================================ KOSTEN & LOGS
// ================================================================ ALLE EINSTELLUNGEN
async function renderAll() {
  await refresh();
  const sections = { "general.": t("Allgemein"), "regler.": t("Regler"), "boost.": t("Stärke, Prüfer & Booster"), "models.": t("Modelle"), "chat.": t("Chat"), "learning.": t("Lernen"), "access.": t("Zugriff & Rechte"),
    "vault.": t("Tresor"), "calendar.": t("Kalender"), "voice.": t("Sprechen & Stimme"), "media.": t("Bilder, Musik & Videos"), "helper.": t("Mithilfe"), "browser.": t("Browser"), "show.": t("Anzeige"), "ask.": t("Rückfragen"), "agents.": t("Sub-Agenten"), "budget.": t("Budget"),
    "nightshift.": t("Schlafen"), "security.": t("Sicherheit"), "tools.": t("Werkzeuge"), "telegram.": t("Telegram"), "scheduler.": t("Zeitplan"), "server.": t("Dashboard") };
  $("allForm").innerHTML = Object.entries(sections).map(([p, sn]) => `<h2>${sn}</h2>${fields(p)}`).join("");
  $("rawJson").value = JSON.stringify(S.settings, null, 2);
  if ($("setSearch").value) filterSettings($("setSearch").value);
  $("pathsInfo").textContent = t("Daten: {a} · Skills: {b} · Arbeitsordner: {c}", { a: S.paths.data, b: S.paths.skills, c: S.paths.workspace });
}
async function saveRaw() { let v; try { v = JSON.parse($("rawJson").value); } catch (e) { return toast(t("Kein gültiges JSON:") + " " + e.message); } await api("PUT", "/api/settings/raw", v); toast("Gespeichert"); renderAll(); }
function isLightMode() { return document.documentElement.dataset.theme === "light" || (!document.documentElement.dataset.theme && matchMedia("(prefers-color-scheme: light)").matches); }
function toggleTheme() {
  const cur = isLightMode() ? "dark" : "light";
  document.documentElement.dataset.theme = cur;
  setSetting("appearance.theme", cur).catch(() => {}); LOOK.theme = cur; themeChanged();
  if ($("p-look")?.classList.contains("on")) drawLook();
}
// Hell/Dunkel: Knopf-Symbol anpassen und selbstgebaute Seiten (Erweiterungen) mitfärben
function themeChanged() {
  const b = $("themeBtn"); if (b) { b.querySelector(".nic").innerHTML = ic(isLightMode() ? "moon" : "sun"); b.title = isLightMode() ? t("Dunkel schalten") : t("Hell schalten"); }
  themeExtFrame();
}
function themeExtFrame() {
  // Erweiterungs-Seiten bekommen die Farben des Dashboards (gleiche Adresse → direkt übertragbar)
  let doc; try { doc = $("extFrame")?.contentDocument; } catch (e) { return; }
  if (!doc || !doc.head) return;
  const cs = getComputedStyle(document.documentElement), v = (n) => cs.getPropertyValue(n).trim();
  const light = isLightMode(), acc = v("--accent") || "#1fb3cf";
  const css = `:root:root:root{color-scheme:${light ? "light" : "dark"};
    --fp-bg:${v("--bg")};--fp-bg2:${v("--bg2")};--fp-panel:${v("--panel")};--fp-panel2:${v("--panel2")};--fp-line:${v("--line")};--fp-text:${v("--text")};--fp-muted:${v("--muted")};--fp-accent:${acc};
    --bg:${v("--bg")};--bg2:${v("--bg2")};--card:${v("--panel")};--panel:${v("--panel")};--panel2:${v("--panel2")};--surface:${v("--panel")};--border:${v("--line")};--line:${v("--line")};
    --text:${v("--text")};--fg:${v("--text")};--muted:${v("--muted")};--accent:${acc};--accent-hover:color-mix(in srgb,${acc} 82%,${light ? "#000" : "#fff"});--primary:${acc};--input-bg:${v("--bg2")}}
    html,body{background:var(--bg)!important;color:var(--text)}body{font-family:${v("--font") || "system-ui,sans-serif"}}`;
  let st = doc.getElementById("fp-theme"); if (!st) { st = doc.createElement("style"); st.id = "fp-theme"; }
  st.textContent = css; doc.head.appendChild(st);  // ans Ende, damit es die Seiten-Farben überschreibt
}
matchMedia("(prefers-color-scheme: light)").addEventListener?.("change", themeChanged);
loadSun();

boot().catch((e) => { if (e.message !== "login") console.error(e); });

// ================================================================ TRESOR-FELD IM CHAT
let SECQ = null;
function openSecretBox(q) {
  SECQ = q && q.id ? q : null; closePops();
  const sec = (q && q.secret) || {};
  $("secretBox").innerHTML = `<div class="row" style="gap:10px;margin-bottom:8px;flex-wrap:nowrap"><span class="kic" style="width:34px;height:34px;border-radius:10px;display:grid;place-items:center;background:var(--acc-soft);color:var(--accent);flex-shrink:0">${ic("lock-keyhole")}</span>
      <div><b>${SECQ ? t("Flexano braucht „{name}“", { name: esc(sec.name) }) : t("Geheimnis in den Tresor legen")}</b><div class="small muted">${esc(sec.why || "")} ${t("Der Wert wird verschlüsselt gespeichert – Flexano benutzt ihn, ohne ihn zu sehen.")}</div></div></div>
    <div class="row" style="flex-wrap:nowrap"><input type="text" id="sbName" placeholder="${t("Name, z. B. Shop Passwort")}" value="${esc(sec.name || "")}" style="flex:1">
      <select id="sbKind" style="width:auto">${Object.entries(VKIND).map(([k, [l]]) => `<option value="${k}" ${k === (sec.kind || "passwort") ? "selected" : ""}>${l}</option>`).join("")}</select></div>
    <div class="row" style="flex-wrap:nowrap;margin-top:8px"><input type="password" id="sbVal" autocomplete="new-password" placeholder="${t("Geheimer Wert")}" style="flex:1" onkeydown="if(event.key==='Enter')secretSave()">
      <button class="btn icon" title="${t("Anzeigen")}" onclick="const i=$('sbVal');i.type=i.type==='password'?'text':'password'">${ic("eye")}</button></div>
    <div class="row" style="margin-top:8px"><button class="btn pri" onclick="secretSave()">${ic("lock-keyhole", "ic sm")} ${SECQ ? t("Sicher speichern & weiter") : t("Sicher speichern")}</button><button class="btn ghost" onclick="secretClose(true)">${t("Abbrechen")}</button></div>`;
  $("secretBox").classList.remove("hide"); $("input").style.display = "none"; document.querySelector(".composer .tools").style.display = "none";
  setTimeout(() => (sec.name ? $("sbVal") : $("sbName")).focus(), 30);
}
function secretClose(skip) {
  if (skip && SECQ) api("POST", "/api/questions/" + SECQ.id, { answer: "" }).catch(() => {});
  SECQ = null; $("secretBox").classList.add("hide"); $("secretBox").innerHTML = ""; $("input").style.display = ""; document.querySelector(".composer .tools").style.display = "";
}
async function secretSave() {
  const name = $("sbName").value.trim(), value = $("sbVal").value, kind = $("sbKind").value;
  if (!name || !value) return toast(t("Bitte Name und Wert eingeben."));
  $("sbVal").value = "";
  if (SECQ) { await api("POST", "/api/vault/answer", { qid: SECQ.id, name, value, kind }); document.querySelectorAll("#q-" + SECQ.id).forEach((e) => e.innerHTML = `${ic("circle-check", "ic sm")} ${t("„{name}“ liegt im Tresor – Flexano macht weiter.", { name: esc(name) })}`); }
  else { await api("POST", "/api/vault", { name, value, kind }); $("input").value = ($("input").value + " " + t("Ich habe dir „{name}“ in den Tresor gelegt ({ref}).", { name, ref: `{{tresor:${name}}}` })).trim(); }
  toast("🔐 " + t("Sicher im Tresor gespeichert")); secretClose(false); $("input").focus();
}

// ================================================================ PUSH-NACHRICHTEN
// Das Dashboard meldet, ob du gerade hinschaust – dann kommt keine Push („nur wenn ich weg bin“).
let PUSHNEXT = false;
const CLIENT_ID = Math.random().toString(36).slice(2, 10);
function reportPresence() { api("POST", "/api/presence", { client: CLIENT_ID, visible: !document.hidden && document.hasFocus() }).catch(() => {}); }
["visibilitychange", "focus", "blur"].forEach((e) => (e === "visibilitychange" ? document : window).addEventListener(e, () => setTimeout(reportPresence, 50)));
setInterval(reportPresence, 30000); setTimeout(reportPresence, 1500);
function canNotify() { return "Notification" in window && window.isSecureContext; }
async function askNotifyPermission() {
  if (!canNotify()) return false;
  if (Notification.permission === "default") { try { await Notification.requestPermission(); } catch (e) {} }
  return Notification.permission === "granted";
}
function showPush(ev) {
  const away = document.hidden || !document.hasFocus();
  if (away && canNotify() && Notification.permission === "granted") {
    try {
      const n = new Notification(ev.title || "Flexano", { body: ev.text || "", icon: "/web/brand/flexano-192.png", tag: "flexano-" + (ev.session || ev.kind), renotify: true });
      n.onclick = () => { window.focus(); if (ev.session) { show("chat"); openSession(ev.session); } n.close(); };
      return;
    } catch (e) {}
  }
  if (away || ["test", "manual", "asked"].includes(ev.kind)) toast(`${ev.title}${ev.text ? " – " + ev.text.slice(0, 160) : ""}`, 8000);
}
function drawPushBtn() {
  const b = $("pushBtn"); if (!b) return;
  b.classList.toggle("on", PUSHNEXT);
  b.innerHTML = ic(PUSHNEXT ? "bell" : "bell", "ic sm") + (PUSHNEXT ? " " + t("Push an") : "");
  b.title = PUSHNEXT ? t("Du bekommst eine Push, sobald diese Antwort fertig ist") : t("Push, wenn die nächste Antwort fertig ist");
}
async function togglePushNext() {
  PUSHNEXT = !PUSHNEXT; drawPushBtn();
  if (PUSHNEXT) { await askNotifyPermission(); toast(t("Du bekommst eine Push, sobald die Antwort fertig ist – auch wenn du kurz weg bist.")); }
}
async function loadPush() {
  const c = { done: "weg", need: true, min_seconds: 15, pc: true, phone: true, ...(get("push") || {}) };
  const perm = !canNotify() ? t("nicht möglich (nur über localhost oder https)") : { granted: t("erlaubt"), denied: t("blockiert – im Browser bei der Adresszeile wieder erlauben"), default: t("noch nicht gefragt") }[Notification.permission];
  const chs = (get("channels.notify") || []).filter((k) => k === "telegram" ? get("telegram.enabled") : (get("channels." + k) || {}).enabled).map((k) => ({ telegram: "Telegram", ntfy: "ntfy" }[k] || k));
  const seg = (k, opts) => `<div class="seg" style="flex-wrap:wrap">${opts.map(([v, l]) => `<button class="${String(c[k]) === String(v) ? "on" : ""}" onclick="setSetting('push.${k}',${JSON.stringify(v)}).then(loadPush)">${l}</button>`).join("")}</div>`;
  const sw = (k, ti, d) => `<label class="row" style="margin:10px 0;align-items:flex-start"><span class="switch"><input type="checkbox" ${c[k] ? "checked" : ""} onchange="setSetting('push.${k}',this.checked).then(loadPush)"><i></i></span> <span style="flex:1;min-width:0"><b style="font-size:13px">${ti}</b><br><small class="muted">${d}</small></span></label>`;
  $("pushBody").innerHTML = `
    <div class="card"><div class="panelhead"><b><span class="hic">${ic("circle-check")}</span>${t("Wenn eine Antwort fertig ist")}</b></div>
      ${seg("done", [["weg", t("Nur wenn ich weg bin")], ["immer", t("Immer")], ["aus", t("Aus")]])}
      <p class="small muted">${t("„Nur wenn ich weg bin“: Schaust du gerade aufs Dashboard, kommt keine Push. Kurze Antworten (unter {n} Sekunden) melden sich nicht extra.", { n: +c.min_seconds || 0 })}
      ${t("Im Chat kannst du mit der {glocke} Glocke unten auch für eine einzelne Nachricht eine Push anfordern – oder einfach schreiben: „Schick mir eine Push, wenn du fertig bist.“", { glocke: ic("bell", "ic sm") })}</p>
      <label class="small">${t("Erst ab")} <input type="number" min="0" max="600" value="${+c.min_seconds || 0}" style="width:80px;display:inline-block" onchange="setSetting('push.min_seconds',+this.value)"> ${t("Sekunden Arbeit")}</label>
      ${sw("need", t("Wenn Flexano dich braucht"), t("Wartet es auf deine Erlaubnis oder eine Antwort, bekommst du sofort eine Push."))}
    </div>
    <div class="card"><div class="panelhead"><b><span class="hic">${ic("monitor")}</span>${t("Wohin?")}</b></div>
      ${sw("pc", t("Am PC"), `${t("Meldung oben am Bildschirm. Browser-Meldungen:")} <b>${perm}</b>${canNotify() && Notification.permission !== "granted" ? ` <button class="btn sm" onclick="askNotifyPermission().then(loadPush)">${t("Erlauben")}</button>` : ""}`)}
      ${sw("phone", t("Aufs Handy"), chs.length ? t("Über: {liste} (änderbar unter „Kanäle“).", { liste: chs.map(esc).join(", ") }) : `${t("Noch kein Handy-Kanal eingerichtet. Am einfachsten: die App <b>ntfy</b> –")} <a href="#channels" onclick="show('channels')">${t("jetzt einrichten")}</a>.`)}
      <button class="btn" onclick="pushTest(this)">${ic("bell", "ic sm")} ${t("Test-Push schicken")}</button> <span class="small muted" id="pushTestRes"></span>
    </div>`;
}
async function pushTest(b) {
  b.disabled = true; await askNotifyPermission();
  const r = await api("POST", "/api/push/test").catch((e) => ({ where: t("Fehler:") + " " + e.message }));
  $("pushTestRes").textContent = r.where ? t("Angekommen:") + " " + r.where : t("Nirgends angezeigt – ist ein Kanal eingerichtet?"); b.disabled = false;
}
