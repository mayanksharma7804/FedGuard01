// The duel: AutoGM on the left, FedGuard on the right, drawn from the run files. Used by the live view and
// the replay view. Also the per-client roles (attacker red, most private blue) and the computed summary.
import { el, clear, isNum, fmt, fmtInt, fmtEps, mean, max, numbersTable } from "./util.js";
import { lineChart, barChart, niceMax } from "./charts.js";

export const NAMES = { autogm: "AutoGM", fedguard: "FedGuard" };
const WHAT = {
  autogm: "Trusts the updates that sit close to the crowd (geometric median).",
  fedguard: "Forgives each client's declared privacy noise first, then judges what is left.",
};

// ------------------------------------------------------------------------------------- normalising
function withRoles(clients) {
  const eps = clients.map((c) => c.eps).filter(isNum);
  const vary = new Set(eps).size > 1;
  const minEps = vary ? Math.min(...eps) : null;
  for (const c of clients) c.role = c.attacker ? "attacker" : vary && c.eps === minEps ? "hospital" : "other";
  const nHosp = clients.filter((c) => c.role === "hospital").length;
  for (const c of clients) {
    c.roleText = c.role === "attacker" ? "Attacker" : c.role === "hospital" ? (nHosp === 1 ? "Hospital, strongest privacy" : "Most private") : "Honest organisation";
    c.short = c.role === "attacker" ? `Client ${c.id}, attacker` : c.role === "hospital" ? (nHosp === 1 ? `Client ${c.id}, hospital` : `Client ${c.id}, ε ${c.eps}`) : `Client ${c.id}`;
  }
  return { vary, minEps, nHosp };
}

/** A Flower demo folder: clients.json + flower_weights.csv + flower_rounds.csv. */
export function normaliseFlower(files) {
  if (!files || !files.clients) return null;
  const cj = files.clients;
  const clients = cj.clients.map((c) => ({ id: c.client, n: c.n, eps: c.epsilon, attacker: !!c.attacker, radius: c.declared_radius }));
  const info = withRoles(clients);
  const K = clients.length, R = cj.rounds || 10;
  const weight = {}, rows = {};
  for (const c of clients) weight[c.id] = new Array(R + 1).fill(null);
  let done = 0;
  for (const w of files.weights || []) {
    if (!weight[w.client] || w.round > R) continue;
    weight[w.client][w.round] = w.weight;
    (rows[w.round] ||= {})[w.client] = w;
    done = Math.max(done, w.round);
  }
  const f1 = new Array(R + 1).fill(null);
  for (const r of files.rounds || []) if (r.round <= R) { f1[r.round] = r.val_macro_f1; done = Math.max(done, r.round); }
  return { kind: "flower", K, R, clients, weight, rows, f1, done, fair: 1 / K, thr: 0.5 / K, info,
    aggregator: cj.aggregator && cj.aggregator.name, attack: cj.attack, finished: !!files.run };
}

/** An engine run folder from results/runs (weights_log.csv, rounds.csv, metrics_test.json). */
export function normaliseEngine(run) {
  if (!run || run.error) return null;
  const t = run.test || {};
  const K = (t.client_sizes || []).length;
  const att = new Set(t.attackers || []);
  const eps = t.epsilon_target_per_client || [];
  const rad = t.declared_radius_per_client || [];
  const clients = (t.client_sizes || []).map((n, i) => ({ id: i, n, eps: isNum(eps[i]) ? eps[i] : null, attacker: att.has(i), radius: isNum(rad[i]) ? rad[i] : null }));
  const info = withRoles(clients);
  const R = Math.max(0, ...run.rounds.map((r) => r.round));
  const weight = {}, rows = {};
  for (const c of clients) weight[c.id] = new Array(R + 1).fill(null);
  for (const w of run.weights) {
    if (!weight[w.client]) continue;
    weight[w.client][w.round] = w.weight;
    (rows[w.round] ||= {})[w.client] = w;
  }
  const f1 = new Array(R + 1).fill(null);
  for (const r of run.rounds) f1[r.round] = r.val_macro_f1;
  return { kind: "engine", K, R, clients, weight, rows, f1, done: R, fair: 1 / K, thr: 0.5 / K, info,
    aggregator: run.config.fl.aggregator.name, test: t, meta: run.meta, folder: run.folder, models: run.model_files };
}

