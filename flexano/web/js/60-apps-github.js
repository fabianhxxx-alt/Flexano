// Flexano Dashboard – Teil: Updates, Apps, Plan & Regeln, Notizen, Fernseher, 3D-Werkstatt, GitHub
// Alle Teile werden in Reihenfolge (app.js, dann js/*.js nach Namen) zu EINEM Skript zusammengesetzt –
// gemeinsame Namen (S, $, t, api …) kommen aus app.js.

// ================================================================ UPDATES (von GitHub, Daten bleiben)
async function loadUpdate(force) {
  setTimeout(updHandy, 50);
  const el = $("updBody"); if (!el) return;
  el.innerHTML = `<div class="card"><span class="spin"></span> ${t("Schaue nach Updates …")}</div>`;
  const u = await api("GET", "/api/update" + (force ? "?force=1" : "")).catch((e) => ({ error: e.message, current: "?" }));
  const ch = u.channel || "stabil";
  el.innerHTML = `<div class="card"><div class="row between" style="flex-wrap:wrap;gap:10px"><div><div class="small muted">${t("Installiert")}</div><b style="font-size:20px">Flexano ${esc(u.current || "?")}</b> <span class="badge" title="${t("Funktioniert, wird aber noch weiterentwickelt")}">${t("Beta")}</span>
      <div class="small muted">${u.mode === "git" ? t("Git-Kopie") : t("Download von GitHub")}${u.repo ? " · " + esc(u.repo) : ""}</div></div>
      <button class="btn" onclick="loadUpdate(true)">${ic("refresh-cw", "ic sm")} ${t("Jetzt nachsehen")}</button></div>
    ${u.error ? `<p class="small" style="color:var(--warn);margin:12px 0 0">${ic("triangle-alert", "ic sm")} ${esc(u.error)}</p>`
      : u.available ? `<div class="pcard ok" style="margin-top:14px"><b>${ic("rocket", "ic sm")} ${t("Neue Version: {v}", { v: esc(u.latest) })}</b>
          ${u.notes ? `<div class="md small" style="margin:8px 0;max-height:220px;overflow:auto">${md(u.notes)}</div>` : ""}
          <button class="btn pri" id="updBtn" onclick="doUpdate()">${ic("download", "ic sm")} ${t("Jetzt aktualisieren")}</button>
          <p class="small muted" style="margin:8px 0 0">${t("Vorher wird automatisch gesichert. Deine Einstellungen, Keys, Chats und das Gedächtnis bleiben. Danach startet Flexano kurz neu.")}</p></div>`
      : `<p style="margin:12px 0 0">${ic("circle-check", "ic sm")} ${t("Du hast die neueste Version.")}</p>`}
    ${u.last ? `<p class="small muted" style="margin:12px 0 0">${t("Letztes Update:")} ${esc(u.last.from)} → ${esc(u.last.to)} · <a href="#" onclick="event.preventDefault();undoUpdate()">${t("rückgängig machen")}</a></p>` : ""}</div>
  <div class="card"><b>${t("Einstellungen")}</b>
    <label class="f" style="margin-top:10px"><span>${t("Kanal")}</span><div class="seg">${[["stabil", t("Stabil – nur fertige Versionen")], ["neueste", t("Neueste – jede Änderung (für Tester)")]].map(([k, l]) => `<button class="${k === ch ? "on" : ""}" onclick="setSetting('update.channel','${k}').then(()=>loadUpdate(true))">${l}</button>`).join("")}</div></label>
    <label class="f"><span>${t("GitHub-Repository")}</span><div class="row" style="flex-wrap:nowrap"><input id="updRepo" value="${esc(get("update.repo") || "")}" placeholder="${esc(u.repo || "deinname/Flexano")}" style="flex:1"><button class="btn" onclick="setSetting('update.repo',$('updRepo').value.trim()).then(()=>loadUpdate(true))">${t("Speichern")}</button></div></label>
    <label class="row" style="margin:8px 0"><span class="switch"><input type="checkbox" ${get("update.check") !== false ? "checked" : ""} onchange="setSetting('update.check',this.checked)"><i></i></span> <span class="small">${t("Täglich nachsehen und Bescheid geben")}</span></label>
    <label class="row" style="margin:8px 0"><span class="switch"><input type="checkbox" ${get("update.auto") ? "checked" : ""} onchange="setSetting('update.auto',this.checked)"><i></i></span> <span class="small">${t("Updates automatisch einspielen (mit Backup)")}</span></label>
    <p class="small muted" style="margin:6px 0 0">${t("Im Terminal:")} <code>flexano update</code> · <code>flexano update prüfen</code> · <code>flexano update zurück</code></p></div>`;
}
async function doUpdate() {
  const b = $("updBtn"); b.disabled = true; b.classList.add("busy"); b.innerHTML = `<span class="spin"></span> ${t("Sichere, lade und installiere … (1–3 Minuten)")}`;
  try {
    const r = await api("POST", "/api/update/apply");
    b.innerHTML = r.nothing ? t("Schon aktuell") : "✓ " + t("{a} → {b} – starte neu …", { a: r.from, b: r.to });
    if (!r.nothing) waitRestart();
  } catch (e) { b.disabled = false; b.classList.remove("busy"); b.innerHTML = t("Jetzt aktualisieren"); toast(t("Update ging nicht:") + " " + e.message, 10000); }
}
async function undoUpdate() {
  if (!await fxConfirm(t("Das letzte Update rückgängig machen? Deine Daten bleiben."))) return;
  try { await api("POST", "/api/update/rollback"); toast(t("Gehe zurück auf die vorige Version – starte neu …")); waitRestart(); } catch (e) { toast(e.message, 10000); }
}
function waitRestart() {  // warten, bis Flexano wieder da ist, dann neu laden
  let n = 0; const t = setInterval(async () => { n++; try { const r = await fetch("/api/strengths", { cache: "no-store" }); if (r.ok && n > 2) { clearInterval(t); location.reload(); } } catch (e) {} if (n > 90) clearInterval(t); }, 1500);
}


