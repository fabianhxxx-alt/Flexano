// Flexano Dashboard – Teil: Galerie, lokale KI, Zugriff, Fernzugriff, Lernen, Einstellungen, Team, Skills
// Alle Teile werden in Reihenfolge (app.js, dann js/*.js nach Namen) zu EINEM Skript zusammengesetzt –
// gemeinsame Namen (S, $, t, api …) kommen aus app.js.

// ================================================================ GALERIE & MEDIEN
let MEDIA = { items: [], providers: {} }, GTAB = "", MKIND = "image";
document.querySelectorAll("#galTab button").forEach((b) => (b.onclick = () => { GTAB = b.dataset.v; document.querySelectorAll("#galTab button").forEach((x) => x.classList.toggle("on", x === b)); drawMediaGallery(); }));
document.querySelectorAll("#mkKind button").forEach((b) => (b.onclick = () => { MKIND = b.dataset.v; document.querySelectorAll("#mkKind button").forEach((x) => x.classList.toggle("on", x === b)); mkProviders(); }));
async function loadMediaGallery() { MEDIA = await api("GET", "/api/media"); mkProviders(); drawMediaGallery(); loadStudio(); }
async function loadStudio() {
  const st = STUDIO = await api("GET", "/api/studio");
  const sel = (key, label, list) => `<label class="f"><span>${label}</span><select data-k="${key}">${list.map(([v, l, ok]) => `<option value="${v}" ${st.settings[key] === v ? "selected" : ""} ${ok === false ? "disabled" : ""}>${esc(l)}</option>`).join("")}</select></label>`;
  const eng = (kind, auto) => (auto ? [["auto", t("Automatisch (beste verfügbare)")]] : []).concat((st.engines[kind] || []).map((e) => [e.id, e.label + (e.ready ? "" : " – " + e.note), e.ready]));
  $("studioForm").innerHTML = sel("image", "🖼️ " + t("Bilder"), eng("image", true)) + sel("music", "🎵 " + t("Musik"), eng("music", true)) +
    sel("video", "🎬 " + t("Videos"), eng("video", true)) + sel("model3d", "🧊 " + t("3D-Modelle"), eng("model3d")) +
    sel("text_model", "🧠 " + t("Text-Modell für Baupläne & Code"), [["", t("Automatisch (Code-Modell)")]].concat(st.models.map((m) => [m, m]))) +
    sel("image_edit", "🖌️ " + t("KI-Bildbearbeitung"), [["", t("Automatisch")], ["gemini", "Google Gemini"], ["openai", "OpenAI"]]);
}
async function studioSave() {
  const body = {}; document.querySelectorAll("#studioForm select").forEach((s) => { body[s.dataset.k] = s.value; });
  STUDIO = await api("POST", "/api/studio", body); toast(t("Gespeichert"));
}
function mkProviders() {
  const ps = MEDIA.providers[MKIND] || [];
  $("mkProv").innerHTML = `<option value="auto">${t("Automatisch (beste verfügbare)")}</option>` + ps.map((p) => `<option value="${p.id}" ${p.ready ? "" : "disabled"}>${p.label}${p.ready ? "" : " – " + p.note}</option>`).join("");
  $("mkSecW").style.display = MKIND === "image" ? "none" : ""; $("mkSec").value = MKIND === "video" ? 10 : 30;
  $("mkInfo").innerHTML = (MKIND === "image" ? t("Bilder: Pollinations geht auch ohne Key.") + " " : MKIND === "music" ? t("Musik: Ohne Key komponiert Flexano selbst eine Melodie (einfacher Synthesizer). Mit Pollinations-Key echte KI-Musik (Lyria, ElevenLabs).") + " " : t("Videos: Ohne Key macht Flexano ein Video aus KI-Bildern mit Kamerafahrten und Musik. Mit Pollinations-Key echte KI-Videos (Veo, Wan, Seedance, Kling).") + " ")
    + (ps.some((p) => p.id === "pollinations_key" && !p.ready) ? `<a href="https://enter.pollinations.ai/keys" target="_blank">${t("Key holen")} ↗</a> <input type="password" id="pollKey" placeholder="${t("Pollinations-Key einfügen")}" style="width:220px;display:inline-block;margin-left:6px"><button class="btn sm" onclick="savePollKey()">${t("Speichern")}</button>` : "");
}
async function savePollKey() { const v = $("pollKey").value.trim(); if (!v) return; await api("POST", "/api/keys/pollinations", { key: v }); toast(t("Pollinations-Key gespeichert")); loadMediaGallery(); }
async function mediaCreate() {
  const prompt = $("mkPrompt").value.trim(); if (!prompt) return toast(t("Bitte beschreiben, was entstehen soll."));
  const b = $("mkBtn"); b.disabled = true; b.innerHTML = `<span class="spin"></span> ${MKIND === "image" ? t("male …") : MKIND === "music" ? t("komponiere …") : t("drehe Video … (einige Minuten)")}`;
  try { const r = await api("POST", "/api/media/create", { kind: MKIND, prompt, provider: $("mkProv").value, seconds: +$("mkSec").value }); toast("✨ " + t("Fertig (über {name})", { name: r.provider })); $("mkPrompt").value = ""; GTAB = ""; await loadMediaGallery(); }
  catch (e) {} finally { b.disabled = false; b.innerHTML = `${ic("wand-sparkles", "ic sm")} ${t("Erstellen")}`; }
}
function drawMediaGallery() {
  const items = MEDIA.items.filter((x) => !GTAB || x.kind === GTAB);
  $("galCount").textContent = t("{n} Datei(en)", { n: items.length });
  $("galGrid").innerHTML = items.map((x) => { const f = `/api/file?path=${encodeURIComponent(x.path)}`; return `<div class="gitem">
    ${x.kind === "image" ? `<img src="${f}" loading="lazy" onclick="showOpen('${esc(x.path.replace(/'/g, "\\'"))}');show('show')">` : x.kind === "video" ? `<video src="${f}" controls preload="metadata"></video>` : `<div class="gm">${ic("music")}</div><audio src="${f}" controls preload="none"></audio>`}
    <div class="gi"><span title="${esc(x.name)}">${esc(x.name.replace(/^\d{8}-\d{6}_/, ""))}</span><a class="btn sm ghost" href="${f}" download>${ic("download", "ic sm")}</a><button class="btn sm ghost" onclick="galDel('${esc(x.path.replace(/'/g, "\\'"))}')">${ic("trash-2", "ic sm")}</button></div></div>`; }).join("")
    || `<p class="muted">${t("Noch nichts erstellt. Probier oben z. B. „Ein Leuchtturm im Sonnenuntergang“.")}</p>`;
}
async function galDel(p) { if (!await fxConfirm(t("Datei löschen?"), { danger: true, ok: t("Ja") })) return; await api("DELETE", "/api/media?path=" + encodeURIComponent(p)); loadMediaGallery(); }

