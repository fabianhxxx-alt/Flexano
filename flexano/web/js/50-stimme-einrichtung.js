// Flexano Dashboard – Teil: Stimmerkennung, Anrufe, Einrichtung, Fähigkeiten-Check, Hilfe, Arbeitsanzeige
// Alle Teile werden in Reihenfolge (app.js, dann js/*.js nach Namen) zu EINEM Skript zusammengesetzt –
// gemeinsame Namen (S, $, t, api …) kommen aus app.js.

// ================================================================ STIMMERKENNUNG („Nur auf meine Stimme hören“)
const SPK_SENTENCES = [t("Hallo Flexano, ich bin es. Wie wird das Wetter morgen?"), t("Erinnere mich heute Abend an meinen Termin und mach die Musik etwas lauter."),
  t("Such mir bitte die neuesten Nachrichten heraus und lies sie mir kurz vor.")];
async function drawSpeaker() {
  const el = $("vSpeaker"); if (!el) return;
  const st = await api("GET", "/api/voice/speaker").catch(() => null); if (!st) return;
  const thr = st.threshold, lvl = thr < 0.42 ? "locker" : thr > 0.58 ? "streng" : "normal";
  let body;
  if (!st.model) body = st.installing === "läuft"
    ? `<p class="small muted"><span class="spin"></span> ${t("Stimm-Modell wird geladen (ca. 26 MB) …")}</p>`
    : `<p class="small muted">${t("Dafür wird einmalig ein kleines Stimm-Modell geladen (ca. 26 MB, läuft danach komplett auf deinem PC).")}${st.installing ? " " + esc(st.installing) : ""}</p>
       <button class="btn sm" onclick="speakerInstall(this)">${ic("download", "ic sm")} ${t("Einrichten")}</button>`;
  else if (!st.enrolled) body = `<p class="small muted">${t("Sprich einmal drei kurze Sätze vor (ca. 20 Sekunden). Daraus merkt sich Flexano deinen Stimm-Fingerabdruck – Aufnahmen werden nicht gespeichert.")}</p>
       <button class="btn sm pri" onclick="speakerEnroll()">${ic("mic", "ic sm")} ${t("Stimme einlernen")}</button>`;
  else body = `<label class="row" style="margin:6px 0;align-items:flex-start"><span class="switch"><input type="checkbox" ${st.on ? "checked" : ""} onchange="voiceSet('speaker_lock',this.checked).then(drawSpeaker)"><i></i></span>
       <span style="flex:1;min-width:0"><b style="font-size:13px">${t("Nur auf meine Stimme hören")}</b><br><small class="muted">${t("Andere Leute und der Fernseher werden ignoriert – beim Weckwort, beim Dazwischenreden und bei Antworten. Ganz kurze Wörter („Stopp“, „ja“) gehen immer durch.")}</small></span></label>
       <div class="seg" style="margin:4px 0 8px">${[["locker", 0.35, t("Locker")], ["normal", 0.5, t("Normal")], ["streng", 0.65, t("Streng")]].map(([k, v, l]) => `<button class="${k === lvl ? "on" : ""}" onclick="voiceSet('speaker_threshold',${v}).then(drawSpeaker)">${l}</button>`).join("")}</div>
       <div class="row" style="gap:6px;flex-wrap:wrap"><button class="btn sm" onclick="speakerTest(this)">${ic("ear", "ic sm")} ${t("Testen")}</button><button class="btn sm" onclick="speakerEnroll()">${ic("rotate-ccw", "ic sm")} ${t("Neu einlernen")}</button>
       <button class="btn sm bad" onclick="speakerForget()">${ic("trash-2", "ic sm")} ${t("Löschen")}</button><span class="small muted" id="spkRes"></span></div>
       <p class="small muted" style="margin:6px 0 0">${t("Eingelernt mit {n} Proben. „Locker“, wenn Flexano dich manchmal nicht erkennt – „Streng“, wenn andere noch durchkommen.", { n: st.samples })}</p>`;
  el.innerHTML = `<div class="spkbox"><b style="font-size:13px">${ic("user", "ic sm")} ${t("Stimmerkennung")}</b>${body}</div>`;
}
async function speakerInstall(b) {
  b.disabled = true; await api("POST", "/api/voice/speaker/install"); drawSpeaker();
  const iv = setInterval(async () => { const st = await api("GET", "/api/voice/speaker"); if (st.model || (st.installing && st.installing !== "läuft")) { clearInterval(iv); drawSpeaker(); } }, 3000);
}
async function recordFor(sec, onTick) {
  const stream = await getMic({ audio: { echoCancellation: true, noiseSuppression: true } });
  const rec = new MediaRecorder(stream), chunks = []; rec.ondataavailable = (e) => chunks.push(e.data);
  rec.start(); for (let i = sec; i > 0; i--) { onTick?.(i); await new Promise((r) => setTimeout(r, 1000)); }
  await new Promise((r) => { rec.onstop = r; rec.stop(); }); stream.getTracks().forEach((t) => t.stop());
  return new Blob(chunks, { type: rec.mimeType || "audio/webm" });
}
async function speakerEnroll() {
  const el = $("vSpeaker"), blobs = [];
  try {
    for (let i = 0; i < SPK_SENTENCES.length; i++) {
      el.innerHTML = `<div class="spkbox"><b style="font-size:13px">${t("Probe {a} von {b} – lies laut vor:", { a: i + 1, b: SPK_SENTENCES.length })}</b><p style="font-size:15px;margin:8px 0">„${SPK_SENTENCES[i]}“</p><p class="small muted" id="spkCnt">${t("Gleich geht's los …")}</p></div>`;
      await new Promise((r) => setTimeout(r, 1500));
      blobs.push(await recordFor(6, (s) => ($("spkCnt").innerHTML = `${ic("mic", "ic sm")} ${t("Aufnahme läuft … noch {n} s", { n: s })}`)));
    }
    el.innerHTML = `<div class="spkbox"><p class="small muted"><span class="spin"></span> ${t("Lerne deine Stimme …")}</p></div>`;
    const fd = new FormData(); blobs.forEach((b, i) => fd.append("files", b, `probe${i}.webm`));
    const r = await api("POST", "/api/voice/speaker/enroll", fd);
    await voiceSet("speaker_lock", true);
    toast(t("Deine Stimme ist eingelernt ({n} Proben). Flexano hört jetzt nur noch auf dich.", { n: r.samples }), 7000);
  } catch (e) { toast(t("Stimme einlernen:") + " " + e.message, 7000); }
  drawSpeaker();
}
async function speakerTest(b) {
  b.disabled = true; $("spkRes").innerHTML = t("Sag einen Satz …");
  try {
    const blob = await recordFor(4, (s) => ($("spkRes").textContent = `${t("Sag einen Satz …")} ${s}`));
    $("spkRes").textContent = t("Prüfe …");
    const fd = new FormData(); fd.append("file", blob, "test.webm"); const r = await api("POST", "/api/voice/speaker/test", fd);
    $("spkRes").innerHTML = r.score == null ? t("Zu kurz – bitte länger sprechen.") : r.ok ? `${ic("circle-check", "ic sm")} ${t("Das bist du ({n} %)", { n: Math.round(r.score * 100) })}` : `${ic("circle-x", "ic sm")} ${t("Klingt nicht nach dir ({n} %)", { n: Math.round(r.score * 100) })}`;
  } catch (e) { $("spkRes").textContent = e.message; }
  b.disabled = false;
}
async function speakerForget() { if (!await fxConfirm(t("Stimm-Fingerabdruck löschen? Flexano hört dann wieder auf alle."), { danger: true, ok: t("Ja") })) return; await api("DELETE", "/api/voice/speaker"); if (VOPT) VOPT.settings.speaker_lock = false; drawSpeaker(); }

function drawThemeOpts() {
  const el = $("lkThemeOpts"); if (!el) return; const L = LOOK;
  if (L.theme === "zeit") el.innerHTML = `<div class="row" style="gap:10px;align-items:center;flex-wrap:wrap"><span class="small">${t("Dunkel von")}</span>
      <input type="time" value="${esc(L.dark_from || "19:00")}" style="width:120px" onchange="lookSet('dark_from',this.value)"><span class="small">${t("bis")}</span>
      <input type="time" value="${esc(L.dark_until || "07:00")}" style="width:120px" onchange="lookSet('dark_until',this.value)"></div>`;
  else if (L.theme === "sonne") {
    const c = sunCache(), hm = (t) => new Date(t * 1000).toLocaleTimeString(LOC, { hour: "2-digit", minute: "2-digit" });
    el.innerHTML = `<div class="row" style="gap:10px;align-items:center;flex-wrap:wrap"><span class="small">${t("Dein Ort")}</span>
      <input type="text" placeholder="${t("z. B. Berlin")}" value="${esc(L.place || "")}" style="width:200px" onchange="lookSet('place',this.value.trim())"></div>
      <p class="small muted" style="margin:6px 0 0">${!L.place ? t("Trag deinen Ort ein – bis dahin richtet es sich nach dem PC.") : c ? `${ic("sun", "ic sm")} ${t("Heute in {ort}: hell von {a} bis {b} Uhr.", { ort: esc(c.place), a: hm(c.sunrise), b: hm(c.sunset) })}` : t("Sonnenzeiten werden geholt …")}</p>`;
  } else el.innerHTML = L.theme === "auto" || !L.theme ? `<p class="small muted" style="margin:0">${t("Richtet sich nach der Einstellung deines Computers.")}</p>` : "";
}

