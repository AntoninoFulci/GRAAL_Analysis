# Calibrated flux recovery on a common energy grid

The November 2026 implementation adds an explicit offline study. It does not
qualify an estimated-flux recovery policy, activate estimates in the workflow, overwrite
`flux_calibrated.root`, or supersede the historical `selected_policy=null` result.
The [design](../docs/plans/2026-11-10-flux-recovery-design.md) defines the scientific
work still required. Software tests establish contracts, not physical validity.

## Measured polarized baseline

**2 December 2026 C8/C9/C10 completion.** The measured-domain path is now explicitly optional in the maintained Stage-06 producer and Stage-08 loader. It authenticates source evidence, cells, QA, h80/ROOT identities and successful own fits before pairing; the canonical full-span gate and no-option baseline remain unchanged. The final sidecar gives exactly 108 keys (54 per target, strips 40–93), Stage-2 UV +27 rows (10,160→10,187), VIS 1,863 unchanged, with exact rollback. Run 1505 retains its normalization exposures despite zero final rows. The current API covers missing POL1 with canonical POL2; the 2001 two-axis pilot is separate. Implementation and corrected product (local evidence: `results_test/flux-completion-20261202/integration/review-round1/report.md`), main report (local evidence: `results_test/flux-completion-20261202/report.md`).

Stage-2 conditional operators were rebuilt from authenticated C5 samples, not transferred by index from Stage 1. All 240 UV slots remain explicit: 160 qualified per target, 80 missing. Forty variations preserve membership; 3,360 minimum checks and 18 predeclared Decimal comparisons pass. Maximum separate conditional Sigma SD is 4.30249e-7 for 1442 and 2.20083e-8 for 1505. These are not summed as independent or called physical total uncertainty. Stage-2 report (local evidence: `results_test/flux-completion-20261202/stage2/report.md`).

The fixed 2001 runs 3174/3177/3220/3270 now have complete inclusive cells and eight own diagnostic fits from one bounded 220,557,917-entry pass. All 512 pair slots are retained: 220 diagnostic admissions, 292 rejections; ranges are 39–93 for the first three runs and 38–92 for 3270, derived from their own axes. All eight still fail the unchanged canonical full-span gate. The source remains legacy with current-cut provenance unverified; no 2001 Stage-2 replay, Sigma extraction, event gain or production adoption is claimed. Pilot result (local evidence: `results_test/flux-completion-20261202/period2001/report.md`).

Independent scientific review passes C8/C10; software review's provenance finding is closed after shared evidence validation, with 171 final affected tests passing. Physical scale/correlation inputs remain unavailable as already confirmed by the owner; no generic search for further controls is reopened. T6/T7 remain open, and removing the optional input restores baseline. Scientific review (local evidence: `results_test/flux-completion-20261202/review/science/report.md`), software rereview (local evidence: `results_test/flux-completion-20261202/review/code/rereview-round1.md`), [active plan](../docs/plans/2026-12-01-flux-recovery-validation.md).

**2 December 2026 numerical continuation.** C7 resolves all 27 likelihood derivative failures left by C4 for run 1442. The same score is solved diagnostically with global curvature/domain checks and nine predeclared Decimal comparisons; all 1,701 roots pass, with the original derivative thresholds unchanged. The single-target response now covers 81 likelihood and 81 unchanged ratio points; all 240 slots and 78 nominally non-estimable points remain explicit. Its maximum conditional Sigma SD is 4.30249e-7 on the enlarged supported subspace. Historical estimates, statistical intervals and production code remain unchanged; this is neither total physical uncertainty nor an operator transferred to Stage 2. Independent product/method/pilot-preparation review passes 64,102 checks. C7 report (local evidence: `results_test/flux-likelihood-resolution-20261202/report.md`).

The 2001 pilot contract (local evidence: `results_test/flux-likelihood-resolution-20261202/period2001/pilot-contract.md`) fixes runs 3174/3177/3220/3270 from their saved POL-hole patterns. It budgets a possible single global 220,557,917-entry scan, since no complete run index is authenticated; partial cells cannot be used after a stop. At that C7 handoff no scanner, remote event scan or 2001 fit had been run; C8 above supersedes this input-readiness state for the four fixed pilot runs. Legacy provenance and a changed local preanalysis source remain explicit compatibility limits. Handoff (local evidence: `results_test/flux-likelihood-resolution-20261202/handoff.md`).

