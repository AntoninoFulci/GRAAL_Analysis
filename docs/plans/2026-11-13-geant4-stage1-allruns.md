# Geant4 Stage-1: high-statistics comparison on all proton runs

> **For agentic workers:** use `superpowers:subagent-driven-development`; task ownership and independent review belong to the main orchestrator. Use Terra/Sol, never Astra. Do not commit, push, change existing campaigns, or overwrite historical products.

**Goal:** train independent UV/VIS Stage-1 candidates with higher-statistics Geant4 observations, then compare frozen candidates and historical models on every eligible proton run.

**Architecture:** retain the accepted detector response and the current native chain. Produce one independent, continuous final stream per physically open channel and beam profile. Reuse the existing single-profile observed manifest, split, training and comparison interfaces; do not introduce multi-cohort aggregation or adaptive final-test sampling.

**Tech Stack:** existing ROOT/Geant4/native reconstruction and Python Stage-1/Stage-08 tools.

**Spec:** owner instructions of 13 November 2026: all runs except deuterium; previous 100 GB / 72 h envelope no longer limits this campaign; dimension resources before production; main agent plans, non-Astra workers implement and independently review. Scientific scope remains Stage-1 training and asymmetry comparison.

## Global constraints

- Preserve accepted GRAAL_26/current response, original sources, raw data, previous MC, historical models, period-specific measured-data cuts and established MC PID policies.
- Preserve 26 features/order, schema 2 / `pairing_missing_mass`, channel weights/branching conventions, flux/exposure policy, scientific bins, ratio/likelihood and finite-bin divisors.
- No Stage-2, detector retuning, nuclear generator, absolute-efficiency project, theory or automatic replacement of the historical BDT.
- All run counts below describe inventory, not exposure/quality-qualified membership. Keep excluded/missing runs explicit.
- Test/planning campaign root: `results_test/geant4-stage1-allruns-20261113/` locally and `/data/graal/results_test/geant4-stage1-allruns-20261113/` on trima. This is a comparison campaign, not a promoted production model. Preserve necessary scientific inputs, manifests, ledgers, logs and models; remove only disposable builds/cache after checking jobs.
- Set `PYTHONDONTWRITEBYTECODE=1`, absolute campaign `TMPDIR`/`MPLCONFIGDIR`, pytest cache/basetemp inside campaign. Preserve all pre-existing dirty changes. No git integration by workers.
- Truth identity is original file SHA256 + entry. Fixed final streams are split once, before selection; no old pilot test is reused as a fresh final test. No tuning on final MC test or observed asymmetry.
- Run a single campaign controller. Cylinder response remains one uninterrupted stream per channel/profile; never silently retry a partial stream or concatenate independently reset response streams as a continuous one.
- Live free-space/load checks replace the retired arbitrary budget cap. Stop before exhausting storage/memory; do not delete existing campaigns or stop unrelated jobs.

## Scope and source-response distinction

Catalog: 1,831 proton runs, 13 periods (1,426 UV; 405 VIS). Deuterium's 880 runs are explicitly excluded by owner.

| Profile | Periods (catalog run counts) | Beam domain |
| --- | --- | --- |
| UV | 1998_uv (179), 1999_uv (339), 2000_fuv (147), 2000_uv1 (204), 2000_uv2 (102), 2001_uv (137), 2002_uv1 (128), 2002_uv2 (190) | 1.10–1.50 GeV |
| VIS | 1999_vis (110), 2000_vis (129), 2002_vis1 (94), 2002_vis2 (25), 2003_vis (47) | 0.9313–1.10 GeV |

Two models suffice; detector need not be regenerated for every real run. This is explicitly a transfer study using the accepted common detector response. Its actual source remains historical run 1321/1998_uv; application to all periods is not evidence of separately calibrated responses. Simulated target/beam conditions remain real, declared profile conditions: UV 1998_uv/run1321; VIS 1999_vis/run1964, subject to published-condition verification. Measured-data cuts remain specific to each actual period. Downstream inference and comparison already allow profile-compatible transfer and per-period results.

Current h70 bridge couples simulation acquisition identity to every response producer's historical run. VIS needs an explicit, hash-bound response-source identity distinct from acquisition/target identity. Preserve existing default matching behavior and all immutable-input checks. Do not falsify a historical run's period, bypass energy coverage, or modify the response constants.

UV includes nine registered channels. VIS includes six physically open channels: eta_pi0, pi0pi0, 3pi0, eta_via_3pi0, 4pi0, eta_pi0_via_3pi0. eta_2pi0, omega_pi0 and etaprime are closed in VIS, not missing MC.

## Review focus

