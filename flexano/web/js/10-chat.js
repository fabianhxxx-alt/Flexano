// Flexano Dashboard – Teil: Chat, Formulare, Regler, Modelle & Keys, Browser, Anzeige, Rückfragen, Chats & Projekte
// Alle Teile werden in Reihenfolge (app.js, dann js/*.js nach Namen) zu EINEM Skript zusammengesetzt –
// gemeinsame Namen (S, $, t, api …) kommen aus app.js.

// ================================================================ CHAT
async function loadSessions() { SESSIONS = await api("GET", `/api/sessions?archived=${ARCHIVE ? 1 : 0}${PROJ && !ARCHIVE ? "&project=" + PROJ : ""}`); renderSessions(); }
const SRC_ICON = { telegram: "✈️", zeitplan: "⏰", subagent: "🤖", terminal: "⌨️", "auslöser": "⚡", discord: "🎮", slack: "💼", matrix: "🟩", email: "✉️", ntfy: "🔔", signal: "🔵" };
function renderSessions() {
  const list = SESSIONS.filter((s) => s.source !== "subagent" && s.source !== "helper");
  $("sessionList").innerHTML = list.map((s) => `<div class="s ${s.id === SID ? "on" : ""}" onclick="openSession('${s.id}')" oncontextmenu="event.preventDefault();sessMenu(event,'${s.id}')">
    ${s.pinned ? `<span class="pinI">${ic("pin", "ic sm")}</span>` : ""}${SRC_ICON[s.source] ? `<span class="small">${SRC_ICON[s.source]}</span>` : ""}<span class="t" title="${esc(s.title)}">${esc(s.title)}</span>
    ${s.project && !PROJ ? `<span class="dot" title="${esc((PROJECTS.find((p) => p.id === s.project) || {}).name || "")}" style="background:${(PROJECTS.find((p) => p.id === s.project) || {}).color || "var(--accent)"}"></span>` : ""}
    <span class="x" onclick="event.stopPropagation();sessMenu(event,'${s.id}')">${ic("ellipsis-vertical", "ic sm")}</span></div>`).join("") || `<p class="muted small">${ARCHIVE ? t("Archiv ist leer.") : PROJ ? t("Noch kein Chat in diesem Projekt – oben „Chat im Projekt“.") : t("Noch keine Gespräche.")}</p>`;
}
async function filterSessions(v) {
  if (v.length < 3) return renderSessions();
  const hits = await api("GET", "/api/search?q=" + encodeURIComponent(v)); const ids = new Set(hits.map((h) => h.session_id));
  $("sessionList").innerHTML = SESSIONS.filter((s) => ids.has(s.id) || (s.title || "").toLowerCase().includes(v.toLowerCase()))
    .map((s) => `<div class="s" onclick="openSession('${s.id}')"><span class="t">${esc(s.title)}</span></div>`).join("") || `<p class="muted small">${t("Nichts gefunden.")}</p>`;
}
async function delSession(id) { if (!await fxConfirm(t("Gespräch löschen?"), { danger: true, ok: t("Ja") })) return; await api("DELETE", "/api/sessions/" + id); if (id === SID) newChat(); loadSessions(); }
function newChat() { SID = null; CHATLOG = []; renderEmpty(); renderSessions(); $("chatTitle").textContent = t("Neues Gespräch"); $("input").focus(); }
function renderEmpty() {
  $("msgs").innerHTML = `<div class="empty"><img src="/icon.svg" alt="" style="width:76px;height:76px;border-radius:20px;box-shadow:0 14px 34px -12px #1fb3cf99"><h2>${get("general.user_name") ? t("Hallo {name}!", { name: esc(get("general.user_name")) }) : t("Hallo!")}</h2>
  <p>${t("Ich bin {name}. Ich bediene deinen PC, suche im Internet, schreibe Code, verstehe Bilder und Dokumente, merke mir Dinge, plane Aufgaben – und lerne dazu.", { name: esc(get("general.name")) })}</p>
  <div class="chips">${[t("Was kannst du alles?"), t("Wie wird das Wetter morgen bei mir?"), t("Mal mir ein Bild von einem Fuchs im Weltall"), t("Erinnere mich jeden Abend um 22 Uhr ans Handy-Laden"),
    t("Fass die neuesten KI-News zusammen"), t("Bau dir ein Werkzeug, das Wechselkurse abruft")].map((c) => `<span class="chip" onclick="quick(this)">${esc(c)}</span>`).join("")}</div></div>`;
}
function quick(el) { $("input").value = el.textContent; send(); }
async function openSession(id) {
  SID = id; CHATLOG = []; renderSessions(); $("chatTitle").textContent = (SESSIONS.find((x) => x.id === id) || {}).title || t("Gespräch");
  const msgs = await api("GET", "/api/sessions/" + id);
  $("msgs").innerHTML = "";
  for (const m of msgs) {
    if (m.role === "user") addUser(m.content);
    else { const el = addAssistant(); setAnswer(el, m.content); finishTrace(el, m.meta); setModel(el, m.meta?.model, m.meta?.helpers); }
  }
  scroll();
}
function scroll() { const b = $("msgs"); b.scrollTop = b.scrollHeight; }
function addUser(text, thumbs = [], files = []) {
  if ($("msgs").querySelector(".empty")) $("msgs").innerHTML = "";
  CHATLOG.push({ role: "Du", text });
  const d = document.createElement("div"); d.className = "msg u";
  d.innerHTML = `<div class="av">${ic("user")}</div><div class="body">${thumbs.length ? `<div class="thumbs">${thumbs.map((t) => `<img src="${t}">`).join("")}</div>` : ""}${files.length ? `<div style="text-align:right">${files.map((f) => `<span class="att"><span class="aic">${ic(ATT_IC[f.kind] || "file-text")}</span><span class="an">${esc(f.name)}</span></span>`).join("")}</div>` : ""}${text ? `<div class="bubble">${esc(text)}</div>` : ""}</div>`;
  $("msgs").appendChild(d); scroll();
}
function addAssistant() {
  const d = document.createElement("div"); d.className = "msg a";
  d.innerHTML = `<div class="av" style="background:linear-gradient(145deg,#3a4955,#1f2a33);padding:0"><img src="/icon.svg" alt="" style="width:100%;height:100%;border-radius:inherit"></div><div class="body"><div class="work hide"><span class="wdots"><i></i><i></i><i></i><i></i></span><span class="wtxt">${t("Denkt nach …")}</span><span class="wtime"></span><span class="wacc"></span></div>
    <details class="cons hide" ${get("chat.live") !== false ? "open" : ""}><summary><span class="ctitle">${ic("command", "ic sm")} ${t("Live: Terminal & PC")}</span><span class="cacc"></span></summary><div class="consbody"></div></details><details class="trace" style="display:none" ${get("chat.show_details") ? "open" : ""}><summary><span class="spin"></span><span class="sumtxt">${t("Arbeite…")}</span></summary><div class="evs"></div></details><div class="cl"></div><div class="prog"></div><div class="appr"></div><div class="imgs"></div><div class="md"></div><div class="mdl"></div>
    <div class="acts"><button onclick="copyMsg(this)">${ic("copy", "ic sm")} ${t("Kopieren")}</button><button onclick="speakMsg(this)">${ic("volume-2", "ic sm")} ${t("Vorlesen")}</button><button onclick="retry()">${ic("rotate-ccw", "ic sm")} ${t("Nochmal")}</button></div></div>`;
  $("msgs").appendChild(d); scroll(); return d;
}
// Welches Modell hat geantwortet? (klein unter der Antwort)
function setModel(el, ref, helpers, live = false) {
  const m = el.querySelector(".mdl"); if (!m || get("chat.show_model") === false || !ref) return;
  const hl = (helpers || []).filter((h) => h !== ref);
  m.innerHTML = `${ic("cpu", "ic sm")} ${live ? t("denkt mit") + " " : ""}${esc(prettyModel(ref))}${hl.length ? ` <span class="muted">${t("+ {n} Helfer", { n: hl.length })}</span>` : ""}`;
  m.title = (live ? t("Arbeitet gerade mit:") : t("Antwort von:")) + " " + ref + (hl.length ? "\n" + t("Helfer (Plan, Prüfen …):") + " " + hl.join(", ") : "");
  m.classList.toggle("live", live);
}
function setAnswer(el, text) { el.querySelector(".md").innerHTML = md(text); el.dataset.text = text; CHATLOG.push({ role: get("general.name") || "Flexano", text }); }
function copyMsg(b) { navigator.clipboard.writeText(b.closest(".msg").dataset.text || ""); toast(t("Kopiert")); }
function speakMsg(b) { speak(b.closest(".msg").dataset.text || ""); }
function retry() { const last = [...CHATLOG].reverse().find((m) => m.role === "Du"); if (last) { $("input").value = last.text; send(); } }
function finishTrace(el, meta) {
  const tr = el.querySelector(".trace");
  if (meta && (meta.steps?.length || meta.tools?.length)) {
    tr.style.display = ""; tr.querySelector(".spin")?.remove();
    tr.querySelector(".sumtxt").textContent = `${meta.steps?.length ? t("{n} Schritte", { n: meta.steps.length }) + " · " : ""}${t("{n} Werkzeug-Aufrufe", { n: meta.tools?.length || 0 })} · ${t("Regler {n}", { n: meta.level ?? "" })}`;
    tr.querySelector(".evs").innerHTML = (meta.steps || []).map((s, i) => `<div class="ev ${s.ok ? "ok" : "bad"}"><span class="k">${s.ok ? "✓" : "✗"} ${t("Schritt {n}", { n: i + 1 })}</span> ${esc(s.goal)} <span class="muted">(${s.tries}× · ${esc(s.model)})</span></div>`).join("")
      + (meta.tools?.length ? `<div class="ev tool"><span class="k">${t("Werkzeuge:")}</span> ${esc(meta.tools.join(", "))}</div>` : "");
  }
}
function addEv(el, cls, k, text) {
  const tr = el.querySelector(".trace"); tr.style.display = "";
  const d = document.createElement("div"); d.className = "ev " + cls; d.innerHTML = `<span class="k">${k}</span> ${esc(text)}`;
  tr.querySelector(".evs").appendChild(d); tr.querySelector(".sumtxt").textContent = (k + " " + String(text)).slice(0, 110); scroll();
}
$("input").addEventListener("keydown", (e) => { if (cmdKey(e)) return; if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); send(); } });
$("input").addEventListener("input", () => cmdMenu());
$("input").addEventListener("input", (e) => { e.target.style.height = "auto"; e.target.style.height = Math.min(e.target.scrollHeight, 240) + "px"; });
$("input").addEventListener("paste", (e) => { const f = [...(e.clipboardData?.files || [])]; if (f.length) { e.preventDefault(); addFiles(f); } });
["dragenter", "dragover"].forEach((t) => $("chatPane").addEventListener(t, (e) => { e.preventDefault(); $("drop").style.display = "grid"; }));
["dragleave", "drop"].forEach((t) => $("drop").addEventListener(t, (e) => { e.preventDefault(); $("drop").style.display = "none"; if (t === "drop") addFiles(e.dataTransfer.files); }));

