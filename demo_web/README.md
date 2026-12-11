# FedGuard demo page

A local web page for presenting FedGuard. It has four views:

- **Live demo:** runs the Flower demo for real, AutoGM first and then FedGuard, and shows each round as it finishes.
- **Replay:** plays back a finished AutoGM run and the FedGuard run that matches it.
- **Results:** the main experiment results.
- **How it works:** the idea behind FedGuard and the demo setup.

Every number on the page is read from the repo's files when the page loads. The page never trains on its own
and never edits research code, configs or results. The one exception is the live demo: the demo script itself
rewrites `results/demo_*`, as described below.

## Start

From `Project_Final`:

```
.venv\Scripts\python.exe demo_web\serve.py
```

This opens http://127.0.0.1:8765 in the browser. If port 8765 is taken, the next free port up to 8775 is used, and
the address is printed in the window. To start it without opening a browser, add `--no-browser`. Press Ctrl+C in
the window to stop it; a live demo that is still running is stopped too.

It uses no new packages: the Python standard library and PyYAML, which is already in `requirements.txt`. The page
loads nothing from the internet. Its two fonts are local `.woff2` files in `static/fonts/` (Host Grotesk and
Atkinson Hyperlegible Mono, both under the SIL Open Font License).

## Live demo

**Start the live demo** runs `powershell -ExecutionPolicy Bypass -File scripts\windows\demo_flower.ps1
-Aggregator autogm -NoDashboard`, then the same command with `-Aggregator fedguard`. The two runs never overlap.

- **During a run** the page shows:
  - the script's real output, with each Flower message shown once;
  - the progress of each run;
  - per round, every client's trust weight and the validation macro-F1, read from `results/demo_<agg>/flower_weights.csv` and `flower_rounds.csv`.
- **When a client fails a round** (for example, CUDA out of memory), the page says so and shades that round on the charts.
- **When both runs finish**, a summary compares them: how often each method rejected the hospital, the attacker's
  weight and the final macro-F1. The summary stays on the page until the next run starts.
- **Start is refused** while training jobs or other Flower processes are running (Findings F25), or when less than
  6 GB of memory is free. Under 8 GB free, the page shows a warning.
- **The page stops a run itself** if free memory falls below 1 GB during it, and says why.
- **The laptop stays awake** while a run is going (it went to sleep mid-run on 9 Dec).
- **Stop** asks for a second press. It then ends the script and every Flower process.

**Each live run replaces the files in `results/demo_autogm/` and `results/demo_fedguard/`.** The demo script
always writes there, and those files are the evidence for Findings F52. Before a run starts, the page copies them
to `demo_web/live_runs/<time>/before/`. Each run's own files and full raw output are kept in
`demo_web/live_runs/<time>/`. To put the earlier files back:

```
Copy-Item demo_web\live_runs\<time>\before\demo_autogm\* results\demo_autogm\ -Force
Copy-Item demo_web\live_runs\<time>\before\demo_fedguard\* results\demo_fedguard\ -Force
```

Before presenting, close other programs (browser tabs, IDEs) and plug in the charger. The five Flower clients need
several GB of memory at once:

- A run on 9 Dec 2026 that started with about 4 GB free ran out of memory, and several clients failed with CUDA errors.
- A test the same evening started with 5.5 GB free. Free memory fell to 0.6 GB within 65 seconds, before round 1, and the run was stopped.

## Replay

**Run pairs.** Each pair is an AutoGM run and a FedGuard run from `results/runs/` with the same setting. The pair must also match on:

- data split, seed, privacy and attack;
- the AutoGM and FedGuard settings of `configs/demo_autogm.yaml` and `configs/fedguard_frozen.yaml`.

Only runs listed in `results/master.csv` are used.

**What is played back.** The page plays back `weights_log.csv` and `rounds.csv` and reads `metrics_test.json` and `meta.json`.

**No model files.** No AutoGM, FedGuard or FedAvg model file exists: `scripts/run_experiments.py` deletes the
checkpoint when a run finishes, and the Flower demo saves no model. The page says this on the Replay view.

The recorded Flower demo (`results/demo_*`) can also be replayed.

## Where the numbers come from

**Results view.** The tables in:

- `results/b0_centralised`, `b1_fedavg`, `b2_dpfedavg`;
- `results/e0_calibration`, `e4_conflict`, `e5_attacks`, `e5_mixed_privacy`, `e6_ablation`, `e7_stress`.

Each block also shows the matching figures from `results/figures/`. It names the files it read and the Findings entries (titles read from `Findings.md`).

**The attacker's noise scale.** `DEFAULT_SCALE` in `src/fedguard/attacks.py`, read without importing the code.

**When a file is missing or unreadable,** the page shows an error in its place, never a guessed value.

## Files

- `serve.py`: the local server. It runs the demo script and reads the files, and listens on 127.0.0.1 only.
- `static/index.html`, `app.css`, `tokens.css`, `base.css`: the page and its styles, with light and dark modes.
- `static/app.js`: the views. `duel.js`: the side-by-side AutoGM and FedGuard charts and the summary.
  `charts.js`: the line and bar charts. `util.js`: helpers.
- `live_runs/`: one folder per live run (ignored by git).
