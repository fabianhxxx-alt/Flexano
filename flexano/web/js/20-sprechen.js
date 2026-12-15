// Flexano Dashboard – Teil: Sprechen (Stimme, Vorlesen, Ja/Nein per Stimme)
// Alle Teile werden in Reihenfolge (app.js, dann js/*.js nach Namen) zu EINEM Skript zusammengesetzt –
// gemeinsame Namen (S, $, t, api …) kommen aus app.js.

// ================================================================ SPRECHEN
const NATIVE_TTS = window.FlexanoTTS || null;  // nur in der Flexano-App (Android-Sprachausgabe)
function nativeSay(text) {
  return new Promise((res) => {
    let ok = false;
    const fin = () => { VSPEAKING = false; SAY_DONE = null; window.__fpTtsDone = null; res(true); };
    try { ok = NATIVE_TTS.speak(plain(text).slice(0, 3900), get("voice.language") || LANG); } catch (e) { ok = false; }
    if (!ok) return res(false);
    VSPEAKING = true; SAY_DONE = fin; window.__fpTtsDone = fin;
    setTimeout(() => { if (SAY_DONE === fin) fin(); }, 180000);
  });
}
let VOPT = null, VSTREAM = null, VCTX = null, VPROC = null, VBUF = [], VREC = false, VSPEECH = 0, VSIL = 0, VNOISE = 0.01, VBUSY = false, WAKE = false, VMODE = "idle", VFOLLOW = 0, VSID = null, VAUDIO = null;
const ORB_HTML = '<div class="og"></div><div class="oa"></div><div class="oc"><div class="ob b1"></div><div class="ob b2"></div><div class="ob b3"></div><div class="os"></div><div class="oi"></div></div><div class="or"></div><div class="or r2"></div><div class="op"><i></i><i></i><i></i></div>';
let ORB_LVL = 0;
function orbLevel(x) {  // Lautstärke → Kugel (weich geglättet)
  ORB_LVL = x > ORB_LVL ? ORB_LVL * 0.5 + x * 0.5 : ORB_LVL * 0.85 + x * 0.15;
  const v = Math.min(1, ORB_LVL).toFixed(3);
  $("orb")?.style.setProperty("--lvl", v); $("callOrb")?.style.setProperty("--lvl", v);
}
function vState(st, txt, hint) {
  if (st === "idle" && !WAKE && VSTREAM && !CALLMODE) setTimeout(() => { if (VMODE === "idle" && !WAKE) micOff(); }, 0);  // Bereit = Mikro aus
  $("voiceEnd")?.classList.toggle("hide", st === "idle" && !WAKE);
  const oc = "orb " + st + (st === "speak" && !VPLAY ? " novol" : ""); if ($("callOrb")) $("callOrb").className = oc + " mini"; if (CALLMODE && $("callState")) $("callState").textContent = st === "speak" ? t("Flexano spricht …") : st === "think" ? t("Denkt nach …") : txt; VMODE = st; $("orb").className = oc + (WAKE ? " wake" : ""); if (st === "idle") orbLevel(0); $("voiceState").textContent = txt; if (hint !== undefined) $("voiceHint").textContent = hint; }