**2 December 2026 follow-up.** The domain-calibration gain is reproduced with the adopted Stage-2 pairing on complete local 1998 UV / 1999 VIS inputs: UV 10,160→10,187 (+27), VIS 1,863 unchanged, recovered local total 12,050. This is not a replay of every historical period. Exact Stage-1/C2 parity and upstream cutflow compatibility isolate the pairing change from recovery. Stage 2 has 160/240 estimable UV slots instead of 162/240; the lost ratio/likelihood cell has fewer than 20 events. No common-point fallback changes. Central contrasts only; no new Stage-2 paired bootstrap.

The two new POL1 fits now have separate conditional regression covariance factors. Forty variations on the frozen Stage-1 nominal preserve all membership; C4 validated 81 ratio/54 likelihood responses for 1442, and 81/81 for 1505. Its original 27 likelihood failures remain preserved; C7 subsequently validates their derivatives as described above. Cross-fit blocks and physical calibration/polarization uncertainty remain unknown; no total covariance or transfer of these operators to Stage 2 is claimed.

A reviewed Stage-06/08 proposal (local evidence: `results_test/flux-domain-followup-20261202/policy/domain-calibration-proposal.md`) defines observed-bin support, paired admission, provenance and acceptance checks while preserving the canonical full-span producer. At C6 this was a specification only; C9 above provides explicit optional implementation, with production default unchanged. At C6 the 2001 h80 header/stat was accessible but both own POL axes and GeV support were still missing; C8 now supplies diagnostic evidence for its four fixed runs. Its 17,173 historical nominal rows are not an admissible recovery estimate. Follow-up evidence (local evidence: `results_test/flux-domain-followup-20261202/report.md`) and next work (local evidence: `results_test/flux-domain-followup-20261202/handoff.md`) distinguish completed diagnostics from open scientific decisions.

**2 December 2026 domain-calibration diagnostic.** The missing POL1 states of
runs 1442/1505 were fitted from their own h80 cells using the maintained pol4
helper, with no change to the canonical full-span gate. Their raw flux contents
are measured, not ML predictions. Each provides 54 supported UV exposures with
positive flux and valid polarization. Adding them to the frozen Stage-1 / χ²
nominal gives 27 additional UV rows (10,172→10,199); VIS remains 1,869 and the
total becomes 12,068. Run 1505 has no selected rows but contributes exposure;
its isolated ratio shift is at most 8.45e-5, with zero likelihood shift.

Eight complete runs, selected before fitting, were tested with the same missing
strip patterns. All 26 fits succeeded; the largest in-domain edge shift is
57.54 keV, with unchanged analysis membership and raw integrals. Central
full/masked Sigma differences are below 4.67e-7. The real A/B comparison has
20 paired event replicas; maximum central displacement is 0.171 baseline
statistical errors, with essentially unchanged precision. There are 162/240
estimable UV points in both scenarios; missing points and failed replica fits
remain explicit. This is diagnostic stability, not calibrated bias or total
uncertainty. Calibration/polarization systematics, transfer to the intended
Stage-2 nominal and an adoption policy remain open. No production product,
canonical QA or final protocol was changed. Report (local evidence: `results_test/flux-domain-calibration-20261202/report.md`)
and diagnostic contract (local evidence: `results_test/flux-domain-calibration-20261202/control/contract.md`).

**1 December 2026 diagnostic update.** The authenticated local 1998 UV / 1999 VIS
cohort was replayed on the frozen 25 November Stage-1 / χ² nominal products,
not the newly adopted Stage-2 default. Requiring measured POL pairs independently
of BREM gives 11,775→12,041 selected ROOT rows: +247 UV and +19 VIS. Independent
recount and direct extraction reproduce the native points and statistical errors
exactly. These +266 events do not revise the historical +289 result below.

