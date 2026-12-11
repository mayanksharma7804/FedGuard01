"""Figures of the IJPE manuscript, drawn from the code and the existing results only (no training).

Figure 1  system architecture          <- drawn here from the design in src/fedguard (schematic)
Figure 2  methodology flowchart        <- drawn here from the pipeline (scripts/prepare_data.py ... fl_sim.py)
Figure 3  E0 noise-radius check        <- results/e0_calibration/e0_pairs.csv
Figure 4  E4 honest rejection          <- results/e4_conflict/{autogm,fedguard}_hrr_mean.csv
Figure 5  E5 attacks with 95% CIs      <- results/reliability/summary_by_method.csv (scripts/reliability_stats.py)
Figure 6  mixed-privacy trust weights  <- results/runs/<seed-43 mixed runs>/weights_log.csv
Equation numbers in the figures come from paper/ijpe/content.py, so they follow the manuscript.

usage: python paper/tools/make_ijpe_figures.py
IJPE rules: every chart axis is labelled; no logos; figures must be clearly visible at print size.
"""
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.patches import Ellipse, FancyArrowPatch, FancyBboxPatch, Polygon, Rectangle

REPO = Path(__file__).resolve().parents[2]
RES = REPO / "results"
OUT = REPO / "paper" / "ijpe" / "figures"
OUT.mkdir(parents=True, exist_ok=True)
sys.path.insert(0, str(REPO / "paper" / "ijpe"))
import content  # noqa: E402

EQ = content.equation_numbers()


def eqs(a, b=None):
    return f"Eq. {EQ[a]}" if b is None else f"Eqs. {EQ[a]}-{EQ[b]}"

plt.rcParams.update({
    "font.family": "serif", "font.serif": ["Times New Roman", "DejaVu Serif"], "mathtext.fontset": "stix",
    "font.size": 9, "axes.titlesize": 9, "axes.labelsize": 9, "legend.fontsize": 8,
    "xtick.labelsize": 8, "ytick.labelsize": 8, "savefig.dpi": 300,
})
COLORS = {"FedAvg, no DP": "#9aa3b5", "DP-FedAvg": "#2b3f63", "AutoGM + DP": "#e69a2e", "FedGuard + DP": "#22958a"}
EPS_COL = {1.0: "#1f6fb2", 3.0: "#9a9a9a", 8.0: "#d1495b"}


def save(fig, name, pad=0.1):
    fig.savefig(OUT / name, bbox_inches="tight", pad_inches=pad, facecolor="white")
    plt.close(fig)
    print("wrote", name)


def fig_e0():
    df = pd.read_csv(RES / "e0_calibration" / "e0_pairs.csv")
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(5.9, 2.05), gridspec_kw={"width_ratios": [1.2, 1]})
    cols = {0.5: "#22958a", 1.0: "#5a4e7c", 2.0: "#e0604a"}
    for start, mk, name in (("init", "o", "untrained"), ("warm", "^", "trained")):
        for s, col in cols.items():
            d = df[(df.start == start) & (df.sigma == s)]
            a1.scatter(d.predicted, d.measured, s=12, marker=mk, color=col, alpha=0.75,
                       label=f"$\\sigma$ = {s:g}, {name}")
    m = df.predicted.max() * 1.05
    a1.plot([0, m], [0, m], "k--", lw=0.8, label="measured = predicted")
    a1.set_xlabel(f"predicted noise radius $r_k$ ({eqs('radius')})")
    a1.set_ylabel("measured noise length")
    a1.set_ylim(-0.6, 17.0); a1.set_yticks([0, 5, 10, 15])     # headroom so the legend sits above the points
    a1.legend(frameon=False, fontsize=6.5, loc="upper left", ncol=2, columnspacing=0.8, handletextpad=0.3,
              borderaxespad=0.3)
    a1.set_title("(a)")
    data = [df[df.start == st].ratio.values for st in ("init", "warm")]
    bp = a2.boxplot(data, widths=0.5, patch_artist=True, medianprops={"color": "k"})
    for patch, col in zip(bp["boxes"], ("#cfe0f1", "#d6ead0")):
        patch.set_facecolor(col)
    a2.set_xticks([1, 2]); a2.set_xticklabels(["untrained model", "after 5 FedAvg rounds"])
    a2.axhline(1.0, color="k", ls="--", lw=0.8)
    a2.set_xlabel("starting model (75 pairs each)")
    a2.set_ylabel("measured / predicted")
    a2.set_title("(b)")
    fig.tight_layout(w_pad=1.5)
    save(fig, "e0.png")


