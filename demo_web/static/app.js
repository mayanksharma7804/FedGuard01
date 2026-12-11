// FedGuard demo page: views, the live run controller, replays, results and the story.
// Rule for the whole file: every number shown comes from a file the server parsed; when a file is missing,
// the page says so and draws nothing in its place.
import { api, el, clear, isNum, fmt, fmtInt, fmtEps, fmtTime, fmtClock, fmtDuration, attackName, mean, max, min, sourceLine, numbersTable } from "./util.js";
import { barChart } from "./charts.js";
import { NAMES, normaliseFlower, normaliseEngine, renderWho, renderDuel, renderSummary, summarise } from "./duel.js";

const $ = (id) => document.getElementById(id);
const AGGS = ["autogm", "fedguard"];
let RESULTS = null;
async function results() {
  if (RESULTS) return RESULTS;
  const r = await api("/api/results");
  RESULTS = r.ok ? r.data : { error: r.error };
  return RESULTS;
}

// ================================================================================== views and mode
const VIEWS = ["live", "replay", "results", "story"];
const entered = new Set();
function viewFromHash() { const v = location.hash.slice(1).split("?")[0]; return VIEWS.includes(v) ? v : "live"; }
function showView() {
  const v = viewFromHash();
  for (const s of document.querySelectorAll(".view")) s.classList.toggle("is-current", s.dataset.view === v);
  for (const a of document.querySelectorAll(".tab")) {
    if (a.dataset.view === v) a.setAttribute("aria-current", "page"); else a.removeAttribute("aria-current");
  }
  if (!entered.has(v)) { entered.add(v); ({ replay: initReplay, results: renderResults, story: renderStory })[v]?.(); }
}

function initMode() {
  const btn = $("mode-switch"), label = $("mode-label");
  const sysDark = matchMedia("(prefers-color-scheme: dark)");
  const effective = () => document.documentElement.dataset.mode || (sysDark.matches ? "dark" : "light");
  const paint = () => {
    const next = effective() === "dark" ? "light" : "dark";
    label.textContent = next === "light" ? "Light mode" : "Dark mode";
    btn.setAttribute("aria-label", `Switch to ${next} mode`);
  };
  btn.addEventListener("click", () => {
    const next = effective() === "dark" ? "light" : "dark";
    document.documentElement.dataset.mode = next;
    try { localStorage.setItem("fg-mode", next); } catch { /* private window */ }
    paint();
  });
  sysDark.addEventListener("change", paint);
  paint();
}

// ======================================================================================== status
let STATUS = null;
const ICON_OK = '<svg aria-hidden="true" width="14" height="14" viewBox="0 0 14 14" class="checks__icon"><path d="M2.5 7.5 5.5 10.5 11.5 3.5" fill="none" stroke="currentColor" stroke-width="1.8"/></svg>';
const ICON_WARN = '<svg aria-hidden="true" width="14" height="14" viewBox="0 0 14 14" class="checks__icon"><path d="M7 2v6M7 10.5v1.5" fill="none" stroke="currentColor" stroke-width="1.8"/></svg>';

function setCheck(key, state, text) {
  const li = document.querySelector(`#live-checks [data-check="${key}"]`);
  if (!li) return;
  li.dataset.state = state;
  const v = li.querySelector(".checks__value");
  v.innerHTML = state === "ok" ? ICON_OK : state === "unknown" ? "" : ICON_WARN; // static icons only
  v.append(document.createTextNode(text));
}

async function pollStatus() {
  const r = await api("/api/status");
  if (r.ok) { STATUS = r.data; renderStatus(); }
  else { $("sys-line").textContent = r.error; }
  setTimeout(pollStatus, 5000);
}

function renderStatus() {
  const s = STATUS.system || {}, mem = s.memory_gb, running = liveActive();
  const blocks = [];
  if (s.training_running === null || s.training_running === undefined) setCheck("training", "unknown", "Checking");
  else if (s.training_running) { setCheck("training", "block", "Running: pause them first (F25)"); blocks.push("training jobs are running"); }
  else setCheck("training", "ok", "None running");
  if (s.flower_running === null || s.flower_running === undefined) setCheck("flower", "unknown", "Checking");
  else if (s.flower_running && !running) { setCheck("flower", "block", "Already running"); blocks.push("Flower processes are already running"); }
  else setCheck("flower", "ok", s.flower_running ? "Running (this demo)" : "None running");
  if (mem) {
    const a = mem.available;
    if (a < STATUS.ram_block_gb && !running) { setCheck("memory", "block", `${a.toFixed(1)} of ${mem.total.toFixed(0)} GB, too little`); blocks.push(`only ${a.toFixed(1)} GB of memory is free; a run needs ${STATUS.ram_block_gb} GB, so close other programs first`); }
    else if (a < STATUS.ram_warn_gb) setCheck("memory", "warn", `${a.toFixed(1)} of ${mem.total.toFixed(0)} GB, under ${STATUS.ram_warn_gb} GB`);
    else setCheck("memory", "ok", `${a.toFixed(1)} GB of ${mem.total.toFixed(0)} GB`);
  } else setCheck("memory", "unknown", "Not readable");
  if (s.on_ac_power === true) setCheck("power", "ok", "On charger");
  else if (s.on_ac_power === false) setCheck("power", "warn", "On battery: plug in the charger");
  else setCheck("power", "unknown", "Not readable");
  if (s.gpu) setCheck("gpu", s.gpu.used_mib > s.gpu.total_mib * 0.25 && !running ? "warn" : "ok", `${fmtInt(s.gpu.used_mib)} of ${fmtInt(s.gpu.total_mib)} MiB`);
  else setCheck("gpu", "unknown", "No NVIDIA GPU found");
  if (isNum(s.temp_c)) setCheck("temp", s.temp_c >= 80 ? "warn" : "ok", `${s.temp_c.toFixed(0)} °C${s.temp_c >= 80 ? ": above 80 °C" : ""}`);
  else setCheck("temp", "unknown", "Not readable");

  const parts = [];
  if (mem) parts.push(`${mem.available.toFixed(1)} GB free`);
  if (isNum(s.temp_c)) parts.push(`${s.temp_c.toFixed(0)} °C`);
  if (s.on_ac_power === false) parts.push("on battery");
  $("sys-line").textContent = parts.length ? `Laptop: ${parts.join(", ")}` : "";

  const start = $("live-start");
  if (!running && !startBusy) {
    start.disabled = blocks.length > 0 || !STATUS.demo_script_exists;
    $("live-start-note").textContent = !STATUS.demo_script_exists ? `The demo script ${STATUS.demo_script} was not found.`
      : blocks.length ? `Start is off because ${blocks.join(" and ")}.`
      : mem && mem.available < STATUS.ram_warn_gb ? `Runs AutoGM, then FedGuard. Free memory is low: close other programs first, or clients can run out of memory mid-run.`
      : "Runs AutoGM, then FedGuard. One run at a time.";
  }
}

// ========================================================================================== live
const LIVE = { session: null, fromDisk: false, lastSeq: 0, sid: null, lines: { autogm: [], fedguard: [], _: [] },
  logView: "autogm", userPickedLog: false, follow: true, files: { autogm: null, fedguard: null }, prevDone: { autogm: 0, fedguard: 0 },
  setup: null, dataKey: "" };
let startBusy = false;
const liveActive = () => !!(LIVE.session && ["running", "stopping"].includes(LIVE.session.phase));