// ================================================================ APPS (Programme & Dienste über MCP verbinden)
const APP_ACCESS = () => ({ steuern: t("Steuern (alles direkt)"), nachfragen: t("Vor Änderungen fragen"), lesen: t("Nur lesen") });
let APPS = { installed: [], featured: [], needs: {} }, APPS_HITS = [], APPS_NEXT = "";
function appAccessSel(cur, onch, id) { return `<select${id ? ` id="${id}"` : ""}${onch ? ` onchange="${onch}"` : ""}>${Object.entries(APP_ACCESS()).map(([k, l]) => `<option value="${k}" ${k === cur ? "selected" : ""}>${esc(l)}</option>`).join("")}</select>`; }
function appKey(s) { return String(s).replace(/[^a-zA-Z0-9_-]/g, "_"); }
function appField(prefix, f) {
  return `<label class="f"><span>${esc(f.label || f.key)}${f.required ? " *" : ""}</span><input type="${f.secret ? "password" : "text"}" id="${prefix}_${appKey(f.key)}" placeholder="${esc(f.placeholder || f.default || "")}" autocomplete="off">${f.help ? `<span class="small muted">${esc(f.help)}</span>` : ""}</label>`;
}
function appValues(prefix, fields) { const v = {}; (fields || []).forEach((f) => { const el = $(`${prefix}_${appKey(f.key)}`); if (el && el.value.trim()) v[f.key] = el.value.trim(); }); return v; }
async function loadApps() {
  APPS = await api("GET", "/api/apps");
  const n = APPS.needs || {};
  $("appsNeeds").innerHTML = (!n.npx || !n.uvx) ? `<div class="card"><b>${t("Für manche Apps fehlt noch etwas")}</b><p class="small muted" style="margin:4px 0 8px">
    ${!n.npx ? `• ${t("Node.js fehlt – für npm-Apps. Flexano kann es ohne Admin-Rechte selbst laden (von nodejs.org, ca. 35 MB).")}<br>` : ""}${!n.uvx ? `• ${t("uv fehlt – für Python-Apps. Flexano kann es ohne Admin-Rechte selbst installieren.")}` : ""}</p>
    <div class="row">${!n.npx ? `<button class="btn sm" onclick="appsInstallNode(this)">${t("Node.js laden")}</button>` : ""}${!n.uvx ? `<button class="btn sm" onclick="appsInstallUv(this)">${t("uv installieren")}</button>` : ""}</div></div>` : "";
  if (!$("appsChips")) $("appsQ").closest(".row").insertAdjacentHTML("afterend", `<div class="row" id="appsChips" style="margin:-4px 0 12px;flex-wrap:wrap;gap:6px">${APP_TOPICS().map(([l, q]) => `<span class="chip" onclick="$('appsQ').value='${q}';appsSearch()">${esc(l)}</span>`).join("")}</div>`);
  const inst = APPS.installed || [];
  if ($("cntApps")) { $("cntApps").textContent = "!"; $("cntApps").classList.toggle("hide", !inst.some((a) => a.error && a.enabled)); }
  $("appsInstalled").innerHTML = inst.map((a, i) => {
    const st = !a.enabled ? `<span class="badge">${t("aus")}</span>` : a.running ? `<span class="badge ok">${t("verbunden")} · ${t("{n} Funktionen", { n: a.tools.length })}</span>`
      : a.needs_login ? `<span class="badge warn">${t("Anmeldung nötig")}</span>` : `<span class="badge bad">${t("Fehler")}</span>`;
    const login = a.kind === "http" && (a.needs_login || (a.oauth && !a.logged_in))
      ? `<div style="margin-bottom:6px"><button class="btn sm pri" onclick="appLogin(${i},this)">🔑 ${t("Anmelden")}</button> <span class="small muted">${t("öffnet die Anmeldung des Dienstes – kein Token nötig")}</span></div>`
      : a.oauth && a.logged_in ? `<div class="small muted" style="margin-bottom:6px">🔑 ${t("Angemeldet")} · <a href="#" onclick="appLogout(${i});return false">${t("Abmelden")}</a></div>` : "";
    const miss = (a.missing || []).map((k) => `<label class="f"><span>${esc(k)} *</span><input type="password" id="appsec_${i}_${appKey(k)}" autocomplete="off"></label>`).join("");
    return `<div class="card"><div class="row" style="justify-content:space-between"><b>${esc(a.title)}</b>${st}</div>
      <div class="small muted" style="word-break:break-all;margin:4px 0">${esc(a.where)}${a.source === "verzeichnis" ? ` · ${t("aus dem Verzeichnis")}` : ""}</div>
      ${a.error && a.enabled && !a.needs_login ? `<div class="small" style="color:var(--bad);margin-bottom:6px">${esc(a.error)}</div>` : ""}
      ${login}
      ${miss ? `<div>${miss}<button class="btn sm pri" onclick="appSaveSecrets(${i})">${t("Speichern & verbinden")}</button></div>` : ""}
      <label class="f"><span>${t("Was darf die KI?")}</span>${appAccessSel(a.access, `appSet(${i},{access:this.value})`)}</label>
      ${a.tools.length ? `<details class="small"><summary>${t("Funktionen ansehen")}</summary>${a.tools.map((x) => `<code>${esc(x)}</code>`).join(" ")}</details>` : ""}
      <div class="row" style="margin-top:8px"><button class="btn sm" onclick="appSet(${i},{enabled:${!a.enabled}})">${a.enabled ? t("Ausschalten") : t("Einschalten")}</button>
      <button class="btn sm" onclick="appRestart(${i},this)">${t("Neu verbinden")}</button><button class="btn sm bad" onclick="appRemove(${i})">${t("Entfernen")}</button></div>
      ${a.name.startsWith("homeassistant") ? `<div style="margin-top:8px"><button class="btn sm" onclick="appHaNotify(this)">🔔 ${t("Home Assistant darf Flexano Bescheid sagen")}</button><div class="haNotify"></div></div>` : ""}</div>`;
  }).join("") || `<p class="muted">${t("Noch keine Apps verbunden. Fang unten mit einer empfohlenen App an.")}</p>`;
  $("appsFeatured").innerHTML = (APPS.featured || []).map((f, i) => `<div class="card"><b>${f.icon} ${esc(t(f.title))}</b><p class="small muted" style="margin:4px 0 8px">${esc(t(f.desc))}</p>
    ${f.fields.map((x) => appField("feat_" + i, { ...x, label: t(x.label) })).join("")}<p class="small muted">${esc(t(f.help))}</p>
    <label class="f"><span>${t("Was darf die KI?")}</span>${appAccessSel(f.access, "", "facc_" + i)}</label>
    <button class="btn pri sm" onclick="appAddFeatured(${i},this)">${t("Verbinden")}</button></div>`).join("") + appsHaInstallCard();
  $("appsCustom").innerHTML = `<p class="small muted" style="margin-top:0">${t("Für jedes Programm mit MCP-Schnittstelle: entweder ein Befehl, der es startet, oder eine Adresse im Netz.")}</p>
    <div class="grid"><label class="f"><span>${t("Name")}</span><input type="text" id="cuTitle" placeholder="${t("z. B. Mein Programm")}"></label>
    <label class="f"><span>${t("Befehl (Programm auf diesem PC)")}</span><input type="text" id="cuCmd" placeholder="npx -y mein-mcp-server"></label>
    <label class="f"><span>${t("…oder Adresse im Netz")}</span><input type="text" id="cuUrl" placeholder="https://example.com/mcp"></label>
    <label class="f"><span>${t("Token (falls nötig)")}</span><input type="password" id="cuTok" autocomplete="off"></label>
    <label class="f"><span>${t("Was darf die KI?")}</span>${appAccessSel("nachfragen", "", "cuAcc")}</label></div>
    <button class="btn pri" onclick="appAddCustom(this)">${t("Hinzufügen")}</button>`;
}
function appsHaInstallCard() {
  const docker = (APPS.needs || {}).docker;
  return `<div class="card"><b>🏠 ${t("Home Assistant installieren")}</b><p class="small muted" style="margin:4px 0 8px">${t("Noch kein Home Assistant? Am besten läuft es auf einem eigenen kleinen Gerät (z. B. Raspberry Pi oder Home Assistant Green), weil es rund um die Uhr laufen muss.")}
    ${docker ? " " + t("Auf diesem PC ist Docker da – Flexano kann den offiziellen Home-Assistant-Container einrichten (läuft, solange der PC an ist).") : " " + t("Auf diesem PC geht es mit Docker Desktop (docker.com) – dann richtet Flexano Home Assistant mit einem Klick ein.")}</p>
    <div class="row">${docker ? `<button class="btn sm pri" onclick="appsHaInstall(this)">${t("Mit Docker installieren")}</button>` : ""}
    <a class="btn sm" href="https://www.home-assistant.io/installation/" target="_blank" rel="noopener">${t("Anleitung von Home Assistant")}</a></div><div id="haInstallState" class="small" style="margin-top:6px"></div></div>`;
}
async function appsHaInstall(btn) {
  btn.disabled = true;
  try { await api("POST", "/api/apps/homeassistant/installieren"); } catch (e) { toast("⚠️ " + e.message, 8000); }
  const tick = async () => {
    const s = await api("GET", "/api/apps/homeassistant/installieren"), box = $("haInstallState");
    if (box) box.innerHTML = s.error ? `<span style="color:var(--bad)">⚠️ ${esc(s.error)}</span>` : (s.done ? "✅ " : "⏳ ") + esc(s.step);
    if (s.running) setTimeout(tick, 3000); else btn.disabled = false;
  };
  tick();
}
function appDone(r, fallback) { toast(r.error ? "⚠️ " + r.error : "✅ " + t("{name} ist verbunden", { name: r.title || fallback }), r.error ? 9000 : 6000); }
async function appAddFeatured(i, btn) {
  const f = APPS.featured[i]; btn.disabled = true;
  try { appDone(await api("POST", "/api/apps/featured", { id: f.id, values: appValues("feat_" + i, f.fields), access: $("facc_" + i).value }), f.title); }
  catch (e) { toast("⚠️ " + e.message, 8000); }
  btn.disabled = false; loadApps();
}
async function appAddCustom(btn) {
  btn.disabled = true;
  try { appDone(await api("POST", "/api/apps/eigene", { title: $("cuTitle").value, command: $("cuCmd").value, url: $("cuUrl").value, token: $("cuTok").value, access: $("cuAcc").value }), $("cuTitle").value); }
  catch (e) { toast("⚠️ " + e.message, 8000); }
  btn.disabled = false; loadApps();
}
function appName(i) { return encodeURIComponent(APPS.installed[i].name); }
async function appSet(i, body) { const r = await api("POST", `/api/apps/${appName(i)}`, body); if (r.error && r.enabled) toast("⚠️ " + r.error, 8000); loadApps(); }
async function appSaveSecrets(i) { const sec = {}; (APPS.installed[i].missing || []).forEach((k) => { const v = $(`appsec_${i}_${appKey(k)}`)?.value; if (v) sec[k] = v; }); await appSet(i, { secrets: sec }); }
async function appRestart(i, btn) { btn.disabled = true; const r = await api("POST", `/api/apps/${appName(i)}/neustart`); toast(r.error ? "⚠️ " + r.error : "✅ " + t("Verbunden"), 6000); loadApps(); }
async function appRemove(i) { const a = APPS.installed[i]; if (!await fxConfirm(t("App „{name}“ entfernen? Ihre gespeicherten Schlüssel werden mit gelöscht.", { name: a.title }), { danger: true, ok: t("Ja") })) return; await api("DELETE", `/api/apps/${appName(i)}`); loadApps(); }
// Beliebte Themen für die Suche im MCP-Verzeichnis (das Verzeichnis selbst hat keine Kategorien)
const APP_TOPICS = () => [["🏠 " + t("Smart Home"), "home"], ["📧 " + t("E-Mail"), "email"], ["📅 " + t("Kalender"), "calendar"], ["📝 " + t("Notizen"), "notes"],
  ["🎵 " + t("Musik"), "music"], ["🌦 " + t("Wetter"), "weather"], ["💻 GitHub", "github"], ["🗄 " + t("Datenbanken"), "database"], ["🌐 " + t("Browser"), "browser"],
  ["📊 " + t("Tabellen"), "spreadsheet"], ["💬 " + t("Chat & Teams"), "slack"], ["🔎 " + t("Suche"), "search"]];