// ================================================================ ANRUFE (Flexano ruft dich an / du rufst Flexano an)
let CALLMODE = false, CALLID = "", CALLCTX = "", RING = null;
const HANGUP = /^\s*(auflegen|leg auf|tschüss|tschau|ciao|bye|bis dann|bis später|ende|anruf beenden)\b/i;
function ringTone(on) {
  clearInterval(RING); RING = null; if (!on) return;
  const beep = () => { try { const c = VCTX && VCTX.state === "running" ? VCTX : new (window.AudioContext || window.webkitAudioContext)();
    [0, 0.25].forEach((t) => { const o = c.createOscillator(), g = c.createGain(); o.frequency.value = 880; o.connect(g); g.connect(c.destination);
      g.gain.setValueAtTime(0.0001, c.currentTime + t); g.gain.exponentialRampToValueAtTime(0.25, c.currentTime + t + 0.02); g.gain.exponentialRampToValueAtTime(0.0001, c.currentTime + t + 0.2);
      o.start(c.currentTime + t); o.stop(c.currentTime + t + 0.22); }); } catch (e) {} };
  beep(); RING = setInterval(beep, 2000); setTimeout(() => ringTone(false), 45000);
}
function callBox(html) {
  let b = $("callBox"); if (!b) { b = document.createElement("div"); b.id = "callBox"; document.body.appendChild(b); }
  b.innerHTML = html; b.style.display = html ? "" : "none";
}
async function ringCall(ev) {
  CALLID = ev.id;
  callBox(`<div class="callcard"><img src="/icon.svg" class="callav ring" alt=""><div class="small muted">${t("Eingehender Anruf")}</div><h2>${t("Flexano ruft an")}</h2>
    <p class="callwhy">${esc(ev.reason || "")}</p><div class="callbtns"><button class="callbtn no" onclick="declineCall()">${ic("x")}</button><button class="callbtn yes" onclick="acceptCall()">${ic("audio-lines")}</button></div>
    <div class="small muted">${t("Ablehnen")} · ${t("Annehmen")}</div></div>`);
  ringTone(true);
  if (document.hidden && canNotify() && Notification.permission === "granted") { try { const n = new Notification("📞 " + t("Flexano ruft an"), { body: ev.reason || "", icon: "/web/brand/flexano-192.png", requireInteraction: true }); n.onclick = () => { window.focus(); n.close(); }; } catch (e) {} }
}
function declineCall() { ringTone(false); callBox(""); if (CALLID) api("POST", "/api/call/" + CALLID, { state: "abgelehnt" }).catch(() => {}); CALLID = ""; }
async function acceptCall(incoming) {
  ringTone(false);
  let info = {}; try { info = CALLID ? await api("GET", "/api/call/" + CALLID) : {}; } catch (e) {}
  callBox(`<div class="callcard"><div class="orb mini idle" id="callOrb">${ORB_HTML}</div><h2>${t("Anruf mit Flexano")}</h2><div class="small muted" id="callTime">00:00</div>
    <p class="callwhy" id="callState">${t("Verbinde …")}</p><div class="callmode">${callModeHtml()}</div><div class="callbtns"><button class="callbtn mute" id="callMute" onclick="muteCall()" title="${t("Stumm")}">${ic("mic")}</button><button class="callbtn no" onclick="hangUp()" title="${t("Auflegen")}">${ic("x")}</button></div>
    <div class="small muted">${t("Einfach reden – du kannst jederzeit dazwischenreden.")}</div></div>`);
  const t0 = Date.now(); clearInterval(window.__callT); window.__callT = setInterval(() => { const s = Math.floor((Date.now() - t0) / 1000); if ($("callTime")) $("callTime").textContent = String(Math.floor(s / 60)).padStart(2, "0") + ":" + String(s % 60).padStart(2, "0"); }, 1000);
  if (!VOPT) await loadVoice();
  CALLMODE = true; VSID = null; $("voiceLog").innerHTML = "";
  try { await micOn(); } catch (e) { toast(t("Mikrofon:") + " " + e.message); return hangUp(); }
  if (CALLID) api("POST", "/api/call/" + CALLID, { state: "läuft" }).catch(() => {});
  const why = (info.reason || "").trim();
  if (why && !info.incoming && !/test-anruf/i.test(why) && why !== t("Das ist ein Test-Anruf. Hörst du mich gut?")) CALLCTX = `(Du hast den Nutzer gerade angerufen, Grund: ${why}. Er hat abgenommen und antwortet jetzt.) `;
  const hello = info.incoming || !why ? t("Hallo{name}, hier ist Flexano. Was kann ich für dich tun?", { name: get("general.user_name") ? " " + get("general.user_name") : "" }) : t("Hallo! Ich rufe an, weil: {grund}", { grund: why });
  vLog("a", hello); vState("speak", t("Spreche …"), ""); await say(hello); afterTurn();
}
let MUTED = false;
function muteCall() { MUTED = !MUTED; try { VSTREAM?.getAudioTracks().forEach((t) => (t.enabled = !MUTED)); } catch (e) {} $("callMute").classList.toggle("on", MUTED); $("callMute").innerHTML = ic(MUTED ? "mic-off" : "mic"); }
const TGAPP = window.Telegram?.WebApp?.initData !== undefined && !!window.Telegram?.WebApp?.platform && window.Telegram.WebApp.platform !== "unknown";
if (TGAPP) { try { Telegram.WebApp.ready(); Telegram.WebApp.expand(); document.body.classList.add("tgapp"); } catch (e) {} }
async function hangUp() {
  CALLMODE = false; CALLCTX = ""; ringTone(false); clearInterval(window.__callT);
  try { if (RUN_ACTIVE) await voiceStopRun(); } catch (e) {}
  stopSpeaking(); micOff(); MUTED = false; vState("idle", t("Bereit"), t("Antippen und sprechen")); callBox("");
  if (CALLID) api("POST", "/api/call/" + CALLID, { state: "beendet", session: VSID || "" }).catch(() => {});
  CALLID = ""; if (VSID) loadSessions?.();
  if (TGAPP) setTimeout(() => { try { Telegram.WebApp.close(); } catch (e) {} }, 600);  // in Telegram: Fenster schließen
}
async function testCall(b) { b.disabled = true; const r = await api("POST", "/api/call", { reason: t("Das ist ein Test-Anruf. Hörst du mich gut?") }).catch((e) => ({ hint: e.message })); b.disabled = false; if (r.hint) toast(r.hint, 8000); }
async function callNow() { CALLID = ""; await acceptCall(true); }
// Link aus Telegram/Push geöffnet → gleich das Klingel-Fenster zeigen (Tippen = Annehmen, wegen Ton-Freigabe im Browser)
(function openCallFromLink() {
  const cid = new URLSearchParams(location.search).get("anruf"); if (!cid) return;
  history.replaceState(null, "", "/#voice");
  setTimeout(async () => { try { const i = await api("GET", "/api/call/" + cid); CALLID = cid;
    callBox(`<div class="callcard"><img src="/icon.svg" class="callav ring" alt=""><h2>${i.incoming ? t("Anruf mit Flexano") : t("Flexano ruft an")}</h2><p class="callwhy">${esc(i.incoming ? t("Tipp auf Annehmen und leg los.") : i.reason || "")}</p>
      <div class="callbtns"><button class="callbtn no" onclick="declineCall()">${ic("x")}</button><button class="callbtn yes" onclick="acceptCall()">${ic("audio-lines")}</button></div><div class="small muted">${t("Ablehnen")} · ${t("Annehmen")}</div></div>`);
  } catch (e) { toast(t("Dieser Anruf ist abgelaufen.")); } }, 800);
})();

// ---- Sprechen-Seite: Telefonieren, Sprachnachrichten, Sprach-Anbieter
async function drawSpeech(fresh) {
  const el = $("vSpeech"); if (!el) return;
  const o = await api(fresh ? "POST" : "GET", fresh ? "/api/speech/discover" : "/api/speech").catch(() => null); if (!o) return;
  const v = VOPT?.settings || {}, mode = v.channel_reply || "wenn_sprache";
  const chain = (list, last) => list.length ? list.map((x, i) => `<span class="badge ${x.ref === last ? "free" : ""}" title="${esc(x.ref)}">${i + 1}. ${esc(x.label)}${x.ref === last ? " ✓" : ""}</span>`).join(" ") : `<span class="small muted">${t("nichts gefunden")}</span>`;
  el.innerHTML = `
    <div class="spkbox"><b style="font-size:13px">${ic("zap", "ic sm")} ${t("Antworten beim Sprechen & Telefonieren")}</b>
      <div class="seg" style="flex-wrap:wrap;margin:8px 0 4px">${[["schnell", "⚡ " + t("Schnell")], ["gruendlich", "🧠 " + t("Gründlich")]].map(([k, l]) => `<button class="${k === (v.call_model || "schnell") ? "on" : ""}" onclick="voiceSet('call_model','${k}').then(()=>drawSpeech())">${l}</button>`).join("")}</div>
      <p class="small muted" style="margin:4px 0 0">${(v.call_model || "schnell") === "schnell" ? t("Ein kleines, flottes Modell antwortet sofort. Schwere Aufgaben (Recherche, mehrere Schritte, Programmieren) macht das große Modell im Hintergrund – Flexano sagt dir das Ergebnis, sobald es fertig ist.") : t("Das große Modell antwortet direkt – gründlicher, aber du wartest länger auf jede Antwort.")}</p></div>
    <div class="spkbox"><b style="font-size:13px">${ic("audio-lines", "ic sm")} ${t("Telefonieren")}</b>
      <p class="small muted">${t("Sag Flexano z. B. „Ruf mich an, wenn der Download fertig ist“ – dann klingelt es am PC und auf dem Handy (Telegram mit „Annehmen“-Knopf, ntfy …). In Telegram kannst du mit <b>/anruf</b> selbst anrufen.")}</p>
      <div class="row" style="gap:6px;flex-wrap:wrap"><button class="btn sm pri" onclick="callNow()">${ic("audio-lines", "ic sm")} ${t("Jetzt telefonieren")}</button><button class="btn sm" onclick="testCall(this)">${ic("bell", "ic sm")} ${t("Test: Flexano ruft mich an")}</button></div></div>
    <div class="spkbox"><b style="font-size:13px">${ic("message-square", "ic sm")} ${t("Sprachnachrichten (Telegram, Discord, Signal, Matrix)")}</b>
      <p class="small muted">${t("Schick Flexano einfach eine Sprachnachricht. Antwort als Sprachnachricht:")}</p>
      <div class="seg" style="flex-wrap:wrap">${[["wenn_sprache", t("Wenn ich spreche")], ["immer", t("Immer")], ["nie", t("Nie (nur Text)")]].map(([k, l]) => `<button class="${k === mode ? "on" : ""}" onclick="voiceSet('channel_reply','${k}').then(()=>drawSpeech())">${l}</button>`).join("")}</div></div>
    <div class="spkbox"><b style="font-size:13px">${ic("sparkles", "ic sm")} ${t("Sprach-Anbieter (richtet Flexano selbst ein)")}</b>
      <p class="small muted">${t("Flexano durchsucht alle deine Anbieter nach Sprach-Modellen – auch neue oder eigene. Fällt einer aus, springt der nächste ein.")}</p>
      <div class="small" style="margin:6px 0"><b>${t("Hören:")}</b> ${chain(o.stt, o.last?.stt)}</div>
      <div class="small" style="margin:6px 0"><b>${t("Sprechen:")}</b> ${chain(o.tts, o.last?.tts)}</div>
      <div class="row" style="gap:6px;flex-wrap:wrap;margin-top:8px">${Object.entries(o.speech_only).map(([k, x]) => `<span class="row" style="gap:4px"><input type="password" id="sk_${k}" placeholder="${t("{name}-Key", { name: esc(x.label) })}${x.set ? " (" + t("gespeichert") + ")" : ""}" style="width:200px"><button class="btn sm" onclick="saveSpeechKey('${k}')">${x.set ? t("Ändern") : t("Speichern")}</button></span>`).join("")}</div>
      <button class="btn sm" style="margin-top:8px" onclick="this.disabled=true;drawSpeech(true)">${ic("refresh-cw", "ic sm")} ${t("Neu suchen")}</button></div>`;
}
async function saveSpeechKey(k) {
  const v = $("sk_" + k).value.trim(); if (!v) return;
  await api("POST", "/api/secret", { name: k + "_api_key", value: v }); $("sk_" + k).value = ""; toast(t("Gespeichert – Flexano nimmt den Anbieter ab sofort mit dazu.")); drawSpeech(true);
}

