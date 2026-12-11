"""Server-side aggregation rules. PURE NumPy - no PyTorch, no Flower - so the same function is used by our
engine (fl_sim.py) and by the Flower strategy wrapper, and can be unit-tested on synthetic vectors.

Every aggregator has the same signature:

    z, weights, info = aggregate(X, n, r, params)

    X       (K, d) float array - one row per client = that client's update (delta = local - global)
    n       (K,)   number of training samples each client used
    r       (K,)   each client's DECLARED expected DP-noise radius (0 when there is no DP)
    params  dict   aggregator settings from the config
    z       (d,)   the aggregated update the server adds to the global model
    weights (K,)   the weight each client received (sums to 1) - logged every round
    info    dict   extra diagnostics (distances, residuals, ...)

Reference: the project guide's Appendix A (tested there on synthetic data), adapted to this signature.
"""
import numpy as np


def fedavg(X, n, r=None, params=None):
    """Sample-weighted mean (McMahan et al., ref [5]). One extreme update can move it anywhere."""
    X = np.asarray(X, dtype=np.float64)
    n = np.asarray(n, dtype=np.float64)
    w = n / n.sum()
    return w @ X, w, {}


def project_simplex(v):
    """Euclidean projection of v onto {a : a >= 0, sum(a) = 1} (Duchi et al., 2008)."""
    v = np.asarray(v, dtype=np.float64)
    u = np.sort(v)[::-1]
    css = np.cumsum(u)
    k = np.arange(1, v.size + 1)
    rho = np.nonzero(u * k > (css - 1.0))[0][-1]
    theta = (css[rho] - 1.0) / (rho + 1.0)
    return np.maximum(v - theta, 0.0)


def weighted_geomed(X, w, z0=None, iters=100, tol=1e-7, eps=1e-10):
    """Weighted geometric median via Weiszfeld iterations: repeatedly average the points with weights
    w_k / ||x_k - z||, so far-away points pull less than in a mean."""
    w = np.asarray(w, dtype=np.float64)
    z = np.average(X, axis=0, weights=w) if z0 is None else z0.copy()
    for _ in range(iters):
        dist = np.linalg.norm(X - z, axis=1)
        beta = w / np.maximum(dist, eps)
        z_new = beta @ X / beta.sum()
        if np.linalg.norm(z_new - z) <= tol * max(1.0, np.linalg.norm(z)):
            return z_new
        z = z_new
    return z


def autogm(X, n=None, r=None, params=None):
    """AutoGM (Li, Ngai, Voigt 2023, ref [13]):  min_{z, a in simplex}  sum_k a_k ||z - x_k|| + (lam/2)||a||^2.
    Alternates (1) z = a-weighted geometric median, (2) a = simplex projection of -dist/lam (far clients get
    less weight, beyond a threshold zero). lam = lam_scale * median distance, so it is scale-free
    (implementation choice; the paper treats lam as a user hyper-parameter -> tuned on validation).
    AutoGM ignores the declared noise r: an honest client that adds a lot of DP noise looks 'far'."""
    p = params or {}
    lam_scale, outer = float(p.get("lam_scale", 1.0)), int(p.get("outer", 20))
    lam_abs = p.get("lam")                     # fixed absolute lambda (as in Blades) - used for the cross-check
    X = np.asarray(X, dtype=np.float64)
    K = len(X)
    a = np.full(K, 1.0 / K)
    z = weighted_geomed(X, a)
    d = np.linalg.norm(X - z, axis=1)
    for _ in range(outer):
        d = np.linalg.norm(X - z, axis=1)
        lam = float(lam_abs) if lam_abs is not None else lam_scale * max(np.median(d), 1e-12)
        a = project_simplex(-d / lam)
        z = weighted_geomed(X, a, z0=z)
    d = np.linalg.norm(X - z, axis=1)
    return z, a, {"dist": d}


