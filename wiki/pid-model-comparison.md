# Initial charged-PID model comparison

The offline benchmark compares proton/pion decisions from the same two forward or three central raw signals. It is separate from the 26-feature event BDT and from native Stage 01 deployment. Following local implementation, the owner authorized full-statistics execution on 24 November 2026. Full extraction and subsequent automatic training were launched in tmux on trima; see [launch evidence](../results_test/pid_full_training_20261124/launch-status.md).

## Model choices

**9 December verified status:** full 1998 UV completed on 7 December at 15:30:52 UTC, including all seven asymmetry outputs and six comparisons. Exact reconstruction parity holds across seven arms and 27 branches; twenty final product hashes were freshly checked. Five ML families have 200 jointly estimable comparison slots, logistic regression 186, out of 240. All eleven subsequent pilots are complete; full 1999 UV is running without a recorded campaign failure. Per-period pilot scaling suggests approximately seventy more days under unchanged execution, not a guaranteed ETA. Primary calibration gates still fail and final inference remains suspended. [Dated evidence and timing limits](../results_test/pid_physics_recovery_20261207/report.md).

**7 December recovery:** owner-authorized continuation now uses a separate output root and a controller that waits for owned process groups to finish shutting down. Original training, scientific sources and failed receipts remain unchanged; twenty accepted declaration/Stage01/02 steps are reused. All seven short reconstructions rerun, with exact event-branch parity required before asymmetries. Thirty-eight Linux tests passed; the new tmux session was queued at 12:11 UTC behind authenticated upstream preflight. [Recovery, live-status location and monitoring](../results_test/pid_physics_recovery_20261207/report.md).

**7 December status check:** physics execution stopped at 02:12:22 UTC, after full-1998 Stage01/02 completed for all seven arms (172 runs, 86,610,531 input events). Six Stage05 jobs are accepted; Transformer Stage05 returned zero and wrote 16,748 reconstructed entries but failed the controller's surviving-descendant check. No scientific campaign process remains. All 21 upstream ROOT products are readable; all 13 recorded Stage02/05 hashes match. Full-1998 asymmetries/comparisons and other acquisition pilots have not started. Reviewed recovery must preserve completed upstream products and the failed receipt. [Current evidence and remaining work](../results_test/pid_completed_models_20261202/report.md) · [Dated status](../results_test/pid_completed_models_20261202/status-20261207.json).

**1 December restart:** after the reboot interrupted TabICL, verified prepared caches and completed common100k models were preserved. The unchanged frozen runner now executes 42 full jobs and two separate common100k TabICL jobs through a resource-bounded parallel launcher. Shared allocation is PID 24 CPU / 48 GiB, Stage2 24 CPU / 32 GiB; the initial snapshot shows 17 admitted fits. Full ranking and downstream asymmetry validation remain pending. [Restart evidence, limits and monitoring](../results_test/pid_resume_20261201/report.md).

**2 December current scope:** the owner retired T-JEPA and then cancelled active and queued TabICL work. The controller was stopped before the active TabICL process, preventing the queued forward job from starting. Six active families remain: 36 full cells, **33 complete and three logistic-central not estimable** (`no_finite_tuning_loss`). All 33 saved artifacts and 36 receipts were hash-verified. New declarations, training commands and restart plans exclude both retired families. Historical sources, models and receipts remain preserved; retirement is an operational decision, not a finding of scientific inferiority. [Training inventory](../results_test/pid_completed_models_20261202/training-inventory.json) · [TabICL cancellation](../results_test/pid_completed_models_20261202/retirement-tabicl.json) · [Continuation plan](../docs/plans/2026-12-02-pid-completed-models.md).

**Calibration/test and current execution:** both original 175-run evaluation roles are complete; see the [matched results and learning curves](../results_test/pid_completed_models_20261202/evaluation-summary.md). At full training fraction, all 11 estimable cells fail the primary two-species threshold gate; logistic-central is not estimable. Labels are weak kinematic roles and `evaluation_seen_before: true` remains explicit, so scores are historically inspected descriptive evidence. Test full-fraction log loss is 0.45951/0.49192 central/forward for ResNet versus XGBoost 0.46906/0.49331; no model is selected from these scores. The generic model adapter/comparator passed 97 Linux checks. The real two-run 1998 UV pilot completed Stage01/02/05/08 and all six comparisons on 2 December; every comparison has 240 non-estimable bins, so no numerical sigma comparison is available from the pilot. At 10:56 UTC on 4 December, full 1998 UV was active on 172 runs/86.6 million events: historical-cuts Stage01 complete, five full-detector ML arms at about 42–43% of scoring and forward-only logistic at 85.6%. All 116 pilot product hashes were freshly verified; no campaign failure was recorded. The predeclared exploratory argmax sequence remains complete 1998 UV, remaining pilots and admitted full acquisitions, within 24 CPU/48 GiB. Current scoring uses about six cores; conditional estimates are in the [dated status and monitoring report](../results_test/pid_completed_models_20261202/report.md).