async function pollLive() {
  const r = await api(`/api/live?since=${LIVE.lastSeq}`);
  if (r.ok) {
    const d = r.data, s = d.session;
    if (s && s.id !== LIVE.sid) { // a new session (or the first one we see): start clean
      LIVE.sid = s.id; LIVE.lines = { autogm: [], fedguard: [], _: [] }; LIVE.prevDone = { autogm: 0, fedguard: 0 };
      LIVE.files = { autogm: null, fedguard: null }; LIVE.userPickedLog = false; clear($("log"));
    }
    LIVE.session = s; LIVE.fromDisk = d.from_disk;
    for (const e of d.lines) (LIVE.lines[e.agg] || LIVE.lines._).push(e);
    if (d.lines.length) LIVE.lastSeq = d.from_disk ? d.last_seq : d.lines[d.lines.length - 1].seq;
    if (s && !LIVE.userPickedLog && s.current) LIVE.logView = s.current;
    await refreshLiveFiles();
    renderLive();
    renderLog(d.lines.length > 0);
  } else {
    $("live-banner").dataset.kind = "failed";
    $("live-banner-kind").textContent = "Server not answering";
    $("live-banner-text").textContent = r.error;
  }
  setTimeout(pollLive, liveActive() ? 1000 : 4000);
}

async function refreshLiveFiles() {
  const s = LIVE.session;
  if (!s) {
    if (!LIVE.setup) { const r = await api("/api/demo?agg=fedguard&source=results"); LIVE.setup = r.ok ? r.data : null; }
    return;
  }
  const key = JSON.stringify([s.id, s.phase, ...AGGS.map((a) => [s.runs[a].status, s.runs[a].round])]);
  const needed = liveActive() || key !== LIVE.dataKey;
  if (!needed) return;
  LIVE.dataKey = key;
  for (const a of AGGS) {
    const run = s.runs[a];
    if (["waiting", "skipped"].includes(run.status)) { LIVE.files[a] = null; continue; }
    const url = run.status === "running" ? `/api/demo?agg=${a}&source=results&after=${run.started_ts}` : `/api/demo?agg=${a}&source=${s.id}`;
    const r = await api(url);
    LIVE.files[a] = r.ok ? r.data : { error: r.error };
  }
}

function runProblems(run) {
  const out = [];
  for (const [rnd, rr] of Object.entries(run.round_results || {})) {
    if (!rr.failures) continue;
    const kinds = [...new Set(rr.errors || [])];
    const total = isNum(rr.results) ? rr.results + rr.failures : null;
    out.push({ round: +rnd, text: `Round ${rnd}: ${rr.failures}${total ? ` of ${total}` : ""} clients failed${kinds.length ? ` (${kinds.join("; ")})` : ""}` });
  }
  return out.sort((a, b) => a.round - b.round);
}

function renderLive() {
  const s = LIVE.session, banner = $("live-banner");
  const kindEl = $("live-banner-kind"), textEl = $("live-banner-text");
  const start = $("live-start"), stop = $("live-stop");
  const active = liveActive();
  stop.disabled = !active || s.phase === "stopping";
  if (active) { start.disabled = true; $("live-start-note").textContent = "A live run is in progress."; }
  else if (!startBusy && STATUS) renderStatus();

  // banner: always says which of "live run" or "replay" is on screen
  if (!s) {
    banner.dataset.kind = "idle"; kindEl.textContent = "No live run yet";
    textEl.textContent = "Press Start to train both servers live. To watch a recorded run, open Replay.";
  } else if (active) {
    const cur = s.current ? s.runs[s.current] : null;
    banner.dataset.kind = "live"; kindEl.textContent = "Live run";
    textEl.textContent = s.phase === "stopping" ? "Stopping the demo and every Flower process."
      : cur ? `${NAMES[s.current]}: ${cur.stage}. Started at ${fmtClock(cur.started)}.` : "Starting.";
  } else {
    const where = LIVE.fromDisk ? ` Recorded ${fmtTime(s.started)}, read back from demo_web/live_runs/${s.id}.` : "";
    const failed = AGGS.map((a) => s.runs[a]).find((x) => x.status === "failed");
    if (s.phase === "done") { banner.dataset.kind = "done"; kindEl.textContent = "Live run finished"; textEl.textContent = `Both runs finished at ${fmtClock(s.ended)}. The summary below is computed from their files.${where}`; }
    else if (s.phase === "stopped") { banner.dataset.kind = "failed"; kindEl.textContent = "Live run stopped"; textEl.textContent = `${s.message || `Stopped at ${fmtClock(s.ended)} before the end.`} There is no comparison.${where}`; }
    else { banner.dataset.kind = "failed"; kindEl.textContent = s.phase === "interrupted" ? "Live run interrupted" : "Live run failed"; textEl.textContent = `${(failed && failed.error) || s.message || "A run did not finish."}${where}`; }
  }

  // who is who: this run's clients.json, or the last demo's before any run
  const nmAny = AGGS.map((a) => LIVE.files[a] && !LIVE.files[a].error ? normaliseFlower(LIVE.files[a]) : null);
  const setup = nmAny.find(Boolean) || (LIVE.setup ? normaliseFlower(LIVE.setup) : null);
  renderWho($("live-who"), setup, setup && !nmAny.find(Boolean) && LIVE.setup ? `From ${LIVE.setup.files["clients.json"].source}` : "");

  // the duel
  const sides = {};
  for (const a of AGGS) {
    const run = s ? s.runs[a] : null, files = LIVE.files[a];
    const nm = files && !files.error ? normaliseFlower(files) : null;
    const probs = run ? runProblems(run) : [];
    let chip = null, empty = "";
    if (!run) { chip = { tone: "", text: "Not started" }; empty = a === "autogm" ? "Press Start: AutoGM trains first, live." : "FedGuard trains second, on the same data."; }
    else if (run.status === "waiting") { chip = { tone: "", text: "Waiting" }; empty = "Starts when AutoGM has finished."; }
    else if (run.status === "running") { chip = { tone: "live", text: run.round ? `Live, round ${run.round} of ${run.rounds_total}` : "Live, starting" }; empty = "Waiting for the first round's files."; }
    else if (run.status === "done") chip = { tone: "done", text: "Finished" };
    else if (run.status === "failed") { chip = { tone: "failed", text: "Failed" }; empty = "This run wrote no usable files."; }
    else if (run.status === "stopped") { chip = { tone: "failed", text: "Stopped" }; empty = "Stopped before the first round finished."; }
    else if (run.status === "skipped") { chip = { tone: "", text: "Not run" }; empty = run.stage; }
    const problems = probs.map((p) => p.text);
    if (run && run.error && run.status !== "running") problems.push(run.error);
    if (files && files.error) problems.push(files.error);
    const elapsed = run && run.started ? ((run.ended ? new Date(run.ended) : new Date()) - new Date(run.started)) / 1000 : null;
    sides[a] = { nm, chip, empty, problems, failRounds: probs.map((p) => ({ round: p.round, text: p.text })),
      stage: run ? `${run.stage}${elapsed ? `, ${fmtDuration(elapsed)}` : ""}` : undefined,
      progress: run ? (run.status === "done" ? 1 : nm ? nm.done / nm.R : 0) : undefined,
      prevUpTo: nm && LIVE.prevDone[a] && nm.done > LIVE.prevDone[a] ? LIVE.prevDone[a] : null };
    if (nm) LIVE.prevDone[a] = nm.done;
  }
  renderDuel($("live-duel"), { id: "live", sides, rounds: 10 });

  // the summary: only when both runs finished; it stays until a new run starts
  const sum = $("live-summary");
  if (s && s.phase === "done" && sides.autogm.nm && sides.fedguard.nm) {
    renderSummary(sum, sides.autogm.nm, sides.fedguard.nm, { id: "live", title: "What the two servers did with the hospital",
      subtitle: `Computed from the files of this live run (results/demo_autogm and results/demo_fedguard, copied to demo_web/live_runs/${s.id}).` });
  } else { sum.hidden = true; clear(sum); }
}

