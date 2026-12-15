// Flexano Dashboard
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

// ================================================================ UI-BAUKASTEN: eigene Dropdowns & Dialoge
// Regel: KEINE System-Dropdowns und KEINE System-Dialoge (confirm/prompt/alert). Die sehen je nach Betriebssystem
// eckig/anders aus. Jedes <select> wird automatisch durch ein Flexano-Dropdown ersetzt (Wert & Ereignisse bleiben gleich).
const FX_CHEV = `<svg class="fxchev" viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="m6 9 6 6 6-6"/></svg>`;
let FX_OPEN = null;
function fxClose() { if (FX_OPEN) { FX_OPEN.pop.remove(); FX_OPEN.btn.classList.remove("open"); FX_OPEN.btn.setAttribute("aria-expanded", "false"); FX_OPEN = null; } }
function fxSync(sel) {
  const b = sel._fxBtn; if (!b) return;
  const o = sel.options[sel.selectedIndex];
  b.innerHTML = `<span class="fxlbl">${esc(o ? o.text : "")}</span>${FX_CHEV}`;
  b.disabled = sel.disabled;
  b.classList.toggle("hide", sel.classList.contains("hide"));
  b.title = sel.title || (o ? o.text : "");
}
function fxEnhance(sel) {
  if (sel._fxBtn || sel.multiple || sel.size > 1 || sel.closest(".fx-native")) return;
  const b = document.createElement("button");
  b.type = "button"; b.className = "fxsel"; b.dataset.for = sel.id || "";
  b.setAttribute("aria-haspopup", "listbox"); b.setAttribute("aria-expanded", "false");
  const st = sel.getAttribute("style"); if (st) b.setAttribute("style", st.replace(/display\s*:[^;]+;?/g, ""));
  sel._fxBtn = b; sel.classList.add("fx-hidden"); sel.after(b); fxSync(sel);
  b.addEventListener("click", (e) => { e.stopPropagation(); if (FX_OPEN && FX_OPEN.sel === sel) fxClose(); else fxOpen(sel); });
  b.addEventListener("keydown", (e) => { if (["ArrowDown", "ArrowUp", "Enter", " "].includes(e.key)) { e.preventDefault(); if (!FX_OPEN) fxOpen(sel); } });
  sel.addEventListener("change", () => fxSync(sel));
  new MutationObserver(() => fxSync(sel)).observe(sel, { childList: true, subtree: true, characterData: true, attributes: true, attributeFilter: ["disabled", "class", "title"] });
}
function fxOpen(sel) {
  fxClose(); closePops?.();
  const b = sel._fxBtn, r = b.getBoundingClientRect();
  const pop = document.createElement("div"); pop.className = "fxpop"; pop.setAttribute("role", "listbox");
  let html = "", i = 0;
  for (const el of sel.children) {
    if (el.tagName === "OPTGROUP") { html += `<div class="fxgrp">${esc(el.label)}</div>`; for (const o of el.children) html += fxOpt(o, i++, sel); }
    else html += fxOpt(el, i++, sel);
  }
  pop.innerHTML = html || `<div class="fxgrp">${t("Keine Auswahl")}</div>`;
  document.body.appendChild(pop);
  const w = Math.max(r.width, Math.min(320, pop.scrollWidth + 8));
  pop.style.minWidth = w + "px";
  const below = innerHeight - r.bottom - 12, above = r.top - 12, h = Math.min(pop.scrollHeight, 340);
  const up = below < h && above > below;
  pop.style.maxHeight = Math.max(120, Math.min(340, up ? above : below)) + "px";
  pop.style.left = Math.max(8, Math.min(r.left, innerWidth - w - 8)) + "px";
  pop.style.top = up ? "" : (r.bottom + 6) + "px"; pop.style.bottom = up ? (innerHeight - r.top + 6) + "px" : "";
  b.classList.add("open"); b.setAttribute("aria-expanded", "true");
  FX_OPEN = { sel, btn: b, pop, idx: sel.selectedIndex };
  pop.addEventListener("click", (e) => { const it = e.target.closest(".fxopt"); if (it && !it.classList.contains("dis")) fxPick(sel, +it.dataset.i); e.stopPropagation(); });
  const cur = pop.querySelector(".fxopt.sel"); if (cur) cur.scrollIntoView({ block: "nearest" });
}
function fxOpt(o, i, sel) {
  return `<div class="fxopt${i === sel.selectedIndex ? " sel" : ""}${o.disabled ? " dis" : ""}" role="option" data-i="${i}">${esc(o.text)}</div>`;
}
function fxPick(sel, i) {
  fxClose();
  if (i < 0 || i >= sel.options.length || sel.options[i].disabled) return;
  const changed = sel.selectedIndex !== i;
  sel.selectedIndex = i; fxSync(sel); sel._fxBtn.focus();
  if (changed) { sel.dispatchEvent(new Event("input", { bubbles: true })); sel.dispatchEvent(new Event("change", { bubbles: true })); }
}
document.addEventListener("keydown", (e) => {
  if (!FX_OPEN) return;
  if (FX_OPEN.key) return FX_OPEN.key(e);
  const { sel, pop } = FX_OPEN, opts = [...pop.querySelectorAll(".fxopt:not(.dis)")];
  let k = opts.findIndex((o) => o.classList.contains("hl")); if (k < 0) k = opts.findIndex((o) => o.classList.contains("sel"));
  if (e.key === "Escape") { e.preventDefault(); fxClose(); sel._fxBtn.focus(); return; }
  if (e.key === "ArrowDown" || e.key === "ArrowUp") {
    e.preventDefault(); k = Math.max(0, Math.min(opts.length - 1, k + (e.key === "ArrowDown" ? 1 : -1)));
    opts.forEach((o) => o.classList.remove("hl")); if (opts[k]) { opts[k].classList.add("hl"); opts[k].scrollIntoView({ block: "nearest" }); } return;
  }
  if (e.key === "Enter" || e.key === "Tab") { if (opts[k]) { e.preventDefault(); fxPick(sel, +opts[k].dataset.i); } else fxClose(); }
}, true);
document.addEventListener("click", (e) => { if (FX_OPEN && !e.target.closest(".fxpop")) fxClose(); });
addEventListener("resize", fxClose);
document.addEventListener("scroll", (e) => { if (FX_OPEN && !e.target.closest?.(".fxpop")) fxClose(); }, true);
// Wert per Code gesetzt (sel.value = …) → Anzeige mitziehen
for (const prop of ["value", "selectedIndex"]) {
  const d = Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype, prop);
  Object.defineProperty(HTMLSelectElement.prototype, prop, { configurable: true, enumerable: d.enumerable, get() { return d.get.call(this); },
    set(v) { d.set.call(this, v); if (this._fxBtn) fxSync(this); } });
}