// ================================================================ EINRICHTUNGS-ASSISTENT (wie „openclaw onboard“, nur zum Anklicken)
const WIZ = { step: 0, state: null, ok: {} };
const WIZ_STEPS = [t("Willkommen"), t("KI verbinden"), t("Modelle"), t("Handy & Rechte"), t("Fertig")];
async function wizStep(n) {
  WIZ.step = n; const el = $("wiz"); if (!el) return;
  if (!WIZ.state || n <= 1) WIZ.state = await api("GET", "/api/setup/state");
  const st = WIZ.state, steps = `<div class="steps">${WIZ_STEPS.map((_, i) => `<i class="${i <= n ? "on" : ""}"></i>`).join("")}</div>`;
  const nav = (back, next, nextLabel = t("Weiter"), extra = "") => `<div class="nav">${back !== null ? `<button class="btn" onclick="wizStep(${back})">${ic("chevron-left", "ic sm")} ${t("Zurück")}</button>` : "<span></span>"}<span class="row" style="gap:8px">${extra}${next !== null ? `<button class="btn pri" id="wizNext" onclick="${next}">${nextLabel} ${ic("chevron-right", "ic sm")}</button>` : ""}</span></div>`;
  if (n === 0) el.innerHTML = `${steps}<div style="text-align:center"><img src="/icon.svg" style="width:84px;border-radius:22px;margin:10px 0"></div>
    <h1 style="text-align:center">${t("Willkommen bei Flexano")}</h1><p class="lead" style="text-align:center">${t("Ich bin dein KI-Assistent für diesen PC. In 3 Minuten richten wir alles ein – alles lässt sich später ändern.")}</p>
    <div class="card"><label class="f"><span>${t("Wie heißt du?")}</span><input id="wizName" value="${esc(st.user_name)}" placeholder="${t("Dein Vorname")}"></label></div>
    ${nav(null, "wizSaveName()", t("Los geht's"))}`;
  if (n === 1) {
    const card = (p) => `<div class="pcard ${p.set || WIZ.ok[p.id] ? "ok" : ""}" id="pc_${p.id}"><div class="row between"><b>${esc(p.label)}</b>${p.url ? `<a class="small" href="${esc(p.url)}" target="_blank">${t("Key holen")} ↗</a>` : ""}</div>
      ${p.why ? `<div class="small muted">${esc(p.why.split(" – ")[1] || "")}</div>` : ""}
      <div class="row" style="margin-top:8px"><input type="password" id="pk_${p.id}" placeholder="${p.set ? t("Key ist gespeichert – weiteren hinzufügen?") : t("Key hier einfügen")}"><button class="btn" onclick="wizKey('${p.id}',this)">${p.set ? t("Prüfen") : t("Speichern & prüfen")}</button></div>
      <div class="res" id="pr_${p.id}">${p.set ? `<span style="color:var(--ok)">${ic("circle-check", "ic sm")} ${t("eingerichtet")}</span>` : ""}</div></div>`;
    el.innerHTML = `${steps}<h1>${t("KI verbinden")}</h1><p class="lead">${t("Flexano braucht mindestens einen KI-Anbieter. Mehrere sind besser: fällt einer aus, springt der nächste ein.")}
      ${t("Key holen: Link öffnen → anmelden → „API Keys“ → neuen Key erstellen → hier einfügen. Ich teste ihn sofort mit einer echten Antwort.")}</p>
      ${st.providers.map(card).join("")}
      <details class="card"><summary><b>${t("Weitere Anbieter ({n})", { n: st.others.length })}</b> <span class="small muted">– ${t("auch eigene Server gehen unter Einstellungen → Modelle & Keys")}</span></summary>
        <div class="row" style="margin-top:10px;gap:8px"><select id="wizOther">${st.others.map((p) => `<option value="${p.id}">${esc(p.label)}${p.set ? " ✔" : ""}</option>`).join("")}</select>
        <button class="btn" onclick="wizOther()">${t("Hinzufügen")}</button></div><div id="wizOtherBox" style="margin-top:10px"></div></details>
      ${nav(0, "wizStep(2)", t("Weiter"), `<button class="btn ghost" onclick="wizStep(2)">${t("Später")}</button>`)}`;
  }
  if (n === 2) {
    el.innerHTML = `${steps}<h1>${t("Modelle wählen")}</h1><p class="lead">${t("Ich suche für jede Aufgabe ein passendes Modell aus deinen Anbietern und teste es …")}</p><div class="card" id="wizAuto"><span class="spin"></span> ${t("Teste Modelle (bis zu 1 Minute) …")}</div><div id="wizCaps"></div>${nav(1, "wizStep(3)")}`;
    const r = await api("POST", "/api/setup/auto").catch(() => ({ done: [] }));
    const c = await api("GET", "/api/faehigkeiten");
    $("wizAuto").innerHTML = (r.done.length ? `<b>${ic("circle-check", "ic sm")} ${t("Eingerichtet:")}</b><ul>${r.done.map((d) => `<li>${esc(d)}</li>`).join("")}</ul>` : `<b>${ic("circle-check", "ic sm")} ${t("Deine Modelle passen schon.")}</b>`)
      + `<p class="small muted" style="margin:6px 0 0">${t("Ändern geht jederzeit unter Einstellungen → Modelle & Keys.")}</p>`;
    $("wizCaps").innerHTML = `<div class="card"><b>${t("Was Flexano damit kann")}</b>${capList(c.caps, true)}</div>`;
  }
  if (n === 3) {
    const lv = get("access.level") || "nachfragen", auto = await api("GET", "/api/autostart").catch(() => ({ on: false }));
    el.innerHTML = `${steps}<h1>${t("Handy & Rechte")}</h1><p class="lead">${t("Alles optional – du kannst es auch später einrichten.")}</p>
      <div class="card"><b>${ic("smartphone", "ic sm")} ${t("Vom Handy aus")}</b><p class="small muted">${t("Mit Telegram schreibst du Flexano, schickst Sprachnachrichten und bekommst Anrufe. Mit ntfy bekommst du Push-Nachrichten.")}</p>
        <div class="row" style="gap:6px;flex-wrap:wrap"><button class="btn sm" onclick="wizDone('channels')">${t("Telegram & Co. einrichten")}</button><button class="btn sm" onclick="wizDone('remote')">${t("Fernzugriff")}</button></div></div>
      <div class="card"><b>${ic("shield", "ic sm")} ${t("Was darf Flexano auf diesem PC?")}</b><div class="seg" style="flex-wrap:wrap;margin-top:8px">${[["nachfragen", t("Sicher (fragt nach)")], ["klug", t("Klug")], ["voll", t("Volle Kontrolle")], ["nur_lesen", t("Nur lesen")]].map(([k, l]) => `<button class="${k === lv ? "on" : ""}" onclick="setSetting('access.level','${k}').then(()=>wizStep(3))">${l}</button>`).join("")}</div>
        <p class="small muted" style="margin:6px 0 0">${t("„Sicher“ ist empfohlen: Alles, was etwas verändert, fragt erst nach.")}</p></div>
      <div class="card"><label class="row" style="align-items:flex-start"><span class="switch"><input type="checkbox" ${auto.on ? "checked" : ""} onchange="api('POST','/api/autostart',{on:this.checked})"><i></i></span>
        <span><b style="font-size:13px">${t("Automatisch starten")}</b><br><small class="muted">${t("Flexano startet nach der Anmeldung im Hintergrund.")}</small></span></label></div>
      <div class="card"><b>${ic("badge-check", "ic sm")} ${t("Fähigkeiten-Check")}</b><p class="small muted">${t("Einmal am Tag prüfen, ob die Modelle reichen:")}</p>
        <div class="seg" style="flex-wrap:wrap">${[["auto", t("Selbst einrichten")], ["fragen", t("Nur Bescheid geben")], ["aus", t("Aus")]].map(([k, l]) => `<button class="${k === (get("faehigkeiten.mode") || "fragen") ? "on" : ""}" onclick="setSetting('faehigkeiten.mode','${k}').then(()=>wizStep(3))">${l}</button>`).join("")}</div></div>
      ${nav(2, "wizStep(4)")}`;
  }
  if (n === 4) el.innerHTML = `${steps}<div style="text-align:center;padding:20px 0"><div style="font-size:52px">🎉</div><h1>${t("Alles bereit")}${st.user_name ? ", " + esc(st.user_name) : ""}!</h1>
      <p class="lead">${t("Schreib mir im Chat, sprich mit mir („Flexano, …“) oder ruf mich an. Tipp: Im Terminal geht alles auch mit <code>flexano</code> – z. B. <code>flexano status</code>.")}</p>
      <button class="btn pri" onclick="wizDone('chat')">${ic("message-square", "ic sm")} ${t("Zum Chat")}</button></div>`;
}
async function wizSaveName() { const n = $("wizName").value.trim(); if (n) { await setSetting("general.user_name", n); WIZ.state.user_name = n; } wizStep(1); }
async function wizKey(p, b) {
  const k = $("pk_" + p)?.value.trim() || ""; b.disabled = true; $("pr_" + p).innerHTML = `<span class="spin"></span> ${t("prüfe mit einer echten Anfrage …")}`;
  const r = await api("POST", "/api/setup/provider", { provider: p, key: k }).catch((e) => ({ ok: false, error: e.message }));
  b.disabled = false; if ($("pk_" + p)) $("pk_" + p).value = "";
  WIZ.ok[p] = r.ok; $("pc_" + p)?.classList.toggle("ok", !!r.ok);
  $("pr_" + p).innerHTML = r.ok ? `<span style="color:var(--ok)">${ic("circle-check", "ic sm")} ${t("Funktioniert – {name} hat geantwortet ({n} Modelle verfügbar).", { name: esc(r.ref.split(":").slice(1).join(":")), n: r.models })}</span>`
    : `<span style="color:var(--bad)">${ic("circle-x", "ic sm")} ${esc(r.error || t("Kein Modell hat geantwortet – stimmt der Key?"))}</span>`;
}
function wizOther() {
  const p = WIZ.state.others.find((x) => x.id === $("wizOther").value); if (!p || $("pc_" + p.id)) return;
  $("wizOtherBox").insertAdjacentHTML("beforeend", `<div class="pcard" id="pc_${p.id}"><div class="row between"><b>${esc(p.label)}</b>${p.url ? `<a class="small" href="${esc(p.url)}" target="_blank">${t("Key holen")} ↗</a>` : ""}</div>
    <div class="row" style="margin-top:8px"><input type="password" id="pk_${p.id}" placeholder="${t("Key hier einfügen")}"><button class="btn" onclick="wizKey('${p.id}',this)">${t("Speichern & prüfen")}</button></div><div class="res" id="pr_${p.id}"></div></div>`);
}
async function wizDone(go) { await api("POST", "/api/setup/done", {}); await refresh().catch(() => {}); show(go || "chat"); }

