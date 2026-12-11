"""Unit tests for the classical robust baselines added for the IJPE revision (Findings F59):
Multi-Krum, coordinate-wise median, coordinate-wise trimmed mean and FLTrust (pure NumPy, synthetic data)."""
import numpy as np
import pytest
import torch

from fedguard.aggregators import coord_median, fltrust, get_aggregator, multikrum, trimmed_mean
from fedguard.fl_sim import FLSimulation, flat
from fedguard.metrics import attacker_weight_share, honest_rejection_rate
from tests.test_engine import sim

NEW_AGGS = [{"name": "multikrum", "f": 1}, {"name": "median"}, {"name": "trimmedmean", "beta": 0.2},
            {"name": "fltrust", "root_size": 40}]


@pytest.mark.parametrize("dp", [None, {"epsilon": 3.0, "clip": 1.0}], ids=["noDP", "DP"])
@pytest.mark.parametrize("agg", NEW_AGGS, ids=[a["name"] for a in NEW_AGGS])
def test_engine_runs_every_new_baseline(agg, dp):
    """Two real federated rounds through fl_sim.py (toy data, CPU) for each baseline, with and without DP:
    the model moves, every round's logged weights form a distribution, HRR is defined."""
    s = sim(seed=1, n_clients=5, max_rounds=2, min_rounds=2, patience=5, aggregator=agg)
    if dp:
        s = FLSimulation({**s.cfg, "dp": dp}, s.data, [c.idx for c in s.clients], torch.device("cpu"),
                         log=lambda *a: None)
    g0 = flat(s.global_model)
    model, rounds, wlog, info = s.run()
    assert [r["round"] for r in rounds] == [1, 2]
    assert not torch.equal(flat(model), g0)
    for rnd in (1, 2):
        w = np.array([row["weight"] for row in wlog if row["round"] == rnd])
        assert len(w) == 5 and np.all(w >= 0) and w.sum() == pytest.approx(1.0)
    assert 0.0 <= info["hrr_mean"] <= 1.0
    if agg["name"] == "fltrust":
        assert len(s.root_idx) == 40 and s.root_idx.max() < len(s.data.y_va)     # root set = server's validation rows
        assert all("cos" in row for row in wlog)


def test_fltrust_root_set_is_fixed_by_the_seed():
    a = sim(seed=3, n_clients=4, max_rounds=1, aggregator={"name": "fltrust", "root_size": 30})
    b = sim(seed=3, n_clients=4, max_rounds=1, aggregator={"name": "fltrust", "root_size": 30})
    c = sim(seed=4, n_clients=4, max_rounds=1, aggregator={"name": "fltrust", "root_size": 30})
    assert np.array_equal(a.root_idx, b.root_idx) and not np.array_equal(a.root_idx, c.root_idx)


def honest_cloud(k=10, d=200, seed=0, spread=0.1):
    rng = np.random.default_rng(seed)
    signal = rng.normal(size=d)
    return signal, signal + spread * rng.normal(size=(k, d))


def test_registry_has_new_baselines():
    for name in ("multikrum", "median", "trimmedmean", "fltrust"):
        assert callable(get_aggregator(name))


@pytest.mark.parametrize("agg,params", [(multikrum, {"f": 3}), (coord_median, {}), (trimmed_mean, {"beta": 0.3})])
def test_weights_are_a_distribution(agg, params):
    _, X = honest_cloud()
    z, w, _ = agg(X, None, None, params)
    assert z.shape == (X.shape[1],)
    assert np.all(w >= 0) and w.sum() == pytest.approx(1.0)


def test_multikrum_drops_far_attackers():
    signal, X = honest_cloud()
    X[:3] = -10 * signal                       # three sign-flipped, scaled attackers
    z, w, info = multikrum(X, None, None, {"f": 3})
    assert np.all(w[:3] == 0) and np.allclose(w[3:], 1 / 7)
    assert np.allclose(z, X[3:].mean(axis=0))
    assert info["krum_score"].shape == (10,)