def fig_hrr():
    cols = ["inf", "3", "1", "mix:1-3-8"]
    labels = ["no DP", "$\\epsilon$ = 3", "$\\epsilon$ = 1", "mixed"]
    fig, axes = plt.subplots(1, 2, figsize=(6.1, 1.85))
    for ax, name, title in zip(axes, ("autogm", "fedguard"), ("(a) AutoGM", "(b) FedGuard")):
        t = pd.read_csv(RES / "e4_conflict" / f"{name}_hrr_mean.csv")
        M = t[cols].values.astype(float)
        im = ax.imshow(M, cmap="Reds", vmin=0, vmax=0.5, aspect="auto")
        for i in range(M.shape[0]):
            for j in range(M.shape[1]):
                ax.text(j, i, f"{M[i, j]:.2f}", ha="center", va="center", fontsize=8,
                        color="white" if M[i, j] > 0.3 else "black")
        ax.set_xticks(range(4)); ax.set_xticklabels(labels)
        ax.set_yticks(range(3)); ax.set_yticklabels([f"{a:g}" for a in t.alpha])
        ax.set_xlabel("privacy setting")
        ax.set_title(title)
    axes[0].set_ylabel("non-IID level $\\alpha$")
    axes[1].set_ylabel("non-IID level $\\alpha$")
    fig.subplots_adjust(wspace=0.35)
    cb = fig.colorbar(im, ax=axes, fraction=0.03, pad=0.02)
    cb.set_label("honest rejection rate")
    save(fig, "hrr.png")


def fig_e5():
    s = pd.read_csv(RES / "reliability" / "summary_by_method.csv")
    s = s[s.experiment == "E5"]
    methods = ["FedAvg, no DP", "DP-FedAvg", "AutoGM + DP", "FedGuard + DP"]
    attacks = [("none", "none"), ("label_flip", "label flip"), ("sign_flip", "sign flip"), ("gaussian", "Gaussian")]
    metrics = [("macro_f1", "test macro-F1", "(a)"), ("binary_f1", "test binary F1", "(b)"),
               ("attacker_share", "attackers' weight share", "(c)")]
    fig, axes = plt.subplots(1, 3, figsize=(6.4, 2.1))
    x = np.arange(len(attacks)); wd = 0.2
    for ax, (m, ylab, tag) in zip(axes, metrics):
        for i, meth in enumerate(methods):
            vals, lo, hi = [], [], []
            for a, _ in attacks:
                r = s[(s.method == meth) & (s.attack == a)].iloc[0]
                v = float(r[f"{m}_mean"])
                l, h = r[f"{m}_ci_lo"], r[f"{m}_ci_hi"]
                vals.append(v)
                # 3-seed t-intervals can leave the metric's range; draw them clipped to [0, 1]
                lo.append(0.0 if pd.isna(l) else max(v - max(float(l), 0.0), 0.0))
                hi.append(0.0 if pd.isna(h) else max(min(float(h), 1.0) - v, 0.0))
            ax.bar(x + (i - 1.5) * wd, vals, wd, yerr=[lo, hi], color=COLORS[meth], label=meth, capsize=1.3,
                   error_kw={"lw": 0.6})
        ax.set_xticks(x); ax.set_xticklabels([a for _, a in attacks], fontsize=7)
        ax.set_xlabel("attack (30% of clients)", fontsize=8)
        ax.set_ylabel(ylab); ax.set_title(tag)
        ax.set_ylim(0, 1.02 if m == "binary_f1" else None)
        if m == "attacker_share":
            ax.axhline(0.3, color="k", ls=":", lw=0.7)
    h, l = axes[0].get_legend_handles_labels()
    fig.tight_layout(rect=(0, 0.1, 1, 1), w_pad=1.0)
    fig.legend(h, l, loc="lower center", ncol=4, frameon=False, fontsize=8)
    save(fig, "e5.png")


