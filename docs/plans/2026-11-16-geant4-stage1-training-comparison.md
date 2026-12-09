# Stage1 Geant4 training and paired asymmetry comparison

> Execution: main orchestrates; Terra/Sol workers implement and execute, with independent review. No Astra subagents. Preserve existing dirty sources; no commits or publication.

**Goal:** train the Geant4 Stage1 BDT and extract asymmetries on all available proton UV/VIS runs, comparing against the preserved historical BDT trained without Geant4 detector transport.

**Specification:** user's 16 November instruction to proceed with training and old/new asymmetry extraction; previously accepted all-run scope and scientific constraints in `2026-11-13-geant4-stage1-allruns.md`. Recovery of the last development sample is complete and independently audited.

**Architecture:** reuse maintained observed-data builder, Stage1 trainer, reconstruction and Stage08 comparator. Separate UV/VIS models; identical real inputs, cuts, exposure, binning and inference conventions between old/new arms. Training/threshold choices precede observed asymmetry comparison.

## Constraints and decisions

- All proton runs, UV and VIS; exclude deuterium. Missing inputs and unusable exposure remain explicit. Existing 2001_uv polarized-flux QA remains unchanged; no inferred flux or flux recovery.
- Preserve historical bundles, scientific products, manifests and frozen source identities. No automatic promotion of the new model, Stage2 or theory fitting.
- Preserve 26-feature order, schema2 `pairing_missing_mass`, detector cuts, MC PID policies, mixture/branching conventions, finite-bin divisors and ratio/likelihood definitions.
- The completed 15 streams/150,000 origins/5,925 h85 are DEVELOPMENT evidence. They are not a fresh independent final test. Do not silently relabel development origins or weaken the existing 200-training-survivor density-bin support requirement.
- Before final training, resolve required independent sample quotas/support using development evidence, fixed future seeds and 60/20/20 whole-origin splits. Do not adapt final production to validation/test outcomes.
- Historical source campaign uses legacy MC PID. Current checkout includes later PID qualification work. Establish explicit compatible source/product identities before execution; never mix policy changes silently.
- A comparison against the deployed historical bundle measures the total model change. Do not attribute all differences causally to Geant4 if sample size, weighting or training configuration also differ.
- Root for new diagnostics: `results_test/geant4-stage1-comparison-20261116/`, matching remote root on trima. Absolute TMPDIR/MPLCONFIGDIR, bytecode disabled, pytest cache/basetemp confined there. Reuse reviewed existing scripts before introducing new ones.
- Long production previously authorized by user remains subject to concrete quota/source review and live resource checks. No arbitrary retired 100GB/72h budget. Stop before actual resource exhaustion; preserve partial failures without silent retry.

## Review focus

1. Development data relabeled as final holdout or split after reconstruction: verify source identity and whole-origin split assignment.
2. Sparse beam-density bins silently bypassed: report per-channel support, physical thresholds and uncertainty; retain original rejection rules.
3. Current PID or feature code incompatible with frozen MC/data: pin source/config and trace metadata checks before scientific use.
4. Old/new arms use different data, exposure or bins: require exact paired input hashes and explicit missing/excluded run accounting.
5. Model/signal threshold chosen using asymmetry results: freeze training protocol and validation-only thresholds before scoring data; report diagnostic candidates without post-hoc winner selection.

## Tasks and ownership

- [x] **Readiness and sizing — Terra execution worker:** own campaign-local support diagnostics and `reports/sizing-readiness.md`. Measure support of all15 audited cohorts (using explicit recovered VIS paths), confidence-bound quotas, runtime/storage and live resources. Identify whether scientifically valid final training can run now or needs new simulation.
- [x] **Training boundary — Terra explorer:** own `reports/training-readiness.md`. Trace maintained builder/trainer interfaces, historical bundle identities/hyperparameters, split/support guards and source compatibility. Distinguish real blockers from CLI workflows that can be safely preregistered without source edits.
- [x] **Comparison boundary — Sol explorer:** own `reports/asymmetry-readiness.md`. Trace historical UV/VIS bundles, common data/flux inputs, maintained reconstruction/comparator commands, transfer policies, paired bootstrap and period support. No scientific jobs in this read-only phase.
- [ ] **Freeze executable protocol — main:** incorporate the three readiness reports into exact source/config/input/seed/threshold/replica choices. Resolve material scientific ambiguity before dependent execution. Prior user authorization covers routine preparation and implementation; do not ask again for already approved scope.
- [ ] **Produce required independent MC, if necessary — Terra worker:** implement only reviewed campaign-local configuration changes and any demonstrated maintained-boundary defect. Test changed boundaries and review concrete launch artifacts before execution. Preserve all existing streams and resource guards.
- [ ] **Train and freeze — Terra worker:** build UV/VIS datasets from admitted manifests, audit origin splits and train-only weights, fit preregistered candidates with historical hyperparameters/seed42, freeze validation thresholds, evaluate held-out MC without tuning on it. Record conditional MC metrics by channel/energy/support and complete bundle provenance.
- [ ] **Paired observed comparison — Sol worker:** score same eligible real h85 using historical and new frozen bundles. Extract ratio/likelihood with same calibrated exposures/bins. Freeze bootstrap replica policy before execution; report paired differences, precision, estimable/missing bins, covariance rank and limitations. No retuning based on results.
- [ ] **Independent acceptance and handoff:** audit actual bundles/splits/input identities/results, produce concise scientific plots and report, update wiki/status and active plan, clean disposable scratch after process checks. Keep historical default intact. Retire completed plan only after retaining unique evidence.