// ================================================================ FÄHIGKEITEN-CHECK
function capList(caps, compact) {
  const sym = { ok: "✓", teilweise: "!", fehlt: "✕", optional: "·" };
  return caps.filter((c) => !compact || c.status !== "optional").map((c) => `<div class="caprow"><span class="st ${c.status}">${sym[c.status]}</span><div>
    <div class="row between" style="gap:8px"><b>${esc(c.name)}</b><span class="small muted">${esc(c.uses)}</span></div>
    ${c.tip ? `<div class="small muted" style="margin-top:3px">${esc(c.tip)}</div>` : ""}
    ${!compact && c.add?.length ? `<div class="small" style="margin-top:5px">${t("Würde helfen:")} ${c.add.slice(0, 3).map((a) => `<a href="${esc(a.url)}" target="_blank">${esc(a.label)} ↗</a>`).join(" · ")} <a href="#models" onclick="show('models')">→ ${t("Key eintragen")}</a></div>` : ""}
    ${!compact && c.fix ? `<button class="btn sm" style="margin-top:6px" onclick="capFix('${c.fix.action}',this)">${esc(c.fix.label)}</button>` : ""}</div></div>`).join("");
}
async function loadCaps() {
  const c = await api("GET", "/api/faehigkeiten"), mode = c.mode;
  $("capBody").innerHTML = `<div class="card"><div class="row between" style="flex-wrap:wrap;gap:10px"><b>${c.gaps ? t("{n} Bereiche mit Lücken", { n: c.gaps }) : `${ic("circle-check", "ic sm")} ${t("Alles da")}`}</b>
      <button class="btn pri sm" onclick="capFix('auto_models',this)">${ic("wand-sparkles", "ic sm")} ${t("Mit meinen Keys automatisch einrichten")}</button></div>${capList(c.caps)}</div>
    <div class="card"><b>${t("Regelmäßig prüfen")}</b><p class="small muted">${t("Einmal am Tag – und wenn etwas Neues fehlt, gibt Flexano Bescheid.")}</p>
      <div class="seg" style="flex-wrap:wrap">${[["auto", t("Selbst einrichten, was geht")], ["fragen", t("Nur Bescheid geben")], ["aus", t("Aus")]].map(([k, l]) => `<button class="${k === mode ? "on" : ""}" onclick="setSetting('faehigkeiten.mode','${k}').then(loadCaps)">${l}</button>`).join("")}</div></div>`;
}
async function capFix(action, b) {
  if (action.startsWith("page:")) return show(action.slice(5));
  if (action === "setup") return show("setup");
  if (b) { b.disabled = true; b.innerHTML = `<span class="spin"></span> ${t("richte ein …")}`; }
  const r = await api("POST", "/api/faehigkeiten/fix", { downloads: action === "install_whisper" }).catch((e) => ({ done: [], error: e.message }));
  toast(r.done?.length ? "✅ " + r.done.join(" · ") : (r.error || t("Nichts Neues gefunden – dafür braucht es einen weiteren Anbieter.")), 8000);
  if ($("p-faehig").classList.contains("on")) loadCaps(); loadCapsHome();
}
async function loadCapsHome() {
  const box = $("homeCaps"); if (!box) return;
  if ((get("faehigkeiten.mode") || "fragen") === "aus") { box.innerHTML = ""; return; }
  const c = await api("GET", "/api/faehigkeiten").catch(() => null); if (!c) return;
  const gaps = c.caps.filter((x) => x.status === "fehlt" || x.status === "teilweise");
  box.innerHTML = gaps.length ? `<div class="card" style="margin-top:14px"><div class="row between" style="flex-wrap:wrap;gap:8px"><b>${ic("badge-check", "ic sm")} ${gaps.length === 1 ? t("Fähigkeiten-Check: 1 Lücke") : t("Fähigkeiten-Check: {n} Lücken", { n: gaps.length })}</b>
      <button class="btn sm" onclick="show('faehig')">${t("Ansehen")}</button></div><div class="small muted" style="margin-top:4px">${gaps.slice(0, 4).map((g) => esc(g.name)).join(" · ")}</div></div>` : "";
}
// Erster Start ohne Einrichtung → Assistent zeigen
setTimeout(async () => { try { const st = await api("GET", "/api/setup/state"); if (!st.done && !st.has_ai) { WIZ.state = st; show("setup"); } } catch (e) {} }, 1200);