| Family | Implementation and role |
|---|---|
| XGBoost | Fresh four-configuration baseline; depth 2/3, 64/128 trees. The earlier frozen boosters and results remain unchanged. |
| Logistic regression | Linear baseline with training-only scaling, three regularization values. |
| Random Forest | 128 trees, depth 3/6, leaf size 10/30. |
| MLP | Two hidden layers; width 32/64, nonlinear tabular baseline. |
| Residual MLP | Two residual blocks with normalization; width 32/64. |
| Feature-token transformer | Two attention layers, four heads, feature-specific scalar embeddings and a REG pooling token; width 32/64. |

The retired TabICL experiment used a frozen pretrained tabular foundation with four ensemble members. It was chosen for a local, versioned checkpoint and permissive licensing, not from a measured GRAAL performance advantage. [Official TabICL source](https://github.com/soda-inria/tabicl), [package 2.2.0](https://pypi.org/project/tabicl/2.2.0/), and [selection evidence](../results_test/pid_neural_foundation_20261124/model-research.md). Historical [checkpoint provenance](../data/pid_foundation/tabicl/source.json) remains preserved; active campaigns no longer require a foundation checkpoint.

The retired T-JEPA experiment was motivated by the [paper](https://arxiv.org/html/2410.05016) and [author implementation](https://github.com/jose-melo/t-jepa). Its retained implementation uses disjoint feature masks, an EMA full-row teacher and a supervised REG-pooled head; it is **not a reproduction of the paper**. Retained common100k results are historical evidence and are excluded from the active model ranking.

CNNs and graph networks would require meaningful pixel/hit/neighborhood input. They are not appropriate additions to this fixed aggregate-feature contract. Larger networks do not automatically correct weak-label contamination or transfer shifts.

## Matched data policy and learning curves

The frozen matched benchmark selects **one candidate per raw event and detector**, without reading its label during selection. All six active families use those same candidate identities with unit training weights. This policy, originally introduced to include TabICL, remains unchanged after retirement. SHA-256 ordering with the declared seed determines both candidate selection and nested event subsets. No class balancing or label-dependent refill is performed. Removed correlated candidates and coverage are counted; full tuning/calibration/test populations retain reciprocal event-multiplicity weights.

This policy differs from the earlier [event-weighted three-family benchmark](../results_test/pid_model_benchmark_20261123/report.md). Its scores must not be presented as a continuation on identical training inputs. The earlier source, protocol, models and results are preserved.

Default learning-curve fractions are 10%, 30% and 100% of eligible training events. Detector domains are a **fixed declared external prior** across fractions; preprocessing is fitted only on each selected training fraction. Thus the curves measure scaling conditional on that common domain, not a full re-estimation of domain boundaries at each fraction. Tuning and evaluation identities remain fixed. Empty or single-class fractions are explicitly not estimable. Configuration and neural epoch selection use tuning only; no seed or model is chosen from asymmetry shapes.

TabICL context is not silently truncated. The default context limit is 100,000 selected rows per detector/fraction and can be declared differently before running; exceeding it stops the run. Full-statistics runtime and memory therefore need a resource pilot. Inputs are loaded in memory; minibatching the networks does not make the entire workflow an out-of-core pipeline. CPU behavior is validated locally; GPU equivalence and full-cohort performance are not established.

## Manifest and phase separation

[benchmark_pid_extended.py](../scripts/benchmark_pid_extended.py) accepts a new manifest with:

- `schema: 1`, `id`, `label_status: "provisional_weak_kinematic"` and `evaluation_seen_before`.
- `sources`: exact `run`, raw `source_sha256`, `acquisition`, and `role` for every source. Runs and raw identities cannot cross roles.
- `datasets`: candidate JSONL `path`, file `sha256`, and `role`; all four roles must be declared. A shard can contain several runs of the same role.
- `domains`: central and forward region records with `type_or_association`, `feature_ranges` and `allowed_missing_features`, matching the existing PID feature contract.

Candidate rows use the existing weak-role schema, including original source/event/detector indices, role, features, feature status and provisional label status. Acquisition is resolved from the manifest source; if a row also declares it, it must agree. Domain-covered nonfinite features fail the shared model boundary; no family silently imputes them. A manifest is a declaration, not proof that the underlying weak labels or domain have been scientifically qualified. Evaluation visibility is explicitly reported as caller-declared, not independently verified. Historical runs 1325/1326/1328/1329 have already been observed.

Phases are distinct:

1. `declare`: read metadata only; freeze manifest, sources, configuration grids, runtime versions, seed, fractions and checkpoint hash. It does not read candidate shards.
2. `run`: read training/tuning only; fit, select and save models with candidate inventories, hashes, timing and reload checks. It does not open calibration/test payloads.
3. `evaluate --role calibration`: verify the supplied training-receipt hash and artifacts, then read calibration only. Report unchanged two-species weak-role threshold diagnostics.
4. `evaluate --role test`: verify the same frozen training identity, then read test only. Report scores and descriptive metrics without selecting thresholds or refitting.

Both evaluators require `--training-sha256`, obtained from the retained run receipt, as well as the protocol SHA. Test metrics use the fixed score convention; this path does not deploy calibration-derived native decisions. Threshold diagnostics are not a certification of species purity. Outputs use new atomic directories; changed inputs or artifacts fail verification.

Selected NN state is saved as tensors plus primitive metadata and loaded with `weights_only=True`. TabICL context is saved in numeric NPZ with `allow_pickle=False`; reload rehydrates the frozen context and verifies the external checkpoint. Classical estimators use joblib and must be loaded only from trusted local artifacts. Protocols bind absolute input/checkpoint paths and exact runtime versions; relocation requires a new explicit declaration, not an implicit path rewrite.

## Runtime and next scientific campaign

The optional dependency group `pid-neural` in [pyproject.toml](../pyproject.toml) pins PyTorch 2.10.0 and TabICL 2.2.0. Training defaults are 100 supervised epochs, batch size 256, AdamW learning rate 0.001, weight decay 0.0001 and patience 10. Width 32/64 is chosen on tuning. The historical T-JEPA configuration also used 50 pretraining epochs. These are frozen experiment defaults, not claimed optimal hyperparameters.

Local validation uses synthetic features/labels and the real pretrained foundation checkpoint. No GRAAL candidate fit, full-data replay, server transfer or new asymmetry extraction belongs to this implementation task. [Local verification report](../results_test/pid_neural_foundation_20261124/report.md) records executed checks and limits.

The full-data experiment requires audited candidate shards from admissible raw sources, declared run-separated roles including period/UV/VIS coverage, preservation of previously inspected samples, frozen domains/label provenance and a bounded resource pilot. These execution prerequisites are now recorded in the completed-model continuation. Independent species-label qualification remains open. Since 2 December, generic hash-bound score replay supports all six active families at the native Stage01 boundary; parity/provenance checks passed and real-data transfer is running. Higher statistics can change model rankings, but cannot by itself establish clean labels or independent evaluation.

Server CPU verification on 24 November 2026 also passed all 66 tests without skips, using Python 3.14.8 and PyTorch 2.10.0+cpu. Measured wall time 27.48 seconds and peak RSS 824.5 MiB apply only to the synthetic suite. [Server report and cleanup](../results_test/pid_neural_server_20261124/report.md). At that earlier validation checkpoint, no full-statistics campaign had been launched.

The subsequent full campaign adds [streaming extraction](../scripts/build_pid_full_dataset.py) and [disk-backed preparation](../scripts/benchmark_pid_full.py), reusing model adapters; individual estimators may still allocate full numerical arrays. Fresh Linux integration passed 144 tests without skips. The 26-source real pilot passed. At the historical 24 November launch, extraction began at 14:23 UTC for 1,293 training and 175 tuning runs with four workers; calibration/test were deferred. Training-only complete finite domains formed the common prior. The original eight-family common100k and seven-family full-statistics plan preceded the later retirements. That launch record is historical; current six-family completed-fit and evaluation status appears above. [Original frozen configuration and launch evidence](../results_test/pid_full_training_20261124/launch-status.md).