1. A response-source override accidentally bypasses acquisition/transport identity checks: test mismatched real acquisition and transported period still fail.
2. Central/forward/tagger/trigger disagree on source identity: require all producers agree with explicit declared response source and retain hashes.
3. Bigger generated counts conceal unsupported beam-density bins: report training-only support per channel/bin; preserve 200-count floor and signal coverage rejection.
4. Rerunning splits or adaptive quotas contaminates final test: independent fixed final truth streams, one frozen assignment, no final-test-driven replenishment.
5. All-run analysis silently drops periods or changes data/flux between models: exact per-period membership report, exclusions, missing inputs and paired input identity checks.

## Task 1 — Explicit source response for VIS observations

**Ownership:** implementer owns `03_mc_simulation/geant4/h70.py`, its tests in `tests/test_geant4_h70.py`, and necessary provenance consumers in `03_mc_simulation/geant4/beam_ledger.py`, `04_bdt_training/dataset/observed_samples.py`, `04_bdt_training/build_background_features.py`, `00_common/stage1/artifacts.py` with associated tests. The orchestrator approved these narrow consumer/schema extensions after tracing the provenance boundary; preserve backward compatibility.

**Interface:** extend `export_h70(..., response_source_run=None)`; absent value preserves existing behavior. Explicit source is catalog-validated, matches central response period/run and forward/tagger/trigger producer run identities, and is recorded separately from simulation acquisition in output provenance. Immutable transport remains bound to acquisition period. No modification to legacy response configuration.

- [x] Add tests proving old default mismatch rejection, valid explicit VIS acquisition/common UV response, mismatched response producers, invalid source run, and unchanged transport/acquisition checks.
- [x] Implement smallest explicit provenance separation at h70 boundary; trace propagation through native observed loader/bundle and preserve actual response identity there.
- [x] Run affected tests and integration boundary; retain evidence under campaign reports. Independent reviewer checks spec and code; fix important findings before scientific use. Evidence: affected88 passed/1 skipped; final h70 guards36 passed/1 skipped; `task1-review.md` approves spec and quality.

## Task 1a — Native digitizer source/acquisition declaration

The first real VIS stream exposed an upstream guard missed by the initial boundary audit: `src/digitize.cc` permits only transport period1998_uv/unspecified. The valid1999_vis transport completed1,000 events with zero aborts, then digitization rejected before response calculation. Task1's later h70 override cannot change this guard. Evidence: `reports/vis-pilot-stop.md` under the campaign.

**Ownership:** `03_mc_simulation/geant4/digitize.py`, `src/digitize.cc`, `tests/test_digitize.py`; no detector constants or response algorithms change. The campaign worker separately owns the caller change.

**Interface:** optional keyword-only `transfer_acquisition_period` and `transfer_acquisition_run` in `digitize(...)`, absent by default. Both must be supplied together for explicit transfer; validate exact proton catalog mapping, actual transported period and immutable identities. Native config/launcher/response provenance retain acquisition declaration separately from actual response source1998_uv/run1321 or1324. Preserve existing default rejection and source mismatch/error behavior.

- [x] Trace remaining native producer period guards before editing; distinguish response-source checks from acquisition checks. Trigger's period09 guard is a response-source check; no other identical transport-period restriction found.
- [x] Test real native fixture: VIS default rejection, explicit matching transfer success, mismatched/invalid/D declarations rejected, old response values unchanged. Native compile/test required; mocked argument tests alone are insufficient.48 compiled-native tests passed.
- [x] Implement minimal declaration and provenance propagation; review incremental diff and targeted tests independently. `task1a-review.md` approves native boundary and attempt2 caller;18 controller tests passed.
- [x] Prepare fresh `attempt2/` with new immutable source/config/runtime and stream IDs/seeds. Preserve original failed attempt, snapshot and partial products. Review caller/config delta, remote preflight and launch again only after both reviews pass. All six native streams completed and were independently re-audited.

## Task 2 — Inventory and finite sizing preflight

**Ownership:** campaign-local scripts/config/reports under campaign root; no maintained scientific source changes. Existing entry points: generator macros, `mc_simulation.geant4.export_truth`, `run`, detector response APIs, `export_h70`, `scripts/run_preanalysis.py`, `event_selector.select_events`, Stage-1 builder/trainer and Stage-08 comparator.

**Consumes:** reviewed Task 1 source snapshot; existing benchmark at `results_test/geant4-trima-benchmark-20261112/reports/benchmark.py` and bounded channel wrappers in `results_test/geant4-stage1-20261112/samples/`. Reuse stage calls, not hardcoded signal-only audits or diagnostic caps.

**Produces:** `reports/trima-preflight.*`, `reports/input-inventory.json`, `sizing-plan.json`, `sizing-result.json`, and a reviewable campaign controller/config. Source snapshots and all inputs receive hashes. Controller supports preflight/dry-run before launch, immutable plan identity, no output overwrites, process-group cleanup limited to its own jobs, complete ledgers and explicit failed/incomplete status.

