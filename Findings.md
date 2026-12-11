# FedGuard - Findings log

Every finding of the project, in the order we found it: **what we did, what we found, the evidence,
and what we decided**. This file feeds the report (Methodology, Results, Limitations) and the viva.
It is updated after every phase.

**Status (19 Nov 2026):** all experiments complete (144 / 144 queue runs; results F50-F58). The 20-round runs of 21-31 Oct are superseded (F46); F42-F45 are kept only as a record.

| ID | Phase | Finding (one line) | Type |
|---|---|---|---|
| [F01](#f01) | Plan | AutoGM wrongly rejects many honest DP clients (synthetic check) | Method |
| [F02](#f02) | Plan | FedGuard rejects a very private honest client when the others are quiet; fix R4 has a trade-off | Method |
| [F03](#f03) | 1 | The laptop's Store Python 3.14 is too new; project pinned to Python 3.11 via uv | Setup |
| [F04](#f04) | 1 | torch 2.14.1 has no CUDA 12.8 build; cu126 used instead | Setup |
| [F05](#f05) | 1 | Flower 1.39 runs on native Windows without Ray, after 3 fixes | Setup |
| [F06](#f06) | 1 | DP-SGD is ~5x slower on CPU than GPU; ~15 min per DP run on the RTX 3050 | Measurement |
| [F07](#f07) | 2 | 95.5% of NF-UNSW-NB15-v2 rows are duplicates once identifiers are removed | Data |
| [F08](#f08) | 2 | `DNS_QUERY_ID` is a hidden identifier that masked 131k duplicate benign rows | Data |
| [F09](#f09) | 2 | All attack flows come from 4 of the 40 source IPs | Data |
| [F10](#f10) | 2 | 1,563 feature vectors carry more than one label | Data |
| [F11](#f11) | 2 | A float32 collision leaked 1 test row into training; fixed | Leakage |
| [F12](#f12) | 2 | Rare classes become tiny after cleaning (Worms: 10 test rows) | Data |
| [F13](#f13) | 2 | Our numbers will not be directly comparable with papers that skip de-duplication | Evaluation |
| [F14](#f14) | 2 | Training set is ~45k rows, so runs are ~2-3x faster than first estimated | Measurement |
| [F15](#f15) | 2 | The CICIoT2023 copy is a third-party pre-split subset (open check) | Data |
| [F16](#f16) | 3 | Without privacy noise, GPU and CPU are equally fast; 3 parallel runs give ~1.9x throughput | Measurement |
| [F17](#f17) | 3 | Same seed gives bit-identical training on the GPU | Reproducibility |
| [F18](#f18) | 3 | Early stopping with patience 10 cut plain-SGD training short; first class-weight comparison was unfair | Method |
| [F19](#f19) | 3 | Fair grid: no class weights + lr 0.2 is best (val macro-F1 0.632); the early "sqrt wins" result reversed | Method |
| [F20](#f20) | 3 | Class weights trade precision for rare-class recall and lower macro-F1 | Method |
| [F21](#f21) | 3 | Long parallel runs heat the laptop (GPU 86 C) and slow epochs up to ~3x | Measurement |
| [F22](#f22) | 3 | **B0 ceiling: test macro-F1 0.597 +/- 0.004**, binary F1 0.912, benign FPR 0.068 | Result |
| [F23](#f23) | 3 | Exploits absorbs most rare-attack errors; 47% of Analysis attacks are missed as Benign | Result |
| [F24](#f24) | 4 | **Critical engine bug caught by the Flower parity check: clients were trained one after another, not with FedAvg** | Bug |
| [F25](#f25) | 4 | 5 local Flower SuperNodes + 2 training jobs ran the laptop out of RAM and killed both jobs | Measurement |
| [F26](#f26) | 4 | After the fix, our engine and Flower agree to 1e-16 over 5 rounds | Verification |
| [F27](#f27) | 4 | 5 local epochs per round beats 1 or 2 at equal compute and needs ~45 rounds instead of ~170 | Method |
| [F28](#f28) | 4 | Non-IID FedAvg curves have deep temporary dips; patience 8 stopped runs early, so B1 was re-run with patience 15 | Method |
| [F29](#f29) | 4 | **B1: FedAvg matches B0 with IID clients (0.603) but loses 0.06 at alpha 0.5 and 0.16 at alpha 0.1**; rare classes held by one small client disappear | Result |
| [F30](#f30) | 5 | Per-example gradient norms: median ~1-4 with a heavy tail; my first measurement was 512x too big (wrong loss reduction) | Measurement |
| [F31](#f31) | 7 (prep) | Synthetic unit tests: without R4, quadrature FedGuard rejects the most private honest client in 30-50% of seeds; linear + R4 has its own failure | Method |
| [F32](#f32) | 5 | A DP round costs ~65-80 s (2.5-3x a plain round); a 40-round DP run ~45-55 min | Measurement |
| [F33](#f33) | 5 | Clipping norm C = 2 chosen on validation (0.264 vs 0.21-0.23); DP at epsilon 3 costs a lot: val macro-F1 ~0.26 vs ~0.57 without DP | Method |
| [F34](#f34) | 5 | **E0 caught a bug: the declared noise radius was 5-20% too small** because Opacus samples with q = 1/ceil(n/B), not B/n; fixed and regression-tested | Bug |
| [F35](#f35) | 5 | **E0: the noise-radius formula predicts the real DP noise to within 1% (kappa = 1.00)**; noise is orthogonal to the signal (cos ~ 0) | Result |
| [F36](#f36) | 5 | With one shared epsilon every client gets almost the same noise radius, whatever its size; FedGuard's idea needs a mixed-privacy scenario | Method |
| [F37](#f37) | 6 (prep) | Our AutoGM matches the Blades benchmark's AutoGM (AutoGM's first author) to 1e-11 on identical inputs | Verification |
| [F38](#f38) | 5 | **B2: privacy is very costly here - macro-F1 0.51 (no DP) -> 0.25 (eps 8) -> 0.22 (eps 3) -> 0.18 (eps 1)**; rare attack classes vanish, attack-vs-benign detection mostly survives | Result |
| [F39](#f39) | 6 | **AutoGM under DP has no good lambda: small lambda collapses onto one client (HRR 0.90), large lambda lets sign-flip attackers keep ~32% of the weight**; lambda_scale = 4 chosen | Result |
| [F40](#f40) | 6 | Fast plan (team request): fewer attacker fractions, seeds and epsilon levels; ~2-2.5 days of GPU instead of ~6 | Decision |
| [F41](#f41) | 6 | A charger connect/disconnect burst made the NVIDIA driver fail; both trainings hung silently for ~3 h 50 min; watchdog added | Measurement |
| [F42](#f42) | 7 | ~~B5 FedGuard grid at 20 rounds~~ - superseded by F46 | Superseded |
| [F43](#f43) | 8 | ~~E5 ablation at 20 rounds, seed 42~~ - superseded by F46 | Superseded |
| [F44](#f44) | 8 | Figure fixes (31 Oct); figures built from 20-round runs are superseded by F46 | Superseded |
| [F45](#f45) | 9 | ~~Mixed-eps test at 20 rounds~~ - superseded by F46; its main claim is reversed (F47) | Superseded |
| [F46](#f46) | 6-9 | **The 20-round / patience-5 / min-5 setting stopped DP runs during their "all Benign" warm-up; 40 rounds beat 20 in 31 of 32 paired configs (+0.063 macro-F1); 129 runs superseded** | Bug |
| [F47](#f47) | 9 | **Under mixed privacy AutoGM gives weight 0 to the four MOST private (eps 1) clients, not the eps 8 ones as F45 said; FedGuard keeps them** | Result |
| [F48](#f48) | 7 | FedGuard's allowance s collapses to 0 under DP (more than half the residuals are hidden by noise); optional floor s_floor = "noise" added and tuned on validation | Method |
| [F49](#f49) | 6-9 | On this laptop the CPU (not the GPU) overheats: 95 C with 2 jobs; 1 job + turbo off + 2 threads + thermal guard keeps it at <= ~80 C with the same throughput | Measurement |
| [F50](#f50) | 7 | **FedGuard settings frozen on validation: quadrature + R4 + s floor, lambda_scale 4 (mean val macro-F1 0.1780, honest rejection 0.005); at one shared eps 3 no setting excludes sign-flip attackers (26-29% weight)** | Decision |
| [F51](#f51) | 6-9 | The separate thermal-guard process died when a Claude Code session ended and left its pause file behind: training waited ~40 min until the laptop was shut down; guard moved into the training process, jobs launched through WMI | Incident |
| [F52](#f52) | 8 | Live demo with the frozen settings: AutoGM rejects the eps-1 "hospital" in 10 of 10 rounds (weight 0.05), FedGuard in 5 of 10 (mean weight 0.148); both give the attacker 0 | Result |
| [F53](#f53) | 6-9 | **Same run on two Kaggle T4s: bit-identical (20 of 20 pairs); Kaggle T4 vs laptop RTX 3050: test macro-F1 differs by 0.0034 (1 pair) - below the seed spread** | Measurement |
| [F54](#f54) | 8 | **E5 main table (shared eps 3): FedGuard and AutoGM tied on every attack (paired differences -0.018 to +0.011); both stop gaussian attackers, neither sign-flip or label-flip attackers** | Result |
| [F55](#f55) | 8 | **Mixed privacy (core claim): AutoGM gives every eps-1 client weight 0 (HRR 0.400); FedGuard gives every honest client ~its fair share (HRR 0.004) at equal macro-F1; with 30% sign flip both robust aggregators fall below FedAvg** | Result |
| [F56](#f56) | 8 | **E4: AutoGM's honest rejection is 0.27-0.36 even without DP and 0.40 under mixed privacy; FedGuard <= 0.10 everywhere; without DP at alpha 0.1 FedGuard 0.209 vs AutoGM 0.099 macro-F1** | Result |
| [F57](#f57) | 8 | E6 ablation: no single refinement changes macro-F1 beyond the seed spread; removing the s floor or R4 raises honest rejection; without R1 FedGuard reduces to equal weights | Result |
| [F58](#f58) | 8 | E7 stress: FedGuard gives attackers less weight than AutoGM at every attacker share (10-40%) and helps most at eps 8; everything breaks at 40% attackers | Result |
| [F59](#f59) | IJPE | IJPE revision: four classical robust baselines implemented and tested (Multi-Krum, coordinate median, trimmed mean, FLTrust) and a 184-run queue prepared - NOT run (team decision, 3 Dec 2026); the paper uses existing results only | Decision |
| [F60](#f60) | IJPE | Reliability of the existing results: FedGuard vs AutoGM at shared eps 3 is a tie (+0.000 [-0.004, +0.005], 12 pairs); mixed-privacy HRR gain -0.396 [-0.409, -0.383] (p < 0.001); test-set bootstrap half-width ~0.003 under DP | Result |

---

## Before implementation (planning stage, synthetic data)

### F01
**AutoGM wrongly rejects many honest clients when they add DP noise (synthetic logic check).**
- **What we did:** Ran the guide's reference AutoGM and FedGuard code on synthetic rounds: 4,000-dimensional updates, 10 clients, 3 sign-flip attackers who also add DP noise and declare a normal sigma, honest clients with different privacy levels, 10 seeds per noise level.
- **What we found:** AutoGM (lambda x1) wrongly rejected **57-86%** of honest clients at every noise level. With lambda x3 it rejected fewer (up to **29%**) but gave attackers up to **~10%** of the weight at high noise. FedGuard (linear and quadrature) kept both near **0%** in this setting. This is the conflict the paper describes (Gap 1).
- **Evidence:** Implementation plan, section 12.3 and Figure 12.2.
- **Decision / impact:** Synthetic data follows FedGuard's own assumptions, so this only shows the logic is right. The real proof must come from IDS experiments (E4, E5).

### F02
**FedGuard can reject a very private honest client when all the other clients are quiet; the fix (R4) has a trade-off.**
- **What we did:** Tested a second scenario: 9 low-noise honest clients + 1 very private honest client, 200 seeds.
- **What we found:** The guide's FedGuard rejected the private client in **55.5%** (quadrature) / **54.0%** (linear) of seeds. Cause: the 9 quiet clients have near-identical residuals, so the allowance *s* collapses to ~0, while the private client's noise length naturally wobbles by a few percent of a large radius. Adding a per-client noise-length tolerance (**R4**, z = 3) cut this to **0.5%**, and a far attacker still got zero weight in every seed. **Trade-off:** in the F01 scenario, quadrature + R4 let attackers take **6-15%** weight at the highest noise levels; linear + R4 kept attackers at 0% but rejected up to **7%** of honest clients.
- **Evidence:** Implementation plan, section 12.3, Figures 12.2-12.3.
- **Decision / impact:** R4 is a *candidate*. Ablation E6 decides on real data whether to use it and in which mode. Report the result either way.

---

## Phase 1 - Setup and foundations

### F03
**The laptop's default Python (Microsoft Store, 3.14) is too new for the project.**
- **What we did:** Checked installed tools before setup.
- **What we found:** `python` pointed to the Store's Python 3.14.2. Several packages (Ray, some ML libraries) lag behind new Python versions.
- **Decision / impact:** uv creates `.venv` with **Python 3.11.17** inside the project; the Store Python is never used. Same tool works on Windows and Linux.

### F04
**torch 2.14.1 has no CUDA 12.8 wheel; the setup script would have failed.**
- **What we did:** Ran `scripts/windows/setup_windows.ps1` (which defaulted to the cu128 index), then listed the available builds on download.pytorch.org.
- **What we found:** For torch 2.14.1 on Windows / Python 3.11 only **cpu, cu126, cu130, cu132** exist. cu130/cu132 need NVIDIA drivers >= 580; this laptop has **566.07** (CUDA 12.7).
- **Decision / impact:** The script now uses **cu126**. Result: `torch 2.14.1+cu126`, `cuda True (RTX 3050 Laptop GPU)`.

### F05
**Flower 1.39 works on native Windows in deployment mode (no Ray, no WSL) after three fixes.**
- **What we did:** Wrote a small Flower app (`flower_check/`) and a script that starts 1 SuperLink + 2 SuperNodes and runs 3 FedAvg rounds.
- **What we found:**
  1. SuperLink/SuperNode start a helper called `flower-superexec` by name, so `.venv\Scripts` must be on PATH (else `FileNotFoundError: [WinError 2]`).
  2. In flwr 1.39 the Control API is **HTTP on port 8000**, not gRPC on 9093 as in older docs.
  3. `Start-Process` must quote the `--node-config` value.
  Also: `flwr new` now downloads templates from Flower's online hub. After the fixes: 3 rounds, train loss **0.171 -> 0.048 -> 0.025**.
- **Evidence:** `scripts/windows/flower_check.ps1`, `docs/flower_windows.md`.
- **Decision / impact:** Flower stays in deployment mode for the demo; experiments use our own engine (Phase 4). FedGuard will plug into Flower by overriding `FedAvg.aggregate_train`.

### F06
**DP-SGD training must run on the GPU: it is ~5x slower on the CPU.**
- **What we did:** Timed the real CNN-LSTM (with Opacus DPLSTM) with and without DP-SGD on CPU and GPU (`scripts/check_gpu_dp.py`).
- **What we found:** The model has **40,266 parameters** (target 40-60k) and passes the Opacus validator. Seconds per step: GPU no-DP **0.022**, GPU DP **0.045**, CPU no-DP 0.030, CPU DP **0.213**.
- **Decision / impact:** All DP runs on the GPU. (Run time per experiment was later revised by F14.)

---

## Phase 2 - Data pipeline (NF-UNSW-NB15-v2)

### F07
**95.5% of NF-UNSW-NB15-v2 is duplicate rows once identifier columns are removed.**
- **What we did:** Profiled the 2,390,275 raw rows after dropping IPs, ports and `DNS_QUERY_ID`.
- **What we found:** **2,282,035** rows (95.5%) are exact copies of another row. Benign keeps only **3%** of its rows (2,295,222 -> 68,992 before label resolution); Reconnaissance keeps 8.8%; Generic 14.3%.
- **Evidence:** `notebooks/01_eda.ipynb` section 5, `results/figures/eda_duplicates.png`, `data/processed/nf_unsw_manifest.json`.
- **Decision / impact:** De-duplicate **before** the train/test split, otherwise the same flow sits in both and accuracy is fake (paper Gap 4). Final data: **104,022 unique rows, 38 features**.

### F08
**`DNS_QUERY_ID` is a hidden identifier.**
- **What we did:** Compared de-duplication with and without `DNS_QUERY_ID`.
- **What we found:** It is a random DNS transaction number (64,243 distinct values, non-zero in 15.5% of rows). Keeping it made otherwise-identical flows look unique: unique rows **236,999** with it vs **104,025** without it; benign **199,838** vs **68,988** (it hid ~131k duplicate benign rows).
- **Decision / impact:** Dropped together with IPs and ports. Report it as an identifier the standard NetFlow feature set does not flag.

### F09
**All attack flows come from just 4 of the 40 source IP addresses.**
- **What we did:** Grouped flows by `IPV4_SRC_ADDR`.
- **What we found:** 40 source IPs; **36** send only benign flows, all attacks come from the other 4.
- **Evidence:** `notebooks/01_eda.ipynb` section 4.
- **Decision / impact:** Confirms that IP columns would let a model "detect" attacks by memorising hosts. They are dropped.

### F10
**1,563 feature vectors appear with more than one label.**
- **What we did:** After de-duplication, checked whether the same feature vector carries different `Attack` labels.
- **What we found:** **1,563** vectors (covering 5,781 rows), all attack-vs-attack (never benign-vs-attack), e.g. Reconnaissance vs Exploits.
- **Decision / impact:** Keep the **majority label** per vector (ties: alphabetical). Deleting them would have removed most Reconnaissance and Backdoor rows. This is irreducible label noise and caps achievable per-class accuracy for those classes.

### F11
**A float32 collision leaked 1 test row into the training set; caught by a test and fixed.**
- **What we did:** Wrote a leakage test that checks no row is shared between train, val and test (`tests/test_processed_data.py`).
- **What we found:** The test failed: **1 of 20,805** test rows (a Backdoor flow) was identical to a training row. De-duplication had run on raw values, but `log1p` + conversion to float32 turned two slightly different raw values into the same number.
- **Decision / impact:** `log1p` is now applied as float32 **before** de-duplication (a fixed formula, so it cannot leak). This found 3 more hidden duplicates (104,025 -> **104,022**). Now train/val/test share **zero** rows; all 27 tests pass.

### F12
**Rare classes become very small after cleaning.**
- **What we did:** Counted classes after de-duplication, the stratified split and the 20k/class training cap.
- **What we found:** Train / val / test rows - Benign 20,000 / 5,519 / 13,797 · Exploits 15,734 / 1,748 / 4,371 · Fuzzers 4,856 / 540 / 1,349 · DoS 2,234 / 249 / 621 · Generic 1,241 / 138 / 345 · Analysis 524 / 58 / 146 · Reconnaissance 246 / 27 / 68 · Backdoor 200 / 22 / 55 · Shellcode 154 / 17 / 43 · **Worms 36 / 4 / 10**.
- **Decision / impact:** Per-class scores for Worms, Shellcode, Backdoor and Reconnaissance will be noisy (a few test rows). Report them with that caveat; do not drop them. Macro-F1 stays the main metric. With alpha = 0.1 and 10 clients, some clients hold only 2-3 classes and the smallest has 215 rows.

### F13
**Our results will not be directly comparable with papers that do not de-duplicate.**
- **What we did:** Compared our cleaning with the protocol implied by published NF-UNSW-NB15-v2 results.
- **What we found:** Papers reporting high federated scores on this dataset (e.g. ref [1], 91-93%) do not report removing duplicates; with 95.5% duplicates (F07), much of their test set can be copies of training rows.
- **Decision / impact:** The report must state that our numbers come from a de-duplicated, leakage-checked protocol and are expected to be lower; compare trends, not raw numbers, and point to paper section 4.4 (Gap 4).

### F14
**The training set is ~45k rows, so experiments are faster than first estimated.**
- **What we did:** Measured the final training-set size after cleaning and capping.
- **What we found:** **45,225** training rows (the plan assumed 100-150k) = about **177 steps per round** at batch 256.
- **Decision / impact:** Using F06 timings, a 40-round DP run should take roughly **5-7 minutes** on the RTX 3050 instead of ~15. To be confirmed by real timing in Phase 3/4.

### F15
**The CICIoT2023 copy is a third-party pre-split subset (check pending).**
- **What we did:** Inspected the Kaggle copy (himadri07/ciciot2023).
- **What we found:** train 5,491,971 · validation 1,176,851 · test 1,176,851 rows (7.85M of the original ~46M), 46 features, 34 classes.
- **Decision / impact:** Before using it in E8 (Phase 8), check for duplicates *across* the three files; if found, merge, de-duplicate and re-split with our own pipeline. Group 34 labels into 8 classes.

---

## Phase 3 - Centralised CNN-LSTM baseline (B0)

### F16
**Without privacy noise the GPU is no faster than the CPU; running 3 experiments in parallel nearly doubles throughput.**
- **What we did:** Trained B0 for 3 epochs on the real data on GPU and CPU; then ran 3 training jobs at the same time on the GPU.
- **What we found:** One run: **3.9 s/epoch (GPU)** vs **3.8 s/epoch (CPU)**; the 40k-parameter model is too small to keep a GPU busy (~26% use). Three runs in parallel: **6.3 s/epoch each**, GPU at **98%**, i.e. ~**1.9x** more epochs per second in total.
- **Decision / impact:** Keep the GPU as the default (DP-SGD is 5x faster there, F06). In Phase 8, run 2-3 experiments in parallel to roughly halve the total time.

### F17
**Training is exactly reproducible: the same seed gives bit-identical results.**
- **What we did:** Ran the same seed-42 configuration in separate processes on different occasions.
- **What we found:** Identical epoch-1 losses (e.g. 1.5458, 1.9953, 2.2946 for the three class-weight settings) and identical validation scores. `tests/test_train.py` checks the same on CPU.
- **Decision / impact:** Differences between methods can be attributed to the method, not to randomness; 3 seeds measure the genuine run-to-run spread.

### F18
**Early stopping with patience 10 stopped plain-SGD training while the model was still improving, so the first class-weight comparison was unfair.**
- **What we did:** Trained B0 (seed 42, lr 0.05) with class weights none / sqrt / balanced and compared on the **validation** split.
- **What we found:** Val macro-F1 none **0.415**, sqrt **0.554**, balanced **0.108**. But training loss was still falling in every run when it stopped (sqrt 0.67 -> 0.62 in the last 16 epochs), and the balanced run was stopped at **epoch 11** (best epoch 1) while its loss was still dropping (2.29 -> 1.78): plain SGD starts slowly and the early validation score is noisy. Without weights the model never detected Reconnaissance or Worms (recall 0.00) and almost never DoS (0.02).
- **Decision / impact:** Added `min_epochs = 20`, raised patience to 20 and max epochs to 200, and re-ran a fair grid (class weight x learning rate {0.05, 0.1, 0.2}) on the validation split. Result: see the next entry.

### F19
**With fair training, "no class weights, lr 0.2" is the best B0 setting; the first comparison's conclusion reversed.**
- **What we did:** 3x3 grid on seed 42 - class weight {none, sqrt, balanced} x lr {0.05, 0.1, 0.2}, plain SGD, min 20 / patience 20 / max 200 epochs - judged only by **validation** macro-F1.
- **What we found:**

  | class weight \ lr | 0.05 | 0.1 | 0.2 |
  |---|---|---|---|
  | none | 0.590 | 0.625 | **0.632** |
  | sqrt | 0.555 | 0.565 | 0.586 |
  | balanced | 0.469 | 0.506 | 0.484 |

  In the unfair first comparison (F18) sqrt looked much better than none (0.554 vs 0.415); with enough epochs, "none" overtakes it. Plain SGD at lr 0.05 needs ~160 epochs; lr 0.2 converges faster and higher. The winner's 10-epoch average val F1 was ~0.60-0.61 from epoch 160 to 200 (nearly flat).
- **Decision / impact:** Final B0 config: class_weight **none**, lr **0.2**, max 300 epochs, patience 30 (`configs/b0_centralised.yaml`). The same lr will be used by every federated client (the DP noise radius formula includes lr, so it only has to be known, not small). Lesson for the report: an under-trained comparison can pick the wrong design.

### F20
**Class weights buy rare-class recall at the cost of precision, and lower macro-F1 overall.**
- **What we did:** Compared per-class validation recall across the grid (F19).
- **What we found:** Balanced weights raise rare-class recall strongly (Shellcode 0.35 -> **1.00**, Worms 0.25 -> **0.75**, Backdoor 0.36 -> **0.82**, Reconnaissance 0.67 -> **0.85**) but push more benign and Exploits traffic into rare classes: benign FPR **0.07 -> 0.12**, Exploits recall 0.93 -> 0.67. Net effect: macro-F1 drops (0.632 -> 0.48-0.51).
- **Decision / impact:** Keep macro-F1 as the selection metric (paper O5), so no weights. Report the trade-off: a security team that cares most about catching rare attacks could prefer weights and accept more false alarms.

### F21
**Long parallel runs heat the laptop and slow training a lot.**
- **What we did:** Watched epoch times and hardware state during the 3-parallel grid.
- **What we found:** Epoch time rose from 6.2 s to **11-21 s** over ~1 hour. GPU at **86 C**, clock 1732 of 2100 MHz; CPU at 82% load (Python overhead of 3 jobs plus other apps). Battery at 23% while running.
- **Decision / impact:** For Phase 8: run **2** jobs in parallel (not 3), close heavy apps, keep the charger in, use a cooling pad if possible, and measure throughput again after 30+ minutes rather than in the first epochs.

### F22
**Centralised ceiling (B0): test macro-F1 0.597 +/- 0.004 over 3 seeds.**
- **What we did:** Trained the final B0 config (no class weights, plain SGD lr 0.2, early stopping on validation macro-F1, max 300 epochs) with seeds 42, 43, 44 and evaluated the best epoch once on the test set.
- **What we found:**

  | Metric (test) | Mean +/- std |
  |---|---|
  | Macro-F1 | **0.597 +/- 0.004** |
  | Weighted-F1 | 0.896 +/- 0.001 |
  | Accuracy | 0.898 +/- 0.002 |
  | Benign FPR | 0.068 +/- 0.005 |
  | Attack detection rate | 0.950 +/- 0.008 |
  | Binary F1 (benign vs attack) | 0.912 +/- 0.000 |

  Best epochs 107-180 (~4.5 s/epoch, ~10-15 minutes per run). Validation macro-F1 ~0.63 vs test ~0.60: the usual small optimism of choosing settings on validation.
- **Evidence:** `results/b0_centralised/summary.csv`, `per_class.csv`, `selection_grid_val.csv`; `results/figures/b0_centralised_*.png`.
- **Decision / impact:** This is the ceiling B1-B5 are compared with. The binary view (0.91 F1, 95% of attacks flagged) is strong; the multi-class view is hard because of tiny, overlapping rare classes. Our accuracy (0.90) is close to the 91-93% reported by ref [1], but macro-F1 shows the rare-class weakness that accuracy hides (the paper's ref [22] point).

### F23
**Exploits absorbs most rare-attack errors, and 47% of Analysis attacks are missed as Benign.**
- **What we did:** Studied the row-normalised confusion matrix (test, 3 seeds summed).
- **What we found:** Predicted as **Exploits**: Worms **70%**, DoS **49%**, Reconnaissance **31%**, Backdoor **28%**, Generic **24%**. Shellcode goes mostly to Fuzzers (**40%**). The most dangerous error: **47% of Analysis** and **21% of Backdoor** test rows are predicted **Benign** (the attack is missed entirely). Benign itself leaks 4% to Fuzzers and 2% to Exploits (the 0.068 FPR).
- **Decision / impact:** Most multi-class errors are attack-vs-attack (still flagged), matching the Recon/Exploits label conflicts in the data (F10). In the report, discuss Analysis/Backdoor-to-Benign as the real security risk. In later phases, track per-class recall of Analysis, Backdoor and DoS: robust aggregation may hurt exactly these rare classes (paper Gap 3).

---

## Phase 4 - Federated engine and FedAvg (B1)

### F24
**The Flower parity check caught a critical bug: our engine trained the clients one after another instead of doing FedAvg.**
- **What we did:** Ran the same FedAvg config (5 clients, alpha 0.5, 5 rounds, CPU) through Flower (1 SuperLink + 5 SuperNodes, our `AggregatorStrategy`) and through our engine `fl_sim.py`, and compared validation macro-F1 round by round.
- **What we found:** Mismatch of up to **0.084**. Replaying the Flower path inside one process isolated the cause: `set_flat()` used PyTorch's `vector_to_parameters`, which makes the model's parameters *views* of the global vector. Training a client therefore modified the global model in place, every client's delta came out as **zero**, and each client simply continued from where the previous one stopped - sequential training, not federated averaging. The 1-client exactness test could not see it (with one client both are identical). The buggy engine even "learned" faster (val macro-F1 0.19 vs 0.10 after 5 rounds), which made the bug look like good behaviour.
- **Decision / impact:** `set_flat` now **copies** values into the parameters. Two regression tests added: a client never modifies the global vector, and with 3 clients round 1 equals the weighted mean of 3 independently trained local models. All runs made with the buggy engine (one smoke run and the first local-epoch selection runs) were moved to `results/runs/_invalid_engine_bug_F24/` and repeated. **Lesson for the report:** cross-checking against an independent implementation (Flower) is what exposed a bug that unit tests and plausible-looking learning curves had hidden.

### F25
**Running 5 Flower SuperNodes on the laptop while 2 trainings were running exhausted the 16 GB of RAM.**
- **What we did:** Started the parity check (SuperLink + 5 SuperNodes, each spawning its own Python + PyTorch process) while two selection runs were training.
- **What we found:** Both training runs crashed with `numpy._ArrayMemoryError: Unable to allocate 2.75 MiB`; each Flower node process loads PyTorch and the dataset separately.
- **Decision / impact:** Never run Flower checks next to training jobs. For the live demo, prefer the multi-laptop setup; on one laptop keep it to a few SuperNodes and nothing else running.

### F26
**After the fix, our engine and Flower produce the same FedAvg run to within 1e-16.**
- **What we did:** Re-ran `scripts/windows/flower_parity.ps1` (Flower deployment mode, 5 SuperNodes, our `AggregatorStrategy`) and `scripts/compare_flower_parity.py` (our engine, same config, CPU).
- **What we found:** Identical validation macro-F1 and accuracy in all 5 rounds; maximum difference **6.9e-17**. Technical detail: Opacus `DPLSTM`'s `state_dict()` lists each LSTM weight twice under two alias names (e.g. `lstm.weight_ih_l0` and `lstm.l0.ih.weight`), so the parameter vector is always built from `model.parameters()` after `load_state_dict`, never from the state_dict order.
- **Evidence:** `results/flower_parity/parity_comparison.csv`.
- **Decision / impact:** Experiments run in our fast engine; the paper's "implemented with Flower" claim is backed by this exact parity, and the same `AggregatorStrategy` will carry FedGuard in the Flower demo.

### F27
**Five local epochs per round give the best and most stable FedAvg, with ~45 rounds instead of ~170.**
- **What we did:** FedAvg, 5 clients, alpha 0.5, seed 42, the same total training budget (~300 local epochs) split as E = 1, 2 or 5 local epochs per round (patience scaled to 30 local epochs); judged on the **validation** split.
- **What we found:**

  | E | best val macro-F1 | smoothed best | local epochs to best | minutes to best | rounds run |
  |---|---|---|---|---|---|
  | 1 | 0.542 | 0.511 | 171 | 14.7 | 201 |
  | 2 | 0.535 | 0.520 | 230 | 19.7 | 130 |
  | **5** | **0.548** | **0.546** | 215 | 15.7 | **49** |

  All three reach a similar peak, but E = 5 is much less noisy round to round and needs about a quarter of the rounds.
- **Decision / impact:** B1-B5 use **E = 5**, max 80 rounds, patience 8 rounds, min 10 rounds. This is also close to the 30-50 rounds the plan expected. For DP (Phase 5) it should help: the useful part of an update grows roughly with the number of local steps T, while the DP noise grows only with sqrt(T), so the per-round signal-to-noise ratio improves - good for telling honest noise from attacks. Risk to watch: more client drift under strong non-IID (alpha = 0.1).

### F28
**Under non-IID data, FedAvg's validation curve has deep temporary dips; patience 8 stopped runs in a dip, so B1 was re-run with patience 15.**
- **What we did:** Ran B1 (FedAvg, E = 5, alpha {0.1, 0.5, 100} x seeds {42, 43, 44}) with patience 8 / max 80 rounds and inspected the learning curves before accepting the numbers.
- **What we found:** First-pass test macro-F1 - alpha 0.1: 0.380 +/- 0.006 · alpha 0.5: 0.516 +/- **0.058** · alpha 100: 0.573 +/- 0.022. The large alpha 0.5 spread came partly from early stopping: seed 43's validation macro-F1 dropped to **0.187** in one round and was **recovering** (0.368 -> 0.444 -> 0.465) when patience ran out; seed 44 was still at its best when stopped; one alpha 100 run peaked at round 78 of 80. (Alpha 0.5 runs use different partitions per seed, so some spread is real.)
- **Decision / impact:** Patience raised to **15 rounds**, max rounds to **120**, for all federated baselines; first-pass runs moved to `results/runs/_superseded_patience8_F28/` (kept for the record) and B1 re-run. Same lesson as F18: always check curves before trusting an early-stopped number. Final B1 numbers: see F29.

### F29
**B1 (final): federation itself costs nothing with IID clients, but non-IID data costs up to 0.16 macro-F1, and rare attack classes held by one small client disappear.**
- **What we did:** FedAvg, 5 clients, E = 5, patience 15, max 120 rounds, alpha {0.1, 0.5, 100} x seeds {42, 43, 44} (each seed has its own Dirichlet partition); best round chosen on validation, test evaluated once. Compared with B0 (F22) and with the 91-93% reported by ref [1].
- **What we found (test, mean +/- std over 3 seeds):**

  | alpha | macro-F1 | gap to B0 | accuracy | binary F1 | benign FPR | detection | best round |
  |---|---|---|---|---|---|---|---|
  | 100 (IID) | **0.603 +/- 0.005** | +0.006 | 0.896 | 0.911 | 0.074 | 0.959 | 100 (86-110) |
  | 0.5 | **0.537 +/- 0.076** | -0.060 | 0.888 | 0.906 | 0.057 | 0.921 | 53 (34-69) |
  | 0.1 | **0.435 +/- 0.028** | -0.163 | 0.873 | 0.894 | 0.067 | 0.915 | 67 (40-90) |

  - **IID:** FedAvg reaches the centralised ceiling (0.597 +/- 0.004); two of three runs used most of the 120-round budget, but their validation curves were flat (+/- 0.01) over the last 20 rounds.
  - **alpha 0.5** has a large seed spread (0.573 / **0.450** / 0.588). Seed 43's partition gives one client 21.5k of the 45k rows, almost only Benign + Exploits; its curve rose slowly and plateaued at ~0.45-0.48 (it did not stop in a dip - checked).
  - **alpha 0.1:** the binary view hardly changes (binary F1 0.894 vs 0.912 in B0) - the model still separates attack from benign - but **which** attack it is gets lost. Per-class recall (alpha 100 -> alpha 0.1) falls most for rare classes: Worms 0.30 -> 0.03, Backdoor 0.36 -> 0.13, DoS 0.36 -> 0.20, Generic 0.61 -> 0.29. Example (seed 42): a small client (2,971 rows, 6.6% FedAvg weight) holds 241 of the 247 Reconnaissance training rows, and Reconnaissance recall is **0**.
  - **ref [1] (91-93%):** our accuracy is 0.87-0.90 and binary F1 0.89-0.91, a little below. Our data is de-duplicated (95.5% duplicates removed, F07/F13) and identifiers are dropped, which removes easy, memorisable rows, so the numbers are not directly comparable; macro-F1 over 10 classes is our main metric.
- **Evidence:** `results/b1_fedavg/summary_by_alpha.csv`, `per_class_recall_by_alpha.csv`, `results/master.csv`, figures `results/figures/b1_fedavg_by_alpha.png`, `b1_fedavg_rounds.png`, `b1_fedavg_per_class_recall.png`. ~26 s per round, 30-50 minutes per run on the RTX 3050 (2 runs in parallel).
- **Decision / impact:** B1 is the reference for every later federated experiment. Main experiments use **alpha 0.5** (the plan's setting); its large seed variance means differences between methods must be read against +/- 0.08, so every method always runs on the **same three partitions**, and paired (same-seed) comparisons will be reported. For the report: the loss under non-IID is a loss of rare classes (minority clients with unique classes are out-voted by sample-size weighting), not of attack detection as such.

---

## Phase 5 - Differential privacy (B2) and noise-radius calibration (E0)

### F30
**Per-example gradient norms of the CNN-LSTM have a median of about 1-4 and a heavy tail; this sets the range for the clipping norm C. My first measurement was wrong by a factor of 512.**
- **What we did:** `scripts/measure_grad_norms.py` trains the B0 model (no DP) and, after 0/1/3/10/30 epochs, measures the gradient norm of 4,096 single training rows with Opacus' `GradSampleModule`.
- **What we found:** The first run reported medians of ~650-2,000. Checked against plain autograd on single rows (norm ~1.2), Opacus' per-sample gradients were exactly **batch-size (512) times** too large: `GradSampleModule` assumes a **mean**-reduced loss and my script used `reduction="sum"`. The training code uses the mean loss (as `make_private` expects), so DP training itself was never affected. Corrected values:

  | epoch | p10 | median | p90 | share > C=0.5 | > 1 | > 2 |
  |---|---|---|---|---|---|---|
  | 0 | 1.21 | 1.27 | 1.54 | 100% | 100% | 0.4% |
  | 1 | 2.15 | 3.11 | 5.41 | 100% | 100% | 98% |
  | 10 | 0.01 | 0.86 | 13.3 | 60% | 47% | 38% |
  | 30 | 0.004 | 0.90 | 12.2 | 59% | 48% | 37% |

  Once trained, the rows split into well-fitted ones (norm ~0) and a heavy tail of hard rows (rare, confusable classes).
- **Evidence:** `results/dp/grad_norms.csv`.
- **Decision / impact:** Pilot C in {0.5, 1, 2, 4} on the validation split (F33). The script now uses the mean loss with a comment explaining why.

### F31
**Synthetic unit tests of FedGuard: without R4, the quadrature version rejects the most private honest client in 30-50% of seeds; R4 fixes that, but linear + R4 rejects other honest clients when clients are very similar.**
- **What we did:** Wrote the plan's unit tests (`tests/test_aggregators.py`, section 12.4) for `autogm` and `fedguard` (linear / quadrature, R4 off / on). Scenario: 10 honest clients with radii 0.2 ... 2.0, all declaring their true noise, around a shared update of length 1 plus a client-specific non-IID "spread"; 30 seeds per spread level; 4,000-dimensional updates.
- **What we found:** Share of seeds where the most private client is rejected (weight < 0.5/K), and mean HRR:

  | spread | linear | linear + R4 | quadrature | quadrature + R4 |
  |---|---|---|---|---|
  | 0 | 50% (HRR 0.32) | 0% (0.00) | 50% (0.27) | 0% (0.00) |
  | 0.1 | 10% (0.05) | 0% (**0.17**) | 43% (0.09) | 0% (0.17) |
  | 0.2 | 0% (0.02) | 0% (**0.24**) | 40% (0.11) | 0% (0.03) |
  | 0.3 | 0% (0.02) | 0% (0.00) | 40% (0.13) | 0% (0.00) |
  | 0.5 | 0% (0.00) | 0% (0.00) | 30% (0.08) | 0% (0.00) |

  AutoGM rejects the most private client in every case (the O2 conflict). Without R4, quadrature punishes the natural wobble of a large noise length (std r^2 sqrt(2/d) on the squared length) because synthetic non-IID spreads are all almost the same length, so the allowance s is tiny. With R4, the noisy clients' residuals are often cut to 0; at small spread this makes the median and MAD - and so s - collapse, and the quiet clients with a little spread get rejected instead (linear + R4, HRR up to 0.24). All variants still give a far attacker zero weight, are permutation- and scale-invariant.
- **Decision / impact:** The unit test for this case asserts the three variants that work at a realistic spread (0.3) and marks quadrature without R4 as a **strict expected failure** (documented limitation, not hidden). This extends F02: the choice of mode x R4 is not obvious, and the allowance s (median + k*MAD) is the fragile part. Ablation E6 must decide on real IDS data; a floor on s (e.g. relative to the median distance) is a candidate fix to test in Phase 7.

### F32
**A DP-SGD round costs about 65-80 s on the RTX 3050 (2.5-3x a plain round), so a 40-round DP run takes 45-55 minutes.**
- **What we did:** Timed the first DP-FedAvg runs (5 clients, E = 5, Opacus with Poisson sampling, 2 runs in parallel on the GPU).
- **What we found:** **65-68 s per round** next to one plain run, **78-82 s** next to another DP run (plain FedAvg round: ~26 s). A 2-round smoke run spends **epsilon 2.9992 of 3** (budget 2 rounds), and the full pilot spends 2.998 of 3 over 40 rounds - the accountant works as designed.
- **Decision / impact:** B2 (12 runs, 9 with DP) takes ~4-5 hours with 2 parallel runs. The plan's Phase 8 matrix (E5 alone = 144 DP runs at K = 10) would need ~60-70 hours of GPU time; it must be trimmed or split across more machines - to be decided at the start of Phase 6 from these timings.

### F33
**Clipping norm C = 2 is best on validation, but DP at epsilon = 3 is very costly in this setting: validation macro-F1 ~0.21-0.26 against ~0.57 without DP.**
- **What we did:** DP-FedAvg pilot on the **validation** split: epsilon 3 (delta = 1/N per client, budget 40 rounds), alpha 0.5, seed 42, E = 5, lr 0.2, expected batch 256, C in {0.5, 1, 2, 4}; C = 8 added because 0.5 -> 2 kept improving.
- **What we found:**

  | C | best val macro-F1 | best round | final client loss |
  |---|---|---|---|
  | 0.5 | 0.212 | 39 | 1.56 |
  | 1 | 0.223 | 34 | 1.15 |
  | **2** | **0.264** | 37 | 0.96 |
  | 4 | 0.228 | 33 | - |
  | 8 | 0.215 | 24 | - |

  Interior optimum at C = 2, inside the median per-example gradient norm during training (~1-4, F30). Single seed, so differences of ~0.04 are noisy. With noise multipliers sigma = 2.4-6.1 (small clients need more noise), the **aggregated update has length ~2 in every round - exactly the predicted combined noise sqrt(sum w_k^2 r_k^2)** - so the global model moves mostly by noise; the same seed without DP reaches ~0.57 (B1). A signal-to-noise argument explains why tuning cannot rescue it: when sigma is large, the total SNR is roughly epsilon * N * (g/C) / sqrt(d), almost independent of batch size, local epochs and rounds; only the data per client N (2k-19k rows here), the model size d (40k) and how well clipped gradients agree matter.
- **Evidence:** `results/runs/p5_clip_pilot_*` (not committed), `python scripts/compare_runs.py --glob "p5_clip_pilot_*"`. Due to F34 the pilot's sigma was calibrated with a slightly wrong sampling rate; recomputed with Opacus' true sampling, the pilot runs spent epsilon **2.84-3.05** per client (target 3), so the comparison is valid.
- **Decision / impact:** **C = 2** for every DP run (`configs/b2_dpfedavg.yaml`). The cost of privacy will be large; it is reported as it is (B2, F38). Expected consequence for Phases 6-7: honest DP updates are dominated by noise (radius ~13-15 per round vs a clean update of ~1.5), which is exactly the regime where AutoGM should wrongly reject honest clients - and where FedGuard's residual is hardest to estimate.

### F34
**Experiment E0 caught a bug: the declared noise radius was 5-20% too small, because Opacus samples with rate 1/ceil(n/B), not B/n.**
- **What we did:** E0 (`scripts/e0_calibration.py`): train one client twice from the same global model with the same batches and dropout - once with sigma, once with sigma = 0 - and compare ||delta_noisy - delta_clean|| with the declared radius lr*sigma*C*sqrt(T*d)/B.
- **What we found:** Measured/predicted was **1.089** for a client with 3,649 rows and **1.186** for one with 1,856 rows, **identical for sigma = 0.5, 1 and 2** - so the noise is exactly first-order (the formula's shape is right), but T and B were wrong. Opacus' `make_private` sets the sample rate to 1 / len(DataLoader) = **1/ceil(n/B)**, takes **int(1/q)** Poisson batches per epoch (its own float arithmetic gives k-1 for some k, e.g. 93), and divides the noisy sum by **int(n / batches)**. We had used q = B/n, floor(n/B) steps and B = 256. Check: sqrt(75/70) x 256/243 = 1.089 and sqrt(40/35) x 256/232 = 1.18. The privacy accounting used the same too-small q and step count; recomputed, the effect on epsilon is small (pilot: 2.84-3.05 instead of 3.00).
- **Evidence:** `logs/p5_e0_before_fix_F34.log` (not committed; numbers above), Opacus `privacy_engine.make_private` and `data_loader.DPDataLoader.from_data_loader`.
- **Decision / impact:** `fedguard.dp.poisson_params` now mirrors Opacus exactly (q, batches per epoch, expected batch) and is used for sigma calibration, epsilon accounting and the declared radius (engine and Flower client). New tests: our numbers equal what Opacus' loader and optimizer actually use (including the k = 93 float case), and the radius matches the measured noise over several Poisson steps. B2 was started only after the fix. **Lesson for the report:** E0 is not a formality - the server-side formula is only as good as the declared metadata, and a silent 5-20% under-statement would have made honest small clients look suspicious to FedGuard.

### F35
**E0: after the F34 fix, the server's noise-radius formula predicts the real DP-SGD noise to within about 1% (kappa = 1.00), and the noise is orthogonal to the clean update.**
- **What we did:** `scripts/e0_calibration.py` with C = 2, lr 0.2, E = 5: each of the 5 clients (alpha 0.5, seed 42 partition; 1,856-18,953 rows, T = 40-375 local steps) trained from the same global model with sigma in {0.5, 1, 2} and with sigma = 0 (same Poisson batches and dropout), 5 seeds each, from two start models: random initialisation and the global model after 5 FedAvg rounds. 150 pairs.
- **What we found (plan Table 10.1):**

  | start | sigma | predicted r (mean) | measured (mean) | ratio mean +/- std | ratio min-max | pairs |
  |---|---|---|---|---|---|---|
  | init | 0.5 | 2.00 | 2.01 | 1.005 +/- 0.005 | 0.994-1.015 | 25 |
  | init | 1.0 | 3.99 | 4.02 | 1.004 +/- 0.005 | 0.994-1.013 | 25 |
  | init | 2.0 | 7.99 | 8.02 | 1.004 +/- 0.005 | 0.994-1.012 | 25 |
  | warm | 0.5 | 2.00 | 2.00 | 1.000 +/- 0.005 | 0.993-1.008 | 25 |
  | warm | 1.0 | 3.99 | 3.99 | 1.000 +/- 0.005 | 0.993-1.008 | 25 |
  | warm | 2.0 | 7.99 | 7.99 | 1.000 +/- 0.004 | 0.993-1.008 | 25 |

  - Least-squares **kappa = 1.005 (init) and 0.999 (warm)**: no correction factor needed. The ratio does not depend on sigma or on T (40-375 steps), so the first-order formula holds even over hundreds of noisy steps; the spread (std 0.0045) is close to the theoretical wobble of a Gaussian noise length, 1/sqrt(2d) = 0.0035.
  - **cos(noise, clean update) = -0.002 to -0.008**: the DP noise is almost exactly at 90 degrees to the signal, which experimentally supports FedGuard's quadrature refinement R2 (dist^2 = signal^2 + noise^2).
  - Signal-to-noise per round (||clean update|| / r): 1.35 at sigma 0.5 and 0.34 at sigma 2 from initialisation, only **0.55 / 0.14 from the warm model** - with the sigma = 2.4-6 that epsilon 3 needs (F33), an honest client's update is >90% noise by length.
- **Evidence:** `results/e0_calibration/e0_table.csv`, `e0_pairs.csv`, `results/figures/e0_calibration.png`, `logs/p5_e0.log`.
- **Decision / impact:** FedGuard can use the declared radius r = lr*sigma*C*sqrt(T*d)/B as it is (kappa = 1), provided T and B are Opacus' real values (F34). The foundation of the hypothesis holds on real IDS training. The tiny relative wobble (~0.5%) of a large radius is what R4 is meant to forgive (F02, F31): at r ~ 14 it is ~0.07 in length, comparable to small real residuals.

### F36
**With one shared epsilon, every client's declared noise radius is almost the same (~12-15 per round at epsilon 3), whatever its data size - so the plan's uniform-epsilon grids hardly test FedGuard's main idea.**
- **What we did:** Computed sigma and the declared radius r for the real client sizes of the K = 10 partitions (215 to 18,456 rows) with the B2 settings (E = 5, 40 rounds, C = 2, lr 0.2, delta = 1/N).
- **What we found:**

  | epsilon | n = 215 | n = 1,210 | n = 3,345 | n = 10,976 | n = 18,456 |
  |---|---|---|---|---|---|
  | 8 | sigma 6.7, r 5.6 | 3.4, 5.7 | 2.2, 6.3 | 1.4, 6.7 | 1.2, 7.3 |
  | 3 | 14.3, 11.9 | 7.4, 12.3 | 4.8, 13.5 | 3.0, 13.8 | 2.4, 14.6 |
  | 1 | 34.7, 29.0 | 18.8, 31.1 | 12.3, 34.8 | 7.7, 35.5 | 6.1, 37.3 |

  Small clients need a much larger sigma, but they also take fewer steps per round, and the two effects cancel: when sigma is large, sigma ~ q*sqrt(steps) and r ~ sigma*sqrt(T)/B, so n drops out and r depends only on epsilon, E, R, lr, C and d (+/- 15-25% left).
- **Decision / impact:** In uniform-epsilon experiments AutoGM's honest-rejection problem comes from non-IID spread and from every client being noisy - not from some clients being more private than others - and FedGuard mostly subtracts a common constant. Its distinctive idea (forgive each client exactly its own declared noise) is tested only when **privacy levels differ between clients**, as in the paper's hospital-and-bank story. The engine now supports per-client epsilon (`dp.epsilon: [1, 3, 8]` cycles over clients; run names `eps1-3-8`; unit-tested). Proposal for Phases 6-8: keep the plan's uniform-epsilon grids and add a **mixed-privacy scenario** (epsilon {1, 3, 8} across clients) to E4 (HRR) and to the main attack table.

### F37
**Our AutoGM gives the same weights and centre as the AutoGM in the Blades benchmark (by AutoGM's first author), to about 1e-11.**
- **What we did:** Ported Blades v0.1.0's `Autogm` and `Geomed` (`src/blades/aggregators/autogm.py`, `geomed.py`, Apache-2.0) line by line to NumPy and ran both on the same synthetic rounds (9 clients in 2,000 dimensions: 7 honest with different noise levels and non-IID spread, 2 sign-flip attackers), with the same absolute lambda (Blades uses a fixed lambda; ours is lambda_scale x median distance, so `autogm` got an optional `lam` parameter for this check).
- **What we found:** Maximum weight difference **1.4e-11 to 3.9e-11**, relative centre difference **1.8e-11 to 4.2e-11** in all 4 trials; both give the attackers zero weight. Blades' weight step (sort distances, find eta, a_i = max(eta - d_i, 0)/lambda) is algebraically the same as our simplex projection of -d/lambda. Its Weiszfeld loop re-uses the previous iteration's normalised weights instead of the fixed alphas, which looks non-standard, but changes the result by only ~4e-7 here. Side observation: with lambda = median distance, AutoGM keeps only 2-3 of the 7 honest clients in every trial.
- **Evidence:** `tests/test_blades_crosscheck.py` (permanent test, 4 trials).
- **Decision / impact:** The AutoGM baseline is a faithful implementation of the reference. Phase 6 still tunes its lambda_scale on validation (plan 11.2) so FedGuard is compared with AutoGM at its best.

### F38
**B2: DP-SGD costs about half of the macro-F1 even at epsilon = 8; under DP the model keeps only Benign, Exploits and Fuzzers, while attack-vs-benign detection mostly survives.**
- **What we did:** DP-FedAvg, 5 clients, alpha 0.5, E = 5, C = 2, 40-round privacy budget, epsilon in {inf, 8, 3, 1} (delta = 1/N per client) x seeds {42, 43, 44}; best round on validation, test once.
- **What we found (test, mean +/- std over 3 seeds):**

  | epsilon | macro-F1 | binary F1 | benign FPR | detection | sigma (range over clients) | epsilon spent |
  |---|---|---|---|---|---|---|
  | inf (no DP) | **0.513 +/- 0.056** | 0.904 | 0.058 | 0.919 | - | - |
  | 8 | **0.253 +/- 0.036** | 0.851 | 0.095 | 0.880 | 1.2-2.5 | 8.00 |
  | 3 | **0.219 +/- 0.029** | 0.853 | 0.114 | 0.911 | 2.4-5.4 | 2.69-3.00 |
  | 1 | **0.183 +/- 0.028** | 0.800 | 0.110 | 0.812 | 6.2-13.8 | 1.00 |

  - Per-class recall (mean): with DP, **Analysis, Backdoor, DoS, Generic, Reconnaissance, Shellcode and Worms all fall to ~0** (except Analysis 0.21 at epsilon 8); Benign stays ~0.89, Exploits ~0.86-0.94, Fuzzers 0.65 -> 0.22 as epsilon shrinks. So DP removes the ability to tell **which** attack it is, and roughly 5-10 points of attack-vs-benign quality.
  - The largest drop is from no DP to epsilon 8; after that the curve is flat-ish. The accountant spends exactly the budget over 40 rounds (one epsilon-3 run stopped early at round 33 and spent 2.69).
  - The no-DP run with the same 40-round budget (0.513) is close to B1 with 120 rounds (0.537) - the budget, not the round limit, causes the loss.
  - Why so costly: noise dominates every update (radius ~13-15 per round vs a clean update of ~1.5, F35), and rare classes have only tens to hundreds of rows per client, so their gradient signal is the first to drown (clipping also caps their large per-example gradients, F30). This matches F33's signal-to-noise argument (few rows per client, 40k parameters).
- **Evidence:** `results/b2_dpfedavg/summary_by_epsilon.csv`, `per_class_recall_by_epsilon.csv`, figures `results/figures/b2_dpfedavg_by_epsilon.png`, `b2_dpfedavg_rounds.png`, `b2_dpfedavg_per_class_recall.png`, `results/master.csv`.
- **Decision / impact:** Reported as it is - the honest cost of record-level DP with small clients. No "noise as a regulariser" effect (plan expert tip): stronger privacy was never better here. For Phases 6-8 this sets the bar: with DP on, the robust aggregators are compared on a model that mainly separates benign / Exploits / Fuzzers, so **attack-vs-benign metrics (binary F1, benign FPR) and macro-F1 must both be reported**. Option for the report's future work: larger clients, a smaller model, or client-level DP would raise utility.

---

## Phase 6 - Attacks, AutoGM (B3, B4) and the O2 conflict study

### F39
**Under DP noise AutoGM has no good lambda: small lambda collapses onto a single client, large lambda lets sign-flip attackers keep about a third of the weight. lambda_scale = 4 chosen on validation.**
- **What we did:** AutoGM with lambda = lambda_scale x median client distance, lambda_scale in {0.5, 1, 2, 4, 8} (8 added after 0.5-2 collapsed), K = 10, alpha 0.5, epsilon 3 (C = 2), seed 42, without attack and with 30% sign-flip attackers (smart: they run DP-SGD and declare a normal sigma); judged on **validation** macro-F1 averaged over both scenarios.
- **What we found:**

  | lambda_scale | no attack: HRR | no attack: val macro-F1 | sign flip: attackers' weight | sign flip: val macro-F1 | mean val |
  |---|---|---|---|---|---|
  | 0.5 | **0.90** | 0.048 | 0.00 | 0.048 | 0.048 |
  | 1 | **0.90** | 0.048 | 0.015 | 0.048 | 0.048 |
  | 2 | 0.10 | 0.200 | **0.365** | 0.057 | 0.128 |
  | **4** | 0.00 | **0.207** | **0.325** | 0.148 | **0.178** |
  | 8 | 0.00 | 0.204 | 0.310 | 0.144 | 0.174 |

  - **Collapse:** with lambda <= 1x the median distance, AutoGM gives one client weight 1 in every round (weights one-hot, the centre = that client's update). This is the true optimum of AutoGM's objective once lambda is small compared with the distances: the chosen point has distance 0, so it takes all the weight, and the choice reinforces itself. Under DP each update is ~90% noise (length ~13, F35), so the global model receives one client's full noise each round and degenerates (benign FPR 0.999 - everything flagged as an attack). Checked by replaying one round offline: weights [0,0,0,0,1,0,0,0,0,0], centre distance to that client 0.
  - **Attackers get in:** with lambda >= 2x, AutoGM spreads the weight, but the three sign-flip attackers keep 31-37% of it (their fair share is 30%). A sign-flipped DP update is as far from the centre as an honest one: its extra displacement (~2x the signal, length ~1-1.5) is tiny next to the noise radius (~13) and next to the +/-10% spread of radii between honest clients.
  - This is the paper's dilemma (Gap 1) measured on real IDS training: no lambda both keeps honest DP clients and excludes attackers. The 4x setting is AutoGM at its best and is used for B3, B4, E4 and E5.
- **Evidence:** `results/runs/p6_autogm_lambda_*` (not committed), `results/master.csv` rows `p6_autogm_lambda`, `python scripts/compare_runs.py --glob "p6_autogm_lambda_*"`.
- **Decision / impact:** AutoGM lambda_scale = **4** frozen. A quick synthetic check at the same scale (d = 40,266, radii 12.3-14.6, signal ~1) suggests FedGuard will help only partly at epsilon 3 (attackers' share 0.22 instead of 0.29): per round, the attacker's extra squared distance (~4|s|^2) is only 2-3x the noise-length wobble. Phase 7 measures this on real data; it may define FedGuard's breaking point.

### F40
**Fast plan: at the team's request the remaining experiments were cut from ~340 runs (~6 days of GPU) to ~140 runs (~2-2.5 days).**
- **What we did:** Measured cost: a 40-round DP run ~55 min, a plain run ~20 min, 2 in parallel (the GPU is at 93-96% and 86 C with two; a third does not add throughput). The full Phase 6-8 matrix needed ~145 GPU hours.
- **Decision / impact (deviations from the plan, to be stated in the report):**
  - **E5 main table:** 4 methods x 3 attacks x **30% attackers only** x 3 seeds (plan: 10/20/30/40%); the attacker-ratio curve uses sign flip at 10/20/40% with seed 42 only.
  - **E4 conflict:** epsilon {inf, 3, 1, **mixed 1-3-8**} x alpha {0.1, 0.5, 100} x **2 seeds** (plan: epsilon {inf, 8, 3, 1} x 3 seeds). Epsilon 8 dropped because B2 showed it behaves like epsilon 3 (F38); the mixed-privacy column is added (F36).
  - **B3 (AutoGM without DP):** seed 42 only. **E6/E7:** reduced (one change at a time; stress at epsilon 8 and 1). **E8 (CICIoT2023, optional):** dropped - future work.
  - All K = 10 experiments share one run name (`k10`), so a configuration that belongs to several experiments is trained once; `run_experiments.py --sweep a.yaml b.yaml ...` runs several sweeps as one de-duplicated queue.

### F41
**A burst of AC-power changes made the NVIDIA driver fail; both training jobs hung silently for about 3 h 50 min.**
- **What we did:** The run logs stopped at 19:03 while both Python processes stayed alive (still using CPU, GPU shown at 100%). Checked the Windows System event log.
- **What we found:** At 19:04 Windows logged **8 power-source changes in 14 seconds** (Kernel-Power event 105 - charger connecting/disconnecting, e.g. a loose plug), immediately followed by a continuous flood of NVIDIA driver errors (`nvlddmkm` event 13, **25,000 events** by 22:51). The CUDA calls of both jobs never returned, so nothing crashed and no error reached the logs.
- **Decision / impact:** Killed the hung jobs; a CUDA test and a DP smoke round worked again; the queue was restarted (finished runs are skipped, only the 2 interrupted runs restart). Added a **watchdog**: if a shard log is not updated for 12 minutes (a round normally logs every 30-80 s), it alerts so the job can be restarted. Also added **per-round checkpoints** (`results/runs/<run>/checkpoint.pt`, written atomically; a stopped or crashed run resumes from its last round and gives a bit-identical result - tested with and without DP) and a **clean pause**: creating `results/runs/PAUSE` makes every sweep stop after its current round, so the laptop can be closed safely; deleting it and restarting the sweep continues. Team: keep the charger firmly connected, disable sleep on AC, and reboot when possible to clear the driver state. Lesson: on a laptop, long GPU jobs need a stall detector and checkpoints, not just crash handling.


### F42
> **SUPERSEDED (17 Nov 2026, F46):** this entry used the 20-round / patience-5 / min-5 setting, which stopped many DP runs at round 6 during the warm-up. Its numbers are not valid results and are kept only as a record. Also withdrawn: the claim that R4 'flags Gaussian attack signal' (AutoGM's apparent loss on gaussian came from one run stopped at round 6), and quadrature+R4 was not the best variant on validation (linear+R4 had the higher mean val macro-F1, 0.142 vs 0.137).

**Phase 7 (B5 FedGuard) completed: 12/12 runs, all 4 attack types across seeds 42-44, DP eps=3, alpha=0.5, K=10.**
- **What we did:** Ran FedGuard (quadrature+R4, k_mad=2.0, lam_scale=1.0, noise_tol_z=3.0) vs AutoGM (lam_scale=4) vs FedAvg on all 4 attack types at fraction=0.3.
- **What we found (apples-to-apples: 20 rounds, alpha=0.5, eps=3, 3 seeds):** FedGuard clearest win is gaussian attack (macro-F1 0.176 vs FedAvg+DP 0.108, AutoGM 0.152) - R4 correctly tolerates DP noise while flagging Gaussian attack signal. On sign_flip, FedGuard (0.117) edges AutoGM (0.077) but gap comes from one seed where AutoGM collapsed. On clean/label_flip, all methods similar. HRR (share of honest clients under-weighted) stays near 0 for FedGuard; attacker_share_mean (fraction of total weight to attackers) = 0.215 on sign_flip. Note: 29% of runs near-collapse at eps=3 (macro-F1 ~0.080); differences <0.04 in that regime are noise. [Correction: earlier draft incorrectly stated "attacker_share_mean drops from 0.30 to ~0.06" - that was HRR movement, not attacker_share_mean. AutoGM 0.082 was from a no-DP single run; corrected to 0.152 from DP apples-to-apples comparison.]
- **Evidence:** `results/figures/b5_fedguard_vs_autogm.png`, `results/figures/weights_*_sign_flip.png`
- **Decision:** FedGuard with quadrature+R4 selected as proposed aggregator. Core hypothesis (mixed-eps advantage) tested in Phase 9 (F45).

### F43
> **SUPERSEDED (17 Nov 2026, F46):** this entry used the 20-round / patience-5 / min-5 setting, which stopped many DP runs at round 6 during the warm-up. Its numbers are not valid results and are kept only as a record. This was also not the plan's E5 (main attack table) but a single-seed ablation (plan E6).

**Phase 8 (E5 ablation) completed: 30/30 runs (alpha x agg x attack grid, seed=42, DP eps=3, K=10).**
- **What we did:** Ablated FedGuard mode (quadrature vs linear), R4 (noise_tol_z) presence, and non-IID level (alpha in {0.1, 0.5, 100}) against AutoGM and FedAvg baselines on clean data and sign_flip.
- **What we found:** (1) quadrature vs linear: similar at alpha>=0.5; at alpha=0.1 both near-collapse, differences not meaningful. (2) R4 helps at alpha=0.5 on sign_flip; at alpha=0.1 appears slightly over-aggressive with z=3.0 under extreme non-IID+DP noise. (3) All methods degrade severely at alpha=0.1, eps=3. Single seed limits statistical confidence.
- **Evidence:** `results/figures/e5_ablation_none.png`, `results/figures/e5_ablation_sign_flip.png`
- **Decision:** Keep quadrature+R4 as default; note R4 z is a tunable hyperparameter for extreme non-IID.

### F44
> **SUPERSEDED (17 Nov 2026, F46):** this entry used the 20-round / patience-5 / min-5 setting, which stopped many DP runs at round 6 during the warm-up. Its numbers are not valid results and are kept only as a record. The figure-code fixes themselves stay; every figure is regenerated from valid runs.

**All figures regenerated and figure bugs fixed (audit Oct 31 2026). master.csv: 181 federated runs.**
- p6_attacks.png: title now shows all alpha values (was hardcoded alpha=0.1 only).
- b5_fedguard_vs_autogm.png: now includes FedAvg+DP bars for full 3-way comparison.
- weights plots: use weights_log.csv with `client` column; properly averaged over seeds.
- E4 heatmap: includes eps=inf (no-DP) column; e4() fixed to not exclude no-DP runs.
- 25 figures total in `results/figures/`. Phase notes written for P6, P7, P8.
- Phase 9 (mixed-eps): 18 runs in progress (FedGuard vs AutoGM vs FedAvg, eps mix 1/3/8). See F45 when complete.

### F45
> **SUPERSEDED (17 Nov 2026, F46):** this entry used the 20-round / patience-5 / min-5 setting, which stopped many DP runs at round 6 during the warm-up. Its numbers are not valid results and are kept only as a record. Its key interpretation is reversed: see F47.

**Phase 9 (P9 mixed-eps) completed: 18/18 runs. FedGuard vs AutoGM vs FedAvg under heterogeneous per-client privacy (eps mix 1/3/8), alpha=0.5, K=10, seeds 42-44.**
- **What we did:** Core hypothesis test: does FedGuard handle mixed per-client privacy budgets (eps in {1, 3, 8} assigned per client) better than AutoGM and FedAvg? 3 aggregators x 2 attacks (none, sign_flip 30%) x 3 seeds = 18 runs.
- **What we found (mean over 3 seeds):**

  | Aggregator | Attack | macro-F1 (mean) | HRR (mean) | attacker_share (mean) |
  |---|---|---|---|---|
  | FedGuard | none | 0.140 | 0.11 | 0.00 |
  | FedGuard | sign_flip | 0.107 | 0.07 | 0.243 |
  | AutoGM | none | 0.168 | 0.41 | 0.00 |
  | AutoGM | sign_flip | 0.061 | 0.43 | 0.393 |
  | FedAvg | none | 0.153 | 0.30 | 0.00 |
  | FedAvg | sign_flip | 0.120 | 0.29 | 0.208 |

  Key results: (1) Under mixed-eps, **AutoGM's HRR soars to 0.41 on clean data** — it massively under-weights high-eps=8 clients (whose updates are small) while over-weighting eps=1 clients (whose updates are large and noisy). This confirms the R1 r_eff motivation. (2) FedGuard achieves the lowest HRR (0.11 clean, 0.07 attack) — R1 normalises by declared radius so eps=8 clients are not penalised. (3) On sign_flip, FedGuard attacker_share (0.243) stays below fair share (0.30); AutoGM lets attackers claim 0.393. (4) FedGuard macro-F1 on clean (0.140) is below FedAvg (0.153) — the tighter trust weighting under high variance mixed-eps costs ~1.3 ppt accuracy on clean data. Under sign_flip FedGuard (0.107) matches FedAvg (0.120) within noise. (5) Variance is high across seeds: two of six FedGuard runs collapse (0.080). Mixed-eps + DP is a hard regime.
- **Evidence:** `results/figures/b5_fedguard_vs_autogm.png`, `results/master.csv` (name=p9_mixed_eps, 18 rows)
- **Decision:** Hypothesis partially confirmed: FedGuard protects honest clients (HRR) under mixed privacy far better than AutoGM. Accuracy advantage is present but modest and seed-sensitive. Main thesis claim: FedGuard reduces HRR from 0.41 (AutoGM) to 0.11 under heterogeneous privacy.

---

## Audit of the 21-31 Oct runs (17 Nov 2026)

### F46
**The 20-round / patience-5 / min-5 setting used from 21 Oct stopped DP runs while the model was still in its "all Benign" warm-up; 40 rounds beat 20 rounds in 31 of 32 paired configurations. All 129 such runs are superseded.**
- **What we did:** On 21 Oct `configs/k10_base.yaml` was changed from max 40 / patience 15 / min 10 rounds to max **20** / patience **5** / min **5** "for speed", in the middle of Phase 6 (30 of 69 runs had been made with 40). Phases 7-9 (B5, the E5 ablation, mixed-eps) were run with it. We compared the 32 K = 10 configurations that exist with both settings (same seed, partition, aggregator, attack, epsilon) and read the per-round logs.
- **What we found:**
  - Under DP the global model predicts **only Benign for the first ~8 rounds** (validation macro-F1 exactly **0.0797** = Benign F1 / 10, benign FPR 0), then starts to learn (e.g. FedAvg + DP, sign flip, seed 44: 0.0797 for rounds 1-8, 0.113 at round 10, final test **0.153**). With min 5 / patience 5 the same run stopped at **round 6** and reported **0.080**. 27 of the 128 twenty-round runs (**21%**) stopped at round 6 with best round 1 - this is the "29% of runs collapse" reported in F42 / the P7 note, an artefact of early stopping, not of the aggregators.
  - Paired 40-round vs 20-round test macro-F1: 40 rounds higher in **31 of 32**, one tie, mean **+0.063** (e.g. AutoGM + DP sign flip seed 42: 0.152 vs 0.035; FedAvg no DP clean seed 42: 0.382 vs 0.288).
  - The change also altered privacy: sigma is calibrated for the whole round budget, so 20-round runs use less noise per round than B2 and the 40-round runs - the two sets are different experiments and cannot be mixed in one table (the README did).
  - Separate run names (`b5_fedguard`, `e5_ablation`, `p9_mixed_eps`) broke the shared `k10` de-duplication (F40): e.g. the mixed-eps AutoGM runs were trained twice.
- **Evidence:** `results/runs/_superseded_20round_F46/` (129 runs, kept, not used), e.g. `k10_a0.5_k10_e5_eps3_c2_sign_flip0.3_s44_dfb34c/rounds.csv` vs the 40-round `k10_a0.5_k10_e5_eps3_c2_sign_flip0.3_s44_7b49a6/rounds.csv`; the 21-31 Oct `results/master.csv` in git history (commit dac2716).
- **Decision / impact:** `k10_base.yaml` restored to **40 / 15 / 10** (the documented DP budget). F42-F45, the P6-P8 notes and the README results are withdrawn and re-done from valid runs only; every K = 10 experiment uses the shared name `k10`. Lesson (same as F18 and F28): never shorten early stopping without checking the learning curves - under DP the warm-up alone lasts longer than patience 5.

### F47
**Under mixed privacy (eps 1 / 3 / 8 across clients) AutoGM gives weight 0 to exactly the four MOST private clients (eps 1), in every round; FedGuard keeps them. F45 stated the opposite.**
- **What we did:** Read `weights_log.csv` of the mixed-eps runs (alpha 0.5, epsilon [1, 3, 8] cycled over clients, so clients 0, 3, 6, 9 have eps 1) - AutoGM lam_scale 4 and FedGuard quadrature + R4, seed 42.
- **What we found:** AutoGM mean weights: eps-1 clients (declared radius **22-25**) **0.000** each; eps-3 clients (radius ~9-10) 0.08-0.11; eps-8 clients (radius ~4.6-5.0) **0.23-0.24** each. Its HRR of exactly 0.40 = those 4 of 10 clients. FedGuard gave the eps-1 clients 0.11-0.12 each (fair share 0.10). F45 wrote that AutoGM "under-weights high-eps=8 clients (whose updates are small)": the reverse of the data. Under FedGuard (without s_floor) the clients that lost weight were instead low-noise eps-8 clients (weights 0.036-0.10), whose small, honest non-IID residual is visible above their small noise - see F48.
- **Evidence:** `results/runs/_superseded_20round_F46/k10_a0.5_k10_e5_autogm-lam4_eps1-3-8_c2_s42_3789f2/weights_log.csv` and `.../p9_mixed_eps_a0.5_k10_e5_fedguard-k2-lam1-quadrature-r4z3_eps1-3-8_c2_s42_26b1e7/weights_log.csv`. Both are 20-round runs (F46): the per-round weight pattern does not depend on early stopping, but these runs are not used as results - the claim is re-checked on the 40-round mixed-eps runs (`configs/sweeps/mixed_eps_baselines.yaml` and the FedGuard counterpart).
- **Decision / impact:** This is the paper's hospital story measured on real IDS training: the most privacy-careful organisations are silenced by a robust aggregator that ignores declared noise. It is the central result to re-measure with valid runs (mixed-eps grid, 3 seeds, 40 rounds).

### F48
**FedGuard's allowance s collapses to 0 under DP, so any honest client with a visible residual is cut; an optional floor (s_floor = "noise") fixes it on synthetic data and is tuned on validation.**
- **What we did:** Inspected FedGuard's per-round diagnostics in real runs, then added `s_floor: noise` to `aggregators.fedguard`: s >= one standard deviation of the noise in the residual estimate of the median client (quadrature r_eff (2/d)^(1/4), linear r_eff / sqrt(2d)) - the same quantities R4 uses, with z = 1. Without DP r_eff = 0, so the floor is 0 and nothing changes. Synthetic check (`tests/test_aggregators.py`, 20 seeds): 4 very private + 3 medium + 3 low-noise honest clients with a small common non-IID spread.
- **What we found:** In the real mixed-eps runs `allowance_s` was **0.0 in every round**: more than half of the residuals are clipped to 0 (hidden by noise, plus R4), so median = MAD = 0, s = 0 and lam = lam_scale x s -> 0, turning the trust step into a cliff. This is the fragility predicted in F31. Synthetic HRR: linear + R4 **0.115 -> 0.035** with the floor, quadrature + R4 **0.125 -> 0.005**; AutoGM (lam_scale 4) **0.40**. A far attacker (-5 x the update) still gets weight 0, and permutation and scale invariance hold (tests).
- **Decision / impact:** `s_floor` is a candidate like R4: `configs/sweeps/p7_fedguard_tune.yaml` chooses mode x R4 x s_floor x lam_scale on the **validation** split (seed 42, eps 3, alpha 0.5, no attack + 30% sign flip, mean val macro-F1 - the same protocol as AutoGM's lambda, F39), then the settings are frozen for every test-set experiment. Reported either way.

### F49
**The CPU, not the GPU, is what overheats during training: 95 C with two jobs. One job with turbo boost off, 2 CPU threads and a thermal guard keeps it at about 80 C or less, with the same throughput as two jobs.**
- **What we did:** Read the CPU thermal zone (Windows performance counter) and the GPU temperature while the queue ran: first 2 jobs (default torch threads, turbo on), then 1 job; capped torch / OpenMP / MKL threads at 2 per process; set the Windows "maximum processor state" on AC to 99% (this disables Intel turbo boost; revert with `powercfg /setacvalueindex SCHEME_CURRENT SUB_PROCESSOR PROCTHROTTLEMAX 100` then `powercfg /setactive SCHEME_CURRENT`); added `scripts/windows/thermal_guard.ps1`, which creates `results/runs/THROTTLE` at 78 C and removes it at 70 C, while the runner waits before the next client as long as that file exists. Also moved every client's training data onto the GPU and gather each batch there in one operation (`train.BatchTensorDataset`).
- **What we found:** 2 jobs: CPU **94.9 C**, GPU 74 C, CPU load 82%, ~74 s per round per job. 1 job, turbo off: **37 s per round** - the same throughput as 2 jobs - because one training process is bound by a single CPU core launching thousands of tiny GPU kernels (Opacus per-sample hooks, DPLSTM's Python-level time loop): its CPU time equals its wall time. Even so the CPU climbs to ~80 C in ~90 s, so the guard cools it for ~25 s every 2-3 rounds (~20% slower). GPU-resident batches give **bit-identical** updates to the row-by-row loader (max difference 0.0 on real K = 10 DP rounds; unit test) and cut CPU time by ~8% only - the remaining CPU work is kernel launching, which only CUDA graphs / compilation could remove (not attempted: not supported with Opacus' hooks on Windows without risk to the DP guarantees). The aggregator stays in NumPy on the CPU (hard rule; < 2% of a round).
- **Evidence:** `logs/thermal.log`, `logs/queue_s0.log` ("cooled Ns" in round lines), `tests/test_train.py::test_batched_loader_gives_the_same_batches_as_row_by_row`.
- **Decision / impact:** Default queue = **1 job**, 2 threads, guard 78/70 C checked every 5 s, turbo off on AC. Later changed at the team's request to one check every 25 s, with the thresholds lowered to 75/68 C so that the slower check does not let peaks pass ~80 C. A 40-round K = 10 DP run takes ~30 min including cooling. Waiting never changes a result (every client and round is seeded independently of time). Round times in `rounds.csv` exclude the cooling waits.

### F51
**The separate thermal-guard process was killed when a Claude Code session ended and left its "cooling pause" file behind, so training waited for a signal that never came (~40 min, then the laptop was shut down for the night).**
- **What we did:** On 18 Nov at 11:33 the queue log had stopped at 00:56 with no training process alive. Read `logs/thermal.log`, the run log and the Windows System event log.
- **What we found:** At 00:56:31 the guard (`thermal_guard.ps1`) created `results/runs/THROTTLE` (CPU 76.9 C) and then stopped logging: it had been started from a Claude Code shell, and ending that session killed the processes started from it. The training process (started from a different shell) survived but waited before its next client for the file to disappear, which never happened. The laptop was shut down by the user at 01:38 (event 1074) and booted at 11:28. Nothing was lost except time: the run resumed from its round-19 checkpoint.
- **Decision / impact:** The thermal guard is now a thread inside every training process (`run_experiments.py --thermal-high/--thermal-low/--thermal-every`, same thresholds 75 / 68 C every 25 s, same `logs/thermal.log`), so protection exists exactly while training runs and can never strand it; `thermal_guard.ps1` is retired. `queue_start.ps1` launches jobs through WMI (parent process: WmiPrvSE), so closing a window or ending a Claude session does not stop them - only `queue_pause.ps1` does. Lesson (as F41): an unattended job needs every safety mechanism to fail safe, not just to work.
- **Follow-up (same day):** the first WMI-launched job ran **~3.7x slower** (139 s per round instead of 37 s) at low temperature with the GPU clock at 277 MHz: Windows 11 treated the windowless process as background and applied power throttling (EcoQoS). `run_experiments.py` now opts its process out (`SetProcessInformation`, ProcessPowerThrottling, execution speed never throttled; logged as 'power throttling (EcoQoS) disabled ... True'); rounds went back to 36-37 s. With the fans on Max, turbo boost on vs off was measured: 36.7 vs 36.4 s per round and the same ~25 s cooling pause about every 2 minutes - the job is no longer limited by CPU clock speed, so turbo stays off (same speed, less power). Effective pace: ~44 s per round including pauses, ~30 min per 40-round run.

### F50
**FedGuard's settings, chosen on the validation split: quadrature residual + R4 (z = 3) + s floor + lambda_scale 4. The top two settings are practically tied on macro-F1; they differ strongly in honest rejection. At one shared epsilon of 3, no setting keeps sign-flip attackers below their share.**
- **What we did:** 8 settings (one change at a time from the guide's default: R2 mode, R4, s floor, lambda_scale; `configs/sweeps/p7_fedguard_tune.yaml`), each with no attack and with 30% sign-flip attackers, K = 10, alpha 0.5, epsilon 3, seed 42, 40-round budget. Rule fixed before the results (same protocol as AutoGM's lambda, F39): the highest mean **validation** macro-F1 over the two scenarios. No test number was looked at.
- **What we found (validation):**

  | Setting | val macro-F1 none / sign flip | mean | HRR (none) | attackers' weight (sign flip) |
  |---|---|---|---|---|
  | **quadrature + R4 + s floor, lambda 4** | 0.2040 / **0.1520** | **0.1780** | **0.005** | 0.289 |
  | linear, lambda 1 (guide default rule) | 0.2069 / 0.1489 | 0.1779 | 0.200 | 0.261 |
  | linear + R4 + s floor, lambda 4 | 0.2043 / 0.1461 | 0.1752 | 0.005 | 0.278 |
  | linear + R4 + s floor, lambda 1 | 0.2043 / 0.1455 | 0.1749 | 0.005 | 0.280 |
  | quadrature, lambda 1 | 0.2056 / 0.1427 | 0.1742 | 0.115 | 0.287 |
  | quadrature + R4 + s floor, lambda 1 | 0.2043 / 0.1424 | 0.1734 | 0.005 | 0.283 |
  | quadrature + R4, lambda 1 | 0.1995 / 0.1400 | 0.1697 | 0.020 | 0.271 |
  | linear + R4, lambda 1 | 0.1995 / 0.1357 | 0.1676 | 0.020 | 0.266 |

  - The spread of mean validation macro-F1 is small (0.168-0.178; single seed), and the top two differ by 0.0001: macro-F1 hardly separates the settings in this scenario. Honest rejection does: without the s floor (and R4) FedGuard wrongly sidelines 11.5-20% of honest clients on clean data, with it 0.5%. The s floor, which fixes the s = 0 collapse (F48), appears in the four best settings.
  - **Sign-flip attackers keep 26-29% of the weight in every setting** (their share of clients: 30%; their share of the data, which FedAvg gives them: 21%). This was predicted (F39): at one shared epsilon of 3 a sign-flipped update moves ~1-1.5 further than an honest one, while every update carries noise of length ~13 that wobbles by ~0.07 per client and by +/-10% between clients - the attack is buried in the noise for every distance-based method.
- **Evidence:** `results/p7_fedguard_tune/selection_val.csv` (`python scripts/make_plots.py --tune`); runs `results/runs/k10_a0.5_k10_e5_fedguard-*_eps3_c2*_s42_*`.
- **Decision / impact:** **Frozen** in `configs/fedguard_frozen.yaml` for every FedGuard test-set experiment (E5, mixed privacy, E4, E6 ablation, E7 stress) and the live demo; not changed after any test result is seen. Report both facts honestly: the choice rests on a near-tie on macro-F1 and a large difference in honest rejection, and at a shared epsilon FedGuard is not expected to beat AutoGM on sign flip - its distinctive claim is tested where clients have different privacy levels (mixed privacy, E4).

### F52
**Live demo (5 organisations on Flower, 10 rounds, frozen settings): both aggregators give the gaussian attacker weight 0; AutoGM silences the epsilon-1 "hospital" in every round, FedGuard only in half of them.**
- **What we did:** `scripts/windows/demo_flower.ps1` with `configs/demo_fedguard.yaml` / `demo_autogm.yaml`: K = 5 (alpha 0.5, seed 42), 1 local epoch, 10-round privacy budget, epsilon [3, 1, 8, 8, 3] (client 1 = the most private), client 0 = gaussian attacker (10x the honest length), Flower deployment mode on one laptop.
- **What we found (trust weight per round):** attacker 0.000 in every round for both. Hospital: **AutoGM 0.025-0.057 in all 10 rounds** (rejection threshold 0.5/K = 0.10), while it gives the low-noise epsilon-8 client 2 almost half the weight (0.48); **FedGuard: a full fair share (0.25) in 5 of 10 rounds, 0.034-0.090 in 4, 0 in round 4; mean 0.148** vs 0.284 for the other honest clients. Validation macro-F1 after 10 rounds ~0.12 (not the point of a 10-round, 1-epoch demo).
- **Evidence:** `results/demo_fedguard/`, `results/demo_autogm/` (flower_weights.csv; replay with `scripts/demo_dashboard.py --dir ...`).
- **Decision / impact:** The demo shows the effect the paper predicts, but honestly: FedGuard protects the private client partly, not fully, in this small 5-client, 1-epoch setting (few clients make the median / MAD allowance coarse). Say so when presenting; the measured effect on the real experiments is in E4 / mixed privacy.

### F53
**The same run trained on two different Kaggle T4 sessions is bit-identical (20 of 20 pairs); trained on a Kaggle T4 and on the laptop's RTX 3050 it differs by 0.0034 test macro-F1 (1 pair) - smaller than the seed-to-seed spread.**
- **What we did:** kaggle-1 started from the older queue (before the explicit reservations of F50) and, being faster than expected (~25 min per run per T4), trained 40 runs, 21 of which had already been trained elsewhere: 20 by kaggle-2/3/4 (also T4) and 1 FedGuard tuning run by the main laptop (RTX 3050). Compared every duplicated pair before importing (`results/exports/cross_machine_kaggle1.csv`, not committed).
- **What we found:** T4 vs T4: test macro-F1 difference **0.0000 in all 20 pairs**, and the validation macro-F1 is identical in every round - the engine is fully deterministic on the same GPU type, across separate machines and sessions. T4 vs RTX 3050 (run `..._fedguard-k2-lam4-linear-r4z3-sfnoise_eps3_c2_s42_c78ef3`): round 1 identical, then the tiny floating-point differences between GPU models grow over 40 rounds (largest per-round validation difference 0.016, best round 37 vs 40); final test macro-F1 0.1982 vs 0.2016 (**difference 0.0034**). For comparison, the seed-to-seed standard deviation of the same kind of run is 0.006-0.03.
- **Decision / impact:** Runs from the laptop and from Kaggle are combined in every table; each run's `machine` label is kept in `master.csv`, and the report states that experiments ran on two GPU types. The first imported copy of a duplicated run is kept (the validation-based FedGuard selection, F50, used the laptop's copy). Second confirmation (19 Nov): the kaggle-6 share was accidentally run twice on two accounts; all 16 runs are again bit-identical (max test macro-F1 difference 0.0). Limitation: only one cross-GPU pair; the cross-GPU effect is small but not zero, so tables do not claim differences smaller than ~0.005 between runs from different GPU types.

---

## Phases 7-8 - FedGuard results (40-round budget, frozen settings F50)

### F54
**Main attack table (K = 10, alpha 0.5, one shared epsilon of 3, 30% attackers, seeds 42-44): FedGuard and AutoGM are tied on every attack; both remove gaussian attackers; neither keeps sign-flip or label-flip attackers below their share.**
- **What we did:** E5: FedAvg (with and without DP), AutoGM (lam_scale 4, F39) and FedGuard (frozen, F50) under no attack, label flip, sign flip and gaussian attacks; the same partitions, seeds and attackers for every method (paired).
- **What we found (test macro-F1, mean +/- std; attackers' weight share in brackets):**

  | Attack | FedAvg no DP | FedAvg eps 3 | AutoGM eps 3 | FedGuard eps 3 | FedGuard - AutoGM per seed |
  |---|---|---|---|---|---|
  | none | 0.370 +/- 0.015 | 0.218 +/- 0.006 | 0.210 +/- 0.022 | 0.203 +/- 0.013 | -0.001, -0.018, -0.002 |
  | label flip | 0.303 +/- 0.019 | 0.173 +/- 0.036 | 0.123 +/- 0.039 (0.32) | 0.126 +/- 0.041 (0.30) | +0.003, +0.006, 0.000 |
  | sign flip | 0.264 +/- 0.036 | 0.163 +/- 0.015 | 0.152 +/- 0.002 (0.32) | 0.150 +/- 0.001 (0.30) | -0.001, -0.001, -0.003 |
  | gaussian | 0.338 +/- 0.019 | 0.145 +/- 0.012 | 0.206 +/- 0.009 (0.00) | 0.212 +/- 0.005 (0.00) | +0.011, +0.001, +0.007 |

  FedAvg gives attackers their share of the data (0.21). Both robust aggregators give gaussian attackers weight 0 and recover from that attack (0.21 vs 0.145 for FedAvg); against sign and label flip they give attackers ~0.30-0.32 and do not beat FedAvg. FedGuard's honest rejection stays <= 0.011; AutoGM's is 0 here (one shared epsilon gives all clients the same noise radius, F36).
- **Evidence:** `results/e5_attacks/summary.csv`, `paired_fedguard_vs_autogm.csv`, `per_class_recall.csv`, figure `e5_attacks.png`.
- **Decision / impact:** At one shared epsilon FedGuard is a safe drop-in for AutoGM but not better - as predicted by F39 / F50: the sign-flip displacement (~1-1.5) is buried in noise of length ~13 for any distance-based rule. Reported as is.

### F55
**Mixed privacy (epsilon 1 / 3 / 8 across clients) - the paper's core scenario: AutoGM silences every most-private client; FedGuard treats every honest client fairly at the same accuracy. With 30% sign-flip attackers both robust aggregators do worse than FedAvg.**
- **What we did:** K = 10, alpha 0.5, epsilon [1, 3, 8] cycled over the clients (clients 0, 3, 6, 9 have epsilon 1), no attack and 30% sign flip, seeds 42-44, FedAvg / AutoGM / FedGuard.
- **What we found:**

  | | macro-F1 none | HRR none | mean weight of an honest client at eps 1 / 3 / 8 | macro-F1 sign flip | attackers' weight |
  |---|---|---|---|---|---|
  | FedAvg | 0.190 +/- 0.012 | 0.333 | 0.087 / 0.125 / 0.116 (sample sizes) | **0.153 +/- 0.002** | 0.208 |
  | AutoGM | 0.219 +/- 0.033 | **0.400** | **0.000** / 0.091 / **0.238** | 0.113 +/- 0.037 | **0.395** |
  | **FedGuard** | 0.214 +/- 0.038 | **0.004** | **0.102 / 0.102 / 0.101** | 0.118 +/- 0.033 | 0.276 |

  - **The central claim holds on real IDS training:** AutoGM gives each epsilon-1 client weight 0 in every round (HRR exactly 0.40 = those 4 of 10 clients) and over-trusts the low-noise epsilon-8 clients; FedGuard gives every honest client almost exactly the fair share 1/K, whatever its privacy level, with the same macro-F1 (per seed 0.201 / 0.256 / 0.183 vs AutoGM 0.217 / 0.253 / 0.186). Confirms F47 with 3 seeds and the 40-round budget.
  - **Negative result:** with sign-flip attackers, FedGuard (0.118) and AutoGM (0.113) both fall below FedAvg (0.153). Most of the gap is seed 44, where both robust aggregators collapse to predicting only Benign (macro-F1 0.080, binary F1 ~0) while FedAvg keeps 0.151; seeds 42 / 43: FedGuard 0.138 / 0.136, AutoGM 0.105 / 0.153, FedAvg 0.154 / 0.153. FedGuard gives the attackers less weight than AutoGM (0.28 vs 0.39) but more than FedAvg (0.21).
- **Evidence:** `results/e5_mixed_privacy/summary.csv`, `mean_weight_by_epsilon.csv`, figure `e5_mixed_privacy.png`.
- **Decision / impact:** This is the result the report leads with (objectives O2 + O3): FedGuard removes the privacy-robustness conflict for honest clients. It is reported together with its limit: when attackers are present under mixed privacy, neither robust aggregator beats a plain average in this setting.

### F56
**E4 (honest clients only, 2 seeds): AutoGM wrongly sidelines 27-36% of honest clients even without DP and 40% under mixed privacy; FedGuard stays at or below 10% everywhere. Without DP at strong non-IID, FedGuard doubles AutoGM's macro-F1.**
- **What we did:** epsilon {inf, 3, 1, mixed 1-3-8} x alpha {0.1, 0.5, 100} x seeds {42, 43}, no attackers, AutoGM vs FedGuard.
- **What we found (mean over the 2 seeds):**

  | HRR (AutoGM / FedGuard) | no DP | eps 3 | eps 1 | mixed |
  |---|---|---|---|---|
  | alpha 0.1 | 0.36 / 0.05 | 0.10 / 0.00 | 0.09 / 0.00 | 0.40 / 0.01 |
  | alpha 0.5 | 0.36 / 0.06 | 0.00 / 0.00 | 0.00 / 0.00 | 0.40 / 0.01 |
  | alpha 100 | 0.27 / 0.10 | 0.00 / 0.00 | 0.00 / 0.00 | 0.40 / 0.00 |

  Macro-F1 (AutoGM / FedGuard): no DP 0.099 / **0.209** (alpha 0.1), 0.386 / 0.397 (0.5), 0.450 / 0.445 (100); with DP the two are within +/- 0.02, except mixed privacy at alpha 100 (0.263 / 0.223, AutoGM better) and at alpha 0.1 (0.111 / 0.125).
  - The conflict exists without DP too: under non-IID data honest updates differ, and AutoGM's distance rule sidelines the unusual ones (at alpha 0.1 its model collapses, macro-F1 0.099). FedGuard's residual-based allowance keeps them.
  - Under one shared epsilon AutoGM's HRR is ~0 (every client has the same noise radius, F36); under mixed privacy it is 0.40 at every alpha.
- **Evidence:** `results/e4_conflict/*.csv`, figure `e4_conflict.png` (the epsilon-8 column comes from E7, seed 42 only, marked n = 1).
- **Decision / impact:** Objective O2 is answered: the honest-rejection problem is real and measurable on IDS data, driven by unequal noise and by non-IID spread; FedGuard removes it in all 12 cells. Two seeds per cell: read as trends.

### F57
**E6 ablation (one change at a time from the frozen settings, 3 seeds): no single refinement changes macro-F1 beyond the seed spread; the s floor and R4 lower honest rejection; without R1 FedGuard gives everyone equal weight.**
- **What we found (macro-F1 none / sign flip; HRR none / sign flip):** frozen 0.203 / 0.150 (0.002 / 0.007); linear mode 0.203 / 0.148; lambda_scale 1: 0.203 / 0.147; **no R4** 0.201 / 0.145 (HRR **0.033** / 0.019); **no s floor** 0.196 / 0.144 (HRR **0.013 / 0.032**); **no R1** 0.203 / 0.147, HRR 0 and attackers' weight exactly 0.300 (equal weights: without the centre-noise correction every residual is 0 and nobody is distrusted).
- **Evidence:** `results/e6_ablation/summary.csv`, figure `e6_ablation.png`.
- **Decision / impact:** At one shared epsilon the refinements matter for fairness (honest rejection), not for accuracy; this matches F50. Reported as is.

### F58
**E7 stress (seed 42): FedGuard gives attackers less weight than AutoGM at every attacker share and helps most when the noise is smallest (epsilon 8); at 40% attackers every method breaks.**
- **What we found:** attackers' weight at 10 / 20 / 30 / 40% sign flip (epsilon 3): AutoGM 0.115 / 0.232 / 0.325 / 0.406; **FedGuard 0.095 / 0.174 / 0.289 / 0.364**; FedAvg 0.038 / 0.065 / 0.205 / 0.424 (their data share). Macro-F1 at 40%: 0.080 for all three (only Benign predicted). Epsilon 8 with 30% sign flip: FedGuard **0.170** (attackers 0.248) vs AutoGM 0.110 (0.313) vs FedAvg 0.173; epsilon 1: all ~0.13. No attack: FedGuard 0.235 / 0.202 / 0.173 at epsilon 8 / 3 / 1.
- **Evidence:** `results/e7_stress/attacker_share.csv`, `epsilon.csv`, figure `e7_stress.png`.
- **Decision / impact:** Breaking points: 40% attackers (every method) and epsilon <= 3 for detecting sign flip (the attack is hidden in the noise). FedGuard's advantage against attackers grows as the noise shrinks, as the noise-radius argument predicts. Single seed: trends only.


### F59
**IJPE revision (3 Dec 2026): the faculty asked for stronger baseline comparisons and more reliable results, so four classical robust baselines were added, every main comparison moves to 5 paired seeds, and the E4 conflict grid gets a third seed.**
- **What we did:** Implemented Multi-Krum (f = 3 assumed Byzantine clients, the true count, which favours it; m = K - f = 7 kept), coordinate-wise median, coordinate-wise trimmed mean (beta 0.3: 3 + 3 of 10 values dropped per coordinate) and FLTrust in `aggregators.py` (pure NumPy). FLTrust's root set is 100 rows of the validation split, which the server already holds for early stopping; the server's root update uses the clients' learning rate and the median client's number of local steps, so FLTrust's rescaling of every update to the root update's length does not handicap it (`fl_sim.py`, `server_update`). For the coordinate-wise rules the logged weight is a client's influence share (the fraction of coordinates in which its value enters the aggregate, divided by the number of values kept per coordinate), so HRR and attackers' weight share stay comparable across all rules. Tests: `tests/test_robust_baselines.py` (unit tests on synthetic vectors + two real engine rounds per rule with and without DP). Partitions for seeds 45 and 46 (alpha 0.5, K = 10). Queue `c84273ba` (`configs/sweeps/QUEUE_IJPE_not_run.txt`, not the active QUEUE.txt): 188 configs, 184 new runs - 120 for the new baselines (E5 grid + mixed privacy, seeds 42-46), 44 giving FedAvg / DP-FedAvg / AutoGM / FedGuard seeds 45-46, 20 giving E4 seed 44; trained on 6 Kaggle accounts (12 T4 shares).
- **What we found:** not run. On 3 Dec 2026 the team decided not to start new runs; the IJPE paper is revised from the existing 207 runs only (reliability from bootstrap confidence intervals on the saved confusion matrices and paired seed comparisons).
- **Evidence:** `configs/sweeps/ijpe_*.yaml`, `configs/sweeps/QUEUE_IJPE_not_run.txt`, `tests/test_robust_baselines.py`.
- **Decision / impact:** The code, tests and queue stay available for future work; the paper does not report the new rules. The laptop keeps its `results/runs/PAUSE` file (no local training): the end-to-end check of the new rules ran as engine tests on toy data instead of a local smoke sweep.

### F60
**Reliability analysis of the existing runs for the IJPE paper (no new training): the FedGuard-AutoGM accuracy differences under one shared epsilon are statistical ties, while the mixed-privacy fairness gain and the Gaussian-attack gain are large relative to their intervals; test-set sampling error is small next to seed-to-seed variation.**
- **What we did:** `scripts/reliability_stats.py` on the 97 runs behind the paper's comparisons (B0, B1, B2, E5 with 30% attackers, mixed privacy): 95% t-intervals over seeds; paired t-tests and exact Wilcoxon tests on identical partitions/seeds/attackers; 2,000 bootstrap resamples of every run's test set drawn from its saved confusion matrix (each recomputed point estimate equals the stored metric); trust weights of every honest client in every round of the mixed-privacy runs; E0 ratio intervals. Outputs in `results/reliability/`.
- **What we found:** FedGuard - AutoGM macro-F1 at shared eps 3, pooled over the four attack conditions: **+0.000 [-0.004, +0.005]** (12 pairs, exact Wilcoxon p = 0.76). FedGuard - DP-FedAvg: Gaussian **+0.067 [+0.032, +0.102]** (p = 0.015), label flip **-0.048 [-0.085, -0.011]** (p = 0.031), no attack and sign flip not significant. Mixed privacy: HRR difference vs AutoGM **-0.396 [-0.409, -0.383]** (p < 0.001) at macro-F1 difference -0.005 [-0.029, +0.018]; AutoGM gave the eps-1 clients weight exactly 0 in **480 of 480** client-rounds, FedGuard 0.100 (SD 0.005), below half the fair share in 1 of 480. Test-set bootstrap half-width of macro-F1: median 0.003 (max 0.010) under DP, 0.019 (max 0.044) without DP (rare classes predicted). E0 ratio 1.004 [1.003, 1.005] (untrained) and 1.000 [0.999, 1.001] (trained), 75 pairs each. Rounding note: B2 at eps 3 is 0.218462 -> 0.218 (earlier documents printed 0.219).
- **Evidence:** `results/reliability/summary_by_method.csv`, `paired_comparisons.csv`, `mixed_weights_by_budget.csv`, `runs_bootstrap.csv`, `summary.json`.
- **Decision / impact:** The IJPE manuscript reports these intervals and tests (Table 5) and states the shared-epsilon accuracy differences as ties. Built with `paper/tools/build_ijpe.py` from `paper/ijpe/content.py` and the IJPE template.