function renderLog(appended) {
  const box = $("log");
  for (const b of document.querySelectorAll(".seg__btn[data-log]")) b.setAttribute("aria-pressed", b.dataset.log === LIVE.logView ? "true" : "false");
  const lines = [...LIVE.lines[LIVE.logView], ...(LIVE.logView === (LIVE.session && LIVE.session.current) ? LIVE.lines._ : [])];
  if (!lines.length) {
    box.textContent = LIVE.session ? `No output from ${NAMES[LIVE.logView]} yet.` : "The real output of the demo script appears here while it runs.";
    return;
  }
  if (box.dataset.view !== LIVE.logView || box.childElementCount > lines.length || !appended) {
    clear(box); box.dataset.view = LIVE.logView;
  }
  for (let i = box.childElementCount; i < lines.length; i++) {
    const e = lines[i];
    box.append(el("span", { class: `l-${e.kind}` }, e.text, "\n"));
  }
  if (LIVE.follow) box.scrollTop = box.scrollHeight;
}

function initLive() {
  $("live-start").addEventListener("click", async () => {
    const btn = $("live-start"), err = $("live-error");
    startBusy = true; err.hidden = true;
    btn.disabled = true; btn.classList.add("is-busy");
    btn.replaceChildren(el("span", { class: "spinner", "aria-hidden": "true" }), "Starting");
    const r = await api("/api/live/start", { method: "POST" });
    btn.classList.remove("is-busy"); btn.textContent = "Start the live demo"; startBusy = false;
    if (!r.ok) { err.textContent = r.error; err.hidden = false; btn.disabled = false; return; }
    LIVE.lastSeq = 0; LIVE.sid = null; LIVE.follow = true;
    await pollLiveOnce();
  });
  let confirmTimer = null;
  $("live-stop").addEventListener("click", async () => {
    const btn = $("live-stop");
    if (!btn.classList.contains("btn--danger")) { // first press asks again, inline
      btn.classList.add("btn--danger"); btn.textContent = "Press again to stop";
      confirmTimer = setTimeout(() => { btn.classList.remove("btn--danger"); btn.textContent = "Stop"; }, 4000);
      return;
    }
    clearTimeout(confirmTimer); btn.classList.remove("btn--danger"); btn.textContent = "Stop"; btn.disabled = true;
    const r = await api("/api/live/stop", { method: "POST" });
    if (!r.ok) { $("live-error").textContent = r.error; $("live-error").hidden = false; }
  });
  for (const b of document.querySelectorAll(".seg__btn[data-log]")) {
    b.addEventListener("click", () => { LIVE.logView = b.dataset.log; LIVE.userPickedLog = true; LIVE.follow = true; renderLog(false); });
  }
  const box = $("log"), follow = $("log-follow");
  box.addEventListener("scroll", () => {
    const atEnd = box.scrollTop + box.clientHeight >= box.scrollHeight - 24;
    LIVE.follow = atEnd; follow.hidden = atEnd;
  });
  follow.addEventListener("click", () => { LIVE.follow = true; box.scrollTop = box.scrollHeight; follow.hidden = true; });
}
async function pollLiveOnce() {
  const r = await api(`/api/live?since=0`);
  if (r.ok) {
    LIVE.session = r.data.session; LIVE.sid = r.data.session && r.data.session.id; LIVE.fromDisk = r.data.from_disk;
    LIVE.lines = { autogm: [], fedguard: [], _: [] }; LIVE.prevDone = { autogm: 0, fedguard: 0 }; LIVE.files = { autogm: null, fedguard: null };
    for (const e of r.data.lines) (LIVE.lines[e.agg] || LIVE.lines._).push(e);
    LIVE.lastSeq = r.data.last_seq; LIVE.logView = "autogm"; LIVE.userPickedLog = false; LIVE.dataKey = "";
    await refreshLiveFiles(); renderLive(); renderLog(false);
  }
}

// ======================================================================================== replay
const RP = { pairs: [], key: null, A: null, B: null, r: 1, R: 1, playing: false, timer: null, meta: null, prev: null };

function pairLabel(p) {
  const att = p.attack === "none" ? "No attack" : `${Math.round(p.attack_fraction * 100)}% ${attackName(p.attack)}`;
  return `${att}, α ${p.alpha}, seed ${p.seed}`;
}
function pairGroup(p) {
  if (Array.isArray(p.epsilon)) return `Mixed privacy (ε ${p.epsilon.join(", ")} in turn), ${p.clients} clients`;
  if (p.epsilon === null || p.epsilon === undefined) return `No DP, ${p.clients} clients`;
  return `One shared ε ${p.epsilon}, ${p.clients} clients`;
}

async function initReplay() {
  const sel = $("replay-pair"), err = $("replay-error");
  const r = await api("/api/replay/pairs");
  clear(sel);
  const fl = el("optgroup", { label: "Flower demo, 10 rounds, 5 organisations" }, el("option", { value: "flower", text: "The recorded live demo (results/demo_autogm and results/demo_fedguard)" }));
  sel.append(fl);
  if (!r.ok) { err.textContent = `Could not list the 40-round runs: ${r.error}`; err.hidden = false; }
  else {
    RP.pairs = r.data.pairs;
    const groups = new Map();
    r.data.pairs.forEach((p, i) => {
      const g = pairGroup(p);
      if (!groups.has(g)) groups.set(g, el("optgroup", { label: g }));
      groups.get(g).append(el("option", { value: String(i), text: pairLabel(p) }));
    });
    for (const g of groups.values()) sel.append(g);
  }
  const want = new URLSearchParams(location.hash.split("?")[1] || "").get("pair");
  sel.value = want && [...sel.options].some((o) => o.value === want) ? want : RP.pairs.length ? "0" : "flower";
  sel.addEventListener("change", () => loadPair(sel.value));
  $("replay-play").addEventListener("click", togglePlay);
  $("replay-prev").addEventListener("click", () => { stopPlay(); setRound(RP.r - 1); });
  $("replay-next").addEventListener("click", () => { stopPlay(); setRound(RP.r + 1, true); });
  $("replay-round").addEventListener("input", (e) => { stopPlay(); setRound(+e.target.value); });
  $("replay-speed").addEventListener("change", () => { if (RP.playing) { stopPlay(); togglePlay(); } });
  renderModels();
  loadPair(sel.value);
}