// ================================================================ LOKALE KI
let LOCAL = null;
async function loadLocal() {
  LOCAL = await api("GET", "/api/local"); const h = LOCAL.hardware, rec = LOCAL.recommend, ol = LOCAL.engines.ollama;
  const eng = Object.entries(LOCAL.engines).map(([k, e]) => `<span class="badge ${e.running ? "ok" : ""}"><span class="dot ${e.running ? "ok" : ""}"></span> ${{ ollama: "Ollama", lmstudio: "LM Studio", llamacpp: "llama.cpp", jan: "Jan" }[k]} ${e.running ? t("läuft") : t("aus")}</span>`).join(" ");
  const inst = [].concat(...Object.entries(LOCAL.engines).map(([k, e]) => e.models.map((m) => ({ ...m, eng: k }))));
  $("localBox").innerHTML = `<div class="kpis">${kpi("cpu", t("Dein PC"), `${h.ram_gb} GB`, `${t("{n} Kerne", { n: h.cpus })} · ${h.gpu || t("keine Grafikkarte")}`, h.ram_gb < 4 ? "warn" : "good")}
      ${kpi("hard-drive", t("Lokale Modelle"), inst.length, eng.replace(/<[^>]+>/g, "").trim().slice(0, 60))}
      <div class="kpi"><div class="kh"><span class="kic">${ic("shield")}</span>${t("Nur lokal (offline)")}</div><label class="row" style="margin-top:12px;gap:8px"><span class="switch"><input type="checkbox" ${LOCAL.local_only ? "checked" : ""} onchange="setSetting('models.local_only',this.checked).then(loadLocal);toast(this.checked?${esc(JSON.stringify(t("Nur lokal: nichts verlässt mehr deinen PC")))}:${esc(JSON.stringify(t("Cloud-Modelle wieder erlaubt")))})"><i></i></span><b>${LOCAL.local_only ? t("an") : t("aus")}</b></label><div class="kf">${t("Nichts verlässt deinen PC")}</div></div></div>
    <div class="card hl">${`<div class="panelhead"><b><span class="hic">${ic("info")}</span>${t("Einschätzung für deinen PC: {stufe}", { stufe: esc(rec.level) })}</b></div>`}<p style="margin:0">${esc(rec.hint)}</p></div>
    <div class="grid2"><div class="card"><div class="panelhead"><b><span class="hic">${ic("download")}</span>${t("Empfohlene Modelle")}</b></div>
      ${ol.running ? rec.models.map(([n, size, d]) => { const p = LOCAL.pulls[n]; return `<div class="row between" style="padding:8px 0;border-bottom:1px solid var(--line)"><span><b>${n}</b> <span class="small muted">· ${size} · ${d}</span>${p && p.status !== "fertig" ? `<div class="meter"><i style="width:${p.pct}%"></i></div><div class="small muted">${esc(p.status)} ${p.pct}%</div>` : ""}</span>
        ${inst.some((m) => m.name.startsWith(n)) ? `<span class="badge ok">${t("installiert")}</span>` : `<button class="btn sm pri" onclick="localPull('${n}',this)">${ic("download", "ic sm")} ${t("Laden")}</button>`}</div>`; }).join("")
        : `${/Windows|Macintosh|Mac OS/.test(navigator.userAgent) ? `<p class="small">${t("Ollama läuft nicht. Lade es einmalig herunter:")} <a href="https://ollama.com/download" target="_blank">ollama.com/download</a> – ${t("installieren und starten.")}</p>` : `<p class="small">${t("Ollama läuft nicht. So installierst du es (einmalig, im Terminal):")}</p><pre class="mono" style="user-select:all">curl -fsSL https://ollama.com/install.sh | sh</pre>`}<p class="small muted">${t("Danach diese Seite neu laden. Alternativ: LM Studio (lmstudio.ai) oder Jan (jan.ai) starten – Flexano erkennt sie automatisch.")}</p>`}
      <div class="row" style="margin-top:10px"><input type="text" id="pullName" placeholder="${t("anderes Modell, z. B. qwen3:1.7b")}" style="flex:1"><button class="btn sm" onclick="localPull($('pullName').value,this)" ${ol.running ? "" : "disabled"}>${t("Laden")}</button></div></div>
    <div class="card"><div class="panelhead"><b><span class="hic">${ic("hard-drive")}</span>${t("Installiert")}</b></div>
      ${inst.map((m) => { const ref = `${m.eng}:${m.name}`, roles = Object.entries(LOCAL.in_roles).filter(([, l]) => l.includes(ref)).map(([k]) => ({ free_main: t("Haupt"), free_fast: t("Schnell"), free_checker: t("Prüfer"), vision: t("Bilder"), local: t("Lokal") }[k])); return `<div style="padding:8px 0;border-bottom:1px solid var(--line)">
        <div class="row between"><b>${esc(m.name)}</b><span class="row" style="gap:4px"><span class="badge">${t("lokal")}</span>${roles.map((r) => `<span class="badge ok">${r}</span>`).join("")}</span></div>
        <div class="row" style="gap:6px;margin-top:6px"><button class="btn sm" onclick="localUse('${ref}','main')">${t("Als Hauptmodell")}</button><button class="btn sm" onclick="localUse('${ref}','fallback')">${t("Als Ersatz")}</button><button class="btn sm" onclick="localUse('${ref}','fast')">${t("Schnellmodell")}</button>
        ${m.eng === "ollama" ? `<button class="btn sm bad" onclick="localDel('${esc(m.name)}')">${ic("trash-2", "ic sm")}</button>` : ""}</div></div>`; }).join("") || `<p class="small muted">${t("Noch keine lokalen Modelle.")}</p>`}</div></div>`;
}
async function localPull(n, b) { if (!n) return; b.disabled = true; await api("POST", "/api/local/pull", { name: n }); toast(t("Lade {name} … (Fortschritt erscheint hier)", { name: n })); }
async function localUse(ref, role) { await api("POST", "/api/local/use", { ref, role }); await refresh(); toast(t("Fest eingetragen") + " ✔"); loadLocal(); }
async function localDel(n) { if (!await fxConfirm(t("{name} löschen?", { name: n }), { danger: true, ok: t("Ja") })) return; await api("DELETE", "/api/local/" + n); loadLocal(); }

// ================================================================ ZUGRIFF & RECHTE
const SCOPE_INFO = { lesen_ueberall: [t("Überall lesen"), "eye", t("Darf überall schauen, verändern nur im Arbeitsordner – sonst fragt es. Empfohlen.")], arbeitsordner: [t("Nur Arbeitsordner"), "folder-lock", t("Sieht und ändert nur seinen eigenen Ordner.")],
  ordner: [t("Ausgewählte Ordner"), "folder-plus", t("Nur die Ordner, die du unten freigibst (+ Arbeitsordner).")], ganzer_pc: [t("Ganzer PC"), "monitor", t("Darf überall lesen und schreiben (mit den Rechten unten).")] };
const LEVEL_ACC = { voll: [t("Voller Zugriff"), "lock-open", t("Macht alles ohne Nachfrage. Nur für Profis.")], klug: [t("Auto"), "brain-circuit", t("Harmloses selbst, Riskantes fragen, Gefährliches ablehnen (KI-Prüfung).")],
  ohne_loeschen: [t("Bearbeiten, nichts löschen"), "archive", t("Legt Dateien an und bearbeitet sie ohne Nachfrage, fragt bei allem anderen – Löschen ist gesperrt.")],
  nachfragen: [t("Nachfragen"), "shield-check", t("Fragt bei allem, was etwas verändert. Empfohlen.")], nur_lesen: [t("Nur lesen"), "eye", t("Schaut nur, verändert nichts, führt nichts aus.")], aus: [t("Komplett geschützt"), "eye-off", t("Keine Datei- und PC-Werkzeuge – Flexano kann am PC nichts tun.")] };