async function appLogin(i, btn) {
  btn.disabled = true;
  try {
    const r = await api("POST", `/api/apps/${appName(i)}/anmelden`);
    const w = window.open(r.url, "_blank", "width=560,height=720");
    if (!w) location.href = r.url;  // Popup blockiert → im selben Fenster
    const done = (ev) => { if (ev.data === "flexano-login") { window.removeEventListener("message", done); loadApps(); } };
    window.addEventListener("message", done);
    const poll = setInterval(() => { if (!w || w.closed) { clearInterval(poll); loadApps(); } }, 1500);
  } catch (e) { toast("⚠️ " + e.message, 9000); btn.disabled = false; }
}
async function appLogout(i) { await api("POST", `/api/apps/${appName(i)}/abmelden`); loadApps(); }
async function appHaNotify(btn) {
  const r = await api("POST", "/api/apps/homeassistant/melden"), box = btn.parentElement.querySelector(".haNotify");
  box.innerHTML = `<p class="small" style="margin:8px 0 4px">${t("Diese Zeilen in Home Assistant einfügen. Danach kann jede Automatik Flexano etwas melden – Flexano sagt dir dann Bescheid.")}</p>
    ${r.local_only ? `<p class="small" style="color:var(--warn)">${t("Läuft Home Assistant auf einem anderen Gerät? Dann unter Einstellungen → Fernzugriff „Im Heimnetz erreichbar“ einschalten und diesen Knopf noch einmal drücken.")}</p>` : ""}
    <pre style="white-space:pre-wrap;font-size:12px">${esc(r.yaml)}</pre><button class="btn sm" onclick="navigator.clipboard.writeText(${esc(JSON.stringify(r.yaml))});toast(t('Kopiert'))">${t("Kopieren")}</button>`;
}
async function appsInstallNode(btn) { btn.disabled = true; btn.textContent = t("Lade Node.js …"); try { const r = await api("POST", "/api/apps/node"); toast("✅ " + r.text, 6000); } catch (e) { toast("⚠️ " + e.message, 9000); } loadApps(); }
async function appsInstallUv(btn) { btn.disabled = true; btn.textContent = t("Installiere …"); try { const r = await api("POST", "/api/apps/uv"); toast("✅ " + r.text); } catch (e) { toast("⚠️ " + e.message, 8000); } loadApps(); }
async function appsSearch(more) {
  const q = $("appsQ").value.trim(); const box = $("appsResults");
  if (!more) { APPS_HITS = []; APPS_NEXT = ""; box.innerHTML = `<p class="muted">${t("Suche …")}</p>`; }
  let r; try { r = await api("GET", `/api/apps/katalog?q=${encodeURIComponent(q)}${more && APPS_NEXT ? `&cursor=${encodeURIComponent(APPS_NEXT)}` : ""}`); }
  catch (e) { box.innerHTML = `<p class="muted">⚠️ ${esc(e.message)}</p>`; return; }
  APPS_HITS = APPS_HITS.concat(r.items || []); APPS_NEXT = r.next || "";
  $("appsMore").classList.toggle("hide", !APPS_NEXT);
  const need = APPS.needs || {};
  box.innerHTML = APPS_HITS.map((e, i) => `<div class="card"><div class="row" style="justify-content:space-between"><b>${esc(e.title)}</b><span class="badge warn">${t("nicht geprüft")}</span></div>
    <div class="small muted">${esc(e.publisher)}${e.version ? " · v" + esc(e.version) : ""}${/^https:\/\//.test(e.repo) ? ` · <a href="${esc(e.repo)}" target="_blank" rel="noopener">${t("Quelle")}</a>` : ""}</div>
    <p class="small" style="margin:6px 0">${esc(e.desc)}</p>
    <label class="f"><span>${t("Art")}</span><select id="kopt_${i}" onchange="appsOptFields(${i})">${e.options.map((o, j) => `<option value="${j}">${esc(o.kind === "remote" ? t("Im Netz (nichts zu installieren)") : o.label)}${o.needs && !need[o.needs] ? " – " + t("{x} fehlt", { x: o.needs === "npx" ? "Node.js" : "uv" }) : ""}</option>`).join("")}</select></label>
    <div id="kfields_${i}"></div>
    <label class="f"><span>${t("Was darf die KI?")}</span>${appAccessSel("nachfragen", "", "kacc_" + i)}</label>
    <button class="btn sm pri" onclick="appAddKatalog(${i},this)">${t("Installieren & verbinden")}</button></div>`).join("") || `<p class="muted">${t("Nichts gefunden.")}</p>`;
  APPS_HITS.forEach((_, i) => appsOptFields(i));
}
function appsOptFields(i) { const e = APPS_HITS[i], o = e.options[+($(`kopt_${i}`)?.value || 0)]; $(`kfields_${i}`).innerHTML = (o.fields || []).map((f) => appField(`kf_${i}`, f)).join(""); }
async function appAddKatalog(i, btn) {
  const e = APPS_HITS[i], o = e.options[+($(`kopt_${i}`).value || 0)];
  const what = o.kind === "remote" ? o.url : `${o.command} ${o.args.join(" ")}`;
  if (!await fxConfirm(t("„{name}“ installieren?\n\nFlexano startet dafür: {what}\nHerausgeber: {pub}\n\nDieser Eintrag ist nicht von Flexano geprüft. Nur installieren, wenn du dem Herausgeber vertraust.", { name: e.title, what, pub: e.publisher || "?" }))) return;
  btn.disabled = true; btn.textContent = t("Installiere …");
  try { appDone(await api("POST", "/api/apps/katalog", { entry: e, option: o, values: appValues(`kf_${i}`, o.fields), access: $(`kacc_${i}`).value }), e.title); }
  catch (err) { toast("⚠️ " + err.message, 8000); }
  btn.disabled = false; btn.textContent = t("Installieren & verbinden"); loadApps();
}