async function loadPair(value) {
  stopPlay();
  const err = $("replay-error"); err.hidden = true;
  RP.key = value; RP.A = RP.B = null;
  history.replaceState(null, "", `#replay?pair=${encodeURIComponent(value)}`);
  $("replay-banner-text").textContent = "Loading the run files.";
  if (value === "flower") {
    const [a, b] = await Promise.all(AGGS.map((g) => api(`/api/demo?agg=${g}&source=results`)));
    if (!a.ok || !b.ok) { err.textContent = a.error || b.error; err.hidden = false; return; }
    RP.A = normaliseFlower(a.data); RP.B = normaliseFlower(b.data);
    if (!RP.A || !RP.B || !RP.A.done || !RP.B.done) { err.textContent = "The demo files in results/demo_autogm or results/demo_fedguard are missing or empty."; err.hidden = false; renderReplay(); return; }
    const when = a.data.files["flower_weights.csv"].modified;
    RP.meta = `The Flower demo files in results/demo_autogm and results/demo_fedguard, written ${fmtTime(when)} by scripts/windows/demo_flower.ps1. ${RP.A.K} organisations, ${RP.A.R} rounds. No model is loaded: the page plays back flower_weights.csv and flower_rounds.csv.`;
  } else {
    const p = RP.pairs[+value];
    const [a, b] = await Promise.all(AGGS.map((g) => api(`/api/replay/run?name=${encodeURIComponent(p.runs[g])}`)));
    if (!a.ok || !b.ok) { err.textContent = a.error || b.error; err.hidden = false; return; }
    RP.A = normaliseEngine(a.data); RP.B = normaliseEngine(b.data);
    const meta = a.data.meta || {};
    const noModel = !(a.data.model_files || []).length && !(b.data.model_files || []).length;
    RP.meta = `${pairGroup(p)}; ${pairLabel(p).toLowerCase()}; ${p.max_rounds}-round privacy budget. Folders: results/runs/${p.runs.autogm} and results/runs/${p.runs.fedguard}${meta.machine ? `, trained on ${meta.machine}` : ""}${meta.finished ? `, finished ${meta.finished}` : ""}. ${noModel ? "Neither folder holds a model file: the page plays back weights_log.csv and rounds.csv." : "A model file is present in one of the folders; the page still plays back only the logs."}`;
  }
  RP.R = Math.max(RP.A.R, RP.B.R);
  const range = $("replay-round"); range.max = String(RP.R);
  $("replay-banner-text").textContent = RP.meta;
  setRound(1);
}

function setRound(r, stepForward = false) {
  if (!RP.A) return;
  const prev = RP.r;
  RP.r = Math.max(1, Math.min(RP.R, r));
  RP.prev = stepForward && RP.r === prev + 1 ? prev : null;
  $("replay-round").value = String(RP.r);
  $("replay-round-label").textContent = `Round ${RP.r} of ${RP.R}`;
  renderReplay();
}

function togglePlay() {
  if (RP.playing) { stopPlay(); return; }
  if (!RP.A) return;
  if (RP.r >= RP.R) setRound(1);
  RP.playing = true;
  $("replay-play").textContent = "Pause";
  const speed = +$("replay-speed").value || 1;
  RP.timer = setInterval(() => {
    if (RP.r >= RP.R) { stopPlay(); return; }
    setRound(RP.r + 1, true);
  }, 800 / speed);
}
function stopPlay() {
  RP.playing = false; clearInterval(RP.timer); RP.timer = null;
  $("replay-play").textContent = RP.A && RP.r >= RP.R ? "Play again" : "Play";
}

function renderReplay() {
  const sum = $("replay-summary");
  if (!RP.A || !RP.B) { clear($("replay-duel")); clear($("replay-who")); sum.hidden = true; return; }
  renderWho($("replay-who"), RP.A);
  const chip = (nm) => ({ tone: "replay", text: `Replay, round ${Math.min(RP.r, nm.R)} of ${nm.R}` });
  renderDuel($("replay-duel"), { id: "replay", rounds: RP.R, sides: {
    autogm: { nm: RP.A, upTo: Math.min(RP.r, RP.A.R), prevUpTo: RP.prev, chip: chip(RP.A) },
    fedguard: { nm: RP.B, upTo: Math.min(RP.r, RP.B.R), prevUpTo: RP.prev, chip: chip(RP.B) } } });
  if (RP.r >= RP.R) {
    renderSummary(sum, RP.A, RP.B, { id: "replay", title: "The whole run, compared",
      subtitle: "Computed from the two runs' logged files when the replay reached its last round." });
  } else { sum.hidden = true; clear(sum); }
  if (RP.r >= RP.R && !RP.playing) $("replay-play").textContent = "Play again";
}

async function renderModels() {
  const R = await results(), p = $("models-text");
  if (R.error) { p.textContent = `Could not check: ${R.error}`; return; }
  const files = R.models.files;
  const b0 = files.filter((f) => /\/b0_centralised[^/]*\/model\.pt$/.test(f.path));
  const fl = files.filter((f) => /autogm|fedguard|fedavg|k10_|b1_|b2_/.test(f.path) && !f.path.includes("/_"));
  const stale = files.filter((f) => f.path.includes("/_"));
  const parts = [];
  parts.push(fl.length ? `${fl.length} federated model file${fl.length === 1 ? " exists" : "s exist"}: ${fl.map((f) => f.path).join(", ")}.`
    : "No AutoGM, FedGuard or FedAvg model is saved: a federated run keeps its logs and metrics, and scripts/run_experiments.py deletes its checkpoint when the run finishes. The Flower demo saves no model either.");
  if (b0.length) parts.push(`${b0.length} model.pt files exist, all from the centralised B0 runs (results/runs/b0_centralised_*).`);
  if (stale.length) parts.push(`${stale.length === 1 ? "One leftover file sits" : `${stale.length} leftover files sit`} in a superseded folder: ${stale.map((f) => f.path).join(", ")} (a mid-training checkpoint, not a finished model).`);
  parts.push("So every replay on this page plays back logged numbers; no trained model is loaded or run.");
  p.textContent = parts.join(" ");
}

// ======================================================================================= results
function fig(R, name, caption) {
  const f = (R.figures || []).find((x) => x.name === name);
  if (!f) return el("p", { class: "msg msg--error", text: `Figure not found: ${R.figures_source}/${name}` });
  return el("figure", { class: "fig" },
    el("a", { href: `/figures/${name}`, target: "_blank", rel: "noopener", "aria-label": `${caption}, open full size` },
      el("img", { src: `/figures/${name}`, width: f.width, height: f.height, alt: caption })),
    el("figcaption", {}, caption, ". ", el("code", { text: `${R.figures_source}/${name}` })));
}

function tableError(t) { return el("p", { class: "msg msg--error", text: t.error }); }
const pm = (m, s, d = 3) => (isNum(m) ? `${fmt(m, d)}${isNum(s) ? ` ± ${fmt(s, d)}` : ""}` : "n/a");

function block(id, title, intro, findings, R) {
  const node = el("section", { class: "block", id, "aria-labelledby": `${id}-t` });
  const head = el("div", { class: "block__head" }, el("h2", { id: `${id}-t`, text: title }), el("p", { text: intro }));
  const ftitles = (R.findings && R.findings.titles) || {};
  if (findings.length) head.append(el("p", { class: "source" }, `Findings ${findings.map((f) => `${f}${ftitles[f] ? "" : " (not found in Findings.md)"}`).join(", ")}: `, el("span", { text: ftitles[findings[0]] || "" })));
  const main = el("div", { class: "block__main" }), side = el("div", { class: "figs" });
  node.append(head, el("div", { class: "block__grid" }, main, side));
  return { node, main, side };
}

function say(lines) { return el("div", { class: "say" }, lines.filter(Boolean).map((t) => el("p", { text: t }))); }

const blocks = [
  ["res-mixed", "Mixed privacy"], ["res-base", "Baselines"], ["res-e0", "Noise prediction"], ["res-e5", "Shared privacy"],
  ["res-e4", "Honest rejection"], ["res-e6", "Ablation"], ["res-e7", "Stress tests"], ["res-limits", "Where FedGuard does not win"],
];

