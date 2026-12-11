"""Our federated-learning engine (plan Phase 4, Figure 9.1). One Windows process, no Ray, deterministic.

Each round:
  1. every client starts from the current global weights
  2. trains `local_epochs` epochs on its own partition (plain SGD, or DP-SGD with Opacus when dp.epsilon is set)
  3. sends delta = local - global plus declared metadata (n, lr, sigma, C, B, T)
  4. the server aggregates the deltas (FedAvg / AutoGM / FedGuard) and adds the result to the global model
  5. the global model is evaluated on the VALIDATION split; the best round is kept (early stopping)
At the end the best global model is evaluated once on the TEST split - same protocol as B0.
"""
import copy
import os
import time
import zlib
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import torch
import torch.nn as nn
from torch.nn.utils import parameters_to_vector

from fedguard import attacks, dp
from fedguard.aggregators import get_aggregator
from fedguard.metrics import attacker_weight_share, honest_rejection_rate
from fedguard.model import build_model
from fedguard.train import class_weights, evaluate, make_loader, make_optimizer, train_epoch


class PauseRequested(Exception):
    """Raised after a round's checkpoint is saved when a pause was requested (safe to stop the machine)."""


@dataclass
class Client:
    cid: int
    idx: np.ndarray                     # row indices into the training split
    is_attacker: bool = False
    meta: dict = field(default_factory=dict)

    @property
    def n(self):
        return len(self.idx)


def flat(model) -> torch.Tensor:
    return parameters_to_vector([p.detach() for p in model.parameters()]).clone()


def set_flat(model, vec: torch.Tensor) -> None:
    """COPY `vec` into the model's parameters.

    Do NOT use torch's vector_to_parameters here: it makes the parameters *views* of `vec`, so training
    the model would silently modify `vec` (the global model) in place. That bug turned FedAvg into
    sequential training across clients and was caught by the Flower parity check (Findings F24).
    """
    i = 0
    with torch.no_grad():
        for p in model.parameters():
            k = p.numel()
            p.copy_(vec[i:i + k].view_as(p))
            i += k
    if i != vec.numel():
        raise ValueError(f"vector has {vec.numel()} values but the model has {i} parameters")


def round_seed(seed: int, rnd: int, cid: int) -> int:
    """Deterministic, distinct seed for every (run seed, round, client)."""
    return zlib.crc32(f"{seed}-{rnd}-{cid}".encode()) & 0x7FFFFFFF


def poison_delta(delta: torch.Tensor, attack_cfg: dict, rs: int) -> torch.Tensor:
    """Model poisoning of one update (sign_flip / gaussian). Shared by our engine and the Flower client, so both
    send exactly the same poisoned update for the same (seed, round, client)."""
    scale = attacks.attack_scale(attack_cfg)
    if attack_cfg["type"] == "sign_flip":
        return attacks.sign_flip(delta, scale)
    if attack_cfg["type"] != "gaussian":
        raise ValueError(f"'{attack_cfg['type']}' is not a model-poisoning attack")
    gen = torch.Generator(device=delta.device)
    gen.manual_seed(rs ^ 0xA77AC)
    std = scale * float(delta.norm()) / np.sqrt(delta.numel())     # length = scale x honest length
    return std * torch.randn(delta.shape, generator=gen, device=delta.device, dtype=delta.dtype)