- [x] Inventory all P h80/h85, cuts, calibration/flux QA and correct historical UV/VIS bundles on trima; freeze run-quality policy and report eligible/missing runs. No inferred flux or calibration adoption. See `input-inventory.md`.
- [x] Measure current free disk, memory, CPU/load and existing jobs; verify installed runtime and source snapshot. Historical measurements do not substitute for live checks. Repeated at each launch, recorded in remote-preflight logs.
- [x] Build profile-specific target spectra from valid, quality-selected pre-BDT data, with membership/hashes. Keep data-ready and flux-ready run sets separate: a run with valid h85 but unavailable calibrated exposure can contribute to detector selection/beam-spectrum diagnostics, while its asymmetry remains unavailable. Keep beam training spectrum separate from Stage-08 calibrated exposure. Native40/17-bin targets verified with no zero-density bin.
- [x] Reuse UV pilot sizing evidence. Start missing VIS sizing with 1,000 independent origins per open channel (6,000 total), fixed seeds and one stream per channel. Treat all sizing origins as development, never final test. Increase fixed development streams only when required to estimate support; preserve each stream's state boundary. Completed VIS6k; separate150k development step launched below.
- [ ] Save generated/train-survivor/bin counts, intervals, runtime/event, retained bytes/event and RSS. Zero survivors means unresolved support, not zero required production.
- [x] Verify controller failure/no-overwrite/plan-change/resource behavior with small tests; independently review before launching sizing simulation. Recheck VIS full-chain identities and unchanged response constants. Targeted tests/reviews and all-six native audits retained; no final-production feasibility claim.

### Frozen second development measurement

Following reviewed native transfer and the completed first VIS cohorts, freeze a separate `attempt3/` with **15 independent streams of10,000 origins: all nine UV channels and all six physically open VIS channels (150,000 total)**. All remain development-only; final training/validation/test origins will be fresh. Old UV thin-bin counts and sparse VIS counts make confidence-bound final quotas unstable; this second count also measures memory growth rather than assuming it from available host RAM.

The campaign worker owns an isolated copy of controller/config generation and tests. Admit exactly the15 declared pairs and10,000 each, with unique new seeds/IDs, one serial controller/lock, one continuous response stream per pair, separate UV/VIS target pins and native generator thresholds. Preserve omega's native1.3663451281808472 threshold separately from registry1.3663649082019929. UV acquisition1321/1998_uv uses default digitization; VIS1964/1999_vis explicitly declares transfer from response1321. Preserve24GiB own-process-group RSS stop and live memory/disk safeguards. No active attempt2 files change.

Initial projection is approximately8h and15GB retained, based on small full-chain measurements and historical channel evidence; fixed build overhead and RSS slope are not yet separated. These are planning estimates, not certified runtime/memory. Review exact attempt3 diff/config and complete attempt2 native audits before launch. Do not automatically expand to100k or final production based on final-test outcomes.

## Task 3 — Freeze and execute high-statistics quotas

**Produces:** `production-plan.json`, immutable source snapshot, per-profile/channel outputs and audit manifests, support report. Exact quotas are derived from measured sizing; no unsupported all-period quota is fabricated before VIS measurement.

- [ ] Use training/development-only acceptance per reconstructed energy bin; density grid is 40 UV bins and 17 VIS bins. Existing 200 minimum is per channel's training survivors, not the total mixture.
- [ ] For required supported cells, estimate conservative acceptance lower bounds and choose counts with an explicit safety probability over declared cells. Where a positive lower bound cannot be estimated, collect more development evidence or label unsupported; no infinite quota or extrapolation across physical thresholds.
- [ ] Require complete positive-target signal support. Report background support/tails and effective weighted statistics; never present zeroed background weights as evidence of physical absence. A partially supported weighted mixture cannot be promoted as full-mixture validation.
- [ ] Freeze finite final counts, independent seeds, stream/domain conditions, fresh truth hashes and 60/20/20 split policy before final production. Validation/test counts and final streams are not expanded based on their outcomes.
- [ ] Compute runtime/storage estimates per channel with measured versus extrapolated labels and headroom. User lifted old 100 GB /72 h limits; actual available resources and error guards still apply.
- [ ] Launch reviewed controller on trima; report PID, paths, totals and estimated duration. Audit event conservation, aborts, identities and complete products before training. An incomplete stream is failed, never silently accepted.

## Task 4 — Frozen training and all-run comparison

**Consumes:** independent final single-profile manifests, eligible UV/VIS beam targets and historical bundles. Existing owners: `04_bdt_training/build_background_features.py`, `train_bdt_stage1.py`, `08_observable_extraction/compare_bdt_models.py`.