const ATT_IC = { image: "image", video: "film", audio: "music", file: "file-text", model3d: "box" };
const EXT3D = /\.(glb|gltf|obj|stl|ply|fbx|3mf|dae)$/i;
// „+ → Erstellen“: die nächste Nachricht bekommt einen klaren Auftrag vorangestellt
const MODES = {
  bild: ["🖼️", "Bild erstellen", "Erstelle ein Bild: "], "3d": ["🧊", "3D-Modell erstellen", "Erstelle ein 3D-Modell: "],
  projekt: ["🎮", "Webseite, App oder Spiel", "Bau mir als Projekt: "], musik: ["🎵", "Musik erstellen", "Erstelle Musik: "],
  video: ["🎬", "Video erstellen", "Erstelle ein Video: "], recherche: ["🔭", "Gründliche Recherche", "Recherchiere gründlich: "],
  funktion: ["🪄", "Neue Flexano-Funktion", "Bau Flexano eine neue Funktion: "], auftrag: ["⏰", "Auftrag planen", ""],
  bearbeiten: ["🖌️", "Bearbeiten", "Bearbeite die angehängte Datei: "],
};
const MODE_KIND = { bild: "image", musik: "music", video: "video", "3d": "model3d" };
let STUDIO = null;
async function studioData() { if (!STUDIO) STUDIO = await api("GET", "/api/studio"); return STUDIO; }
let MODE = "";
function setMode(m) {
  document.querySelectorAll(".pop").forEach((p) => p.classList.remove("open"));
  if (m === "auftrag") { show("plan"); setTimeout(() => $("taskRaw").focus(), 300); return; }
  MODE = MODE === m ? "" : m;
  const x = MODES[MODE];
  $("modeChip").classList.toggle("hide", !x);
  $("modeChip").innerHTML = x ? `${x[0]} ${t(x[1])} <span id="modeEngW"></span> <button title="${t("Aus")}" onclick="setMode('${MODE}')">${ic("x", "ic sm")}</button>` : "";
  $("input").focus();
  const kind = MODE_KIND[MODE];
  if (kind) studioData().then((st) => {  // „diesmal mit …“: nur für diese eine Nachricht
    const es = (st.engines[kind] || []).filter((e) => e.ready);
    $("modeEngW").innerHTML = `<select id="modeEng" style="width:auto;padding:1px 6px;font-size:12px" onchange="modeEngUi()"><option value="">${t("Standard")}</option>${es.map((e) => `<option value="${e.id}">${t("diesmal:")} ${esc(e.label)}</option>`).join("")}</select>
      <select id="modeModel" class="hide" style="width:auto;padding:1px 6px;font-size:12px"><option value="">${t("Text-Modell: Standard")}</option>${st.models.map((m) => `<option>${esc(m)}</option>`).join("")}</select>`;
  });
}
function modeEngUi() { const v = $("modeEng").value; $("modeModel").classList.toggle("hide", !["text_ki", "lokal", "code"].includes(v)); }
function modeExtra() {
  const e = $("modeEng")?.value, m = $("modeModel") && !$("modeModel").classList.contains("hide") ? $("modeModel").value : "";
  const key = MODE === "3d" ? "mode" : "provider";
  return (e ? ` [${key}=${e}]` : "") + (m ? ` [model=${m}]` : "");
}
async function addFiles(files) {
  for (const f of files) {
    const kind = EXT3D.test(f.name) ? "model3d" : f.type.startsWith("image/") && f.size < 8e6 ? "image" : f.type.startsWith("video/") ? "video" : f.type.startsWith("audio/") ? "audio" : "file";
    if (kind === "image") {
      const url = await new Promise((r) => { const fr = new FileReader(); fr.onload = () => r(fr.result); fr.readAsDataURL(f); });
      ATTACH.push({ kind, name: f.name, mime: f.type, data: url.split(",")[1], preview: url });
      drawAttach(); continue;
    }
    const tmp = { kind, name: f.name, path: "", uploading: true }; ATTACH.push(tmp); drawAttach();
    try { const fd = new FormData(); fd.append("file", f); const r = await api("POST", "/api/upload", fd); tmp.path = r.path; }
    catch (e) { ATTACH.splice(ATTACH.indexOf(tmp), 1); toast(t("Hochladen ging nicht:") + " " + f.name); }
    tmp.uploading = false; drawAttach();
  }
}
function drawAttach() {
  $("attach").innerHTML = ATTACH.map((a, i) => `<span class="att">${a.kind === "image" ? `<img src="${a.preview}">` : `<span class="aic">${a.uploading ? '<span class="spin"></span>' : ic(ATT_IC[a.kind])}</span>`}
    <span class="an" title="${esc(a.name)}">${esc(a.name)}<br><small class="muted">${{ image: t("Bild"), video: t("Video"), audio: t("Audio"), file: t("Datei"), model3d: t("3D-Modell") }[a.kind]}${a.uploading ? " · " + t("lädt …") : ""}</small></span>
    <span class="ax" onclick="ATTACH.splice(${i},1);drawAttach()">${ic("x", "ic sm")}</span></span>`).join("");
}
function toggleIncog() { INCOG = !INCOG; $("incogBtn").classList.toggle("on", INCOG); $("incogBar").style.display = INCOG ? "block" : "none"; if (INCOG) newChat(); toast(INCOG ? "🕶 " + t("Inkognito an") : t("Inkognito aus")); }
function toggleSpeak() { SPEAK = !SPEAK; $("speakBtn").classList.toggle("on", SPEAK); try { localStorage.setItem("flexano-speak", SPEAK ? "1" : "0"); } catch (e) {} if (!SPEAK) { speechSynthesis.cancel(); NATIVE_TTS?.stop(); } }
function speak(text) { if (!VOPT) api("GET", "/api/voice/options").then((o) => { VOPT = o; say(text); }); else say(text); }
let REC = null, RECCANCEL = false, RECT = null, RECA = null;
async function toggleMic(cancel) {
  if (REC) { RECCANCEL = !!cancel; REC.stop(); return; }
  if (cancel) return;
  try {
    const stream = await getMic({ audio: true });
    const chunks = []; REC = new MediaRecorder(stream); RECCANCEL = false;
    const t0 = Date.now(); $("recBar").classList.add("on"); $("micBtn").classList.add("on"); $("micBtn").innerHTML = ic("square", "ic sm");
    try {  // Pegel-Anzeige
      const ac = new AudioContext(), an = ac.createAnalyser(); an.fftSize = 64; ac.createMediaStreamSource(stream).connect(an); RECA = ac;
      const bars = [...document.querySelectorAll("#recWave i")], buf = new Uint8Array(an.frequencyBinCount);
      RECT = setInterval(() => { an.getByteFrequencyData(buf); bars.forEach((b, i) => (b.style.height = 3 + (buf[i + 2] || 0) / 255 * 15 + "px")); const s = Math.floor((Date.now() - t0) / 1000); $("recTime").textContent = `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`; }, 80);
    } catch (e) {}
    REC.ondataavailable = (e) => chunks.push(e.data);
    REC.onstop = async () => {
      stream.getTracks().forEach((t) => t.stop()); REC = null; clearInterval(RECT); try { RECA?.close(); } catch (e) {}
      $("recBar").classList.remove("on"); $("micBtn").classList.remove("on"); $("micBtn").innerHTML = ic("mic");
      if (RECCANCEL) return toast(t("Aufnahme verworfen"));
      const fd = new FormData(); fd.append("file", new Blob(chunks, { type: "audio/webm" }), "sprache.webm");
      $("input").placeholder = t("Erkenne Sprache …");
      try {
        const r = await api("POST", "/api/transcribe", fd);
        $("input").value = ($("input").value + " " + r.text).trim(); $("input").dispatchEvent(new Event("input"));
        if (get("chat.voice_autosend") && r.text.trim()) send(); else $("input").focus();
      } catch (e) {} finally { inputHint(t("Schreib Flexano eine Nachricht …"), t("Nachricht an Flexano …")); }
    };
    REC.start();
  } catch (e) { toast(t("Kein Mikrofon-Zugriff:") + " " + e.message); }
}
function exportChat() {
  if (!CHATLOG.length) return toast(t("Noch nichts zum Exportieren."));
  const txt = `# ${t("Gespräch mit {name}", { name: get("general.name") })} – ${new Date().toLocaleString(LOC)}\n\n` + CHATLOG.map((m) => `**${m.role === "Du" ? t("Du") : m.role}:**\n${m.text}\n`).join("\n");
  const a = document.createElement("a"); a.href = URL.createObjectURL(new Blob([txt], { type: "text/markdown" })); a.download = "flexano-gespraech.md"; a.click();
}