def fig_weights():
    runs = {"(a) AutoGM": "k10_a0.5_k10_e5_autogm-lam4_eps1-3-8_c2_s43_90cedf",
            "(b) FedGuard": "k10_a0.5_k10_e5_fedguard-k2-lam4-quadrature-r4z3-sfnoise_eps1-3-8_c2_s43_24b0d6"}
    eps_of = {c: [1.0, 3.0, 8.0][c % 3] for c in range(10)}
    fig, axes = plt.subplots(1, 2, figsize=(5.9, 1.9), sharey=True)
    for ax, (title, run) in zip(axes, runs.items()):
        w = pd.read_csv(RES / "runs" / run / "weights_log.csv")
        for c in range(10):
            d = w[w.client == c]
            e = eps_of[c]
            ax.plot(d["round"], d.weight, color=EPS_COL[e], lw=1.5 if e == 1.0 else 0.9, alpha=0.9,
                    label=f"$\\epsilon$ = {e:g}" if c in (0, 1, 2) else None)
        ax.axhline(0.1, color="k", ls=":", lw=0.7)
        ax.axhline(0.05, color="k", ls="--", lw=0.7)
        ax.set_title(title); ax.set_xlabel("training round")
        ax.set_ylim(-0.01, 0.34)
    axes[0].set_ylabel("trust weight of a client")
    axes[0].legend(frameon=False, loc="upper left", ncol=3, title="client's privacy budget", title_fontsize=7,
                   columnspacing=0.9, handlelength=1.4, fontsize=7)
    axes[1].text(40, 0.106, "fair share 1/K", ha="right", va="bottom", fontsize=7)
    axes[1].text(40, 0.056, "rejection threshold 0.5/K", ha="right", va="bottom", fontsize=7)
    fig.tight_layout()
    save(fig, "weights.png")


# ------------------------------------------------------------------------------------------------ schematics
INK, TEAL, BLUE, GREY = "#262626", "#1f7f75", "#3d5d8c", "#6b6b6b"


def _canvas(w, h):
    """Axes in inches (1 data unit = 1 inch at print width w), so font sizes are the printed sizes."""
    fig = plt.figure(figsize=(w, h))
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, w); ax.set_ylim(0, h); ax.set_aspect("equal"); ax.axis("off")
    return fig, ax


def _box(ax, cx, cy, w, h, text="", fc="white", ec=INK, ls="-", lw=0.8, fs=7, r=0.035, z=2, spacing=1.3, **txt):
    ax.add_patch(FancyBboxPatch((cx - w / 2, cy - h / 2), w, h, boxstyle=f"round,pad=0,rounding_size={r}",
                                fc=fc, ec=ec, lw=lw, ls=ls, zorder=z))
    if text:
        ax.text(cx, cy, text, ha="center", va="center", fontsize=fs, color=INK, linespacing=spacing, zorder=z + 1, **txt)


def _oval(ax, cx, cy, w, h, text, **kw):            # flowchart terminator
    _box(ax, cx, cy, w, h, text, r=h / 2, **kw)


def _diamond(ax, cx, cy, w, h, text, fs=7):        # flowchart decision
    ax.add_patch(Polygon([(cx, cy + h / 2), (cx + w / 2, cy), (cx, cy - h / 2), (cx - w / 2, cy)], closed=True,
                         fc="#fbf6ea", ec=INK, lw=0.8, zorder=2))
    ax.text(cx, cy, text, ha="center", va="center", fontsize=fs, color=INK, linespacing=1.2, zorder=3)


def _data(ax, cx, cy, w, h, text, fs=7, skew=0.1, spacing=1.3):  # flowchart input/output
    x0, x1, y0, y1 = cx - w / 2, cx + w / 2, cy - h / 2, cy + h / 2
    ax.add_patch(Polygon([(x0 + skew, y1), (x1, y1), (x1 - skew, y0), (x0, y0)], closed=True, fc="#eef2f8",
                         ec=INK, lw=0.8, zorder=2))
    ax.text(cx, cy, text, ha="center", va="center", fontsize=fs, color=INK, linespacing=spacing, zorder=3)


