# Frozen initial PID server campaign

**Goal:** Execute the owner-approved sequence: current h70 inventory, controlled full 1998 UV comparison, other proton UV/VIS period pilots, then all admissible runs through asymmetry extraction.

**Architecture:** Keep the original weak-label boosters, split and feature domains immutable. Add a separately hash-bound inference cohort at the existing Stage 01 routing boundary. Reuse Stage 02, chi-square Stage 05 and Stage 08 with identical settings between cuts and hybrid arms. Compare one acquisition at a time, using its UV/VIS beam profile.

**Authorization:** Owner explicitly approved this sequence on 23 November 2026. Execution and delegated non-Astra implementation are authorized. Work in the current checkout because required PID sources already exist as uncommitted work; do not discard or commit unrelated changes. Remote work uses a new isolated campaign and source snapshot, never modifies other farm campaigns.

## Invariants and gates

- Exploratory frozen-model transfer only; failed primary calibration remains visible. No physical purity/efficiency or independent-label validation claims.
- Preserve training 1321, tuning 1324, calibration 1325/1326 and previously inspected test 1328/1329 roles. New inference does not create a blind test set.
- Catalog target P and UV/VIS, whole-run exclusions, raw schema/identity and measured h70 required. Inventory D and unknown inputs separately; no proton-model inference on them.
- Keep detector cuts, model thresholds, feature units/order/ranges/missingness, polarization, flux policy, pairing/missing-mass, energy and angular/mass bins unchanged. Use established default UV and VIS grids.
- Explicit inference declaration must exactly match selected raw input identities and original bundle hashes. Validate before output; recheck before publication.
- Pilot progression requires successful runtime/native parity and provenance/count closure, at least some actual ML decisions, and common usable polarized exposure for asymmetry. Report coverage shifts and fallback; do not invent physical transfer qualification from these checks.
- New output only under `results_test/pid_server_campaign_20261123/` locally and an isolated same-purpose server root. Record source/input hashes, commands, timing and status. Single numerical thread per worker; choose concurrency after measured pilot.

## Tasks and ownership

- [x] Inventory: `scripts/inventory_pid_h70.py`, inventory tests (Terra). Live v2 inventory: 2,711 catalog/observed files, 1,818 eligible proton UV/VIS h70, 880 D, 12 existing quality exclusions, one source/run mismatch (1509 contains 1508). Exact Ipol schema and metadata checks included; seven tests passed.
- [x] Runtime: existing ROOT 6.40.04/Python 3.14.8/XGBoost 3.2.0 selected; native score parity passed locally and on Linux. No shared environment replacement.
- [x] Inference contract: `scripts/run_preanalysis.py`, PID boundary tests (Sol). 35 passed/one optional baseline skipped; after empty-tree guard, 12 focused cohort tests passed. Immutable bundles and explicit hash-bound cohort.
- [x] Per-profile comparison: `scripts/compare_pid.py`, comparator tests (Sol). 147 selected cases have passing evidence across runs; reconstruction fixtures required existing ROOT vector dictionary initialization. Single-period UV/VIS contract retained.
- [ ] Parent assembles frozen campaign snapshot and per-period runner using existing stage CLIs. Run bounded 1998 pilot, review accounting/performance, then full eligible 1998 UV.
- [ ] Pilot representative unseen eligible runs from remaining P UV/VIS periods. Record schema/coverage/exposure failures by period, then run full eligible cohorts.
- [ ] Independent review, retained receipts/report, update maintained status. Remove disposable builds/caches only after jobs finish; preserve scientific outputs and provenance.

## Execution ledger

- 23 November: inventory v2 confirms initial eligibility unchanged. Original comparison flux and QA transferred after explicit manual approval; SHA-256 `42729e128092a4a1061426c39f524a4ab7891a67f6bb07e6d22bbdd8023aa400`. Existing server production flux has different bytes and was not substituted. Paired QA/exposure gates admit 1,647 runs across 12 periods (172 in 1998 UV); all 137 runs from 2001 UV lack qualified paired flux.
- Source snapshot: 356 source/configuration files, both unchanged PID bundles. Snapshot and drivers transferred after explicit manual approval. Checks and artifacts live under `results_test/pid_server_campaign_20261123/`; server isolated root `/data/graal/results_test/pid_server_campaign_20261123/`.
- Campaign reviewed by two Sol agents. Resume binds prior inputs/products/commands/cohort; parity binds current exact model/runtime; raw hashes checked by Stage 01 and again at final publication. Thirteen helper tests passed without scientific subprocesses.
- First pilot stopped at historical Stage 01 merge: driver discarded inherited ROOT PYTHONPATH in child environment. No full replay launched. Driver corrected to append inherited runtime paths after explicit source aliases; smoke passed. Original attempt remains unchanged. Corrected driver transfer awaiting separate auto-review approval at this ledger update.

## Verification focus

Wrong bundle, conflicting run/SHA, wrong acquisition, unlisted input and changed sidecar must fail. No-sidecar behavior stays unchanged. Domain and missingness fallback remain enforced. Profile mismatches fail. Cohort identity and raw exposure counts remain equal between arms, including zero selected yield. Runtime/header inventory is dated evidence, never a live-state guarantee.

## Offline model-family comparison requested 23 November

The owner also requested additional initial-PID model families and a matched comparison. This does not replace the frozen-model server sequence. Before native integration, compare the unchanged selected XGBoost boosters with logistic regression (`C=0.1,1,10`, training-only event-weighted scaling) and Random Forest (128 trees, depths 3/6, minimum leaf roles 10/30, seed 20261123). Use the original candidate identities, detector domains, feature order and event weights. Fit only run 1321, choose configurations only on run 1324 weighted logloss, then describe calibration on already-seen runs 1325/1326 with the unchanged two-species threshold gate. No 1328/1329 payload or server-data access belongs to this benchmark; no model selection from asymmetries.

Sol owns the benchmark CLI and synthetic tests; Terra reviews independently; the parent freezes the metadata/source-bound protocol before executing the bounded real comparison. Evidence belongs in `results_test/pid_model_benchmark_20261123/`. New model artifacts remain offline-only until their native inference and provenance contracts are implemented and verified. Independent species-label qualification remains open regardless of weak-role benchmark ranking.

Completed: frozen protocol SHA-256 `940d1faef81ea47f5bbda8c5b68fd7a32645a001ba878bd299c154eb809f9661`, bounded run exit 0 in 1.979 s, 16 tests passed and independent input/artifact review passed. All six selected detector/family combinations failed the unchanged two-species weak-role gate. No new native integration or asymmetry replay was performed. [Benchmark report](../../results_test/pid_model_benchmark_20261123/report.md) records the matched metrics and limitations; open native/scientific work is mapped in [current status](../../wiki/status.md).