const ACC_ORDER = ["aus", "nur_lesen", "nachfragen", "ohne_loeschen", "klug", "voll"];
function drawAccPill() {
  if (!S || !$("accPill")) return;
  const lv = get("access.level") || "nachfragen", [l, i] = LEVEL_ACC[lv] || LEVEL_ACC.nachfragen;
  $("accPill").innerHTML = `${ic(i)} ${l}`;
  $("accPill").classList.toggle("warn", lv === "voll");
  $("accPop").innerHTML = `<div class="small muted" style="padding:6px 10px 2px;font-weight:600">${t("Was darf Flexano auf diesem PC?")}</div>` +
    ACC_ORDER.map((k) => `<div class="opt ${k === lv ? "on" : ""}" onclick="setAcc('${k}')">${ic(LEVEL_ACC[k][1])}<div><b>${LEVEL_ACC[k][0]}${k === lv ? " ✓" : ""}</b><small>${LEVEL_ACC[k][2]}</small></div></div>`).join("") +
    `<div class="opt" onclick="closePops();show('access')">${ic("settings")}<div><b>${t("Mehr: Ordner & Rechte")}</b><small>${t("Wo Flexano lesen und schreiben darf")}</small></div></div>`;
}
async function setAcc(k) {
  if (k === "voll" && !await fxConfirm(t("Voller Zugriff: Flexano macht dann alles ohne Nachfrage – auch Löschen und Programme ausführen. Nach 24 Stunden stellt es sich von selbst wieder auf „Klug“. Wirklich?"), { danger: true, ok: t("Ja") })) return;
  closePops(); await setSetting("access.level", k); drawAccPill(); toast("🛡 " + LEVEL_ACC[k][0]);
}
async function accPreset(full) {
  if (full && !await fxConfirm(t("Volle Kontrolle: Flexano darf dann am ganzen PC alles – Programme bedienen, installieren, Einstellungen ändern, Dateien überall ändern – ohne nachzufragen.\n\nGeschützt bleiben nur deine Keys und der Tresor. Einschalten?"))) return;
  await setSetting("access.scope", full ? "ganzer_pc" : "lesen_ueberall"); await setSetting("access.level", full ? "voll" : "nachfragen");
  if (full) await setSetting("tools.enabled", S.tool_groups);
  toast(full ? "⚡ " + t("Volle Kontrolle an – Flexano arbeitet wie ein Mitarbeiter am PC") : "🛡 " + t("Sicher: Flexano fragt vor Änderungen nach")); loadAccess(); if ($("vAccess")) drawVoiceAccess();
}
async function loadAccess() {
  await refresh(); const sc = get("access.scope") || "lesen_ueberall", lv = get("access.level") || "nachfragen";
  const full = sc === "ganzer_pc" && lv === "voll", safe = sc === "lesen_ueberall" && lv === "nachfragen";
  let names = []; try { names = (await api("GET", "/api/vault")).map((x) => x.name); } catch (e) {}
  const hasAdmin = names.includes(get("access.sudo_secret") || "Admin-Passwort");
  if (!$("accPresets")) $("accScope").closest(".card").insertAdjacentHTML("beforebegin", `<div id="accPresets"></div>`);
  $("accPresets").innerHTML = `<div class="levels" style="margin-bottom:14px">
      <div class="lv ${safe ? "on" : ""}" onclick="accPreset(false)"><b>${ic("shield-check")}</b><div style="font-weight:700">${t("Sicher (empfohlen)")}</div><div class="muted small">${t("Schaut überall, verändert nur nach Nachfrage.")}</div></div>
      <div class="lv ${full ? "on" : ""}" onclick="accPreset(true)"><b>${ic("zap")}</b><div style="font-weight:700">${t("Volle Kontrolle")}</div><div class="muted small">${t("Wie ein Mitarbeiter am PC: darf alles – Programme bedienen, installieren, Geräte & Einstellungen – ohne Nachfrage.")}</div></div></div>
    <div class="card ${hasAdmin ? "" : "hl"}" style="margin-bottom:14px"><div class="row between"><span class="row" style="gap:10px">${ic(hasAdmin ? "circle-check" : "key-round")}<span><b>${t("Admin-Rechte (sudo)")}</b>
      <div class="small muted">${hasAdmin ? t("Dein PC-Passwort liegt sicher im Tresor – Flexano kann installieren und Systemänderungen machen, ohne es zu sehen.") : t("Für Installationen und Systemänderungen braucht Flexano dein PC-Passwort. Es kommt verschlüsselt in den Tresor – Flexano sieht es nie.")}</div></span></span>
      ${hasAdmin ? `<button class="btn sm" onclick="show('vault')">${t("Im Tresor ansehen")}</button>` : `<button class="btn sm pri" onclick="show('vault');setTimeout(()=>{$('vName').value='${esc(get("access.sudo_secret") || "Admin-Passwort")}';$('vKind').value='passwort';$('vVal').focus()},300)">${t("Passwort hinterlegen")}</button>`}</div></div>`;
  $("accScope").innerHTML = Object.entries(SCOPE_INFO).map(([k, [l, i, d]]) => `<div class="lv ${k === sc ? "on" : ""}" onclick="setSetting('access.scope','${k}').then(loadAccess)"><b>${ic(i)}</b><div style="font-weight:600">${l}</div><div class="muted small">${d}</div></div>`).join("");
  $("accLevel").innerHTML = Object.entries(LEVEL_ACC).map(([k, [l, i, d]]) => `<div class="lv ${k === lv ? "on" : ""}" onclick="setSetting('access.level','${k}').then(loadAccess)"><b>${ic(i)}</b><div style="font-weight:600">${l}</div><div class="muted small">${d}</div></div>`).join("");
  const paths = get("access.paths") || [];
  $("accPaths").innerHTML = `<div class="small muted" style="font-weight:700;margin-bottom:6px">${t("FREIGEGEBENE ORDNER")}${sc === "ordner" ? "" : " " + t("(gelten bei „Ausgewählte Ordner“)")}</div>
    <div class="list">${[S.paths.workspace + " " + t("(Arbeitsordner)"), ...paths].map((p, i) => `<div><span class="mono">${esc(p)}</span>${i ? `<button class="btn sm bad" onclick="accDel(${i - 1})">${ic("x", "ic sm")}</button>` : ""}</div>`).join("")}</div>
    <div class="row" style="margin-top:8px"><input type="text" id="accNew" placeholder="${t("z. B. ~/Dokumente/Firma")}" style="flex:1" onkeydown="if(event.key==='Enter')accAdd()"><button class="btn" onclick="accAdd()">${ic("plus", "ic sm")} ${t("Freigeben")}</button></div>`;
}
async function accAdd() { const v = $("accNew").value.trim(); if (!v) return; await setSetting("access.paths", [...(get("access.paths") || []), v]); loadAccess(); }
async function accDel(i) { const l = [...(get("access.paths") || [])]; l.splice(i, 1); await setSetting("access.paths", l); loadAccess(); }

// ================================================================ FERNZUGRIFF
async function loadRemote() {
  const r = await api("GET", "/api/remote");
  setTimeout(() => drawRemoteSec(r), 0);
  $("remoteBox").innerHTML = `<div class="grid2" style="align-items:start">
    <div class="card"><div class="panelhead"><b><span class="hic">${ic("wifi")}</span>${t("Im Heimnetz")}</b><label class="row" style="gap:8px"><span class="switch"><input type="checkbox" ${r.lan ? "checked" : ""} onchange="remoteLan(this.checked)"><i></i></span></label></div>
      <p class="small muted" style="margin-top:0">${t("Handy/Tablet im selben WLAN. Schnell und privat – nichts geht ins Internet.")}</p>
      ${r.lan ? `<div class="row" style="gap:16px;align-items:flex-start"><div class="qrbox">${r.lan_qr}</div><div><div class="small muted">${t("Adresse")}</div><b class="mono" style="user-select:all">${esc(r.lan_url)}</b><div class="small muted" style="margin-top:10px">${t("Mit dem Handy abscannen, dann Passwort eingeben.")}</div></div></div>` : ""}</div>
    <div class="card"><div class="panelhead"><b><span class="hic">${ic("cloud")}</span>${t("Von überall (Tunnel)")}</b><label class="row" style="gap:8px"><span class="switch"><input type="checkbox" ${r.tunnel ? "checked" : ""} onchange="remoteTunnel(this.checked,this)"><i></i></span></label></div>
      <p class="small muted" style="margin-top:0">${t("Sicherer Tunnel über Cloudflare (ohne Konto). Funktioniert auch unterwegs mit mobilen Daten. Die Adresse ändert sich bei jedem Start.")}${r.cloudflared ? "" : " " + t("Beim ersten Einschalten wird das Tunnel-Programm „cloudflared“ (ca. 35 MB, direkt von Cloudflare/GitHub) heruntergeladen.")}</p>
      ${r.tunnel ? `<div class="row" style="gap:16px;align-items:flex-start"><div class="qrbox">${r.tunnel_qr}</div><div><div class="small muted">${t("Adresse")}</div><b class="mono" style="user-select:all;word-break:break-all">${esc(r.tunnel_url)}</b></div></div>` : ""}
      ${r.error ? `<p class="small" style="color:var(--bad)">${esc(r.error)}</p>` : ""}</div></div>
    <div class="card"><div class="panelhead"><b><span class="hic">${ic("lock-keyhole")}</span>${t("Passwort für den Fernzugriff")}</b></div>
      ${r.password_set ? `<div class="row"><span class="small muted">${t("Aktuell:")}</span><b class="mono" id="rpw" style="filter:blur(5px);cursor:pointer" onclick="this.style.filter=''" title="${t("Klicken zum Anzeigen")}">${esc(r.password)}</b>
        <button class="btn sm" onclick="remotePw(true)">${ic("refresh-cw", "ic sm")} ${t("Neues erzeugen")}</button><button class="btn sm" onclick="remotePw(false)">${ic("pencil", "ic sm")} ${t("Eigenes setzen")}</button></div>` : `<p class="small muted">${t("Wird beim Einschalten automatisch erzeugt.")}</p>`}
      <p class="small muted" style="margin-bottom:0">${t("Am PC selbst brauchst du kein Passwort. Von anderen Geräten einmal eingeben – danach bleibt man 90 Tage angemeldet. Tipp: Telegram ist die einfachste Art, Flexano unterwegs zu nutzen.")}</p></div>`;
}
async function remoteLan(on) { const r = await api("POST", "/api/remote/lan", { on }); toast(on ? t("Heimnetz an – Flexano startet neu (10 Sek.)") : t("Heimnetz aus – Flexano startet neu")); setTimeout(() => location.reload(), 9000); }
async function remoteTunnel(on, el) { el.disabled = true; $("remoteBox").insertAdjacentHTML("afterbegin", `<p class="small muted"><span class="spin"></span> ${on ? t("Starte Tunnel … (bis zu 1 Minute)") : t("Beende Tunnel …")}</p>`); await api("POST", "/api/remote/tunnel", { on }); loadRemote(); }
async function remotePw(gen) { const body = gen ? { new: true } : { password: await fxPrompt(t("Neues Passwort (mind. 6 Zeichen):")) || "" }; if (!gen && body.password.length < 6) return; await api("POST", "/api/remote/password", body); toast(t("Passwort geändert")); loadRemote(); }