def _cylinder(ax, cx, cy, w, h, text, fc="#dfe7f2", ec=BLUE, fs=7.5):   # data store
    e = h * 0.26
    y0, y1 = cy - h / 2, cy + h / 2
    ax.add_patch(Ellipse((cx, y0 + e / 2), w, e, fc=fc, ec=ec, lw=0.8, zorder=2))
    ax.add_patch(Rectangle((cx - w / 2, y0 + e / 2), w, h - e, fc=fc, ec="none", zorder=2.1))
    for x in (cx - w / 2, cx + w / 2):
        ax.plot([x, x], [y0 + e / 2, y1 - e / 2], color=ec, lw=0.8, zorder=2.2)
    ax.add_patch(Ellipse((cx, y1 - e / 2), w, e, fc=fc, ec=ec, lw=0.8, zorder=2.3))
    ax.text(cx, cy - e / 4, text, ha="center", va="center", fontsize=fs, color=INK, zorder=3)


def _arrow(ax, pts, color=INK, lw=0.8, head=True):
    """Orthogonal connector through pts; arrowhead on the last segment."""
    xs, ys = zip(*pts)
    if not head:
        ax.plot(xs, ys, color=color, lw=lw, zorder=1, solid_capstyle="butt")
        return
    if len(pts) > 2:
        ax.plot(xs[:-1], ys[:-1], color=color, lw=lw, zorder=1, solid_capstyle="butt")
    ax.add_patch(FancyArrowPatch(pts[-2], pts[-1], arrowstyle="-|>", mutation_scale=7, color=color, lw=lw,
                                 shrinkA=0, shrinkB=0, zorder=1))


def _label(ax, x, y, text, fs=6.5, ha="center", va="center", color=INK, **kw):
    ax.text(x, y, text, fontsize=fs, ha=ha, va=va, color=color, zorder=4, **kw)


def fig_architecture():
    """Three-tier architecture, compact (about 6.2 x 2.25 in at print size)."""
    W, H = 6.7, 2.42
    fig, ax = _canvas(W, H)
    X0, X1 = 0.80, 6.22
    yd, agg_top, agg_bot, cl_top, cl_bot = 2.21, 1.85, 1.02, 0.74, 0.08
    ycl = (cl_top + cl_bot) / 2
    for y, name in ((yd, "Distribution\ntier"), ((agg_top + agg_bot) / 2, "Aggregation\ntier"), (ycl, "Client\ntier")):
        _label(ax, 0.38, y, name, fs=7.5, fontweight="bold", color=GREY, linespacing=1.2)
    # distribution tier
    _box(ax, (X0 + X1) / 2, yd, X1 - X0, 0.30,
         "Global model update  $w^{t+1} = w^{t} + z$;   validation macro-F1 and early stopping;   "
         "broadcast of $w^{t+1}$", fc="#f1f1f1", ec=GREY, fs=7.5)
    # aggregation tier: four server modules, alternated 20 times per round
    ax.add_patch(FancyBboxPatch((X0, agg_bot), X1 - X0, agg_top - agg_bot, boxstyle="round,pad=0,rounding_size=0.04",
                                fc="#eef6f5", ec=TEAL, lw=0.9, zorder=0.5))
    mods = [f"Noise-radius predictor:\n$r_k$ from declared $\\theta_k$ ({eqs('radius')})",
            f"Effective radius and\nresidual ({eqs('reff', 'residual')})",
            f"Allowance and trust\nweights ({eqs('allowance', 'weights')})",
            f"Weighted geometric\nmedian $z$ ({eqs('weiszfeld')})"]
    mw, mh = 1.17, 0.44
    my = agg_bot + 0.08 + mh / 2
    gap = (X1 - X0 - 0.2 - 4 * mw) / 3
    mx = [X0 + 0.1 + mw / 2 + i * (mw + gap) for i in range(4)]
    for x, t in zip(mx, mods):
        _box(ax, x, my, mw, mh, t, ec=TEAL, fs=7)
    for i in range(3):
        _arrow(ax, [(mx[i] + mw / 2, my), (mx[i + 1] - mw / 2, my)])
    loop_y = my + mh / 2 + 0.13
    _arrow(ax, [(mx[3] - 0.25, my + mh / 2), (mx[3] - 0.25, loop_y), (mx[1] + 0.25, loop_y), (mx[1] + 0.25, my + mh / 2)])
    _label(ax, (mx[1] + mx[3]) / 2, loop_y + 0.065, "alternated 20 times per round", style="italic")
    _arrow(ax, [(mx[3] + 0.3, my + mh / 2), (mx[3] + 0.3, yd - 0.15)])
    _label(ax, mx[3] + 0.36, (agg_top + yd - 0.15) / 2, "$z$, $a$", ha="left", fs=7)
    # client tier: each organisation inside its own trust boundary
    cw = 1.55
    cxs = [X0 + cw / 2, X0 + cw / 2 + cw + 0.22, X1 - cw / 2]
    for x, k in zip(cxs, ("1", "2", "K")):
        kt = "$K$" if k == "K" else k
        _box(ax, x, ycl, cw, cl_top - cl_bot, fc="#f4f7fb", ec=BLUE, ls=(0, (4, 2)), lw=0.9, z=0.5)
        _label(ax, x - cw / 2 + 0.07, cl_top - 0.1, f"Client {kt}", fs=7, ha="left", fontweight="bold")
        _cylinder(ax, x - cw / 2 + 0.3, ycl - 0.08, 0.36, 0.40, f"$\\mathcal{{D}}_{{{k}}}$", fs=7)
        mxc = x + cw / 2 - 0.47
        _box(ax, mxc, ycl - 0.05, 0.80, 0.42, "CNN-LSTM\nwith DP-SGD", ec=BLUE, fs=7)
        _arrow(ax, [(x - cw / 2 + 0.48, ycl - 0.08), (mxc - 0.40, ycl - 0.08)])
        _arrow(ax, [(mxc, ycl + 0.16), (mxc, agg_bot)])
        _label(ax, mxc + 0.06, (cl_top + agg_bot) / 2 + 0.02, f"$x_{{{k}}}$, $\\theta_{{{k}}}$", ha="left", fs=7)
    _label(ax, (cxs[1] + cw / 2 + cxs[2] - cw / 2) / 2, ycl, "$\\cdots$", fs=12)
    # broadcast back to the clients
    _arrow(ax, [(X1, yd), (6.46, yd), (6.46, ycl), (X1, ycl)])
    _label(ax, 6.56, (yd + ycl) / 2, "broadcast $w^{t+1}$ to all clients", rotation=270)
    save(fig, "architecture.png", pad=0.02)