def fedguard(X, n=None, r=None, params=None):
    """FedGuard = AutoGM whose trust weights are computed on the displacement that the client's DECLARED DP
    noise and normal non-IID spread cannot explain (paper rule e_k = max(0, dist_k - r_k - s), refined):

      R1  r_eff: the centre z = sum_j b_j x_j is itself noisy, so the noise in (x_k - z) has expected squared
          length (1 - b_k)^2 r_k^2 + sum_{j != k} b_j^2 r_j^2   (b = effective Weiszfeld weights).
          params use_r_eff=False uses r_k alone (ablation).
      R2  mode 'quadrature': residual = sqrt(dist^2 - r_eff^2) (noise ~90 deg to the signal in high d);
          mode 'linear': residual = dist - r_eff (closest to the paper's text).
      R3  allowance s = median(residual) + k_mad * 1.4826 * MAD(residual), from noise-cleaned residuals.
      R4  noise_tol_z (optional): also forgive z standard deviations of the noise LENGTH itself:
          ||noise|| ~ r_eff +/- r_eff/sqrt(2d)  ->  linear: - z*r_eff/sqrt(2d);
          ||noise||^2 ~ r_eff^2 +/- r_eff^2*sqrt(2/d)  ->  quadrature: - z*r_eff^2*sqrt(2/d) inside the root.
      s_floor 'noise' (optional, Findings F31/F46): s is never smaller than ONE standard deviation of the noise
          in the residual estimate of the median client - quadrature r_eff*(2/d)^(1/4), linear r_eff/sqrt(2d).
          Without it, when more than half of the residuals are 0 (common under DP, where they are hidden by
          noise), median = MAD = 0, so s = 0 and lam -> 0: any client with a small, honest non-IID residual
          gets weight 0 (a cliff). The floor is 0 without DP, so non-DP behaviour is unchanged.
    Excess e = max(0, residual - s); trust a = simplex projection of -e / (lam_scale * s)."""
    p = params or {}
    lam_scale, k_mad = float(p.get("lam_scale", 1.0)), float(p.get("k_mad", 2.0))
    outer, mode = int(p.get("outer", 20)), p.get("mode", "quadrature")
    use_r_eff, z_tol = bool(p.get("use_r_eff", True)), p.get("noise_tol_z")
    z_tol = 0.0 if z_tol is None else float(z_tol)
    s_floor = p.get("s_floor")
    if mode not in ("linear", "quadrature"):
        raise ValueError(f"unknown fedguard mode '{mode}'")
    if s_floor not in (None, "noise"):
        raise ValueError(f"unknown fedguard s_floor '{s_floor}' (None or 'noise')")
    X = np.asarray(X, dtype=np.float64)
    K, dim = X.shape
    r = np.zeros(K) if r is None else np.asarray(r, dtype=np.float64)
    a = np.full(K, 1.0 / K)
    z = weighted_geomed(X, a)
    info = {}
    for _ in range(outer):
        d = np.linalg.norm(X - z, axis=1)
        if use_r_eff:
            b = a / np.maximum(d, 1e-10)
            b = b / b.sum()                                         # effective linear weights of the centre
            tot = np.sum(b ** 2 * r ** 2)
            r_eff = np.sqrt(np.maximum(0.0, (1 - b) ** 2 * r ** 2 + tot - b ** 2 * r ** 2))
        else:
            r_eff = r
        if mode == "linear":
            res = np.maximum(0.0, d - r_eff - z_tol * r_eff / np.sqrt(2 * dim))
        else:
            res = np.sqrt(np.maximum(0.0, d ** 2 - r_eff ** 2 - z_tol * r_eff ** 2 * np.sqrt(2.0 / dim)))
        med = np.median(res)
        mad = 1.4826 * np.median(np.abs(res - med))
        s = med + k_mad * mad
        if s_floor == "noise":
            unit = (2.0 / dim) ** 0.25 if mode == "quadrature" else 1.0 / np.sqrt(2.0 * dim)
            s = max(s, float(np.median(r_eff)) * unit)
        e = np.maximum(0.0, res - s)
        lam = lam_scale * max(s, 1e-12)
        a = project_simplex(-e / lam)
        z = weighted_geomed(X, a, z0=z)
        info = {"dist": d, "r_eff": r_eff, "residual": res, "s": s, "excess": e}
    return z, a, info


def too_clean(dist, r, d_params, z_score=6.0):
    """Optional consistency check (future work, paper section 7): in high dimension the length of Gaussian
    noise concentrates tightly around r, so a client that declares radius r but sends an update much CLEANER
    than that is suspicious (e.g. an attacker who declares large sigma but adds no noise)."""
    spread = (np.asarray(r, dtype=np.float64) / np.sqrt(d_params)) / np.sqrt(2.0)
    return np.asarray(dist) < (np.asarray(r) - z_score * spread)