let QUEUE = [];
function queueDraw() {
  $("queued").innerHTML = QUEUE.map((q) => `<div class="${q.state === "done" ? "done" : ""}">${ic(q.state === "done" ? "circle-check" : q.state === "wait" ? "clock" : "loader-circle", "ic sm")}<span>${esc(q.text)}</span>
    <small class="muted">${{ sent: t("wird eingebaut …"), done: t("eingebaut"), wait: t("wird danach gesendet") }[q.state]}</small></div>`).join("");
}
async function send(override) {
  let text = (override ?? $("input").value).trim();
  cmdHide();
  const cm = text.match(/^\/([a-zäöü]+)(?:\s+([\s\S]*))?$/i);
  if (cm && !/^(btw|nebenbei|nf)$/i.test(cm[1]) && await runDashCmd(cm[1].toLowerCase(), (cm[2] || "").trim())) { $("input").value = ""; return; }
  const btw = text.match(/^\/(btw|nebenbei|nf)\s+([\s\S]+)/i);
  if (btw) {  // Nebenfrage: schnelle Antwort, wird nicht gespeichert, stört die laufende Arbeit nicht
    $("input").value = ""; const d = document.createElement("div"); d.className = "progress-msg say"; d.style.marginLeft = "auto"; d.innerHTML = `<b>${t("Nebenfrage:")}</b> ${esc(btw[2])}<div class="small muted"><span class="spin"></span></div>`;
    $("msgs").appendChild(d); scroll();
    try { const r = await api("POST", "/api/chat/btw", { session_id: SID, message: btw[2] }); d.innerHTML = `<b>${t("Nebenfrage:")}</b> ${esc(btw[2])}<div style="margin-top:6px">${md(r.text)}</div><div class="small muted">${t("nicht gespeichert")} · ${esc(prettyModel(r.model))}</div>`; } catch (e) { d.remove(); }
    scroll(); return;
  }
  if (RUNNING) {  // während Flexano arbeitet: Nachricht wird eingebaut
    if (!text) return;
    $("input").value = ""; $("input").style.height = "auto";
    const q = { text, state: "sent" }; QUEUE.push(q); queueDraw();
    const r = await api("POST", "/api/chat/steer", { session_id: SID, message: text }).catch(() => ({ ok: false }));
    if (!r.ok) { q.state = "wait"; queueDraw(); }
    return;
  }
  if (!text && !ATTACH.length) return;
  if (ATTACH.some((a) => a.uploading)) return toast(t("Moment – Anhang lädt noch hoch …"));
  if (MODE && MODES[MODE] && text) { const ex = modeExtra(); text = t(MODES[MODE][2]).replace(/: $/, ex + ": ") + text; setMode(MODE); }
  const images = ATTACH.filter((a) => a.kind === "image");
  const files = ATTACH.filter((a) => a.kind !== "image" && a.path).map((a) => ({ path: a.path, name: a.name, kind: a.kind }));
  ATTACH = []; drawAttach();
  if (override === undefined) { $("input").value = ""; $("input").style.height = "auto"; }
  addUser(text, images.map((i) => i.preview), files);
  if ($("chatTitle").textContent === t("Neues Gespräch") && text) $("chatTitle").textContent = text.split("\n")[0].slice(0, 60);
  const el = addAssistant(); workStart(el);
  RUNNING = true; $("sendBtn").style.display = "none"; $("stopBtn").style.display = ""; inputHint(t("Noch etwas ergänzen? Einfach schreiben – Flexano baut es ein …"), t("Noch etwas ergänzen …"));
  let finalText = "", pending = [], finalModel = [];
  const wantPush = PUSHNEXT; if (PUSHNEXT) { PUSHNEXT = false; setTimeout(drawPushBtn, 0); }
  try {
    const r = await fetch("/api/chat", { method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ message: text, session_id: SID, regler: +$("chatRegler").value, agent: $("chatAgent").value, incognito: INCOG, push: wantPush,
        strength: curStrength(), files, project: PROJ || "", images: images.map((i) => ({ mime: i.mime, data: i.data })) }) });
    if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail || r.status);
    const reader = r.body.getReader(); const dec = new TextDecoder(); let buf = "";
    while (true) {
      const { value, done } = await reader.read(); if (done) break;
      buf += dec.decode(value, { stream: true }); let i;
      while ((i = buf.indexOf("\n\n")) >= 0) {
        const chunk = buf.slice(0, i); buf = buf.slice(i + 2);
        const line = chunk.split("\n").find((l) => l.startsWith("data: ")); if (!line) continue;
        const ev = JSON.parse(line.slice(6)); handleEv(el, ev);
        if (ev.type === "final" && !ev.depth) { finalText = ev.text; pending = ev.pending || []; finalModel = [ev.model, ev.helpers]; }
        if (ev.type === "model" && !ev.depth) setModel(el, ev.model, [], true);
      }
    }
  } catch (e) { finalText = "⚠️ " + e.message; }
  workEnd(el);
  setAnswer(el, finalText); if (finalModel[0]) setModel(el, finalModel[0], finalModel[1]); else el.querySelector(".mdl").innerHTML = "";
  const tr = el.querySelector(".trace"); tr.querySelector(".spin")?.remove();
  if (tr.style.display !== "none") tr.querySelector(".sumtxt").textContent = t("Arbeitsschritte anzeigen ({n})", { n: tr.querySelectorAll(".ev").length });
  el.querySelector(".appr").innerHTML = "";
  document.querySelectorAll(".bwmini.live").forEach((x) => { x.classList.remove("live"); x.querySelector("span").textContent = "🌐 " + t("Browser"); });
  RUNNING = false; $("sendBtn").style.display = ""; $("stopBtn").style.display = "none"; inputHint(t("Schreib Flexano eine Nachricht …"), t("Nachricht an Flexano …"));
  el.querySelectorAll(".checklist .it.run").forEach((x) => x.classList.remove("run"));
  // Was während der Arbeit geschrieben, aber nicht mehr eingebaut wurde → jetzt automatisch senden
  const later = [...pending, ...QUEUE.filter((q) => q.state === "wait").map((q) => q.text)].filter((v, i, a) => a.indexOf(v) === i);
  QUEUE = QUEUE.filter((q) => q.state === "sent"); setTimeout(() => { QUEUE = []; queueDraw(); }, 2500); queueDraw();
  if (later.length && get("chat.autosend_queued") !== false) setTimeout(() => send(later.join("\n")), 600);
  else if (later.length) { $("input").value = later.join("\n"); }
  if (SPEAK) speak(finalText);
  if (INCOG) SID = null;
  scroll(); loadSessions();
}
function handleEv(el, ev) {
  const pre = ev.depth ? `🤖${"›".repeat(ev.depth)} ` : "";
  workEv(el, ev);
  switch (ev.type) {
    case "session": if (!INCOG) SID = ev.session; break;
    case "start": addEv(el, "", pre + "▶ " + t("Start"), `${t("Regler {n}:", { n: ev.level })} ${ev.level_text}${ev.strength_label ? " · " + t("Stärke {name}", { name: ev.strength_label }) : ""}${ev.worker?.length ? " · " + ev.worker[0] : ""}`); break;
    case "status": addEv(el, "", pre + "•", ev.text); break;
    case "plan": addEv(el, "", pre + "📋 " + t("Plan"), "\n" + ev.steps.map((s, i) => `${i + 1}. ${s.goal}`).join("\n"));
      if (!ev.depth && get("chat.checklist") !== false) {
        el.querySelector(".cl").innerHTML = `<div class="checklist"><div class="ch">${ic("list-checks", "ic sm")} <span class="cnt">${t("{a} von {b} erledigt", { a: 0, b: ev.steps.length })}</span><span class="bar2"><i style="width:0%"></i></span></div>
          ${ev.steps.map((s, i) => `<div class="it" data-i="${i}"><span class="st"></span><span class="tx">${esc(s.goal)}</span></div>`).join("")}</div>`; scroll();
      }
      break;
    case "step": if (!ev.depth) {
        const it = el.querySelector(`.checklist .it[data-i="${ev.index}"]`);
        if (it) {
          it.classList.remove("run"); if (ev.state === "start") it.classList.add("run"); else { it.classList.add(ev.ok ? "done" : "fail"); it.querySelector(".st").innerHTML = ic(ev.ok ? "check" : "x"); }
          const all = el.querySelectorAll(".checklist .it").length, dn = el.querySelectorAll(".checklist .it.done,.checklist .it.fail").length;
          el.querySelector(".checklist .cnt").textContent = t("{a} von {b} erledigt", { a: dn, b: all }); el.querySelector(".checklist .bar2 i").style.width = (dn / all) * 100 + "%";
        }
      }
      addEv(el, ev.state === "done" ? (ev.ok ? "ok" : "bad") : "", pre + (ev.state === "start" ? "→ " + t("Schritt {n}", { n: ev.index + 1 }) : (ev.ok ? "✓" : "✗") + " " + t("Schritt {n}", { n: ev.index + 1 })), ev.state === "start" ? ev.goal : (ev.result || "").slice(0, 300)); break;
    case "tool_call": addEv(el, "tool", pre + "🔧 " + ev.name, JSON.stringify(ev.args).slice(0, 400));
      if (ev.name === "browser" && !el.querySelector(".bwmini")) { el.querySelector(".imgs").insertAdjacentHTML("afterbegin", `<div class="bwmini live" onclick="show('browser')" title="${t("Live ansehen & eingreifen")}"><span>🌐 ${t("live")}</span><img alt=""></div>`); scroll(); }
      break;
    case "tool_result": addEv(el, ev.error ? "bad" : "", pre + "↳", (ev.result || "").slice(0, 600)); break;
    case "thinking": addEv(el, "", pre + "💭", ev.text.slice(0, 600)); break;
    case "text": addEv(el, "", pre + "💬", ev.text.slice(0, 900));
      if (!ev.depth && get("chat.progress") !== "aus" && ev.text.trim().length > 25) { el.querySelector(".prog").insertAdjacentHTML("beforeend", `<div class="progress-msg say">${md(ev.text.slice(0, 1200))}</div>`); scroll(); }
      break;
    case "progress": if (!ev.depth) { el.querySelector(".prog").insertAdjacentHTML("beforeend", `<div class="progress-msg ${ev.ok ? "" : "warn"}">${esc(ev.text)}</div>`); scroll(); } break;
    case "steer":
      if (ev.consumed) {
        (ev.texts || []).forEach((t) => { const q = QUEUE.find((x) => x.text === t && x.state !== "done"); if (q) q.state = "done"; });
        queueDraw(); el.querySelector(".prog").insertAdjacentHTML("beforeend", `<div class="steer-msg">${ic("circle-check", "ic sm")} ${t("Deine Nachricht „{text}“ ist eingebaut.", { text: esc((ev.texts || []).join(" / ").slice(0, 80)) })}</div>`); scroll();
      }
      break;
    case "check": addEv(el, ev.ok ? "ok" : "bad", pre + (ev.ok ? "🔍 " + t("Prüfer: ok") : "🔍 " + t("Prüfer")), ev.ok ? "" : ev.problem); break;
    case "subagent": addEv(el, "", "🤖 " + t("Sub-Agent") + " " + (ev.agent || ""), ev.state === "start" ? ev.task : t("fertig:") + " " + (ev.result || "").slice(0, 200)); break;
    case "learned": addEv(el, "learn", "🧠 " + t("gelernt"), ev.text); break;
    case "warn": addEv(el, "warn", pre + "⚠️", ev.text); break;
    case "error": addEv(el, "bad", pre + "⚠️ " + t("Fehler"), ev.text); break;
    case "image": el.querySelector(".imgs").insertAdjacentHTML("beforeend", `<img class="genimg" src="/api/file?path=${encodeURIComponent(ev.path)}">`); scroll(); break;
    case "question":
      if (ev.secret) { openSecretBox(ev); el.querySelector(".prog").insertAdjacentHTML("beforeend", `<div class="steer-msg" id="q-${ev.id}">${ic("lock-keyhole", "ic sm")} ${t("Flexano braucht „{name}“ – unten sicher eingeben.", { name: esc(ev.secret.name) })}</div>`); document.querySelector("#qDock #q-" + ev.id)?.remove(); scroll(); break; }
      el.querySelector(".appr").insertAdjacentHTML("beforeend", questionHtml(ev)); document.querySelector("#qDock #q-" + ev.id)?.remove(); scroll(); break;
    case "show": if (!el.querySelector(`[onclick="openShow('${ev.item.id}')"]`)) el.querySelector(".imgs").insertAdjacentHTML("beforeend", showCardHtml(ev.item)); scroll(); break;
    case "approval": {
      const d = document.createElement("div"); d.className = "approval"; d.id = "ap-" + ev.id;
      d.innerHTML = `<b>🔐 ${t("Darf ich das? ({tool})", { tool: esc(ev.tool) })}</b><pre>${esc(ev.reason)}</pre><div class="row"><button class="btn pri sm" onclick="answer('${ev.id}',true)">${t("Erlauben")}</button><button class="btn sm" onclick="answer('${ev.id}',true,true)">${t("Immer erlauben")}</button><button class="btn sm bad" onclick="answer('${ev.id}',false)">${t("Ablehnen")}</button></div>`;
      el.querySelector(".appr").appendChild(d); scroll(); break;
    }
  }
}
async function answer(id, ok, always = false) { await api("POST", "/api/approvals/" + id, { ok, always }); document.querySelectorAll("#ap-" + id).forEach((e) => e.remove()); if (always) toast(t("Ab jetzt ohne Nachfrage erlaubt (änderbar unter Einstellungen → Werkzeuge)")); }
async function stopRun() { await api("POST", "/api/cancel", { session_id: SID }); toast(t("Gestoppt.")); }

