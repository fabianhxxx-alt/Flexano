// Flexano Dashboard – Grundlagen (Sprache, Navigation, Design, Start, Übersicht). Weitere Teile: js/*.js
let S = null, SID = null, SESSIONS = [], RUNNING = false, INCOG = false, SPEAK = false;
let ATTACH = [];      // angehängte Bilder/Dateien im Chat
let CHATLOG = [];     // für Export
const $ = (id) => document.getElementById(id);

// ---------------------------------------------------------------- Sprache
// Deutscher Text = Schlüssel. Fehlt eine Übersetzung, bleibt der deutsche Text. t("vor {n} Min.", { n: 5 })
const LANG = window.LANG || "de", I18N = window.I18N || {};
const LOC = { de: "de-DE", en: "en-GB", fr: "fr-FR", es: "es-ES", it: "it-IT", pt: "pt-PT", tr: "tr-TR", pl: "pl-PL", ru: "ru-RU", zh: "zh-CN", ja: "ja-JP" }[LANG] || LANG;
function t(s, kw) { let r = I18N[s] || s; if (kw) r = r.replace(/\{(\w+)\}/g, (m, k) => (k in kw ? kw[k] : m)); return r; }
// Nur die festen Oberflächenteile aus index.html übersetzen (einmal beim Start, bevor Inhalte geladen werden).
// Chat, Notizen, Dateien & Co. werden ausgelassen – dort stehen Inhalte des Nutzers.
const I18N_SKIP = "script,style,textarea,pre,code,[data-no-i18n],#msgs,#chatlog,[contenteditable]";
function translateStatic(root = document.body) {
  if (LANG === "de" || !root) return;
  const tw = document.createTreeWalker(root, NodeFilter.SHOW_TEXT, { acceptNode: (n) => (n.parentElement?.closest(I18N_SKIP) ? NodeFilter.FILTER_REJECT : NodeFilter.FILTER_ACCEPT) });
  for (let n = tw.nextNode(); n; n = tw.nextNode()) {
    const raw = n.nodeValue, k = raw.trim();
    if (k && I18N[k]) n.nodeValue = raw.replace(k, I18N[k]);
  }
  root.querySelectorAll("[title],[placeholder],[aria-label],[data-tip],[data-l]").forEach((el) => {
    if (el.closest(I18N_SKIP)) return;
    for (const a of ["title", "placeholder", "aria-label", "data-tip", "data-l"]) { const v = el.getAttribute(a); if (v && I18N[v.trim()]) el.setAttribute(a, I18N[v.trim()]); }
  });
}
translateStatic();
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const fmtTime = (t) => (t ? new Date(t * 1000).toLocaleString(LOC, { dateStyle: "short", timeStyle: "short" }) : "–");
const ago = (ts) => { const s = Date.now() / 1000 - ts; return s < 60 ? t("gerade eben") : s < 3600 ? t("vor {n} Min.", { n: Math.round(s / 60) }) : s < 86400 ? t("vor {n} Std.", { n: Math.round(s / 3600) }) : t("vor {n} Tagen", { n: Math.round(s / 86400) }); };

async function api(method, path, body, raw = false) {
  const opt = { method, headers: { "X-Flexano-Lang": LANG } };
  if (body instanceof FormData) opt.body = body;
  else if (body) { opt.body = JSON.stringify(body); opt.headers["Content-Type"] = "application/json"; }
  const r = await fetch(path, opt);
  if (r.status === 401) { $("login").style.display = "grid"; throw new Error("login"); }
  const data = await r.json().catch(() => ({}));
  if (!r.ok) { toast("⚠️ " + (data.detail || data.error || r.status)); throw new Error(data.detail || r.status); }
  return data;
}
async function doLogin() { try { await api("POST", "/api/login", { password: $("pw").value }); $("login").style.display = "none"; boot(); } catch (e) {} }
function toast(text, ms = 4500) {
  const box = $("toast"), d = document.createElement("div");
  d.textContent = text; d.title = text; d.onclick = () => d.remove();
  box.appendChild(d); while (box.children.length > 3) box.firstElementChild.remove();
  setTimeout(() => d.remove(), Math.min(ms, 8000));
}
function get(path) { return path.split(".").reduce((o, k) => (o || {})[k], S.settings); }
async function setSetting(path, value) {
  const obj = {}; let cur = obj; const parts = path.split(".");
  parts.slice(0, -1).forEach((p) => (cur = cur[p] = {})); cur[parts.at(-1)] = value;
  await api("POST", "/api/settings", { data: obj });
  let o = S.settings; parts.slice(0, -1).forEach((k) => (o = o[k] = o[k] || {})); o[parts.at(-1)] = value;
}
async function setSecret(name, value) { await api("POST", "/api/secret", { name, value }); toast(value ? t("Gespeichert") : t("Gelöscht")); }

// ---------------------------------------------------------------- Markdown
function md(src) {
  const blocks = [];
  let s = String(src || "").replace(/```(\w*)\n?([\s\S]*?)```/g, (_, l, c) => { blocks.push(`<pre><code>${esc(c)}</code></pre>`); return `\u0000${blocks.length - 1}\u0000`; });
  s = esc(s);
  s = s.replace(/!\[([^\]]*)\]\(([^)\s]+)\)/g, (_, a, u) => `<img src="${u.startsWith("/") && !u.startsWith("/api/") ? "/api/file?path=" + encodeURIComponent(u) : u}" alt="${a}">`)
    .replace(/`([^`]+)`/g, "<code>$1</code>")
    .replace(/\*\*([^*]+)\*\*/g, "<b>$1</b>")
    .replace(/(^|\W)\*([^*\n]+)\*(?=\W|$)/g, "$1<i>$2</i>")
    .replace(/\[([^\]]+)\]\((https?:[^)\s]+)\)/g, '<a href="$2" target="_blank" rel="noopener">$1</a>')
    .replace(/(^|[\s(])(https?:\/\/[^\s<)]+)/g, '$1<a href="$2" target="_blank" rel="noopener">$2</a>');
  const lines = s.split("\n"); let out = ""; let list = null;
  const close = () => { if (list) { out += `</${list}>`; list = null; } };
  for (const ln of lines) {
    let m;
    if ((m = ln.match(/^(#{1,4})\s+(.*)/))) { close(); out += `<h3>${m[2]}</h3>`; }
    else if ((m = ln.match(/^\s*[-*•]\s+(.*)/))) { if (list !== "ul") { close(); out += "<ul>"; list = "ul"; } out += `<li>${m[1]}</li>`; }
    else if ((m = ln.match(/^\s*\d+[.)]\s+(.*)/))) { if (list !== "ol") { close(); out += "<ol>"; list = "ol"; } out += `<li>${m[1]}</li>`; }
    else if (/^\|.*\|$/.test(ln.trim())) { close(); if (/^\|[\s:|-]+\|$/.test(ln.trim())) continue; out += "<table><tr>" + ln.trim().slice(1, -1).split("|").map((c) => `<td>${c.trim()}</td>`).join("") + "</tr></table>"; }
    else if (!ln.trim()) close();
    else { close(); out += `<p>${ln}</p>`; }
  }
  close();
  return out.replace(/<\/table><table>/g, "").replace(/\u0000(\d+)\u0000/g, (_, i) => blocks[+i]);
}
const plain = (t) => String(t || "").replace(/```[\s\S]*?```/g, " Code. ").replace(/\[([^\]]+)\]\([^)]+\)/g, "$1").replace(/https?:\/\/\S+/g, "Link")
  .replace(/[\u{1F000}-\u{1FAFF}\u{2600}-\u{27BF}\u{2B00}-\u{2BFF}\u{2190}-\u{21FF}\u{2300}-\u{23FF}\u{FE0F}\u{200D}]/gu, "").replace(/[*#`>|_\[\]()]/g, " ").replace(/\s+/g, " ").trim();

// ---------------------------------------------------------------- Navigation
const PAGES = {
  home: ["🏠", t("Übersicht"), loadHome], chat: ["💬", t("Chat"), () => $("input").focus()], regler: ["⚖️", t("Regler & Stärke"), renderRegler],
  models: ["🔑", t("Modelle & Keys"), () => renderModels()], scout: ["🔭", t("Modell-Scout"), loadScout], agents: ["👥", t("Team"), loadTeam], apps: ["📦", t("Apps"), loadApps], browser: ["🌐", t("Browser"), loadBrowser], show: ["🖼️", t("Anzeige"), loadShow],
  skills: ["📚", t("Skills"), loadSkills], plugins: ["🛠", t("Werkstatt"), loadPlugins], ext: ["🧩", t("Erweiterung"), () => {}], tools: ["🔌", t("Werkzeuge"), renderTools],
  memory: ["🧠", t("Gedächtnis"), loadMemory], knowledge: ["📂", t("Wissensbasis"), loadKnowledge], auto: ["⚡", t("Automatik & Mithilfe"), loadAuto],
  todos: ["✅", t("Aufgaben"), loadTodos], plan: ["📋", t("Plan & Regeln"), loadPlan], github: ["🐙", t("GitHub"), loadGithub], werkstatt3d: ["🧊", t("3D-Werkstatt"), loadM3d], tv: ["📺", t("Fernseher"), loadTv], notizen: ["🗒️", t("Notizen"), loadNotes], projekte: ["🚀", t("Projekte"), loadProjekte], channels: ["📡", t("Kanäle"), renderChannels], doctor: ["🩺", t("Doktor"), loadDoctor], migrate: ["🔄", t("Umzug & Sync"), loadMigrate], undo: ["↩️", t("Rückgängig"), loadUndo],
  stats: ["📊", t("Nutzung & Kosten"), loadStats], update: ["⬆️", t("Updates"), () => loadUpdate()], hilfe: ["❓", t("Hilfe"), () => { loadHelp(); setTimeout(() => $("helpQ")?.focus(), 100); }], setup: ["🧭", t("Einrichtung"), () => wizStep(WIZ.step || 0)], faehig: ["✅", t("Fähigkeiten-Check"), loadCaps], push: ["🔔", t("Benachrichtigungen"), loadPush], settings: ["⚙️", t("Alle Einstellungen"), renderAll],
  calendar: ["📅", t("Kalender"), loadCalendar], assistent: ["💼", t("Persönlicher Assistent"), loadAssistent], vault: ["🔐", t("Tresor"), loadVault], look: ["🎨", t("Aussehen"), loadLook],
  voice: ["🎤", t("Sprechen"), loadVoice], hub: ["⚙️", t("Einstellungen"), loadHub], gallery: ["🖼️", t("Galerie & Medien"), loadMediaGallery], local: ["💻", t("Lokale KI"), loadLocal], access: ["🛡", t("Zugriff & Rechte"), loadAccess], handy: ["📱", t("Handy-App"), loadHandy], remote: ["📱", t("Fernzugriff"), loadRemote],
};
const PAGE_IC = { home: "layout-dashboard", chat: "message-square", regler: "gauge", models: "key-round", scout: "telescope", agents: "users", apps: "box", browser: "globe", show: "image",
  skills: "book-open", plugins: "hammer", ext: "puzzle", tools: "plug", memory: "brain", knowledge: "folder-open", auto: "alarm-clock", todos: "list-todo", plan: "clipboard-list", github: "command", werkstatt3d: "box", tv: "monitor", notizen: "notebook-pen", projekte: "rocket", channels: "radio-tower",
  doctor: "stethoscope", migrate: "refresh-cw", undo: "undo-2", stats: "chart-column", settings: "settings", calendar: "calendar", assistent: "briefcase", vault: "lock-keyhole", look: "palette", voice: "audio-lines", gallery: "images", local: "hard-drive", access: "shield", handy: "smartphone", remote: "smartphone", hub: "settings", push: "bell", update: "refresh-cw", hilfe: "circle-help", setup: "rocket", faehig: "badge-check" };