// ================================================================ LERNEN (Gedächtnis-Seite)
function learnCard() {
  if ($("learnBox")) return renderLearn();
  const c = document.createElement("div"); c.className = "card hl"; c.id = "learnBox";
  const first = document.querySelector("#p-memory .card"); first.parentElement.insertBefore(c, first); renderLearn();
}
function renderLearn() {
  const m = get("learning.mode") || "alles";
  $("learnBox").innerHTML = `<div class="panelhead"><b><span class="hic">${ic("brain")}</span>${t("Was soll Flexano lernen?")}</b></div>
    <div class="seg">${[["alles", t("Alles")], ["nur_skills", t("Nur Skills")], ["nichts", t("Nichts")]].map(([v, l]) => `<button class="${m === v ? "on" : ""}" onclick="setSetting('learning.mode','${v}').then(renderLearn)">${l}</button>`).join("")}</div>
    <p class="small muted">${{ alles: t("Lernt Skills (Anleitungen), Fakten über dich, Notizen über den PC und Lektionen aus Fehlern."), nur_skills: t("Lernt nur Anleitungen für Aufgaben – nichts Persönliches."), nichts: t("Lernt gar nichts dazu. Alles bleibt, wie es ist.") }[m]}</p>
    ${m === "alles" ? `<div class="row" style="gap:18px">${[["learning.remember_user", t("Dinge über mich")], ["learning.remember_env", t("Dinge über den PC")], ["learning.learn_from_mistakes", t("Lektionen aus Fehlern")], ["learning.auto_skills", t("Skills")]].map(([k, l]) => `<label class="row small" style="gap:6px"><span class="switch"><input type="checkbox" ${get(k) !== false ? "checked" : ""} onchange="setSetting('${k}',this.checked)"><i></i></span>${l}</label>`).join("")}</div>` : ""}`;
}

// ================================================================ EINFACHE ANSICHT
function toggleMore(b) {
  const sec = b.closest("section"), on = sec.classList.toggle("showadv");
  b.querySelector("span").textContent = on ? t("Weniger anzeigen") : t(b.dataset.l);
}
function setSimple(v) { lookSet("simple", !!v); toast(v ? t("Einfache Ansicht: nur das Wichtigste") : t("Alles wird angezeigt")); if ($("p-models").classList.contains("on")) renderModels(true); updateNav(); }
function chatMenu(ev) {
  ev.stopPropagation();
  popMenu(ev, [["glasses", INCOG ? t("Inkognito ausschalten") : t("Inkognito einschalten"), toggleIncog], ["volume-2", SPEAK ? t("Antworten vorlesen: an → aus") : t("Antworten vorlesen: aus → an"), toggleSpeak],
    ["bell", t("Benachrichtigungen einstellen"), () => show("push")], ["download", t("Gespräch exportieren"), exportChat], ["pencil", t("Gespräch umbenennen"), () => SID && sessMenu(ev, SID)], "-",
    ["gauge", t("Womit arbeite ich gerade?"), () => show("regler")], ["shield", t("Was darf Flexano? ({stufe})", { stufe: (LEVEL_ACC[get("access.level") || "nachfragen"] || ["?"])[0] }), () => show("access")]]);
}

// ================================================================ EINSTELLUNGS-ZENTRALE
const SEC_NAME = { general: t("Allgemein"), regler: t("Regler"), boost: t("Stärke, Prüfer & Booster"), models: t("Modelle"), chat: t("Chat"), learning: t("Lernen"), access: t("Zugriff & Rechte"), vault: t("Tresor"),
  calendar: t("Kalender"), voice: t("Sprechen & Stimme"), media: t("Bilder, Musik & Videos"), helper: t("Mithilfe"), browser: t("Browser"), show: t("Anzeige"), ask: t("Rückfragen"), agents: t("Sub-Agenten"), budget: t("Budget"),
  nightshift: t("Schlafen"), security: t("Sicherheit"), tools: t("Werkzeuge"), telegram: t("Telegram"), scheduler: t("Zeitplan"), server: t("Dashboard"), appearance: t("Aussehen"), push: t("Benachrichtigungen") };
function hubCard([p, ht, d]) {
  const badge = { doctor: "cntDoctor", plugins: "cntPlugins", channels: "cntChannels" }[p];
  const n = badge && $(badge) && !$(badge).classList.contains("hide") ? $(badge).textContent : "";
  return `<div class="hubcard" onclick="show('${p}')"><span class="hc">${ic(PAGE_IC[p] || "settings")}</span><div><b>${ht}</b><small>${d}</small></div>${n ? `<span class="cnt">${esc(n)}</span>` : ""}</div>`;
}
async function loadHub() {
  await refresh();
  // Was du oft öffnest, rutscht nach oben; oft genutztes aus „Erweitert“ kommt zu „Häufig gebraucht“
  const byUse = (l) => l.map((x, i) => [x, i]).sort((a, b) => (useCount(b[0][0]) - useCount(a[0][0])) || (a[1] - b[1])).map((x) => x[0]);
  const promoted = HUB_ADV.filter((x) => useCount(x[0]) >= 5 && x[0] !== "settings");
  const top = byUse([...HUB_TOP, ...HUB_MID.filter((x) => useCount(x[0]) >= 5), ...promoted]);
  $("hubCommon").innerHTML = top.map(hubCard).join("");
  $("hubMid").innerHTML = byUse(HUB_MID.filter((x) => !top.includes(x))).map(hubCard).join("");
  $("hubAdv").innerHTML = byUse(HUB_ADV.filter((x) => !top.includes(x))).map(hubCard).join("");
  $("simpleSw").checked = LOOK.simple !== false;
  let open = false; try { open = localStorage.getItem("flexano-adv") === "1"; } catch (e) {}
  $("hubAdv").classList.toggle("hide", !open); $("advBtn").classList.toggle("open", open);
  if ($("hubSearch").value) hubSearch($("hubSearch").value);
}
function toggleAdv() { const open = $("hubAdv").classList.toggle("hide") === false; $("advBtn").classList.toggle("open", open); try { localStorage.setItem("flexano-adv", open ? "1" : "0"); } catch (e) {} }
function hubSearch(q) {
  q = q.toLowerCase().trim();
  $("hubMain").classList.toggle("hide", !!q);
  if (!q) { $("hubResults").innerHTML = ""; return; }
  const all = [...HUB_COMMON, ...HUB_ADV, ["calendar", t("Kalender"), t("Termine & Erinnerungen")], ["gallery", t("Galerie & Medien"), t("Bilder, Musik, Videos")], ["memory", t("Gedächtnis & Lernen"), t("Was Flexano weiß und lernt")]];
  const pages = all.filter(([p, pt, d]) => (pt + " " + d + " " + (PAGE_WORDS[p] || "")).toLowerCase().includes(q));
  const hits = Object.entries(S.schema).filter(([k, [label, help]]) => (t(label) + " " + t(help) + " " + k).toLowerCase().includes(q));
  const bySec = {}; hits.forEach(([k]) => (bySec[k.split(".")[0]] = bySec[k.split(".")[0]] || []).push(k));
  $("hubResults").innerHTML = (pages.length ? `<div class="hres"><div class="where">${ic("layout-dashboard", "ic sm")} ${t("Bereiche")}</div><div class="hubgrid">${pages.map(hubCard).join("")}</div></div>` : "")
    + (hits.length ? `<div class="hres"><div class="where">${ic("sliders-horizontal", "ic sm")} ${t("{n} Einstellung(en) – direkt hier ändern", { n: hits.length })}</div>${Object.entries(bySec).map(([sec, keys]) =>
      `<div class="card"><div class="where" style="margin-top:0">${esc(SEC_NAME[sec] || sec)}</div><div class="grid">${keys.map(field).join("")}</div></div>`).join("")}</div>` : "")
    || `<p class="muted">${t("Nichts gefunden für „{q}“. Tipp: kürzeres Wort probieren.", { q: esc(q) })}</p>`;
}

