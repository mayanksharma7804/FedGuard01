// Inline SVG charts written for this data: a line chart (per round) and horizontal bars.
// Marks: 2px lines, bars <= 24px with a rounded data end, solid hairline grid, one y axis, zero baseline.
// Every chart has a hover/focus readout and a table twin (built by the caller with numbersTable).
import { svg, clear, isNum, showTip, hideTip } from "./util.js";

const observers = new WeakMap();

function watchWidth(container, render) {
  if (observers.has(container)) { observers.get(container).render = render; return; }
  const entry = { render, width: 0 };
  const ro = new ResizeObserver((items) => {
    const w = Math.round(items[0].contentRect.width);
    if (w && Math.abs(w - entry.width) > 4) { entry.width = w; entry.render(); }
  });
  ro.observe(container);
  observers.set(container, entry);
}

function niceStep(maxV, ticks = 4) {
  const raw = maxV / ticks, mag = 10 ** Math.floor(Math.log10(raw)), n = raw / mag;
  return (n <= 1 ? 1 : n <= 2 ? 2 : n <= 2.5 ? 2.5 : n <= 5 ? 5 : 10) * mag;
}
export function niceMax(v, floor = 0) {
  const m = Math.max(v || 0, floor);
  if (m <= 0) return 1;
  const step = niceStep(m);
  return Math.ceil(m / step - 1e-9) * step;
}

/**
 * Line chart over rounds.
 * cfg: { label, rounds, upTo, prevUpTo, yMax, fmtY, series:[{key,label,cls,focus,dashed,values}],
 *        refs:[{y,kind}], failRounds:[{round,text}], height }
 * values[r] is the value at round r (1-based); null = no value that round (a gap, never interpolated).
 */
