// Small helpers shared by every view. Text always goes in through textContent (file contents are data).

export async function api(path, opts = {}) {
  try {
    const res = await fetch(path, {
      cache: "no-store",
      ...opts,
      headers: { ...(opts.headers || {}), ...(opts.method === "POST" ? { "X-FedGuard-Page": "1" } : {}) },
    });
    let data = null;
    try { data = await res.json(); } catch { data = null; }
    if (!res.ok) return { ok: false, status: res.status, data, error: (data && (data.message || data.error)) || `The page's server answered ${res.status}.` };
    if (data && data.error) return { ok: false, status: res.status, data, error: data.error };
    return { ok: true, status: res.status, data };
  } catch (err) {
    return { ok: false, status: 0, data: null, error: "The page's server is not answering. Is serve.py still running in its window?" };
  }
}

/** el("p", {class: "x"}, "text", child) - attributes, then children (strings become text nodes). */
export function el(tag, attrs = {}, ...children) {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v === null || v === undefined || v === false) continue;
    if (k === "class") node.className = v;
    else if (k === "text") node.textContent = v;
    else if (k.startsWith("on") && typeof v === "function") node.addEventListener(k.slice(2), v);
    else node.setAttribute(k, v === true ? "" : String(v));
  }
  append(node, children);
  return node;
}

function append(node, children) {
  for (const c of children.flat()) {
    if (c === null || c === undefined || c === false) continue;
    node.append(c instanceof Node ? c : document.createTextNode(String(c)));
  }
}

const SVGNS = "http://www.w3.org/2000/svg";
export function svg(tag, attrs = {}, ...children) {
  const node = document.createElementNS(SVGNS, tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v === null || v === undefined || v === false) continue;
    if (k === "text") node.textContent = v;
    else node.setAttribute(k, String(v));
  }
  for (const c of children.flat()) if (c) node.append(c instanceof Node ? c : document.createTextNode(String(c)));
  return node;
}

export function clear(node) { while (node.firstChild) node.removeChild(node.firstChild); return node; }

export const isNum = (v) => typeof v === "number" && Number.isFinite(v);

/** A number from a file, shown with fixed decimals; a missing value is a visible dash, never a guess. */
export function fmt(v, d = 3) { return isNum(v) ? v.toFixed(d) : "n/a"; }
export function fmtInt(v) { return isNum(v) ? Math.round(v).toLocaleString("en-GB") : "n/a"; }
export function fmtPct(v, d = 0) { return isNum(v) ? `${(v * 100).toFixed(d)}%` : "n/a"; }
export function fmtEps(e) {
  if (e === null || e === undefined || e === "inf") return "no DP";
  if (Array.isArray(e)) return `ε ${e.map((x) => +x).join(", ")} in turn`;
  return `ε ${+e}`;
}
export function fmtTime(iso) {
  if (!iso) return "";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleString("en-GB", { day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit" });
}
export function fmtClock(iso) {
  if (!iso) return "";
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? iso : d.toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit", second: "2-digit" });
}
export function fmtDuration(sec) {
  if (!isNum(sec) || sec < 0) return "";
  const m = Math.floor(sec / 60), s = Math.floor(sec % 60);
  return m ? `${m} min ${String(s).padStart(2, "0")} s` : `${s} s`;
}
export const attackName = (a) => ({ none: "no attack", sign_flip: "sign flip", label_flip: "label flip", gaussian: "gaussian noise" }[a] || a);

export const mean = (xs) => { const v = xs.filter(isNum); return v.length ? v.reduce((a, b) => a + b, 0) / v.length : null; };
export const max = (xs) => { const v = xs.filter(isNum); return v.length ? Math.max(...v) : null; };
export const min = (xs) => { const v = xs.filter(isNum); return v.length ? Math.min(...v) : null; };

/** Plural-aware "N of M" phrases. */
export function ofPhrase(n, total, unit) { return `${n} of ${total} ${unit}${total === 1 ? "" : "s"}`; }

/** A source line: "From results/x.csv (Findings F55)". */
export function sourceLine(paths, findings = []) {
  const p = el("p", { class: "source" }, "From ");
  paths.forEach((path, i) => {
    if (i) p.append(i === paths.length - 1 ? " and " : ", ");
    p.append(el("code", { text: path }));
  });
  if (findings.length) p.append(` (Findings ${findings.join(", ")})`);
  p.append(".");
  return p;
}

/** A "Show the numbers" disclosure holding a plain table: the accessible twin of a chart. */
export function numbersTable(columns, rows, label = "Show the numbers") {
  const table = el("table", { class: "data" },
    el("thead", {}, el("tr", {}, columns.map((c) => el("th", { class: c.num ? "num" : null, scope: "col", text: c.label })))),
    el("tbody", {}, rows.map((r) => el("tr", {}, columns.map((c) => el("td", { class: c.num ? "num" : null, text: c.get(r) }))))));
  return el("details", { class: "numbers" }, el("summary", { text: label }), el("div", { class: "scroll-x" }, table));
}

/** Tooltip shared by every chart: shown on hover and on keyboard focus, never the only way to a value. */
const tipNode = () => document.getElementById("tip");
export function showTip(x, y, head, rows) {
  const tip = tipNode();
  if (!tip) return;
  clear(tip);
  if (head) tip.append(el("div", { class: "tip__head", text: head }));
  for (const r of rows) {
    tip.append(el("div", { class: "tip__row" }, el("span", { class: `k ${r.key ? "k--" + r.key : ""}` }), el("span", { class: "v", text: r.value }), el("span", { text: r.label })));
  }
  tip.hidden = false;
  const pad = 14, w = tip.offsetWidth, h = tip.offsetHeight;
  let left = x + pad, top = y + pad;
  if (left + w > window.innerWidth - 8) left = x - w - pad;
  if (top + h > window.innerHeight - 8) top = y - h - pad;
  tip.style.transform = `translate(${Math.max(8, left)}px, ${Math.max(8, top)}px)`;
}
export function hideTip() { const t = tipNode(); if (t) t.hidden = true; }

export function debounce(fn, ms) { let t; return (...a) => { clearTimeout(t); t = setTimeout(() => fn(...a), ms); }; }