- [ ] Build UV/VIS independently using current manifest schema, full-origin split and 26-feature extraction. No new multi-cohort or append-only machinery needed for fixed independent streams.
- [ ] Fit weighted and unweighted-beam candidates using fixed historical hyperparameters and seed42; train-only mixture/normalization. Select thresholds from validation; freeze before final test. Matched-efficiency operating points also come only from validation.
- [ ] Evaluate held-out MC once; report signal acceptance/background leakage by channel, energy and available topology, with uncertainty/support flags. Acceptance is conditional MC performance, not measured-data efficiency.
- [ ] Reconstruct both models on identical eligible proton h85 inputs with period cuts unchanged. Compare ratio/likelihood per period and profile, plus permitted combinations, using identical calibrated flux, exposure and bins. Use paired run bootstrap; preregister replica count/resource estimate before execution and do not claim invertible full covariance without rank/support evidence.
- [ ] Record precision, shifts, estimable bins and missing periods; retention is not true signal efficiency. Preserve historical default unless owner later approves replacement based on evidence.
- [ ] Independent final audit, concise plots/report, update `wiki/status.md`, then cleanup disposable work while preserving scientific products and current job state.

## Evidence and initial rulings

- Prior handoff: `results_test/geant4-stage1-20261112/reports/handoff.md`.
- Signal pilot training has 11–55 observations per UV density bin; none of the nine channels reaches 200 in any bin. Aggregate ~400k signal estimate therefore understates thin-bin requirements.
- Measured trima signal 5k: 417.04 s successful stages, 470,548,480 retained bytes. 500k extrapolation: ~11.6 h and47.1 GB; large-scale RAM/runtime remain unmeasured.
- 13 November live trima check: 18 TiB-class available on /data,120 GiB available RAM,48 CPUs,low load (point-in-time; see preflight report for exact units/time). No production promise follows until complete source/input/controller preflight.
- Input audit finds 1,829/1,831 P catalog runs in selected h85. All137 runs of2001_uv lack accepted POL1/POL2 in the existing calibrated flux (QA `insufficient_coverage`, missing strips116–128); include valid detector data in scoring, report unavailable asymmetries explicitly. No flux-recovery or changed QA policy is authorized by this Stage-1 task.
- Ruling: use two common-response profile trainings and per-period data comparison, not13 newly calibrated responses; preserves accepted detector scope and avoids unnecessary multi-cohort architecture.
- Ruling: existing workspace contains accepted uncommitted work required by this chain. Preserve it; snapshot worker-owned starting files and use targeted diffs. Do not create a clean-HEAD checkout that omits those changes, or commit them as a side effect.


## VIS pi0pi0 recovery update — 16 November 2026

The reviewed downstream recovery completed from the original 10,000-origin VIS pi0pi0 source and transport; no generator, truth export, transport, digitization, cylinder, central or NEW_PLAN stage was rerun. Controller evidence records zero transport aborts, 4,134 h70 rows and 942 h85 rows. Event 6297 remains represented as unavailable; observed-loader smoke passed with response identity 1998_uv/run1321 and acquisition 1999_vis/run1964. The original failed derivative and its upstream products remain unchanged. The native availability fix and recovery harness passed scoped independent reviews; see [archived recovery task plan](../../results_test/geant4-stage1-recovery-20261116/reports/recovery-task-plan.md), [recovery design report](../../results_test/geant4-stage1-recovery-20261116/reports/recovery-plan.md), [fix review](../../results_test/geant4-stage1-recovery-20261116/reports/fix-review.md), [harness review](../../results_test/geant4-stage1-recovery-20261116/reports/harness-review-fix1.md), [execution result](../../results_test/geant4-stage1-recovery-20261116/reports/result.json), [recorded audit](../../results_test/geant4-stage1-recovery-20261116/reports/audit.json) and [loader smoke](../../results_test/geant4-stage1-recovery-20261116/reports/loader-smoke.json).

Fourteen original audited cohorts sum to 4,983 h85 rows; with the recovered pi0pi0 cohort counted once, the campaign has 15 logical cohorts, 150,000 generated origins and 5,925 h85 rows. This is not an extra cohort beyond the failed original stream. Independent final recovery review passed: all 457 original and 405 recovery pins were rehashed without mismatch, and real ROOT identities/counts plus event 6297 unavailable were independently verified. Recovery wall time was 202.93 s; see [final recovery review](../../results_test/geant4-stage1-recovery-20261116/reports/final-recovery-review.md). Final high-statistics quota sizing, training and asymmetry comparison remain open. The 2001_uv polarized-flux insufficiency is unchanged: its 137 data runs remain in scoring and Sigma exposure remains unavailable under existing QA; no recovery was adopted. No physical improvement or historical-model replacement is claimed.