// ================================================================ Formulare aus dem Schema
function field(path) {
  const [label, help, type, opts] = S.schema[path] || [path, "", "text", null]; const v = get(path); const id = "f_" + path.replace(/\./g, "_");
  let input;
  if (type === "bool") return `<div style="margin-bottom:12px"><label class="row"><span class="switch"><input type="checkbox" id="${id}" ${v ? "checked" : ""} onchange="setSetting('${path}',this.checked)"><i></i></span> <b style="font-size:13px">${esc(t(label))}</b></label>${help ? `<small class="muted" style="display:block;margin-left:48px;font-size:12px">${esc(t(help))}</small>` : ""}</div>`;
  if (type === "select") {
    const optName = (o) => path === "general.ui_language" ? (o === "auto" ? t("Automatisch") : (window.LANGS || {})[o] || o) : (OPT_BY[path] || {})[o] || OPT_NAMES[o] || o;
    const onch = path === "general.ui_language" ? `setSetting('${path}',this.value).then(()=>location.reload())` : `setSetting('${path}',this.value)`;
    input = `<select id="${id}" onchange="${onch}">${opts.map((o) => `<option value="${esc(o)}" ${o === v ? "selected" : ""}>${esc(optName(o))}</option>`).join("")}</select>`;
  }
  else if (type === "textarea") input = `<textarea id="${id}" rows="4" onchange="setSetting('${path}',this.value)">${esc(v)}</textarea>`;
  else if (type === "number" || type === "range") input = `<input type="number" id="${id}" value="${esc(v)}" step="any" onchange="setSetting('${path}',+this.value)">`;
  else if (type === "password") input = `<input type="password" id="${id}" value="${esc(v)}" onchange="setSetting('${path}',this.value)">`;
  else input = `<input type="text" id="${id}" value="${esc(v)}" onchange="setSetting('${path}',this.value)">`;
  return `<label class="f"><span>${esc(t(label))}</span>${input}${help ? `<small>${esc(t(help))}</small>` : ""}</label>`;
}
function fields(prefix) { return `<div class="grid">${Object.keys(S.schema).filter((k) => k.startsWith(prefix)).map(field).join("")}</div>`; }

// ================================================================ REGLER
const ROLE_INFO = {
  free_main: ["🟢 " + t("Hauptmodell"), t("Macht die eigentliche Arbeit (Regler 0–2).")], free_fast: ["⚡ " + t("Schnellmodell"), t("Kleine Entscheidungen: einordnen, merken.")],
  free_checker: ["🔍 " + t("Prüfer"), t("Kontrolliert die Schritte. Am besten eine ANDERE Modell-Familie.")], premium: ["💎 " + t("Premium (Claude/ChatGPT)"), t("Für Regler 1–3.")],
  vision: ["👁 " + t("Bild-Modell"), t("Versteht Bilder & Screenshots und beschreibt sie für die anderen Modelle.")],
};
const ROUTES = { code: "💻 " + t("Programmieren"), research: "🔎 " + t("Recherche"), pc: "🖥 " + t("PC bedienen"), creative: "🎨 " + t("Kreativ"), chat: "💬 " + t("Plaudern") };
function roleCard(path, title, desc) {
  const list = get(path) || []; const id = "add_" + path.replace(/\./g, "_");
  return `<div class="card"><div style="font-weight:600">${title}</div><div class="muted small" style="margin-bottom:8px">${desc}</div><div class="modelrole">
    ${list.map((m, i) => `<div class="mref"><span class="badge ${isFree(m) ? "free" : "prem"}">${i === 0 ? "1." : t("Ersatz")}</span><code title="${esc(m)}">${esc(m)}</code>${hasKey(m) ? "" : `<span class="badge bad" title="${t("Kein Key")}">!</span>`}
      <button class="btn sm" onclick="testRef('${esc(m)}',this)">${t("Test")}</button>${i > 0 ? `<button class="btn sm" onclick="moveRole('${path}',${i})">↑</button>` : ""}<button class="btn sm bad" onclick="removeRole('${path}',${i})">✕</button></div>`).join("") || `<span class="muted small">${t("Keins.")}</span>`}
    <div class="row"><input type="text" placeholder="${t("anbieter:modell")}" id="${id}" style="flex:1"><button class="btn sm" onclick="addRole('${path}',$('${id}').value)">＋</button></div></div></div>`;
}
async function renderRegler() {
  await refresh(); const lv = get("regler.level");
  const stc = curStrength(), ckc = get("boost.checker") || "normal";
  $("strengthCards").innerHTML = Object.entries(STR_INFO).map(([k, [l, i, d]]) => `<div class="lv ${k === stc ? "on" : ""} ${k === "eigene" ? "adv" : ""}" onclick="setStrength('${k}')"><b>${ic(i)}</b><div style="font-weight:600">${l}</div><div class="muted small">${d}</div>${metrics(...STR_COST[k])}</div>`).join("");
  if (!$("checkerCards")) $("strengthCards").insertAdjacentHTML("afterend", `<h2>${t("Wie streng prüft Flexano? (Prüfer)")}</h2><p class="muted small">${t("Ein zweites Modell kontrolliert jeden Arbeitsschritt. Lockerer = schneller und braucht weniger Tokens. Strenger = zuverlässiger, aber dauert länger und verbraucht mehr Tokens.")}</p><div class="levels" id="checkerCards"></div><div id="activeSum"></div>`);
  $("checkerCards").innerHTML = Object.entries(CHK_INFO).map(([k, [l, i, d, tm, kk, g]]) => `<div class="lv ${k === ckc ? "on" : ""}" onclick="setChecker('${k}')"><b>${ic(i)}</b><div style="font-weight:600">${l}</div><div class="muted small">${d}</div>${metrics(tm, kk, g)}</div>`).join("");
  $("activeSum").innerHTML = activeSummary();
  if (!$("fbCard")) $("activeSum").insertAdjacentHTML("afterend", `<h2>${t("Ersatz-Modelle (wenn eins am Limit ist)")}</h2><div class="card" id="fbCard"></div>`);
  renderFallbacks();
  $("levels").innerHTML = LEVEL_INFO.map(([n, lt, d]) => `<div class="lv ${+n === lv ? "on" : ""}" onclick="setLevel(${n})"><b>${n}</b><div style="font-weight:600">${lt}</div><div class="muted small">${d}</div></div>`).join("");
  $("roles").innerHTML = Object.entries(ROLE_INFO).map(([r, [rt, d]]) => roleCard("models." + r, rt, d)).join("");
  $("routes").innerHTML = Object.entries(ROUTES).map(([r, rt]) => roleCard("models.routes." + r, rt, "")).join("");
  $("boostForm").innerHTML = fields("boost.") + fields("models.");
  $("learnForm").innerHTML = fields("learning.") + fields("agents.");
}
function isFree(ref) { const p = ref.split(":")[0]; if (p === "openrouter") return ref.endsWith(":free"); return !!(S.providers[p] || {}).free; }
function hasKey(ref) { return (S.providers[ref.split(":")[0]] || {}).has_key; }
async function addRole(path, ref) {
  if (!path.includes(".")) path = "models." + path;
  ref = (ref || "").trim(); if (!ref.includes(":")) return toast(t("Form: anbieter:modell, z. B. nvidia:nvidia/nemotron-3-ultra-550b-a55b"));
  const l = [...(get(path) || [])]; if (!l.includes(ref)) l.push(ref); await setSetting(path, l); toast(t("Hinzugefügt: {ref}", { ref }));
  if ($("p-regler").classList.contains("on")) renderRegler(); reglerLabel();
}
async function removeRole(path, i) { const l = [...get(path)]; l.splice(i, 1); await setSetting(path, l); renderRegler(); reglerLabel(); }
async function moveRole(path, i) { const l = [...get(path)]; [l[i - 1], l[i]] = [l[i], l[i - 1]]; await setSetting(path, l); renderRegler(); reglerLabel(); }
async function testRef(ref, btn) { btn.textContent = "…"; const r = await api("POST", "/api/test", { ref }); btn.textContent = r.ok ? "✓ " + r.seconds + "s" : "✗"; toast(r.ok ? `✓ ${ref}: ${r.answer}` : `✗ ${ref}: ${r.error}`, 9000); }