def test_multikrum_parameter_checks():
    _, X = honest_cloud(k=4)
    with pytest.raises(ValueError):
        multikrum(X, None, None, {"f": 3})     # K - f - 2 < 1


def test_median_ignores_extreme_values_and_matches_numpy():
    signal, X = honest_cloud()
    X[0] = 1e6
    z, w, _ = coord_median(X, None, None, {})
    assert np.allclose(z, np.median(X, axis=0))
    assert w[0] == pytest.approx(0.0)          # always the largest value -> never in the middle
    assert np.linalg.norm(z - signal) < 1.0


def test_median_odd_k_uses_single_middle_value():
    X = np.array([[1.0, 5.0], [2.0, 4.0], [3.0, 6.0]])
    z, w, _ = coord_median(X, None, None, {})
    assert np.allclose(z, [2.0, 5.0])
    assert np.allclose(w, [0.5, 0.5, 0.0])


def test_trimmed_mean_removes_b_largest_and_smallest():
    X = np.arange(10, dtype=float)[:, None] * np.ones((10, 3))
    z, w, _ = trimmed_mean(X, None, None, {"beta": 0.3})
    assert np.allclose(z, np.mean([3, 4, 5, 6]))
    assert np.allclose(w, [0, 0, 0, 0.25, 0.25, 0.25, 0.25, 0, 0, 0])
    with pytest.raises(ValueError):
        trimmed_mean(X, None, None, {"beta": 0.5})


def test_trimmed_mean_resists_gaussian_attackers():
    signal, X = honest_cloud()
    rng = np.random.default_rng(1)
    X[:3] = 50 * rng.normal(size=(3, X.shape[1]))
    z, w, _ = trimmed_mean(X, None, None, {"beta": 0.3})
    attackers = np.array([True] * 3 + [False] * 7)
    assert attacker_weight_share(w, attackers) < 0.1
    assert np.linalg.norm(z - signal) < 1.0


def test_fltrust_excludes_negative_cosine_and_rescales():
    signal, X = honest_cloud()
    X[:3] = -X[:3]                             # sign flip: negative cosine with the trusted direction
    X[3] *= 100                                # a huge but well-aligned update is rescaled, not trusted more
    g0 = 0.5 * signal
    z, w, info = fltrust(X, None, None, {"g0": g0})
    assert np.all(w[:3] == 0)
    assert w.sum() == pytest.approx(1.0)
    assert np.linalg.norm(z) == pytest.approx(np.linalg.norm(g0), rel=0.05)
    assert info["cos"][3] > 0.9


def test_fltrust_all_negative_gives_zero_update():
    signal, X = honest_cloud()
    z, w, _ = fltrust(-X, None, None, {"g0": signal})
    assert np.all(z == 0) and np.all(w == 0)


def test_fltrust_needs_root_update():
    _, X = honest_cloud()
    with pytest.raises(ValueError):
        fltrust(X, None, None, {})


def test_distance_rules_disfavour_noisier_honest_clients():
    """Mixed privacy in miniature: honest clients with larger DP noise are sidelined by Multi-Krum - the
    behaviour the paper measures for AutoGM - while every rule still returns a valid weight vector."""
    rng = np.random.default_rng(3)
    d = 2000
    signal = rng.normal(size=d) * 0.05
    noise_len = np.array([30.0] * 4 + [10.0] * 3 + [5.0] * 3)          # eps 1 / 3 / 8 style radii
    X = signal + (noise_len / np.sqrt(d))[:, None] * rng.normal(size=(10, d))
    _, w, _ = multikrum(X, None, None, {"f": 3})
    dropped = np.flatnonzero(w == 0)
    assert len(dropped) == 3 and set(dropped) <= {0, 1, 2, 3}      # K - m = 3 clients dropped: all among the most private
    assert honest_rejection_rate(w, np.zeros(10, bool)) == pytest.approx(0.3)