export function lineChart(container, cfg) {
  const draw = () => {
    clear(container);
    const W = Math.max(280, container.clientWidth || 560);
    const H = cfg.height || 240;
    // right margin sized to the longest end label (one series' label, or the merged "Clients 0, 3, ..." label)
    const focus = cfg.series.filter((s) => s.focus);
    const longest = Math.max(0, ...focus.map((s) => (s.short || s.label).length), focus.length > 2 ? `Clients ${focus.map((s) => s.key).join(", ")}`.length : 0);
    const m = { l: 46, r: cfg.endLabels === false ? 14 : Math.min(160, 24 + Math.ceil(longest * 6.8)), t: 12, b: 28 };
    const R = Math.max(1, cfg.rounds), upTo = Math.min(cfg.upTo ?? R, R);
    const yMax = cfg.yMax || 1, fmtY = cfg.fmtY || ((v) => v.toFixed(2));
    const x = (r) => m.l + (R === 1 ? 0.5 : (r - 1) / (R - 1)) * (W - m.l - m.r);
    const y = (v) => H - m.b - (Math.min(v, yMax) / yMax) * (H - m.t - m.b);
    const root = svg("svg", { viewBox: `0 0 ${W} ${H}`, width: W, height: H, role: "group", tabindex: "0", "aria-label": cfg.label });
    root.append(svg("title", { text: cfg.label }));

    // failed rounds (from the real log): a tinted band under everything else, never a drawn value
    const stepX = R === 1 ? 40 : (W - m.l - m.r) / (R - 1);
    for (const f of cfg.failRounds || []) {
      if (f.round > upTo) continue;
      const bx0 = Math.max(m.l, x(f.round) - stepX / 2), bx1 = Math.min(W - m.r, x(f.round) + stepX / 2);
      root.append(svg("rect", { class: "fail-band", x: bx0, y: m.t, width: Math.max(2, bx1 - bx0), height: H - m.t - m.b }));
    }
    // grid and y ticks
    const step = niceStep(yMax);
    for (let v = 0; v <= yMax + 1e-9; v += step) {
      root.append(svg("line", { class: "grid", x1: m.l, x2: W - m.r, y1: y(v), y2: y(v) }));
      root.append(svg("text", { class: "axis-text", x: m.l - 8, y: y(v) + 4, "text-anchor": "end", text: fmtY(v) }));
    }
    // x ticks
    const every = R <= 12 ? 1 : R <= 20 ? 2 : 5;
    for (let r = 1; r <= R; r++) {
      if (r !== 1 && r % every !== 0 && r !== R) continue;
      root.append(svg("text", { class: "axis-text", x: x(r), y: H - 8, "text-anchor": "middle", text: String(r) }));
    }
    // reference lines
    for (const ref of cfg.refs || []) {
      if (!isNum(ref.y) || ref.y > yMax) continue;
      root.append(svg("line", { class: ref.kind === "dashed" ? "ref-dashed" : "ref-dotted", x1: m.l, x2: W - m.r, y1: y(ref.y), y2: y(ref.y) }));
    }
    // series: context first, focus on top
    const ordered = [...cfg.series].sort((a, b) => (a.focus === b.focus ? 0 : a.focus ? 1 : -1));
    const ends = [];
    for (const s of ordered) {
      let d = "", pen = false, last = null, newSeg = "";
      for (let r = 1; r <= upTo; r++) {
        const v = s.values[r];
        if (!isNum(v)) { pen = false; continue; }
        const px = x(r).toFixed(1), py = y(v).toFixed(1);
        if (cfg.prevUpTo && r > cfg.prevUpTo && pen && last) newSeg += `M${x(last.r).toFixed(1)},${y(last.v).toFixed(1)}L${px},${py}`;
        else d += `${pen ? "L" : "M"}${px},${py}`;
        pen = true; last = { r, v };
      }
      const cls = `line s-${s.cls}${s.focus ? " line--focus" : ""}${s.dashed ? " line--attacker" : ""}`;
      if (d) root.append(svg("path", { class: cls, d }));
      if (newSeg) root.append(svg("path", { class: `${cls} is-new`, d: newSeg }));
      if (last) {
        const lone = !s.values.slice(1, upTo + 1).filter(isNum).length || s.values.slice(1, upTo + 1).filter(isNum).length === 1;
        if (s.focus || lone) root.append(svg("circle", { class: `dot f-${s.cls}${cfg.prevUpTo && last.r > cfg.prevUpTo ? " is-new" : ""}`, cx: x(last.r), cy: y(last.v), r: s.focus ? 4.5 : 3.5 }));
        if (s.focus && cfg.endLabels !== false) ends.push({ s, px: x(last.r), py: y(last.v) });
      }
    }
    // direct labels at the line ends: series ending at the same point share one label; labels kept apart
    // and inside the plot, with a leader line when a label had to move
    ends.sort((a, b) => a.py - b.py || a.px - b.px);
    const groups = [];
    for (const e of ends) {
      const g = groups.find((m2) => Math.abs(m2.py - e.py) < 2 && Math.abs(m2.px - e.px) < 2);
      if (g) g.items.push(e.s); else groups.push({ px: e.px, py: e.py, items: [e.s] });
    }
    const merged = groups.flatMap((g) => (g.items.length > 2 ? [g] : g.items.map((s1) => ({ px: g.px, py: g.py, items: [s1] }))));
    for (const g of merged) g.text = g.items.length === 1 ? (g.items[0].short || g.items[0].label) : `Clients ${g.items.map((s) => s.key).join(", ")}`;
    for (let i = 0; i < merged.length; i++) merged[i].ly = i ? Math.max(merged[i].py, merged[i - 1].ly + 16) : merged[i].py;
    const floorY = H - m.b - 4;
    for (let i = merged.length - 1; i >= 0; i--) merged[i].ly = Math.min(merged[i].ly, i === merged.length - 1 ? floorY : merged[i + 1].ly - 16);
    for (const g of merged) {
      if (Math.abs(g.ly - g.py) > 1) root.append(svg("line", { class: "grid", x1: g.px + 5, y1: g.py, x2: g.px + 12, y2: g.ly }));
      root.append(svg("text", { class: "label-text", x: g.px + 14, y: g.ly + 4, text: g.text }));
    }

    // hover / keyboard readout: every series at the chosen round
    const cross = svg("line", { class: "crosshair", y1: m.t, y2: H - m.b, visibility: "hidden" });
    root.append(cross);
    const hit = svg("rect", { class: "hit", x: m.l - stepX / 2, y: m.t, width: W - m.l - m.r + stepX, height: H - m.t - m.b });
    root.append(hit);
    let cur = null;
    const read = (r, cx, cy) => {
      cur = r;
      cross.setAttribute("x1", x(r)); cross.setAttribute("x2", x(r)); cross.setAttribute("visibility", "visible");
      const rows = cfg.series.map((s) => ({ key: s.cls, label: s.label, v: s.values[r] }))
        .sort((a, b) => (isNum(b.v) ? b.v : -1) - (isNum(a.v) ? a.v : -1))
        .map((o) => ({ key: o.key, label: o.label, value: isNum(o.v) ? fmtY(o.v) : "no value" }));
      const fail = (cfg.failRounds || []).find((f) => f.round === r);
      if (fail) rows.push({ key: "", label: fail.text, value: "" });
      showTip(cx, cy, `Round ${r}`, rows);
    };
    const roundAt = (clientX) => {
      const box = root.getBoundingClientRect();
      const px = ((clientX - box.left) / box.width) * W;
      return Math.max(1, Math.min(upTo, Math.round(R === 1 ? 1 : ((px - m.l) / (W - m.l - m.r)) * (R - 1) + 1)));
    };
    hit.addEventListener("pointermove", (ev) => { if (upTo >= 1) read(roundAt(ev.clientX), ev.clientX, ev.clientY); });
    hit.addEventListener("pointerleave", () => { cross.setAttribute("visibility", "hidden"); hideTip(); });
    root.addEventListener("keydown", (ev) => {
      if (!["ArrowLeft", "ArrowRight", "Home", "End", "Escape"].includes(ev.key)) return;
      ev.preventDefault();
      if (ev.key === "Escape") { cross.setAttribute("visibility", "hidden"); hideTip(); return; }
      let r = cur ?? upTo;
      if (ev.key === "ArrowLeft") r = Math.max(1, r - 1);
      if (ev.key === "ArrowRight") r = Math.min(upTo, r + 1);
      if (ev.key === "Home") r = 1;
      if (ev.key === "End") r = upTo;
      const box = root.getBoundingClientRect();
      read(r, box.left + (x(r) / W) * box.width, box.top + box.height * 0.2);
    });
    root.addEventListener("focus", () => { const box = root.getBoundingClientRect(); if (upTo >= 1) read(cur ?? upTo, box.left + (x(cur ?? upTo) / W) * box.width, box.top + box.height * 0.2); });
    root.addEventListener("blur", () => { cross.setAttribute("visibility", "hidden"); hideTip(); });
    container.append(root);
  };
  watchWidth(container, draw);
  draw();
}