// --------------------------------------------------------------------------------------- summary
/** Everything the summary says, computed from one normalised run up to round upTo. */
export function summarise(nm, upTo = nm.done) {
  const focusRole = nm.clients.some((c) => c.role === "hospital") ? "hospital" : "other";
  const focus = nm.clients.filter((c) => c.role === focusRole);
  const attackers = nm.clients.filter((c) => c.role === "attacker");
  let present = 0, rejected = 0, missing = 0;
  const perClient = focus.map((c) => {
    const cells = [];
    for (let r = 1; r <= upTo; r++) {
      const w = nm.weight[c.id][r];
      if (isNum(w)) { present++; if (w < nm.thr) rejected++; cells.push({ r, w, reject: w < nm.thr }); }
      else { missing++; cells.push({ r, w: null }); }
    }
    return { c, cells, rejected: cells.filter((x) => x.reject).length, present: cells.filter((x) => isNum(x.w)).length };
  });
  const attackerWeights = [];
  const attackerShare = [];
  const perAttacker = attackers.map((c) => {
    const cells = [];
    for (let r = 1; r <= upTo; r++) {
      const w = nm.weight[c.id][r];
      cells.push({ r, w: isNum(w) ? w : null });
      if (isNum(w)) attackerWeights.push(w);
    }
    return { c, cells };
  });
  for (let r = 1; r <= upTo; r++) {
    const ws = attackers.map((c) => nm.weight[c.id][r]).filter(isNum);
    if (ws.length) attackerShare.push(ws.reduce((a, b) => a + b, 0));
  }
  let lastF1 = null, lastF1Round = null;
  for (let r = upTo; r >= 1; r--) if (isNum(nm.f1[r])) { lastF1 = nm.f1[r]; lastF1Round = r; break; }
  const focusWeights = perClient.flatMap((p) => p.cells.map((x) => x.w)).filter(isNum);
  return { focusRole, focus, perClient, present, rejected, missing, attackers, perAttacker,
    attackerMax: max(attackerWeights), attackerShareMean: mean(attackerShare), focusMean: mean(focusWeights),
    lastF1, lastF1Round, upTo };
}

// --------------------------------------------------------------------------------------- who strip
export function renderWho(container, nm, sourceText) {
  clear(container);
  if (!nm) return;
  container.classList.toggle("who--dense", nm.K > 6);
  for (const c of nm.clients) {
    container.append(el("div", { class: "who__cell" },
      el("p", { class: "who__name" }, el("span", { class: `key key--${c.role}`, "aria-hidden": "true" }), `Client ${c.id}`),
      el("p", { class: "who__role", text: `${c.roleText}${isNum(c.eps) ? `, ε ${c.eps}` : ", no DP"}` }),
      el("p", { class: "who__meta", text: `${fmtInt(c.n)} training rows` }),
      isNum(c.radius) ? el("p", { class: "who__meta", text: `declared noise radius ${fmt(c.radius, 2)}` }) : null));
  }
  if (sourceText) container.setAttribute("title", sourceText);
}

// ------------------------------------------------------------------------------------------- duel
function seriesFor(nm) {
  return nm.clients.map((c) => ({ key: String(c.id), label: c.short, short: c.short, cls: c.role,
    focus: c.role !== "other", dashed: c.role === "attacker", values: nm.weight[c.id] }));
}