## Current state

User explicitly selected **new MC before final comparison**, rather than an immediate development-only exploratory fit. No exploratory training or asymmetry extraction will substitute for the final objective.

The measured 150,000 development origins produce28,099 h70,5,925 h85 and5,810 in-domain observations. No channel/bin reaches200 survivors even before training split (maximum139);112 cells have zero observations and40 nonzero cells have an excessive conservative quota under the existing462-cell policy. The UV signal minimum is2 observations; its illustrative414,226,000-origin bound is dominated by development uncertainty and is not an admitted final quota. See `results_test/geant4-stage1-comparison-20261116/reports/sizing-readiness.md` and JSON.

Execute the previously declared next development step: exactly15 fresh streams of100,000 origins (nine UV, six VIS),1,500,000 total, one uninterrupted response stream per pair, fixed new seeds and exclusive roots. All remain development-only. Worker owns isolated controller/config delta and tests; reviewer must approve concrete source/config before launch. Preserve frozen attempt3 scientific source plus only the reviewed forward availability fix,24GiB group RSS guard, live memory/disk reserve and failure/no-overwrite contracts. Do not modify active historical campaigns.

Initial extrapolation is33.2hours and141GB retained; admission uses2x storage headroom plus reserve. RAM extrapolation remains uncertain and the guard remains active. Freeze final production quotas only after this measurement yields useful support bounds; final training/validation/test streams remain fresh. Preparation is authorized; launch remains contingent on implementation review and live preflight, not additional user permission.

## Analysis protocol decisions before data scoring

- Read-only live preflight pins all13 h85 inputs (1,737,971,880bytes), flux/QA, run manifest/quality and six historical bundle components in `reports/current-input-pins.json`. Actual eligible runs remain determined by maintained loaders and exposure QA, not a hardcoded preliminary count.
- Frozen recovery/attempt3 builder, trainer, feature and reconstruction sources are compatible and import successfully; Stage08 comparator dependencies are absent from that snapshot. Before comparison create a separate complete pinned analysis snapshot adding reviewed maintained06/08/config dependencies and runtime aliases, never import a mutable checkout or mutate the recovery snapshot. This does not block next development MC.
- Historical UV/VIS models each have322 trees, but complete original training hyperparameters cannot be recovered from bundle metadata. Use the maintained versioned `best_hyperparams.json` (322 estimators/depth6/learning_rate0.15/subsample0.8/colsample1/min_child_weight1/gamma0), pinned as an external training input; describe this as a declared reproducible configuration, not proven identity with all historical hyperparameters.
- Candidate roles and hyperparameters are fixed before fitting. Existing trainer freezes each model and validation threshold before its held-out scoring, so no new CLI separation is needed if results never select/tune candidates. Primary candidate uses beam reweighting only after support acceptance; unity-beam candidate is a fixed diagnostic ablation.
- Reconstruct historical models within their own declared domains (UV0.93–1.50, VIS0.93–1.10), candidates within their actual frozen domains. Compare only common supported edges UV[1.1,1.2,1.3,1.4,1.5], VIS[0.9313,1.1]. Preserve gate equality checks and model metadata.
- Freeze256 paired run bootstrap replicas, seed20261116, four workers per profile comparison. Report per-period central ratio/likelihood and conditional errors, with pooled profile paired uncertainties. Per-period paired errors are unavailable in the maintained combined output and must not be invented. Keep covariance rank/support explicit. Recorded timing projections range about1–8hours and are not measurements or a user budget; live resource guards remain required.

## Active execution

