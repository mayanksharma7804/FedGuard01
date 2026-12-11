"""Reliability analysis of the EXISTING results for the IJPE paper (Findings F60). No training.

1. Seed-level summaries: mean, standard deviation and 95% t-interval for every method x condition
   (centralised B0, FedAvg B1, DP-FedAvg B2, the E5 attack table, mixed privacy).
2. Test-set uncertainty: 2,000 bootstrap resamples of the test set for every run, drawn from its saved
   confusion matrix (resampling test rows = multinomial resampling of confusion-matrix cells); 95% percentile
   interval of macro-F1 and binary F1. The point estimate is checked against the stored metric first.
3. Paired comparisons on identical partitions, seeds and attackers: FedGuard minus AutoGM and FedGuard minus
   DP-FedAvg per condition (paired t-test) and pooled over conditions (paired t-test and exact Wilcoxon test).
4. Mixed privacy: trust weight of every honest client in every round, grouped by its privacy budget.
5. E0: measured / predicted noise-radius ratio.

usage: python scripts/reliability_stats.py      -> results/reliability/*.csv and summary.json
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

REPO = Path(__file__).resolve().parents[1]
RES = REPO / "results"
OUT = RES / "reliability"
B = 2000
FROZEN = '{"k_mad": 2.0, "lam_scale": 4.0, "mode": "quadrature", "noise_tol_z": 3.0, "outer": 20, "s_floor": "noise"}'
AUTOGM = '{"lam_scale": 4.0, "outer": 20}'
ATTACKS = ["none", "label_flip", "sign_flip", "gaussian"]


def t_interval(x):
    x = np.asarray(x, float)
    n = len(x)
    m = float(x.mean())
    if n < 2:
        return m, float("nan"), float("nan"), float("nan")
    sd = float(x.std(ddof=1))
    h = float(stats.t.ppf(0.975, n - 1) * sd / np.sqrt(n))
    return m, sd, m - h, m + h


def scores_from_cm(cm):
    """macro-F1 and binary (attack vs benign) F1 of one or many confusion matrices [..., C, C] (rows = truth),
    exactly as fedguard.metrics.classification_metrics computes them (zero_division = 0, class 0 = Benign)."""
    cm = np.asarray(cm, float)
    tp = np.diagonal(cm, axis1=-2, axis2=-1)
    pred, true = cm.sum(axis=-2), cm.sum(axis=-1)
    with np.errstate(divide="ignore", invalid="ignore"):
        f1 = np.where(pred + true > 0, 2 * tp / (pred + true), 0.0)
    macro = f1.mean(axis=-1)
    btp = cm[..., 1:, 1:].sum(axis=(-2, -1))
    bfn = cm[..., 1:, 0].sum(axis=-1)
    bfp = cm[..., 0, 1:].sum(axis=-1)
    prec = btp / np.maximum(btp + bfp, 1)
    rec = btp / np.maximum(btp + bfn, 1)
    binary = 2 * prec * rec / np.maximum(prec + rec, 1e-12)
    return macro, binary


def bootstrap_run(run_dir, rng):
    m = json.load(open(run_dir / "metrics_test.json"))
    cm = np.asarray(m["confusion_matrix"])
    macro0, binary0 = scores_from_cm(cm)
    if abs(macro0 - m["macro_f1"]) > 1e-9 or abs(binary0 - m["binary_f1"]) > 1e-9:
        raise SystemExit(f"{run_dir.name}: recomputed metrics differ from the stored ones")
    n = int(cm.sum())
    draws = rng.multinomial(n, (cm / n).ravel(), size=B).reshape(B, *cm.shape)
    macro, binary = scores_from_cm(draws)
    return {"macro_f1": float(macro0), "macro_lo": float(np.percentile(macro, 2.5)),
            "macro_hi": float(np.percentile(macro, 97.5)), "binary_f1": float(binary0),
            "binary_lo": float(np.percentile(binary, 2.5)), "binary_hi": float(np.percentile(binary, 97.5)),
            "n_test": n}


def label(row):
    """Method label of a master.csv row (None = not part of the paper's comparisons)."""
    agg, eps = row.aggregator, row.epsilon
    if row["name"] == "b1_fedavg":
        return "FedAvg (K=5)"
    if row["name"] == "b2_dpfedavg":
        return "DP-FedAvg (K=5)"
    if row["name"] != "k10":
        return None
    if agg == "fedavg":
        return "FedAvg, no DP" if pd.isna(eps) else "DP-FedAvg"
    if agg == "autogm" and row.agg_params == AUTOGM:
        return "AutoGM, no DP" if pd.isna(eps) else "AutoGM + DP"
    if agg == "fedguard" and row.agg_params == FROZEN:
        return "FedGuard, no DP" if pd.isna(eps) else "FedGuard + DP"
    return None


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(20261203)
    d = pd.read_csv(RES / "master.csv")
    d["method"] = d.apply(label, axis=1)
    d["eps"] = d.epsilon.fillna("none").astype(str)

    # ---------------------------------------------------------------- selected runs + per-run bootstrap
    main_share = (d.attack == "none") | (d.attack_fraction == 0.3)        # E7's 10/20/40% runs are excluded
    e5 = d[(d["name"] == "k10") & (d.alpha == 0.5) & d.method.notna() & d.seed.isin([42, 43, 44]) & main_share
           & ((d.eps == "3.0") | ((d.eps == "none") & d.method.str.contains("no DP")))]
    mixed = d[(d["name"] == "k10") & (d.alpha == 0.5) & (d.eps == "mix:1-3-8") & d.method.notna() & main_share]
    base = d[d["name"].isin(["b1_fedavg", "b2_dpfedavg"])]
    runs = []
    for exp, frame in (("E5", e5), ("mixed", mixed), ("B1/B2", base)):
        for _, r in frame.iterrows():
            boot = bootstrap_run(RES / "runs" / r.run, rng)
            runs.append({"experiment": exp, "method": r.method, "attack": r.attack, "eps": r.eps,
                         "alpha": r.alpha, "seed": int(r.seed), "run": r.run, "machine": r.machine,
                         "hrr": r.hrr_mean, "attacker_share": r.attacker_share_mean, **boot})
    b0 = []
    for s in (42, 43, 44):                                   # centralised ceiling (not in master.csv)
        boot = bootstrap_run(RES / "runs" / f"b0_centralised_seed{s}", rng)
        b0.append({"experiment": "B0", "method": "Centralised (B0)", "attack": "none", "eps": "none",
                   "alpha": np.nan, "seed": s, "run": f"b0_centralised_seed{s}", "machine": "laptop",
                   "hrr": np.nan, "attacker_share": np.nan, **boot})
    runs = pd.DataFrame(b0 + runs)
    runs.to_csv(OUT / "runs_bootstrap.csv", index=False)

    # ---------------------------------------------------------------- seed-level summaries
    rows = []
    for key, g in runs.groupby(["experiment", "method", "attack", "eps", "alpha"], dropna=False):
        out = dict(zip(["experiment", "method", "attack", "eps", "alpha"], key))
        out["n_seeds"] = len(g)
        for col in ("macro_f1", "binary_f1", "hrr", "attacker_share"):
            m, sd, lo, hi = t_interval(g[col].dropna()) if g[col].notna().any() else (np.nan,) * 4
            out.update({f"{col}_mean": m, f"{col}_sd": sd, f"{col}_ci_lo": lo, f"{col}_ci_hi": hi})
        out["test_ci_halfwidth_macro"] = float(((g.macro_hi - g.macro_lo) / 2).mean())
        out["test_ci_halfwidth_binary"] = float(((g.binary_hi - g.binary_lo) / 2).mean())
        rows.append(out)
    summary = pd.DataFrame(rows)
    summary.to_csv(OUT / "summary_by_method.csv", index=False)

    # ---------------------------------------------------------------- paired comparisons
    paired, pooled = [], {}
    for exp, frame, attacks in (("E5", runs[runs.experiment == "E5"], ATTACKS),
                                ("mixed", runs[runs.experiment == "mixed"], ["none", "sign_flip"])):
        for other in ("AutoGM + DP", "DP-FedAvg"):
            diffs_all = []
            for att in attacks:
                a = frame[(frame.method == "FedGuard + DP") & (frame.attack == att)].set_index("seed")
                b = frame[(frame.method == other) & (frame.attack == att)].set_index("seed")
                seeds = sorted(set(a.index) & set(b.index))
                for metric in ("macro_f1", "binary_f1", "hrr"):
                    diff = (a.loc[seeds, metric] - b.loc[seeds, metric]).to_numpy(float)
                    m, sd, lo, hi = t_interval(diff)
                    p = float(stats.ttest_rel(a.loc[seeds, metric], b.loc[seeds, metric]).pvalue) \
                        if len(seeds) > 1 and np.std(diff) > 0 else float("nan")
                    paired.append({"experiment": exp, "comparison": f"FedGuard + DP vs {other}", "attack": att,
                                   "metric": metric, "n_pairs": len(seeds), "mean_diff": m, "sd_diff": sd,
                                   "ci_lo": lo, "ci_hi": hi, "p_paired_t": p,
                                   "per_seed": ";".join(f"{v:+.4f}" for v in diff)})
                    if metric == "macro_f1":
                        diffs_all.extend(diff)
            diffs_all = np.asarray(diffs_all)
            m, sd, lo, hi = t_interval(diffs_all)
            pooled[f"{exp}: FedGuard + DP vs {other} (macro-F1)"] = {
                "n_pairs": int(len(diffs_all)), "mean_diff": m, "sd_diff": sd, "ci_lo": lo, "ci_hi": hi,
                "min": float(diffs_all.min()), "max": float(diffs_all.max()),
                "p_paired_t": float(stats.ttest_1samp(diffs_all, 0.0).pvalue),
                "p_wilcoxon_exact": float(stats.wilcoxon(diffs_all, method="exact").pvalue),
                "fedguard_better": int((diffs_all > 0).sum())}
    pd.DataFrame(paired).to_csv(OUT / "paired_comparisons.csv", index=False)

    # ---------------------------------------------------------------- mixed-privacy trust weights
    wrows = []
    for _, r in mixed[mixed.attack == "none"].iterrows():
        w = pd.read_csv(RES / "runs" / r.run / "weights_log.csv")
        eps_of = {c: [1.0, 3.0, 8.0][c % 3] for c in range(10)}
        w["eps_client"] = w.client.map(eps_of)
        w["method"], w["seed"] = r.method, int(r.seed)
        wrows.append(w[["method", "seed", "round", "client", "eps_client", "weight"]])
    weights = pd.concat(wrows)
    wsum = (weights.groupby(["method", "eps_client"]).weight
            .agg(client_rounds="count", mean="mean", sd="std", min="min", max="max",
                 share_below_half_fair=lambda x: float(np.mean(x < 0.05)),
                 share_exactly_zero=lambda x: float(np.mean(x == 0.0))).reset_index())
    wsum.to_csv(OUT / "mixed_weights_by_budget.csv", index=False)

    # ---------------------------------------------------------------- E0
    e0 = pd.read_csv(RES / "e0_calibration" / "e0_pairs.csv")
    e0s = {}
    for start, g in e0.groupby("start"):
        m, sd, lo, hi = t_interval(g.ratio)
        e0s[start] = {"pairs": int(len(g)), "ratio_mean": m, "ratio_sd": sd, "ci_lo": lo, "ci_hi": hi,
                      "min": float(g.ratio.min()), "max": float(g.ratio.max()),
                      "cos_mean": float(g.cos_noise_clean.mean())}

    out = {"bootstrap_resamples": B, "runs_analysed": int(len(runs)),
           "test_ci_halfwidth_macro_median": float(((runs.macro_hi - runs.macro_lo) / 2).median()),
           "test_ci_halfwidth_macro_range": [float(((runs.macro_hi - runs.macro_lo) / 2).min()),
                                             float(((runs.macro_hi - runs.macro_lo) / 2).max())],
           "pooled_paired": pooled, "e0": e0s,
           "determinism": {"same_gpu_repeat_pairs": 36, "same_gpu_max_abs_diff": 0.0,
                           "cross_gpu_pairs": 1, "cross_gpu_abs_diff": 0.0034, "source": "Findings F53"}}
    json.dump(out, open(OUT / "summary.json", "w"), indent=2)
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    sys.exit(main())