// ================================================================ TEAM-STAMMBAUM
let TEAM = null, TSEL = null, TZOOM = 1, TAUTO = true;
const NW = 200, NH = 104, GX = 26, GY = 74;
async function loadTeam() {
  TEAM = await api("GET", "/api/team");
  $("tplTeam").innerHTML = `<option value="">📦 ${t("Team-Vorlage …")}</option>` + Object.entries(TEAM.templates).map(([k, l]) => `<option value="${k}">${esc(l)}</option>`).join("");
  drawTree();
  if (TSEL !== null) teamEdit(TSEL);
}
function shortModel(ref) { return ref ? prettyModel(ref).split(" · ")[0] : t("Standard"); }
function drawTree() {
  const agents = TEAM.agents, names = new Set(agents.map((a) => a.name));
  const kids = (p) => agents.filter((a) => (names.has(a.parent) ? a.parent : "") === p);
  const pos = {};
  const width = (n) => { const k = kids(n); return k.length ? k.reduce((s, c) => s + width(c.name), 0) : NW + GX; };
  const place = (n, x, d) => {
    const w = width(n); pos[n] = { x: x + w / 2 - NW / 2, y: d * (NH + GY) };
    let cx = x; for (const c of kids(n)) { place(c.name, cx, d + 1); cx += width(c.name); }
  };
  place("", 0, 0);
  const W = Math.max(...Object.values(pos).map((p) => p.x)) + NW + 20, Hh = Math.max(...Object.values(pos).map((p) => p.y)) + NH + 30;
  let svg = `<svg width="${W}" height="${Hh}" style="position:absolute;left:0;top:0;overflow:visible">`;
  for (const a of agents) {
    const p = pos[names.has(a.parent) ? a.parent : ""], c = pos[a.name]; if (!p || !c) continue;
    const x1 = p.x + NW / 2, y1 = p.y + NH, x2 = c.x + NW / 2, y2 = c.y, m = (y1 + y2) / 2;
    svg += `<path class="tlink" data-to="${esc(a.name)}" d="M${x1},${y1} C${x1},${m} ${x2},${m} ${x2},${y2}"/>`;
  }
  svg += "</svg>";
  const st = TEAM.stats || {};
  const node = (a, root) => {
    const p = pos[root ? "" : a.name];
    const runs = root ? "" : (st[a.name] ? `${st[a.name].runs}×` : "");
    return `<div class="tnode ${root ? "root" : ""} ${TSEL === (root ? "" : a.name) ? "sel" : ""}" data-name="${root ? "" : esc(a.name)}" style="left:${p.x}px;top:${p.y}px"
      ${root ? "" : 'draggable="true"'} onclick="teamEdit('${root ? "" : esc(a.name)}')">
      ${runs ? `<span class="tstat" title="${t("so oft eingesetzt")}">${runs}</span>` : ""}
      <div class="ti">${root ? "✚" : esc(a.icon || "🤖")}</div><div class="tn">${esc(root ? TEAM.root.name : a.name)}</div>
      <div class="tr">${esc(root ? t("Chef · verteilt alles") : a.role || a.description || "")}</div>
      <div class="tm" title="${esc(root ? TEAM.root.model : a.model || "")}">${esc(root ? shortModel(TEAM.root.level === 3 ? TEAM.root.premium : TEAM.root.model) : shortModel(a.model))}</div>
      <div class="tadd" title="${t("Unter-Agent hinzufügen")}" onclick="event.stopPropagation();teamNew('${root ? "" : esc(a.name)}')">＋</div></div>`;
  };
  $("treeWrap").style.width = W + "px"; $("treeWrap").style.height = Hh + "px";
  $("treeWrap").innerHTML = svg + node(null, true) + agents.map((a) => node(a, false)).join("");
  watchTreeBox(); if (TAUTO) requestAnimationFrame(teamFit); else setZoom(TZOOM);
  // Ziehen & Ablegen = unterordnen
  document.querySelectorAll(".tnode").forEach((n) => {
    n.addEventListener("dragstart", (e) => e.dataTransfer.setData("text/plain", n.dataset.name));
    n.addEventListener("dragover", (e) => { e.preventDefault(); n.classList.add("drop"); });
    n.addEventListener("dragleave", () => n.classList.remove("drop"));
    n.addEventListener("drop", async (e) => {
      e.preventDefault(); n.classList.remove("drop");
      const who = e.dataTransfer.getData("text/plain"), to = n.dataset.name;
      if (!who || who === to) return;
      try { await api("POST", "/api/team/move", { name: who, parent: to }); toast(t("{wer} → jetzt unter {chef}", { wer: who, chef: to || TEAM.root.name })); loadTeam(); } catch (err) {}
    });
  });
}
function setZoom(z) { TZOOM = Math.min(1.6, Math.max(0.35, z)); $("treeWrap").style.zoom = TZOOM; $("zoomTxt").textContent = Math.round(TZOOM * 100) + " %"; }
function teamZoom(d) { TAUTO = false; setZoom(TZOOM + d); }
let TRO = null;
function watchTreeBox() {
  if (TRO || !window.ResizeObserver) return;
  TRO = new ResizeObserver(() => { if (TAUTO && TEAM) teamFit(); }); TRO.observe($("treeBox"));
}
function teamFit() {
  TAUTO = true; const box = $("treeBox"), w = parseFloat($("treeWrap").style.width) || 1;
  setZoom(Math.min(1, (box.clientWidth - 50) / w));
}
function toggleBox(id) { $(id).classList.toggle("hide"); }
function modelOptions(cur) {
  const ms = TEAM.models || [];
  return `<option value="">${t("Standard (wie Flexano / Regler)")}</option>` + ms.map((m) => `<option value="${esc(m.ref)}" ${m.ref === cur ? "selected" : ""}>${m.free ? "🟢" : "💎"} ${esc(prettyModel(m.ref))}${m.score != null ? " · " + t("Note {n}/4", { n: m.score }) : ""}</option>`).join("")
    + (cur && !ms.some((m) => m.ref === cur) ? `<option value="${esc(cur)}" selected>${esc(cur)}</option>` : "");
}
function teamEdit(name, tab) {
  TSEL = name; document.querySelectorAll(".tnode").forEach((n) => n.classList.toggle("sel", n.dataset.name === name));
  const box = $("teamEdit"); box.classList.remove("hide");
  tab = tab || (box.dataset.agent === String(name) && !box.classList.contains("was-hidden") ? box.dataset.tab : "info"); box.dataset.tab = tab; box.dataset.agent = name;
  const isRoot = name === "";
  const a = isRoot ? { name: TEAM.root.name, icon: "✚", role: t("Chef"), description: t("Bekommt alle Aufgaben und verteilt sie an sein Team."), prompt: get("general.persona") || "", model: TEAM.root.model } : TEAM.agents.find((x) => x.name === name);
  if (!a) return;
  const kids = TEAM.agents.filter((x) => (x.parent || "") === (isRoot ? "" : name));
  const boss = isRoot ? null : (a.parent ? TEAM.agents.find((x) => x.name === a.parent) : { name: TEAM.root.name, icon: "✚" });
  const st = (TEAM.stats || {})[name];
  const tabs = [["info", "👤 " + t("Steckbrief")], ["edit", "⚙️ " + t("Einstellen")], ["chat", "💬 " + t("Schreiben")]];
  let body = "";
  if (tab === "info") body = `
    <div class="tprof"><div class="tav">${esc(a.icon || "🤖")}</div><div><b style="font-size:16px">${esc(a.name)}</b><div class="small muted">${esc(a.role || t("ohne Rolle"))}</div></div></div>
    <dl class="tdl">
      <dt>${t("Wofür")}</dt><dd>${esc(a.description || "– " + t("noch nicht beschrieben") + " –")}</dd>
      <dt>${t("Wer ich bin")}</dt><dd>${a.prompt ? esc(a.prompt).replace(/\n/g, "<br>") : `<span class="muted">${t("Keine eigene Persönlichkeit – unter „Einstellen“ beschreiben.")}</span>`}</dd>
      <dt>${t("Denkt mit")}</dt><dd>${esc(a.model ? prettyModel(a.model) : t("dem Standard-Modell"))}${!isRoot && a.regler != null ? " · " + t("Regler {n}", { n: a.regler }) : ""}</dd>
      ${boss ? `<dt>${t("Chef")}</dt><dd><a href="#" onclick="event.preventDefault();teamEdit('${esc(isRoot || !a.parent ? "" : a.parent)}','info')">${esc(boss.icon || "")} ${esc(boss.name)}</a></dd>` : ""}
      <dt>${t("Team")}</dt><dd>${kids.length ? kids.map((k) => `<a href="#" onclick="event.preventDefault();teamEdit('${esc(k.name)}','info')">${esc(k.icon)} ${esc(k.name)}</a>`).join(", ") : `<span class="muted">${t("keine Untergebenen")}</span>`}</dd>
      ${!isRoot ? `<dt>${t("Werkzeuge")}</dt><dd>${(a.tools || []).length ? esc(a.tools.join(", ")) : t("alle")}</dd>` : ""}
      <dt>${t("Einsätze")}</dt><dd>${st ? `${st.runs}× · ${t("zuletzt {wann}", { wann: ago(st.last) })}` : t("noch nie eingesetzt")}</dd>
    </dl>`;
  if (tab === "edit" && isRoot) body = `
    <label class="f"><span>${t("Name des Assistenten")}</span><input type="text" id="teRootName" value="${esc(get("general.name") || "Flexano")}"></label>
    <label class="f"><span>${t("Wer Flexano ist (Persönlichkeit & Art zu antworten)")}</span><textarea id="teRootPersona" rows="6" style="font-family:var(--font);font-size:13px">${esc(get("general.persona") || "")}</textarea></label>
    <p class="small muted">${t("Modell und Regler des Chefs stellst du unter Regler & Modelle ein.")}</p>
    <div class="row"><button class="btn pri" onclick="teamSaveRoot()">${t("Speichern")}</button><button class="btn" onclick="teamNew('')">＋ ${t("Agent darunter")}</button><button class="btn" onclick="show('regler')">⚖️ ${t("Modelle & Regler")}</button></div>`;
  if (tab === "edit" && !isRoot) {
    const desc = new Set(); const addDesc = (n) => TEAM.agents.filter((x) => x.parent === n).forEach((x) => { desc.add(x.name); addDesc(x.name); }); addDesc(name);
    const parents = TEAM.agents.filter((x) => x.name !== name && !desc.has(x.name));
    body = `<div class="row" style="flex-wrap:nowrap"><label class="f" style="width:70px"><span>${t("Symbol")}</span><input type="text" id="teIcon" value="${esc(a.icon)}"></label>
      <label class="f" style="flex:1"><span>${t("Name")}</span><input type="text" id="teName" value="${esc(a.name)}"></label></div>
    <label class="f"><span>${t("Rolle")}</span><input type="text" id="teRole" value="${esc(a.role)}" placeholder="${t("z. B. Recherche, Teamleitung …")}"></label>
    <label class="f"><span>${t("Wofür ist er da?")}</span><input type="text" id="teDesc" value="${esc(a.description)}"></label>
    <label class="f"><span>${t("Wer er ist (Persönlichkeit, Art zu arbeiten, Regeln)")}</span><textarea id="tePrompt" rows="5" style="font-family:var(--font);font-size:13px" placeholder="${t("z. B. „Du bist ein gründlicher Rechercheur. Du nennst immer deine Quellen …“")}">${esc(a.prompt)}</textarea></label>
    <label class="f"><span>${t("Chef")}</span><select id="teParent"><option value="">✚ ${esc(TEAM.root.name)} (${t("Chef")})</option>${parents.map((p) => `<option value="${esc(p.name)}" ${p.name === a.parent ? "selected" : ""}>${esc(p.icon)} ${esc(p.name)}</option>`).join("")}</select></label>
    <label class="f"><span>${t("Modell")}</span><select id="teModel">${modelOptions(a.model)}</select></label>
    <label class="f"><span>${t("Regler (nur für diesen Agenten)")}</span><select id="teRegler"><option value="">${t("wie eingestellt")}</option>${[0, 1, 2, 3].map((n) => `<option ${a.regler === n ? "selected" : ""}>${n}</option>`).join("")}</select></label>
    <details><summary class="small" style="cursor:pointer;margin-bottom:6px"><b>${t("Werkzeuge")}</b> (${(a.tools || []).length || t("alle")})</summary>
      <div class="row" style="gap:2px 10px">${TEAM.tools.map((t) => `<label class="small row" style="gap:4px"><input type="checkbox" class="teTool" value="${t}" ${(a.tools || []).includes(t) ? "checked" : ""}>${t}</label>`).join("")}</div>
      <p class="small muted">${t("Nichts angehakt = alle Werkzeuge. Teamleitungen brauchen „delegate“.")}</p></details>
    <div class="row" style="margin-top:10px"><button class="btn pri" onclick="teamSave('${esc(a.name)}')">${t("Speichern")}</button><button class="btn" onclick="teamNew('${esc(a.name)}')">＋ ${t("Unter-Agent")}</button>
      <button class="btn bad" onclick="teamDel('${esc(a.name)}')">${t("Löschen")}</button></div>`;
  }
  if (tab === "chat") {
    const c = TCHAT[name] || (TCHAT[name] = { sid: null, log: [] });
    body = `<div class="tchat" id="tchatLog">${c.log.map((m) => `<div class="tm ${m.r}">${m.r === "a" ? md(m.t) : esc(m.t)}</div>`).join("") || `<p class="small muted">${isRoot ? t("Schreib {name} direkt – er antwortet in seiner Rolle.", { name: esc(a.name) }) : t("Schreib {name} direkt – er antwortet in seiner Rolle und mit seinen Werkzeugen.", { name: esc(a.name) })}</p>`}</div>
      <div class="row" style="flex-wrap:nowrap;margin-top:8px"><textarea id="tchatIn" rows="2" style="flex:1;font-family:var(--font);font-size:13.5px" placeholder="${t("Nachricht an {name} …", { name: esc(a.name) })}" onkeydown="if(event.key==='Enter'&&!event.shiftKey){event.preventDefault();teamChatSend('${esc(name)}')}"></textarea>
      <button class="btn pri" onclick="teamChatSend('${esc(name)}')">${ic("send-horizontal", "ic sm")}</button></div>
      <div class="row between" style="margin-top:6px"><span class="small muted">${t("Eigenes Gespräch mit diesem Agenten")}</span><button class="btn sm ghost" onclick="TCHAT['${esc(name)}']={sid:null,log:[]};teamEdit('${esc(name)}','chat')">${t("Neu beginnen")}</button></div>`;
  }
  box.innerHTML = `<div class="row between"><b>${esc(a.icon || "🤖")} ${esc(a.name)}${isRoot ? " (" + t("Chef") + ")" : ""}</b><button class="btn sm" onclick="$('teamEdit').classList.add('hide');TSEL=null;document.querySelectorAll('.tnode').forEach((n)=>n.classList.remove('sel'))">✕</button></div>
    <div class="seg ttabs">${tabs.map(([k, l]) => `<button class="${k === tab ? "on" : ""}" onclick="teamEdit('${esc(name)}','${k}')">${l}</button>`).join("")}</div>${body}`;
  if (tab === "chat") { const lg = $("tchatLog"); lg.scrollTop = 1e9; setTimeout(() => $("tchatIn")?.focus(), 50); }
}
var TCHAT = {};  // Gespräche je Agent (Team-Fenster)
async function teamChatSend(name) {
  const inp = $("tchatIn"), text = inp.value.trim(); if (!text) return;
  const c = TCHAT[name]; c.log.push({ r: "u", t: text }); inp.value = "";
  teamEdit(name, "chat"); $("tchatLog").insertAdjacentHTML("beforeend", `<div class="tm a wait"><span class="wdots"><i></i><i></i><i></i><i></i></span> ${t("denkt nach …")}</div>`); $("tchatLog").scrollTop = 1e9;
  let final = "";
  try {
    const r = await fetch("/api/chat", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ message: text, session_id: c.sid, agent: name || undefined }) });
    const rd = r.body.getReader(), dec = new TextDecoder(); let buf = "";
    while (true) { const { value, done } = await rd.read(); if (done) break; buf += dec.decode(value, { stream: true }); let i;
      while ((i = buf.indexOf("\n\n")) >= 0) { const line = buf.slice(0, i).split("\n").find((l) => l.startsWith("data: ")); buf = buf.slice(i + 2); if (!line) continue; const ev = JSON.parse(line.slice(6));
        if (ev.type === "session") c.sid = ev.session; if (ev.type === "final" && !ev.depth) final = ev.text;
        if (ev.type === "tool_call" && $("tchatLog")) { const w = $("tchatLog").querySelector(".wait"); if (w) w.lastChild.textContent = " " + ((TOOLTXT[ev.name] ? TOOLTXT[ev.name](ev.args || {}) : ev.name) + " …"); } } }
  } catch (e) { final = "⚠️ " + e.message; }
  c.log.push({ r: "a", t: final || t("(keine Antwort)") });
  if (TSEL === name && $("teamEdit").dataset.tab === "chat") teamEdit(name, "chat");
}
async function teamSaveRoot() {
  await setSetting("general.name", $("teRootName").value.trim() || "Flexano");
  await setSetting("general.persona", $("teRootPersona").value.trim());
  toast(t("Gespeichert")); await loadTeam(); teamEdit("", "info");
}
async function teamSave(old) {
  const agent = { name: $("teName").value, icon: $("teIcon").value, role: $("teRole").value, parent: $("teParent").value, model: $("teModel").value,
    regler: $("teRegler").value === "" ? null : +$("teRegler").value, description: $("teDesc").value, prompt: $("tePrompt").value,
    tools: [...document.querySelectorAll(".teTool:checked")].map((x) => x.value) };
  try { await api("POST", "/api/team/save", { agent, old_name: old }); TSEL = agent.name.toLowerCase().replace(/[^a-z0-9._-]+/g, "-"); toast(t("Gespeichert")); loadTeam(); refreshAgentSelect(); } catch (e) {}
}
async function teamNew(parent) {
  const name = await fxPrompt(t("Name des neuen Agenten (z. B. „social-media“):")); if (!name) return;
  try { await api("POST", "/api/team/save", { agent: { name, parent, icon: "🤖", role: "", description: "", prompt: "", tools: [] } }); TSEL = name.toLowerCase().replace(/[^a-z0-9._-]+/g, "-"); await loadTeam(); refreshAgentSelect(); toast(t("Angelegt – jetzt rechts Rolle und Anweisung eintragen")); } catch (e) {}
}
async function teamDel(n) { if (!await fxConfirm(t("„{name}“ löschen? Seine Untergebenen rücken eine Ebene nach oben.", { name: n }), { danger: true, ok: t("Ja") })) return; await api("DELETE", "/api/team/" + n); TSEL = null; $("teamEdit").classList.add("hide"); loadTeam(); refreshAgentSelect(); }
async function refreshAgentSelect() {
  const ag = await api("GET", "/api/agents");
  $("chatAgent").innerHTML = `<option value="">${t("Allgemeiner Agent")}</option>` + ag.map((a) => `<option value="${esc(a.name)}">${esc(a.icon || "🤖")} ${esc(a.name)}</option>`).join("");
}
async function teamTemplate(k) { const r = await api("POST", "/api/team/template", { key: k }); toast(r.log.join(" · "), 8000); loadTeam(); refreshAgentSelect(); }
async function teamImport(f) { if (!f) return; try { const d = JSON.parse(await f.text()); const r = await api("POST", "/api/team/import", { agents: d.agents || d }); toast(t("{n} Agenten importiert", { n: r.log.length })); loadTeam(); refreshAgentSelect(); } catch (e) { toast(t("Datei ist kein Flexano-Team")); } }
let PLAN = null;
async function teamDesign() {
  const b = $("archBtn"); b.disabled = true; b.textContent = "🤖 " + t("plant …"); $("archPlan").innerHTML = `<p class="small muted"><span class="spin"></span> ${t("Der Team-Architekt denkt nach (dauert etwa 20–60 Sekunden) …")}</p>`;
  try {
    PLAN = await api("POST", "/api/team/design", { goal: $("archGoal").value });
    const rows = PLAN.agents.filter((a) => a.action !== "behalten").map((a) => `<div class="diff"><label class="row" style="gap:8px;align-items:flex-start;flex-wrap:nowrap"><input type="checkbox" class="planSel" value="${esc(a.name)}" checked>
      <span><span class="tag ${a.action}">${{ neu: t("neu"), "ändern": t("ändern") }[a.action] || a.action}</span> <b>${esc(a.icon)} ${esc(a.name)}</b> <span class="muted small">· ${esc(a.role)}${a.parent ? " · " + t("unter {name}", { name: esc(a.parent) }) : ""}${a.model ? " · " + esc(shortModel(a.model)) : ""}</span>
      <br><span class="small">${esc(a.description)}</span>${a.tools.length ? `<br><span class="small muted">${t("Werkzeuge:")} ${esc(a.tools.join(", "))}</span>` : ""}</span></label></div>`).join("")
      + PLAN.remove.map((r) => `<div class="diff"><label class="row" style="gap:8px"><input type="checkbox" class="planSel" value="${esc(r)}"><span class="tag weg">${t("entfernen")}</span> <b>${esc(r)}</b></label></div>`).join("");
    const kept = PLAN.agents.filter((a) => a.action === "behalten").map((a) => a.name);
    $("archPlan").innerHTML = `<p style="margin:10px 0 4px">${esc(PLAN.summary)}</p>${kept.length ? `<p class="small muted">${t("Bleibt wie es ist:")} ${esc(kept.join(", "))}</p>` : ""}${rows || `<p class="muted small">${t("Keine Änderungen nötig.")}</p>`}
      ${PLAN.remove.length ? `<p class="small muted">${t("Löschvorschläge sind zur Sicherheit nicht angehakt – nur anhaken, wenn du sie wirklich loswerden willst.")}</p>` : ""}${rows ? `<div class="row" style="margin-top:10px"><button class="btn pri" onclick="teamApply()">✓ ${t("Ausgewählte übernehmen")}</button><button class="btn" onclick="$('archPlan').innerHTML=''">${t("Verwerfen")}</button></div>` : ""}`;
  } catch (e) { $("archPlan").innerHTML = ""; } finally { b.disabled = false; b.textContent = t("Plan erstellen"); }
}
async function teamApply() {
  const only = [...document.querySelectorAll(".planSel:checked")].map((x) => x.value);
  const r = await api("POST", "/api/team/apply", { plan: PLAN, only }); toast("✓ " + t("{n} Änderung(en) übernommen", { n: r.log.length })); $("archPlan").innerHTML = ""; loadTeam(); refreshAgentSelect();
}
let AUTO = [];
async function autoModels() {
  AUTO = await api("GET", "/api/team/automodels"); const box = $("autoBox"); box.classList.remove("hide");
  box.innerHTML = `<div class="row between"><b>🎯 ${t("Modell-Vorschläge")}</b><button class="btn sm" onclick="$('autoBox').classList.add('hide')">✕</button></div>
    <p class="small muted">${t("Passend zur Rolle jedes Agenten – Programmieren & Recherche bekommen das gründlichste Modell, einfache Aufgaben das schnellste. Tipp: Im Modell-Scout getestete Modelle werden besser zugeteilt.")}</p>
    ${AUTO.map((a, i) => `<div class="diff"><label class="row" style="gap:8px;flex-wrap:nowrap"><input type="checkbox" class="autoSel" value="${i}" checked><span><b>${esc(a.icon)} ${esc(a.name)}</b> <span class="muted small">(${esc(a.category)})</span><br>
      <span class="small">${esc(a.old ? prettyModel(a.old) : t("Standard"))} → <b>${esc(prettyModel(a.new))}</b> · <span class="muted">${esc(a.why)}</span></span></span></label></div>`).join("") || `<p class="small">${t("Alle Agenten haben schon passende Modelle.")} 👍</p>`}
    ${AUTO.length ? `<div class="row" style="margin-top:10px"><button class="btn pri" onclick="autoApply()">✓ ${t("Übernehmen")}</button></div>` : ""}`;
}
async function autoApply() {
  const items = [...document.querySelectorAll(".autoSel:checked")].map((x) => AUTO[+x.value]);
  const r = await api("POST", "/api/team/automodels/apply", { items }); toast("🎯 " + t("{n} Agenten haben ein neues Modell", { n: r.count })); $("autoBox").classList.add("hide"); loadTeam();
}
// Live: arbeitende Agenten leuchten
const LIVE = {};
function teamLive(ev) {
  const name = ev.event === "subagent" ? ev.agent || "" : ev.agent || "";
  const key = name || "";
  if ((ev.state === "start") || ev.event === "start") LIVE[key] = (LIVE[key] || 0) + 1;
  else LIVE[key] = Math.max(0, (LIVE[key] || 1) - 1);
  document.querySelectorAll(".tnode").forEach((n) => n.classList.toggle("live", (LIVE[n.dataset.name] || 0) > 0));
  document.querySelectorAll(".tlink").forEach((l) => l.classList.toggle("live", (LIVE[l.dataset.to] || 0) > 0));
}