A new stage-06 product authenticates 854 independent axes against exactly the two
local h80 inputs and the canonical manifest; it remains separate from the historical
measured flux. The 20-replica model pilot improves median polarized spectral shape
but qualifies no recovered exposure. Under the unchanged full-axis donor-support
contract, none of 53 development runs has both POL states supported. A metadata-only
counterfactual covers all strip bins needed by the analysis in all 53 runs; endpoint
shortfalls outside that domain are at most 0.509 MeV. Restricting the recovery domain
would require an explicit scientific contract, not an automatic tolerance change.

All ten actual local calibrated absences also lack an accepted axis, while raw
histograms exist. The two missing POL1 states (runs 1442/1505) reach strip 127.
This motivated the domain-calibration pilot above; ML is needed only for a
remaining genuine estimation problem. The original full-axis absences and
their QA remain unchanged. Actual-absence audit (local evidence: `results_test/flux-recovery-20261201/protocol/real-absence-readiness.json`).

Open work: choose and validate that domain contract and common grid; authenticate
acquisition blocks and flux/count normalization; complete realistic masks, joint
coverage and systematic covariance; establish a genuinely separate final cohort
and compatible target reconstruction. All normalization domains remain unqualified;
no `freeze`, `verify` or `apply` was run. The 137 `2001_uv` runs still lack calibration
coverage on strips 116–128 despite raw availability. Campaign evidence and limits (local evidence: `results_test/flux-recovery-20261201/report.md`)
and protocol readiness (local evidence: `results_test/flux-recovery-20261201/protocol/readiness.md`)
record the current result. The [operating plan](../docs/plans/2026-12-01-flux-recovery-validation.md)
remains open for these scientific prerequisites.

On 11 November 2026 the owner accepted the measured-only first step and adopted
it as the default **for beam asymmetries only**. Stage 08 admits valid measured
POL1/POL2 exposures independently of BREM availability. The local pilot recovered
289 selected events (+2.21%); evidence: `results_test/flux-baseline-20261111/report.md`.
This does not qualify estimated POL flux or cross sections. Cross-section
eligibility and absolute normalization remain an explicit future scientific review.
`FluxExposure.flux_brem=None` means unavailable; measured zero remains zero.
`brem_status` distinguishes measured valid, estimated, missing, duplicate and
defective controls. Selectors and diagnostics use measured-valid BREM only and
report their run/stratum/event denominator. Complete measured triplets retain
the established energy, polarization and estimator conventions. Legacy CSV rows
whose aggregate status is invalid remain excluded because they lack per-state
evidence sufficient to reclassify their polarized exposures.

Standalone, pipeline, period, comparison and bootstrap consumers share this
policy. New ROOT provenance, period indices and exposure summaries identify it
as `paired_pol_independent_brem`; UV/VIS composition requires matching declared
policies (legacy pairs remain readable). Shared raw-flux calibration and its
cross-section-binned diagnostic products retain their existing requirements.

The campaign inventory counts missing and defective BREM separately, records
unique selected event rows before/after the measured-only change, and never
counts BREM reconstruction as additional Sigma events. Without declared
reconstructed inputs, selected event counts are unavailable, not zero.

The older `recovery_budget` diagnostic now separates full-state support from
additional Sigma candidates. `potential_sigma_*` counts only runs with missing
POL states whose POL gaps all have candidate support; unsupported BREM cannot
block that count. BREM-only gaps are reported as `pol_pair_present_*`, never as
additional ML Sigma recovery. These are counts before strip acceptance, not
certified measured yields or accepted recovery. Historical budget files are
preserved unchanged.

## Explicit campaign commands

Use the installed package from the checkout under test. Set
`PYTHONDONTWRITEBYTECODE=1`, absolute `TMPDIR` and `MPLCONFIGDIR` inside the
campaign. All output destinations must be new paths under
`results_test/<campaign>/`; publication refuses overwrites and input overlap.

