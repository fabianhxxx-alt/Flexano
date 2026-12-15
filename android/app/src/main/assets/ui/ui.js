// Gemeinsame Helfer der App-Seiten
const $ = (id) => document.getElementById(id);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
const EN = !/^de/i.test(navigator.language || "de");
// Übersetzung: deutscher Text ist der Schlüssel; Englisch steht in EN_TEXT der jeweiligen Seite bzw. hier
const EN_COMMON = {};
function t(s) { return EN ? ((window.EN_TEXT || {})[s] || EN_COMMON[s] || s) : s; }
function translatePage() {
  if (!EN) return;
  document.documentElement.lang = "en";
  document.querySelectorAll("[data-t]").forEach((el) => { el.innerHTML = t(el.innerHTML.trim()); });
  document.querySelectorAll("[data-tp]").forEach((el) => { el.placeholder = t(el.placeholder); });
}
const LOGO = `<svg viewBox="100 76 370 365" width="62%" height="62%"><path d="M120 172 V416 H202 V292 H304 L330 222 H202 V172 Z" fill="#fff"/><path d="M120 96 H372 L344 172 H120 Z" fill="#fff"/><circle cx="386" cy="356" r="64" fill="#2bc8e0"/></svg>`;
document.addEventListener("DOMContentLoaded", () => { document.querySelectorAll(".logo").forEach((l) => (l.innerHTML = LOGO)); translatePage(); });
const app = window.App || null;
function msg(id, kind, text) { const m = $(id); if (!m) return; m.className = "msg " + kind; m.textContent = text; m.classList.toggle("hide", !text); }