function tipRowsFor(nm, r, c) {
  const row = (nm.rows[r] || {})[c.id];
  const rows = [{ key: c.role, label: "trust weight", value: fmt(nm.weight[c.id][r]) }];
  if (row) {
    if (isNum(row.delta_norm)) rows.push({ label: "length of its update", value: fmt(row.delta_norm, 2) });
    if (isNum(row.dist)) rows.push({ label: "distance from the centre", value: fmt(row.dist, 2) });
    if (isNum(row.declared_radius)) rows.push({ label: "declared noise radius", value: fmt(row.declared_radius, 2) });
    if (isNum(row.residual)) rows.push({ label: "residual after forgiving noise", value: fmt(row.residual, 2) });
    if (isNum(row.excess)) rows.push({ label: "excess the server judged", value: fmt(row.excess, 2) });
  }
  return rows;
}

/**
 * state: { sides: { autogm: {nm, upTo, prevUpTo, chip:{tone,text}, stage, progress, problems, failRounds, empty}, fedguard: {...} },
 *          sharedRounds }
 */
export function renderDuel(container, state) {
  clear(container);
  const sides = ["autogm", "fedguard"].map((a) => ({ a, ...(state.sides[a] || {}) }));
  const all = sides.filter((s) => s.nm);
  const R = Math.max(1, state.rounds || 0, ...all.map((s) => s.nm.R));
  const fairMax = max(all.map((s) => s.nm.fair)) || 0.2; // keep the fair-share line inside the plot, but no wasted headroom
  const wMax = niceMax(max(all.flatMap((s) => Object.values(s.nm.weight).flatMap((v) => v.slice(1, (s.upTo ?? s.nm.done) + 1)))) || 0, fairMax * 1.25);
  const fMax = niceMax(max(all.flatMap((s) => s.nm.f1.slice(1, (s.upTo ?? s.nm.done) + 1))) || 0, 0.2);

  for (const s of sides) {
    const col = el("article", { class: "side", "aria-labelledby": `duel-${state.id}-${s.a}` });
    const head = el("div", { class: "side__head" },
      el("div", { class: "side__title" }, el("h2", { id: `duel-${state.id}-${s.a}`, text: NAMES[s.a] }),
        s.chip ? el("span", { class: "chip", "data-tone": s.chip.tone, text: s.chip.text }) : null),
      el("p", { class: "side__what", text: WHAT[s.a] }));
    col.append(head);
    if (isNum(s.progress)) {
      const fill = el("div", { class: "progress__fill" });
      fill.style.transform = `scaleX(${Math.max(0, Math.min(1, s.progress))})`;
      col.append(el("div", { class: "progress", role: "progressbar", "aria-label": `${NAMES[s.a]} progress`, "aria-valuemin": "0", "aria-valuemax": "100", "aria-valuenow": String(Math.round(s.progress * 100)) }, fill));
    }
    if (s.stage !== undefined) col.append(el("p", { class: "side__stage", "aria-live": "polite", text: s.stage || "" }));
    const probs = el("div", { class: "side__problems" });
    for (const p of s.problems || []) probs.append(el("p", { text: p }));
    col.append(probs);

    const nm = s.nm;
    if (!nm) {
      col.append(el("div", { class: "chart__empty", text: s.empty || "No data yet." }));
      container.append(col);
      continue;
    }
    const upTo = Math.min(s.upTo ?? nm.done, nm.R);
    // 1. trust weight per round
    const f1 = el("figure", { class: "chart" });
    f1.append(el("figcaption", { class: "chart__title" }, el("h3", { text: "Trust weight per round" }), el("span", { class: "chart__sub", text: upTo ? `rounds 1 to ${upTo} of ${nm.R}` : `0 of ${nm.R} rounds` })));
    const plot1 = el("div", { class: "chart__plot" });
    f1.append(plot1);
    f1.append(el("ul", { class: "legend" },
      nm.clients.some((c) => c.role === "attacker") ? el("li", {}, el("span", { class: "key key--attacker" }), "attacker") : null,
      nm.clients.some((c) => c.role === "hospital") ? el("li", {}, el("span", { class: "key key--hospital" }), nm.info.nHosp === 1 ? "hospital" : `ε ${nm.info.minEps} clients`) : null,
      el("li", {}, el("span", { class: "key" }), "other clients"),
      el("li", {}, el("span", { class: "ref" }), `fair share 1/K = ${fmt(nm.fair, 2)}`),
      el("li", {}, el("span", { class: "ref ref--dashed" }), `rejected below 0.5/K = ${fmt(nm.thr, 2)}`)));
    col.append(f1);
    if (upTo >= 1) {
      lineChart(plot1, { label: `${NAMES[s.a]}: trust weight of every client per round`, rounds: R, upTo, prevUpTo: s.prevUpTo,
        yMax: wMax, fmtY: (v) => v.toFixed(2), series: seriesFor(nm), failRounds: s.failRounds,
        refs: [{ y: nm.fair, kind: "dotted" }, { y: nm.thr, kind: "dashed" }], height: nm.K > 6 ? 250 : 230 });
    } else plot1.append(el("div", { class: "chart__empty", text: s.empty || "The first round has not finished yet." }));

    // 2. the latest round, as bars
    if (upTo >= 1) {
      const f2 = el("figure", { class: "chart" });
      f2.append(el("figcaption", { class: "chart__title" }, el("h3", { text: `Round ${upTo}: who the server trusted` }), el("span", { class: "chart__sub", text: "hover a bar for the server's reasoning" })));
      const plot2 = el("div", { class: "chart__plot" });
      f2.append(plot2);
      col.append(f2);
      barChart(plot2, { label: `${NAMES[s.a]}: trust weights in round ${upTo}`, max: wMax, rowH: nm.K > 6 ? 24 : 30, labelW: nm.K > 6 ? 150 : 170,
        refs: [{ x: nm.fair, kind: "dotted" }, { x: nm.thr, kind: "dashed" }],
        rows: nm.clients.map((c) => ({ label: c.short, cls: c.role, value: nm.weight[c.id][upTo], missingText: "no update this round",
          tipHead: `${c.short}, round ${upTo}`, tip: tipRowsFor(nm, upTo, c) })) });
    }
    // 3. validation macro-F1 per round
    const f3 = el("figure", { class: "chart" });
    f3.append(el("figcaption", { class: "chart__title" }, el("h3", { text: "Validation macro-F1 per round" }), el("span", { class: "chart__sub", text: "the global model after each round" })));
    const plot3 = el("div", { class: "chart__plot" });
    f3.append(plot3);
    col.append(f3);
    if (upTo >= 1) lineChart(plot3, { label: `${NAMES[s.a]}: validation macro-F1 per round`, rounds: R, upTo, prevUpTo: s.prevUpTo, yMax: fMax, endLabels: false,
      fmtY: (v) => v.toFixed(2), series: [{ key: "f1", label: "validation macro-F1", cls: "metric", focus: true, values: nm.f1 }], failRounds: s.failRounds, height: 150 });
    else plot3.append(el("div", { class: "chart__empty", text: "Appears after the first round." }));

    // the table twin of the three charts
    const rounds = Array.from({ length: upTo }, (_, i) => i + 1);
    col.append(numbersTable(
      [{ label: "Round", get: (r) => String(r), num: true }, ...nm.clients.map((c) => ({ label: `Client ${c.id}`, get: (r) => fmt(nm.weight[c.id][r]), num: true })),
        { label: "Val. macro-F1", get: (r) => fmt(nm.f1[r]), num: true }], rounds, "Show the numbers"));
    container.append(col);
  }
}

