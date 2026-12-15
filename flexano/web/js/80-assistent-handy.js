// Flexano Dashboard – Teil: Persönlicher Assistent und Handy-App
// Alle Teile werden in Reihenfolge (app.js, dann js/*.js nach Namen) zu EINEM Skript zusammengesetzt –
// gemeinsame Namen (S, $, t, api …) kommen aus app.js.

// ================================================================ PERSÖNLICHER ASSISTENT
let AS = null, AS_ALL = false, AS_PLAN = null;
const AS_IMP = { hoch: t("Wichtig"), mittel: t("Normal"), niedrig: t("Unwichtig") };
const AS_SRC = { manuell: t("eingefügt"), chat: t("Chat"), telegram: "Telegram", email: t("E-Mail") };
const AS_ST = { neu: t("Neu"), offen: t("Offen"), erledigt: t("Erledigt"), beantwortet: t("Beantwortet"), ignoriert: t("Ignoriert") };
async function loadAssistent() {
  AS = await api("GET", "/api/assistent" + (AS_ALL ? "?alle=true" : ""));
  const c = AS.conf;
  $("asOn").checked = c.enabled; $("asTg").checked = c.telegram_forward; $("asMail").checked = c.mail_inbox; $("asMailEvery").value = c.mail_interval;
  $("asAutoCal").checked = c.auto_calendar; $("asLearn").checked = c.learn_style; $("asBr").checked = c.briefing.enabled;
  $("asBrTime").value = c.briefing.time; $("asBrTarget").value = c.briefing.target || "dashboard"; $("asSig").value = c.signature || "";
  if (!$("asDate").value) $("asDate").value = fxIso(new Date());
  if (document.activeElement !== $("asStyle")) $("asStyle").value = AS.style || "";
  const open = AS.items.filter((i) => i.status === "neu" || i.status === "offen").length;
  $("asState").innerHTML = c.enabled
    ? `<span class="asdot on"></span>${t("Eingeschaltet")} · ${open === 1 ? t("1 offene Nachricht") : t("{n} offene Nachrichten", { n: open })}${c.briefing.enabled ? " · " + t("Briefing um {z}", { z: esc(c.briefing.time) }) : ""}`
    : `<span class="asdot"></span>${t("Aus – schalte ihn ein, dann plant und sortiert Flexano für dich.")}`;
  const tips = [];
  if (!AS.telegram) tips.push(`<a href="#" onclick="show('channels');return false">${t("Telegram verbinden")}</a> – ${t("dann leitest du Nachrichten einfach an den Bot weiter")}`);
  if (!AS.mail_ready) tips.push(`<a href="#" onclick="show('channels');return false">${t("E-Mail einrichten")}</a> – ${t("dann liest er dein Postfach mit (nur lesen)")}`);
  $("asTips").innerHTML = tips.map((x) => `<div>💡 ${x}</div>`).join("");
  $("asMailNow").classList.toggle("hide", !(c.enabled && c.mail_inbox && AS.mail_ready));
  $("asMailMsg").textContent = AS.mail_msg || "";
  $("asStyleMsg").textContent = !AS.learning ? t("Stil-Lernen ist aus (oder das Gedächtnis steht auf „Nichts merken“).")
    : AS.examples ? t("Gelernt aus {n} deiner Antworten.", { n: AS.examples }) : t("Noch nichts gelernt – das passiert automatisch, wenn du Antworten abschickst.");
  $("asAllBtn").textContent = AS_ALL ? t("Nur offene") : t("Alle zeigen");
  renderAsList();
}
function asItemHtml(i) {
  const a = i.analyse || {}, imp = a.wichtig || "mittel", done = !["neu", "offen"].includes(i.status);
  const when = new Date(i.ts * 1000).toLocaleString(fxLang(), { weekday: "short", day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" });
  let h = `<div class="card asItem imp-${imp}${done ? " done" : ""}" id="as-${i.id}">
    <div class="row between" style="align-items:flex-start;gap:10px"><div style="min-width:0"><b>${esc(i.sender || t("Unbekannt"))}</b>
      <div class="small muted">${i.subject ? esc(i.subject) + " · " : ""}${esc(when)} · ${esc(AS_SRC[i.source] || i.source)}</div></div>
      <div class="row" style="gap:6px;flex:none"><span class="astag ${imp}">${esc(AS_IMP[imp] || imp)}</span><span class="astag st">${esc(AS_ST[i.status] || i.status)}</span></div></div>`;
  if (!i.analyse) h += `<p class="small muted">${t("Noch nicht ausgewertet.")} <button class="btn sm" onclick="asRedo('${i.id}', this)">${t("Jetzt auswerten")}</button></p>`;
  if (a.kurz) h += `<p class="askurz">${esc(a.kurz)}</p>`;
  h += `<details class="asorig"><summary>${t("Original-Nachricht")}</summary><div class="aspre">${esc(i.text)}</div></details>`;
  if (a.konflikt) h += `<div class="aswarn">⚠️ ${esc(a.konflikt)}</div>`;
  (a.termine || []).forEach((tm, k) => {
    h += `<div class="asline">📅 <span><b>${esc(tm.titel)}</b> · ${esc(tm.start)}${tm.ort ? " · " + esc(tm.ort) : ""}</span>${tm.eingetragen ? `<span class="small ok">✓ ${t("im Kalender")}</span>` : `<button class="btn sm" onclick="asEvent('${i.id}',${k},this)">${t("In Kalender")}</button>`}</div>`;
  });
  (a.aufgaben || []).forEach((tk, k) => {
    h += `<div class="asline">✅ <span>${esc(tk.text)}${tk.faellig ? ` <span class="small muted">· ${esc(tk.faellig)}</span>` : ""}</span>${tk.eingetragen ? `<span class="small ok">✓ ${t("in Aufgaben")}</span>` : `<button class="btn sm" onclick="asTask('${i.id}',${k},this)">${t("Als Aufgabe")}</button>`}</div>`;
  });
  if (i.status === "beantwortet" && i.reply) h += `<div class="asdraft sent"><div class="small muted">✔ ${t("So hast du geantwortet")}</div><div class="aspre">${esc(i.reply)}</div></div>`;
  else if ((a.entwuerfe || []).length) {
    h += `<div class="asdrafts">` + a.entwuerfe.map((e, k) => `<div class="asdraft"><div class="small muted">✍️ ${esc(e.art)}</div>
      <textarea id="asD-${i.id}-${k}" rows="${Math.min(9, Math.max(3, e.text.split("\n").length + 1))}">${esc(e.text)}</textarea>
      <div class="row" style="gap:6px;flex-wrap:wrap;margin-top:6px"><button class="btn sm pri" onclick="asCopy('${i.id}',${k})">📋 ${t("Kopieren")}</button>
      ${i.can_send ? `<button class="btn sm" onclick="asSend('${i.id}',${k},this)">✉️ ${t("Senden")}</button>` : ""}
      <button class="btn sm" onclick="asAnswered('${i.id}',${k})">✔ ${t("So geantwortet")}</button></div></div>`).join("") + `</div>`;
  } else if (a.kurz && !done) h += `<p class="small muted">${t("Keine Antwort nötig.")}</p>`;
  h += `<div class="row asact"><input id="asH-${i.id}" placeholder="${esc(t("Anders antworten? z. B. kürzer, absagen, Termin vorschlagen …"))}" style="flex:1;min-width:180px">
    <button class="btn sm" onclick="asRedo('${i.id}', this)">🪄 ${t("Neu vorschlagen")}</button>
    ${done ? `<button class="btn sm" onclick="asStatus('${i.id}','offen')">${t("Wieder öffnen")}</button>` : `<button class="btn sm" onclick="asStatus('${i.id}','erledigt')">${t("Erledigt")}</button>`}
    <button class="btn sm bad" onclick="asDelete('${i.id}')">${t("Löschen")}</button></div></div>`;
  return h;
}
function renderAsList() {
  const items = AS?.items || [];
  $("asList").innerHTML = items.length ? items.map(asItemHtml).join("")
    : `<div class="card muted small">${t("Noch keine Nachrichten. Füg oben eine ein, schick sie im Chat („Was soll ich Lisa antworten? …“) oder leite sie an deinen Telegram-Bot weiter.")}</div>`;
  iconize($("asList"));
}
function asReplace(it) { const el = $("as-" + it.id); if (el) { el.outerHTML = asItemHtml(it); iconize($("as-" + it.id)); } const k = AS.items.findIndex((x) => x.id === it.id); if (k >= 0) AS.items[k] = it; }
async function asBusy(btn, label, fn) {
  const old = btn ? btn.innerHTML : ""; if (btn) { btn.disabled = true; btn.classList.add("busy"); btn.innerHTML = `<span class="spin"></span> ${label}`; }
  try { return await fn(); } catch (e) { toast("⚠️ " + (e.message || e)); } finally { if (btn && btn.isConnected) { btn.disabled = false; btn.classList.remove("busy"); btn.innerHTML = old; } }
}
async function asSave() {
  await api("POST", "/api/assistent/einstellungen", { enabled: $("asOn").checked, telegram_forward: $("asTg").checked, mail_inbox: $("asMail").checked,
    mail_interval: +$("asMailEvery").value || 5, auto_calendar: $("asAutoCal").checked, learn_style: $("asLearn").checked, signature: $("asSig").value,
    briefing: { enabled: $("asBr").checked, time: $("asBrTime").value || "07:30", target: $("asBrTarget").value } });
  toast(t("Gespeichert")); loadAssistent();
}
async function asAdd(btn) {
  const text = $("asText").value.trim(); if (!text) return toast(t("Bitte zuerst eine Nachricht einfügen."));
  const it = await asBusy(btn, t("Lese und überlege …"), () => api("POST", "/api/assistent/nachricht", { text, sender: $("asFrom").value, hint: $("asHint").value }));
  if (!it) return;
  $("asText").value = $("asFrom").value = $("asHint").value = "";
  await loadAssistent(); $("as-" + it.id)?.scrollIntoView({ behavior: "smooth", block: "start" });
}
async function asRedo(id, btn) {
  const hint = $("asH-" + id)?.value || "";
  const it = await asBusy(btn, t("Überlege …"), () => api("POST", `/api/assistent/${id}/auswerten`, { hint })); if (it) asReplace(it);
}
async function asEvent(id, k, btn) { const r = await asBusy(btn, "…", () => api("POST", `/api/assistent/${id}/termin/${k}`)); if (r) { asReplace(r.item); toast("📅 " + t("Im Kalender eingetragen")); } }
async function asTask(id, k, btn) { const r = await asBusy(btn, "…", () => api("POST", `/api/assistent/${id}/aufgabe/${k}`)); if (r) { asReplace(r.item); toast("✅ " + t("Als Aufgabe angelegt")); } }
async function asStatus(id, status, text = "") { asReplace(await api("POST", `/api/assistent/${id}/status`, { status, text })); }
async function asDelete(id) { if (!(await fxConfirm(t("Diese Nachricht aus dem Assistenten löschen?"), { danger: true, ok: t("Ja") }))) return; await api("DELETE", "/api/assistent/" + id); $("as-" + id)?.remove(); }
async function asCopy(id, k) {
  const text = $(`asD-${id}-${k}`).value;
  try { await navigator.clipboard.writeText(text); toast("📋 " + t("Kopiert – füg sie in deiner App ein.")); } catch { await fxPrompt(t("Zum Kopieren markieren:"), text, { cancel: null }); }
  if (await fxConfirm(t("Hast du sie so (oder ähnlich) abgeschickt? Dann merkt sich Flexano, wie du schreibst."), { ok: t("Ja, abgeschickt"), cancel: t("Noch nicht") })) asStatus(id, "beantwortet", text);
}
async function asAnswered(id, k) { await asStatus(id, "beantwortet", $(`asD-${id}-${k}`).value); toast("✔ " + t("Gemerkt")); }
async function asSend(id, k, btn) {
  const text = $(`asD-${id}-${k}`).value.trim();
  if (!(await fxConfirm(t("Diese Antwort jetzt in deinem Namen senden?") + "\n\n" + text.slice(0, 600), { ok: t("Senden"), title: "✉️ " + t("Antwort senden") }))) return;
  const r = await asBusy(btn, t("Sende …"), () => api("POST", `/api/assistent/${id}/senden`, { text })); if (r) { asReplace(r.item); toast("✉️ " + r.msg); }
}
async function asPlan(btn) {
  const p = await asBusy(btn, t("Plane deinen Tag …"), () => api("POST", "/api/assistent/tag", { date: $("asDate").value, hint: $("asWish").value })); if (!p) return;
  AS_PLAN = p;
  $("asDay").innerHTML = `${p.ueberblick ? `<p>${esc(p.ueberblick)}</p>` : ""}
    <div class="asblocks">${p.bloecke.map((b) => `<div class="asblock ${esc(b.art)}"><span class="asbt">${esc(b.start)}–${esc(b.ende)}</span><span>${esc(b.titel)}</span></div>`).join("") || `<div class="small muted">${t("Nichts zu planen.")}</div>`}</div>
    ${p.tipps.length ? `<ul class="small">${p.tipps.map((x) => `<li>${esc(x)}</li>`).join("")}</ul>` : ""}
    ${p.bloecke.length ? `<button class="btn sm pri" onclick="asPlanApply(this)">📅 ${t("Blöcke in den Kalender eintragen")}</button>` : ""}`;
}
async function asPlanApply(btn) {
  if (!AS_PLAN) return;
  const r = await asBusy(btn, "…", () => api("POST", "/api/assistent/tag/eintragen", { date: AS_PLAN.datum, blocks: AS_PLAN.bloecke }));
  if (r) toast("📅 " + t("{n} Blöcke eingetragen", { n: r.n }));
}
async function asBriefing(send, btn) {
  const r = await asBusy(btn, "…", () => api("POST", "/api/assistent/briefing", { date: $("asDate").value, senden: !!send })); if (!r) return;
  $("asDay").innerHTML = `<div class="aspre">${esc(r.text)}</div>${send ? `<div class="small ok">✓ ${t("Verschickt")}</div>` : ""}`;
}
async function asStyleSave() { await api("POST", "/api/assistent/stil", { style: $("asStyle").value }); toast(t("Gespeichert")); }
async function asStyleNew(btn) { const r = await asBusy(btn, t("Lerne …"), () => api("POST", "/api/assistent/stil", { neu: true })); if (r) { $("asStyle").value = r.style || ""; toast(r.style ? t("Stil aktualisiert") : t("Noch keine Beispiele – schick erst ein paar Antworten ab.")); } }
async function asStyleForget() {
  if (!(await fxConfirm(t("Gelernten Schreibstil und alle Beispiele vergessen?"), { danger: true, ok: t("Ja") }))) return;
  await api("DELETE", "/api/assistent/stil"); loadAssistent();
}
async function asMailNow(btn) { const r = await asBusy(btn, t("Lese Postfach …"), () => api("POST", "/api/assistent/postfach")); if (r) { toast(r.error ? "⚠️ " + r.error : t("{n} neue Nachricht(en)", { n: r.neu || 0 })); loadAssistent(); } }
function asToggleAll() { AS_ALL = !AS_ALL; loadAssistent(); }

// ================================================================ HANDY-APP (Android): koppeln, Geräte
let HANDY_PAIR = null, HANDY_TIMER = null;
async function loadHandy() {
  const r = await api("GET", "/api/handy/geraete");
  $("handyInApp").classList.toggle("hide", !/FlexanoApp\//.test(navigator.userAgent));
  $("handyDlUrl").textContent = r.download_url; $("handyDlQr").innerHTML = r.download_qr;
  const lan = r.lan_on, tun = r.tunnel_on;
  $("handyNet").innerHTML = `<div class="asstate"><span class="asdot${lan ? " on" : ""}"></span>${t("Im Heimnetz")} ${lan ? `<span class="muted mono">${esc(r.lan)}</span>` : `<button class="btn sm" onclick="remoteLan(true)">${t("Einschalten")}</button>`}</div>
    <div class="asstate" style="margin-top:8px"><span class="asdot${tun ? " on" : ""}"></span>${t("Unterwegs (Tunnel)")} ${tun ? `<span class="muted mono">${esc(r.tunnel)}</span>` : `<button class="btn sm" onclick="show('remote')">${t("Fernzugriff öffnen")}</button>`}</div>
    ${!lan && !tun ? `<p class="small" style="color:var(--warn)">${t("Schalte zuerst „Im Heimnetz“ ein (oder den Tunnel) – sonst findet das Handy deinen PC nicht.")}</p>` : ""}`;
  $("handyPairBtn").disabled = !lan && !tun;
  $("handyList").innerHTML = r.items.length ? r.items.map((d) => `<div class="card handydev"><div><b>📱 ${esc(d.name)}</b>
      <div class="small muted">${t("Gekoppelt")} ${new Date(d.created * 1000).toLocaleDateString(fxLang())} · ${t("zuletzt da")} ${new Date(d.last * 1000).toLocaleString(fxLang(), { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" })}</div></div>
      <button class="btn sm bad" onclick="handyRemove('${esc(d.id)}', '${esc(d.name).replace(/'/g, "")}')">${t("Abmelden")}</button></div>`).join("")
    : `<div class="card small muted">${t("Noch kein Handy gekoppelt.")}</div>`;
  iconize($("p-handy"));
  handyUpdates(); handyWidgets();
}
async function handyUpdates() {
  const u = await api("GET", "/api/handy/app-dateien").catch(() => null);
  if (!u) return;
  const b = u.best || {};
  $("handyUpd").innerHTML = (b.version ? `<div class="asstate"><span class="asdot on"></span>${t("Neueste App für Handys: {v}", { v: esc(b.version) })} <span class="muted">· ${b.source === "pc" ? t("liegt auf diesem PC") : t("von GitHub")}</span></div>`
    : `<div class="asstate"><span class="asdot"></span>${t("Noch keine App-Datei gefunden.")}</div>`)
    + (u.github_error ? `<p class="small" style="color:var(--warn);margin:8px 0 0">${t("GitHub ist gerade nicht erreichbar – Updates kommen dann nur über die hier abgelegte Datei.")}</p>` : "")
    + (u.local.length ? `<p class="small muted" style="margin:8px 0 0">${t("Hier abgelegt:")} ${u.local.map((i) => esc(i.name)).join(", ")}</p>` : "");
}
async function handyUpload(inp) {
  const f = inp.files[0]; inp.value = ""; if (!f) return;
  const fd = new FormData(); fd.append("file", f);
  try { const r = await api("POST", "/api/handy/app-datei", fd); toast("📦 " + t("App {v} liegt bereit – die Handys finden sie im Update-Menü.", { v: r.version })); } catch (e) {}
  handyUpdates();
}
async function handyPair(btn) {
  HANDY_PAIR = await api("POST", "/api/handy/koppeln");
  $("handyQr").innerHTML = HANDY_PAIR.qr; $("handyPair").classList.remove("hide");
  btn.textContent = "🔄 " + t("Neuer Code");
  clearInterval(HANDY_TIMER);
  const tick = () => {
    if (!HANDY_PAIR) return clearInterval(HANDY_TIMER);
    const s = Math.max(0, Math.round(HANDY_PAIR.expires - Date.now() / 1000));
    $("handyLeft").textContent = s ? t("Gültig noch {m}:{s} Minuten – nur einmal benutzbar.", { m: Math.floor(s / 60), s: String(s % 60).padStart(2, "0") }) : t("Abgelaufen – tippe auf „Neuer Code“.");
    if (!s) { clearInterval(HANDY_TIMER); $("handyQr").style.opacity = .25; } else $("handyQr").style.opacity = 1;
  };
  tick(); HANDY_TIMER = setInterval(tick, 1000);
}
async function handyCopy() {
  if (!HANDY_PAIR) return;
  try { await navigator.clipboard.writeText(HANDY_PAIR.payload); toast("📋 " + t("Link kopiert – schick ihn dir aufs Handy und füg ihn in der App ein.")); }
  catch { await fxPrompt(t("Zum Kopieren markieren:"), HANDY_PAIR.payload, { cancel: null }); }
}
async function handyRemove(id, name) {
  if (!(await fxConfirm(t("„{name}“ abmelden? Die App muss danach neu gekoppelt werden.", { name }), { danger: true, ok: t("Ja") }))) return;
  await api("DELETE", "/api/handy/geraete/" + id); loadHandy();
}

// Updates-Seite: auch die Handy-App von hier aus aktualisieren
const APP_VER = (navigator.userAgent.match(/FlexanoApp\/(\d+(?:\.\d+){1,3})/) || [])[1] || "";
function verNewer(a, b) { const x = String(a).split(".").map(Number), y = String(b).split(".").map(Number); for (let i = 0; i < 4; i++) { if ((x[i] || 0) !== (y[i] || 0)) return (x[i] || 0) > (y[i] || 0); } return false; }
async function updHandy() {
  // warten, bis die Flexano-Update-Karte fertig ist (sie wird neu gezeichnet)
  for (let i = 0; i < 80 && (!$("updBody") || $("updBody").querySelector(".spin")); i++) await new Promise((r) => setTimeout(r, 100));
  let box = $("updHandy");
  if (!box) { box = document.createElement("div"); box.id = "updHandy"; $("p-update")?.appendChild(box); }
  box.style.margin = "12px 0";
  const u = await api("GET", "/api/handy/app-dateien").catch(() => null);
  if (!u) { box.innerHTML = ""; return; }
  const v = u.best?.version || "";
  const devs = u.devices || [];
  const rows = devs.map((d) => `<div class="row between" style="padding:6px 0;border-bottom:1px solid var(--line)"><span>${ic("smartphone", "ic sm")} ${esc(d.name)}</span>
    <span class="small ${d.app && v && verNewer(v, d.app) ? "" : "muted"}">${d.app ? esc(d.app) : "?"}${d.app && v ? (verNewer(v, d.app) ? " → " + esc(v) + " " + t("bereit") : " ✓ " + t("aktuell")) : ""}</span></div>`).join("");
  let btn = "";
  if (APP_VER) btn = v && verNewer(v, APP_VER) ? `<a class="btn pri" href="flexano-app://update">⬆ ${t("Diese App auf {v} aktualisieren", { v: esc(v) })}</a>`
    : `<span class="small muted">✓ ${t("Diese App ist aktuell ({v})", { v: esc(APP_VER) })}</span>`;
  else if (v && devs.length) btn = `<button class="btn pri" onclick="updHandyPush(this)">🔔 ${t("Update an die Handys schicken")}</button>`;
  box.innerHTML = `<div class="card"><div class="row between" style="flex-wrap:wrap;gap:10px"><div><div class="small muted">${t("Handy-App")}</div>
      <b style="font-size:18px">${v ? t("Neueste Version {v}", { v: esc(v) }) : t("Noch keine App-Datei gefunden.")}</b>
      ${v ? `<div class="small muted">${u.best.source === "pc" ? t("liegt auf diesem PC") : t("von GitHub")}</div>` : ""}</div>
      <div class="row" style="gap:8px;flex-wrap:wrap">${btn}<input type="file" id="updApk" accept=".apk" class="hide" onchange="handyUpload(this).then(updHandy)"><button class="btn" onclick="$('updApk').click()">📦 ${t("App-Datei ablegen")}</button></div></div>
    ${rows ? `<div style="margin-top:10px">${rows}</div>` : `<p class="small muted">${t("Noch kein Handy gekoppelt.")} <a href="#handy">${t("Handy koppeln")}</a></p>`}
    ${u.github_error && !v ? `<p class="small" style="color:var(--warn)">${t("GitHub ist gerade nicht erreichbar – Updates kommen dann nur über die hier abgelegte Datei.")}</p>` : ""}</div>`;
  iconize(box);
  const first = $("updBody")?.firstElementChild;
  if (first && first.classList.contains("card") && first.nextElementSibling !== box) first.after(box);  // gleich unter „Flexano x.y“
}
async function updHandyPush() {
  const r = await api("POST", "/api/handy/update-anstossen").catch(() => null);
  if (r) toast("🔔 " + t("Update {v} an {n} Handy(s) geschickt – ein Tipp auf die Benachrichtigung installiert es.", { v: r.version, n: r.devices }));
}

// Am Handy: kurze Platzhalter im Chat (lange brechen um → man müsste im Feld scrollen)
const INPUT_MQ = matchMedia("(max-width: 700px)");
let INPUT_HINT = null;
function inputHint(long, short) {
  INPUT_HINT = [long, short];
  const inp = document.getElementById("input"); if (inp) inp.placeholder = INPUT_MQ.matches ? short : long;
}
inputHint(t("Schreib Flexano eine Nachricht … (/ für Befehle)"), t("Nachricht an Flexano …"));
INPUT_MQ.addEventListener?.("change", () => INPUT_HINT && inputHint(...INPUT_HINT));

// Handy-Widgets: Liste am PC + „bauen lassen“ (über den Chat)
async function handyWidgets() {
  const r = await api("GET", "/api/handy/widgets").catch(() => null); if (!r) return;
  $("handyWidgets").innerHTML = r.items.map((w) => `<div class="row between" style="padding:7px 0;border-bottom:1px solid var(--line)">
    <span>${esc(w.icon)} <b>${esc(w.title)}</b> <span class="small muted">${w.custom ? t("eigenes · aus „{tool}“ · alle {n} Min.", { tool: esc(w.tool), n: w.interval }) : t("fertig")}</span></span>
    ${w.custom ? `<button class="btn sm bad" onclick="widgetRemove('${esc(w.key)}')">${t("Entfernen")}</button>` : ""}</div>`).join("");
}
async function widgetRemove(key) {
  if (!(await fxConfirm(t("Dieses Widget entfernen? Auf dem Handy zeigt es dann einen Hinweis."), { danger: true, ok: t("Ja") }))) return;
  await api("DELETE", "/api/handy/widgets/" + key); handyWidgets();
}
function widgetBuild() {
  const w = $("widgetWish").value.trim(); if (!w) return $("widgetWish").focus();
  show("chat"); $("input").value = t("Bau mir ein Widget für den Handy-Startbildschirm: {w}", { w }); $("widgetWish").value = ""; send();
}
// Aus dem Widget „Sprechen“: gleich zuhören
if (new URLSearchParams(location.search).get("sprechen") === "1") setTimeout(() => { show("voice"); setTimeout(() => voiceTap(), 600); }, 1200);

// Fernzugriff → Sicherheit
function drawRemoteSec(r) {
  const el = $("remoteSec"); if (!el) return;
  const ok = (good, text, extra = "") => `<div class="row" style="align-items:flex-start;gap:10px;margin:8px 0"><span class="asdot${good ? " on" : ""}" style="margin-top:6px;flex:none${good ? "" : ";background:var(--warn)"}"></span><div style="flex:1;min-width:0">${text}${extra}</div></div>`;
  el.innerHTML = `<div class="card"><div class="panelhead"><b><span class="hic">${ic("shield")}</span>${t("Sicherheit")}</b></div>
    ${ok(!r.password_weak, r.password_weak ? `<b>${t("Passwort ist schwach")}</b><div class="small muted">${t("Erzeuge ein starkes (≈ 99 Bit, praktisch nicht zu erraten). Achtung: Danach müssen sich alle Geräte neu anmelden bzw. das Handy neu koppeln.")}</div>`
      : `<b>${t("Starkes Passwort")}</b>`, r.password_weak ? `<button class="btn sm pri" style="margin-top:6px" onclick="remoteStrongPw()">${ic("key-round", "ic sm")} ${t("Starkes Passwort erzeugen")}</button>` : "")}
    ${ok(!r.tunnel_password, `<label class="row between" style="gap:10px"><span><b>${t("Über den Tunnel nur die gekoppelte App")}</b><br><span class="small muted">${t("Aus dem Internet kommt nur dein gekoppeltes Handy rein – die Anmeldeseite mit Passwort ist dort gesperrt. Empfohlen.")}</span></span>
      <span class="switch"><input type="checkbox" ${r.tunnel_password ? "" : "checked"} onchange="remoteTunnelPw(!this.checked)"><i></i></span></label>`)}
    ${ok(true, `<b>${t("Schutz vor Durchprobieren")}</b><div class="small muted">${t("Nach 10 Fehlversuchen je Absender und 30 insgesamt pro Stunde ist Anmelden und Koppeln von außen gesperrt. Neue Anmeldungen, neue Handys und Sperren meldet Flexano dir sofort.")}</div>`)}
    ${ok(!!r.vpn_ip, r.vpn_ip ? `<b>${t("Privates Netz erkannt ({ip})", { ip: esc(r.vpn_ip) })}</b><div class="small muted">${t("Die App verbindet sich darüber direkt und Ende-zu-Ende verschlüsselt mit deinem PC – niemand dazwischen, auch nicht Cloudflare. Damit kannst du den Tunnel ganz ausschalten: am sichersten.")}</div>`
      : `<b>${t("Am sichersten: privates Netz statt Tunnel")}</b><div class="small muted">${t("Beim Tunnel ist Flexano im Internet erreichbar, und Cloudflare leitet die Daten weiter. Mit Tailscale (kostenlos) verbinden sich PC und Handy direkt und verschlüsselt – Flexano ist dann von außen gar nicht sichtbar. Auf PC und Handy installieren, mit demselben Konto anmelden, „Im Heimnetz“ anlassen: Flexano erkennt es automatisch, danach Handy neu koppeln und den Tunnel ausschalten.")}</div>`,
      r.vpn_ip ? "" : `<a class="btn sm" style="margin-top:6px" href="https://tailscale.com/download" target="_blank" rel="noopener">${ic("download", "ic sm")} ${t("Tailscale holen")}</a>`)}
  </div>`;
}
async function remoteStrongPw() {
  if (!(await fxConfirm(t("Neues starkes Passwort erzeugen? Alle Browser werden abgemeldet und gekoppelte Handys müssen neu gekoppelt werden."), { ok: t("Ja") }))) return;
  await api("POST", "/api/remote/password", { new: true }); toast(t("Neues starkes Passwort gesetzt")); loadRemote();
}
async function remoteTunnelPw(allow) {
  if (allow && !(await fxConfirm(t("Passwort-Anmeldung über den Tunnel erlauben? Dann kann jeder im Internet, der die Adresse kennt, Passwörter durchprobieren (gebremst und gemeldet)."), { danger: true, ok: t("Ja, erlauben") }))) { loadRemote(); return; }
  await setSetting("remote.tunnel_password", allow); loadRemote();
}