```sh
python -m flux_studies.energy_campaign inventory --config campaign.json --output results_test/flux-study/inventory
python -m flux_studies.energy_campaign baseline --config campaign.json --output results_test/flux-study/measured-baseline
python -m flux_studies.energy_campaign develop --config campaign.json --output results_test/flux-study/development-01
python -m flux_studies.energy_campaign freeze --config approved-protocol.json --output results_test/flux-study/protocol.json
python -m flux_studies.energy_campaign verify --protocol results_test/flux-study/protocol.json --output results_test/flux-study/verification
python -m flux_studies.energy_campaign apply --protocol results_test/flux-study/protocol.json --verification results_test/flux-study/verification/report.json --output results_test/flux-study/application
```

`baseline` publishes the before/after measured-only Sigma extraction and cutflow;
it does not train a model. These commands are intentionally separate. Development evaluates one declared
mask/rule configuration per output; compare bounded candidate configurations on
development data and record the selection rationale. `development_config.json`
preserves fitted parameters and input hashes for the subsequent protocol.
Changing input identities cannot silently rebind those parameters during freeze.
`verify` consumes an exclusive final-attempt receipt before calculation. Failure
remains a consumed attempt. A completed report is bound to its exact path and
hash by a separate exclusive completion receipt; `apply` rechecks it and the
numerical qualification. A failed final sample can only become development data
for a newly declared protocol and genuinely separate verification cohort.

## Campaign JSON contract

Inventory needs the following fields; paths identify actual local inputs, not
assumed full-campaign availability:

| Field | Content |
| --- | --- |
| `inputs.manifest`, `inputs.run_quality` | Maintained run manifest and shared quality policy |
| `inputs.calibrated_flux` | Measured calibrated ROOT |
| `inputs.h80` | Distinct inclusive h80 ROOT paths |
| `inputs.reco` | Explicit profile-to-reconstruction paths, such as `uv` and `vis`; empty only for inventory without event counts |
| `inputs.counts_cache` | Optional authenticated inclusive count cache for exactly those h80 files |
| `inputs.axes_product`, `inputs.axes_provenance` | Optional pair: stage-06 calibrated ROOT containing `calibration/runN_STATE_fit` and matching QA; necessary for recovered strip exposures |
| `cohort_runs` | Distinct proton manifest run IDs actually in scope |
| `energy_edges` | Finite strictly increasing common-grid edges in GeV; arbitrary bin count |

Development/freeze additionally declare these fields:

| Field | Content |
| --- | --- |
| `assignments` | One `{run, period, block, role}` per cohort run; roles `train`, `calibration`, `development`, `final`; whole acquisition blocks cannot cross roles |
| `masks` | Explicit `[run, state]` pairs reproducing actual missing-state/gap patterns; evaluation masks cannot be training runs |
| `seed`, `replicas`, `coverage_resamples`, `min_groups` | Explicit numerical simulation/support controls; no inherited farm/core allocation |
| `parameters` | Optional during development; frozen list of `{group, parameters}` from model fits, required for final verification/application |
| `normalization_domains` | `{period, state, qualified, evidence}` declarations from independent stability checks; no inferred prescale/dead-time/trigger qualification |
| `rule` | `max_gap`, `min_count`, `min_replicas`, `min_groups`, `max_relative_integral_std`, `min_valid_replica_fraction` |
| `selection` | Bounded `candidate_rules` containing the selected `rule`, explicit `objective` and `stopping_rule`, and authenticated `development_reports` entries `{path, sha256}` |
| `limits` | `max_abs_shift_stat`, `max_representation_shift_stat`, `max_model_shift_stat`, `max_shift_std_stat`, `max_combined_precision_ratio`, `max_missing_fraction`, `min_complete_replicas`, `min_coverage_groups`, `min_coverage68`, `min_coverage95`, `max_coverage_interval_width` |
| `point_universe` | Frozen `[period, estimator, pair, energy_bin, mass_bin]` keys; missing/failed points remain explicit |
| `history` | `previously_used_runs` and `final_interpretation`; previously inspected runs cannot be relabeled final |
| `systematics` | Explicit `scope`, `status`, `evidence`; absent/unqualified measured-reference and common-systematic evidence prevents qualification |
| `input_sha256` | Complete absolute-path-to-hash snapshot, produced by inventory/development and authenticated at freeze/load |