// ================================================================ PLAN & REGELN
let PLANDATA = null;
async function loadProjekte() {
  const r = await api("GET", "/api/projekte");
  $("projList").innerHTML = (r.items || []).map((p) => `<div class="card">
    ${p.preview ? `<img src="/api/projekte/${encodeURIComponent(p.name)}/vorschau?t=${p.updated}" alt="" style="width:100%;border-radius:10px;border:1px solid var(--line);margin-bottom:8px;cursor:pointer" onclick="window.open('${esc(p.link)}','_blank')">` : ""}
    <div class="row between"><b>${p.kind === "python" ? "🐍" : "🌐"} ${esc(p.title)}</b><span class="small muted">${fmtTime(p.updated)}</span></div>
    <p class="small muted">${esc((p.request || "").slice(0, 160))}</p>
    <div class="row" style="flex-wrap:wrap;gap:6px">
      ${p.kind === "python" ? "" : `<a class="btn sm pri" href="${esc(p.link)}" target="_blank">▶ ${t("Öffnen")}</a>`}
      <button class="btn sm" onclick="projChange('${esc(p.name)}')">✏️ ${t("Ändern")}</button>
      <button class="btn sm" onclick="projAct('${esc(p.name)}','ordner')">📁 ${t("Ordner")}</button>
      <button class="btn sm" onclick="projAct('${esc(p.name)}','zip')">📦 ZIP</button>
      ${p.kind !== "python" && r.lan ? `<button class="btn sm" onclick="projLan('${esc(p.name)}')">📱 ${t("Handy-Link")}</button>` : ""}
      ${p.versions ? `<button class="btn sm" onclick="projAct('${esc(p.name)}','zurueck')">↩️ ${t("Vorige Version")}</button>` : ""}
      ${p.kind !== "python" ? `<button class="btn sm" onclick="projPublish('${esc(p.name)}')">🌍 ${t("Online stellen")}</button>` : ""}
    </div>${Object.entries(p.online || {}).filter(([k, v]) => !k.endsWith("_site") && v).map(([k, v]) => `<div class="small" style="margin-top:6px">🌍 ${esc(k)}: <a href="${esc(v)}" target="_blank">${esc(v)}</a></div>`).join("")}<div>
    </div></div>`).join("") || `<p class="small muted">${t("Noch keine Projekte – schreib oben, was Flexano bauen soll.")}</p>`;
}
function projBuild() {
  const w = $("projWish").value.trim(); if (!w) return;
  $("projWish").value = ""; show("chat"); $("input").value = t("Bau mir als Projekt: {w}", { w }); send();
}
async function projPublish(name) {
  const c = await fxChoose(t("Wo soll das Projekt online gehen?"), ["GitHub Pages", "Netlify", t("Abbrechen")]); if (c === null || c === 2) return;
  const where = c === 0 ? "GitHub Pages" : "Netlify";
  show("chat"); $("input").value = t("Stell mein Projekt „{name}“ öffentlich online ({where}).", { name, where }); send();
}
async function projChange(name) {
  const w = await fxPrompt(t("Was soll sich ändern?")); if (!w) return;
  show("chat"); $("input").value = t("Ändere mein Projekt „{name}“: {w}", { name, w }); send();
}
async function projAct(name, action) {
  const r = await api("POST", `/api/projekte/${encodeURIComponent(name)}/${action}`);
  if (r.text) toast(r.text); loadProjekte();
}
async function projLan(name) {
  const r = await api("POST", `/api/projekte/${encodeURIComponent(name)}/link`);
  try { await navigator.clipboard.writeText(r.lan); toast(t("Link kopiert – im WLAN auf dem Handy öffnen")); } catch { await fxPrompt(t("Link fürs Handy (im selben WLAN):"), r.lan, { cancel: null }); }
}
// ---------------- Notizen
let NOTES = [], NOTE_ID = "";
async function loadNotes() { NOTES = (await api("GET", "/api/notizen")).items || []; renderNotes(); loadNotion(); }
async function loadNotion() {
  const r = await api("GET", "/api/notizen/notion");
  $("nnOn").checked = r.enabled; $("nnParent").value = r.parent || ""; $("nnEvery").value = r.interval || 15;
  $("nnToken").placeholder = r.token ? t("gespeichert") : "secret_… / ntn_…";
  $("nnMsg").textContent = r.running ? t("Gleicht gerade ab …") : (r.msg ? fmtTime(r.last) + " · " + r.msg : "");
}
async function notionSave() {
  const body = { enabled: $("nnOn").checked, parent: $("nnParent").value.trim(), interval: Number($("nnEvery").value) || 15 };
  if ($("nnToken").value.trim()) body.token = $("nnToken").value.trim();
  await api("POST", "/api/notizen/notion", body); $("nnToken").value = ""; toast(t("Gespeichert")); loadNotion();
}
async function notionNow() { $("nnMsg").textContent = t("Gleicht gerade ab …"); const r = await api("POST", "/api/notizen/notion/jetzt"); toast(r.msg); loadNotes(); }
function renderNotes() {
  const q = ($("noteSearch").value || "").toLowerCase();
  const ic = { immer: "🧠 " + t("KI kennt sie immer"), bedarf: "🔎 " + t("KI liest sie bei Bedarf"), privat: "🔒 " + t("Privat") };
  $("noteList").innerHTML = NOTES.filter((n) => !q || (n.title + " " + n.text).toLowerCase().includes(q)).map((n) => `<div class="card" style="cursor:pointer" onclick="noteEdit('${n.id}')">
    <div class="row between"><b>${n.pinned ? "📌 " : ""}${esc(n.title)}</b><span class="small muted">${fmtTime(n.updated)}</span></div>
    <div class="small muted" style="margin:4px 0">${ic[n.ki] || ""}${n.notion_id ? " · 🔄 Notion" : ""}</div><div class="small" style="white-space:pre-wrap;max-height:7.5em;overflow:hidden">${esc(n.text.slice(0, 400))}</div></div>`).join("")
    || `<p class="small muted">${t("Noch keine Notizen.")}</p>`;
}
function noteKiChanged() { if ($("noteKi").value === "privat") $("noteNotion").checked = false; }
function noteEdit(id) {
  const n = NOTES.find((x) => x.id === id) || { id: "", title: "", text: "", ki: "bedarf", pinned: false };
  NOTE_ID = n.id; $("noteTitle").value = n.title; $("noteText").value = n.text; $("noteKi").value = n.ki; $("notePin").checked = !!n.pinned; $("noteNotion").checked = n.id ? n.notion !== false : true;
  $("noteDel").classList.toggle("hide", !n.id); $("noteEditor").classList.remove("hide"); $("noteText").focus();
}
async function noteSave() {
  const n = await api("POST", "/api/notizen", { id: NOTE_ID, title: $("noteTitle").value, text: $("noteText").value, ki: $("noteKi").value, pinned: $("notePin").checked, notion: $("noteNotion").checked });
  NOTE_ID = n.id; toast(t("Gespeichert")); loadNotes();
}
async function noteDelete() {
  if (!NOTE_ID || !await fxConfirm(t("Diese Notiz wirklich löschen?"), { danger: true, ok: t("Ja") })) return;
  await api("DELETE", "/api/notizen/" + NOTE_ID); $("noteEditor").classList.add("hide"); NOTE_ID = ""; loadNotes();
}
function noteToTask() { const txt = $("noteText").value.trim(); if (!txt) return; show("plan"); setTimeout(() => { $("taskRaw").value = txt; taskRefine(); }, 300); }