// --------------------------------------------------------------------------------------- summary
function stripRow(label, cells, thr, dense) {
  return [el("span", { class: "strip__label", text: label }),
    el("div", { class: "strip__cells" }, cells.map((x) => {
      if (!isNum(x.w)) return el("span", { class: `cell cell--missing${dense ? " cell--dense" : ""}`, title: `Round ${x.r}: no update`, text: dense ? "" : "none" });
      const rej = x.w < thr;
      return el("span", { class: `cell${rej ? " cell--reject" : ""}${dense ? " cell--dense" : ""}`, title: `Round ${x.r}: weight ${fmt(x.w)}${rej ? ", rejected" : ""}`, text: dense ? "" : fmt(x.w, 2) });
    }))];
}

function axisRow(n) {
  return [el("span", { "aria-hidden": "true" }), el("div", { class: "strip__axis", "aria-hidden": "true" }, Array.from({ length: n }, (_, i) => el("span", { text: n <= 12 || (i + 1) % 5 === 0 || i === 0 ? String(i + 1) : "" })))];
}

/** Sentences in plain English, every number computed from the two runs. */
export function verdictLines(A, B, nmA) {
  const one = nmA.info.nHosp === 1;
  const who = A.focusRole === "hospital" ? (one ? "the hospital" : `the ε ${nmA.info.minEps} clients`) : "honest clients";
  const unit = one ? "round" : "client-round";
  const lines = [];
  const of = (s) => `${s.rejected} of ${s.present} ${unit}${s.present === 1 ? "" : "s"}`;
  lines.push(`AutoGM rejected ${who} in ${of(A)}; FedGuard in ${of(B)}.`);
  if (A.focusMean !== null && B.focusMean !== null) lines.push(`Mean weight of ${who}: AutoGM ${fmt(A.focusMean)}, FedGuard ${fmt(B.focusMean)}, against a fair share of ${fmt(nmA.fair, 3)}.`);
  if (A.attackers.length) {
    const nA = A.attackers.length;
    if (A.attackerMax === 0 && B.attackerMax === 0) lines.push(`Both gave ${nA === 1 ? "the attacker" : "every attacker"} weight 0 in every round.`);
    else lines.push(`Largest weight given to an attacker: AutoGM ${fmt(A.attackerMax)}, FedGuard ${fmt(B.attackerMax)}. Attackers' mean share of the weight: AutoGM ${fmt(A.attackerShareMean)}, FedGuard ${fmt(B.attackerShareMean)}.`);
  }
  if (B.rejected > 0 && A.focusRole === "hospital") lines.push(`FedGuard did not keep ${who} in every ${unit}: it still rejected ${who} ${B.rejected} time${B.rejected === 1 ? "" : "s"}.`);
  if (A.missing || B.missing) lines.push(`Some ${unit}s have no update from ${who} (a client failed that round): AutoGM ${A.missing}, FedGuard ${B.missing}. They are not counted as rejections.`);
  lines.push(`Validation macro-F1 after the last round: AutoGM ${fmt(A.lastF1)}, FedGuard ${fmt(B.lastF1)}.`);
  return lines;
}