No example numerical acceptance thresholds are supplied: these are scientific
development products, not software defaults. Historical 0.05/0.10/0.30 thresholds
and Kernel Ridge policies are not reused. Model fitting uses one worker; a short
benchmark and explicitly declared resources precede a real campaign.

## Representation and leakage boundaries

The new `state_wise=True` loader inventories every proton manifest run and each
state, including absent inclusive counts and excluded runs. Valid measured states
can supply their own models even when another state is missing. Known all-zero
histograms stay measured; a zero-integral prediction is unavailable.

Bin values are integrated fluxes. Transfers integrate piecewise-constant source
densities, account for tails and ROOT flow, and retain coverage fractions.
Padding an enclosing common grid is a representation of finite histogram
support, not evidence of measured energy coverage beyond it. Predictions carry
the intersection of their donors' measured supports; acceptance requires the
independent target axis to lie inside that support and the common grid.

Independent axes come from authenticated inclusive h80 calibration fits and
coverage QA. Loading them reads calibration TF1 objects, not target flux
contents. Mapping yields authentic strip IDs 1–128; stage 08 computes per-state
polarizations and the established mean POL energy. An insufficient independent
axis leaves an energetic candidate, not an admitted Sigma exposure. Existing
measured states are protected; replacing them requires explicit masked-closure
mode and defective measurements cannot be silently substituted.

`energy_validation.py` trains only Extra Trees hybrid, with linear interpolation
as integral provider and diagnostic. Features have `3K+3` entries. Tuning uses
inner training blocks, donors bracket each target in the same period/state,
and all states of a masked run are withheld. Distances use complete manifest
positions including excluded runs; 15 minutes per position remains an assumption.
The historical native study entry points remain separate and inactive by default.

## Uncertainty and comparisons

Calibration-only residuals separate log-integral and normalized shape. Aligned
replicas preserve shared run/block/donor dependencies. Model/donor bootstrap
draws are retained separately; calibrated total residuals are not added to them
again. This dependence model itself requires scientific qualification.
Coverage for qualification uses exactly the accepted run/state cohort; full-mask
coverage stays a separate diagnostic. Coverage reports marginal energy-bin, integral and shape diagnostics, with
dependency-group intervals and independent period/state support; marginal
95% coverage is not a simultaneous 95% spectrum band.

The new closure extracts A (without POL recovery), B (recovery), C (same accepted
sample with known measured flux), and D (known energy-grid flux mapped through
independent axes). BREM-only masks preserve A's POL sample. Rejected POL runs
stay out of C/D. A separate original-axis roundtrip control distinguishes
rebinning from changing the independent axis. Projection failure never falls
back to hidden measured truth.

Poisson event replicas are synchronized across scenarios and combined with
aligned flux replicas; shared A/B events remain correlated. Reports retain
failed replicas and fixed comparison points, paired shifts/covariance, ratio
fallback changes, and joint B/A precision. No incomplete uncertainty sum is
called a total error. Real missing-flux comparisons have no measured oracle and
measure stability/benefit only. Experimental candidates and exposures remain
separate products and require this explicit path to be consumed.

## Evidence and remaining scientific work

Implementation verification logs are retained in
`results_test/flux-recovery-20261110/` as dated software evidence. Disposable
test outputs are removed after verification. No scientific extraction, farm
campaign, production replacement, BDT retraining or theory stage was launched
for this implementation.

Verification on 11 November: 925 combined stage 06/07/08 tests passed; after the
final study refinements, all 284 stage 07 tests passed again. Five workflow
boundary checks and one installed-extraction integration check also passed.
The counts overlap and must not be summed. The combined run retained one
pre-existing empty-legend plotting warning. Exact commands and retained-log
purposes are recorded in `results_test/flux-recovery-20261110/verification.md`.

The December diagnostic update above establishes the local cohort, measured-only
recovery and authenticated axes. Remaining scientific work concerns the support
domain, grid, normalization, masks, covariance and separate final verification;
only a qualified protocol permits application to genuine absences. Previously
inspected campaign data provide development evidence, not a claim of never-observed
external validation.