// ================================================================ MODELLE & KEYS
const MODEL_CACHE = {};
async function renderModels(keep) {
  if (!keep) { await refresh(); KEYS = await api("GET", "/api/keys"); await modelsTop(); }
  const f = ($("provFilter").value || "").toLowerCase(), onlyFree = $("provFree").checked, onlyKey = $("provKey").checked;
  const rank = (p) => (p.no_key ? 2 : 0) + (p.free ? 0 : 1) - (p.has_key && !p.no_key ? 3 : 0);
  let provs = Object.entries(S.providers).sort((a, b) => rank(a[1]) - rank(b[1]))
    .filter(([k, p]) => (!f || (k + p.label).toLowerCase().includes(f)) && (!onlyFree || p.free) && (!onlyKey || p.has_key));
  const simpleHide = LOOK.simple !== false && !MODELS_ALL && !f ? provs.filter(([, p]) => !(p.has_key && !p.no_key)) : [];
  if (simpleHide.length) provs = provs.filter(([, p]) => p.has_key && !p.no_key);
  $("provList").innerHTML = provs.map(([k, p]) => {
    const sec = S.secrets[k + "_api_key"] || {};
    return `<div class="card ${p.has_key && !p.no_key ? "hl" : ""}"><div class="row between"><b>${esc(p.label)}</b><span>${p.free ? `<span class="badge free">${t("Standard")}</span>` : `<span class="badge prem">${t("Premium")}</span>`} ${p.no_key ? `<span class="badge">${t("ohne Key")}</span>` : p.key_count > 1 ? `<span class="badge ok">${t("{n} Keys", { n: p.key_count })}</span>` : p.has_key ? `<span class="badge ok">${t("Key da")}</span>` : ""}</span></div>
    ${p.no_key ? `<p class="muted small">${t("Kein Key nötig.")}</p>` : `${keyList(k)}<div class="row" style="margin:8px 0 6px"><input type="password" id="key_${k}" placeholder="${p.key_count ? "＋ " + t("weiteren Key hinzufügen") : t("API-Key einfügen")}" style="flex:1" onkeydown="if(event.key==='Enter')saveKey('${k}')"><button class="btn sm pri" onclick="saveKey('${k}')">${p.key_count ? "＋ " + t("Hinzufügen") : t("Speichern")}</button></div>`}
    <div class="adv">${provUsage(k)}</div>
    ${p.key_url ? `<a class="small" href="${p.key_url}" target="_blank">${t("Key holen")} ↗</a>` : ""}
    <details class="adv" style="margin-top:8px"><summary class="small muted" style="cursor:pointer">${t("Adresse & mehr")}</summary>
      <input type="text" value="${esc(p.base_url)}" onchange="setProvUrl('${k}',this.value)" style="margin-top:6px">
      <label class="row small" style="margin-top:6px"><span class="switch"><input type="checkbox" ${p.enabled !== false ? "checked" : ""} onchange="setProvOn('${k}',this.checked)"><i></i></span> ${t("eingeschaltet")}</label>
      ${p.custom ? `<button class="btn sm bad" style="margin-top:6px" onclick="delProvider('${k}')">${t("Anbieter löschen")}</button>` : ""}
</details>
    <div class="row adv" style="margin-top:10px"><button class="btn sm" onclick="loadModels('${k}')">${t("Modelle laden")}</button><input type="text" id="mf_${k}" placeholder="${t("filtern (z. B. nemotron, free)")}" style="flex:1;display:none" oninput="filterModels('${k}')"></div>
    <div class="list" id="ml_${k}" style="display:none;margin-top:8px"></div></div>`;
  }).join("") + (simpleHide.length ? `<div class="card" style="display:grid;place-items:center;text-align:center;cursor:pointer;border-style:dashed" onclick="MODELS_ALL=true;renderModels(true)">
      <div>${ic("plus", "ic lg")}<div style="font-weight:650;margin-top:6px">${t("Weitere Anbieter ({n})", { n: simpleHide.length })}</div><div class="small muted">${t("Claude, ChatGPT, Mistral, lokale KI …")}</div></div></div>` : "") || `<p class="muted">${t("Keine Treffer.")}</p>`;
}
let MODELS_ALL = false;
let KEYS = {};
function keyList(k) {
  const info = KEYS[k]; if (!info || !info.previews.length) return "";
  const multi = info.previews.length > 1;
  return `<div class="list" style="margin-top:10px">${info.previews.map((p, i) => {
    const paused = info.paused && info.paused[i];
    const state = paused ? `<span class="badge warn">${t("Pause {n} Min.", { n: Math.ceil(paused / 60) })}</span>` : multi && info.active === i ? `<span class="badge ok">${t("in Benutzung")}</span>` : "";
    return `<div><span class="mono">${t("Key {n}", { n: i + 1 })}: ${esc(p)}</span><span class="row" style="flex-wrap:nowrap">${state}<button class="btn sm bad" onclick="delKey('${k}',${i})">✕</button></span></div>`; }).join("")}</div>
    ${multi ? `<p class="small muted" style="margin:4px 0 0">${t("Ist ein Key am Limit, nimmt Flexano automatisch den nächsten.")}</p>` : ""}`;
}
async function saveKey(k) {
  const v = $("key_" + k).value.trim(); if (!v) return;
  const r = await api("POST", "/api/keys/" + k, { key: v }); toast(t("Gespeichert – {n} Key(s) für diesen Anbieter", { n: r.count }));
  renderModels(); updateNav();
}
async function delKey(k, i) { if (!await fxConfirm(t("Key {n} löschen?", { n: i + 1 }), { danger: true, ok: t("Ja") })) return; await api("DELETE", `/api/keys/${k}/${i}`); toast(t("Key gelöscht")); renderModels(); updateNav(); }
async function setProvUrl(k, v) { if (S.providers[k].custom) { const cp = get("custom_providers"); cp[k].base_url = v; await setSetting("custom_providers", cp); } else await setSetting(`providers.${k}.base_url`, v); }
async function setProvOn(k, v) { if (S.providers[k].custom) { const cp = get("custom_providers"); cp[k].enabled = v; await setSetting("custom_providers", cp); } else await setSetting(`providers.${k}.enabled`, v); }
async function loadModels(k) {
  const box = $("ml_" + k); box.style.display = ""; box.innerHTML = `<div>${t("Lade…")}</div>`;
  const r = await api("GET", "/api/models/" + k);
  if (r.error) { box.innerHTML = `<div style="color:var(--bad)">${esc(r.error)}</div>`; return; }
  MODEL_CACHE[k] = r.models; $("mf_" + k).style.display = ""; filterModels(k);
}
const ROLE_OPTS = `<option value="">＋ ${t("Rolle…")}</option><option value="models.free_main">${t("Hauptmodell")}</option><option value="models.free_fast">${t("Schnellmodell")}</option><option value="models.free_checker">${t("Prüfer")}</option><option value="models.premium">${t("Premium")}</option><option value="models.vision">${t("Bild")}</option>` + Object.entries(ROUTES).map(([r, rt]) => `<option value="models.routes.${r}">${rt}</option>`).join("");
function filterModels(k) {
  const f = ($("mf_" + k).value || "").toLowerCase();
  const list = (MODEL_CACHE[k] || []).filter((m) => m.toLowerCase().includes(f)).slice(0, 300);
  $("ml_" + k).innerHTML = list.map((m) => { const ref = `${k}:${m}`;
    return `<div><span class="mono" title="${esc(m)}">${esc(m)}</span><span class="row" style="flex-wrap:nowrap"><button class="btn sm" onclick="testRef('${esc(ref)}',this)">${t("Test")}</button><select class="btn sm" style="width:auto" onchange="if(this.value){addRole(this.value,'${esc(ref)}');this.value=''}">${ROLE_OPTS}</select></span></div>`; }).join("") || `<div>${t("Keine Treffer")}</div>`;
}
async function addProvider() {
  await api("POST", "/api/providers/custom", { name: $("cpName").value, label: $("cpLabel").value, base_url: $("cpUrl").value, kind: $("cpKind").value, free: $("cpFree").checked, no_key: $("cpNoKey").checked });
  toast(t("Anbieter hinzugefügt")); renderModels();
}
async function delProvider(k) { if (await fxConfirm(t("Löschen?"), { danger: true, ok: t("Ja") })) { await api("DELETE", "/api/providers/custom/" + k); renderModels(); } }

// ================================================================ MODELL-SCOUT
let BENCH_TIMER = null;
async function loadScout() {
  await refresh();
  const s = await api("GET", "/api/scout");
  renderHealth(s.health, $("scoutHealth"));
  const mine = new Set(["free_main", "free_fast", "free_checker", "vision"].flatMap((k) => get("models." + k) || []));
  const all = [...new Set([...mine, ...(s.found || [])])];
  $("scoutFound").innerHTML = all.map((r) => `<div><label class="row" style="gap:8px"><input type="checkbox" class="bsel" value="${esc(r)}" ${mine.has(r) ? "checked" : ""}> <span class="mono">${esc(r)}</span></label>${mine.has(r) ? `<span class="badge ok">${t("in Benutzung")}</span>` : ""}</div>`).join("") || `<div class="muted">${t("Auf „Suchen“ klicken.")}</div>`;
  drawBench(s);
  if (s.running && !BENCH_TIMER) BENCH_TIMER = setInterval(async () => { const x = await api("GET", "/api/scout"); drawBench(x); if (!x.running) { clearInterval(BENCH_TIMER); BENCH_TIMER = null; } }, 3000);
}
function drawBench(s) {
  $("benchState").innerHTML = s.running ? `<span class="spin"></span> ${t("läuft … {n} fertig", { n: s.results.length })}` : s.ts ? t("zuletzt {wann}", { wann: fmtTime(s.ts) }) : "";
  const res = [...(s.results || [])].sort((a, b) => b.score - a.score || a.seconds - b.seconds);
  $("benchTable").innerHTML = `<tr><th>#</th><th>${t("Modell")}</th><th>${t("Note")}</th><th>${t("Zeit")}</th><th>${t("Probleme")}</th><th></th></tr>` + res.map((r, i) => `<tr><td>${i + 1}</td><td class="mono">${esc(r.model)}</td>
    <td><b>${r.score}/${r.max}</b> ${"★".repeat(r.score)}${"☆".repeat(r.max - r.score)}</td><td>${r.seconds} s</td><td class="small muted">${esc(r.notes.join(" · "))}</td>
    <td><select class="btn sm" style="width:auto" onchange="if(this.value){addRole(this.value,'${esc(r.model)}');this.value=''}">${ROLE_OPTS}</select></td></tr>`).join("");
}
async function discover(btn) { if (btn) btn.textContent = t("Suche …"); const r = await api("POST", "/api/scout/discover"); if (btn) btn.textContent = t("Suchen"); toast(t("{n} neue Modelle mit Werkzeugen gefunden", { n: r.found.length })); loadScout(); }
async function bench() {
  const refs = [...document.querySelectorAll(".bsel:checked")].map((x) => x.value);
  if (!refs.length) return toast(t("Erst Modelle anhaken"));
  await api("POST", "/api/scout/bench", { refs }); toast(t("Teste {n} Modelle – dauert 1–3 Minuten", { n: Math.min(refs.length, 16) })); loadScout();
}

// ================================================================ BROWSER (Flexano' eigener)
let BWT = null, BWURL = "";
async function loadBrowser() {
  const st = await api("GET", "/api/browser");
  bwState(st);
  $("bwWhich").textContent = st.browser ? t("Benutzt: {name} (eigenes Profil)", { name: st.browser }) : t("Kein Chrome/Chromium gefunden.");
  if (!st.browser) $("bwWhich").innerHTML += ` <button class="btn sm" onclick="bwSetup(this)">${t("Browser einrichten")}</button>`;
  clearInterval(BWT);
  BWT = setInterval(() => { if (!$("p-browser").classList.contains("on")) return clearInterval(BWT); bwFrame(); }, 1200);
  bwFrame();
}
function bwState(st) {
  $("bwTabs").innerHTML = (st.tabs || []).map((tb) => `<span class="bwtab ${tb.active ? "on" : ""}" title="${esc(tb.url)}" onclick="bw({kind:'tab',i:${tb.i}})">${esc(tb.url.replace(/^https?:\/\/(www\.)?/, "").slice(0, 40) || t("leer"))}${st.tabs.length > 1 ? ` <b onclick="event.stopPropagation();bw({kind:'tab',i:${tb.i}}).then(()=>bw({kind:'closetab'}))">×</b>` : ""}</span>`).join("");
  const act = (st.tabs || []).find((tb) => tb.active);
  if (act && document.activeElement !== $("bwUrl")) $("bwUrl").value = act.url === "about:blank" ? "" : act.url;
  $("cntBrowser").classList.toggle("hide", !st.running);
  if (!st.running) { $("bwImg").style.display = "none"; $("bwEmpty").style.display = ""; }
  if (st.log) $("bwLog").innerHTML = st.log.slice().reverse().map((l) => `<div>${new Date(l.ts * 1000).toLocaleTimeString(LOC)} · ${esc(l.text)}</div>`).join("") || t("noch nichts");
}
async function bwFrame() {
  try {
    const r = await fetch("/api/browser/frame", { cache: "no-store" });
    if (r.status !== 200) { $("bwImg").style.display = "none"; $("bwEmpty").style.display = ""; $("cntBrowser").classList.add("hide"); return; }
    const u = URL.createObjectURL(await r.blob()); const old = $("bwImg").src;
    $("bwImg").src = u; $("bwImg").style.display = ""; $("bwEmpty").style.display = "none"; $("cntBrowser").classList.remove("hide");
    if (old.startsWith("blob:")) URL.revokeObjectURL(old);
  } catch (e) {}
}
async function bw(b) {
  try { const st = await api("POST", "/api/browser/input", b); bwState(st); bwFrame(); } catch (e) {}
}
async function bwSetup(btn) { btn.disabled = true; btn.textContent = t("lädt Chromium (ca. 150 MB) …"); const r = await api("POST", "/api/browser/setup"); toast(r.msg); loadBrowser(); }
async function bwShot() {
  const r = await fetch("/api/browser/frame"); if (r.status !== 200) return toast(t("Browser ist zu."));
  const fd = new FormData(); fd.append("file", new File([await r.blob()], `browser_${Date.now()}.jpg`, { type: "image/jpeg" }));
  const up = await (await fetch("/api/upload", { method: "POST", body: fd })).json();
  const it = await api("POST", "/api/show", { path: up.path, title: t("Browser-Bild") }); show("show"); setTimeout(() => showSelect(it.id), 300);
}
(function bwWire() {
  const scr = $("bwScreen"), img = $("bwImg");
  img.addEventListener("click", (e) => {
    const r = img.getBoundingClientRect(), nw = img.naturalWidth || 1280, nh = img.naturalHeight || 800;
    const sc = Math.min(r.width / nw, r.height / nh), ox = (r.width - nw * sc) / 2, oy = (r.height - nh * sc) / 2;
    const x = (e.clientX - r.left - ox) / sc, y = (e.clientY - r.top - oy) / sc;
    if (x < 0 || y < 0 || x > nw || y > nh) return;
    scr.focus(); bw({ kind: "click", x, y });
  });
  let buf = "", tm = null;
  const flush = () => { if (buf) { const t = buf; buf = ""; bw({ kind: "type", text: t }); } };
  scr.addEventListener("keydown", (e) => {
    if (e.ctrlKey || e.metaKey || e.altKey) { if (e.key.length === 1) { e.preventDefault(); flush(); bw({ kind: "key", key: (e.ctrlKey ? "Control+" : "") + (e.altKey ? "Alt+" : "") + e.key }); } return; }
    e.preventDefault();
    if (e.key.length === 1) { buf += e.key; clearTimeout(tm); tm = setTimeout(flush, 250); return; }
    flush(); bw({ kind: "key", key: e.key });
  });
  scr.addEventListener("wheel", (e) => { e.preventDefault(); bw({ kind: "scroll", dy: e.deltaY > 0 ? 500 : -500 }); }, { passive: false });
})();