export function renderSummary(container, nmA, nmB, opts = {}) {
  clear(container);
  if (!nmA || !nmB) { container.hidden = true; return; }
  const upA = opts.upTo ?? nmA.done, upB = opts.upTo ?? nmB.done;
  const A = summarise(nmA, upA), B = summarise(nmB, upB);
  const one = nmA.info.nHosp === 1;
  const who = A.focusRole === "hospital" ? (one ? "The hospital" : `The ε ${nmA.info.minEps} clients`) : "Honest clients";
  const unit = one ? "rounds" : "client-rounds";
  container.hidden = false;
  container.append(el("div", { class: "summary__head" },
    el("h2", { id: `${opts.id}-summary-title`, text: opts.title || "What the two servers did" }),
    el("p", { text: opts.subtitle || "" })));

  const col = (a, S, nm) => el("div", { class: "reading-col" },
    el("h3", { text: NAMES[a] }),
    el("div", { class: "reading" }, el("p", { class: "reading__value", text: `${S.rejected} of ${S.present}` }), el("p", { class: "reading__label", text: `${unit} in which ${who.toLowerCase()} ${one ? "was" : "were"} rejected (weight below ${fmt(nm.thr, 2)})` })),
    S.attackers.length ? el("div", { class: "reading" }, el("p", { class: "reading__value reading__value--s", text: fmt(S.attackerMax) }), el("p", { class: "reading__label", text: `largest weight given to ${S.attackers.length === 1 ? "the attacker" : "an attacker"} in any round` })) : null,
    el("div", { class: "reading" }, el("p", { class: "reading__value reading__value--s", text: fmt(S.lastF1) }), el("p", { class: "reading__label", text: `validation macro-F1 after round ${S.lastF1Round ?? "n/a"}` })),
    nm.test && isNum(nm.test.macro_f1) ? el("div", { class: "reading" }, el("p", { class: "reading__value reading__value--s", text: fmt(nm.test.macro_f1) }), el("p", { class: "reading__label", text: `test macro-F1 of the best round (round ${nm.test.best_round} of ${nm.test.rounds_run}), from metrics_test.json` })) : null);
  container.append(el("div", { class: "readings" }, col("autogm", A, nmA), col("fedguard", B, nmB)));
  const lines = verdictLines(A, B, nmA);
  container.append(el("div", { class: "verdict" }, lines.map((t) => el("p", { text: t }))));

  // round-by-round strips
  const R = Math.max(upA, upB), dense = R > 14;
  const strips = el("div", { class: "strips" });
  const focusStrip = el("div", { class: "strip" }, el("h3", { text: `${who}${who.endsWith("s") ? "’ weights" : "’s weight"}, round by round` }));
  const g1 = el("div", { class: "strip__grid" });
  for (const [a, S] of [["autogm", A], ["fedguard", B]]) {
    for (const p of S.perClient) g1.append(...stripRow(S.perClient.length > 1 ? `${NAMES[a]}, client ${p.c.id}` : NAMES[a], p.cells, nmA.thr, dense));
  }
  g1.append(...axisRow(R));
  focusStrip.append(g1, el("p", { class: "strip__caption" }, el("b", { text: "Tinted red" }), ` = rejected that round (weight below 0.5/K = ${fmt(nmA.thr, 2)}).${dense ? " Hover a cell for its value." : ""}`));
  strips.append(focusStrip);
  if (A.attackers.length) {
    const atStrip = el("div", { class: "strip" }, el("h3", { text: A.attackers.length === 1 ? "The attacker's weight, round by round" : "The attackers' weights, round by round" }));
    const g2 = el("div", { class: "strip__grid" });
    for (const [a, S] of [["autogm", A], ["fedguard", B]]) {
      for (const p of S.perAttacker) g2.append(...stripRowAttacker(S.perAttacker.length > 1 ? `${NAMES[a]}, client ${p.c.id}` : NAMES[a], p.cells, dense));
    }
    g2.append(...axisRow(R));
    atStrip.append(g2, el("p", { class: "strip__caption" }, el("b", { text: "Tinted red" }), ` = the attacker received weight that round; it should get 0.${dense ? " Hover a cell for its value." : ""}`));
    strips.append(atStrip);
  }
  container.append(strips);
  if (opts.note) container.append(el("p", { class: "source", text: opts.note }));
}

function stripRowAttacker(label, cells, dense) {
  return [el("span", { class: "strip__label", text: label }),
    el("div", { class: "strip__cells" }, cells.map((x) => el("span", {
      class: `cell${isNum(x.w) && x.w > 0 ? " cell--reject" : ""}${!isNum(x.w) ? " cell--missing" : ""}${dense ? " cell--dense" : ""}`,
      title: isNum(x.w) ? `Round ${x.r}: weight ${fmt(x.w)}` : `Round ${x.r}: no update`,
      text: dense ? "" : isNum(x.w) ? fmt(x.w, 2) : "none" })))];
}

export { fmtEps };