class FLSimulation:
    def __init__(self, cfg, data, parts, device, log=print):
        self.cfg, self.data, self.device, self.log = cfg, data, device, log
        self.clients = [Client(k, np.asarray(p)) for k, p in enumerate(parts)]
        attacks.validate(cfg["attack"])
        self.attack = cfg["attack"]["type"]
        if self.attack != "none":                    # fixed set of attackers for the whole run
            mask = attacks.choose_attackers(len(self.clients), cfg["attack"]["fraction"], cfg["seed"])
            for c, m in zip(self.clients, mask):
                c.is_attacker = bool(m)
        self.is_attacker = np.array([c.is_attacker for c in self.clients])
        self.dp = dp.is_dp(cfg)
        for c in self.clients:                       # sigma fixed once per client for the whole budget
            c.meta = dp.client_privacy_plan(c.n, cfg, c.cid)
        self.aggregate = get_aggregator(cfg["fl"]["aggregator"]["name"])
        self.root_idx = None
        if cfg["fl"]["aggregator"]["name"] == "fltrust":   # FLTrust's small clean root set, held by the server
            n_root = int(cfg["fl"]["aggregator"].get("root_size", 100))
            rng = np.random.default_rng(zlib.crc32(f"fltrust-root-{cfg['seed']}".encode()))
            self.root_idx = np.sort(rng.choice(len(data.y_va), n_root, replace=False))
        w = class_weights(data.y_tr, data.n_classes, cfg["train"]["class_weight"])
        self.loss_fn = nn.CrossEntropyLoss(weight=None if w is None else w.to(device))
        torch.manual_seed(cfg["seed"])
        self.global_model = build_model(data.n_features, data.n_classes, **cfg["model"]).to(device)
        self.d = sum(p.numel() for p in self.global_model.parameters())

    # ------------------------------------------------------------------ client side
    def local_train(self, client: Client, global_vec: torch.Tensor, rnd: int) -> dict:
        t, f = self.cfg["train"], self.cfg["fl"]
        model = copy.deepcopy(self.global_model)
        set_flat(model, global_vec)
        rs = round_seed(self.cfg["seed"], rnd, client.cid)
        torch.manual_seed(rs)                                   # dropout masks of this client/round
        y = self.data.y_tr[client.idx]
        if client.is_attacker and self.attack == "label_flip":
            y = attacks.label_flip(y)                         # data poisoning: attacks relabelled benign
        loader = make_loader(self.data.X_tr[client.idx], y, t["batch_size"], shuffle=True, seed=rs, device=self.device)
        opt = make_optimizer(model, t["lr"])
        if self.dp:
            p = client.meta
            model, opt, loader = dp.make_private(model, opt, loader, p["sigma"], p["C"],
                                                 noise_seed=rs ^ 0x5EED, device=self.device)
            steps, batch = p["T"], p["B"]                     # Opacus' Poisson batches / expected batch size
        else:
            steps, batch = len(loader) * f["local_epochs"], t["batch_size"]
        losses = [train_epoch(model, loader, opt, self.loss_fn, self.device) for _ in range(f["local_epochs"])]
        delta = flat(model) - global_vec
        if client.is_attacker and self.attack in ("sign_flip", "gaussian"):
            delta = self.poison(delta, rs)                    # model poisoning; declared meta stays honest-looking
        meta = {"n": client.n, "lr": t["lr"], "sigma": client.meta["sigma"], "C": client.meta["C"],
                "B": batch, "T": steps}
        return {"delta": delta, "loss": float(np.mean(losses)), "meta": meta}

    def poison(self, delta: torch.Tensor, rs: int) -> torch.Tensor:
        return poison_delta(delta, self.cfg["attack"], rs)

    def server_update(self, global_vec: torch.Tensor, rnd: int, steps: int) -> np.ndarray:
        """FLTrust's trusted reference update g0: the server trains the current global model on its root set
        (rows of the validation split, which the server already holds for early stopping) without DP, with the
        clients' learning rate and the same number of local steps as the median client this round."""
        t = self.cfg["train"]
        model = copy.deepcopy(self.global_model)
        set_flat(model, global_vec)
        rs = round_seed(self.cfg["seed"], rnd, 10_000)              # distinct from every client id
        torch.manual_seed(rs)
        loader = make_loader(self.data.X_va[self.root_idx], self.data.y_va[self.root_idx], t["batch_size"],
                             shuffle=True, seed=rs, device=self.device)
        opt = make_optimizer(model, t["lr"])
        for _ in range(max(1, int(np.ceil(steps / len(loader))))):
            train_epoch(model, loader, opt, self.loss_fn, self.device)
        return (flat(model) - global_vec).cpu().numpy()

    # ------------------------------------------------------------------ server side
    def noise_radius(self, meta) -> float:
        """Declared expected DP-noise length in the update: lr*sigma*C*sqrt(T*d)/B (0 without DP)."""
        return dp.noise_radius(meta, self.d)

    def privacy_report(self, rounds_run: int) -> dict:
        """epsilon per client for the rounds actually run (<= the target, which covers fl.max_rounds)."""
        if not self.dp:
            return {"epsilon_target": None, "epsilon_spent_max": None}
        spent = [dp.epsilon_spent(c.meta["sigma"], c.meta["q"], c.meta["T"] * rounds_run, c.meta["delta"])
                 for c in self.clients]
        return {"epsilon_target": max(c.meta["target_epsilon"] for c in self.clients),
                "epsilon_target_per_client": [c.meta["target_epsilon"] for c in self.clients],
                "epsilon_spent_max": max(spent),
                "epsilon_spent_per_client": spent, "delta_per_client": [c.meta["delta"] for c in self.clients],
                "sigma_per_client": [c.meta["sigma"] for c in self.clients], "clip": self.clients[0].meta["C"],
                "rounds_budget": self.cfg["fl"]["max_rounds"]}

    def run(self, checkpoint=None, should_pause=None, before_client=None):
        """checkpoint: path of a per-round checkpoint; if it exists the run resumes after its last round.
        Every round is deterministic given the global model (seeds per round/client), so a resumed run gives
        the same result as an uninterrupted one. should_pause(): checked after each saved round.
        before_client(): called before every client's local training (the thermal guard waits there while
        the laptop is too hot; waiting does not change any result)."""
        f, t = self.cfg["fl"], self.cfg["train"]
        g = flat(self.global_model)
        best = {"f1": -1.0, "round": 0, "vec": g.clone()}
        bad, rounds, weights_log, start = 0, [], [], 1
        prev_seconds = 0.0
        if checkpoint is not None and Path(checkpoint).exists():
            ck = torch.load(checkpoint, map_location=g.device, weights_only=False)
            g, best, bad = ck["g"].to(g.device), ck["best"], ck["bad"]
            best["vec"] = best["vec"].to(g.device)
            rounds, weights_log, start, prev_seconds = ck["rounds"], ck["weights_log"], ck["round"] + 1, ck["seconds"]
            set_flat(self.global_model, g)
            self.log(f"  resumed from checkpoint after round {ck['round']} (best {best['f1']:.4f} at round {best['round']})")
        t_start = time.perf_counter() - prev_seconds
        stopped = bool(rounds) and bad >= f["patience"] and len(rounds) >= f["min_rounds"]
        for rnd in range(start, f["max_rounds"] + 1):
            if stopped:
                break
            t0 = time.perf_counter()
            outs, waited = [], 0.0
            for c in self.clients:
                if before_client is not None:
                    w0 = time.perf_counter()
                    before_client()
                    waited += time.perf_counter() - w0
                outs.append(self.local_train(c, g, rnd))
            X = torch.stack([o["delta"] for o in outs]).cpu().numpy()
            n = np.array([o["meta"]["n"] for o in outs], dtype=float)
            r = np.array([self.noise_radius(o["meta"]) for o in outs])
            agg_params = f["aggregator"]
            if self.root_idx is not None:                           # FLTrust: server's own root update
                steps = int(np.median([o["meta"]["T"] for o in outs]))
                agg_params = {**agg_params, "g0": self.server_update(g, rnd, steps)}
            z, w, info = self.aggregate(X, n, r, agg_params)
            g = g + torch.as_tensor(z, dtype=g.dtype, device=g.device)
            set_flat(self.global_model, g)
            train_s = time.perf_counter() - t0 - waited          # compute time only (thermal waits excluded)

            val = evaluate(self.global_model, self.data.X_va, self.data.y_va, self.data.classes,
                           self.device, t["eval_batch"])
            improved = val["macro_f1"] > best["f1"] + 1e-4
            if improved:
                best = {"f1": val["macro_f1"], "round": rnd, "vec": g.clone()}
                bad = 0
            else:
                bad += 1
            rounds.append({"round": rnd, "val_macro_f1": val["macro_f1"], "val_accuracy": val["accuracy"],
                           "val_benign_fpr": val["benign_fpr"], "client_loss_mean": float(np.mean([o["loss"] for o in outs])),
                           "update_norm": float(np.linalg.norm(z)), "round_seconds": train_s,
                           "hrr": honest_rejection_rate(w, self.is_attacker),
                           "attacker_share": attacker_weight_share(w, self.is_attacker)})
            for c, o, wi, xi in zip(self.clients, outs, w, X):
                row = {"round": rnd, "client": c.cid, "weight": float(wi), "n": c.n,
                       "is_attacker": c.is_attacker, "delta_norm": float(np.linalg.norm(xi)),
                       "client_loss": o["loss"], "declared_radius": float(r[c.cid])}
                for key in ("dist", "r_eff", "residual", "excess", "cos", "krum_score"):   # aggregator diagnostics
                    if key in info:
                        row[key] = float(info[key][c.cid])
                if "s" in info:
                    row["allowance_s"] = float(info["s"])
                weights_log.append(row)
            self.log(f"  round {rnd:3d}/{f['max_rounds']}  client loss {rounds[-1]['client_loss_mean']:.4f}  "
                     f"val macro-F1 {val['macro_f1']:.4f}  best {best['f1']:.4f} (round {best['round']})  "
                     f"patience {bad}/{f['patience']}{'  *new best' if improved else ''}  ({train_s:.1f}s"
                     + (f", cooled {waited:.0f}s)" if waited >= 1 else ")")
                     + (f"  weights max {w.max():.2f} HRR {rounds[-1]['hrr']:.2f}" if f["aggregator"]["name"] != "fedavg" else "")
                     + (f" attacker share {rounds[-1]['attacker_share']:.2f}" if self.attack != "none" else ""))
            if bad >= f["patience"] and rnd >= f["min_rounds"]:
                self.log(f"  early stop at round {rnd} (best round {best['round']}, val macro-F1 {best['f1']:.4f})")
                stopped = True
            if checkpoint is not None:
                tmp = Path(str(checkpoint) + ".tmp")
                torch.save({"g": g, "best": best, "bad": bad, "rounds": rounds, "weights_log": weights_log,
                            "round": rnd, "seconds": time.perf_counter() - t_start}, tmp)
                os.replace(tmp, checkpoint)                    # atomic: never a half-written checkpoint
            if not stopped and should_pause is not None and should_pause():
                self.log(f"  PAUSED after round {rnd} (checkpoint saved; the run resumes from here)")
                raise PauseRequested(rnd)

        set_flat(self.global_model, best["vec"])
        info = {"best_round": best["round"], "rounds_run": len(rounds), "best_val_macro_f1": best["f1"],
                "train_seconds_total": time.perf_counter() - t_start,
                "seconds_per_round_mean": float(np.mean([x["round_seconds"] for x in rounds])),
                "n_params": self.d, "client_sizes": [c.n for c in self.clients],
                "attackers": [c.cid for c in self.clients if c.is_attacker],
                "hrr_mean": float(np.mean([x["hrr"] for x in rounds])),
                "attacker_share_mean": float(np.mean([x["attacker_share"] for x in rounds])),
                "declared_radius_per_client": [self.noise_radius({**c.meta}) for c in self.clients],
                **self.privacy_report(len(rounds))}
        return self.global_model, rounds, weights_log, info