# ---------------------------------------------------------------------------------------------------------------
# Classical robust baselines (IJPE revision, Findings F59). None of them uses the declared noise r.
# For the coordinate-wise rules (median, trimmed mean) there is no per-client weight, so the logged "weight" of a
# client is its INFLUENCE SHARE: the fraction of coordinates in which its value enters the aggregate, divided by
# the number of values that enter each coordinate. Shares sum to 1, so HRR (share < 0.5/K) and the attackers'
# weight share are computed exactly as for the weight-based rules.
# ---------------------------------------------------------------------------------------------------------------
def multikrum(X, n=None, r=None, params=None):
    """Multi-Krum (Blanchard et al. 2017, ref [11]): score each client by the summed squared distance to its
    K - f - 2 nearest neighbours, keep the m clients with the lowest scores (default m = K - f) and average them.
    f = number of Byzantine clients the server assumes (set to the true attacker count, which favours Krum)."""
    p = params or {}
    X = np.asarray(X, dtype=np.float64)
    K = len(X)
    f = int(p.get("f", 3))
    m = int(p.get("m", K - f))
    if not (0 <= f and K - f - 2 >= 1 and 1 <= m <= K):
        raise ValueError(f"multikrum needs K - f - 2 >= 1 and 1 <= m <= K (K={K}, f={f}, m={m})")
    sq = np.sum(X * X, axis=1)
    d2 = np.maximum(sq[:, None] + sq[None, :] - 2.0 * X @ X.T, 0.0)     # squared pairwise distances
    nb = K - f - 2
    scores = np.array([np.sort(np.delete(d2[i], i))[:nb].sum() for i in range(K)])
    chosen = np.argsort(scores, kind="stable")[:m]
    w = np.zeros(K)
    w[chosen] = 1.0 / m
    return w @ X, w, {"krum_score": scores}


def _coordinate_shares(ranks, keep_lo, keep_hi, K):
    """Influence share of every client for a coordinate-wise rule that keeps ranks keep_lo..keep_hi-1."""
    kept = (ranks >= keep_lo) & (ranks < keep_hi)
    return kept.sum(axis=1) / (kept.shape[1] * (keep_hi - keep_lo))


def coord_median(X, n=None, r=None, params=None):
    """Coordinate-wise median (Yin et al. 2018, ref [12]). For even K the two middle values are averaged."""
    X = np.asarray(X, dtype=np.float64)
    K = len(X)
    z = np.median(X, axis=0)
    ranks = np.argsort(np.argsort(X, axis=0, kind="stable"), axis=0, kind="stable")
    lo, hi = ((K - 1) // 2, (K - 1) // 2 + 1) if K % 2 else (K // 2 - 1, K // 2 + 1)
    return z, _coordinate_shares(ranks, lo, hi, K), {}


def trimmed_mean(X, n=None, r=None, params=None):
    """Coordinate-wise trimmed mean (Yin et al. 2018, ref [12]): per coordinate drop the b = floor(beta*K)
    largest and b smallest values and average the rest (beta = 0.3 removes 3 + 3 of 10 clients)."""
    p = params or {}
    X = np.asarray(X, dtype=np.float64)
    K = len(X)
    b = int(np.floor(float(p.get("beta", 0.3)) * K))
    if K - 2 * b < 1:
        raise ValueError(f"trimmed_mean: beta={p.get('beta')} trims every client (K={K})")
    order = np.sort(X, axis=0)
    z = order[b:K - b].mean(axis=0)
    ranks = np.argsort(np.argsort(X, axis=0, kind="stable"), axis=0, kind="stable")
    return z, _coordinate_shares(ranks, b, K - b, K), {}


def fltrust(X, n=None, r=None, params=None):
    """FLTrust (Cao et al. 2021, ref [14]). The server trains the current global model on a small clean root
    dataset; its update g0 (params['g0'], supplied by the engine every round) is the trusted direction.
    trust_k = ReLU(cos(x_k, g0)); every update is rescaled to the length of g0; aggregate = trust-weighted mean.
    If no client has a positive cosine the round's aggregate is zero (the global model is not changed)."""
    p = params or {}
    if "g0" not in p:
        raise ValueError("fltrust needs the server's root update params['g0'] (set by the engine each round)")
    X = np.asarray(X, dtype=np.float64)
    g0 = np.asarray(p["g0"], dtype=np.float64)
    g0n = float(np.linalg.norm(g0))
    norms = np.linalg.norm(X, axis=1)
    cos = (X @ g0) / np.maximum(norms * g0n, 1e-12)
    ts = np.maximum(cos, 0.0)
    if ts.sum() <= 0.0:
        return np.zeros(X.shape[1]), np.zeros(len(X)), {"cos": cos}
    scaled = X * (g0n / np.maximum(norms, 1e-12))[:, None]
    w = ts / ts.sum()
    return w @ scaled, w, {"cos": cos}


AGGREGATORS = {"fedavg": fedavg, "autogm": autogm, "fedguard": fedguard, "multikrum": multikrum,
               "median": coord_median, "trimmedmean": trimmed_mean, "fltrust": fltrust}


def get_aggregator(name):
    try:
        return AGGREGATORS[name]
    except KeyError:
        raise ValueError(f"unknown aggregator '{name}'; available: {sorted(AGGREGATORS)}") from None
