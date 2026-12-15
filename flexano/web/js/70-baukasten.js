// Flexano Dashboard – Teil: UI-Baukasten: eigene Dropdowns, Datum/Uhrzeit, Dialoge
// Alle Teile werden in Reihenfolge (app.js, dann js/*.js nach Namen) zu EINEM Skript zusammengesetzt –
// gemeinsame Namen (S, $, t, api …) kommen aus app.js.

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