// ================================================================ ANZEIGE
let SHOWN = [], SHSEL = null;
async function loadShow() {
  SHOWN = await api("GET", "/api/show");
  $("cntShow").classList.add("hide");
  $("shList").innerHTML = SHOWN.map((x) => `<div class="showitem ${x.id === SHSEL ? "on" : ""}" onclick="showSelect('${x.id}')"><b>${KIND_ICON[x.kind] || "📄"} ${esc(x.title || "")}</b>
    <div class="small muted">${esc(KIND_NAME[x.kind] || x.kind)} · ${ago(x.ts)}</div></div>`).join("") || `<p class="small muted">${t("Verlauf ist leer.")}</p>`;
  if (SHSEL && SHOWN.some((x) => x.id === SHSEL)) showSelect(SHSEL, true); else if (SHOWN.length) showSelect(SHOWN[0].id, true);
}
const KIND_ICON = { image: "🖼️", video: "🎬", audio: "🎵", pdf: "📕", office: "📄", model3d: "🧊", markdown: "📝", text: "📃", table: "📊", html: "✨", url: "🌐", folder: "📁", other: "📦" };
const KIND_NAME = { image: t("Bild"), video: t("Video"), audio: t("Audio"), pdf: t("PDF"), office: t("Office-Dokument"), model3d: t("3D-Modell"), markdown: t("Dokument"), text: t("Text / Code"), table: t("Tabelle"), html: t("HTML"), url: t("Webseite"), folder: t("Ordner"), other: t("Datei") };
function fmtSize(n) { return n > 1e6 ? (n / 1e6).toFixed(1) + " MB" : n > 1e3 ? Math.round(n / 1e3) + " KB" : (n || 0) + " B"; }
function csvParse(t, sep) {
  const rows = []; let row = [], cur = "", q = false;
  for (let i = 0; i < t.length && rows.length < 1000; i++) {
    const c = t[i];
    if (q) { if (c === '"' && t[i + 1] === '"') { cur += '"'; i++; } else if (c === '"') q = false; else cur += c; }
    else if (c === '"') q = true; else if (c === sep) { row.push(cur); cur = ""; } else if (c === "\n") { row.push(cur); rows.push(row); row = []; cur = ""; } else if (c !== "\r") cur += c;
  }
  if (cur || row.length) { row.push(cur); rows.push(row); }
  return rows;
}
async function showSelect(id, quiet) {
  SHSEL = id;
  document.querySelectorAll(".showitem").forEach((x) => x.classList.toggle("on", x.getAttribute("onclick").includes(id)));
  const it = await api("GET", "/api/show/" + id), f = `/api/show/${id}/file`;
  const theme = document.documentElement.dataset.theme || (matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light");
  let body = "";
  switch (it.kind) {
    case "image": body = `<img src="${f}" alt="">`; break;
    case "video": body = `<video src="${f}" controls></video>`; break;
    case "audio": body = `<audio src="${f}" controls style="width:100%"></audio>`; break;
    case "pdf": body = `<iframe src="${f}"></iframe>`; break;
    case "office": body = `<p class="small muted" id="offNote">${t("Wird mit LibreOffice zur Vorschau umgewandelt …")}</p><iframe src="/api/show/${id}/pdf" onload="$('offNote')?.remove()"></iframe>`; break;
    case "model3d": body = `<iframe class="v3d" src="/web/viewer3d.html?src=${encodeURIComponent(f)}&ext=${it.ext}&theme=${theme}"></iframe>`; break;
    case "html": body = `<iframe sandbox="allow-scripts allow-forms allow-popups" srcdoc="${esc(it.html)}"></iframe>`; break;
    case "url": body = `<div class="row" style="margin-bottom:8px"><button class="btn sm pri" onclick="show('browser');bw({kind:'goto',url:'${esc(it.url)}'})">🌐 ${t("Im Flexano-Browser öffnen")}</button><a class="btn sm" href="${esc(it.url)}" target="_blank">↗ ${t("In deinem Browser")}</a></div><iframe src="${esc(it.url)}"></iframe><p class="small muted">${t("Manche Seiten erlauben keine Vorschau – dann einen der Knöpfe oben nehmen.")}</p>`; break;
    case "folder": body = `<div class="fold">${it.files.map((x) => `<div title="${esc(x.name)}" onclick="showOpen('${esc((it.path + "/" + x.name).replace(/'/g, "\\'"))}')">${x.dir ? "📁" : KIND_ICON[x.kind] || "📄"} ${esc(x.name)}${x.dir ? "" : `<div class="small muted">${fmtSize(x.size)}</div>`}</div>`).join("") || `<p class="muted">${t("Leer.")}</p>`}</div>`; break;
    case "markdown": case "text": case "table": {
      const txt = (await api("GET", `/api/show/${id}/text`)).text;
      if (it.kind === "markdown") body = `<div class="md">${md(txt)}</div>`;
      else if (it.kind === "table") { const rows = csvParse(txt, it.ext === "tsv" ? "\t" : (txt.split("\n")[0].split(";").length > txt.split("\n")[0].split(",").length ? ";" : ","));
        body = `<div style="overflow:auto;max-height:calc(100vh - 300px)"><table class="t"><tr>${(rows[0] || []).map((c) => `<th>${esc(c)}</th>`).join("")}</tr>${rows.slice(1).map((r) => `<tr>${r.map((c) => `<td>${esc(c)}</td>`).join("")}</tr>`).join("")}</table></div><p class="small muted">${t("{n} Zeilen", { n: rows.length - 1 })}</p>`; }
      else body = `<pre>${esc(txt)}</pre>`;
      break;
    }
    default: body = `<p>${t("Diese Datei kann hier nicht direkt angezeigt werden – öffne sie mit einem passenden Programm (oben).")}</p>`;
  }
  $("shMain").innerHTML = `<div class="row between" style="align-items:flex-start;flex-wrap:nowrap"><div style="min-width:0"><b style="font-size:16px">${KIND_ICON[it.kind] || "📄"} ${esc(it.title || "")}</b>
      <div class="small muted" style="word-break:break-all">${esc(KIND_NAME[it.kind] || it.kind)}${it.size ? " · " + fmtSize(it.size) : ""}${it.path ? " · " + esc(it.path) : ""}</div>
      ${it.note ? `<p style="margin:6px 0 0">${esc(it.note)}</p>` : ""}</div>
    <div class="row" style="flex-wrap:nowrap;flex-shrink:0">${it.path ? `<select id="shApps" onchange="if(this.value)appsOpen('${id}',this.value)" style="width:auto"><option value="">🧰 ${t("Öffnen mit …")}</option></select>` : ""}
      ${it.path && it.kind !== "folder" ? `<a class="btn sm" href="${f}" download title="${t("Herunterladen")}">⬇</a>` : ""}<button class="btn sm" title="${t("Aus Verlauf entfernen")}" onclick="showDel('${id}')">✕</button></div></div>
    <div class="showbody">${body}</div>`;
  if (it.path) api("GET", `/api/apps/for/${id}`).then((r) => {
    if (!$("shApps")) return;
    $("shApps").innerHTML = `<option value="">🧰 ${t("Öffnen mit …")}</option><option value="__default">${t("Standard-Programm")}</option>` + r.apps.map((a) => `<option value="${esc(a.id)}">${esc(a.name)}${a.default ? " ★" : ""}</option>`).join("") + `<option value="__all">${t("Anderes Programm …")}</option>`;
  });
}
async function appsOpen(id, app) {
  if (app === "__all") { $("shApps").value = ""; return showApps(id); }
  const r = await api("POST", "/api/apps/open", { item: id, app: app === "__default" ? "" : app }); toast(r.msg); if ($("shApps")) $("shApps").value = "";
}
async function showApps(item) {
  const list = await api("GET", "/api/programme");
  $("shMain").innerHTML = `<b>🧰 ${t("Installierte Programme ({n})", { n: list.length })}</b><p class="small muted">${item ? t("Klick = Datei damit öffnen.") : t("Klick = Programm starten. Flexano kann alle diese Programme benutzen („Öffne die Datei mit GIMP“).")}</p>
    <input type="text" placeholder="${t("Suchen …")}" oninput="document.querySelectorAll('#appGrid div').forEach(d=>d.style.display=d.textContent.toLowerCase().includes(this.value.toLowerCase())?'':'none')" style="margin-bottom:8px">
    <div class="fold" id="appGrid">${list.map((a) => `<div title="${esc(a.generic)}" onclick="appsLaunch('${esc(a.id)}','${item || ""}')">${esc(a.name)}<div class="small muted">${esc(a.generic || "")}</div></div>`).join("")}</div>`;
}
async function appsLaunch(app, item) { const r = await api("POST", "/api/apps/open", item ? { item, app } : { app }); toast(r.msg); }
async function showOpen(p) {
  const path = (p || $("shPath").value).trim(); if (!path) return;
  const isUrl = /^https?:\/\//.test(path);
  try { const it = await api("POST", "/api/show", isUrl ? { url: path } : { path }); SHSEL = it.id; $("shPath").value = ""; loadShow(); } catch (e) {}
}
async function showUpload(files) {
  for (const f of files) {
    const fd = new FormData(); fd.append("file", f);
    const up = await (await fetch("/api/upload", { method: "POST", body: fd })).json();
    const it = await api("POST", "/api/show", { path: up.path }); SHSEL = it.id;
  }
  loadShow();
}
async function showDel(id) { await api("DELETE", "/api/show/" + id); SHSEL = null; loadShow(); }
async function showClear() { if (!await fxConfirm(t("Verlauf der Anzeige leeren? (Die Dateien selbst bleiben.)"))) return; await api("DELETE", "/api/show"); SHSEL = null; $("shMain").innerHTML = `<p class="muted">${t("Leer.")}</p>`; loadShow(); }
function openShow(id) { SHSEL = id; show("show"); }
function showCardHtml(it) {
  const KL = { video: "film", audio: "music", pdf: "book", office: "file-text", model3d: "box", markdown: "notebook-pen", text: "scroll-text", table: "chart-column", html: "sparkles", url: "globe", folder: "folder", other: "package" };
  const thumb = it.kind === "image" ? `<img src="/api/show/${it.id}/file">` : `<span class="kic" style="width:44px;height:44px;border-radius:12px;display:grid;place-items:center;background:var(--acc-soft);color:var(--accent)">${ic(KL[it.kind] || "file-text")}</span>`;
  return `<div class="showcard" onclick="openShow('${it.id}')">${thumb}<div><b>${esc(it.title || "")}</b><div class="small muted">${esc(KIND_NAME[it.kind] || "")} · ${t("in der Anzeige öffnen")}</div></div></div>`;
}