function barPath(x0, yTop, w, h, r = 4) {
  if (w <= 0) return "";
  const rr = Math.min(r, w, h / 2);
  return `M${x0},${yTop}H${x0 + w - rr}A${rr},${rr} 0 0 1 ${x0 + w},${yTop + rr}V${yTop + h - rr}A${rr},${rr} 0 0 1 ${x0 + w - rr},${yTop + h}H${x0}Z`;
}

/**
 * Horizontal bars. cfg: { label, max, fmt, refs:[{x,kind}], rows:[{label, cls, value, missing, tip:[{key,label,value}], group}] }
 * A row with `group` (and no value) is a group heading.
 */
export function barChart(container, cfg) {
  const draw = () => {
    clear(container);
    const W = Math.max(260, container.clientWidth || 520);
    const rowH = cfg.rowH || 30, bar = Math.min(20, rowH - 8), groupH = 26;
    const labelW = cfg.labelW || Math.min(190, Math.max(96, W * 0.3));
    const valueW = 64, m = { t: 6, b: 6 };
    let H = m.t + m.b;
    for (const r of cfg.rows) H += r.group ? groupH : rowH;
    const x0 = labelW + 8, plotW = W - x0 - valueW;
    const max = cfg.max || 1, fmtV = cfg.fmt || ((v) => v.toFixed(3));
    const sx = (v) => (Math.max(0, Math.min(v, max)) / max) * plotW;
    const root = svg("svg", { viewBox: `0 0 ${W} ${H}`, width: W, height: H, role: "group", tabindex: "0", "aria-label": cfg.label });
    root.append(svg("title", { text: cfg.label }));
    root.append(svg("line", { class: "grid", x1: x0, x2: x0, y1: m.t, y2: H - m.b }));
    for (const ref of cfg.refs || []) {
      if (!isNum(ref.x) || ref.x > max) continue;
      root.append(svg("line", { class: ref.kind === "dashed" ? "ref-dashed" : "ref-dotted", x1: x0 + sx(ref.x), x2: x0 + sx(ref.x), y1: m.t, y2: H - m.b }));
    }
    let yy = m.t;
    const marks = [];
    for (const r of cfg.rows) {
      if (r.group) {
        root.append(svg("text", { class: "label-text", x: 0, y: yy + groupH - 9, "font-weight": "500", text: r.group }));
        yy += groupH; continue;
      }
      const cy = yy + rowH / 2;
      root.append(svg("text", { class: "label-text", x: labelW, y: cy + 4, "text-anchor": "end", text: r.label }));
      if (r.missing || !isNum(r.value)) {
        root.append(svg("text", { class: "axis-text", x: x0 + 6, y: cy + 4, text: r.missingText || "no value" }));
      } else {
        const w = Math.max(r.value > 0 ? 2 : 0, sx(r.value));
        root.append(svg("path", { class: `f-${r.cls}`, d: barPath(x0, cy - bar / 2, w, bar) }));
        root.append(svg("text", { class: "value-text", x: x0 + w + 6, y: cy + 4, text: fmtV(r.value) }));
      }
      const hit = svg("rect", { class: "hit", x: 0, y: yy, width: W, height: rowH });
      root.append(hit);
      const tip = r.tip || [{ key: r.cls, label: r.label, value: isNum(r.value) ? fmtV(r.value) : "no value" }];
      hit.addEventListener("pointermove", (ev) => showTip(ev.clientX, ev.clientY, r.tipHead || r.label, tip));
      hit.addEventListener("pointerleave", hideTip);
      marks.push({ cy, tip, head: r.tipHead || r.label });
      yy += rowH;
    }
    let cur = -1;
    root.addEventListener("keydown", (ev) => {
      if (!["ArrowUp", "ArrowDown", "Escape"].includes(ev.key) || !marks.length) return;
      ev.preventDefault();
      if (ev.key === "Escape") { hideTip(); return; }
      cur = ev.key === "ArrowDown" ? Math.min(marks.length - 1, cur + 1) : Math.max(0, cur - 1);
      const box = root.getBoundingClientRect(), mk = marks[cur];
      showTip(box.left + box.width * 0.55, box.top + (mk.cy / H) * box.height, mk.head, mk.tip);
    });
    root.addEventListener("blur", hideTip);
    container.append(root);
  };
  watchWidth(container, draw);
  draw();
}