// ---------------- Datum & Uhrzeit (statt System-Kalender) – Wert bleibt im <input> (YYYY-MM-DD / HH:MM / YYYY-MM-DDTHH:MM)
const FX_DATE_TYPES = ["date", "time", "datetime-local"];
const fxLang = () => document.documentElement.lang || navigator.language || "de";
const fxPad = (n) => String(n).padStart(2, "0");
const fxIso = (d) => `${d.getFullYear()}-${fxPad(d.getMonth() + 1)}-${fxPad(d.getDate())}`;
function fxParse(inp) {
  const v = inp.value || "", k = inp._fxKind;
  let d = null, hm = null;
  const md = /^(\d{4})-(\d{2})-(\d{2})/.exec(v), mt = /(\d{2}):(\d{2})/.exec(k === "date" ? "" : v);
  if (md) d = new Date(+md[1], +md[2] - 1, +md[3]);
  if (mt) hm = [+mt[1], +mt[2]];
  return { d, hm };
}
function fxDateLabel(inp) {
  const { d, hm } = fxParse(inp), k = inp._fxKind;
  const ds = d ? d.toLocaleDateString(fxLang(), { weekday: "short", day: "2-digit", month: "2-digit", year: "numeric" }) : "";
  const ts = hm ? `${fxPad(hm[0])}:${fxPad(hm[1])}` : "";
  if (k === "date") return ds;
  if (k === "time") return ts;
  return ds && ts ? `${ds} · ${ts}` : ds || ts;
}
function fxDateSync(inp) {
  const b = inp._fxBtn; if (!b) return;
  const lbl = fxDateLabel(inp);
  const ph = inp.getAttribute("placeholder") || (inp._fxKind === "time" ? t("Uhrzeit wählen") : t("Datum wählen"));
  b.innerHTML = `${ic(inp._fxKind === "time" ? "clock" : "calendar", "ic sm fxdic")}<span class="fxlbl${lbl ? "" : " fxph"}">${esc(lbl || ph)}</span>${FX_CHEV}`;
  b.disabled = inp.disabled || inp.readOnly;
  b.classList.toggle("hide", inp.classList.contains("hide"));
  b.title = inp.title || lbl || ph;
}
function fxDateEnhance(inp) {
  if (inp._fxBtn || inp.closest(".fx-native") || !FX_DATE_TYPES.includes(inp.type)) return;
  inp._fxKind = inp.type;
  const b = document.createElement("button");
  b.type = "button"; b.className = "fxsel fxdate"; b.dataset.for = inp.id || "";
  b.setAttribute("aria-haspopup", "dialog"); b.setAttribute("aria-expanded", "false");
  const st = inp.getAttribute("style"); if (st) b.setAttribute("style", st.replace(/display\s*:[^;]+;?/g, ""));
  inp._fxBtn = b; inp.classList.add("fx-hidden"); inp.after(b); fxDateSync(inp);
  b.addEventListener("click", (e) => { e.stopPropagation(); if (FX_OPEN && FX_OPEN.sel === inp) fxClose(); else fxDateOpen(inp); });
  b.addEventListener("keydown", (e) => { if (["ArrowDown", "ArrowUp", "Enter", " "].includes(e.key)) { e.preventDefault(); if (!FX_OPEN) fxDateOpen(inp); } });
  inp.addEventListener("change", () => fxDateSync(inp));
  new MutationObserver(() => fxDateSync(inp)).observe(inp, { attributes: true, attributeFilter: ["disabled", "readonly", "class", "title", "value", "min", "max", "placeholder"] });
}
function fxDateSet(inp, d, hm, close) {
  const k = inp._fxKind, cur = fxParse(inp);
  d = d || cur.d || new Date();
  hm = hm || cur.hm || (k === "date" ? null : [new Date().getHours(), 0]);
  const v = k === "date" ? fxIso(d) : k === "time" ? `${fxPad(hm[0])}:${fxPad(hm[1])}` : `${fxIso(d)}T${fxPad(hm[0])}:${fxPad(hm[1])}`;
  const changed = inp.value !== v;
  inp.value = v; fxDateSync(inp);
  if (changed) { inp.dispatchEvent(new Event("input", { bubbles: true })); inp.dispatchEvent(new Event("change", { bubbles: true })); }
  if (close) { fxClose(); inp._fxBtn.focus(); } else if (FX_OPEN && FX_OPEN.sel === inp) fxDateRender();
}
function fxDateClear(inp) {
  const changed = !!inp.value; inp.value = ""; fxDateSync(inp); fxClose(); inp._fxBtn.focus();
  if (changed) { inp.dispatchEvent(new Event("input", { bubbles: true })); inp.dispatchEvent(new Event("change", { bubbles: true })); }
}
function fxInRange(inp, d) {
  const iso = fxIso(d), mn = (inp.min || "").slice(0, 10), mx = (inp.max || "").slice(0, 10);
  return !(mn && iso < mn) && !(mx && iso > mx);
}
function fxDateRender() {
  const o = FX_OPEN; if (!o || !o.cal) return;
  const inp = o.sel, k = inp._fxKind, { d, hm } = fxParse(inp), lang = fxLang();
  let html = "";
  if (k !== "time") {
    const v = o.view, first = new Date(v.getFullYear(), v.getMonth(), 1), shift = (first.getDay() + 6) % 7;
    const start = new Date(first); start.setDate(1 - shift);
    const today = fxIso(new Date()), sel = d ? fxIso(d) : "", hl = fxIso(o.hl);
    const wd = [...Array(7)].map((_, i) => new Date(2024, 0, 1 + i).toLocaleDateString(lang, { weekday: "short" }).replace(".", "").slice(0, 2));
    html += `<div class="fxcal-d"><div class="fxcal-h"><button type="button" class="fxnav" data-nav="-1" aria-label="${t("Voriger Monat")}">${ic("chevron-left", "ic sm")}</button>
      <b>${esc(v.toLocaleDateString(lang, { month: "long", year: "numeric" }))}</b>
      <button type="button" class="fxnav" data-nav="1" aria-label="${t("Nächster Monat")}">${ic("chevron-right", "ic sm")}</button></div>
      <div class="fxcal-g">${wd.map((w) => `<span class="fxwd">${esc(w)}</span>`).join("")}`;
    for (let i = 0; i < 42; i++) {
      const c = new Date(start); c.setDate(start.getDate() + i);
      const iso = fxIso(c), ok = fxInRange(inp, c);
      html += `<button type="button" class="fxday${c.getMonth() !== v.getMonth() ? " out" : ""}${iso === today ? " today" : ""}${iso === sel ? " sel" : ""}${iso === hl ? " hl" : ""}"
        data-d="${iso}"${ok ? "" : " disabled"}>${c.getDate()}</button>`;
    }
    html += `</div></div>`;
  }
  if (k !== "date") {
    const h = hm ? hm[0] : -1, m = hm ? hm[1] : -1;
    const mins = [...Array(12)].map((_, i) => i * 5); if (m >= 0 && !mins.includes(m)) { mins.push(m); mins.sort((a, b) => a - b); }
    html += `<div class="fxcal-t"><div class="fxcal-th">${t("Uhrzeit")}</div><div class="fxtcols">
      <div class="fxtcol" data-col="h">${[...Array(24)].map((_, i) => `<button type="button" class="fxtime${i === h ? " sel" : ""}" data-h="${i}">${fxPad(i)}</button>`).join("")}</div>
      <div class="fxtcol" data-col="m">${mins.map((i) => `<button type="button" class="fxtime${i === m ? " sel" : ""}" data-m="${i}">${fxPad(i)}</button>`).join("")}</div></div></div>`;
  }
  const foot = [`<button type="button" class="btn sm" data-act="now">${k === "time" ? t("Jetzt") : t("Heute")}</button>`];
  if (!inp.required) foot.push(`<button type="button" class="btn sm" data-act="clear">${t("Leeren")}</button>`);
  if (k === "datetime-local") foot.push(`<button type="button" class="btn sm pri" data-act="done">${t("Fertig")}</button>`);
  o.pop.innerHTML = `<div class="fxcal-body">${html}</div><div class="fxcal-f">${foot.join("")}</div>`;
  o.pop.querySelectorAll(".fxtcol").forEach((col) => { const s = col.querySelector(".sel"); if (s) col.scrollTop = s.offsetTop - col.clientHeight / 2 + s.offsetHeight / 2; });
}
function fxDateOpen(inp) {
  fxClose(); closePops?.();
  const b = inp._fxBtn, { d } = fxParse(inp), base = d || new Date();
  const pop = document.createElement("div"); pop.className = "fxpop fxcal fxcal-" + inp._fxKind; pop.setAttribute("role", "dialog");
  document.body.appendChild(pop);
  FX_OPEN = { sel: inp, btn: b, pop, cal: true, view: new Date(base.getFullYear(), base.getMonth(), 1), hl: new Date(base), key: fxDateKey };
  fxDateRender();
  const r = b.getBoundingClientRect(), w = pop.offsetWidth, h = pop.offsetHeight;
  const below = innerHeight - r.bottom - 12, above = r.top - 12, up = below < h && above > below;
  pop.style.left = Math.max(8, Math.min(r.left, innerWidth - w - 8)) + "px";
  pop.style.top = up ? "" : (r.bottom + 6) + "px"; pop.style.bottom = up ? (innerHeight - r.top + 6) + "px" : "";
  pop.style.maxHeight = Math.max(200, up ? above : below) + "px";
  b.classList.add("open"); b.setAttribute("aria-expanded", "true");
  pop.addEventListener("click", (e) => {
    e.stopPropagation();
    const o = FX_OPEN; if (!o || o.pop !== pop) return;
    const nav = e.target.closest("[data-nav]"), day = e.target.closest(".fxday"), tm = e.target.closest(".fxtime"), act = e.target.closest("[data-act]");
    if (nav) { o.view = new Date(o.view.getFullYear(), o.view.getMonth() + +nav.dataset.nav, 1); fxDateRender(); }
    else if (day && !day.disabled) { const [y, m, dd] = day.dataset.d.split("-").map(Number); o.hl = new Date(y, m - 1, dd); fxDateSet(inp, o.hl, null, inp._fxKind === "date"); }
    else if (tm) {
      const cur = fxParse(inp).hm || [new Date().getHours(), 0];
      if (tm.dataset.h !== undefined) fxDateSet(inp, null, [+tm.dataset.h, cur[1]], false);
      else fxDateSet(inp, null, [cur[0], +tm.dataset.m], inp._fxKind === "time");
    }
    else if (act) {
      const a = act.dataset.act, now = new Date();
      if (a === "now") { o.view = new Date(now.getFullYear(), now.getMonth(), 1); o.hl = now; fxDateSet(inp, now, inp._fxKind === "date" ? null : [now.getHours(), now.getMinutes()], inp._fxKind !== "datetime-local"); }
      else if (a === "clear") fxDateClear(inp);
      else { fxClose(); inp._fxBtn.focus(); }
    }
  });
}
function fxDateKey(e) {
  const o = FX_OPEN, inp = o.sel, k = inp._fxKind;
  if (e.key === "Escape") { e.preventDefault(); fxClose(); inp._fxBtn.focus(); return; }
  if (k === "time") {
    const cur = fxParse(inp).hm || [new Date().getHours(), 0];
    if (e.key === "ArrowUp" || e.key === "ArrowDown") {
      e.preventDefault(); let m = cur[0] * 60 + cur[1] + (e.key === "ArrowUp" ? 5 : -5); m = (m + 1440) % 1440;
      fxDateSet(inp, null, [Math.floor(m / 60), m - Math.floor(m / 60) * 60], false);
    } else if (e.key === "Enter") { e.preventDefault(); fxClose(); inp._fxBtn.focus(); }
    return;
  }
  const step = { ArrowLeft: -1, ArrowRight: 1, ArrowUp: -7, ArrowDown: 7 }[e.key];
  if (step || e.key === "PageUp" || e.key === "PageDown") {
    e.preventDefault();
    const h = new Date(o.hl);
    if (step) h.setDate(h.getDate() + step); else h.setMonth(h.getMonth() + (e.key === "PageDown" ? 1 : -1));
    o.hl = h; o.view = new Date(h.getFullYear(), h.getMonth(), 1); fxDateRender();
  } else if (e.key === "Enter" || e.key === " ") {
    e.preventDefault(); if (fxInRange(inp, o.hl)) fxDateSet(inp, o.hl, null, k === "date");
  }
}
{ // Wert per Code gesetzt (inp.value = …) → Anzeige mitziehen
  const d = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value");
  Object.defineProperty(HTMLInputElement.prototype, "value", { configurable: true, enumerable: d.enumerable, get() { return d.get.call(this); },
    set(v) { d.set.call(this, v); if (this._fxKind && this._fxBtn) fxDateSync(this); } });
}
function fxScan(root) {
  if (root.tagName === "SELECT") return fxEnhance(root);
  if (root.tagName === "INPUT") return fxDateEnhance(root);
  if (!root.querySelectorAll) return;
  root.querySelectorAll("select").forEach(fxEnhance);
  root.querySelectorAll('input[type="date"],input[type="time"],input[type="datetime-local"]').forEach(fxDateEnhance);
}
new MutationObserver((ms) => { for (const m of ms) for (const n of m.addedNodes) if (n.nodeType === 1) fxScan(n); }).observe(document.documentElement, { childList: true, subtree: true });
document.addEventListener("DOMContentLoaded", () => fxScan(document.body));
if (document.body) fxScan(document.body);