async function renderResults() {
  const R = await results(), body = $("results-body"), jump = $("results-jump");
  clear(body); clear(jump);
  if (R.error) { body.append(el("p", { class: "msg msg--error", text: `Could not read the results: ${R.error}` })); return; }
  for (const [id, label] of blocks) {
    const a = el("a", { href: "#results", text: label });
    a.addEventListener("click", (e) => { e.preventDefault(); const t = document.getElementById(id); if (t) { t.scrollIntoView({ behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" }); t.querySelector("h2")?.focus?.(); } });
    jump.append(a);
  }
  const T = R.tables;
  for (const fn of [resMixed, resBase, resE0, resE5, resE4, resE6, resE7, resLimits]) {
    try { body.append(fn(R, T)); }
    catch (e) { body.append(el("p", { class: "msg msg--error", text: `A results block could not be built: ${e.message}` })); }
  }
}

function resMixed(R, T) {
  const K = R.k10_clients;
  const b = block("res-mixed", "Mixed privacy: who keeps a voice", `Ten clients with ε 1, 3 and 8 in turn, the paper's main scenario. The mean trust weight a client got, by its privacy level, over 3 seeds and 40 rounds.`, ["F55", "F47"], R);
  const w = T.e5m_weights, s = T.e5m;
  if (w.error) b.main.append(tableError(w));
  else {
    const methods = [["FedAvg", "fedavg"], ["AutoGM", "autogm"], ["FedGuard", "fedguard"]];
    const rows = [];
    for (const r of w.rows) {
      rows.push({ group: `Clients with ε ${+r.eps}` });
      for (const [m, cls] of methods) rows.push({ label: m, cls, value: r[m] });
    }
    const plot = el("div", { class: "chart__plot" });
    b.main.append(el("figure", { class: "chart" }, el("figcaption", { class: "chart__title" }, el("h3", { text: "Mean trust weight per client" }), el("span", { class: "chart__sub", text: isNum(K) ? `dotted line: fair share 1/K = ${fmt(1 / K, 2)}` : "" })), plot,
      numbersTable([{ label: "ε", get: (r) => String(+r.eps), num: true }, ...methods.map(([m]) => ({ label: m, get: (r) => fmt(r[m], 4), num: true }))], w.rows)));
    barChart(plot, { label: "Mean trust weight per client by privacy level and method", max: Math.max(0.3, max(w.rows.flatMap((r) => methods.map(([m]) => r[m])))), refs: isNum(K) ? [{ x: 1 / K, kind: "dotted" }] : [], rows, labelW: 120 });
    const e1 = w.rows.find((r) => +r.eps === 1), e3 = w.rows.find((r) => +r.eps === 3), e8 = w.rows.find((r) => +r.eps === 8);
    const sm = (m, a) => s.rows && s.rows.find((r) => r.method === m && r.attack === a);
    const lines = [];
    if (e1 && e8) lines.push(`AutoGM gave each ε 1 client a mean weight of ${fmt(e1.AutoGM)} and each ε 8 client ${fmt(e8.AutoGM)}. FedGuard gave ${fmt(e1.FedGuard)}, ${fmt(e3 && e3.FedGuard)} and ${fmt(e8.FedGuard)} at ε 1, 3 and 8.`);
    if (!s.error) {
      const a = sm("AutoGM", "none"), f = sm("FedGuard", "none");
      if (a && f) lines.push(`Honest clients rejected (HRR, no attack): AutoGM ${fmt(a.hrr_mean_mean)}, FedGuard ${fmt(f.hrr_mean_mean)}, at test macro-F1 ${pm(a.test_macro_f1_mean, a.test_macro_f1_std)} and ${pm(f.test_macro_f1_mean, f.test_macro_f1_std)}.`);
    }
    b.main.append(say(lines));
  }
  if (s.error) b.main.append(tableError(s));
  else b.main.append(numbersTable([
    { label: "Method", get: (r) => r.method }, { label: "Attack", get: (r) => attackName(r.attack) },
    { label: "Test macro-F1", get: (r) => pm(r.test_macro_f1_mean, r.test_macro_f1_std), num: true },
    { label: "Honest rejection", get: (r) => fmt(r.hrr_mean_mean), num: true }, { label: "Attackers' weight", get: (r) => fmt(r.attacker_share_mean_mean), num: true },
    { label: "Seeds", get: (r) => String(r.n), num: true }], s.rows, "Show the summary table"));
  b.main.append(sourceLine([w.source, s.source]));
  b.side.append(fig(R, "e5_mixed_privacy.png", "Mixed privacy: macro-F1, honest rejection and attackers’ weight per method"));
  b.node.append(el("div", { class: "figs figs--pair" },
    fig(R, "weights_mixed_privacy_autogm.png", "AutoGM: trust weight per client and round, mixed privacy"),
    fig(R, "weights_mixed_privacy_fedguard.png", "FedGuard: trust weight per client and round, mixed privacy")));
  return b.node;
}

function resBase(R, T) {
  const b = block("res-base", "What federation and privacy cost", "Test macro-F1 of the plain baselines: one central model, FedAvg across 5 clients at three levels of non-IID data, and DP-FedAvg at three privacy levels.", ["F22", "F29", "F38"], R);
  const b0 = T.b0, b1 = T.b1, b2 = T.b2;
  if (b0.error || b1.error || b2.error) { [b0, b1, b2].filter((t) => t.error).forEach((t) => b.main.append(tableError(t))); return b.node; }
  const b0m = b0.rows.find((r) => r.seed === "mean"), b0s = b0.rows.find((r) => r.seed === "std");
  const b1r = (a) => b1.rows.find((r) => +r.alpha === a), b2r = (e) => b2.rows.find((r) => String(r.eps_key) === e || +r.eps_key === +e);
  const rows = [
    { group: "Centralised (B0), all data in one place" }, { label: "Centralised", cls: "ink", value: b0m && b0m.macro_f1 },
    { group: "FedAvg, 5 clients (B1)" },
    ...[100, 0.5, 0.1].map((a) => ({ label: `α ${a}${a === 100 ? " (IID)" : ""}`, cls: "ink", value: b1r(a) && b1r(a).test_macro_f1_mean })),
    { group: "DP-FedAvg, 5 clients, α 0.5 (B2)" },
    ...["inf", "8", "3", "1"].map((e) => ({ label: e === "inf" ? "no DP" : `ε ${e}`, cls: "ink", value: b2r(e) && b2r(e).test_macro_f1_mean })),
  ];
  const plot = el("div", { class: "chart__plot" });
  b.main.append(el("figure", { class: "chart" }, el("figcaption", { class: "chart__title" }, el("h3", { text: "Test macro-F1, mean over 3 seeds" })), plot));
  barChart(plot, { label: "Test macro-F1 of the baselines", max: 0.7, rows, labelW: 120 });
  b.main.append(numbersTable([{ label: "Setting", get: (r) => r.name }, { label: "Macro-F1", get: (r) => pm(r.m, r.s), num: true }, { label: "Benign FPR", get: (r) => fmt(r.fpr), num: true }], [
    { name: "B0 centralised", m: b0m && b0m.macro_f1, s: b0s && b0s.macro_f1, fpr: b0m && b0m.benign_fpr },
    ...[100, 0.5, 0.1].map((a) => ({ name: `B1 FedAvg α ${a}`, m: b1r(a).test_macro_f1_mean, s: b1r(a).test_macro_f1_std, fpr: b1r(a).test_benign_fpr_mean })),
    ...["inf", "8", "3", "1"].map((e) => ({ name: `B2 DP-FedAvg ${e === "inf" ? "no DP" : `ε ${e}`}`, m: b2r(e).test_macro_f1_mean, s: b2r(e).test_macro_f1_std, fpr: b2r(e).test_benign_fpr_mean }))]));
  b.main.append(say([
    `With IID clients FedAvg reaches ${fmt(b1r(100).test_macro_f1_mean)}, against ${fmt(b0m.macro_f1)} for the central model; with strongly non-IID clients (α 0.1) it drops to ${fmt(b1r(0.1).test_macro_f1_mean)}.`,
    `Record-level DP lowers macro-F1 from ${fmt(b2r("inf").test_macro_f1_mean)} without DP to ${fmt(b2r("8").test_macro_f1_mean)}, ${fmt(b2r("3").test_macro_f1_mean)} and ${fmt(b2r("1").test_macro_f1_mean)} at ε 8, 3 and 1: rare attack classes vanish first.`]));
  b.main.append(sourceLine([b0.source, b1.source, b2.source]));
  b.side.append(fig(R, "b1_fedavg_by_alpha.png", "FedAvg by non-IID level"), fig(R, "b2_dpfedavg_by_epsilon.png", "DP-FedAvg by privacy level"));
  return b.node;
}

function resE0(R, T) {
  const b = block("res-e0", "The server can predict each client's noise", "E0 trained the same client twice from the same model, with and without DP noise, and compared the measured noise length with the declared radius r.", ["F35", "F34"], R);
  const t = T.e0;
  if (t.error) { b.main.append(tableError(t)); return b.node; }
  const cols = [
    { label: "Start model", get: (r) => (r.start === "init" ? "initial" : r.start) }, { label: "σ", get: (r) => String(r.sigma), num: true },
    { label: "Predicted r", get: (r) => fmt(r.predicted_mean), num: true }, { label: "Measured", get: (r) => fmt(r.measured_mean), num: true },
    { label: "Measured / predicted", get: (r) => pm(r.ratio_mean, r.ratio_std, 4), num: true }, { label: "Pairs", get: (r) => String(r.pairs), num: true }];
  b.main.append(el("div", { class: "scroll-x" }, el("table", { class: "data" },
    el("thead", {}, el("tr", {}, cols.map((c) => el("th", { class: c.num ? "num" : null, scope: "col", text: c.label })))),
    el("tbody", {}, t.rows.map((r) => el("tr", {}, cols.map((c) => el("td", { class: c.num ? "num" : null, text: c.get(r) }))))))));
  const pairs = t.rows.reduce((a, r) => a + (r.pairs || 0), 0);
  b.main.append(say([
    `Measured over predicted noise: ${fmt(min(t.rows.map((r) => r.ratio_mean)), 4)} to ${fmt(max(t.rows.map((r) => r.ratio_mean)), 4)} over ${pairs} pairs, for every σ and both start models.`,
    `The cosine between the noise and the clean update is ${fmt(min(t.rows.map((r) => r.cos_mean)), 4)} to ${fmt(max(t.rows.map((r) => r.cos_mean)), 4)}: the noise sits at a right angle to the signal, which is why FedGuard can remove it by Pythagoras.`]));
  b.main.append(sourceLine([t.source]));
  b.side.append(fig(R, "e0_calibration.png", "E0: measured against predicted noise radius"));
  return b.node;
}

function resE5(R, T) {
  const b = block("res-e5", "One shared ε: a tie", "Ten clients, α 0.5, 30% attackers who also run DP-SGD, one shared ε of 3 (FedAvg also without DP). Test macro-F1, mean ± standard deviation over 3 seeds.", ["F54"], R);
  const t = T.e5, pd = T.e5_paired;
  if (t.error) { b.main.append(tableError(t)); return b.node; }
  const attacks = ["none", "label_flip", "sign_flip", "gaussian"];
  const methods = ["FedAvg (no DP)", "FedAvg", "AutoGM", "FedGuard"];
  const get = (m, a) => t.rows.find((r) => r.method === m && r.attack === a);
  const best = {};
  for (const a of attacks) best[a] = max(methods.slice(1).map((m) => get(m, a) && get(m, a).test_macro_f1_mean));
  const table = el("table", { class: "data" },
    el("thead", {}, el("tr", {}, el("th", { scope: "col", text: "Method" }), attacks.map((a) => el("th", { class: "num", scope: "col", text: attackName(a) })))),
    el("tbody", {}, methods.map((m) => el("tr", { class: m === "FedGuard" ? "is-key" : null }, el("td", { text: m === "FedAvg" ? "FedAvg (ε 3)" : m === "FedAvg (no DP)" ? "FedAvg, no DP" : `${m} (ε 3)` }),
      attacks.map((a) => { const r = get(m, a); return el("td", { class: `num${r && m !== "FedAvg (no DP)" && r.test_macro_f1_mean === best[a] ? " is-best" : ""}`, text: r ? pm(r.test_macro_f1_mean, r.test_macro_f1_std) : "n/a" }); })))));
  b.main.append(el("div", { class: "scroll-x" }, table), el("p", { class: "source", text: "Underlined: the best DP method for that attack." }));
  const lines = [];
  if (!pd.error) {
    const d = pd.rows.map((r) => r.fedguard_minus_autogm);
    lines.push(`Paired on the same partition, seed and attackers, FedGuard minus AutoGM ranges from ${fmt(min(d), 4)} to ${fmt(max(d), 4)} macro-F1 over ${d.length} pairs: no consistent winner.`);
  }
  const sh = (m, a) => get(m, a) && get(m, a).attacker_share_mean_mean;
  lines.push(`Attackers' share of the weight, sign flip: AutoGM ${fmt(sh("AutoGM", "sign_flip"))}, FedGuard ${fmt(sh("FedGuard", "sign_flip"))}; gaussian: AutoGM ${fmt(sh("AutoGM", "gaussian"))}, FedGuard ${fmt(sh("FedGuard", "gaussian"))}.`);
  b.main.append(say(lines), sourceLine(pd.error ? [t.source] : [t.source, pd.source]));
  b.side.append(fig(R, "e5_attacks.png", "E5: macro-F1 per attack and method"));
  return b.node;
}

function resE4(R, T) {
  const b = block("res-e4", "Honest clients sidelined, by setting", "The share of honest clients that got less than half their fair share (honest rejection rate), with no attackers, mean of seeds 42 and 43 (the ε 8 column: E7, seed 42 only). Each cell: AutoGM / FedGuard.", ["F56"], R);
  const A = T.e4_autogm_hrr, F = T.e4_fedguard_hrr;
  if (A.error || F.error) { [A, F].filter((t) => t.error).forEach((t) => b.main.append(tableError(t))); return b.node; }
  const cols = [["inf", "no DP"], ["8", "ε 8"], ["3", "ε 3"], ["1", "ε 1"], ["mix:1-3-8", "mixed 1, 3, 8"]];
  const table = el("table", { class: "data" },
    el("thead", {}, el("tr", {}, el("th", { scope: "col", text: "α" }), cols.map(([, l]) => el("th", { class: "num", scope: "col", text: l })))),
    el("tbody", {}, A.rows.map((ra) => { const rf = F.rows.find((x) => x.alpha === ra.alpha);
      return el("tr", {}, el("td", { text: String(+ra.alpha) }), cols.map(([k]) => {
        const a = ra[k], f = rf ? rf[k] : null;
        return el("td", { class: `num${isNum(a) && a > 0.1 ? " is-bad" : ""}`, text: isNum(a) || isNum(f) ? `${fmt(a, 2)} / ${fmt(f, 2)}` : "not run" }); })); })));
  b.main.append(el("div", { class: "scroll-x" }, table), el("p", { class: "source", text: "Tinted: AutoGM rejects more than 10% of honest clients." }));
  const allA = A.rows.flatMap((r) => cols.map(([k]) => r[k])).filter(isNum), allF = F.rows.flatMap((r) => cols.map(([k]) => r[k])).filter(isNum);
  const col = (T2, k) => T2.rows.map((r) => r[k]).filter(isNum);
  const shared = ["8", "3", "1"].flatMap((k) => col(A, k));
  b.main.append(say([`AutoGM: ${fmt(min(allA), 2)} to ${fmt(max(allA), 2)} across the cells; FedGuard: at most ${fmt(max(allF), 2)} in any cell.`,
    `Under mixed privacy AutoGM rejects ${fmt(min(col(A, "mix:1-3-8")), 2)} to ${fmt(max(col(A, "mix:1-3-8")), 2)} of honest clients; without DP, ${fmt(min(col(A, "inf")), 2)} to ${fmt(max(col(A, "inf")), 2)}, because non-IID clients also look unusual. With one shared ε every client declares the same noise and AutoGM rejects at most ${fmt(max(shared), 2)}.`]));
  b.main.append(sourceLine([A.source, F.source]));
  b.side.append(fig(R, "e4_conflict.png", "E4: honest rejection by privacy and non-IID level"));
  return b.node;
}

function resE6(R, T) {
  const b = block("res-e6", "What each refinement buys", "One change at a time from the frozen settings, shared ε 3, 3 seeds: without an attack and with 30% sign-flip attackers.", ["F57"], R);
  const t = T.e6;
  if (t.error) { b.main.append(tableError(t)); return b.node; }
  const variants = [...new Set(t.rows.map((r) => r.variant))].sort((a, b2) => (a === "frozen" ? -1 : b2 === "frozen" ? 1 : a.localeCompare(b2)));
  const g = (v, a) => t.rows.find((r) => r.variant === v && r.attack === a) || {};
  const table = el("table", { class: "data" },
    el("thead", {}, el("tr", {}, ["Variant", "Macro-F1, no attack", "Macro-F1, sign flip", "Honest rejection", "Attackers' weight"].map((h, i) => el("th", { class: i ? "num" : null, scope: "col", text: h })))),
    el("tbody", {}, variants.map((v) => el("tr", { class: v === "frozen" ? "is-key" : null }, el("td", { text: v === "frozen" ? "Frozen FedGuard (F50)" : v }),
      el("td", { class: "num", text: fmt(g(v, "none").test_macro_f1_mean) }), el("td", { class: "num", text: fmt(g(v, "sign_flip").test_macro_f1_mean) }),
      el("td", { class: "num", text: fmt(g(v, "none").hrr_mean_mean) }), el("td", { class: "num", text: fmt(g(v, "sign_flip").attacker_share_mean_mean) })))));
  b.main.append(el("div", { class: "scroll-x" }, table));
  const f1s = t.rows.filter((r) => r.attack === "none").map((r) => r.test_macro_f1_mean);
  const r4 = g("R4 (noise_tol_z) = None", "none"), sf = g("s floor = None", "none"), fr = g("frozen", "none");
  b.main.append(say([`Macro-F1 without an attack stays between ${fmt(min(f1s))} and ${fmt(max(f1s))} for every variant.`,
    `Honest rejection: ${fmt(fr.hrr_mean_mean, 4)} frozen, ${fmt(r4.hrr_mean_mean, 4)} without R4, ${fmt(sf.hrr_mean_mean, 4)} without the s floor. The refinements buy fairness, not accuracy.`]), sourceLine([t.source]));
  b.side.append(fig(R, "e6_ablation.png", "E6: ablation of FedGuard's refinements"));
  return b.node;
}

function resE7(R, T) {
  const b = block("res-e7", "Where it breaks", "Seed 42, shared ε 3: more and more sign-flip attackers. The attackers' share of the trust weight; their share of the data is shown as the first bar of each group (FedAvg).", ["F58"], R);
  const t = T.e7_share, te = T.e7_eps;
  if (t.error) { b.main.append(tableError(t)); return b.node; }
  const fr = [...new Set(t.rows.map((r) => r.attack_fraction))].sort((a, c) => a - c);
  const rows = [];
  for (const f of fr) {
    rows.push({ group: `${Math.round(f * 100)}% attackers` });
    for (const [m, cls] of [["FedAvg", "fedavg"], ["AutoGM", "autogm"], ["FedGuard", "fedguard"]]) {
      const r = t.rows.find((x) => x.method === m && x.attack_fraction === f);
      rows.push({ label: m, cls, value: r && r.attacker_share_mean, tip: r ? [{ key: cls, label: "attackers' weight", value: fmt(r.attacker_share_mean) }, { label: "test macro-F1", value: fmt(r.test_macro_f1) }] : null });
    }
  }
  const plot = el("div", { class: "chart__plot" });
  b.main.append(el("figure", { class: "chart" }, el("figcaption", { class: "chart__title" }, el("h3", { text: "Attackers' share of the trust weight" })), plot,
    numbersTable([{ label: "Method", get: (r) => r.method }, { label: "Attackers", get: (r) => `${Math.round(r.attack_fraction * 100)}%`, num: true }, { label: "Attackers' weight", get: (r) => fmt(r.attacker_share_mean), num: true }, { label: "Macro-F1", get: (r) => fmt(r.test_macro_f1), num: true }], t.rows)));
  barChart(plot, { label: "Attackers' share of the weight by attacker fraction", max: 0.5, rows, labelW: 120 });
  const at40 = t.rows.filter((r) => Math.abs(r.attack_fraction - 0.4) < 1e-9).map((r) => r.test_macro_f1);
  const lines = [at40.length ? `At 40% attackers every method falls to test macro-F1 ${fmt(min(at40))}${min(at40) !== max(at40) ? ` to ${fmt(max(at40))}` : ""}.` : null];
  if (!te.error) {
    const g = (m, e) => te.rows.find((r) => r.method === m && +r.eps === e && r.attack === "sign_flip");
    const f8 = g("FedGuard", 8), a8 = g("AutoGM", 8);
    if (f8 && a8) lines.push(`With 30% sign flip at ε 8, FedGuard reaches ${fmt(f8.test_macro_f1)} (attackers ${fmt(f8.attacker_share_mean)}) against AutoGM's ${fmt(a8.test_macro_f1)} (attackers ${fmt(a8.attacker_share_mean)}).`);
  }
  b.main.append(say(lines), sourceLine(te.error ? [t.source] : [t.source, te.source]));
  b.side.append(fig(R, "e7_stress.png", "E7: stress tests"));
  return b.node;
}

function resLimits(R, T) {
  const b = block("res-limits", "Where FedGuard does not win", "Read from the same files. Every line here is a result the paper reports as a limit.", [], R);
  const items = [];
  const push = (text, src) => items.push(el("li", {}, el("p", { text }), sourceLine(src)));
  if (!T.e5_paired.error) {
    const d = T.e5_paired.rows.map((r) => r.fedguard_minus_autogm);
    push(`With one shared ε of 3, FedGuard is not better than AutoGM: the paired difference is ${fmt(min(d), 4)} to ${fmt(max(d), 4)} macro-F1. Every client declares about the same noise, so FedGuard has nothing extra to work with.`, [T.e5_paired.source]);
  }
  if (!T.e5.error) {
    const g = (m, a) => T.e5.rows.find((r) => r.method === m && r.attack === a);
    const A = g("AutoGM", "sign_flip"), F = g("FedGuard", "sign_flip"), V = g("FedAvg", "sign_flip");
    if (A && F && V && A.attacker_share_mean_mean >= V.attacker_share_mean_mean && F.attacker_share_mean_mean >= V.attacker_share_mean_mean) {
      const beat = A.test_macro_f1_mean > V.test_macro_f1_mean || F.test_macro_f1_mean > V.test_macro_f1_mean;
      push(`Sign-flip attackers are not stopped at one shared ε of 3: they keep ${fmt(A.attacker_share_mean_mean)} of the weight under AutoGM and ${fmt(F.attacker_share_mean_mean)} under FedGuard, at least their data share under FedAvg (${fmt(V.attacker_share_mean_mean)}). Macro-F1: FedAvg ${fmt(V.test_macro_f1_mean)}, AutoGM ${fmt(A.test_macro_f1_mean)}, FedGuard ${fmt(F.test_macro_f1_mean)}${beat ? "" : ", so neither robust server beats FedAvg here"}.`, [T.e5.source]);
    }
  }
  if (!T.e5m.error) {
    const g = (m) => T.e5m.rows.find((r) => r.method === m && r.attack === "sign_flip");
    const A = g("AutoGM"), F = g("FedGuard"), V = g("FedAvg");
    if (A && F && V) push(`Mixed privacy with 30% sign flip: both robust servers do ${F.test_macro_f1_mean < V.test_macro_f1_mean && A.test_macro_f1_mean < V.test_macro_f1_mean ? "worse" : "no better"} than plain FedAvg (FedGuard ${fmt(F.test_macro_f1_mean)}, AutoGM ${fmt(A.test_macro_f1_mean)}, FedAvg ${fmt(V.test_macro_f1_mean)}). FedGuard gives the attackers ${fmt(F.attacker_share_mean_mean)} of the weight, more than their data share under FedAvg (${fmt(V.attacker_share_mean_mean)}).`, [T.e5m.source]);
  }
  if (!T.e4_autogm_f1.error && !T.e4_fedguard_f1.error) {
    const a = T.e4_autogm_f1.rows.find((r) => +r.alpha === 100), f = T.e4_fedguard_f1.rows.find((r) => +r.alpha === 100);
    if (a && f && isNum(a["mix:1-3-8"]) && a["mix:1-3-8"] > f["mix:1-3-8"]) push(`Mixed privacy with IID clients (α 100): AutoGM scores higher macro-F1 than FedGuard (${fmt(a["mix:1-3-8"])} against ${fmt(f["mix:1-3-8"])}), even though it rejects the ε 1 clients.`, [T.e4_autogm_f1.source, T.e4_fedguard_f1.source]);
  }
  if (!T.e7_share.error) {
    const at40 = T.e7_share.rows.filter((r) => Math.abs(r.attack_fraction - 0.4) < 1e-9);
    if (at40.length) push(`At 40% attackers every method breaks: macro-F1 ${fmt(min(at40.map((r) => r.test_macro_f1)))}, the model predicts only benign traffic.`, [T.e7_share.source]);
  }
  if (!T.e7_eps.error) {
    const g = (m) => T.e7_eps.rows.find((r) => r.method === m && +r.eps === 1 && r.attack === "sign_flip");
    const F = g("FedGuard"), A = g("AutoGM"), V = g("FedAvg");
    if (F && A && V) push(`At ε 1 with 30% sign flip the noise hides the attack (seed 42): macro-F1 FedGuard ${fmt(F.test_macro_f1)}, AutoGM ${fmt(A.test_macro_f1)}, FedAvg ${fmt(V.test_macro_f1)}; attackers' weight FedGuard ${fmt(F.attacker_share_mean)}, AutoGM ${fmt(A.attacker_share_mean)}.`, [T.e7_eps.source]);
  }
  push("FedGuard forgives exactly the noise a client says it added, so it assumes honest declarations. An attacker that declares a large σ is forgiven more; a lying attacker is not evaluated, and checking a declaration is future work.", ["docs/report/07_limitations.md"]);
  b.main.append(el("ul", { class: "losses" }, items));
  b.side.remove();
  return b.node;
}

// ========================================================================================= story
async function renderStory() {
  const R = await results();
  const pe = $("story-problem-evidence"), ie = $("story-idea-evidence"), setup = $("story-setup"), honest = $("story-honest");
  if (R.error) { pe.textContent = `Could not read the results: ${R.error}`; return; }
  const w = R.tables.e5m_weights;
  if (!w.error) {
    const e1 = w.rows.find((r) => +r.eps === 1), e8 = w.rows.find((r) => +r.eps === 8);
    if (e1 && e8) pe.textContent = `Measured in our mixed-privacy runs: AutoGM gave each ε 1 client a mean weight of ${fmt(e1.AutoGM)}, each ε 8 client ${fmt(e8.AutoGM)}. FedGuard gave ${fmt(e1.FedGuard)} and ${fmt(e8.FedGuard)}. (${w.source}, Findings F55)`;
  } else pe.textContent = w.error;
  const e0 = R.tables.e0;
  if (!e0.error) ie.textContent = `Is the prediction right? Measured noise over predicted noise: ${fmt(min(e0.rows.map((r) => r.ratio_mean)), 4)} to ${fmt(max(e0.rows.map((r) => r.ratio_mean)), 4)} over ${e0.rows.reduce((a, r) => a + (r.pairs || 0), 0)} pairs. (${e0.source}, Findings F35)`;
  else ie.textContent = e0.error;

  const [a, b] = await Promise.all(AGGS.map((g) => api(`/api/demo?agg=${g}&source=results`)));
  const nmA = a.ok ? normaliseFlower(a.data) : null, nmB = b.ok ? normaliseFlower(b.data) : null;
  clear(setup);
  if (nmB) {
    const scale = R.attack_scale && R.attack_scale.scale;
    const att = nmB.attack || {};
    setup.append(el("div", { class: "scroll-x" }, el("table", { class: "data" },
      el("thead", {}, el("tr", {}, ["Client", "Role", "Privacy", "Training rows", "Declared noise radius"].map((h, i) => el("th", { class: i > 1 ? "num" : null, scope: "col", text: h })))),
      el("tbody", {}, nmB.clients.map((c) => el("tr", { class: c.role !== "other" ? "is-key" : null },
        el("td", {}, el("span", { class: "who__name" }, el("span", { class: `key key--${c.role}`, "aria-hidden": "true" }), `Client ${c.id}`)),
        el("td", { text: c.roleText }), el("td", { class: "num", text: isNum(c.eps) ? `ε ${c.eps}` : "no DP" }),
        el("td", { class: "num", text: fmtInt(c.n) }), el("td", { class: "num", text: fmt(c.radius, 2) })))))));
    setup.append(el("p", { class: "source", text: `${att.type === "gaussian" && scale ? `The attacker sends gaussian noise ${scale.gaussian} times the length of the honest update it computed (DEFAULT_SCALE in ${R.attack_scale.source}). ` : ""}From ${b.data.files["clients.json"].source}, written by the last demo run.` }));
  } else setup.append(el("p", { class: "msg msg--error", text: `The demo setup file could not be read: ${b.error || "results/demo_fedguard/clients.json is missing"}` }));

  if (nmA && nmB && nmA.done && nmB.done) {
    const A = summarise(nmA), B = summarise(nmB);
    const zero = A.attackerMax === 0 && B.attackerMax === 0;
    honest.textContent = `In the recorded demo (files written ${fmtTime(a.data.files["flower_weights.csv"].modified)}), ${zero ? "both methods gave the attacker weight 0 in every round" : `the attacker's largest weight was ${fmt(A.attackerMax)} under AutoGM and ${fmt(B.attackerMax)} under FedGuard`}. AutoGM rejected the hospital in ${A.rejected} of ${A.present} rounds, FedGuard in ${B.rejected} of ${B.present}. FedGuard keeps the hospital more often, not in every round; that is all the demo claims (Findings F52).`;
  } else honest.textContent = "The recorded demo files (results/demo_autogm and results/demo_fedguard) are missing or incomplete, so there is nothing to report here. Run the live demo to create them.";
}

// ========================================================================================== start
initMode();
initLive();
window.addEventListener("hashchange", showView);
showView();
pollStatus();
pollLive();