// Einstellungs-Zentrale: oben das Wichtigste, unten die erweiterten Einstellungen
const HUB_TOP = [["setup", t("Einrichtung"), t("Schritt für Schritt: KI-Anbieter, Kanäle, Rechte")], ["faehig", t("Fähigkeiten-Check"), t("Reichen die Modelle für Telefonieren, Bilder, Sprechen …?")], ["regler", t("Regler, Stärke & Prüfer"), t("Welche KI, wie gründlich, Ersatz-Modelle")], ["models", t("Modelle & API-Keys"), t("Keys eintragen, Modelle wählen, Nutzung je Anbieter")],
  ["voice", t("Sprechen & Stimme"), t("Stimme, Weckwort, Spracherkennung")], ["look", t("Aussehen"), t("Farben, runde Ecken, hell/dunkel, einfache Ansicht")]];
const HUB_MID = [["push", t("Benachrichtigungen"), t("Push, wenn Flexano fertig ist oder dich braucht")], ["handy", t("Handy-App"), t("Android-App: koppeln, Geräte, Benachrichtigungen")], ["channels", t("Kanäle"), t("Telegram, Discord, Signal, E-Mail …")], ["auto", t("Automatik & Mithilfe"), t("Zeitpläne, Auslöser, Aufpasser")], ["vault", t("Tresor"), t("Passwörter & Keys sicher ablegen")],
  ["update", t("Updates"), t("Neue Version von GitHub holen – deine Daten bleiben")], ["access", t("Zugriff & Rechte"), t("Welche Ordner, wie viel Flexano selbst darf")], ["stats", t("Nutzung & Kosten"), t("Verbrauch, Keys, Abrechnung, Budget")]];
const HUB_COMMON = [...HUB_TOP, ...HUB_MID];
const HUB_ADV = [["hilfe", t("Hilfe"), t("Erklärungen, Befehle und Tipps zu allem")], ["local", t("Lokale KI"), t("Ollama & Co., offline arbeiten")], ["scout", t("Modell-Scout"), t("Neue Modelle finden und testen")], ["skills", t("Skills"), t("Gelernte Anleitungen ansehen & bearbeiten")],
  ["plugins", t("Werkstatt"), t("Eigene Werkzeuge & Erweiterungen bauen")], ["tools", t("Werkzeuge"), t("Eingebaute Werkzeuge an/aus, Websuche")], ["remote", t("Fernzugriff"), t("Vom Handy aus benutzen")],
  ["doctor", t("Doktor"), t("Prüfen & selbst reparieren")], ["migrate", t("Umzug & Sync"), t("Hermes / OpenClaw übernehmen")], ["undo", t("Rückgängig"), t("Änderungen an Dateien zurücknehmen")],
  ["settings", t("Alle Einstellungen (Experten)"), t("Jede Einstellung als Liste und als JSON")]];
const HUB_PAGES = new Set([...HUB_COMMON, ...HUB_ADV].map((x) => x[0]).filter((p) => p !== "voice" && p !== "hilfe"));

// ================================================================ DESIGN: Symbole, Aussehen, Seitenleiste
function ic(n, cls = "ic") { return `<svg class="${cls}"><use href="#i-${n}"/></svg>`; }
const EMO = { "🏠": "house", "💬": "message-square", "⚖️": "gauge", "🔑": "key-round", "🔭": "telescope", "👥": "users", "🌐": "globe", "🖼️": "image", "🖼": "image",
  "📚": "book-open", "🛠": "hammer", "🔌": "plug", "🧩": "puzzle", "🧠": "brain", "📂": "folder-open", "⚡": "zap", "✅": "list-checks", "📡": "radio-tower", "🩺": "stethoscope",
  "🔄": "refresh-cw", "↩️": "undo-2", "📊": "chart-column", "⚙️": "settings", "🔎": "search", "🔍": "scan-search", "🤖": "bot", "📄": "file-text", "📁": "folder", "🔔": "bell",
  "🌙": "moon", "💾": "save", "🕶": "glasses", "⬇": "download", "⬆": "upload", "🧰": "wrench", "✏️": "pencil", "📝": "notebook-pen", "🔗": "link", "🎤": "mic", "📎": "paperclip",
  "🎯": "target", "📋": "clipboard-list", "🤝": "handshake", "⏰": "alarm-clock", "🌓": "sun-moon", "📦": "package", "✨": "sparkles", "🔐": "lock-keyhole", "❓": "circle-help",
  "💻": "laptop", "🖥": "monitor", "🎨": "palette", "📷": "camera", "⏻": "power", "🔈": "volume-2", "🎬": "film", "🎵": "music", "📕": "book", "🧊": "box", "📃": "scroll-text",
  "📥": "inbox", "🌍": "earth", "📅": "calendar", "✉️": "mail", "🛑": "octagon-x", "💭": "message-circle-more", "👁": "eye", "🏆": "trophy", "🏁": "flag", "🔬": "microscope",
  "💲": "dollar-sign", "🎓": "graduation-cap", "👤": "user", "🩹": "bandage", "⌨️": "keyboard", "🎮": "gamepad-2", "💼": "briefcase", "✈️": "plane", "🕘": "clock", "📈": "trending-up",
  "⚠️": "triangle-alert", "📱": "smartphone", "🔧": "wrench", "🗑": "trash-2", "💎": "gem", "🚀": "rocket", "🔥": "flame" };