// ================================================================ RÜCKFRAGEN
function questionHtml(ev) {
  return `<div class="question" id="q-${ev.id}"><b>❓ ${esc(ev.question)}</b>
    ${ev.options?.length ? `<div class="opts">${ev.options.map((o, i) => ev.multi ? `<label class="row small" style="gap:4px"><input type="checkbox" class="qm-${ev.id}" value="${esc(o)}">${esc(o)}</label>` : `<button class="btn sm" onclick="answerQ('${ev.id}', ${JSON.stringify(o).replace(/"/g, "&quot;")})">${i + 1}. ${esc(o)}</button>`).join("")}</div>` : ""}
    <div class="row" style="flex-wrap:nowrap;margin-top:6px"><input type="text" id="qa-${ev.id}" placeholder="${ev.options?.length ? t("… oder eigene Antwort") : t("Deine Antwort")}" onkeydown="if(event.key==='Enter')answerQ('${ev.id}')" style="flex:1">
      <button class="btn pri sm" onclick="answerQ('${ev.id}')">${t("Antworten")}</button><button class="btn sm" onclick="answerQ('${ev.id}','')">${t("Überspringen")}</button></div>${ev.source && ev.source !== "dashboard" ? `<div class="small muted" style="margin-top:4px">${t("gefragt über: {name}", { name: esc(ev.source) })}</div>` : ""}</div>`;
}
async function answerQ(id, val) {
  if (val === undefined) {
    const ticks = [...document.querySelectorAll(".qm-" + id + ":checked")].map((x) => x.value);
    val = [ticks.join(", "), $("qa-" + id)?.value || document.querySelector(`#qDock #qa-${id}`)?.value || ""].filter(Boolean).join(", ");
    if (!val) return toast(t("Bitte eine Antwort wählen oder eintippen."));
  }
  await api("POST", "/api/questions/" + id, { answer: val });
  document.querySelectorAll("#q-" + id).forEach((e) => e.remove());
}
async function loadPendingQuestions() {
  try { const st = await api("GET", "/api/questions"); st.forEach((q) => { if (!document.getElementById("q-" + q.id)) $("qDock").insertAdjacentHTML("beforeend", questionHtml(q)); }); } catch (e) {}
}

// ================================================================ MITHILFE
async function loadHelper() {
  const h = await api("GET", "/api/helper");
  $("hpOn").checked = !!h.settings.enabled; $("hpIv").value = h.settings.interval; $("hpQf").value = h.settings.quiet_from; $("hpQt").value = h.settings.quiet_to;
  $("hpTarget").value = h.settings.target || "dashboard"; $("hpList").value = h.list;
  $("hpLast").textContent = h.state.last_ts ? t("Zuletzt {wann}: {text}", { wann: ago(h.state.last_ts), text: h.state.last_result.slice(0, 120) }) : (h.state.running ? t("läuft gerade …") : "");
}
async function helperSave() {
  await api("POST", "/api/helper", { list: $("hpList").value, enabled: $("hpOn").checked, interval: +$("hpIv").value || 60, quiet_from: +$("hpQf").value, quiet_to: +$("hpQt").value, target: $("hpTarget").value });
  toast($("hpOn").checked ? "🤝 " + t("Mithilfe ist an") : t("Gespeichert (Mithilfe ist aus)"));
}
async function helperRun() {
  const b = $("hpRun"); b.disabled = true; b.textContent = t("geht die Liste durch …");
  try { await helperSave(); const r = await api("POST", "/api/helper/run"); toast("🤝 " + r.msg.slice(0, 300), 12000); } finally { b.disabled = false; b.textContent = "▶ " + t("Jetzt durchgehen"); loadHelper(); }
}

// ================================================================ CHATS & PROJEKTE
let PROJECTS = [], PROJ = null, ARCHIVE = false;
const PCOLS = ["#1fb3cf", "#6366f1", "#22c55e", "#f59e0b", "#ec4899", "#a855f7", "#ef4444", "#64748b"];
async function loadProjects() {
  try { PROJECTS = await api("GET", "/api/projects"); } catch (e) { PROJECTS = []; }
  $("projectList").innerHTML = PROJECTS.map((p) => `<div class="proj ${PROJ === p.id ? "on" : ""}" onclick="openProject('${p.id}')" oncontextmenu="event.preventDefault();projMenu(event,'${p.id}')">
    <span class="pc" style="background:${p.color || PCOLS[0]}">${ic(p.icon && p.icon.length > 2 ? p.icon : "folder")}</span><span class="n">${esc(p.name)}</span><span class="small muted">${p.chats}</span>
    <span class="x" onclick="event.stopPropagation();projMenu(event,'${p.id}')">${ic("ellipsis-vertical", "ic sm")}</span></div>`).join("") || `<p class="small muted" style="margin:2px 4px 6px">${t("Noch keine. Projekte bündeln Chats mit gemeinsamem Wissen.")}</p>`;
  const p = PROJECTS.find((x) => x.id === PROJ);
  $("projBar").classList.toggle("hide", !p);
  if (p) $("projBar").innerHTML = `<div class="card" style="padding:10px;margin:6px 0"><div class="row between"><b class="small">${esc(p.name)}</b><button class="btn sm ghost" onclick="openProject(null)">${ic("x", "ic sm")}</button></div>
    ${p.notes ? `<div class="small muted" style="margin:4px 0;max-height:60px;overflow:hidden">${esc(p.notes.slice(0, 160))}</div>` : ""}
    <div class="row" style="gap:6px;margin-top:6px"><button class="btn sm pri" onclick="newChat()">${ic("plus", "ic sm")} ${t("Chat im Projekt")}</button><button class="btn sm" onclick="projectEdit('${p.id}')">${ic("pencil", "ic sm")}</button>
    <button class="btn sm" title="${t("Wissen aus allen Chats auffrischen")}" onclick="projectLearn('${p.id}',this)">${ic("brain-circuit", "ic sm")}</button></div></div>`;
  $("chatsHead").textContent = ARCHIVE ? t("ARCHIV") : p ? t("CHATS IM PROJEKT") : t("CHATS");
}
function openProject(id) { PROJ = id; SID = null; loadSessions(); loadProjects(); newChat(); }
async function projectEdit(id) {
  const p = PROJECTS.find((x) => x.id === id) || {};
  const name = await fxPrompt(t("Name des Projekts:"), p.name || ""); if (!name) return;
  const notes = await fxPrompt(t("Notizen / Anweisungen für dieses Projekt (optional – z. B. Ziel, Kunde, wichtige Fakten):"), p.notes || "");
  const r = await api("POST", "/api/projects", { id: id || undefined, name, notes: notes ?? p.notes ?? "", color: p.color || PCOLS[PROJECTS.length % PCOLS.length] });
  toast(id ? t("Projekt gespeichert") : "📁 " + t("Projekt angelegt – neue Chats hier kennen das Wissen aller Chats im Projekt")); if (!id) PROJ = r.id; loadProjects(); loadSessions();
}
async function projectLearn(id, b) { b.disabled = true; const r = await api("POST", `/api/projects/${id}/learn`); b.disabled = false; toast("🧠 " + t("{n} Chat(s) zusammengefasst – das Projekt-Wissen ist aktuell", { n: r.count })); }
function popMenu(ev, items) {
  document.querySelectorAll(".menu").forEach((m) => m.remove());
  const m = document.createElement("div"); m.className = "menu";
  m.innerHTML = items.map((it, i) => it === "-" ? "<hr>" : `<div data-i="${i}" class="${it[3] || ""}">${ic(it[0], "ic sm")}${it[1]}</div>`).join("");
  document.body.appendChild(m);
  const x = Math.min(ev.clientX, innerWidth - 230), y = Math.min(ev.clientY, innerHeight - m.offsetHeight - 10); m.style.left = x + "px"; m.style.top = y + "px";
  m.onclick = (e) => { const d = e.target.closest("[data-i]"); if (d) { items[+d.dataset.i][2](); m.remove(); } };
  setTimeout(() => document.addEventListener("click", () => m.remove(), { once: true }), 10);
}
function projMenu(ev, id) {
  ev.stopPropagation(); const p = PROJECTS.find((x) => x.id === id);
  popMenu(ev, [["pencil", t("Umbenennen / Notizen"), () => projectEdit(id)], ["palette", t("Farbe ändern"), async () => { await api("POST", "/api/projects", { id, color: PCOLS[(PCOLS.indexOf(p.color) + 1) % PCOLS.length] }); loadProjects(); }],
    ["pin", p.pinned ? t("Lösen") : t("Anpinnen"), async () => { await api("POST", "/api/projects", { id, pinned: p.pinned ? 0 : 1 }); loadProjects(); }], "-",
    ["trash-2", t("Projekt löschen (Chats bleiben)"), async () => { if (!await fxConfirm(t("Projekt „{name}“ löschen? Die Chats bleiben erhalten.", { name: p.name }), { danger: true, ok: t("Ja") })) return; await api("DELETE", "/api/projects/" + id); if (PROJ === id) PROJ = null; loadProjects(); loadSessions(); }, "bad"]]);
}
function sessMenu(ev, id) {
  ev.stopPropagation(); const s = SESSIONS.find((x) => x.id === id) || {};
  popMenu(ev, [["pencil", t("Umbenennen"), async () => { const nn = await fxPrompt(t("Neuer Name:"), s.title); if (nn) { await api("PATCH", "/api/sessions/" + id, { title: nn }); loadSessions(); if (id === SID) $("chatTitle").textContent = nn; } }],
    ["pin", s.pinned ? t("Lösen") : t("Anpinnen"), async () => { await api("PATCH", "/api/sessions/" + id, { pinned: !s.pinned }); loadSessions(); }],
    ["folder-plus", t("In Projekt verschieben …"), () => moveToProject(id)],
    [s.archived ? "archive-restore" : "archive", s.archived ? t("Aus dem Archiv holen") : t("Archivieren"), async () => { await api("PATCH", "/api/sessions/" + id, { archived: !s.archived }); if (id === SID) newChat(); loadSessions(); }], "-",
    ["trash-2", t("Löschen"), () => delSession(id), "bad"]]);
}
function moveToProject(id) {
  if (!PROJECTS.length) return toast(t("Leg zuerst links ein Projekt an (Ordner-Symbol mit +)."));
  popMenu({ clientX: innerWidth / 3, clientY: innerHeight / 3 }, [...PROJECTS.map((p) => ["folder", p.name, async () => { await api("PATCH", "/api/sessions/" + id, { project: p.id }); toast(t("In „{name}“ verschoben", { name: p.name })); loadSessions(); loadProjects(); }]),
    "-", ["x", t("Aus Projekt entfernen"), async () => { await api("PATCH", "/api/sessions/" + id, { project: "" }); loadSessions(); loadProjects(); }]]);
}
function toggleArchive() { ARCHIVE = !ARCHIVE; $("archBtn2").classList.toggle("on", ARCHIVE); loadSessions(); loadProjects(); }