// ---------------- Auftrag aufbereiten & planen
let TASK = null;
function taskInit() {
  if ($("taskDays").childElementCount) return;
  [t("Mo"), t("Di"), t("Mi"), t("Do"), t("Fr"), t("Sa"), t("So")].forEach((d, i) => $("taskDays").insertAdjacentHTML("beforeend", `<label class="row" style="gap:4px"><input type="checkbox" class="taskDay" value="${i + 1}" ${i < 5 ? "checked" : ""}> ${d}</label>`));
  $("taskDate").value = fxIso(new Date()); taskWhenUi();
}
function taskWhenUi() { const w = $("taskWhen").value; document.querySelectorAll("#p-plan .tw").forEach((el) => el.classList.toggle("hide", !el.classList.contains("tw-" + w))); }
async function taskRefine(improve) {
  const text = $("taskRaw").value.trim(); if (!text) { toast(t("Bitte zuerst etwas hineinschreiben.")); return; }
  const answers = improve ? [...document.querySelectorAll(".taskA")].map((el) => ({ q: el.dataset.q, a: el.value })) : [];
  const btn = improve ? $("taskImprove") : $("taskBtn"); btn.disabled = true; const old = btn.textContent; btn.textContent = t("Denke nach …");
  try {
    TASK = await api("POST", "/api/auftrag/aufbereiten", { text: text + (improve && $("taskFinal").value ? "\n\n" + t("Bisheriger Auftrag:") + " " + $("taskFinal").value : ""), antworten: answers, bisher: improve ? TASK : null });
  } finally { btn.disabled = false; btn.textContent = old; }
  $("taskOut").classList.remove("hide");
  $("taskTitle").value = TASK.titel; $("taskUnderstood").textContent = TASK.verstanden; $("taskFinal").value = TASK.auftrag; $("taskOnly").checked = !!TASK.nur_aenderungen;
  $("taskQs").innerHTML = (TASK.fragen || []).map((f, i) => `<label class="f"><span>❓ ${esc(f.frage)}</span>${f.optionen.length
    ? `<select class="taskA" data-q="${esc(f.frage)}"><option value="">${t("– bitte wählen –")}</option>${f.optionen.map((o) => `<option>${esc(o)}</option>`).join("")}</select>`
    : `<input class="taskA" data-q="${esc(f.frage)}" placeholder="${t("Deine Antwort")}">`}</label>`).join("");
  $("taskImprove").classList.toggle("hide", !(TASK.fragen || []).length);
  const z = TASK.zeit || {};
  if (["jetzt", "einmal", "taeglich", "wochentage", "intervall"].includes(z.art)) $("taskWhen").value = z.art;
  if (z.uhrzeit) $("taskTime").value = z.uhrzeit; if (z.datum) $("taskDate").value = z.datum; if (z.minuten) $("taskEvery").value = z.minuten;
  if (Array.isArray(z.tage) && z.tage.length) document.querySelectorAll(".taskDay").forEach((c) => { c.checked = z.tage.map(Number).includes(Number(c.value)); });
  taskWhenUi();
}
async function taskPlan() {
  const zeit = { art: $("taskWhen").value, uhrzeit: $("taskTime").value, datum: $("taskDate").value, minuten: Number($("taskEvery").value),
    tage: [...document.querySelectorAll(".taskDay:checked")].map((c) => Number(c.value)) };
  const r = await api("POST", "/api/auftrag/planen", { titel: $("taskTitle").value, auftrag: $("taskFinal").value, zeit, deliver: $("taskDeliver").value, nur_aenderungen: $("taskOnly").checked });
  toast(r.when === "jetzt" ? t("Gestartet – das Ergebnis kommt als Nachricht") : t("Geplant – nächster Lauf: {t}", { t: fmtTime(r.next_run) }));
  $("taskRaw").value = ""; $("taskOut").classList.add("hide"); TASK = null; loadTaskJobs();
}
async function taskJobDel(id) { if (await fxConfirm(t("Löschen?"), { danger: true, ok: t("Ja") })) { await api("DELETE", "/api/jobs/" + id); loadTaskJobs(); } }
async function loadTaskJobs() {
  const jobs = await api("GET", "/api/jobs");
  $("taskJobs").innerHTML = jobs.map((j) => `<div class="row between" style="border-bottom:1px solid var(--line);padding:6px 0"><div><b>${esc(j.name)}</b>
    <div class="small muted">${esc(j.schedule)} · ${t("nächster Lauf")}: ${j.enabled ? fmtTime(j.next_run) : t("aus")}</div></div>
    <div style="white-space:nowrap"><button class="btn sm" onclick="runJob('${j.id}')">▶</button> <button class="btn sm bad" onclick="taskJobDel('${j.id}')">✕</button></div></div>`).join("")
    || `<p class="small muted">${t("Noch nichts geplant.")}</p>`;
}
// ---------------- Fernseher
async function loadTv() {
  const r = await api("GET", "/api/tv");
  $("tvDev").value = r.device || $("tvDev").value;
  $("tvState").textContent = r.device ? "📺 " + t("Standard-Fernseher: {d}", { d: r.device }) : t("Noch kein Fernseher verbunden.");
  $("tvApps").innerHTML = r.apps.map((a) => `<button class="btn sm" onclick="tvDo({action:'open',target:'${esc(a)}'})">${esc(a)}</button>`).join("");
}
async function tvDo(body) {
  const r = await api("POST", "/api/tv", body);
  if (r.error || !String(r.text).includes("✅")) toast(String(r.text).slice(0, 220)); return r;
}
function tvKey(k) { tvDo({ action: "key", value: k }); }
function tvType() { const x = $("tvText").value; if (x) { tvDo({ action: "text", text: x }); $("tvText").value = ""; } }
async function tvConnect() {
  const ip = $("tvDev").value.trim(); if (!ip) return;
  const r = await tvDo({ action: "connect", target: ip });
  if (String(r.text).includes("✅")) { await tvDo({ action: "default", target: ip }); toast(t("Verbunden")); }
  loadTv();
}
function tvFind() { show("chat"); $("input").value = t("Such im WLAN nach meinem Fire TV und verbinde ihn."); send(); }
// ---------------- 3D-Werkstatt
async function loadM3d() {
  const r = await api("GET", "/api/modelle3d");
  $("m3dMeshy").textContent = r.meshy ? "✨ " + t("Meshy verbunden – für Tiere/Figuren sagen: „mit Meshy“") : "";
  $("m3dList").innerHTML = (r.items || []).map((m) => `<div class="card">
    ${m.preview ? `<img src="/api/modelle3d/${encodeURIComponent(m.name)}/datei/png?t=${m.updated}" alt="" style="width:100%;border-radius:10px;border:1px solid var(--line);margin-bottom:8px;cursor:pointer" onclick="m3dAct('${esc(m.name)}','zeigen')">` : ""}
    <div class="row between"><b>🧊 ${esc(m.title)}</b><span class="small muted">${fmtTime(m.updated)}</span></div>
    <p class="small muted">${m.size ? esc(m.size.join(" × ")) + " mm · " : ""}${m.triangles ? m.triangles + " " + t("Dreiecke") : ""}${m.source === "meshy" ? " · Meshy" : ""}</p>
    <div class="row" style="flex-wrap:wrap;gap:6px">
      <button class="btn sm pri" onclick="m3dAct('${esc(m.name)}','zeigen')">🔄 ${t("Ansehen & drehen")}</button>
      <button class="btn sm" onclick="m3dChange('${esc(m.name)}')">✏️ ${t("Ändern")}</button>
      ${m.files.map((f) => `<a class="btn sm" href="/api/modelle3d/${encodeURIComponent(m.name)}/datei/${f.split(".").pop()}" download>⬇ ${f.split(".").pop().toUpperCase()}</a>`).join("")}
      <button class="btn sm" onclick="m3dAct('${esc(m.name)}','ordner')">📁 ${t("Ordner")}</button>
      ${m.versions ? `<button class="btn sm" onclick="m3dAct('${esc(m.name)}','zurueck')">↩️ ${t("Vorige Version")}</button>` : ""}
    </div></div>`).join("") || `<p class="small muted">${t("Noch keine 3D-Modelle – beschreib oben, was Flexano bauen soll.")}</p>`;
}
function m3dBuild() { const w = $("m3dWish").value.trim(); if (!w) return; $("m3dWish").value = ""; show("chat"); $("input").value = t("Erstelle ein 3D-Modell: ") + w; send(); }
async function m3dChange(name) { const w = await fxPrompt(t("Was soll sich am Modell ändern?")); if (!w) return; show("chat"); $("input").value = t("Ändere mein 3D-Modell „{name}“: {w}", { name, w }); send(); }
async function m3dAct(name, action) {
  const r = await api("POST", `/api/modelle3d/${encodeURIComponent(name)}/${action}`);
  if (action === "zeigen") show("show"); else if (r.text) toast(r.text);
  if (action === "zurueck") loadM3d();
}
// ---------------- GitHub
let GH = { st: null, repo: "", tab: "overview", path: "" };
const ghBadge = (ci) => ci ? `<span class="ghbadge ${ci === "grün" ? "gruen" : ci === "rot" ? "rot" : "laeuft"}">${ci === "grün" ? "✓ CI" : ci === "rot" ? "✗ CI" : "… CI"}</span>` : "";
function ghAsk(kind, x = {}) {
  const r = x.repo || GH.repo;
  const p = {
    explain: t("Erklär mir das GitHub-Repository {r}: wofür es ist, wie es aufgebaut ist und wie man es startet.", { r }),
    sum: t("Fasse GitHub-Issue #{n} in {r} zusammen und schlag einen Lösungsweg vor.", { n: x.n, r }),
    fix: t("Behebe GitHub-Issue #{n} in {r}: lies es, finde die betroffenen Dateien, mach die Änderung mit github change (issue={n}) als Pull Request und sag mir kurz, was du geändert hast.", { n: x.n, r }),
    review: t("Mach ein gründliches Code-Review von Pull Request #{n} in {r}: Fehler, Risiken, Verbesserungen. Frag mich, bevor du das Review auf GitHub abschickst.", { n: x.n, r }),
    ci: t("Warum ist der GitHub-Actions-Lauf {id} in {r} fehlgeschlagen? Erklär die Ursache und schlag die Korrektur vor.", { id: x.id, r }),
    file: t("Erklär mir die Datei {p} im GitHub-Repository {r}.", { p: x.path, r }),
    overview: t("Was liegt bei GitHub für mich an? Was sollte ich zuerst machen?"),
  }[kind];
  show("chat"); $("input").value = p; send();
}
async function loadGithub() {
  GH.st = await api("GET", "/api/github/status");
  $("ghConnect").classList.toggle("hide", GH.st.connected);
  $("ghCliBtn").classList.toggle("hide", !GH.st.cli);
  $("ghMe").innerHTML = GH.st.me && GH.st.me.login ? `<img src="${esc(GH.st.me.avatar)}" style="width:28px;height:28px;border-radius:50%"> <b>${esc(GH.st.me.login)}</b>
    <button class="btn sm" onclick="ghAsk('overview')">🤖 ${t("Was liegt an?")}</button><button class="btn sm ghost" onclick="ghDisconnect()">${t("Trennen")}</button>` : `<span class="small muted">${t("Nicht verbunden – öffentliche Repos gehen trotzdem.")}</span>`;
  if (!GH.repo) ghHome(); else ghOpen(GH.repo, GH.tab);
}
async function ghConnect(cli) {
  await api("POST", "/api/github/connect", cli ? { from_cli: true } : { token: $("ghToken").value.trim() }); $("ghToken").value = ""; toast("🐙 " + t("Verbunden")); loadGithub();
}
async function ghDisconnect() { if (!await fxConfirm(t("GitHub-Verbindung trennen? (Der Schlüssel wird aus Flexano entfernt.)"), { danger: true, ok: t("Ja") })) return; await api("POST", "/api/github/disconnect"); GH.repo = ""; loadGithub(); }
function ghItem(i, repo) {
  const r = repo || i.repo;
  return `<div class="ghi"><div class="t"><a href="${esc(i.url)}" target="_blank">${i.pr ? "🔀" : "●"} #${i.number} ${esc(i.title)}</a>${ghBadge(i.ci)}
    <div class="small muted">${esc(r || "")} · ${esc(i.user || "")}${i.labels && i.labels.length ? " · " + i.labels.map(esc).join(", ") : ""}</div></div>
    <div class="ai">${i.pr ? `<button class="btn sm" onclick="ghAsk('review',{n:${i.number},repo:'${esc(r)}'})">🤖 ${t("Review")}</button>`
      : `<button class="btn sm" onclick="ghAsk('sum',{n:${i.number},repo:'${esc(r)}'})">🤖 ${t("Zusammenfassen")}</button><button class="btn sm" onclick="ghAsk('fix',{n:${i.number},repo:'${esc(r)}'})">🤖 ${t("Beheben")}</button>`}</div></div>`;
}
async function ghHome() {
  GH.repo = ""; $("ghRepo").classList.add("hide"); $("ghHome").classList.remove("hide");
  if (GH.st && GH.st.connected) {
    $("ghFor").innerHTML = `<div class="card"><span class="spin"></span> ${t("Lade …")}</div>`;
    try {
      const o = await api("GET", "/api/github/overview");
      const box = (title, items, empty) => `<div class="card"><b>${title}</b>${items.length ? items.map((i) => ghItem(i)).join("") : `<p class="small muted">${empty}</p>`}</div>`;
      $("ghFor").innerHTML = box("👀 " + t("Warten auf dein Review"), o.reviews, t("Keine Review-Anfragen.")) + box("📌 " + t("Dir zugewiesen"), o.assigned, t("Nichts zugewiesen.")) +
        box("🔀 " + t("Deine offenen Pull Requests"), o.mine, t("Keine offenen PRs.")) +
        `<div class="card"><b>🔔 ${t("Benachrichtigungen")}</b>${o.notifications.map((n) => `<div class="ghi"><div class="t"><a href="${esc(n.url)}" target="_blank">${esc(n.title)}</a><div class="small muted">${esc(n.repo)} · ${esc(n.reason)}</div></div></div>`).join("") || `<p class="small muted">${t("Alles gelesen.")}</p>`}</div>`;
      ghRepoCards(o.repos);
    } catch (e) { $("ghFor").innerHTML = `<div class="card small">${esc(e.message)}</div>`; }
  } else { $("ghFor").innerHTML = `<div class="card small muted">${t("Verbinde GitHub, dann siehst du hier Review-Anfragen, zugewiesene Issues, deine PRs mit Build-Status und Benachrichtigungen.")}</div>`; $("ghRepos").innerHTML = ""; }
}
function ghRepoCards(items) {
  $("ghRepos").innerHTML = items.map((r) => `<div class="card" style="cursor:pointer" onclick="ghOpen('${esc(r.full)}')"><b>${esc(r.full)}</b>${r.private ? " 🔒" : ""}
    <div class="small muted" style="margin:4px 0">${esc(r.desc || "")}</div><div class="small muted">⭐ ${r.stars} · ${esc(r.lang || "")} · ${t("offen")}: ${r.issues}</div></div>`).join("") || `<p class="small muted">${t("Keine Repositories gefunden.")}</p>`;
}
async function ghRepos() { const q = $("ghRepoQ").value.trim(); const r = await api("GET", "/api/github/repos?q=" + encodeURIComponent(q)); ghRepoCards(r.items); }
async function ghOpenLink() {
  const v = $("ghLink").value.trim(); if (!v) return;
  if (/^[\w.-]+\/[\w.-]+$/.test(v)) return ghOpen(v);
  const p = await api("GET", "/api/github/open?url=" + encodeURIComponent(v));
  const repo = p.owner + "/" + p.repo;
  if (p.kind === "issue") { ghAsk("sum", { n: p.number, repo }); return; }
  if (p.kind === "pr") { ghAsk("review", { n: p.number, repo }); return; }
  if (p.kind === "run") { ghAsk("ci", { id: p.run, repo }); return; }
  GH.path = p.kind === "file" ? p.path : ""; ghOpen(repo, p.kind === "file" ? "files" : "overview");
}
async function ghOpen(repo, tab = "overview") {
  GH.repo = repo; GH.tab = tab; $("ghHome").classList.add("hide"); $("ghRepo").classList.remove("hide"); $("ghRepoName").textContent = repo;
  const tabs = [["overview", t("Übersicht")], ["files", t("Dateien")], ["issues", "Issues"], ["prs", "Pull Requests"], ["runs", "Actions"], ["releases", "Releases"]];
  $("ghTabs").innerHTML = tabs.map(([k, l]) => `<button class="${k === tab ? "on" : ""}" onclick="ghOpen('${esc(repo)}','${k}')">${l}</button>`).join("");
  const B = $("ghBody"); B.innerHTML = `<span class="spin"></span>`;
  const [o, r] = repo.split("/"), base = `/api/github/repo/${encodeURIComponent(o)}/${encodeURIComponent(r)}`;
  try {
    if (tab === "overview") {
      const d = await api("GET", base);
      B.innerHTML = `<div class="card"><div class="small muted">${esc(d.desc)}</div><p class="small">⭐ ${d.stars} · Forks ${d.forks} · ${t("offen")} ${d.issues} · ${t("Branch")} ${esc(d.branch)} · ${d.langs.map(esc).join(", ")}</p>
        <a class="btn sm" href="${esc(d.url)}" target="_blank">↗ GitHub</a></div><div class="grid2" style="margin-top:12px"><div class="card"><b>${t("Letzte Commits")}</b>${d.commits.map((c) => `<div class="ghi"><div class="t"><code>${esc(c.sha)}</code> ${esc(c.msg)}<div class="small muted">${esc(c.who || "")}</div></div></div>`).join("")}</div>
        <div class="card"><b>README</b><div style="max-height:420px;overflow:auto;margin-top:6px">${md((d.readme || t("(keine README)")).replace(/!\[[^\]]*\]\((?!https:)[^)]*\)/g, ""))}</div></div></div>`;
    } else if (tab === "files") {
      const d = await api("GET", `${base}/files?path=${encodeURIComponent(GH.path || "")}`);
      const up = GH.path ? `<div class="ghi"><a href="#" onclick="event.preventDefault();GH.path='${esc(GH.path.split("/").slice(0, -1).join("/"))}';ghOpen(GH.repo,'files')">⬆ ..</a></div>` : "";
      if (d.items) B.innerHTML = `<div class="card"><b>/${esc(d.dir === "/" ? "" : d.dir)}</b>${up}${d.items.map((f) => `<div class="ghi"><a href="#" onclick="event.preventDefault();GH.path='${esc(f.path)}';ghOpen(GH.repo,'files')">${f.type === "dir" ? "📁" : "📄"} ${esc(f.name)}</a></div>`).join("")}</div>`;
      else B.innerHTML = `<div class="card"><div class="row"><b style="flex:1">${esc(d.file)}</b>${up.replace("ghi", "")}<button class="btn sm" onclick="ghAsk('file',{path:'${esc(d.file)}'})">🤖 ${t("Erklären")}</button></div>${d.binary ? `<p class="small muted">${t("Binärdatei")}</p>` : `<pre>${esc(d.text)}</pre>`}</div>`;
    } else if (tab === "issues" || tab === "prs") {
      const d = await api("GET", `${base}/${tab}`);
      B.innerHTML = `<div class="card">${d.items.map((i) => ghItem(i, repo)).join("") || `<p class="small muted">${t("Nichts offen.")}</p>`}</div>`;
    } else if (tab === "runs") {
      const d = await api("GET", `${base}/runs`);
      B.innerHTML = `<div class="card">${d.items.map((x) => `<div class="ghi"><div class="t"><a href="${esc(x.url)}" target="_blank">${x.result === "success" ? "✅" : x.result === "failure" ? "❌" : "⏳"} ${esc(x.name || "")}: ${esc(x.title || "")}</a><div class="small muted">${esc(x.branch || "")} · ${fmtTime(Date.parse(x.date) / 1000)}</div></div>
        ${x.result === "failure" ? `<div class="ai"><button class="btn sm" onclick="ghAsk('ci',{id:${x.id}})">🤖 ${t("Warum rot?")}</button></div>` : ""}</div>`).join("") || `<p class="small muted">${t("Keine Läufe.")}</p>`}</div>`;
    } else if (tab === "releases") {
      const d = await api("GET", `${base}/releases`);
      B.innerHTML = `<div class="card">${d.items.map((x) => `<div class="ghi"><div class="t"><a href="${esc(x.url)}" target="_blank">🏷 ${esc(x.tag)} ${esc(x.name || "")}</a><div class="small muted">${x.assets.map(esc).join(", ")}</div></div></div>`).join("") || `<p class="small muted">${t("Keine Releases.")}</p>`}</div>`;
    }
  } catch (e) { B.innerHTML = `<div class="card small">${esc(e.message)}</div>`; }
}
async function loadPlan() {
  PLANDATA = await api("GET", "/api/plan");
  const s = PLANDATA.settings || {};
  $("ruleText").value = PLANDATA.rules || "";
  $("planText").value = PLANDATA.plan || "";
  $("planOn").checked = !!s.enabled;
  $("planSource").value = s.source || "lokal";
  $("planApp").innerHTML = (PLANDATA.apps || []).map((a) => `<option ${a === s.app ? "selected" : ""}>${esc(a)}</option>`).join("") || `<option value="">${t("– erst unter Apps verbinden –")}</option>`;
  $("planWhere").value = s.where || "";
  $("planInterval").value = s.interval || 30;
  $("planNotify").value = s.notify || "kritisch";
  $("planCheckOff").checked = !!s.check_off;
  $("planQuietFrom").value = s.quiet_from ?? 22; $("planQuietTo").value = s.quiet_to ?? 7;
  planSourceUi();
  const st = PLANDATA.state || {};
  $("planLog").innerHTML = (st.log || []).map((l) => `<div style="border-bottom:1px solid var(--line);padding:6px 0">
    <div class="small muted">${fmtTime(l.ts)} · ${{ kritisch: "🚨 " + t("kritisch"), wichtig: "❗ " + t("wichtig"), info: "📋 " + t("Info"), nein: "✓ " + t("still") }[l.level] || l.level}</div>
    ${l.done.length ? `<div class="small">✅ ${l.done.map(esc).join(" · ")}</div>` : ""}${l.open.length ? `<div class="small muted">⏳ ${l.open.map(esc).join(" · ")}</div>` : ""}
    ${l.msg ? `<div class="small">${esc(l.msg)}</div>` : ""}</div>`).join("") || `<p class="small muted">${t("Noch nichts – schalte den Plan ein oder drück „Jetzt prüfen“.")}</p>`;
  $("planRunning").classList.toggle("hide", !PLANDATA.running);
  taskInit(); loadTaskJobs();
}
function planSourceUi() {
  const src = $("planSource").value;
  $("planAppRow").classList.toggle("hide", src !== "app");
  $("planWhereRow").classList.toggle("hide", src === "lokal");
  $("planWhere").placeholder = { app: t("Welche Seite? z. B. „Arbeitsplan“ oder ein Link zur Notion-Seite"), datei: t("Pfad zur Datei, z. B. C:\\Users\\DU\\plan.md"), url: "https://…" }[src] || "";
  $("planTextBox").classList.toggle("hide", src !== "lokal");
}
async function savePlan(silent) {
  await api("POST", "/api/plan", { rules: $("ruleText").value, plan: $("planText").value, settings: {
    enabled: $("planOn").checked, source: $("planSource").value, app: $("planApp").value, where: $("planWhere").value.trim(),
    interval: +$("planInterval").value || 30, notify: $("planNotify").value, check_off: $("planCheckOff").checked,
    quiet_from: +$("planQuietFrom").value, quiet_to: +$("planQuietTo").value } });
  if (!silent) toast("✅ " + t("Gespeichert – gilt ab sofort"));
}
async function planNow(btn) {
  await savePlan(true); btn.disabled = true;
  try { await api("POST", "/api/plan/jetzt"); toast("📋 " + t("Flexano schaut jetzt in den Plan …"), 5000); } catch (e) { toast("⚠️ " + e.message); }
  setTimeout(() => { btn.disabled = false; loadPlan(); }, 6000);
}