const EMO_RX = new RegExp("^\\s*(" + Object.keys(EMO).map((e) => e.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")).join("|") + ")\\uFE0F?\\s*");
function iconize(root) {
  if ((LOOK.icons || "lines") !== "lines" || !root) return;
  const els = root.querySelectorAll ? root.querySelectorAll("h2,h3,.btn,button:not(.nb),summary,.card b,.panelhead b,.kh,.qa button,label.f>span,.lv div,.pop b") : [];
  for (const el of [root, ...els]) {
    const t = el.firstChild;
    if (!t || t.nodeType !== 3) continue;
    const m = t.nodeValue.match(EMO_RX);
    if (!m) continue;
    t.nodeValue = t.nodeValue.slice(m[0].length);
    el.insertAdjacentHTML("afterbegin", ic(EMO[m[1]] || EMO[m[1].replace("\uFE0F", "")], "ic sm") + " ");
    if (getComputedStyle(el).display.startsWith("inline") && !el.classList.contains("btn")) el.style.display = el.style.display || "";
  }
}
let LOOK = window.__LOOK || {};
// Hell/Dunkel: fest, wie der PC, nach Uhrzeit oder nach Sonnenauf-/untergang
function minutesOf(t) { const m = /^(\d{1,2}):?(\d{2})?$/.exec(String(t || "").trim()); return m ? (+m[1]) * 60 + (+(m[2] || 0)) : null; }
function resolveTheme() {
  const th = LOOK.theme || "auto", now = new Date(), cur = now.getHours() * 60 + now.getMinutes();
  if (th === "light" || th === "dark") return th;
  if (th === "zeit") {
    const a = minutesOf(LOOK.dark_from) ?? 19 * 60, b = minutesOf(LOOK.dark_until) ?? 7 * 60;
    const dark = a > b ? (cur >= a || cur < b) : (cur >= a && cur < b);
    return dark ? "dark" : "light";
  }
  if (th === "sonne") {
    const sun = sunCache(); if (!sun) return null;  // noch keine Daten → wie der PC
    const t = Date.now() / 1000; return t >= sun.sunrise && t < sun.sunset ? "light" : "dark";
  }
  return null;  // „wie der PC“
}
function sunCache() {
  try { const c = JSON.parse(localStorage.getItem("flexano-sun") || "null"); if (c && c.day === new Date().toDateString() && c.place === (LOOK.place || "")) return c; } catch (e) {}
  return null;
}
async function loadSun(force) {
  if (LOOK.theme !== "sonne" || (!force && sunCache())) return sunCache();
  const r = await api("GET", "/api/sun?place=" + encodeURIComponent(LOOK.place || "")).catch(() => null);
  if (r?.ok) { try { localStorage.setItem("flexano-sun", JSON.stringify({ ...r, day: new Date().toDateString(), place: LOOK.place || "" })); } catch (e) {} applyLook(); }
  return r;
}
setInterval(() => { const before = document.documentElement.dataset.theme || ""; applyLook(); if ((document.documentElement.dataset.theme || "") !== before) themeChanged(); loadSun(); }, 60000);
function applyLook(l) {
  LOOK = { ...LOOK, ...(l || {}) };
  const r = document.documentElement;
  if (LOOK.accent) r.style.setProperty("--accent", LOOK.accent);
  if (LOOK.accent2) r.style.setProperty("--accent2", LOOK.accent2);
  r.style.setProperty("--r", (LOOK.radius ?? 18) + "px");
  r.style.setProperty("--fs", (LOOK.font_size || 14) + "px");
  r.style.setProperty("--d", { kompakt: 0.75, normal: 1, luftig: 1.3 }[LOOK.density] || 1);
  if (LOOK.font) r.style.setProperty("--font", `"${LOOK.font}",system-ui,-apple-system,"Segoe UI",Roboto,Ubuntu,sans-serif`);
  r.dataset.glass = LOOK.glass === false ? "off" : "on";
  document.body.classList.toggle("simple", LOOK.simple !== false);
  r.dataset.anim = LOOK.animations === false ? "off" : "on";
  const th = resolveTheme();
  if (!th) delete r.dataset.theme; else r.dataset.theme = th;
  setTimeout(() => typeof themeChanged === "function" && themeChanged(), 0);
}
applyLook();
function toggleGrp(el) {
  el.classList.toggle("closed");
  try { const c = JSON.parse(localStorage.getItem("flexano-grp") || "{}"); c[el.dataset.g] = el.classList.contains("closed"); localStorage.setItem("flexano-grp", JSON.stringify(c)); } catch (e) {}
}
function setCompact(on) {
  document.querySelector(".app").classList.toggle("compact", on);
  document.querySelector(".brand .collapse").innerHTML = ic(on ? "panel-left-open" : "panel-left-close");
}
function toggleSidebar(force) {
  const on = force ?? !document.querySelector(".app").classList.contains("compact");
  setCompact(on);
  try { localStorage.setItem("flexano-nav", on ? "1" : "0"); localStorage.setItem("flexano-nav-page", currentPage()); } catch (e) {}
}
function currentPage() { return (location.hash || "#home").slice(1); }
function autoSidebar(p) {
  // Eigene Wahl gilt immer; sonst im Chat auf kleineren Bildschirmen nur Symbole zeigen
  let pref = null, prefPage = ""; try { pref = localStorage.getItem("flexano-nav"); prefPage = localStorage.getItem("flexano-nav-page") || ""; } catch (e) {}
  if (LOOK.sidebar === "compact") return setCompact(true);
  if (innerWidth <= 900) return setCompact(false);  // Handy/Tablet: Menü ist eine ausklappbare Seite
  if (innerWidth < 1200 && pref === null) return setCompact(true);  // Tablet quer/kleiner Laptop: nur Symbole
  const small = innerWidth < 1500;
  // Im Chat auf kleinen Bildschirmen schmal – außer du hast sie im Chat selbst aufgeklappt
  if (p === "chat" && small) return setCompact(!(pref === "0" && prefPage === "chat"));
  setCompact(pref === "1" && prefPage !== "chat");
}
function toggleSessions(force) {
  if (innerWidth <= 900 && force === undefined) {  // Handy/Tablet: Gesprächsliste als ausklappbare Seite
    const on = !$("p-chat").classList.contains("showsess"); $("p-chat").classList.toggle("showsess", on); $("navShade")?.classList.toggle("on", on);
    $("navShade").onclick = () => { $("p-chat").classList.remove("showsess"); toggleNav(false); $("navShade").onclick = () => toggleNav(false); };
    return;
  }
  const on = force ?? !$("p-chat").classList.contains("nosess");
  $("p-chat").classList.toggle("nosess", on);
  $("sessBtn").innerHTML = ic(on ? "panel-left-open" : "panel-left-close");
  try { localStorage.setItem("flexano-nosess", on ? "1" : "0"); } catch (e) {}
}
try { if (localStorage.getItem("flexano-nosess") === "1") toggleSessions(true); } catch (e) {}
(function initNav() {
  try { const c = JSON.parse(localStorage.getItem("flexano-grp") || "{}"); document.querySelectorAll("nav .grp").forEach((g) => g.classList.toggle("closed", !!c[g.dataset.g])); } catch (e) {}
  autoSidebar((location.hash || "#home").slice(1));
})();
function decorateHeaders() {
  document.querySelectorAll("section.page").forEach((sec) => {
    const p = sec.id.slice(2), h = sec.querySelector(":scope > h1");
    if (!h || sec.querySelector(".pghead") || p === "home") return;
    const sub = h.nextElementSibling?.classList.contains("sub") ? h.nextElementSibling : null;
    const head = document.createElement("div"); head.className = "pghead";
    head.innerHTML = `<div class="pgic">${ic(PAGE_IC[p] || "sparkles")}</div><div style="min-width:0;flex:1"></div>`;
    if (HUB_PAGES.has(p)) head.lastChild.insertAdjacentHTML("afterbegin", `<span class="crumb" onclick="show('hub')">${ic("chevron-left", "ic sm")} ${t("Einstellungen")}</span>`);
    h.textContent = h.textContent.replace(EMO_RX, "");
    sec.insertBefore(head, h); head.lastChild.appendChild(h); if (sub) head.lastChild.appendChild(sub);
  });
}
decorateHeaders();
new MutationObserver((ms) => { for (const m of ms) for (const n of m.addedNodes) if (n.nodeType === 1) iconize(n); })
  .observe(document.body, { childList: true, subtree: true });
iconize(document.body);

document.querySelectorAll("nav button[data-p]").forEach((b) => (b.onclick = () => show(b.dataset.p)));
function useCount(p) { try { return (JSON.parse(localStorage.getItem("flexano-use") || "{}"))[p] || 0; } catch (e) { return 0; } }
function show(p) {
  if (!PAGES[p]) p = "home";
  if (HUB_PAGES.has(p)) { try { const c = JSON.parse(localStorage.getItem("flexano-use") || "{}"); c[p] = (c[p] || 0) + 1; localStorage.setItem("flexano-use", JSON.stringify(c)); } catch (e) {} }
  document.querySelectorAll("nav button[data-p]").forEach((b) => b.classList.toggle("on", b.dataset.p === p || (b.dataset.p === "hub" && HUB_PAGES.has(p))));
  document.querySelectorAll(".page").forEach((x) => x.classList.toggle("on", x.id === "p-" + p));
  history.replaceState(null, "", "#" + p);
  autoSidebar(p);
  toggleNav(false); $("p-chat")?.classList.remove("showsess");
  if ($("mbarTitle")) $("mbarTitle").textContent = p === "home" ? (get("general.name") || "Flexano") : PAGES[p][1];
  document.querySelectorAll("#mtabs button").forEach((b) => b.classList.toggle("on", b.dataset.t === p));
  document.body.className = document.body.className.replace(/\bpg-\S+/g, "").trim() + " pg-" + p;
  document.querySelector("main").scrollTop = 0;
  Promise.resolve(PAGES[p][2]()).catch((e) => console.error(e));
}
window.addEventListener("hashchange", () => { const p = currentPage(); if (!$("p-" + p)?.classList.contains("on")) show(p); });
function toggleNav(force) { const on = force ?? !$("nav").classList.contains("open"); $("nav").classList.toggle("open", on); $("navShade")?.classList.toggle("on", on); }
async function refresh() { S = await api("GET", "/api/state"); }

// ---------------------------------------------------------------- Befehls-Palette (Strg+K)
const ACTIONS = [
  ["💬", t("Neues Gespräch"), () => { show("chat"); newChat(); }], ["🕶", t("Inkognito-Chat an/aus"), () => { show("chat"); toggleIncog(); }],
  ["🌙", t("Jetzt schlafen (Gedächtnis aufräumen)"), runNight], ["📦", t("Apps verbinden"), () => show("apps")], ["🩺", t("Doktor: prüfen & reparieren"), () => { show("doctor"); runDoctor(false); }], ["🩺", t("Modelle prüfen"), () => { show("scout"); runHealth(); }],
  ["🔎", t("Neue Modelle suchen"), () => { show("scout"); discover(); }], ["💾", t("Backup herunterladen"), () => (location.href = "/api/backup")],
  ["🌓", t("Hell/Dunkel wechseln"), toggleTheme], ["⚖️", t("Regler auf 0 (Standard)"), () => setLevel(0)], ["⚖️", t("Regler auf 3 (nur Premium)"), () => setLevel(3)],
];
let PAL = [], PALSEL = 0;
function openPalette() { $("palette").style.display = "flex"; $("palIn").value = ""; renderPalette(); setTimeout(() => $("palIn").focus(), 20); }
function closePalette() { $("palette").style.display = "none"; }
function renderPalette() {
  const q = $("palIn").value.toLowerCase();
  const sets = S ? Object.entries(S.schema).map(([k, [label, help]]) => ["⚙️", t("Einstellung:") + " " + t(label), () => { show("hub"); $("hubSearch").value = t(label); hubSearch(t(label)); }, t(help) + " " + k]) : [];
  PAL = [...Object.entries(PAGES).map(([k, [i, pt]]) => [i, t("Gehe zu:") + " " + pt, () => show(k), PAGE_WORDS[k] || ""]), ...ACTIONS, ...sets]
    .filter((x) => (x[1] + " " + (x[3] || "")).toLowerCase().includes(q)).slice(0, 40);
  PALSEL = 0; drawPal();
}
function drawPal() { $("palItems").innerHTML = PAL.map((x, i) => `<div class="it ${i === PALSEL ? "sel" : ""}" onclick="runPal(${i})"><span>${x[0]}</span>${esc(x[1])}</div>`).join("") || `<div class="it muted">${t("Nichts gefunden")}</div>`; }
function runPal(i) { closePalette(); PAL[i] && PAL[i][2](); }
function palKey(e) {
  if (e.key === "ArrowDown") { PALSEL = Math.min(PAL.length - 1, PALSEL + 1); drawPal(); e.preventDefault(); }
  else if (e.key === "ArrowUp") { PALSEL = Math.max(0, PALSEL - 1); drawPal(); e.preventDefault(); }
  else if (e.key === "Enter") runPal(PALSEL);
  else if (e.key === "Escape") closePalette();
}
document.addEventListener("keydown", (e) => { if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") { e.preventDefault(); openPalette(); } });

// ---------------------------------------------------------------- Start
async function boot() {
  await refresh();
  $("brandName").textContent = get("general.name") || "Flexano";
  $("chatRegler").value = get("regler.level"); reglerLabel();
  const ag = await api("GET", "/api/agents");
  $("chatAgent").innerHTML = `<option value="">${t("Allgemeiner Agent")}</option>` + ag.map((a) => `<option value="${esc(a.name)}">🤖 ${esc(a.name)}</option>`).join("");
  $("jAgent").innerHTML = `<option value="">${t("Allgemein")}</option>` + ag.map((a) => `<option>${esc(a.name)}</option>`).join("");
  document.querySelectorAll(".deliverSel").forEach((s) => (s.innerHTML = DELIVER.map(([v, l]) => `<option value="${v}">${l}</option>`).join("")));
  try { SPEAK = localStorage.getItem("flexano-speak") === "1"; } catch (e) {}
  $("speakBtn").classList.toggle("on", SPEAK);
  await loadProjects(); await loadSessions(); renderEmpty(); updateNav(); listenEvents(); buildExtNav(); loadPendingQuestions();
  try { if (localStorage.getItem("flexano-wake") === "1") { $("wakeOn").checked = true; wakeToggle(true); } } catch (e) {}
  show(location.hash.slice(1) || "home");
  setInterval(updateNav, 30000);
  try { if ("serviceWorker" in navigator) navigator.serviceWorker.register("/sw.js"); } catch (e) {}  // macht Flexano auf dem Handy installierbar
  const shared = new URLSearchParams(location.search).get("share");
  if (shared) { history.replaceState(null, "", "/#chat"); receiveShare(shared); }
}
// „Teilen mit Flexano“ vom Handy: Geteiltes in den Chat übernehmen und fragen, was damit passieren soll
async function receiveShare(id) {
  let s; try { s = await api("GET", `/api/share/${encodeURIComponent(id)}`); } catch (e) { toast("⚠️ " + e.message, 6000); return; }
  show("chat");
  for (const f of s.files || []) {
    const kind = (f.mime || "").startsWith("image/") ? "image" : (f.mime || "").startsWith("video/") ? "video" : (f.mime || "").startsWith("audio/") ? "audio" : "file";
    if (kind === "image") {
      try { const b = await (await fetch("/api/file?path=" + encodeURIComponent(f.path))).blob(); await addFiles([new File([b], f.name, { type: f.mime })]); continue; } catch (e) {}
    }
    ATTACH.push({ kind, name: f.name, path: f.path }); drawAttach();
  }
  const base = s.text || "";
  const acts = [[t("Zusammenfassen"), t("Fass das kurz zusammen:")], [t("Merken"), t("Merk dir das (Wissensbasis):")], [t("Übersetzen"), t("Übersetze das ins Deutsche:")],
    [t("Später erinnern"), t("Erinnere mich morgen um 9 Uhr daran:")], [t("Antwort schreiben"), t("Schreib mir eine passende Antwort darauf:")]];
  $("input").value = base; $("input").focus();
  const bar = document.createElement("div"); bar.className = "row"; bar.id = "shareBar"; bar.style.cssText = "flex-wrap:wrap;gap:6px;margin:6px 0";
  bar.innerHTML = `<span class="small muted">📲 ${t("Geteilt – was soll ich damit tun?")}</span>` +
    acts.map(([l, p], i) => `<span class="chip" data-i="${i}">${esc(l)}</span>`).join("");
  bar.querySelectorAll(".chip").forEach((c) => c.onclick = () => { $("input").value = acts[+c.dataset.i][1] + (base ? "\n" + base : ""); bar.remove(); send(); });
  $("shareBar")?.remove(); $("attach").insertAdjacentElement("beforebegin", bar);
}
const DELIVER = [["dashboard", t("Dashboard + PC-Meldung")], ["alle", t("Alle Benachrichtigungs-Kanäle")], ["telegram", t("Telegram")], ["ntfy", t("ntfy (Handy)")],
  ["discord", t("Discord")], ["slack", t("Slack")], ["matrix", t("Matrix")], ["email", t("E-Mail")], ["signal", t("Signal")]];

async function updateNav() {
  try {
    const o = await api("GET", "/api/overview");
    const keys = Object.values(S.providers).filter((p) => p.has_key && !p.no_key).length;
    const on = Object.entries(o.channels).filter(([, c]) => c.running).map(([k]) => k);
    const lv = +get("regler.level"), st = STR_INFO[get("boost.strength") || "stark"] || STR_INFO.stark;
    if (LOOK.simple !== false) { $("navStatus").innerHTML = `<div class="row" style="gap:8px;cursor:pointer" onclick="show('regler')"><span class="dot ok"></span><span class="small"><b>${t("Bereit")}</b> · ${LEVEL_INFO[lv][1]} · ${st[0]}</span></div>`; }
    else $("navStatus").innerHTML = `<div class="row between" style="gap:6px"><span class="row" style="gap:6px"><span class="dot ok"></span><b style="font-size:12.5px">${t("{n} Anbieter", { n: keys })}</b></span><span class="small muted">${t("{betrag} heute", { betrag: o.budget.today > 0 ? money(o.budget.today) : "0 €" })}</span></div>
      <div class="row" style="gap:6px;margin-top:8px"><span class="badge" style="cursor:pointer" onclick="show('regler')">${ic(["leaf", "shield-check", "crown", "gem"][lv], "ic sm")} ${LEVEL_INFO[lv][1]}</span><span class="badge" style="cursor:pointer" onclick="show('regler')">${ic(st[1], "ic sm")} ${st[0]}</span></div>
      <div class="small muted" style="margin-top:6px">${on.length ? t("Kanäle:") + " " + on.join(", ") : t("nur Dashboard")}</div>`;
    const setCnt = (id, n) => { $(id).textContent = n; $(id).classList.toggle("hide", !n); };
    setCnt("cntPlugins", o.pending_plugins.length); setCnt("cntChannels", o.pending_users.length);
    setCnt("cntHome", o.pending_plugins.length + o.pending_users.length);
    return o;
  } catch (e) { return null; }
}

const LEVEL_INFO = [
  ["0", t("Standard"), t("Die Standard-Modelle (z. B. Nemotron). Der Booster macht sie gründlich.")],
  ["1", t("Standard + Hilfe"), t("Die Standard-Modelle arbeiten. Klappt etwas nicht, hilft Claude/ChatGPT.")],
  ["2", t("Premium plant"), t("Claude/ChatGPT plant und prüft, die Standard-Modelle erledigen die Arbeit.")],
  ["3", t("Nur Premium"), t("Alles mit Claude/ChatGPT über deine Premium-Keys. Am schnellsten.")],
];
function prettyModel(ref) {
  if (!ref || !ref.includes(":")) return ref || t("kein Modell");
  const [p, ...rest] = ref.split(":"); let m = rest.join(":").replace(/:free$/, "").split("/").pop();
  m = m.replace(/[-_]/g, " ").replace(/\b(\w)/g, (c) => c.toUpperCase()).replace(/\b([A-Za-z]?\d+)b\b/gi, "$1B");
  m = m.replace(/\b(\d) (\d)\b/g, "$1.$2");
  const lab = ((S.providers[p] || {}).label || p).replace(/\s*\(.*\)/, "");
  return `${m} · ${lab}`;
}
function reglerLabel() {
  const v = +$("chatRegler").value; $("reglerText").textContent = `${v} · ${LEVEL_INFO[v][1]}`;
  const m = (get(v === 3 ? "models.premium" : "models.free_main") || [])[0] || t("kein Modell");
  $("chatModel").textContent = prettyModel(m);
  drawStrength();
}
async function setLevel(n) { await setSetting("regler.level", n); $("chatRegler").value = n; reglerLabel(); toast(t("Regler: {n} · {name}", { n, name: LEVEL_INFO[n][1] })); if ($("p-regler").classList.contains("on")) renderRegler(); }

// ---------------------------------------------------------------- Live-Ereignisse
function listenEvents() {
  const es = new EventSource("/api/events");
  es.onmessage = (e) => {
    const ev = JSON.parse(e.data);
    if (ev.type === "push") showPush(ev);
    if (ev.type === "call") ringCall(ev);
    if (ev.type === "bg_done") bgDone(ev);
    if (ev.type === "update") toast("⬆️ " + t("Flexano {neu} ist da (du hast {alt}) – Einstellungen → Updates", { neu: ev.latest, alt: ev.current }), 12000);
    if (ev.type === "capabilities") { if (ev.fixed?.length) toast("✅ " + t("Selbst eingerichtet:") + " " + ev.fixed.join(" · "), 9000); if (ev.new?.length) toast("ℹ️ " + t("Fähigkeiten-Check: {liste} – ansehen unter Einstellungen → Fähigkeiten-Check", { liste: ev.new.join(", ") }), 9000); loadCapsHome(); }
    if (ev.type === "learned") toast("🧠 " + t("Gelernt ({was}): {text}", { was: { skill: t("Skill"), user: t("über dich"), memory: t("Notiz"), lesson: t("Lektion"), agent: t("Agent"), werkzeug: t("Werkzeug") }[ev.what] || ev.what, text: ev.text }), 7000);
    if (ev.type === "approval") setTimeout(() => {
      if (document.getElementById("ap-" + ev.id) || document.getElementById("vap-" + ev.id)) return;
      $("qDock").insertAdjacentHTML("beforeend", `<div class="question approval" id="ap-${ev.id}"><b>${ic("lock-keyhole", "ic sm")} ${t("Darf ich das? ({tool})", { tool: esc(ev.tool) })}</b><pre style="white-space:pre-wrap;max-height:160px;overflow:auto">${esc(ev.reason)}</pre>
        <div class="row"><button class="btn pri sm" onclick="answer('${ev.id}',true)">${t("Erlauben")}</button><button class="btn sm" onclick="answer('${ev.id}',true,true)">${t("Immer erlauben")}</button><button class="btn sm bad" onclick="answer('${ev.id}',false)">${t("Ablehnen")}</button></div></div>`);
    }, 500);
    if (ev.type === "final" && ev.source && ev.source !== "dashboard") loadSessions();
    if (ev.type === "team_live") teamLive(ev);
    if (ev.type === "browser_frame") {
      if (ev.img) document.querySelectorAll(".bwmini.live img").forEach((i) => (i.src = "data:image/jpeg;base64," + ev.img));
      if ($("p-browser").classList.contains("on")) { bwState({ running: !!ev.img, tabs: ev.tabs }); if (ev.img) { $("bwImg").src = "data:image/jpeg;base64," + ev.img; $("bwImg").style.display = ""; $("bwEmpty").style.display = "none"; } }
      $("cntBrowser").classList.toggle("hide", !ev.img);
    }
    if (ev.type === "question") setTimeout(() => { if (!document.getElementById("q-" + ev.id)) { $("qDock").insertAdjacentHTML("beforeend", ev.secret ? `<div class="question" id="q-${ev.id}"><b>🔐 ${t("Flexano braucht „{name}“", { name: esc(ev.secret.name) })}</b><div class="small muted">${esc(ev.secret.why || "")}</div><div class="row" style="margin-top:8px"><button class="btn pri sm" onclick='show("chat");openSecretBox(${JSON.stringify(ev).replace(/'/g, "&#39;")})'>${t("Sicher eingeben")}</button></div></div>` : questionHtml(ev)); toast("❓ " + t("Flexano hat eine Frage an dich")); } }, 400);
    if (ev.type === "calendar_changed" && $("p-calendar").classList.contains("on")) loadCalendar();
    if (ev.type === "assistent_changed" && $("p-assistent").classList.contains("on")) loadAssistent();
    if (ev.type === "widgets_changed" && $("p-handy").classList.contains("on")) handyWidgets();
    if (ev.type === "handy_changed" && $("p-handy").classList.contains("on")) { loadHandy(); if (HANDY_PAIR) { HANDY_PAIR = null; $("handyPair").classList.add("hide"); toast("📱 " + t("Handy gekoppelt")); } }
    if (ev.type === "media_done" && $("p-gallery").classList.contains("on")) loadMediaGallery();
    if (ev.type === "local_pull" && $("p-local").classList.contains("on")) { clearTimeout(window.__lp); window.__lp = setTimeout(loadLocal, 700); }
    if (ev.type === "question_done") document.querySelectorAll("#q-" + ev.id).forEach((e) => e.remove());
    if (ev.type === "show") {
      if ($("p-show").classList.contains("on")) { if (!ev.quiet) SHSEL = ev.item.id; loadShow(); }
      else if (!ev.quiet) { $("cntShow").textContent = t("neu"); $("cntShow").classList.remove("hide"); if (!RUNNING) toast("🖼️ " + t("Flexano zeigt dir: {titel} – siehe „Anzeige“", { titel: ev.item.title }), 8000); }
    }
    if (ev.type === "ext_reloaded") { toast(ev.error ? "🧩 " + t("{name}: Fehler – {fehler}", { name: ev.name, fehler: ev.error }) : "🧩 " + t("{name} neu geladen", { name: ev.name }), ev.error ? 9000 : 3000); if ($("p-plugins").classList.contains("on")) loadExtList(); buildExtNav(); }
    if (ev.type === "job_done") { toast(`${ev.name}: ${ev.text.slice(0, 300)}`, 20000); loadSessions(); }
  };
}

// ================================================================ ÜBERSICHT
function renderHealth(h, el, compact = false) {
  const e = Object.entries(h || {});
  if (!e.length) { el.innerHTML = `<p class="muted small">${t("Noch nicht geprüft.")}</p>`; return; }
  el.innerHTML = e.slice(0, compact ? 8 : 99).map(([ref, r]) => `<div class="row between small" style="padding:3px 0"><span class="row" style="gap:6px"><span class="dot ${r.ok ? "ok" : "bad"}"></span><span class="mono">${esc(ref)}</span></span><span class="muted">${r.ok ? r.seconds + " s" : esc((r.error || "").slice(0, 70))}</span></div>`).join("");
}
async function runHealth(btn) {
  if (btn) btn.textContent = t("Prüfe …");
  const h = await api("POST", "/api/scout/health");
  if (btn) btn.textContent = t("Jetzt prüfen");
  const bad = Object.values(h).filter((x) => !x.ok).length;
  toast(bad ? "⚠️ " + t("{n} Modell(e) gestört", { n: bad }) : "✓ " + t("Alle Modelle antworten"));
  if ($("p-home").classList.contains("on")) loadHome(); if ($("p-scout").classList.contains("on")) loadScout();
}
function homeAsk() { const t = $("homeAsk").value.trim(); if (!t) return; $("homeAsk").value = ""; show("chat"); newChat(); $("input").value = t; send(); }
async function runNight() {
  try { await api("POST", "/api/nightshift"); toast("🌙 " + t("Flexano schläft jetzt – Bericht kommt gleich")); }
  catch (e) { toast("🌙 " + t("Flexano schläft gerade schon.")); }
  setTimeout(loadSleepDiary, 4000);
}
async function loadSleepDiary() {
  const box = $("sleepDiary"); if (!box) return;
  const r = await api("GET", "/api/nightshift/diary");
  box.innerHTML = (r.running ? `<p>💤 ${t("Flexano schläft gerade …")}</p>` : "") + (r.text ? md(r.text.replace(/^# .*\n.*\n/, "")) : `<p class="muted">${t("Noch kein Schlaf – das Tagebuch füllt sich nach dem ersten Mal.")}</p>`);
  const b = $("sleepUndoBtn"); if (b) b.disabled = !r.can_undo;
  loadIdeas();
}
async function loadIdeas() {
  const box = $("sleepDiary"); if (!box) return;
  const r = await api("GET", "/api/nightshift/ideas");
  if (!$("sleepIdeas")) box.closest(".card").insertAdjacentHTML("beforebegin", `<div class="card" id="sleepIdeas"></div>`);
  $("sleepIdeas").innerHTML = `<b>💡 ${t("Vorschläge aus dem Schlaf")}</b>` + ((r.open || []).length
    ? r.open.map((i) => `<div style="margin-top:10px"><div><b>${esc(i.title)}</b> <span class="small muted">${esc(i.schedule)}</span></div>
      <div class="small">${esc(i.why)}</div><div class="small muted">${t("Flexano würde dann:")} ${esc(i.prompt)}</div>
      <div class="row" style="margin-top:6px"><button class="btn sm pri" onclick="answerIdea('${esc(i.id)}',true)">${t("Ja, einrichten")}</button><button class="btn sm" onclick="answerIdea('${esc(i.id)}',false)">${t("Nein danke")}</button></div></div>`).join("")
    : `<p class="small muted" style="margin:6px 0 0">${t("Noch keine. Einmal pro Woche sucht Flexano im Schlaf nach Dingen, die es dir abnehmen könnte.")}</p>`);
}
async function answerIdea(id, accept) {
  await api("POST", `/api/nightshift/ideas/${encodeURIComponent(id)}`, { accept });
  toast(accept ? "✅ " + t("Eingerichtet – steht jetzt im Zeitplan") : t("Okay, kommt nicht wieder."), 5000); loadIdeas();
}
async function undoSleep() {
  if (!await fxConfirm(t("Gedächtnis auf den Stand vor dem letzten Schlaf zurücksetzen?"))) return;
  const r = await api("POST", "/api/nightshift/undo"); toast(r.text, 6000); loadSleepDiary();
}

// ================================================================ ÜBERSICHT
const PCOL = ["#6366f1", "#22c55e", "#f59e0b", "#ec4899", "#06b6d4", "#a855f7", "#ef4444", "#84cc16", "#64748b"];
const dec = (x, d) => Number(x.toFixed(d)).toLocaleString(LOC, { minimumFractionDigits: d, maximumFractionDigits: d });
const money = (v) => (v || 0) >= 1 ? `${dec(v || 0, 2)} $` : `${dec((v || 0) * 100, 1)} ct`;
const num = (n) => (n || 0) >= 1e6 ? t("{n} Mio.", { n: dec(n / 1e6, 1) }) : (n || 0) >= 1e4 ? t("{n} Tsd.", { n: Math.round(n / 1e3) }) : (n || 0).toLocaleString(LOC);
function kpi(icon, label, value, foot = "", cls = "", meter) {
  return `<div class="kpi ${cls}"><div class="kh"><span class="kic">${ic(icon)}</span>${label}</div><div class="kv">${value}</div>${foot ? `<div class="kf">${foot}</div>` : ""}${meter !== undefined ? `<div class="meter"><i style="width:${Math.max(2, Math.min(100, meter))}%"></i></div>` : ""}</div>`;
}
function barChart(daily, height = 180, compact = false) {
  const provs = [...new Set(daily.flatMap((d) => Object.keys(d.by)))];
  const max = Math.max(1, ...daily.map((d) => d.calls + d.errors));
  const col = (p) => PCOL[provs.indexOf(p) % PCOL.length];
  const bars = daily.map((d) => {
    const tip = `${new Date(d.day).toLocaleDateString(LOC, { weekday: "short", day: "2-digit", month: "2-digit" })}: ${t("{n} Aufrufe", { n: d.calls })}${d.errors ? " · " + t("{n} Fehler", { n: d.errors }) : ""}${d.cost ? " · " + money(d.cost) : ""}`;
    return `<div class="col" style="height:${Math.max(2, ((d.calls + d.errors) / max) * 100)}%"><span class="tip">${esc(tip)}</span>${provs.map((p) => d.by[p] ? `<i style="height:${(d.by[p] / Math.max(1, d.calls + d.errors)) * 100}%;background:${col(p)}"></i>` : "").join("")}${d.errors ? `<i style="height:${(d.errors / (d.calls + d.errors)) * 100}%;background:var(--bad);opacity:.7"></i>` : ""}</div>`;
  }).join("");
  const step = Math.ceil(daily.length / (compact ? 7 : 15));
  return `<div class="chart" style="height:${height}px">${bars}</div><div class="chartx">${daily.map((d, i) => `<span>${i % step === 0 ? new Date(d.day).toLocaleDateString(LOC, { day: "2-digit", month: "2-digit" }) : ""}</span>`).join("")}</div>
    ${provs.length ? `<div class="legend" style="margin-top:10px">${provs.map((p) => `<span><i style="background:${col(p)}"></i>${esc((S.providers[p] || {}).label || p)}</span>`).join("")}</div>` : ""}`;
}
async function loadHome() {
  loadCapsHome();
  await refresh();
  const o = await updateNav(); if (!o) return;
  const h = new Date().getHours();
  $("heroDate").textContent = new Date().toLocaleDateString(LOC, { weekday: "long", day: "numeric", month: "long" });
  $("hello").textContent = `${h < 11 ? t("Guten Morgen") : h < 18 ? t("Hallo") : t("Guten Abend")}${get("general.user_name") ? ", " + get("general.user_name") : ""}!`;
  const lv = get("regler.level"), st = get("boost.strength") || "stark";
  $("heroSub").innerHTML = t("Arbeitet mit {modell} · Regler {n} ({name}) · Stärke {st}", { modell: `<b>${esc(prettyModel((get(lv === 3 ? "models.premium" : "models.free_main") || [])[0]))}</b>`, n: lv, name: LEVEL_INFO[lv][1], st: STR_INFO[st]?.[0] || st }) +
    (o.runs.length ? `<br><b>${t("Arbeitet gerade:")}</b> ${esc(o.runs[0].task.slice(0, 70))} – <span class="muted">${esc(o.runs[0].activity || "")}</span>` : "");
  $("heroChips").innerHTML = [t("Was steht heute an?"), t("Fass meine offenen Aufgaben zusammen"), t("Wie wird das Wetter morgen?"), t("Trag mir einen Termin ein …")]
    .map((c) => `<span class="chip" onclick="$('homeAsk').value=this.textContent;homeAsk()">${esc(c)}</span>`).join("");
  let u = null;
  const b = o.budget, tt = u?.totals || {};
  $("homeStats").innerHTML = kpi("activity", t("KI-Aufrufe heute"), num(o.calls_today), tt.limits ? t("{n}× Limit · Ersatz sprang ein", { n: tt.limits }) : t("alles flüssig"))
    + kpi("wallet", t("Kosten heute"), b.today > 0 ? money(b.today) : "0 €", b.daily_limit ? t("Limit {n} $", { n: b.daily_limit }) : t("heute"), b.over ? "warn" : "", b.daily_limit ? (b.today / b.daily_limit) * 100 : undefined)
    + kpi("book-open", t("Skills · Werkzeuge"), `${o.counts.skills} · ${o.counts.plugins}`, t("{n} Dinge gemerkt", { n: o.counts.memory }), "pink");
  $("homeUsage").innerHTML = u ? barChart(u.daily.slice(-7), 120, true) : `<p class="muted small">${t("Noch keine Daten.")}</p>`;
  const pend = [];
  o.pending_plugins.forEach((p) => pend.push(`🧩 ${t("Neues Werkzeug „{name}“ wartet auf Freigabe", { name: esc(p) })} <button class="btn sm" onclick="show('plugins')">${t("Ansehen")}</button>`));
  o.pending_users.forEach((p) => pend.push(`📡 ${t("{name} möchte über {kanal} schreiben", { name: esc(p.name || p.id), kanal: esc(p.channel) })} <button class="btn sm" onclick="show('channels')">${t("Freigeben")}</button>`));
  $("homePending").innerHTML = `<div class="panelhead"><b><span class="hic">${ic("bell")}</span>${t("Wartet auf dich")}</b></div>` + pend.map((x) => `<div class="row" style="margin-top:8px">${x}</div>`).join("");
  $("homePending").classList.toggle("hide", !pend.length);
  $("homeChannels").innerHTML = Object.entries(o.channels).map(([k, c]) => `<span class="badge ${c.running ? "ok" : ""}"><span class="dot ${c.running ? "ok" : c.error ? "bad" : ""}"></span> ${CH_DEF[k]?.label || k}</span>`).join(" ");
  try {
    const d = await api("GET", "/api/doctor"); const f = d.findings || [];
    const bad = f.filter((x) => x.status === "fail"), warn = f.filter((x) => x.status === "warn" && !x.fixed);
    const keys = f.filter((x) => ["Verbindungen", t("Verbindungen")].includes(x.area) && !["Internet", t("Internet")].includes(x.name) && !x.name.startsWith("Rolle") && !x.name.startsWith(t("Rolle {role}", { role: "" })));
    $("homeAlert").classList.toggle("hide", !bad.length);
    if (bad.length) $("homeAlert").innerHTML = `<div class="row between"><span class="row" style="gap:10px">${ic("triangle-alert")}<b>${t("{n} Problem(e): {liste}", { n: bad.length, liste: esc(bad.map((x) => x.name).join(", ").slice(0, 120)) })}</b></span><button class="btn sm pri" onclick="show('doctor')">${t("Doktor öffnen")}</button></div>`;
    $("homeHealth").innerHTML = !f.length ? `<p class="muted small">${t("Wird gleich geprüft …")}</p>` :
      `<div class="row" style="gap:10px;margin-bottom:8px"><span class="kic" style="width:40px;height:40px;border-radius:12px;display:grid;place-items:center;background:color-mix(in srgb,var(--${bad.length ? "bad" : "ok"}) 14%,transparent);color:var(--${bad.length ? "bad" : "ok"})">${ic(bad.length ? "triangle-alert" : "shield-check")}</span><div><b>${bad.length ? t("{n} Problem(e)", { n: bad.length }) : t("Alles in Ordnung")}</b><div class="muted small">${t("geprüft {wann} · {ok}/{alle} Prüfungen ok", { wann: ago(d.ts), ok: f.filter((x) => x.status === "ok").length, alle: f.length })}</div></div></div>` +
      [...bad, ...warn].slice(0, 4).map((x) => `<div class="small" style="color:${x.status === "fail" ? "var(--bad)" : "var(--warn)"}">• ${esc(x.name)}: ${esc(x.detail.slice(0, 90))}</div>`).join("") +
      (keys.length ? `<div class="small muted" style="margin-top:4px">${t("{ok}/{alle} Anbieter erreichbar", { ok: keys.filter((k) => k.status === "ok").length, alle: keys.length })}</div>` : "");
  } catch (e) { renderHealth(o.health, $("homeHealth"), true); }
  let cal = null; try { const n = Date.now() / 1000; cal = await api("GET", `/api/calendar?start=${n - 3600}&end=${n + 7 * 86400}`); } catch (e) {}
  const nexts = [...(cal?.events || []).map((e) => ({ ...e, ev: true })), ...o.jobs.map((j) => ({ title: j.name, start: j.next_run, kind: "automatik" }))].filter((x) => x.start).sort((a, b) => a.start - b.start).slice(0, 6);
  $("homeJobs").innerHTML = nexts.map((x) => `<div class="row between small" style="padding:5px 0;border-bottom:1px solid var(--line)"><span class="row" style="gap:8px"><span class="dot" style="background:${CAL_COL[x.kind] || "var(--accent)"}"></span>${esc(x.title)}</span><span class="muted">${fmtTime(x.start)}</span></div>`).join("") || `<p class="muted small">${t("Nichts geplant.")}</p>`;
  $("homeTodos").innerHTML = o.todos.map((td) => `<div class="row small" style="padding:4px 0"><input type="checkbox" onchange="todoStatus(${td.id},'erledigt').then(loadHome)"> ${esc(td.text)} ${td.due ? `<span class="muted">· ${esc(td.due)}</span>` : ""}</div>`).join("") || `<p class="muted small">${t("Alles erledigt")} 🎉</p>`;
  $("homeRecent").innerHTML = o.recent.map((s) => `<div class="row between small" style="padding:5px 0;cursor:pointer;border-bottom:1px solid var(--line)" onclick="show('chat');openSession('${s.id}')"><span>${esc(s.title)}</span><span class="muted">${ago(s.updated)}</span></div>`).join("") || `<p class="muted small">${t("Noch keine.")}</p>`;
}

// ================================================================ NUTZUNG & KOSTEN
let UDAYS = 7;
const BILL_URL = { openrouter: "https://openrouter.ai/activity", anthropic: "https://console.anthropic.com/settings/billing", openai: "https://platform.openai.com/usage",
  groq: "https://console.groq.com/dashboard/usage", nvidia: "https://build.nvidia.com/", gemini: "https://aistudio.google.com/usage", deepseek: "https://platform.deepseek.com/usage", mistral: "https://console.mistral.ai/usage" };
document.querySelectorAll("#usageDays button").forEach((b) => (b.onclick = () => { UDAYS = +b.dataset.d; document.querySelectorAll("#usageDays button").forEach((x) => x.classList.toggle("on", x === b)); loadStats(); }));
async function loadStats() {
  await refresh();
  const [u, uc, s, bill] = await Promise.all([api("GET", "/api/usage?days=" + UDAYS), UDAYS < 7 ? api("GET", "/api/usage?days=7") : null, api("GET", "/api/stats"), api("GET", "/api/billing").catch(() => [])]);
  const tt = u.totals, all = tt.calls + tt.errors;
  $("usageKpis").innerHTML = kpi("activity", t("KI-Aufrufe"), num(tt.calls), t("heute {n}", { n: num(tt.today_calls) }))
    + kpi("layers", t("Tokens"), num(tt.tin + tt.tout), t("{a} rein · {b} raus", { a: num(tt.tin), b: num(tt.tout) }), "pink")
    + kpi("wallet", t("Kosten"), money(tt.cost), t("diesen Monat {betrag}", { betrag: money(u.budget.month) }), u.budget.over ? "warn" : "", u.budget.monthly_limit ? (u.budget.month / u.budget.monthly_limit) * 100 : undefined)
    + kpi("shield-check", t("Zuverlässigkeit"), all ? Math.round((tt.calls / all) * 100) + " %" : "–", t("{n}× Limit · {m} sonstige Fehler", { n: tt.limits, m: tt.errors - tt.limits }), tt.errors > tt.calls * 0.1 ? "warn" : "good");
  $("usageChart").innerHTML = barChart((uc || u).daily.slice(-Math.max(7, Math.min(UDAYS, 60))));
  const byProv = {}; u.keys.forEach((k) => (byProv[k.provider] = (byProv[k.provider] || 0) + k.calls));
  $("usageKeys").innerHTML = u.keys.length ? u.keys.map((k) => {
    const st = k.paused_until ? `<span class="badge warn">${t("Pause bis {zeit}", { zeit: new Date(k.paused_until * 1000).toLocaleTimeString(LOC, { hour: "2-digit", minute: "2-digit" }) })}</span>` : k.active ? `<span class="badge ok">${t("aktiv")}</span>` : `<span class="badge">${t("bereit")}</span>`;
    return `<div style="padding:10px 0;border-bottom:1px solid var(--line)"><div class="row between"><span class="row" style="gap:8px"><b>${esc(k.label)}</b><span class="mono muted">${t("Key {n}", { n: k.key_no })}${k.preview ? " · " + esc(k.preview) : ""}</span></span>${st}</div>
      <div class="row small muted" style="gap:14px;margin-top:4px"><span>${t("{n} Aufrufe", { n: num(k.calls) })}</span><span>${t("{n} Tokens", { n: num(k.tokens) })}</span>${k.cost ? `<span>${money(k.cost)}</span>` : ""}<span style="color:${k.limits ? "var(--warn)" : "inherit"}">${t("{n}× Limit", { n: k.limits })}</span>${k.errors - k.limits ? `<span style="color:var(--bad)">${t("{n} Fehler", { n: k.errors - k.limits })}</span>` : ""}<span>${t("zuletzt {wann}", { wann: ago(k.last) })}</span></div>
      <div class="meter"><i style="width:${(k.calls / Math.max(1, byProv[k.provider])) * 100}%"></i></div></div>`;
  }).join("") + `<p class="small muted" style="margin-bottom:0">${t("Mehrere Keys pro Anbieter? Unter „Modelle & Keys“ einfach weitere eintragen – Flexano wechselt automatisch, wenn einer am Limit ist.")}</p>` : `<p class="muted small">${t("Noch keine Aufrufe.")}</p>`;
  const provsUsed = [...new Set(u.keys.map((k) => k.provider))];
  $("billing").innerHTML = (bill.map((b) => `<div style="padding:8px 0;border-bottom:1px solid var(--line)"><b>${esc(b.label)}</b>${b.keys.map((k) => `<div class="row small" style="gap:14px;margin-top:4px"><span class="mono muted">${t("Key {n}", { n: k.key })}</span>
      ${k.used_usd != null ? `<span>${t("Verbraucht gesamt:")} <b>${money(k.used_usd)}</b></span>` : ""}${k.month_usd != null ? `<span>${t("Monat:")} ${money(k.month_usd)}</span>` : ""}${k.limit_usd != null ? `<span>${t("Limit:")} ${money(k.limit_usd)}</span>` : ""}
      ${k.left_usd != null ? `<span>${t("übrig:")} ${money(k.left_usd)}</span>` : ""}${k.balance != null ? `<span>${t("Guthaben:")} <b>${esc(k.balance)} ${esc(k.currency || "")}</b></span>` : ""}${k.free_tier ? `<span class="badge free">${t("Basis-Tarif")}</span>` : ""}</div>`).join("")}
      ${b.hint ? `<div class="small muted" style="margin-top:4px">${esc(b.hint)}</div>` : ""}</div>`).join("") || `<p class="small muted">${t("Kein Anbieter mit Abrechnungs-Schnittstelle verbunden.")}</p>`)
    + `<p class="small muted">${t("Direkt beim Anbieter nachsehen:")}</p><div class="row">${provsUsed.filter((p) => BILL_URL[p]).map((p) => `<a class="btn sm" href="${BILL_URL[p]}" target="_blank">${esc((S.providers[p] || {}).label || p)} ${ic("external-link", "ic sm")}</a>`).join("")}</div>`;
  $("usageTable").innerHTML = `<tr><th>${t("Modell")}</th><th>${t("Aufrufe")}</th><th>${t("Erfolg")}</th><th>${t("Ø Zeit")}</th><th>${t("Tokens")}</th><th>${t("Kosten")}</th><th>${t("zuletzt")}</th></tr>` + u.models.map((m) => `<tr>
    <td><span class="badge ${m.free ? "free" : "prem"}">${m.free ? t("standard") : t("premium")}</span> <b>${esc(prettyModel(m.model))}</b></td><td>${num(m.calls)}</td>
    <td style="min-width:110px"><div class="small">${m.ok_rate} %${m.limits ? " · " + t("{n}× Limit", { n: m.limits }) : ""}</div><div class="meter" style="margin-top:3px"><i style="width:${m.ok_rate}%;${m.ok_rate < 80 ? "background:var(--warn)" : ""}"></i></div></td>
    <td>${m.avg_s} s</td><td>${num(m.tin + m.tout)}</td><td>${m.cost ? money(m.cost) : "–"}</td><td class="muted small">${ago(m.last)}</td></tr>`).join("") + (u.models.length ? "" : `<tr><td colspan="7" class="muted">${t("Noch keine Aufrufe.")}</td></tr>`);
  $("budgetForm").innerHTML = fields("budget.") + `<p class="small muted">${t("Preise ($ pro 1 Mio. Tokens rein/raus) kannst du unter „Alle Einstellungen“ → JSON → budget.prices anpassen.")}</p>`;
  $("counts").innerHTML = [["message-square", t("Gespräche"), "sessions"], ["message-circle-more", t("Nachrichten"), "messages"], ["book-open", t("Skills"), "skills"], ["users", t("Agenten"), "agents"], ["alarm-clock", t("Zeitplan"), "jobs"], ["wrench", t("Werkzeuge"), "tools"]]
    .map(([i, l, k]) => kpi(i, l, num(s.counts[k]))).join("");
  $("logs").innerHTML = s.logs.map((l) => `<div><span style="color:${l.level === "error" ? "var(--bad)" : l.level === "warn" ? "var(--warn)" : "var(--muted)"};white-space:nowrap">${fmtTime(l.ts)}</span><span style="flex:1;white-space:pre-wrap">${esc(l.msg)}</span></div>`).join("");
}

// ================================================================ STÄRKE
const STR_INFO = { schnell: [t("Schnell"), "zap", t("Flott & sparsam – ohne Plan und Prüfer. Für Fragen und Kleinkram.")], medium: [t("Medium"), "gauge", t("Plant größere Aufgaben und prüft jeden Schritt.")],
  stark: [t("Stark"), "flame", t("Gründlich: Plan, Prüfer, Schlusskontrolle. Empfohlen.")], ultra: [t("Ultra"), "rocket", t("Alles an: Rat der Modelle, Doppelprüfung, mehr Zeit. Langsamer.")],
  eigene: [t("Eigene"), "sliders-horizontal", t("Genau deine Booster-Einstellungen von unten.")] };
let STRENGTH_CUR = null;
function curStrength() { return STRENGTH_CUR || get("boost.strength") || "stark"; }
async function setStrength(v, quiet) {
  STRENGTH_CUR = v; await setSetting("boost.strength", v); drawStrength();
  if (!quiet) toast(t("Stärke: {name} – {text}", { name: STR_INFO[v][0], text: STR_INFO[v][2] }));
  if ($("p-regler").classList.contains("on")) renderRegler();
}
function drawStrength() {
  if (!S) return;
  drawAccPill();
  const v = curStrength(), [l, i] = STR_INFO[v] || STR_INFO.stark;
  if ($("strengthPill")) $("strengthPill").innerHTML = `${ic(i)} ${l}`;
  if ($("strengthPop")) $("strengthPop").innerHTML = `<div class="small muted" style="padding:6px 10px">${t("Wie gründlich soll Flexano arbeiten?")}</div>` + Object.entries(STR_INFO).map(([k, [lab, icn, d]]) =>
    `<div class="opt ${k === v ? "on" : ""}" onclick="setStrength('${k}');closePops()">${ic(icn)}<div><b>${lab}</b><small>${d}</small></div></div>`).join("");
  if ($("reglerPop")) $("reglerPop").innerHTML = `<div class="small muted" style="padding:6px 10px">${t("Welche KI-Modelle?")}</div>` + LEVEL_INFO.map(([n, lt, d]) =>
    `<div class="opt ${+n === +get("regler.level") ? "on" : ""}" onclick="setLevel(${n});closePops()">${ic(["leaf", "shield-check", "crown", "gem"][n])}<div><b>${n} · ${lt}</b><small>${d}</small></div></div>`).join("");
  if ($("reglerPill")) { const n = +get("regler.level"); $("reglerPill").innerHTML = `${ic(["leaf", "shield-check", "crown", "gem"][n])} ${LEVEL_INFO[n][1]}`; }
}
function togglePop(id, ev) { ev?.stopPropagation(); const p = $(id), open = !p.classList.contains("open"); closePops(); if (open) { drawStrength(); p.classList.add("open"); } }
function closePops() { document.querySelectorAll(".pop.open").forEach((p) => p.classList.remove("open")); }
document.addEventListener("click", (e) => { if (!e.target.closest(".pop")) closePops(); });

// ================================================================ AUSSEHEN
const SWATCH = [["Flexano", "#1fb3cf", "#2f6f95"], [t("Indigo"), "#6366f1", "#a855f7"], [t("Ozean"), "#0ea5e9", "#6366f1"], [t("Smaragd"), "#10b981", "#06b6d4"], [t("Sonnenuntergang"), "#f97316", "#ec4899"],
  [t("Beere"), "#db2777", "#9333ea"], [t("Gold"), "#d97706", "#eab308"], [t("Graphit"), "#475569", "#64748b"], [t("Rot"), "#dc2626", "#f97316"]];
let LOOKT = null;
function lookSet(k, v, reload) {
  applyLook({ [k]: v }); LOOKT = LOOKT && typeof LOOKT === "object" ? LOOKT : {}; clearTimeout(LOOKT[k]);
  LOOKT[k] = setTimeout(() => setSetting("appearance." + k, v).catch(() => {}), 250);  // je Einstellung eigener Timer
  if (k === "theme" || k === "place") { try { localStorage.setItem("flexano-theme", ""); } catch (e) {} if (LOOK.theme === "sonne") loadSun(true).then(() => drawLook()); }
  if (k === "sidebar") toggleSidebar(v === "compact");
  if (reload) setTimeout(() => location.reload(), 400); else drawLook();
}
function drawLook() {
  const L = LOOK;
  const seg = (id, val) => document.querySelectorAll(`#${id} button`).forEach((b) => b.classList.toggle("on", b.dataset.v === String(val)));
  seg("lkTheme", L.theme || "auto"); drawThemeOpts(); seg("lkSimple", String(L.simple !== false)); seg("lkDen", L.density || "normal"); seg("lkIc", L.icons || "lines"); seg("lkSide", L.sidebar || "full");
  $("lkSw").innerHTML = SWATCH.map(([n, a, b]) => `<button title="${n}" class="${L.accent === a ? "on" : ""}" style="background:linear-gradient(135deg,${a},${b})" onclick="lookSet('accent','${a}');lookSet('accent2','${b}')"></button>`).join("");
  $("lkA1").value = L.accent || "#6366f1"; $("lkA2").value = L.accent2 || "#a855f7";
  $("lkR").value = L.radius ?? 18; $("lkRv").textContent = `${L.radius ?? 18} px · ${(L.radius ?? 18) < 4 ? t("eckig") : (L.radius ?? 18) < 12 ? t("leicht rund") : (L.radius ?? 18) < 22 ? t("rund") : t("sehr rund")}`;
  $("lkF").value = L.font_size || 14; $("lkFv").textContent = (L.font_size || 14) + " px"; $("lkFont").value = L.font || "Inter";
  $("lkGlass").checked = L.glass !== false; $("lkAnim").checked = L.animations !== false;
}
function loadLook() { drawLook(); }
(function wireLook() {
  document.querySelectorAll("#lkSimple button").forEach((b) => (b.onclick = (e) => { e.preventDefault(); setSimple(b.dataset.v === "true"); drawLook(); }));
  const segs = { lkTheme: "theme", lkDen: "density", lkIc: "icons", lkSide: "sidebar" };
  Object.entries(segs).forEach(([id, k]) => document.querySelectorAll(`#${id} button`).forEach((b) => (b.onclick = (e) => { e.preventDefault(); lookSet(k, b.dataset.v, k === "icons"); })));
  $("lkR").oninput = (e) => lookSet("radius", +e.target.value); $("lkF").oninput = (e) => lookSet("font_size", +e.target.value);
  $("lkFont").onchange = (e) => lookSet("font", e.target.value); $("lkA1").oninput = (e) => lookSet("accent", e.target.value); $("lkA2").oninput = (e) => lookSet("accent2", e.target.value);
  $("lkGlass").onchange = (e) => lookSet("glass", e.target.checked); $("lkAnim").onchange = (e) => lookSet("animations", e.target.checked);
})();
async function lookReset() {
  const d = { theme: "auto", accent: "#1fb3cf", accent2: "#2f6f95", radius: 18, density: "normal", font_size: 14, icons: "lines", sidebar: "full", animations: true, glass: true, font: "Inter" };
  await setSetting("appearance", d); try { localStorage.removeItem("flexano-theme"); localStorage.removeItem("flexano-compact"); } catch (e) {}
  location.reload();
}

// ================================================================ TRESOR
const VKIND = { passwort: [t("Passwort"), "lock-keyhole"], apikey: [t("API-Key / Token"), "key-round"], login: [t("Benutzername"), "user"], sonstiges: [t("Sonstiges"), "shield-check"] };
async function loadVault() {
  const l = await api("GET", "/api/vault");
  $("vaultList").innerHTML = l.map((x) => `<div class="row between" style="padding:10px 0;border-bottom:1px solid var(--line);flex-wrap:nowrap">
    <span class="row" style="gap:10px;flex-wrap:nowrap;min-width:0"><span class="kic" style="width:36px;height:36px;border-radius:10px;display:grid;place-items:center;background:var(--acc-soft);color:var(--accent);flex-shrink:0">${ic((VKIND[x.kind] || VKIND.sonstiges)[1])}</span>
      <span style="min-width:0"><b>${esc(x.name)}</b><div class="small muted">${esc((VKIND[x.kind] || [x.kind])[0])} · ${x.used ? t("{n}× benutzt, zuletzt {wann}", { n: x.used, wann: ago(x.last_used) }) : t("noch nie benutzt")}${x.note ? " · " + esc(x.note) : ""} · ${(x.domains || []).length ? "🔒 " + t("nur für {d}", { d: esc(x.domains.join(", ")) }) : t("überall (mit Nachfrage)")}</div>
      <code class="small" style="cursor:pointer" title="${t("Kopieren")}" onclick="navigator.clipboard.writeText(this.textContent);toast(${esc(JSON.stringify(t("Platzhalter kopiert")))})">{{tresor:${esc(x.name)}}}</code></span></span>
    <span class="row" style="flex-wrap:nowrap"><button class="btn sm" onclick="vaultReplace('${esc(x.name)}','${x.kind}')">${t("Ersetzen")}</button><button class="btn sm bad" onclick="vaultDel('${x.id}','${esc(x.name)}')">${ic("trash-2", "ic sm")}</button></span></div>`).join("")
    || `<p class="muted small">${t("Noch leer. Leg links etwas ab – oder Flexano fragt dich im Chat danach, wenn es etwas braucht.")}</p>`;
}
async function vaultSave() {
  const name = $("vName").value.trim(), value = $("vVal").value;
  if (!name || !value) return toast(t("Bitte Name und Wert eingeben."));
  await api("POST", "/api/vault", { name, value, kind: $("vKind").value, note: $("vNote").value, domains: $("vDomains").value });
  $("vVal").value = ""; $("vName").value = ""; $("vNote").value = ""; $("vDomains").value = ""; toast("🔐 " + t("Sicher gespeichert")); loadVault();
}
function vaultReplace(n, k) { $("vName").value = n; $("vKind").value = k; $("vDomains").value = ""; $("vVal").focus(); toast(t("Neuen Wert eingeben und speichern")); }
async function vaultDel(id, n) { if (!await fxConfirm(t("„{name}“ aus dem Tresor löschen?", { name: n }), { danger: true, ok: t("Ja") })) return; await api("DELETE", "/api/vault/" + id); loadVault(); }

// ================================================================ KALENDER
const CAL_COL = { termin: "#6366f1", erinnerung: "#f59e0b", urlaub: "#22c55e", fokus: "#a855f7", geburtstag: "#ec4899", aufgabe: "#06b6d4", automatik: "#64748b" };
let CAL_D = new Date(), CAL_V = "month", CAL_DATA = { events: [], jobs: [] }, CAL_SEL = null;
document.querySelectorAll("#calView button").forEach((b) => (b.onclick = () => { CAL_V = b.dataset.v; document.querySelectorAll("#calView button").forEach((x) => x.classList.toggle("on", x === b)); loadCalendar(); }));
function calRange() {
  const d = new Date(CAL_D);
  if (CAL_V === "week") { const s = new Date(d); s.setDate(d.getDate() - ((d.getDay() + 6) % 7)); s.setHours(0, 0, 0, 0); const e = new Date(s); e.setDate(s.getDate() + 7); return [s, e]; }
  if (CAL_V === "list") { const s = new Date(); s.setHours(0, 0, 0, 0); const e = new Date(s); e.setDate(s.getDate() + 60); return [s, e]; }
  const s = new Date(d.getFullYear(), d.getMonth(), 1); s.setDate(1 - ((s.getDay() + 6) % 7)); const e = new Date(s); e.setDate(s.getDate() + 42); return [s, e];
}
function calMove(n) { if (CAL_V === "week") CAL_D.setDate(CAL_D.getDate() + 7 * n); else CAL_D.setMonth(CAL_D.getMonth() + n, 1); loadCalendar(); }
function calToday() { CAL_D = new Date(); loadCalendar(); }
async function loadCalendar() {
  const [s, e] = calRange();
  CAL_DATA = await api("GET", `/api/calendar?start=${s / 1000}&end=${e / 1000}`);
  $("calTitle").textContent = CAL_V === "list" ? t("Die nächsten 60 Tage") : CAL_V === "week" ? t("Woche ab {datum}", { datum: s.toLocaleDateString(LOC, { day: "numeric", month: "long" }) }) : CAL_D.toLocaleDateString(LOC, { month: "long", year: "numeric" });
  const all = [...CAL_DATA.events, ...CAL_DATA.jobs].sort((a, b) => a.start - b.start);
  const dayKey = (t) => new Date(t * 1000).toDateString();
  const evHtml = (x, short) => `<div class="cev" style="--c:${CAL_COL[x.kind] || "var(--accent)"}" onclick="event.stopPropagation();${x.job ? "show('auto')" : `calEdit('${x.id}')`}" title="${esc(x.title)}">${x.all_day ? "" : `<span class="t">${new Date(x.start * 1000).toLocaleTimeString(LOC, { hour: "2-digit", minute: "2-digit" })}</span>`}${x.kind === "automatik" ? ic("zap", "ic sm") : ""}${esc(x.title)}${short ? "" : x.pause_auto ? " · " + t("Automatik pausiert") : ""}</div>`;
  if (CAL_V === "list") {
    const days = {}; all.forEach((x) => (days[dayKey(x.start)] = days[dayKey(x.start)] || []).push(x));
    $("calGrid").innerHTML = Object.entries(days).map(([d, xs]) => `<div class="clday"><b>${new Date(d).toLocaleDateString(LOC, { weekday: "long", day: "numeric", month: "long" })}</b>${xs.map((x) => evHtml(x)).join("")}</div>`).join("") || `<p class="muted">${t("Nichts geplant.")}</p>`;
  } else {
    const cells = [], n = CAL_V === "week" ? 7 : 42, today = new Date().toDateString();
    for (let i = 0; i < n; i++) {
      const d = new Date(s); d.setDate(s.getDate() + i);
      const xs = all.filter((x) => x.start * 1000 < d.getTime() + 864e5 && (x.end || x.start) * 1000 >= d.getTime() && (x.all_day || dayKey(x.start) === d.toDateString()));
      const out = CAL_V === "month" && d.getMonth() !== CAL_D.getMonth();
      cells.push(`<div class="cday ${out ? "out" : ""} ${d.toDateString() === today ? "today" : ""}" onclick="calEdit(null,'${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}')">
        <div class="dn">${d.getDate()}${CAL_V === "week" ? " · " + d.toLocaleDateString(LOC, { weekday: "short" }) : ""}</div>${xs.slice(0, CAL_V === "week" ? 12 : 4).map((x) => evHtml(x, true)).join("")}${xs.length > 4 && CAL_V === "month" ? `<div class="small muted">${t("+{n} mehr", { n: xs.length - 4 })}</div>` : ""}</div>`);
    }
    $("calGrid").innerHTML = `<div class="cgrid ${CAL_V}">${[1, 2, 3, 4, 5, 6, 7].map((d) => new Date(2024, 0, d).toLocaleDateString(LOC, { weekday: "short" })).map((w) => `<div class="wd">${w}</div>`).join("")}${cells.join("")}</div>`;
  }
  if (!CAL_SEL) calSide();
}
function calSide() {
  const now = Date.now() / 1000, up = [...CAL_DATA.events, ...CAL_DATA.jobs].filter((x) => x.end >= now).sort((a, b) => a.start - b.start).slice(0, 8);
  $("calSide").innerHTML = `<div class="panelhead"><b><span class="hic">${ic("clock")}</span>${t("Demnächst")}</b></div>` + (up.map((x) => `<div style="padding:7px 0;border-bottom:1px solid var(--line);cursor:pointer" onclick="${x.job ? "show('auto')" : `calEdit('${x.id}')`}">
    <div class="row" style="gap:8px"><span class="dot" style="background:${CAL_COL[x.kind] || "var(--accent)"}"></span><b class="small">${esc(x.title)}</b></div><div class="small muted" style="margin-left:16px">${fmtTime(x.start)}${x.kind === "automatik" ? " · " + t("Automatik") : ""}</div></div>`).join("") || `<p class="small muted">${t("Nichts geplant.")}</p>`)
    + `<div class="legend" style="margin-top:14px">${Object.entries(CAL_COL).map(([k, c]) => `<span><i style="background:${c}"></i>${k === "automatik" ? t("Automatik") : CAL_DATA.kinds?.[k] || k}</span>`).join("")}</div>
    <p class="small muted">${t("Tipp: Sag Flexano einfach im Chat „Trag mir Freitag 14 Uhr Zahnarzt ein“.")}</p>`;
}
function calEdit(id, day) {
  const e = id ? CAL_DATA.events.find((x) => x.id === id) : null; CAL_SEL = id || "neu";
  const dt = (t) => { const d = new Date(t * 1000); return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}T${String(d.getHours()).padStart(2, "0")}:${String(d.getMinutes()).padStart(2, "0")}`; };
  const st = e ? dt(e.start) : `${day || fxIso(new Date())}T${String(Math.min(20, new Date().getHours() + 1)).padStart(2, "0")}:00`;
  const en = e ? dt(e.end) : st.slice(0, 11) + String(Math.min(23, +st.slice(11, 13) + 1)).padStart(2, "0") + ":00";
  $("calSide").innerHTML = `<div class="panelhead"><b><span class="hic">${ic(e ? "pencil" : "plus")}</span>${e ? t("Eintrag bearbeiten") : t("Neuer Eintrag")}</b><button class="btn sm ghost" onclick="CAL_SEL=null;calSide()">${ic("x", "ic sm")}</button></div>
    <label class="f"><span>${t("Titel")}</span><input type="text" id="ceT" value="${esc(e?.title || "")}" placeholder="${t("z. B. Zahnarzt")}"></label>
    <label class="f"><span>${t("Art")}</span><select id="ceK">${Object.entries(CAL_DATA.kinds || {}).map(([k, l]) => `<option value="${k}" ${k === (e?.kind || "termin") ? "selected" : ""}>${l}</option>`).join("")}</select></label>
    <label class="row small" style="margin:6px 0 10px"><span class="switch"><input type="checkbox" id="ceA" ${e?.all_day ? "checked" : ""}><i></i></span> ${t("ganztägig")}</label>
    <label class="f"><span>${t("Beginn")}</span><input type="datetime-local" id="ceS" value="${st}"></label>
    <label class="f"><span>${t("Ende")}</span><input type="datetime-local" id="ceE" value="${en}"></label>
    <div class="grid2" style="gap:8px"><label class="f"><span>${t("Erinnern (Min. vorher)")}</span><input type="number" id="ceR" value="${e?.remind_min ?? 15}"></label>
      <label class="f"><span>${t("Wiederholen")}</span><select id="ceW">${[["", t("nie")], ["daily", t("täglich")], ["weekly", t("wöchentlich")], ["monthly", t("monatlich")], ["yearly", t("jährlich")]].map(([v, l]) => `<option value="${v}" ${v === (e?.repeat || "") ? "selected" : ""}>${l}</option>`).join("")}</select></label></div>
    <label class="row small" style="margin:4px 0 10px"><span class="switch"><input type="checkbox" id="ceP" ${e?.pause_auto ? "checked" : ""}><i></i></span> ${t("Automatik pausieren (z. B. Urlaub)")}</label>
    <label class="f"><span>${t("Notizen")}</span><textarea id="ceN" rows="3" style="font-family:var(--font)">${esc(e?.notes || "")}</textarea></label>
    <div class="row"><button class="btn pri" onclick="calSave('${e?.id || ""}')">${ic("check", "ic sm")} ${t("Speichern")}</button>${e ? `<button class="btn bad" onclick="calDel('${e.id}')">${ic("trash-2", "ic sm")} ${t("Löschen")}</button>` : ""}</div>
    ${e?.source === "flexano" ? `<p class="small muted">${t("Von Flexano eingetragen.")}</p>` : ""}`;
  setTimeout(() => $("ceT").focus(), 30);
}
async function calSave(id) {
  const a = $("ceA").checked;
  const body = { id: id || undefined, title: $("ceT").value || t("Termin"), kind: $("ceK").value, all_day: a, start: a ? $("ceS").value.slice(0, 10) : $("ceS").value.replace("T", " "),
    end: a ? $("ceE").value.slice(0, 10) + " 23:59" : $("ceE").value.replace("T", " "), remind_min: +$("ceR").value, repeat: $("ceW").value, pause_auto: $("ceP").checked, notes: $("ceN").value };
  try { await api("POST", "/api/calendar", body); toast("📅 " + t("Gespeichert")); CAL_SEL = null; loadCalendar(); } catch (e) {}
}
async function calDel(id) { if (!await fxConfirm(t("Eintrag löschen?"), { danger: true, ok: t("Ja") })) return; await api("DELETE", "/api/calendar/" + id); CAL_SEL = null; loadCalendar(); }

// ================================================================ MODELLE: Nutzung an der Seite
let MUSAGE = null;
async function modelsTop() {
  let top = $("modelsTop");
  if (!top) { top = document.createElement("div"); top.id = "modelsTop"; top.className = "card hl"; $("provList").parentElement.insertBefore(top, $("provFilter").parentElement); }
  try { MUSAGE = await api("GET", "/api/usage?days=30"); } catch (e) { MUSAGE = null; }
  const lv = +get("regler.level"), st = curStrength(), tt = MUSAGE?.totals || {};
  top.innerHTML = `<div class="row between" style="align-items:flex-start;gap:18px">
    <div><div class="small muted" style="font-weight:700;margin-bottom:6px">${t("REGLER – welche KI?")}</div><div class="seg">${LEVEL_INFO.map(([n, l]) => `<button class="${+n === lv ? "on" : ""}" onclick="setLevel(${n}).then(modelsTop)">${ic(["leaf", "shield-check", "crown", "gem"][n], "ic sm")} ${l}</button>`).join("")}</div></div>
    <div><div class="small muted" style="font-weight:700;margin-bottom:6px">${t("STÄRKE – wie gründlich?")}</div><div class="seg">${Object.entries(STR_INFO).filter(([k]) => k !== "eigene").map(([k, [l, i]]) => `<button class="${k === st ? "on" : ""}" onclick="setStrength('${k}').then(modelsTop)">${ic(i, "ic sm")} ${l}</button>`).join("")}</div></div>
    <div class="row" style="gap:18px"><div><div class="small muted">${t("30 Tage")}</div><b style="font-size:18px">${num(tt.calls)}</b> <span class="small muted">${t("Aufrufe")}</span></div><button class="btn sm" onclick="show('stats')">${ic("chart-column", "ic sm")} ${t("Details")}</button></div></div>`;
}
function provUsage(k) {
  if (!MUSAGE) return "";
  const keys = MUSAGE.keys.filter((x) => x.provider === k), ms = MUSAGE.models.filter((m) => m.provider === k);
  if (!keys.length) return "";
  const calls = keys.reduce((a, x) => a + x.calls, 0), tok = keys.reduce((a, x) => a + x.tokens, 0), lim = keys.reduce((a, x) => a + x.limits, 0), cost = keys.reduce((a, x) => a + x.cost, 0);
  return `<div class="pusage"><div class="row small" style="gap:12px"><b>${t("{n} Aufrufe", { n: num(calls) })}</b><span class="muted">${t("{n} Tokens", { n: num(tok) })}</span>${cost ? `<span>${money(cost)}</span>` : '<span class="muted">0 €</span>'}${lim ? `<span style="color:var(--warn)">${t("{n}× Limit", { n: lim })}</span>` : ""}<span class="muted">· ${t("30 Tage")}</span></div>
    ${keys.length > 1 ? keys.map((x) => `<div class="row small" style="gap:8px;margin-top:4px"><span class="mono muted" style="width:46px">${t("Key {n}", { n: x.key_no })}</span><div class="meter" style="flex:1;margin:0"><i style="width:${(x.calls / Math.max(1, calls)) * 100}%"></i></div><span class="muted" style="width:70px;text-align:right">${num(x.calls)}</span></div>`).join("") : ""}
    ${ms.slice(0, 3).map((m) => `<div class="row between small" style="margin-top:4px"><span class="muted" style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap;max-width:70%">${esc(prettyModel(m.model).split(" · ")[0])}</span><span>${num(m.calls)} · ${m.ok_rate} %</span></div>`).join("")}</div>`;
}