// ================================================================ SKILLS
let SKILLS = [];
// ---- Skill-Katalog (ClawHub): suchen, prüfen, nur die Anleitung übernehmen (ausgeschaltet)
let HUB = [];
async function hubSearch() {
  const box = $("hubResults"); box.innerHTML = `<p class="muted">${t("Suche …")}</p>`;
  try { HUB = (await api("GET", `/api/skillkatalog?q=${encodeURIComponent($("hubQ").value.trim())}`)).items || []; }
  catch (e) { box.innerHTML = `<p class="muted">⚠️ ${esc(e.message)}</p>`; return; }
  box.innerHTML = HUB.map((s, i) => `<div class="card"><b>${esc(s.name)}</b> <span class="badge warn">${t("nicht geprüft")}</span>
    <div class="small muted">${esc(s.owner)}${s.version ? " · v" + esc(s.version) : ""}${s.downloads ? " · " + t("{n} Downloads", { n: s.downloads }) : ""}</div>
    <p class="small" style="margin:6px 0">${esc(s.summary)}</p><div id="hubRes_${i}"></div>
    <button class="btn sm pri" onclick="hubInstall(${i},this,false)">${t("Prüfen & übernehmen")}</button></div>`).join("") || `<p class="muted">${t("Nichts gefunden.")}</p>`;
}
async function hubInstall(i, btn, accept) {
  const s = HUB[i], box = $("hubRes_" + i); btn.disabled = true; box.innerHTML = `<p class="small">🔎 ${t("Prüfe den Skill …")}</p>`;
  let r; try { r = await api("POST", `/api/skillkatalog/${encodeURIComponent(s.slug)}`, { version: s.version, owner: s.owner, accept_warning: accept }); }
  catch (e) { box.innerHTML = `<p class="small" style="color:var(--bad)">⚠️ ${esc(e.message)}</p>`; btn.disabled = false; return; }
  const why = [...(r.rules || []), ...((r.ai || {}).reasons || [])].map((x) => `<li>${esc(x)}</li>`).join("");
  const skipped = (r.skipped_files || []).length ? `<p class="small muted">${t("Nicht übernommen (Programme/Dateien): {n}", { n: r.skipped_files.length })}</p>` : "";
  if (r.verdict === "blockiert") { box.innerHTML = `<p class="small" style="color:var(--bad)">⛔ ${t("Blockiert – dieser Skill wirkt gefährlich:")}</p><ul class="small">${why}</ul>`; return; }
  if (r.needs_confirm) { box.innerHTML = `<p class="small" style="color:var(--warn)">⚠️ ${t("Vorsicht – bitte genau lesen:")}</p><ul class="small">${why || `<li>${t("Die KI-Prüfung war unsicher.")}</li>`}</ul>${skipped}`;
    btn.textContent = t("Trotzdem übernehmen (ausgeschaltet)"); btn.onclick = () => hubInstall(i, btn, true); btn.disabled = false; return; }
  box.innerHTML = `<p class="small" style="color:var(--ok)">✅ ${t("Übernommen – ausgeschaltet. Lies ihn unten und schalte ihn ein, wenn er passt.")}</p>${skipped}`;
  loadSkills();
}
async function loadSkills() { SKILLS = await api("GET", "/api/skills"); if (!$("importPath").value) $("importPath").value = "~/.hermes/skills"; renderSkills(); }
function renderSkills() {
  const f = ($("skillFilter").value || "").toLowerCase(); const list = SKILLS.filter((s) => !f || (s.name + s.description).toLowerCase().includes(f));
  const who = { auto: "🧠 " + t("selbst gelernt"), agent: "🤖 " + t("vom Agenten"), nutzer: "🙂 " + t("von dir") };
  $("skillTable").innerHTML = `<tr><th>${t("An")}</th><th>${t("Name")}</th><th>${t("Beschreibung")}</th><th>${t("Herkunft")}</th><th></th></tr>` + list.map((s) => `<tr>
    <td><span class="switch"><input type="checkbox" ${s.enabled ? "checked" : ""} onchange="toggleSkill('${esc(s.dir)}',this.checked)"><i></i></span></td>
    <td><b>${esc(s.name)}</b></td><td class="muted">${esc(s.description)}</td><td class="small">${who[s.created_by] || (s.path.includes("/importiert/") ? "📥 " + t("importiert") : "📦 " + t("mitgeliefert"))}</td>
    <td style="white-space:nowrap"><button class="btn sm" onclick="editSkill('${esc(s.dir)}')">${t("Bearbeiten")}</button> <button class="btn sm bad" onclick="delSkill('${esc(s.dir)}')">✕</button></td></tr>`).join("");
}
async function editSkill(name) {
  let s = { dir: "", text: "---\nname: mein-skill\ndescription: Wann dieser Skill nützlich ist\n---\n\n# Mein Skill\n\n## Wann benutzen\n\n## Schritte\n1. \n\n## Fallstricke\n" };
  if (name) s = await api("GET", "/api/skills/" + encodeURIComponent(name));
  const box = $("skillEdit"); box.style.display = "";
  box.innerHTML = `<label class="f"><span>${t("Ordnername")}</span><input type="text" id="sName" value="${esc(s.dir || "")}" placeholder="mein-skill"></label>
    <label class="f"><span>SKILL.md</span><textarea id="sText" rows="18">${esc(s.text)}</textarea></label>
    <div class="row"><button class="btn pri" onclick="saveSkill()">${t("Speichern")}</button><button class="btn" onclick="$('skillEdit').style.display='none'">${t("Schließen")}</button></div>`;
  box.scrollIntoView({ behavior: "smooth" });
}
async function saveSkill() { const txt = $("sText").value; const name = $("sName").value || (txt.match(/name:\s*(\S+)/) || [])[1] || "skill"; await api("POST", "/api/skills", { name, text: txt }); toast(t("Skill gespeichert")); $("skillEdit").style.display = "none"; loadSkills(); }
async function delSkill(n) { if (await fxConfirm(t("Skill löschen?"), { danger: true, ok: t("Ja") })) { await api("DELETE", "/api/skills/" + encodeURIComponent(n)); loadSkills(); } }
async function toggleSkill(n, on) { await api("POST", `/api/skills/${encodeURIComponent(n)}/toggle`, { enabled: on }); }
async function importSkills() { const r = await api("POST", "/api/skills/import", { path: $("importPath").value }); toast(t("{n} Skills importiert (erst mal aus – einzeln einschalten)", { n: r.count }), 7000); loadSkills(); }