// ---------------- Dialoge (statt confirm / prompt)
function fxDialog({ text = "", title = "", input = null, ok = t("OK"), cancel = t("Abbrechen"), danger = false, choices = null }) {
  return new Promise((resolve) => {
    fxClose();
    const wrap = document.createElement("div"); wrap.className = "fxdlg-back";
    const btns = choices ? choices.map((c, i) => `<button class="btn ${i === 0 ? "pri" : ""}" data-v="${i}">${esc(c)}</button>`).join("")
      : `${cancel === null ? "" : `<button class="btn" data-v="no">${esc(cancel)}</button>`}<button class="btn pri ${danger ? "danger" : ""}" data-v="ok">${esc(ok)}</button>`;
    wrap.innerHTML = `<div class="fxdlg" role="dialog" aria-modal="true">${title ? `<b class="fxdlg-t">${esc(title)}</b>` : ""}
      <div class="fxdlg-x">${esc(text).replace(/\n/g, "<br>")}</div>${input !== null ? `<input type="text" class="fxdlg-in" value="${esc(input)}">` : ""}
      <div class="fxdlg-b">${btns}</div></div>`;
    document.body.appendChild(wrap);
    const inp = wrap.querySelector(".fxdlg-in");
    const done = (v) => { wrap.remove(); document.removeEventListener("keydown", key, true); resolve(v); };
    const key = (e) => {
      if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); done(choices ? null : input !== null ? null : false); }
      else if (e.key === "Enter" && !choices) { e.preventDefault(); e.stopPropagation(); done(input !== null ? inp.value : true); }
    };
    document.addEventListener("keydown", key, true);
    wrap.addEventListener("click", (e) => {
      if (e.target === wrap) return done(choices ? null : input !== null ? null : false);
      const b = e.target.closest("button[data-v]"); if (!b) return;
      const v = b.dataset.v;
      done(choices ? +v : v === "ok" ? (input !== null ? inp.value : true) : (input !== null ? null : false));
    });
    setTimeout(() => (inp || wrap.querySelector(".btn.pri")).focus(), 30);
    if (inp) inp.select();
  });
}
const fxConfirm = (text, o = {}) => fxDialog({ text, ...o });
const fxPrompt = (text, value = "", o = {}) => fxDialog({ text, input: value ?? "", ...o });
const fxChoose = (text, choices, o = {}) => fxDialog({ text, choices, ...o });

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