function vLog(who, text, model) {
  $("voiceLog").insertAdjacentHTML("beforeend", `<div class="${who}">${who === "u" || who === "x" ? esc(text) : `<div class="md">${md(text)}</div>`}${model && get("chat.show_model") !== false ? `<span class="vmdl">${ic("cpu", "ic sm")} ${esc(prettyModel(model))}</span>` : ""}</div>`);
  $("voiceLog").scrollTop = 1e9;
}
async function loadVoice() {
  VOPT = await api("GET", "/api/voice/options"); const v = VOPT.settings || {};
  $("vTts").innerHTML = VOPT.tts.map((te) => `<option value="${te.id}" ${te.id === (v.tts || "browser") ? "selected" : ""} ${te.ready ? "" : "disabled"}>${esc(te.label)}${te.ready || te.info ? "" : " – " + t("braucht {was}", { was: esc(te.need || t("Einrichtung")) })}</option>`).join("")
    + `<option disabled>── ${t("Weitere Anbieter: Key unter Sprach-Anbieter eintragen")} ──</option>`;
  $("vStt").innerHTML = VOPT.stt.map((te) => `<option value="${te.id}" ${te.id === (v.stt || "cloud") ? "selected" : ""} ${te.ready ? "" : "disabled"}>${te.label}${te.ready ? "" : " – " + t("nicht installiert")}</option>`).join("");
  fillVoices(); $("vRate").value = v.rate || "+0%"; $("vWake").value = (v.wake_words || []).join(", "); $("vSens").value = v.sensitivity ?? 0.5; $("vSensV").textContent = v.sensitivity ?? 0.5;
  $("vFollow").value = v.followup_seconds ?? 8; $("vSpeakChat").checked = v.speak_answers !== false; $("vBarge").checked = v.barge_in !== false; drawBargeMode(); drawSpeaker(); drawSpeech();
  $("wakeWords").textContent = t("Weckwörter:") + " " + VOPT.wake_names.slice(0, 4).join(", ");
  drawVoiceAccess();
  const inst = VOPT.installed, st = VOPT.install_state || {};
  $("vInstall").innerHTML = `<div class="muted" style="margin:10px 0 6px;font-weight:700">${t("Lokal & offline (optional)")}</div>
    <div class="row" style="gap:6px">${!inst.faster_whisper ? `<button class="btn sm" onclick="voiceInstall('faster_whisper',this)">${ic("download", "ic sm")} ${t("Lokale Spracherkennung")}</button>` : `<span class="badge ok">${t("Lokale Erkennung bereit")}</span>`}
    ${!inst.edge ? `<button class="btn sm" onclick="fxConfirm(${esc(JSON.stringify(t("Edge-Stimmen sind kein offizieller Dienst: Flexano nutzt dafür die Vorlesefunktion des Edge-Browsers. Microsoft erlaubt das anderen Programmen nicht ausdrücklich und kann es jederzeit abschalten. Nur für private Nutzung, auf eigenes Risiko. Trotzdem installieren?")))}).then((ok) => { if (ok) { voiceInstall('edge',this) } })">${ic("download", "ic sm")} ${t("Edge-Stimmen (inoffiziell)")}</button>` : `<span class="badge ok">${t("Edge-Stimmen bereit")}</span>`}
    ${!(inst.piper && inst.piper_voices.length) ? `<button class="btn sm" onclick="voiceInstall('piper',this)">${ic("download", "ic sm")} ${t("Piper (lokale Stimme, ~60 MB)")}</button>` : `<span class="badge ok">${t("Piper bereit")}</span>`}</div>
    ${Object.entries(st).filter(([, s]) => s === "läuft").map(([k]) => `<div class="small muted" style="margin-top:6px"><span class="spin"></span> ${t("{name} wird installiert …", { name: k })}</div>`).join("")}`;
}
function vKey(eng) { return ((VOPT?.tts || []).find((x) => x.id === eng) || {}).key || "voice_" + eng.replace(/[^a-zA-Z0-9_]/g, "_"); }
async function fillVoices() {
  const eng = $("vTts").value, te = (VOPT?.tts || []).find((x) => x.id === eng) || {}, cur = (VOPT?.settings || {})[vKey(eng)];
  let list = te.voices || [];
  if (eng === "browser") list = speechSynthesis.getVoices().filter((x) => x.lang?.startsWith(get("voice.language") || LANG)).map((x) => x.name);
  if (eng === "elevenlabs" && te.ready) list = await api("GET", "/api/voice/voices?engine=elevenlabs").catch(() => list);
  const items = list.map((n) => typeof n === "string" ? { id: n, label: n } : n);
  if (cur && !items.some((x) => x.id === cur)) items.unshift({ id: cur, label: cur + " (" + t("eigene") + ")" });
  $("vVoice").innerHTML = items.map((x) => `<option value="${esc(x.id)}" ${x.id === cur ? "selected" : ""}>${esc(x.label)}</option>`).join("")
    + (te.free_text || eng === "openai" ? `<option value="__eigen">${t("Andere Stimme eingeben …")}</option>` : "") || `<option value="">${t("Standard")}</option>`;
}
async function voicePick(v) {
  const eng = $("vTts").value;
  if (v === "__eigen") { v = (await fxPrompt(t("Name oder ID der Stimme (steht beim Anbieter):")) || "").trim(); if (!v) return fillVoices(); }
  await voiceSet(vKey(eng), v); fillVoices();
}
function drawBargeMode() {
  const v = VOPT?.settings || {}, m = v.barge_check === "pruefen" ? "pruefen" : "sofort";
  $("vBargeMode").style.display = v.barge_in === false ? "none" : "";
  $("vBargeMode").querySelectorAll("button").forEach((b) => b.classList.toggle("on", b.dataset.v === m));
  $("vBargeHelp").textContent = m === "pruefen"
    ? t("Gut, wenn noch jemand im Raum ist: Flexano spricht leiser weiter und prüft in ca. 1 Sekunde, ob du ihn meinst. Redest du mit jemand anderem, macht es einfach weiter. Mit Weckwort oder „Stopp“ reagiert es immer sofort.")
    : t("Flexano verstummt, sobald du redest – am schnellsten, wenn du allein bist.");
}
async function voiceSet(k, v) { await setSetting("voice." + k, v); if (VOPT) VOPT.settings[k] = v; if (k === "tts") { await fillVoices(); voiceSet(vKey(v), $("vVoice").value); } }
async function voiceInstall(what, b) { b.disabled = true; b.innerHTML = `<span class="spin"></span> ${t("installiere …")}`; await api("POST", "/api/voice/install", { what }); toast(t("Wird im Hintergrund installiert (1–5 Min.)")); const iv = setInterval(async () => { await loadVoice(); if (!(VOPT.install_state || {})[what] || VOPT.install_state[what] !== "läuft") clearInterval(iv); }, 5000); }
async function voiceTest() {  // genau die gewählte Stimme ausprobieren (ohne automatischen Ersatz)
  const eng = $("vTts").value, txt = t("Hallo! Ich bin {name}. So klinge ich.", { name: get("general.name") || "Flexano" });
  if (eng === "browser") return say(txt);
  try {
    const r = await fetch("/api/voice/tts", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ text: txt, engine: eng, voice: $("vVoice").value }) });
    if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail || r.status);
    const a = new Audio(URL.createObjectURL(await r.blob())); a.play();
  } catch (e) { toast(t("Diese Stimme geht gerade nicht:") + " " + e.message, 8000); }
}
async function say(text) {
  const v = VOPT?.settings || get("voice") || {}, eng = v.tts || "browser"; VSAYING = text || "";
  try { VAUDIO?.pause(); } catch (e) {}
  if (eng === "browser" || !text) {
    if (NATIVE_TTS && text && await nativeSay(text)) return;
    VSPEAKING = true;
    return new Promise((res) => { const fin = () => { VSPEAKING = false; SAY_DONE = null; res(); }; SAY_DONE = fin; speechSynthesis.cancel(); const u = new SpeechSynthesisUtterance(plain(text).slice(0, 3000)); u.lang = get("voice.language") || LANG; const vv = speechSynthesis.getVoices().find((x) => x.name === v.voice_browser) || speechSynthesis.getVoices().find((x) => x.lang?.startsWith(get("voice.language") || LANG)); if (vv) u.voice = vv; u.onend = fin; u.onerror = fin; speechSynthesis.speak(u); });
  }
  try {
    const r = await fetch("/api/voice/tts", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ text: plain(text) }) });
    if (!r.ok) throw new Error((await r.json()).detail);
    const url = URL.createObjectURL(await r.blob()); VAUDIO = new Audio(url);
    VPLAY = null; VPHIST = []; VCOUP_NOW = 0;
    if (VCTX && VCTX.state !== "closed") {  // Wiedergabe durch das Mikro-Audiosystem leiten → Flexano kann mithören
      try { const node = VCTX.createMediaElementSource(VAUDIO); VPLAY = VCTX.createAnalyser(); VPLAY.fftSize = 1024; node.connect(VPLAY); VPLAY.connect(VCTX.destination); } catch (e) { VPLAY = null; }
    }
    VSPEAKING = true; VECHO = 0; VSAY_T0 = performance.now();
    await new Promise((res) => { const fin = () => { if (VCOUP_NOW) VCOUP = VCOUP * 0.7 + VCOUP_NOW * 0.3; VSPEAKING = false; SAY_DONE = null; res(); }; SAY_DONE = fin; VAUDIO.onended = fin; VAUDIO.onerror = fin; VAUDIO.play().catch(fin); });
  } catch (e) { toast(t("Stimme: {fehler} – nehme Browser-Stimme", { fehler: e.message })); const o = v.tts; v.tts = "browser"; await say(text); v.tts = o; }
}
function wavFrom(chunks, rate) {
  const len = chunks.reduce((a, c) => a + c.length, 0), step = rate / 16000, n = Math.floor(len / step), pcm = new Int16Array(n);
  let flat = new Float32Array(len), o = 0; chunks.forEach((c) => { flat.set(c, o); o += c.length; });
  for (let i = 0; i < n; i++) pcm[i] = Math.max(-1, Math.min(1, flat[Math.floor(i * step)])) * 32767;
  const buf = new ArrayBuffer(44 + n * 2), dv = new DataView(buf), w = (p, s) => [...s].forEach((c, i) => dv.setUint8(p + i, c.charCodeAt(0)));
  w(0, "RIFF"); dv.setUint32(4, 36 + n * 2, true); w(8, "WAVE"); w(12, "fmt "); dv.setUint32(16, 16, true); dv.setUint16(20, 1, true); dv.setUint16(22, 1, true);
  dv.setUint32(24, 16000, true); dv.setUint32(28, 32000, true); dv.setUint16(32, 2, true); dv.setUint16(34, 16, true); w(36, "data"); dv.setUint32(40, n * 2, true);
  new Int16Array(buf, 44).set(pcm); return new Blob([buf], { type: "audio/wav" });
}
let VSAYING = "", VLASTQ = "", VNOTYOU = false;
let VPLAY = null, VPHIST = [], VCOUP = 0.15, VCOUP_NOW = 0, VSAY_T0 = 0;
function playRms() { if (!VPLAY) return 0; const b = new Float32Array(VPLAY.fftSize); VPLAY.getFloatTimeDomainData(b); let r = 0; for (const x of b) r += x * x; return Math.sqrt(r / b.length); }
let VPEAK = 0, VFORCE = false, VNOSPEECH = 0;
let VSPEAKING = false, RUN_ACTIVE = false, RUN_ABORT = null, VCANCEL = false, VECHO = 0, VBARGED = false, VPENDING = [], SAY_DONE = null;
const STOPWORDS = /^\s*(stopp|stop|halt|abbrechen|aufhören|hör auf|sei still|ruhe|lass es|vergiss es)\b/i;
async function micOn() {
  if (VSTREAM) return;
  VSTREAM = await getMic({ audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true } });
  VCTX = new AudioContext(); const src = VCTX.createMediaStreamSource(VSTREAM);
  VPROC = VCTX.createScriptProcessor(2048, 1, 1); src.connect(VPROC); VPROC.connect(VCTX.destination);
  let pre = [];
  VPROC.onaudioprocess = (e) => {
    if (VBUSY && VMODE !== "answer") return;  // gerade beim Verstehen
    const barge = (VOPT?.settings || {}).barge_in !== false, check = (VOPT?.settings || {}).barge_check === "pruefen" || !!(VOPT?.settings || {}).speaker_lock;
    const busy = VSPEAKING || RUN_ACTIVE;  // Flexano spricht oder arbeitet
    if (busy && !barge && VMODE !== "answer") return;
    const d = new Float32Array(e.inputBuffer.getChannelData(0)); let rms = 0; for (const x of d) rms += x * x; rms = Math.sqrt(rms / d.length);
    orbLevel(VSPEAKING && VPLAY && !VREC ? playRms() * 6 : VREC || VMODE === "hear" || VMODE === "direct" ? Math.max(0, rms - VNOISE * 2) * 9 : 0);
    // Echo der eigenen Stimme: Flexano hört mit, was es gerade abspielt, und rechnet aus, wie viel davon im Mikrofon landet.
    // Alles, was deutlich lauter ist als dieses erwartete Echo, bist du.
    let thr;
    if (VSPEAKING && VPLAY) {
      const p = playRms(); VPHIST.push(p); if (VPHIST.length > 8) VPHIST.shift();
      const pmax = Math.max(...VPHIST), early = performance.now() - VSAY_T0 < 700;
      if (early && !VREC && p > 0.01) VCOUP_NOW = Math.max(VCOUP_NOW, Math.min(3, rms / pmax));  // am Anfang: wie stark koppelt der Lautsprecher ins Mikro?
      const coup = Math.max(VCOUP, VCOUP_NOW);
      thr = Math.max(0.025, coup * pmax * 2.2 + VNOISE * 4);
    } else if (VSPEAKING) {  // Browser-Stimme: kein Mithören möglich → Echo nur am Anfang messen, dann einfrieren
      if (!VREC && performance.now() - VSAY_T0 < 700) VECHO = Math.max(VECHO, rms);
      thr = Math.max(0.035, VECHO * 1.8, VNOISE * 5);
    } else { VECHO *= 0.9; thr = Math.max(0.012, VNOISE * 3); }
    if (!VREC) {
      if (!busy) VNOISE = VNOISE * 0.98 + rms * 0.02;
      pre.push(d); if (pre.length > 8) pre.shift();
      if (rms > thr) { VREC = true; VBUF = [...pre]; VSPEECH = 0; VSIL = 0; VPEAK = rms; VFORCE = false; VBARGED = false; if (!busy && (VMODE === "listen" || VMODE === "follow")) vState("hear", t("Ich höre …")); }
      else if (VMODE === "direct" && !busy) {  // angetippt, aber nichts gesagt → nach 8 s aufhören
        VNOSPEECH += d.length / VCTX.sampleRate;
        if (VNOSPEECH > 8) { VNOSPEECH = 0; vState("idle", t("Bereit"), t("Nichts gehört – tipp nochmal an, wenn du sprechen willst")); if (!WAKE) micOff(); }
      }
      return;
    }
    VBUF.push(d); const dt = d.length / VCTX.sampleRate;
    VPEAK = Math.max(VPEAK * 0.999, rms);
    // „Still“ = deutlich leiser als deine eigene Stimme eben (nicht nur unter einer festen Schwelle)
    const loud = rms > Math.max(thr, VPEAK * 0.2);
    if (loud) { VSPEECH += dt; VSIL = 0; } else { VSIL += dt; if (!busy) VNOISE = VNOISE * 0.97 + rms * 0.03; }
    // Du redest dazwischen → Flexano verstummt sofort
    if (VSPEAKING && !VBARGED && VSPEECH > 0.35) { VBARGED = true;
      if (check) { duck(true); $("voiceHint").textContent = t("Meinst du mich? Ich spreche leiser weiter …"); }
      else { stopSpeaking(); vState("hear", t("Ich höre …"), t("Du hast unterbrochen – sprich ruhig weiter")); } }
    if (RUN_ACTIVE && !VSPEAKING && VSPEECH > 0.35 && VMODE === "think") vState("hear", t("Ich höre …"), check ? t("Ich prüfe gleich, ob du mich meinst") : t("Ich baue es gleich ein"));
    const total = VBUF.length * dt;
    if (VFORCE || VSIL > 0.8 || total > 30) { VREC = false; VFORCE = false; VNOSPEECH = 0; const chunks = VBUF; VBUF = [];
      if (VMODE === "answer" && ANSWER_CB) { const cb = ANSWER_CB; ANSWER_CB = null; if (VSPEECH > 0.25) cb(chunks, VCTX.sampleRate); else ANSWER_CB = cb; return; }
      if (VSPEECH > 0.35) { if (check && (VSPEAKING || RUN_ACTIVE || VBARGED)) maybeMeant(chunks, VCTX.sampleRate); else if (RUN_ACTIVE) interject(chunks, VCTX.sampleRate); else utterance(chunks, VCTX.sampleRate, VBARGED || busy); }
      else if (VBARGED) duck(false);
      else if (WAKE && !busy) vState("listen", t("Höre zu …"), wakeHint()); }
  };
}
window.lookState = () => ({ ...LOOK });
window.voiceState = () => ({ running: RUN_ACTIVE, speaking: VSPEAKING, session: VSID, mode: VMODE, coup: VCOUP, coupNow: VCOUP_NOW, play: !!VPLAY });
function stopSpeaking() {
  try { VAUDIO?.pause(); } catch (e) {} try { speechSynthesis.cancel(); NATIVE_TTS?.stop(); } catch (e) {}
  VSPEAKING = false; if (SAY_DONE) { const f = SAY_DONE; SAY_DONE = null; f(); }
}
function duck(on) { try { if (VAUDIO) VAUDIO.volume = on ? 0.2 : 1; } catch (e) {} }
async function hearText(chunks, rate) {
  VBUSY = true; let text = "";
  VNOTYOU = false;
  try { const fd = new FormData(); fd.append("file", wavFrom(chunks, rate), "einwurf.wav"); const r = await api("POST", "/api/voice/hear?mode=direct", fd); VNOTYOU = !!r.not_you; text = (r.text || "").trim(); } catch (e) {}
  VBUSY = false; return text;
}
function backToWork() { if (RUN_ACTIVE) vState("think", t("Denke nach …"), ""); else if (VSPEAKING) vState("speak", t("Spreche …"), t("Du kannst mich jederzeit unterbrechen")); }
// „Erst prüfen“: Meinst du mich – oder redest du mit jemand anderem? Solange spricht/arbeitet Flexano weiter.
async function maybeMeant(chunks, rate) {
  const text = await hearText(chunks, rate);
  if (VNOTYOU) { duck(false); backToWork(); $("voiceHint").textContent = t("Andere Stimme – ignoriert"); return; }
  if (!text) { duck(false); return backToWork(); }
  const card = document.querySelector('#voiceLog .approval[id^="vap-"]');
  let r = { to_me: true, command: text };
  if ((VOPT?.settings || {}).barge_check === "pruefen" && !(card && (YES.test(text) || NO.test(text) || ALWAYS.test(text)))) {
    try { r = await api("POST", "/api/voice/addressed", { text, said: VSPEAKING ? VSAYING : "", question: VLASTQ, working: RUN_ACTIVE }); } catch (e) {}
  }
  duck(false);
  if (r.to_me === false) {
    if (r.how !== "echo") vLog("x", t("Nicht für mich: „{text}“", { text }) + (r.reason ? " – " + r.reason : ""));
    return backToWork();
  }
  const cmd = (r.command || text).trim();
  if (RUN_ACTIVE) return interjectText(cmd);
  stopSpeaking(); vLog("u", cmd);
  if (STOPWORDS.test(cmd)) return afterTurn();
  try { await ask(cmd); } catch (e) { if (e.name !== "AbortError") toast(t("Sprache:") + " " + e.message); }
  afterTurn();
}
async function interject(chunks, rate) {
  // Während Flexano arbeitet: Ergänzung sofort einbauen – oder bei „Stopp“ abbrechen
  const text = await hearText(chunks, rate);
  if (!text) { if (RUN_ACTIVE) vState("think", t("Denke nach …"), ""); return; }
  return interjectText(text);
}
async function interjectText(text) {
  // Wartet gerade eine Erlaubnis? Dann ist „ja/nein/immer“ die Antwort darauf
  const card = document.querySelector('#voiceLog .approval[id^="vap-"]');
  if (card && (YES.test(text) || NO.test(text) || ALWAYS.test(text))) {
    const id = card.id.slice(4); vLog("u", text);
    return vAnswer(id, !NO.test(text) || ALWAYS.test(text), ALWAYS.test(text), text);
  }
  vLog("u", text);
  if (STOPWORDS.test(text)) return voiceStopRun();
  const r = await api("POST", "/api/chat/steer", { session_id: VSID, message: text }).catch(() => ({ ok: false }));
  if (r.ok) vLog("a", "📝 " + t("Nehme ich mit auf."));
  else VPENDING.push(text);  // war gerade fertig → gleich danach als neue Frage
  if (RUN_ACTIVE) vState("think", t("Denke nach …"), "");
}
async function voiceStopRun() {
  VCANCEL = true; stopSpeaking();
  try { await api("POST", "/api/cancel", { session_id: VSID }); } catch (e) {}
  try { RUN_ABORT?.abort(); } catch (e) {}
  VPENDING = []; vLog("a", t("Okay, abgebrochen.")); await say(t("Okay, abgebrochen."));
}
function micOff() { try { VPROC?.disconnect(); VCTX?.close(); VSTREAM?.getTracks().forEach((t) => t.stop()); } catch (e) {} VSTREAM = null; VCTX = null; VPROC = null; VREC = false; }
function wakeHint() { return t("Sag „{name}, …“", { name: (VOPT?.wake_names || ["Flexano"])[0] }); }
async function utterance(chunks, rate, forceDirect = false) {
  const direct = forceDirect || VMODE === "direct" || VMODE === "follow" || (VMODE === "hear" && Date.now() < VFOLLOW);
  VBUSY = true; vState("think", t("Verstehe …"), "");
  let r = null;
  try { const fd = new FormData(); fd.append("file", wavFrom(chunks, rate), "sprache.wav"); r = await api("POST", "/api/voice/hear?mode=" + (direct ? "direct" : "wake"), fd); }
  catch (e) { toast(t("Sprache:") + " " + e.message); }
  VBUSY = false;
  if (CALLMODE && (r?.not_you || !r || !r.text?.trim())) return afterTurn();
  if (r?.not_you) { if (WAKE) vState("listen", t("Höre zu …"), t("Andere Stimme – ignoriert")); else vState("idle", t("Bereit"), t("Andere Stimme – ignoriert")); return; }
  if (!r || !r.wake || !r.text.trim()) return WAKE ? vState("listen", t("Höre zu …"), wakeHint()) : vState("idle", t("Bereit"), t("Antippen und sprechen"));
  if (STOPWORDS.test(r.command || r.text)) { stopSpeaking(); vLog("u", r.text); return afterTurn(); }
  if (CALLMODE && HANGUP.test(r.command || r.text)) { vLog("u", r.text); await say(t("Alles klar, tschüss!")); return hangUp(); }
  if (!r.command.trim()) { await say(t("Ja?")); VFOLLOW = Date.now() + 8000; return vState("follow", t("Ich höre …"), t("Sag deinen Wunsch")); }
  vLog("u", r.command);
  try { await ask(r.command); } catch (e) { if (e.name !== "AbortError") toast(t("Sprache:") + " " + e.message); }
  afterTurn();
}
function afterTurn() {
  if (RUN_ACTIVE || VSPEAKING) return;  // ein neuer Durchgang läuft schon (z. B. nach Unterbrechung)
  if (CALLMODE) { VFOLLOW = Date.now() + 36e5; return vState("follow", t("Ich höre zu …"), t("Sprich einfach – „Auflegen“ beendet den Anruf")); }
  const fu = (+(VOPT?.settings?.followup_seconds ?? 8)) * 1000;
  if (fu && (WAKE || VMODE !== "idle")) { VFOLLOW = Date.now() + fu; vState("follow", t("Noch etwas?"), t("Einfach weiterreden – ohne Weckwort")); setTimeout(() => { if (VMODE === "follow" && Date.now() >= VFOLLOW && !RUN_ACTIVE && !VSPEAKING) { if (WAKE) vState("listen", t("Höre zu …"), wakeHint()); else { micOff(); vState("idle", t("Bereit"), t("Antippen und sprechen")); } } }, fu + 200); }
  else if (WAKE) vState("listen", t("Höre zu …"), wakeHint()); else { micOff(); vState("idle", t("Bereit"), t("Antippen und sprechen")); }
}
async function ask(text) {
  vState("think", t("Denke nach …"), "");
  let final = "", pending = [], model = ""; VLASTQ = text;
  const callctx = CALLCTX; CALLCTX = "";  // Hinweis „du hast angerufen“ geht in die Anweisung, nicht in die Nachricht
  RUN_ACTIVE = true; VCANCEL = false; RUN_ABORT = new AbortController();
  try {
    const r = await fetch("/api/chat", { method: "POST", headers: { "Content-Type": "application/json" }, signal: RUN_ABORT.signal,
      body: JSON.stringify({ message: text, session_id: VSID, voice: true, context: callctx || undefined, strength: curStrength() === "ultra" ? "stark" : curStrength() }) });
    const rd = r.body.getReader(), dec = new TextDecoder(); let buf = "";
    while (true) { const { value, done } = await rd.read(); if (done) break; buf += dec.decode(value, { stream: true }); let i;
      while ((i = buf.indexOf("\n\n")) >= 0) { const line = buf.slice(0, i).split("\n").find((l) => l.startsWith("data: ")); buf = buf.slice(i + 2); if (!line) continue; const ev = JSON.parse(line.slice(6));
        if (ev.type === "session") VSID = ev.session; if (ev.type === "final" && !ev.depth) { final = ev.text; pending = ev.pending || []; model = ev.model || ""; }
        if (ev.type === "model" && !ev.depth && VMODE === "think" && get("chat.show_model") !== false) $("voiceHint").textContent = t("denkt mit") + " " + prettyModel(ev.model);
        if (ev.type === "status" && VMODE === "think") $("voiceHint").textContent = ev.text.slice(0, 80);
        if (ev.type === "steer" && ev.consumed) vLog("a", "✓ " + t("Eingebaut:") + " " + (ev.texts || []).join(" / ").slice(0, 100));
        if (ev.type === "approval") voiceApproval(ev); if (ev.type === "question") voiceQuestion(ev); } }
  } catch (e) { if (e.name !== "AbortError") throw e; } finally { RUN_ACTIVE = false; RUN_ABORT = null; }
  if (VCANCEL) return;
  const later = [...pending, ...VPENDING]; VPENDING = [];
  vLog("a", final, model);
  if (VOPT?.settings?.speak_answers !== false && !later.length) { vState("speak", t("Spreche …"), t("Du kannst mich jederzeit unterbrechen")); await say(final); }
  if (later.length && !VCANCEL) { vLog("u", later.join(" ")); return ask(later.join(" ")); }  // was du dazwischen gesagt hast, gleich weiter
}
function drawVoiceAccess() {
  const lv = get("access.level") || "nachfragen";
  $("vAccess").innerHTML = `<div class="seg" style="flex-wrap:wrap">${["nachfragen", "ohne_loeschen", "klug", "voll", "nur_lesen"].map((k) => `<button class="${k === lv ? "on" : ""}" onclick="setSetting('access.level','${k}').then(drawVoiceAccess)">${ic(LEVEL_ACC[k][1], "ic sm")} ${LEVEL_ACC[k][0]}</button>`).join("")}</div>
    <p class="small muted" style="margin:8px 0 0">${LEVEL_ACC[lv][2]}${lv === "nachfragen" || lv === "klug" ? " " + t("Beim Sprechen fragt Flexano per Stimme – antworte einfach mit „ja“, „nein“ oder „immer“.") : ""}</p>
    ${get("access.scope") === "ganzer_pc" && lv === "voll" ? `<p class="small" style="margin:6px 0 0">${ic("zap", "ic sm")} <b>${t("Volle Kontrolle ist an.")}</b></p>` : `<button class="btn sm" style="margin-top:8px" onclick="accPreset(true)">${ic("zap", "ic sm")} ${t("Volle Kontrolle einschalten")}</button>`}`;
}
// ---- Ja/Nein und Rückfragen per Stimme
let ANSWER_CB = null;
function hearOnce(ms = 12000) {
  return new Promise(async (res) => {
    try { await micOn(); } catch (e) { return res(""); }
    const prev = VMODE; let done = false;
    const finish = (tx) => { if (done) return; done = true; ANSWER_CB = null; vState(prev === "answer" ? "think" : prev, t("Denke nach …"), ""); res(tx); };
    vState("answer", t("Ich höre …"), t("Sag ja, nein oder immer"));
    ANSWER_CB = async (chunks, rate) => {
      try { const fd = new FormData(); fd.append("file", wavFrom(chunks, rate), "antwort.wav"); const r = await api("POST", "/api/voice/hear?mode=direct", fd); finish(r.text || ""); } catch (e) { finish(""); }
    };
    setTimeout(() => finish(""), ms);
  });
}
const YES = /\b(ja|jawohl|ok(ay)?|mach( das)?|erlaub|klar|gerne|sicher|los|passt|yes)\b/i, NO = /\b(nein|nö|nicht|stopp|abbrechen|lass( es)?|no)\b/i, ALWAYS = /\b(immer|jedes mal|dauerhaft)\b/i;
async function voiceApproval(ev) {
  const short = String(ev.reason || ev.tool).split("\n")[0].slice(0, 140);
  $("voiceLog").insertAdjacentHTML("beforeend", `<div class="approval" id="vap-${ev.id}" style="text-align:left"><b>${ic("lock-keyhole", "ic sm")} ${t("Darf ich das?")}</b><div class="small" style="margin:4px 0">${esc(short)}</div>
    <div class="row"><button class="btn pri sm" onclick="vAnswer('${ev.id}',true)">${t("Erlauben")}</button><button class="btn sm" onclick="vAnswer('${ev.id}',true,true)">${t("Immer erlauben")}</button><button class="btn sm bad" onclick="vAnswer('${ev.id}',false)">${t("Ablehnen")}</button></div></div>`);
  $("voiceLog").scrollTop = 1e9; document.querySelector("#qDock #ap-" + ev.id)?.remove();
  vState("speak", t("Frage …"), ""); await say(t("Darf ich das machen? {text}. Sag ja, nein oder immer.", { text: plain(short) }));
  if (!$("vap-" + ev.id)) return;  // schon per Knopf beantwortet
  const heard = await hearOnce(15000);
  if (!$("vap-" + ev.id)) return;
  if (ALWAYS.test(heard)) return vAnswer(ev.id, true, true, heard);
  if (NO.test(heard)) return vAnswer(ev.id, false, false, heard);
  if (YES.test(heard)) return vAnswer(ev.id, true, false, heard);
  await say(t("Ich habe dich nicht verstanden. Tipp einfach auf einen der Knöpfe."));
}
async function vAnswer(id, ok, always = false, heard = "") {
  try { await api("POST", "/api/approvals/" + id, { ok, always }); } catch (e) {}
  const el = $("vap-" + id); if (el) el.outerHTML = `<div class="small muted">${ic(ok ? "circle-check" : "circle-x", "ic sm")} ${ok ? (always ? t("Immer erlaubt") : t("Erlaubt")) : t("Abgelehnt")}${heard ? ` („${esc(heard)}“)` : ""}</div>`;
  document.querySelectorAll("#ap-" + id).forEach((e) => e.remove());
  vState("think", t("Denke nach …"), "");
}
async function voiceQuestion(ev) {
  if (ev.secret) { vLog("a", t("Ich brauche „{name}“ – bitte im Chat sicher eingeben.", { name: ev.secret.name })); await say(t("Dafür brauche ich ein Passwort oder einen Schlüssel. Bitte gib es im Chat sicher ein.")); return; }
  const opts = ev.options || [];
  vLog("a", ev.question + (opts.length ? " – " + opts.map((o, i) => `${i + 1}. ${o}`).join(", ") : ""));
  vState("speak", t("Frage …"), ""); await say(ev.question + (opts.length ? " " + t("Möglichkeiten:") + " " + opts.map((o, i) => `${i + 1}: ${o}`).join(", ") : ""));
  const heard = await hearOnce(20000);
  const nums = { eins: 1, zwei: 2, drei: 3, vier: 4, fünf: 5, erste: 1, zweite: 2, dritte: 3 };
  let ans = heard;
  for (const [w, n] of Object.entries(nums)) if (new RegExp("\\b" + w + "\\b", "i").test(heard)) { ans = String(n); break; }
  const hit = opts.findIndex((o) => heard.toLowerCase().includes(o.toLowerCase())); if (hit >= 0) ans = String(hit + 1);
  if (ans) { vLog("u", heard); await api("POST", "/api/questions/" + ev.id, { answer: ans }).catch(() => {}); document.querySelectorAll("#q-" + ev.id).forEach((e) => e.remove()); }
}
async function voiceTap() {
  if (!VOPT) await loadVoice();
  if (VSPEAKING) { stopSpeaking(); return; }
  if (RUN_ACTIVE) { return voiceStopRun(); }
  if (VREC && VSPEECH > 0.3) { VFORCE = true; return; }  // nochmal antippen = „ich bin fertig“
  try { await micOn(); } catch (e) { return toast(t("Kein Mikrofon:") + " " + e.message); }
  VNOSPEECH = 0;
  vState("direct", t("Ich höre …"), t("Sprich jetzt – tipp nochmal, wenn du fertig bist"));
}
/** Alles beenden: Sprechen, laufende Aufgabe, Zuhören und Mikrofon. */
async function voiceEnd() {
  stopSpeaking();
  if (RUN_ACTIVE) { try { await voiceStopRun(); } catch (e) {} }
  if (WAKE) { WAKE = false; $("wakeOn").checked = false; $("cntVoice").classList.add("hide"); try { localStorage.setItem("flexano-wake", "0"); } catch (e) {} }
  VREC = false; VBUF = []; VFORCE = false; micOff();
  vState("idle", t("Bereit"), t("Antippen und sprechen"));
}
async function wakeToggle(on) {
  WAKE = on; $("cntVoice").classList.toggle("hide", !on); try { localStorage.setItem("flexano-wake", on ? "1" : "0"); } catch (e) {}
  if (on) { if (!VOPT) await loadVoice(); try { await micOn(); vState("listen", t("Höre zu …"), wakeHint()); toast("👂 " + t("Ich höre auf „{name}“", { name: VOPT.wake_names[0] })); } catch (e) { WAKE = false; $("wakeOn").checked = false; toast(t("Kein Mikrofon:") + " " + e.message); } }
  else { micOff(); vState("idle", t("Bereit"), t("Antippen und sprechen")); }
}