The reviewed15×100,000development batch launched on trima16November2026 at10:32:33UTC (11:32:33Rome), PID/PGID/SID419984. Remote root `/data/graal/results_test/geant4-stage1-comparison-20261116/sizing100k/`, controller log `controller-run.log`. Exact config-setSHA256 `d415bd636e912ace8bc62ccf98f185fed00010450fb547cb40276a6bd795892c`. See comparison reports `sizing100k-review.md`, `sizing100k-launch-review.md`, `sizing100k-launch.log` and `progress.md`.

Next boundary after completion: audit15streams/1,500,000origin identities, recompute development-only support and final quota/resource feasibility, then freeze fresh final production. Training and asymmetry comparison remain unexecuted; no result or improvement is inferred from launch.

## Completed development and resumed final sizing — 19 November 2026

All15development cohorts completed and were audited:1,500,000origins,281,309h70,59,266h85,zero native aborts. Detector-response scheduling has separate accepted UV/VIS100k benchmarks and a maintained response-only CLI with bounded native parity; this does not validate final training statistics or justify changing physics. Existing snapshots remain immutable.

User approved proceeding to the scientific next step. Main resumes protocol/quota definition using actual100kperchannel development evidence. Sol execution owns `results_test/geant4-stage1-comparison-20261116/final-sizing-20261119/` diagnostics and `report.md`; Terra read-only boundary reviewer owns `protocol-boundary.md` there. Main owns this plan/ledger; independent acceptance follows concrete quota evidence before final MC launch. No development origins are relabelled as finaltest.

First resolve executable support versus illustrative full-grid bounds: maintained200floor is perchannel reconstructed-energy TRAIN bin; sparse background weights are zeroed, while signal positive-target support is a hard guard. Quantify missing/sparse cells and affected target mass explicitly before selecting a final weighted protocol. Do not weaken support rules or discard reconstructed tails based on truth thresholds. Existing builder accepts one six-file lineage perchannel and performs its seed42wholeorigin60/20/20allocation; separate prelabelled train/validation/test streams must not be assumed compatible. Prefer one fresh admitted lineage perchannel with the existing allocation unless a demonstrated requirement warrants a reviewed extension.

Read-only inventories and small diagnostics are authorized now. Final scientific launch requires actual independent review of concrete quotas, source/seed/input identity and live resources as already specified; no repeated user confirmation is needed for those previously authorized steps. Material scientific changes, if necessary, must be presented explicitly rather than silently altering the protocol.

### Updated sizing result and scientific decision — 19 November 2026

Fresh measurement reconciles15distinct100kdevelopment lineages,1,500,000origins,281,309h70,59,266h85,57,926in-domain and34,858in-domain train rows. Only51/462development train cells meet200;66cells have zero observations. Signal fullgrid planning bounds are finite (UV1,955,000 andVIS235,000fresh origins), but each included background must also have positive total train beamweight. Ordinary crosssections set integrated channel shares, not per-row belowthreshold masks; observed reconstructed migrants prohibit interpreting unobserved tails as physically absent.

Conditional beam-entry floor totals25.375millionorigins,~26.2serialdays and~2.48TBretained (~7.35TBincludingworkspace/reserve); it conservatively supports only13/405backgroundcells and perchannel targetmass0.62–7.40%. It is not a scientifically admitted fullmixturequota. Allopen/straddlingcell sensitivity has finite quotas for only12streams; their subtotal731.008millionorigins needs~174.84TBincludingworkspace/reserve versus19.21TBobservedfree. UVetaprime618.299million would exceed available builderRAM from originarray storage alone. These are conditional binomial planning models, not validated large-stream performance forecasts.

Independent review accepts sizing evidence and holds weighted final production. No finalcounts/seeds reserved or MC launched. User asked to choose whether to retain fullmixture and study/validate revised beam weighting, or define an explicitly limited reconstructed-background-support comparison. Existing200rule, masks and scientificproducts remain unchanged pending that material decision. Any revised weighting design requires explicit assumptions and validation; do not silently equate a code-entry minimum to finalscientific acceptance. Evidence: `final-sizing-20261119/{method.md,sizing.raw.json,protocol-boundary.md,review.md}`.

## Paused by owner — 19 November 2026

The user explicitly paused this campaign's further production, Stage1 training and asymmetry comparison after reporting simulation optimizations. Earlier protocol-choice questions are deferred; no answer or new launch is required during this pause. Preserve completed development inputs, transport/response products, audits, source snapshots, bundles and sizing evidence. The completed 1.5-million-origin campaign remains a reference for the previous configuration. Reuse after optimization is conditional on the changed stage and its demonstrated equivalence; no blanket regeneration or compatibility claim is authorized. Read-only assessment of reusable products responds to the user's current question. This pause does not stop or modify unrelated optimization work or server jobs.