// ================================================================ „/“-MENÜ IM CHAT (wie bei Telegram/BotFather)
let CMDS = null, CMDSEL = 0, CMDSUB = null;
const CMD_ALIAS = { start: "hilfe", help: "hilfe", stop: "stopp", abbrechen: "stopp", "stärke": "staerke", "gedächtnis": "gedaechtnis", call: "anruf", new: "neu", btw: "nebenbei" };
async function cmdList() { if (!CMDS) CMDS = await api("GET", "/api/commands?where=dashboard").catch(() => []); return CMDS; }
function cmdHide() { $("cmdPop")?.classList.add("hide"); CMDSUB = null; }
async function cmdMenu() {
  const v = $("input").value;
  if (!/^\/[a-zäöü]*$/i.test(v)) return cmdHide();
  const q = v.slice(1).toLowerCase(), list = (await cmdList()).filter((c) => c.command.startsWith(q) || c.description.toLowerCase().includes(q));
  if (!list.length) return cmdHide();
  CMDSUB = null; CMDSEL = Math.min(CMDSEL, list.length - 1);
  cmdDraw(list.map((c) => ({ key: c.command, title: "/" + c.command, sub: c.description })), t("Befehle"));
}
function cmdDraw(items, head) {
  const p = $("cmdPop"); p._items = items;
  p.innerHTML = `<div class="hd">${esc(head)}</div>` + items.map((it, i) => `<div class="ci ${i === CMDSEL ? "sel" : ""}" onmousedown="event.preventDefault();cmdPick(${i})"><img class="av" src="/icon.svg" alt=""><div><b>${esc(it.title)}</b><span>${esc(it.sub || "")}</span></div></div>`).join("");
  p.classList.remove("hide"); p.querySelector(".ci.sel")?.scrollIntoView({ block: "nearest" });
}
function cmdKey(e) {
  const p = $("cmdPop"); if (!p || p.classList.contains("hide")) return false;
  const n = (p._items || []).length;
  if (e.key === "ArrowDown") { CMDSEL = (CMDSEL + 1) % n; cmdDraw(p._items, p.querySelector(".hd").textContent); }
  else if (e.key === "ArrowUp") { CMDSEL = (CMDSEL - 1 + n) % n; cmdDraw(p._items, p.querySelector(".hd").textContent); }
  else if (e.key === "Enter" || e.key === "Tab") cmdPick(CMDSEL);
  else if (e.key === "Escape") cmdHide();
  else return false;
  e.preventDefault(); return true;
}
async function cmdPick(i) {
  const it = $("cmdPop")._items[i]; if (!it) return; CMDSEL = 0;
  if (CMDSUB) { cmdHide(); $("input").value = ""; return runDashCmd(CMDSUB, it.key); }
  const c = (await cmdList()).find((x) => x.command === it.key);
  if (c.command === "nebenbei") { cmdHide(); $("input").value = "/nebenbei "; $("input").focus(); return; }
  if (c.choices?.length) { CMDSUB = c.command; return cmdDraw(c.choices.map((ch) => ({ key: ch.value, title: ch.label, sub: "" })), "/" + c.command + " – " + t("auswählen")); }
  cmdHide(); $("input").value = ""; runDashCmd(c.command, "");
}
async function runDashCmd(name, arg) {
  name = CMD_ALIAS[name] || name;
  const known = (await cmdList()).some((c) => c.command === name); if (!known) return false;
  const STR = { schnell: 1, medium: 1, stark: 1, ultra: 1 };
  switch (name) {
    case "anruf": callNow(); break;
    case "neu": newChat(); break;
    case "stopp": if (RUNNING) stopRun(); else toast(t("Gerade läuft nichts.")); break;
    case "regler": if (/^[0-3]$/.test(arg)) setLevel(+arg); else togglePop("reglerPop"); break;
    case "staerke": if (STR[arg]) setStrength(arg); else togglePop("strengthPop"); break;
    case "gedaechtnis": if (/^[0-4]$/.test(arg)) { await setSetting("memory.level", +arg); toast("🧠 " + t("Gedächtnis:") + " " + [t("nichts merken"), t("wenig"), t("normal"), t("viel"), t("alles")][+arg]); } else show("memory"); break;
    case "sprache": { const m = { an: "immer", aus: "nie", auto: "wenn_sprache" }[arg]; if (m) { await setSetting("voice.channel_reply", m); toast(t("Sprachnachrichten (Telegram & Co.):") + " " + arg); } else show("voice"); break; }
    case "status": show("regler"); break;
    case "check": show("faehig"); break;
    case "hilfe": show("hilfe"); break;
    case "inkognito": toggleIncog(); break;
    case "vorlesen": toggleSpeak(); toast(SPEAK ? "🔊 " + t("Antworten werden vorgelesen") : t("Vorlesen aus")); break;
    default: return false;
  }
  return true;
}
document.addEventListener("click", (e) => { if (!e.target.closest?.("#cmdPop") && e.target.id !== "input") cmdHide(); });