// ================================================================ PRÜFER & ERKLÄRUNGEN
const CHK_INFO = { aus: [t("Aus"), "zap", t("Keine Kontrolle der Schritte."), 1, 1, 1], locker: [t("Locker"), "feather", t("Nur grobe Fehler werden zurückgeschickt."), 2, 2, 2],
  normal: [t("Normal"), "scan-search", t("Ausgewogen: prüft, ob das Ziel belegt ist."), 3, 3, 3], streng: [t("Streng"), "shield-check", t("Prüft jeden Schritt genau, wiederholt notfalls mehrfach."), 5, 5, 5] };
const STR_COST = { schnell: [1, 1, 2], medium: [2, 2, 3], stark: [3, 3, 4], ultra: [5, 5, 5], eigene: [3, 3, 3] };
const dots = (n) => `<span class="dots">${"●".repeat(n)}<i>${"●".repeat(5 - n)}</i></span>`;
function metrics(tm, k, g) { return `<div class="metr"><span title="${t("Dauer")}">${ic("clock", "ic sm")} ${t("Dauer")} ${dots(tm)}</span><span title="${t("Tokens / Verbrauch")}">${ic("coins", "ic sm")} ${t("Tokens")} ${dots(k)}</span><span title="${t("Genauigkeit")}">${ic("target", "ic sm")} ${t("Genauigkeit")} ${dots(g)}</span></div>`; }
function activeSummary() {
  const lv = +get("regler.level"), st = curStrength(), ck = get("boost.checker") || "normal";
  const m = (k) => esc(prettyModel((get(k) || [])[0] || "") || "–");
  return `<div class="infobox"><b>${ic("info", "ic sm")} ${t("Damit arbeitet Flexano gerade")}</b>
    <div class="small">${t("Regler")} <b>${lv} · ${LEVEL_INFO[lv][1]}</b> · ${t("Stärke")} <b>${STR_INFO[st]?.[0]}</b> · ${t("Prüfer")} <b>${CHK_INFO[ck][0]}</b> · ${t("Ersatz-Modelle")} <b>${esc(OPT_NAMES[get("models.fallback_mode") || "beides"] || get("models.fallback_mode"))}</b>${get("models.local_only") ? " · <b>" + t("nur lokal") + "</b>" : ""}</div>
    <div class="small" style="margin-top:4px">${t("Hauptmodell:")} <b>${m(lv === 3 ? "models.premium" : "models.free_main")}</b> · ${t("Prüfer:")} <b>${m(lv >= 2 ? "models.premium" : "models.free_checker")}</b> · ${t("Schnell:")} <b>${m("models.free_fast")}</b> · ${t("Bilder:")} <b>${m("models.vision")}</b></div>
    ${metrics(Math.min(5, STR_COST[st][0] + (ck === "streng" ? 1 : ck === "aus" ? -1 : 0)), Math.min(5, STR_COST[st][1] + (ck === "streng" ? 1 : ck === "aus" ? -1 : 0)), Math.min(5, STR_COST[st][2] + (ck === "streng" ? 1 : ck === "aus" ? -1 : 0)))}
    <div class="small muted" style="margin-top:6px">${t("Mehr Gründlichkeit = bessere Ergebnisse, aber länger warten und mehr Tokens (bei Standard-Modellen verbraucht das schneller die Tageslimits; bei Premium kostet es Geld).")}</div></div>`;
}
const FB_MODE = { beides: [t("Beides"), "layers", t("Erst deine Liste, dann sucht Flexano automatisch weitere.")], eigene: [t("Nur meine"), "list-checks", t("Nur die Modelle, die du unten einträgst.")],
  automatisch: [t("Automatisch"), "wand-sparkles", t("Flexano wählt selbst die besten funktionierenden (nach Modell-Scout-Test).")] };
const OPT_BY = { "general.window": { programm: t("Eigenes Programm-Fenster"), browser: t("Tab im Browser") }, "voice.call_model": { schnell: t("Schnell (großes Modell im Hintergrund)"), gruendlich: t("Gründlich (großes Modell antwortet)") },  "appearance.theme": { auto: t("Wie der PC"), zeit: t("Nach Uhrzeit"), sonne: t("Nach Sonne"), light: t("Hell"), dark: t("Dunkel") } };
const OPT_NAMES = { nur_gratis: t("Nur Standard"), gratis_zuerst: t("Standard zuerst"), alle: t("Auch Premium"), sofort: t("Sofort reagieren"), pruefen: t("Erst prüfen, ob ich gemeint bin"),
  eigene: t("Eigene"), automatisch: t("Automatisch"), beides: t("Beides") };
const FB_COST = { nur_gratis: [t("Nur Standard"), "leaf", t("Ersatz kommt nur aus den Standard-Modellen.")],
  gratis_zuerst: [t("Standard zuerst"), "shield-check", t("Erst die Standard-Modelle – Premium nur als letzte Rettung.")], alle: [t("Auch Premium"), "gem", t("Einfach die besten, ob Standard oder Premium. Der Budget-Wächter gilt weiter.")] };
async function renderFallbacks() {
  const mode = get("models.fallback_mode") || "beides", cost = get("models.fallback_cost") || "nur_gratis";
  let fb = {}; try { fb = await api("GET", "/api/fallbacks"); } catch (e) {}
  const chain = (l) => { l = l || []; const short = l.map((m) => prettyModel(m.ref).split(" · ")[0]);
    return l.map((m, i) => `<span class="badge ${m.local ? "" : m.free ? "free" : "prem"}" title="${esc(m.ref)}">${i + 1}. ${esc(short.filter((x) => x === short[i]).length > 1 ? prettyModel(m.ref) : short[i])}${m.local ? " · " + t("lokal") : ""}${m.own ? "" : " ✨"}</span>`).join(" ") || `<span class="small muted">${t("keins")}</span>`; };
  $("fbCard").innerHTML = `<div class="small muted" style="font-weight:700;margin-bottom:6px">${t("WOHER KOMMEN DIE ERSATZ-MODELLE?")}</div>
    <div class="seg">${Object.entries(FB_MODE).map(([k, [l, i]]) => `<button class="${k === mode ? "on" : ""}" onclick="setSetting('models.fallback_mode','${k}').then(renderFallbacks)">${ic(i, "ic sm")} ${l}</button>`).join("")}</div>
    <p class="small muted" style="margin:6px 0 14px">${FB_MODE[mode][2]}</p>
    <div class="small muted" style="font-weight:700;margin-bottom:6px;${mode === "eigene" ? "opacity:.5" : ""}">${t("WAS DARF DIE AUTOMATIK NEHMEN?")}</div>
    <div class="seg" style="${mode === "eigene" ? "opacity:.5;pointer-events:none" : ""}">${Object.entries(FB_COST).map(([k, [l, i]]) => `<button class="${k === cost ? "on" : ""}" onclick="setSetting('models.fallback_cost','${k}').then(renderFallbacks)">${ic(i, "ic sm")} ${l}</button>`).join("")}</div>
    <p class="small muted" style="margin:6px 0 14px">${mode === "eigene" ? t("Gilt nur, wenn die Automatik mitmacht.") : FB_COST[cost][2]}</p>
    <div class="small muted" style="font-weight:700;margin-bottom:6px">${t("SO PROBIERT FLEXANO DIE MODELLE NACHEINANDER")}</div>
    <div style="display:grid;grid-template-columns:110px 1fr;gap:8px 12px;align-items:start;font-size:13px">
      <b>${t("Hauptarbeit")}</b><div class="row" style="gap:4px">${chain(fb.main)}</div><b>${t("Schnell")}</b><div class="row" style="gap:4px">${chain(fb.fast)}</div><b>${t("Prüfer")}</b><div class="row" style="gap:4px">${chain(fb.checker)}</div></div>
    <p class="small muted" style="margin-bottom:0"><span class="badge free">${t("grün")}</span> = ${t("Standard")} · <span class="badge prem">${t("lila")}</span> = ${t("Premium")} · ✨ = ${t("automatisch dazugenommen.")} ${t("Tipp: Unter „Modell-Scout“ testen – dann wählt die Automatik noch besser.")}</p>`;
}
async function setChecker(v) { await setSetting("boost.checker", v); toast(t("Prüfer: {name} – {text}", { name: CHK_INFO[v][0], text: CHK_INFO[v][2] })); renderRegler(); }

// ================================================================ EINSTELLUNGEN: Suche
const PAGE_WORDS = { voice: "stimme sprechen weckwort mikrofon vorlesen sprache diktieren", gallery: "bild musik video lied galerie medien erstellen", local: "lokal ollama offline privat lm studio",
  access: "zugriff rechte ordner berechtigung sicherheit lesen schreiben", remote: "fernzugriff handy remote unterwegs tunnel qr", handy: "handy app android koppeln qr smartphone benachrichtigung teilen", vault: "passwort key tresor geheimnis", look: "aussehen farbe ecken dunkel hell design schrift",
  regler: "regler stärke prüfer premium gratis ultra schnell", models: "api key modelle anbieter fallback ersatz", stats: "kosten nutzung abrechnung tokens", calendar: "kalender termin erinnerung urlaub", assistent: "assistent nachrichten antworten whatsapp mail posteingang tag planen briefing schreibstil",
  channels: "telegram discord slack signal email kanäle", memory: "gedächtnis lernen merken skills", auto: "zeitplan mithilfe automatik", agents: "team agenten" };
function filterSettings(q) {
  q = q.toLowerCase().trim();
  let hint = $("setPages"); if (!hint) { hint = document.createElement("div"); hint.id = "setPages"; hint.className = "row"; hint.style.marginBottom = "12px"; $("allForm").parentElement.insertBefore(hint, $("allForm")); }
  const pages = q.length < 2 ? [] : Object.keys(PAGES).filter((p) => PAGES[p][1].toLowerCase().includes(q) || (PAGE_WORDS[p] || "").includes(q));
  hint.innerHTML = pages.length ? `<span class="small muted">${t("Auch hier:")}</span>` + pages.map((p) => `<button class="btn sm" onclick="show('${p}')">${ic(PAGE_IC[p] || "sparkles", "ic sm")} ${PAGES[p][1]}</button>`).join("") : "";
  const form = $("allForm");
  form.querySelectorAll("label.f, .grid > div").forEach((el) => { el.style.display = !q || el.textContent.toLowerCase().includes(q) ? "" : "none"; });
  form.querySelectorAll("h2").forEach((h) => { const g = h.nextElementSibling; const any = g && [...g.children].some((c) => c.style.display !== "none"); h.style.display = !q || any || h.textContent.toLowerCase().includes(q) ? "" : "none"; if (g) g.style.display = h.style.display; });
}