def fig_flowchart():
    """Methodology flowchart (about 6.3 x 2.85 in at print size)."""
    W, H = 6.62, 3.00
    fig, ax = _canvas(W, H)
    box = lambda *a, **k: _box(*a, spacing=1.22, **k)
    xa, xb, xc = 1.03, 3.27, 5.40
    wa, wb, wc = 1.90, 1.94, 1.80
    pitch, bh = 0.40, 0.285
    ry = [H - 0.40 - i * pitch for i in range(7)]
    for x, t in ((xa, "Data preparation (once)"), (xb, "Federated round $t$ (clients)"),
                 (xc, "Noise-aware aggregation (server)")):
        _label(ax, x, H - 0.13, t, fs=8, fontweight="bold")
    # data preparation
    _oval(ax, xa, ry[0], 0.72, 0.22, "Start")
    _data(ax, xa, ry[1], wa, bh, "NF-UNSW-NB15-v2 flow records\n(2,390,275 flows)")
    box(ax, xa, ry[2], wa, bh, "Drop IPs, ports and DNS ID; log-transform;\nremove duplicates (104,022 flows)")
    box(ax, xa, ry[3], wa, bh, "Split 72/8/20; fit the scaler on training\ndata; cap at 20,000 flows per class")
    box(ax, xa, ry[4], wa, bh, f"Dirichlet($\\alpha$) partition across $K$ clients;\n"
                                f"calibrate $\\sigma_k$ ({eqs('account', 'sampling')})")
    _arrow(ax, [(xa, ry[0] - 0.11), (xa, ry[1] + bh / 2)])
    for i in (1, 2, 3):
        _arrow(ax, [(xa, ry[i] - bh / 2), (xa, ry[i + 1] + bh / 2)])
    xab = (xa + wa / 2 + xb - wb / 2) / 2
    _arrow(ax, [(xa + wa / 2, ry[4]), (xab, ry[4]), (xab, ry[0]), (xb - wb / 2, ry[0])])
    # federated round, client side
    box(ax, xb, ry[0], wb, bh, "Clients receive the global\nmodel $w^{t}$ from the server")
    box(ax, xb, ry[1], wb, bh, f"Local DP-SGD on $\\mathcal{{D}}_k$: $E$ = 5 epochs,\n"
                                f"clipping $C$, noise $\\sigma_k$ ({eqs('dpsgd')})")
    box(ax, xb, ry[2], wb, bh, f"Byzantine clients (30%): label flip,\nsign flip or Gaussian update ({eqs('attacks')})",
         ls=(0, (4, 2)), fc="#fdf1ee")
    box(ax, xb, ry[3], wb, bh, "Send update $x_k^{t}$ and declared\nsettings $\\theta_k$ to the server")
    for i in (0, 1, 2):
        _arrow(ax, [(xb, ry[i] - bh / 2), (xb, ry[i + 1] + bh / 2)])
    xbc = (xb + wb / 2 + xc - wc / 2) / 2
    _arrow(ax, [(xb + wb / 2, ry[3]), (xbc, ry[3]), (xbc, ry[0]), (xc - wc / 2, ry[0])])
    # server side
    srv = dict(fc="#eef6f5", ec=TEAL)
    box(ax, xc, ry[0], wc, bh, f"Predict noise radius $r_k$ from $\\theta_k$\n({eqs('radius')}); start with $a_k = 1/K$", **srv)
    box(ax, xc, ry[1], wc, bh, f"Effective radius, residual, allowance\nand trust weights ({eqs('reff', 'weights')})", **srv)
    box(ax, xc, ry[2], wc, bh, f"Weighted geometric median $z$\n({eqs('weiszfeld')})", **srv)
    dh = 0.29
    _diamond(ax, xc, ry[3], 1.45, dh, "20 alternations?")
    box(ax, xc, ry[4], wc, bh, "Update $w^{t+1} = w^{t} + z$;\nvalidation macro-F1")
    _diamond(ax, xc, ry[5], 1.05, dh, "Stop?")
    _label(ax, xc + 0.56, ry[5] - 0.02, "patience 15\nor $t$ = 40", ha="left", va="center", style="italic",
           linespacing=1.15)
    box(ax, xc, ry[6], wc, bh, f"Evaluate the best model on the\ntest split ({eqs('macro', 'hrr')})")
    _oval(ax, xb, ry[6], 0.72, 0.22, "End")
    for i in (0, 1):
        _arrow(ax, [(xc, ry[i] - bh / 2), (xc, ry[i + 1] + bh / 2)])
    _arrow(ax, [(xc, ry[2] - bh / 2), (xc, ry[3] + dh / 2)])
    _arrow(ax, [(xc, ry[3] - dh / 2), (xc, ry[4] + bh / 2)])
    _label(ax, xc + 0.06, (ry[3] - dh / 2 + ry[4] + bh / 2) / 2, "Yes", ha="left", style="italic")
    xr = xc + wc / 2 + 0.15
    _arrow(ax, [(xc + 0.725, ry[3]), (xr, ry[3]), (xr, ry[1]), (xc + wc / 2, ry[1])])
    _label(ax, xc + 0.78, ry[3] + 0.07, "No", ha="left", style="italic")
    _arrow(ax, [(xc, ry[4] - bh / 2), (xc, ry[5] + dh / 2)])
    _arrow(ax, [(xc, ry[5] - dh / 2), (xc, ry[6] + bh / 2)])
    _label(ax, xc + 0.06, (ry[5] - dh / 2 + ry[6] + bh / 2) / 2, "Yes", ha="left", style="italic")
    _arrow(ax, [(xc - 0.525, ry[5]), (xab, ry[5]), (xab, ry[4])])
    _label(ax, (xab + xc - 0.525) / 2 + 0.15, ry[5] + 0.075, "No: next round, $t \\leftarrow t + 1$", style="italic")
    _arrow(ax, [(xc - wc / 2, ry[6]), (xb + 0.36, ry[6])])
    save(fig, "flowchart.png", pad=0.02)


if __name__ == "__main__":
    which = sys.argv[1:] or ["architecture", "flowchart", "e0", "hrr", "e5", "weights"]
    for name in which:
        globals()[f"fig_{name}"]()