// ================================================================ WEICHES SCROLLEN (Mausrad gleitet statt springt)
(function smoothWheel() {
  const anim = new Map();
  const canScroll = (el, dy) => {
    for (; el && el !== document.documentElement; el = el.parentElement) {
      const oy = getComputedStyle(el).overflowY;
      if ((oy === "auto" || oy === "scroll") && el.scrollHeight > el.clientHeight + 1) {
        if (dy > 0 ? el.scrollTop + el.clientHeight < el.scrollHeight - 1 : el.scrollTop > 0) return el;
      }
    }
    return null;
  };
  addEventListener("wheel", (e) => {
    if (e.ctrlKey || e.defaultPrevented || LOOK.animations === false || matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    if (Math.abs(e.deltaX) > Math.abs(e.deltaY)) return;
    if (e.deltaMode === 0 && Math.abs(e.deltaY) < 40) return;  // Touchpad: ist schon weich
    if (e.target.closest?.("textarea, select, iframe, .no-smooth")) return;
    const px = e.deltaMode === 1 ? e.deltaY * 38 : e.deltaMode === 2 ? e.deltaY * innerHeight * 0.85 : e.deltaY;
    const el = canScroll(e.target, px); if (!el) return;
    e.preventDefault();
    let s = anim.get(el);
    if (!s) { s = { t: el.scrollTop, run: false }; anim.set(el, s); }
    if (!s.run) s.t = el.scrollTop;
    s.t = Math.max(0, Math.min(el.scrollHeight - el.clientHeight, s.t + px));
    if (s.run) return;
    s.run = true;
    const step = () => {
      const d = s.t - el.scrollTop;
      if (Math.abs(d) < 0.6) { el.scrollTop = s.t; s.run = false; return; }
      const before = el.scrollTop; el.scrollTop += Math.sign(d) * Math.max(1, Math.abs(d) * 0.18);
      if (el.scrollTop === before) { s.run = false; return; }  // Rand erreicht
      requestAnimationFrame(step);
    };
    requestAnimationFrame(step);
  }, { passive: false });
})();

// ================================================================ HILFE (Themen zum Anklicken, mit Befehlen und Suche)
const HELP = [
  { id: "start", ic: "rocket", t: t("Erste Schritte"), s: t("Starten, einrichten, loslegen"), page: "setup",
    x: t("Flexano startest du per **Doppelklick auf das Symbol „Flexano“** (Schreibtisch oder Startmenü). Flexano öffnet sich als **eigenes Programm-Fenster** – ohne Adressleiste und Tabs. Lieber als Tab im Browser? Einstellungen → Allgemein → „Dashboard öffnen als“. Im Browser ist es außerdem immer unter `http://localhost:8765` erreichbar.\n\nBeim ersten Start führt dich der **Einrichtungs-Assistent** durch alles: KI-Anbieter (Key eintragen, wird sofort getestet), passende Modelle, Handy & Rechte. Später findest du ihn unter Einstellungen → Einrichtung."),
    chat: [["/hilfe", t("alle Chat-Befehle")]], term: [["flexano start", t("starten")], ["flexano setup", t("Einrichtung im Terminal")], ["flexano status", t("läuft alles?")]] },
  { id: "chat", ic: "message-square", t: t("Chatten & Befehle"), s: t("Schreiben, Dateien, Befehle mit „/“"), page: "chat",
    x: t("Schreib Flexano einfach, was du willst – Fragen, Aufgaben, „mach mal …“. Mit **+** hängst du Bilder, PDFs, Musik oder Videos an.\n\n**Während Flexano arbeitet**, kannst du weiterschreiben: deine Ergänzung wird sofort eingebaut. Der **Stopp-Knopf** bricht ab.\n\nTipp **„/“** – dann erscheint das Befehls-Menü. Unter jeder Antwort steht, welches KI-Modell geantwortet hat und wie lange es gedauert hat.\n\n**Während der Arbeit** siehst du, was Flexano gerade tut (mit Uhr), und in der **Live-Ansicht** wie in einem Terminal jeden Befehl samt Ausgabe – Befehle mit **Admin-Rechten** sind markiert. Ausschaltbar unter Einstellungen → Chat."),
    chat: [["/neu", t("neues Gespräch")], ["/stopp", t("abbrechen")], ["/nebenbei Frage", t("kurze Nebenfrage, stört die Arbeit nicht")], ["/inkognito", t("wird nicht gespeichert")], ["/vorlesen", t("Antworten vorlesen")]], term: [["flexano chat", t("im Terminal chatten")], ['flexano ask "Frage"', t("eine Frage stellen")]] },
  { id: "sprechen", ic: "audio-lines", t: t("Sprechen & Weckwort"), s: t("Weckwort, Dazwischenreden, Stimme"), page: "voice",
    x: t("Auf der Seite **Sprechen** einmal antippen und reden – oder „Dauerhaft zuhören“ einschalten, dann reagiert Flexano auf **„Flexano, …“** (oder ein eigenes Weckwort).\n\n**Dazwischenreden:** Redest du, während Flexano spricht, hört es auf. Während es arbeitet, baut es deine Ergänzung ein. **„Stopp“** bricht ab. Mit „Erst prüfen, ob ich gemeint bin“ ignoriert es Gespräche mit anderen Leuten.\n\n**Stimmerkennung:** Einmal 3 Sätze einsprechen – dann hört Flexano nur noch auf dich.\n\n**Stimmen:** Browser-Stimme, Google Gemini, OpenAI/ChatGPT, ElevenLabs, Deepgram, Piper (offline) und jeder weitere Anbieter, den Flexano findet. Microsoft Edge gibt es nur auf Wunsch (inoffiziell, nur privat) – mit „Probe“ anhören. (Claude bietet keine Stimme an.) Fällt eine Stimme aus, springt die nächste ein.\n\n**Mikrofon geht nicht?** Browser erlauben das Mikrofon nur über `localhost` (am PC) oder eine `https://`-Adresse. Im WLAN nutzt Flexano dafür automatisch eine sichere Adresse."),
    chat: [], term: [["flexano setup sprechen", t("Sprache einrichten")]] },
  { id: "anruf", ic: "headphones", t: t("Telefonieren"), s: t("Flexano ruft an – oder du rufst an"), page: "voice",
    x: t("Sag z. B. **„Ruf mich an, wenn der Download fertig ist“** – dann klingelt es am PC und auf dem Handy (Telegram mit „Annehmen“-Knopf). Ein Tipp öffnet die Anruf-Seite, ihr redet freihändig.\n\nSelbst anrufen: **/anruf** in Telegram oder im Chat. In Telegram öffnet sich der Anruf **direkt in Telegram** – dafür muss der Fernzugriff „Von überall“ an sein (Flexano bietet dir den Knopf dazu an).\n\n**⚡ Schnell oder 🧠 Gründlich** (im Anruf-Fenster umschaltbar): Bei „Schnell“ antwortet ein flottes Modell sofort; schwere Aufgaben macht das große Modell im Hintergrund und Flexano sagt dir das Ergebnis, sobald es fertig ist."),
    chat: [["/anruf", t("jetzt telefonieren")]], term: [] },
  { id: "telegram", ic: "radio-tower", t: t("Telegram & andere Kanäle"), s: t("Vom Handy schreiben, Sprachnachrichten"), page: "channels",
    x: t("**Telegram einrichten:** In Telegram **@BotFather** öffnen → `/newbot` → Name und Benutzername (endet auf „bot“) → den Token im Dashboard unter Kanäle einfügen (oder im Terminal). Dann deinem Bot „Hallo“ schreiben und dich freigeben.\n\nIm Telegram-Chat gibt es den **Menü-Knopf** mit allen Befehlen. **Sprachnachrichten** versteht Flexano und antwortet auf Wunsch auch mit Sprache.\n\nAuch möglich: Discord (mit „/“-Befehlen), Signal, Matrix, Slack, E-Mail, ntfy."),
    chat: [["/sprache an", t("Antwort als Sprachnachricht")], ["/status", t("Einstellungen anzeigen")]], term: [["flexano channels telegram", t("Telegram koppeln")], ["flexano channels ntfy", t("Push aufs Handy")], ["flexano channels", t("Status aller Kanäle")]] },
  { id: "push", ic: "bell", t: t("Push-Nachrichten"), s: t("Bescheid bekommen, wenn etwas fertig ist"), page: "push",
    x: t("Flexano meldet sich, **wenn eine Antwort fertig ist** (standardmäßig nur, wenn du gerade nicht hinschaust) und **wenn es dich braucht** (Erlaubnis, Rückfrage) – am PC und aufs Handy.\n\nIm Chat: die **Glocke** im Eingabefeld = Push für genau diese Antwort. Oder schreib: „Schick mir eine Push, wenn du fertig bist.“"),
    chat: [], term: [] },
  { id: "modelle", ic: "key-round", t: t("KI-Modelle & Keys"), s: t("Anbieter eintragen, Modelle wählen"), page: "models",
    x: t("Flexano funktioniert mit fast jedem KI-Anbieter: NVIDIA, Groq, Google Gemini, OpenRouter, Mistral, OpenAI, Claude, lokale Modelle (Ollama) und eigene Server. **Mehrere Anbieter = ausfallsicher** – fällt einer aus, springt der nächste ein.\n\nKey holen: Link beim Anbieter öffnen → anmelden → „API Keys“ → neuen Key erstellen → bei Flexano einfügen. Er wird sofort getestet."),
    chat: [], term: [["flexano keys", t("welche Keys da sind")], ["flexano keys add groq", t("Key eintragen")], ["flexano models", t("Modelle je Aufgabe")], ["flexano models auto", t("Modelle automatisch wählen")]] },
  { id: "regler", ic: "gauge", t: t("Regler & Stärke"), s: t("Welche KI und wie gründlich"), page: "regler",
    x: t("**Regler 0–3:** 0 = Standard-Modelle · 1 = Premium nur im Notfall · 2 = Premium plant, Standard arbeitet · 3 = nur Premium (Claude/ChatGPT).\n\n**Stärke:** Schnell · Medium · Stark · Ultra – je gründlicher, desto länger dauert es. Im Chat unten umstellbar, auch pro Nachricht."),
    chat: [["/regler 0", t("Regler stellen")], ["/staerke schnell", t("Stärke stellen")]], term: [] },
  { id: "check", ic: "badge-check", t: t("Fähigkeiten-Check"), s: t("Reichen die Modelle für alles?"), page: "faehig",
    x: t("Prüft, ob deine Modelle für Denken, Prüfen, Bilder sehen, Hören, Sprechen, Telefonieren, Malen, Musik und Video reichen – und zeigt, was fehlt und welcher Anbieter helfen würde. Einmal am Tag prüft er selbst (selbst einrichten · nur Bescheid geben · aus)."),
    chat: [["/check", t("Check anzeigen")]], term: [["flexano check", t("im Terminal")], ["flexano check --fix", t("einrichten, was geht")]] },
  { id: "gedaechtnis", ic: "brain", t: t("Gedächtnis"), s: t("Was sich Flexano merkt"), page: "memory",
    x: t("Mit dem **Gedächtnis-Regler** (0–4) stellst du ein, wie viel sich Flexano merkt – von „nichts“ bis „alles“. Ab Stufe 3 bezieht es auch passende Stellen aus früheren Gesprächen ein; lange Gespräche werden zusammengefasst.\n\nSag einfach **„Merk dir, dass …“** oder **„Vergiss …“**. Was Flexano über dich weiß, siehst und bearbeitest du unter Gedächtnis."),
    chat: [["/gedaechtnis", t("was Flexano über dich weiß")], ["/gedaechtnis 4", t("alles merken")]], term: [] },
  { id: "pc", ic: "laptop", t: t("PC steuern & Rechte"), s: t("Was Flexano auf dem PC darf"), page: "access",
    x: t("Flexano kann Programme öffnen, Dateien bearbeiten, Lautstärke/Helligkeit/WLAN stellen, Fenster steuern, tippen und klicken, Programme installieren.\n\nUnter **Zugriff & Rechte** legst du fest, was es darf: **Sicher** (fragt vor allem, was etwas verändert – empfohlen) · Klug · **Volle Kontrolle** · Nur lesen – und welche Ordner es sehen darf."),
    chat: [], term: [["flexano setup rechte", t("Rechte einstellen")]] },
  { id: "tresor", ic: "lock-keyhole", t: t("Tresor (Passwörter)"), s: t("Geheimnisse sicher ablegen"), page: "vault",
    x: t("Im **Tresor** liegen Passwörter und Zugangsdaten verschlüsselt. Flexano kann sie benutzen (z. B. zum Einloggen), **ohne sie je zu sehen** – die KI bekommt nur einen Platzhalter. Braucht Flexano etwas, fragt es danach und du gibst es in ein sicheres Feld ein."),
    chat: [], term: [] },
  { id: "kalender", ic: "calendar", t: t("Kalender & Erinnerungen"), s: t("Termine, Erinnerungen, Urlaub"), page: "calendar",
    x: t("Sag z. B. **„Trag mir morgen um 15 Uhr Zahnarzt ein“** oder **„Erinnere mich jeden Abend um 22 Uhr ans Handy-Laden“**. Flexano kennt deine nächsten Termine und erinnert dich rechtzeitig. Einträge mit „Automatik pausieren“ (z. B. Urlaub) halten geplante Aufgaben an."),
    chat: [], term: [] },
  { id: "medien", ic: "images", t: t("Bilder, Musik & Videos"), s: t("Erstellen und ansehen"), page: "gallery",
    x: t("„**Mal mir …**“, „**Mach mir ein Lied über …**“, „**Erstelle ein Video von …**“. Alles landet in der Galerie. Für echte KI-Musik und -Videos hilft ein Pollinations-Key (enter.pollinations.ai). Flexano versteht auch Bilder, Fotos und Screenshots, die du anhängst."),
    chat: [], term: [] },
  { id: "automatik", ic: "alarm-clock", t: t("Automatik & Zeitpläne"), s: t("Aufgaben, die von selbst laufen"), page: "auto",
    x: t("„**Fass mir jeden Morgen um 8 die Nachrichten zusammen**“ – Flexano legt einen Zeitplan an. Auslöser reagieren auf Ereignisse (z. B. neue Datei). Beim **Schlafen** geht Flexano nachts die Gespräche durch, räumt das Gedächtnis auf, verbessert Skills und prüft die Modelle."),
    chat: [], term: [] },
  { id: "team", ic: "users", t: t("Team & Sub-Agenten"), s: t("Spezialisten für große Aufgaben"), page: "agents",
    x: t("Bei großen Aufgaben verteilt Flexano Teile an **Spezialisten** (Sub-Agenten) – z. B. Recherche, Programmieren, Prüfen. Unter **Team** siehst du den Stammbaum. **Ein Klick auf einen Agenten** öffnet sein Fenster: **Steckbrief** (wer er ist, Aufgabe, Modell, Chef, Team), **Einstellen** (Name, Rolle, Persönlichkeit, Modell, Werkzeuge – beim Chef auch Flexano' Name und Art) und **Schreiben** (direkt mit genau diesem Agenten chatten)."),
    chat: [], term: [] },
  { id: "skills", ic: "book-open", t: t("Skills & eigene Werkzeuge"), s: t("Gelerntes und Selbstgebautes"), page: "skills",
    x: t("**Skills** sind Anleitungen, die Flexano sich selbst schreibt, wenn es eine Aufgabe gelöst hat – so wird es mit der Zeit besser. Unter **Werkstatt** baut Flexano eigene Werkzeuge und Erweiterungen (z. B. einen Gewohnheiten-Tracker); sie laufen erst nach deiner Freigabe."),
    chat: [], term: [["flexano dev liste", t("Erweiterungen (für Entwickler)")]] },
  { id: "handy", ic: "smartphone", t: t("Vom Handy aus (Fernzugriff)"), s: t("Dashboard und Anrufe unterwegs"), page: "remote",
    x: t("Unter **Fernzugriff**: **Im WLAN** (Handy im selben Netz) oder **von überall** (sicherer Tunnel). Du bekommst einen QR-Code zum Abscannen und setzt ein Passwort. Dann funktionieren auch Anrufe vom Handy."),
    chat: [], term: [["flexano setup fernzugriff", t("im Terminal einrichten")]] },
  { id: "aussehen", ic: "palette", t: t("Aussehen"), s: t("Hell/dunkel, Farben, einfache Ansicht"), page: "look",
    x: t("Unten links schaltet der **Mond/Sonne-Knopf** hell und dunkel um. Unter **Aussehen**: automatisch **wie der PC**, **nach Uhrzeit** oder **nach Sonne**; dazu Farben, runde Ecken, Schriftgröße und die **einfache Ansicht**."),
    chat: [], term: [] },
  { id: "update", ic: "refresh-cw", t: t("Updates"), s: t("Neue Version holen – Daten bleiben"), page: "update",
    x: t("Flexano schaut einmal am Tag auf GitHub nach einer neuen Version und gibt Bescheid. Ein Klick auf **„Jetzt aktualisieren“** (Einstellungen → Updates) oder `flexano update` spielt sie ein: **vorher automatisch ein Backup**, dann wird **nur das Programm** ausgetauscht – deine Einstellungen, Keys, Chats und das Gedächtnis bleiben. Gefällt dir die neue Version nicht: **„rückgängig“**.\n\n**Kanal:** „Stabil“ = nur fertige Versionen · „Neueste“ = jede Änderung sofort (für Tester). Auf Wunsch spielt Flexano Updates auch selbst ein."),
    chat: [], term: [["flexano update", t("nachsehen und einspielen")], ["flexano update prüfen", t("nur nachsehen")], ["flexano update zurück", t("letztes Update rückgängig")], ["flexano update kanal neueste", t("jede Änderung sofort")]] },
  { id: "terminal", ic: "command", t: t("Alle Terminal-Befehle"), s: t("flexano start, doctor, setup …"), page: "",
    x: t("Alles, was im Dashboard geht, geht auch im Terminal mit **flexano**. Deutsche Namen funktionieren auch (z. B. `flexano doktor`, `flexano einrichten`)."),
    chat: [], term: [["flexano start / stop / restart", t("starten, beenden, neu starten")], ["flexano status", t("Überblick")], ["flexano setup", t("Einrichtung")], ["flexano doctor", t("prüfen & reparieren")], ["flexano check", t("Fähigkeiten-Check")], ["flexano keys / models / channels", t("Keys, Modelle, Kanäle")], ["flexano logs -f", t("Protokoll live")], ["flexano autostart an", t("mit dem PC starten")], ["flexano backup", t("Daten sichern")], ["flexano update", t("neue Version")], ["flexano hilfe", t("alle Befehle")]] },
  { id: "probleme", ic: "stethoscope", t: t("Probleme lösen"), s: t("Wenn etwas nicht klappt"), page: "doctor",
    x: t("Der **Doktor** prüft alles und repariert selbst, was gefahrlos geht – im Dashboard oder im Terminal (funktioniert auch, wenn das Dashboard nicht startet). Stürzt Flexano ab, startet der Wächter es von selbst neu.\n\nHilft nichts: neu starten, ins Protokoll schauen."),
    chat: [["/status", t("was eingestellt ist")]], term: [["flexano doctor", t("prüfen & reparieren")], ["flexano restart", t("neu starten")], ["flexano logs -f", t("Protokoll live ansehen")]] },
  { id: "daten", ic: "shield-check", t: t("Datenschutz & Daten"), s: t("Wo deine Daten liegen"), page: "",
    x: t("Deine Daten (Einstellungen, Keys, Chats, Gedächtnis) liegen **nur auf deinem PC** in `~/.flexano` – nur für dich lesbar und getrennt vom Programm. An KI-Anbieter geht nur, was für eine Antwort nötig ist. Mit **Inkognito** wird ein Gespräch gar nicht gespeichert.\n\n**Backup:** `flexano backup` legt einen eigenen Ordner mit dem Backup (Programm + Daten) und einer passenden Anleitung an – standardmäßig in `~/Flexano-Backups`, oder z. B. direkt auf einen USB-Stick: `flexano backup /media/…`. API-Keys und Tresor sind aus Sicherheit nie dabei."),
    chat: [["/inkognito", t("nicht speichern")]], term: [["flexano backup", t("Sicherung (ohne Keys)")], ["flexano backup /media/STICK", t("direkt auf einen USB-Stick")]] },
];
let HELP_OPEN = "";
function loadHelp() {
  const q = ($("helpQ")?.value || "").trim().toLowerCase(), words = q.split(/\s+/).filter(Boolean);
  const hay = (h) => [h.t, h.s, h.x, ...h.chat.flat(), ...h.term.flat()].join(" ").toLowerCase();
  const list = HELP.filter((h) => words.every((w) => hay(h).includes(w)));
  const cur = HELP.find((h) => h.id === HELP_OPEN);
  $("helpDetail").innerHTML = cur ? helpCard(cur) : "";
  $("helpGrid").innerHTML = list.length ? list.map((h) => `<button class="helpitem ${h.id === HELP_OPEN ? "on" : ""}" onclick="openHelp('${h.id}')"><span class="hic">${ic(h.ic)}</span><span><b>${esc(h.t)}</b><small>${esc(h.s)}</small></span></button>`).join("")
    : `<p class="muted">${t("Nichts gefunden. Probier ein anderes Wort – oder frag Flexano einfach im Chat.")}</p>`;
  if (q && list.length === 1 && HELP_OPEN !== list[0].id) openHelp(list[0].id);
}
function helpCard(h) {
  const cmd = (arr, kind) => arr.map(([c, d]) => `<div class="helpcmd"><code>${esc(c)}</code><span class="small muted">${esc(d)}</span>
    ${kind === "chat" ? `<button class="btn sm ghost" onclick="helpTry('${esc(c.split(" ")[0])}')">${t("Ausprobieren")}</button>` : `<button class="btn sm ghost" onclick="navigator.clipboard.writeText('${esc(c)}');toast(${esc(JSON.stringify(t("Kopiert – im Terminal einfügen")))})">${ic("copy", "ic sm")}</button>`}</div>`).join("");
  return `<div class="card helpdetail"><div class="row between" style="gap:10px"><h2 style="margin:0">${ic(h.ic)} ${esc(h.t)}</h2><button class="btn sm ghost" onclick="HELP_OPEN='';loadHelp()">${ic("x", "ic sm")}</button></div>
    <div class="md" style="margin-top:10px">${md(h.x)}</div>
    ${h.chat.length ? `<h3 class="helph">${ic("message-square", "ic sm")} ${t("Im Chat (Dashboard, Telegram …)")}</h3>${cmd(h.chat, "chat")}` : ""}
    ${h.term.length ? `<h3 class="helph">${ic("command", "ic sm")} ${t("Im Terminal")}</h3>${cmd(h.term, "term")}` : ""}
    ${h.page ? `<button class="btn pri" style="margin-top:14px" onclick="show('${h.page}')">${ic("arrow-right", "ic sm")} ${t("Dorthin")}</button>` : ""}</div>`;
}
function openHelp(id) { HELP_OPEN = id; loadHelp(); $("helpDetail").scrollIntoView({ behavior: "smooth", block: "start" }); }
function helpTry(c) { show("chat"); $("input").value = c + " "; $("input").focus(); if (!/\s/.test(c)) cmdMenu(); }
addEventListener("keydown", (e) => { if (e.key === "F1") { e.preventDefault(); show("hilfe"); } });

// ================================================================ MIKROFON: nur über sichere Verbindung (Regel der Browser)
async function getMic(opts) {
  if (!navigator.mediaDevices?.getUserMedia) { micHelp(); throw new Error(t("Mikrofon braucht eine sichere Verbindung (siehe Hinweis)")); }
  try { return await navigator.mediaDevices.getUserMedia(opts); }
  catch (e) {
    if (e.name === "NotAllowedError") throw new Error(t("Mikrofon ist im Browser blockiert – oben links in der Adressleiste beim Schloss/Mikrofon-Symbol erlauben"));
    if (e.name === "NotFoundError") throw new Error(t("Kein Mikrofon gefunden – ist eins angeschlossen und eingeschaltet?"));
    throw e;
  }
}
async function micHelp() {
  const r = await api("GET", "/api/remote").catch(() => ({}));
  const here = ["localhost", "127.0.0.1"].includes(location.hostname);
  callBox(`<div class="callcard" style="text-align:left"><h2 style="justify-content:flex-start">${ic("mic-off")} ${t("Mikrofon braucht eine sichere Verbindung")}</h2>
    <p class="small" style="margin:8px 0 14px">${t("Du hast Flexano über <code>{adresse}</code> geöffnet. Über Adressen ohne „https“ sperren alle Browser das Mikrofon – das ist eine Sicherheitsregel.", { adresse: esc(location.origin) })}</p>
    ${r.lan_url ? `<p class="small" style="margin:0 0 6px">${t("<b>Im WLAN (Handy, Tablet):</b> diese sichere Adresse öffnen. Beim ersten Mal warnt der Browser („nicht sicher“) – dann auf <i>Erweitert → Weiter zu …</i> tippen. Das ist dein eigener PC.")}</p>
      <a class="btn pri" style="margin-bottom:12px" href="${esc(r.lan_url + location.pathname + location.hash)}">${ic("lock-keyhole", "ic sm")} ${t("{adresse} öffnen", { adresse: esc(r.lan_url) })}</a>` : ""}
    ${r.tunnel_url ? `<p class="small" style="margin:0 0 6px"><b>${t("Von überall:")}</b></p><a class="btn" style="margin-bottom:12px" href="${esc(r.tunnel_url)}">${esc(r.tunnel_url)}</a>` : ""}
    <p class="small muted" style="margin:6px 0 14px">${t("<b>Am PC selbst:</b> einfach <code>http://localhost:8765</code> benutzen – dort geht das Mikrofon immer.")}${!r.lan_url && !r.tunnel_url ? " " + t("Fürs Handy: Einstellungen → Fernzugriff einschalten.") : ""}</p>
    <div class="row" style="gap:8px">${!here ? `<a class="btn" href="http://localhost:8765/${location.hash}">${t("Am PC: localhost öffnen")}</a>` : ""}<button class="btn" onclick="callBox('')">${t("Schließen")}</button></div></div>`);
}

// Größe des Fensters geändert (Handy drehen, Fenster ziehen) → Menü passend umstellen
let RESZ; addEventListener("resize", () => { clearTimeout(RESZ); RESZ = setTimeout(() => { autoSidebar(currentPage()); if (innerWidth > 900) { toggleNav(false); $("p-chat")?.classList.remove("showsess"); } }, 150); });
// Gesprächsliste auf dem Handy: nach Auswahl eines Chats wieder einklappen
document.addEventListener("click", (e) => { if (innerWidth <= 900 && e.target.closest?.("#p-chat .sessions .s, #p-chat .sessions .btn.pri")) { $("p-chat").classList.remove("showsess"); $("navShade")?.classList.remove("on"); } });

// ================================================================ ARBEITSANZEIGE (was Flexano gerade macht) + LIVE-ANSICHT (Terminal & PC)
function dur(ms) { const s = Math.floor(ms / 1000); return s < 60 ? t("{n} Sek.", { n: s }) : t("{m} Min. {n} Sek.", { m: Math.floor(s / 60), n: s % 60 }); }
function accLabel() {
  const lv = get("access.level") || "nachfragen", sc = get("access.scope") || "lesen_ueberall";
  const L = (typeof LEVEL_ACC !== "undefined" && LEVEL_ACC[lv]) || [lv, "shield"];
  return `<span class="accb ${lv}" title="${t("Was Flexano darf – änderbar unter Zugriff & Rechte")}" onclick="event.stopPropagation();show('access')">${ic(L[1], "ic sm")} ${esc(L[0])}${sc === "ganzer_pc" ? " · " + t("ganzer PC") : ""}</span>`;
}
function workStart(el) {
  const w = el.querySelector(".work"); if (!w) return;
  w.classList.remove("hide"); el._t0 = Date.now(); w.querySelector(".wacc").innerHTML = accLabel();
  clearInterval(el._wt); el._wt = setInterval(() => { const t = w.querySelector(".wtime"); if (t) t.textContent = dur(Date.now() - el._t0); }, 1000);
  w.querySelector(".wtime").textContent = t("0 Sek.");
}
function workSet(el, txt) { const t = el.querySelector(".work .wtxt"); if (t && txt) { t.textContent = txt.slice(0, 140); t.title = txt; } }
function workEnd(el) {
  clearInterval(el._wt); const w = el.querySelector(".work"); if (!w) return;
  w.classList.add("hide");
  const c = el.querySelector(".cons"); if (c && !c.classList.contains("hide")) c.open = false;  // nach der Arbeit zuklappen
  const m = el.querySelector(".mdl"); if (m && el._t0) m.dataset.dur = dur(Date.now() - el._t0);
}
const TOOLTXT = {
  shell: (a) => t("Terminal: {cmd}", { cmd: a.command || "" }), python: () => t("Führt Python-Code aus"), web_search: (a) => t("Sucht im Internet: {q}", { q: a.query || "" }),
  web_fetch: (a) => { try { return t("Liest Webseite: {host}", { host: new URL(a.url).hostname }); } catch (e) { return t("Liest eine Webseite"); } },
  read_file: (a) => t("Liest {datei}", { datei: String(a.path || "").split("/").pop() }), write_file: (a) => t("Schreibt {datei}", { datei: String(a.path || "").split("/").pop() }),
  edit_file: (a) => t("Ändert {datei}", { datei: String(a.path || "").split("/").pop() }), list_dir: (a) => t("Schaut in den Ordner {pfad}", { pfad: a.path || "" }),
  browser: (a) => t("Im Browser: {aktion}", { aktion: `${a.action || ""} ${a.url || ""}` }), pc: (a) => t("Am PC: {aktion}", { aktion: `${a.action || ""} ${a.value || a.text || ""}` }), desktop: (a) => t("Am PC: {aktion}", { aktion: a.action || "" }),
  memory: () => t("Merkt sich etwas"), calendar: () => t("Schaut in den Kalender"), image_generate: () => t("Malt ein Bild"), music_create: () => t("Macht Musik"), video_create: () => t("Macht ein Video"),
  delegate: (a) => t("Gibt eine Teilaufgabe ab: {task}", { task: a.task || "" }), notify_user: () => t("Schickt dir eine Nachricht"), call_user: () => t("Ruft dich an"), calculator: () => t("Rechnet"),
  skill_view: () => t("Liest eine Anleitung (Skill)"), session_search: () => t("Durchsucht frühere Gespräche"), weather: (a) => a.place ? t("Holt das Wetter für {ort}", { ort: a.place }) : t("Holt das Wetter"),
};
const LIVE_TOOLS = new Set(["shell", "python", "pc", "desktop", "browser", "write_file", "edit_file", "open_with", "apps"]);
function isAdmin(name, a) { return (name === "shell" && /\bsudo\b/.test(a.command || "")) || (name === "pc" && /^(install|admin)$/.test(a.action || "")) || !!a.admin; }
function workEv(el, ev) {
  const ty = ev.type, a = ev.args || {};
  if (ty === "model" && !ev.depth) workSet(el, t("Denkt nach mit {name} …", { name: shortModel(ev.model) }));
  else if (ty === "plan" && !ev.depth) workSet(el, t("Plant {n} Schritte …", { n: ev.steps.length }));
  else if (ty === "step" && ev.state === "start" && !ev.depth) workSet(el, t("Schritt {n}: {ziel}", { n: ev.index + 1, ziel: ev.goal }));
  else if (ty === "check" && !ev.depth) workSet(el, t("Prüft das Ergebnis …"));
  else if (ty === "status" && !ev.depth) workSet(el, ev.text);
  else if (ty === "subagent" && ev.state === "start") workSet(el, t("Spezialist {name} arbeitet: {task}", { name: ev.agent || "", task: ev.task || "" }));
  else if (ty === "approval" || ty === "question") workSet(el, t("Wartet auf dich …"));
  else if (ty === "tool_call") {
    const f = TOOLTXT[ev.name]; workSet(el, (ev.depth ? t("Spezialist –") + " " : "") + (f ? f(a) : t("Benutzt Werkzeug:") + " " + ev.name));
    if (LIVE_TOOLS.has(ev.name) && get("chat.live") !== false) consLine(el, ev, a);
  } else if (ty === "tool_result" && LIVE_TOOLS.has(ev.name) && get("chat.live") !== false) consOut(el, ev);
}
function consBox(el) {
  const c = el.querySelector(".cons"); if (!c) return null;
  if (c.classList.contains("hide")) { c.classList.remove("hide"); c.querySelector(".cacc").innerHTML = accLabel(); }
  return c.querySelector(".consbody");
}
function consLine(el, ev, a) {
  const b = consBox(el); if (!b) return;
  const cmd = ev.name === "shell" ? a.command : ev.name === "python" ? (a.code || "").split("\n").slice(0, 6).join("\n") + ((a.code || "").split("\n").length > 6 ? "\n…" : "")
    : ev.name === "write_file" || ev.name === "edit_file" ? `${ev.name === "write_file" ? t("schreibe") : t("ändere")} ${a.path || ""}` : `${ev.name} ${a.action || ""} ${a.value || a.url || a.text || a.path || ""}`;
  const pr = ev.name === "shell" ? "$" : ev.name === "python" ? ">>>" : "›";
  b.insertAdjacentHTML("beforeend", `<div class="cl-cmd" id="cl-${esc(ev.id || "")}"><span class="pr">${pr}</span><span class="cmd">${esc(cmd || "")}</span>${isAdmin(ev.name, a) ? `<span class="adm" title="${t("Läuft mit Admin-Rechten (sudo)")}">${ic("shield", "ic sm")} ${t("Admin")}</span>` : ""}<span class="run"></span></div>`);
  b.scrollTop = 1e9;
}
function consOut(el, ev) {
  const b = el.querySelector(".cons .consbody"); if (!b) return;
  b.querySelector(`#cl-${CSS.escape(ev.id || "")} .run`)?.remove();
  const out = String(ev.result || "").trim();
  if (out) b.insertAdjacentHTML("beforeend", `<div class="cl-out ${ev.error ? "err" : ""}">${esc(out.slice(0, 1500))}${out.length > 1500 ? "\n… (" + t("gekürzt") + ")" : ""}</div>`);
  b.scrollTop = 1e9;
}

// ---- Anruf: Schnell/Gründlich umschalten + Ergebnisse aus dem Hintergrund vorlesen
function callModeHtml() {
  const m = (VOPT?.settings || {}).call_model || get("voice.call_model") || "schnell";
  return `<div class="seg" style="display:inline-flex;margin:-10px 0 16px">${[["schnell", "⚡ " + t("Schnell")], ["gruendlich", "🧠 " + t("Gründlich")]].map(([k, l]) => `<button class="${k === m ? "on" : ""}" onclick="setCallMode('${k}')">${l}</button>`).join("")}</div>`;
}
async function setCallMode(k) { await voiceSet("call_model", k); document.querySelectorAll(".callmode").forEach((x) => (x.innerHTML = callModeHtml())); toast(k === "schnell" ? "⚡ " + t("Schnell: Schweres läuft im Hintergrund") : "🧠 " + t("Gründlich: großes Modell antwortet direkt")); }
async function bgDone(ev) {
  const inVoice = CALLMODE || $("p-voice")?.classList.contains("on");
  if (!inVoice || !VSID || ev.voice_session !== VSID) { toast("✅ " + t("Im Hintergrund fertig: {text}", { text: ev.text.slice(0, 160) }), 10000); return; }
  for (let i = 0; i < 200 && (VSPEAKING || RUN_ACTIVE || VBUSY || VREC); i++) await new Promise((r) => setTimeout(r, 300));  // nicht ins Wort fallen
  vLog("a", "📥 " + ev.text); vState("speak", t("Spreche …"), "");
  await say(t("Übrigens, das Ergebnis ist da:") + " " + ev.text); afterTurn();
}
