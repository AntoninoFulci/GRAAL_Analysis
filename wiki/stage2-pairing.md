# Stage 2 photon pairing

These studies compare six eta/pi0 assignments scored by a candidate-wise BDT with minimum-mass-chi-square pairing. **Owner-approved default: Stage 2 for UV and VIS, with compatible Geant4 or SpazioFasi Stage-1 gates. χ² is an explicit comparison option.**

## Default adoption: 1 December 2026

Nominal and sideband BDT reconstruction default to `--pairing-method stage2`.
`auto` remains a compatibility alias with the same behavior; neither silently
falls back to χ². UV uses the 600-tree geometry23 ranker within 1.10–1.50 GeV;
VIS uses the 150-tree mass2 classifier within 0.9313–1.10 GeV.
`--pairing-method chi2` selects minimum-mass-chi-square pairing after Stage 1.
`--stage2-model-dir` selects an explicit bundle and conflicts with `chi2`.
Legacy releases remain accepted under their original frozen-gate restrictions.

New immutable releases live under
stage2/default-20261201 (local evidence: `results/_cache/bdt_models/stage2/default-20261201`),
with one `selected-model` per profile. A named Stage-1 bundle under
`bdt_models/{variant}/{profile}` resolves the matching Stage-2 sibling in the
same checkout, including with a wheel installation. For a custom Stage-1
location outside this layout, pass `--stage2-model-dir` to select a release
explicitly. Otherwise direct reconstruction looks for the profile default
relative to the installed code. Workflow reuse resolves the default from
the configured repository root.

The structured workflow exposes `pairing_method`, optional `stage2_model_dir`
and `include_chi2_comparison` under `stages.reconstruction.common` or a profile
override. Default `include_chi2_comparison: false` runs the BDT branch alone;
set it to `true` to add the ungated χ² reference reconstruction and comparison
plots. `pairing_method: chi2` changes the pairing inside the Stage-1-gated branch.
Pipeline CLI overrides are `--pairing-method chi2` and
`--include-chi2-comparison`; the explicit legacy training launcher shares these defaults.
Stage 2 uses one worker per reconstruction; direct use requires `--workers 1`.
Exactly four photons are required after Stage 1. Physical χ², missing-mass cuts
and Stage-1 scores retain their meanings; no extra Stage-2 score cut applies.

Model and original receipts are copied byte for byte. Separate promotion
receipts record the owner decision, including acceptance of the measured VIS
regression. Historical `diagnostic_only`, `runtime_eligible` and
`empirical_eligible` values remain unchanged. Schema-2 output records the actual
Stage-1 files and threshold separately from the benchmark reference. A different
compatible gate is explicitly marked `unmeasured_gate_transfer`; the benchmark
does not establish its performance. UV improved by 15/4516 qualified test events;
VIS lost 3/3775. No new training or physical-validation claim follows from adoption.

See global-default verification (local evidence: `results_test/stage2-default-all-20261201/report.md`)
and the preserved earlier UV-only adoption (local evidence: `results_test/stage2-default-20261201/report.md`).

## Latest diagnostic comparison: 1 December 2026

The completed cluster-feature grid used the original native products and frozen
splits: 588 configurations per profile, 3,528 grouped OOF fits and 12 finalist
refits. Validation selects geometry23 ranker for UV (600 trees, depth 4,
learning rate 0.03, row/column sampling 0.8, L2=20), and mass2 classifier for VIS
(150 trees, depth 2, learning rate 0.03, L1=0.5, L2=20).

UV qualified test accuracy improves 98.64925% → 98.98140%, with 23 recovered
and eight spoiled assignments among 4,516 events; exact paired p=0.01067 remains
exploratory because this test was previously inspected. Common nominal qualified
UV gives 17 recovered/three spoiled among 3,570 events. VIS remains worse than
chi-square: zero recovered/three spoiled among 3,775 events. Cluster features
do not win selection: UV geometry ranker has 4,458/4,495 validation correct,
versus 4,452 classifier / 4,454 ranker with clusters. The winning UV finalist
leads the next by one event; all six VIS finalists tie on OOF and validation.

Closure uses 4,095 UV / 4,402 VIS common nominal events. Null expected response
is zero by construction; plots show a shared toy with statistical fluctuations.
For UV injection +0.5, pπ0 expected response improves 0.477288 → 0.478383;
its pointwise 100-bootstrap paired interval for the difference excludes zero.
pη improves 0.436616 → 0.437771 with an interval spanning zero. These small
conditional gains do not qualify physical detector bias or all observables.

All 184 affected remote checks pass; independent numerical review verifies
selection, retained arrays, folds, receipt inventories, bundles and closure
accounting. The original search bundles retain their diagnostic provenance:
the benchmark predates H13/H14 response corrections and labels remain kinematic
proxies. The subsequent owner-approved UV runtime promotion is documented above.
See results, plots and verification (local evidence: `results_test/stage2-server-20261201/rapporto.md`)
and independent review (local evidence: `results_test/stage2-server-20261201/review.md`).

## Frozen v2 operational comparison

A fixed 48-fit grid compared two masses, the existing 18 kinematic features, and 23 features including individual-photon/proton polar directions; both candidate classification and six-candidate ranking were tested. Validation selects a 160-tree, depth-2 classifier: geometry23 for UV, mass2 for VIS. The selected UV model gives 98.649% → 98.871% correct qualified test assignments (20 recovered, 10 spoiled; exact paired p=0.0987). Common nominal UV gives 98.824% → 99.076% (14 recovered, five spoiled; p=0.0636). VIS worsens by three primary and one common-nominal assignments. Ranking does not win selection.

UV meets the predeclared empirical opt-in criterion (correct count at least chi-square on both cohorts); VIS fails. This is not a statistical noninferiority claim. V2 does not improve the earlier BDT on test, and no alternative was chosen after inspecting test results. Generator truth and reconstructed photons use qualified global angular/energy matching, not certified detector ancestry. Accuracy covers about 72–76% of Stage-1 test survivors. The test was already examined in v1, although excluded from fitting and model selection.

Null pseudo-polarization and truth-angle ±0.5 plots use the same 4,095 UV / 4,402 VIS events passing both nominal selections. The null is estimator QA, not detector-bias certification. UV pη response to +0.5 changes 0.436616 → 0.437260; the paired bootstrap 95% interval for the difference includes zero. No convincing observable improvement is demonstrated. The total ηπ⁰ vector is pairing invariant.

## Historical v2 optional reconstruction

The eta/pi0 BDT CLI still accepts `--stage2-model-dir` pointing to the selected v2 UV bundle. This older model is an explicit option, superseded as the default by the new ranker above. Supported scope: serial execution (`--workers 1`), explicit UV profile, proton target, bounded energy within 1.10–1.50 GeV, the frozen bound Stage-1 bundle and exactly four photons for every Stage-1 survivor. Incompatible inputs, receipts or domains fail explicitly; the actual VIS bundle is ineligible. The maintained physical chi-square and final cuts apply to the BDT-selected candidate. There is no extra score cut or fallback blend.

Schema-2 provenance records Stage-2 identity/domain separately; `bdt_score` and `model_inputs` retain Stage-1 semantics. Ordinary extraction validates this explicit provenance. Stage-1-only gate/model comparison tools reject Stage-2 outputs, including two arms sharing the same marker.

Final affected verification: 294 tests passed, including real ROOT roundtrips; the actual UV adapter reproduces all 29,953 Stage-1 survivor choices and physical chi-square values exactly. See supported command and validation (local evidence: `results_test/stage2-pairing-v2-20261125/runtime-worker.md`) and independent runtime review (local evidence: `results_test/stage2-pairing-v2-20261125/runtime-review.md`). No production reconstruction was launched.

## Additional information and open scientific work

**Implementation status:** a separate diagnostic pipeline now exports native
clusters through exact provenance/slot joins and builds 73 features: frozen
geometry23 plus 50 symmetric cluster summaries/availability counts. This does
not mean 73 independent measurements. Missing observations remain explicit.
The staged 27+72 hyperparameter runner supports classifier/ranker, mass2,
geometry23 and clusters, grouped train-only CV, validation selection and
checksummed resume. Three folds across UV/VIS imply at most 3,564 fold fits,
before deduplication, excluding pilots/refits. Resource and reproducibility
pilots precede the full search; workers/threads must be specified explicitly.

**1 December 2026: full cluster search completed on the recovered server.**
The three original native products and frozen Stage-1 models passed hash/schema
checks; the full aligned export retains 30,754 UV and 26,450 VIS events. Native
cluster linkage and new-shape availability are 100%; old shapes remain unavailable
for about 17% of photons. The 184 affected checks pass remotely. Representative
pilots pass exact repeatability; UV/VIS share 24 fit CPUs and a 32 GiB memory
budget coordinated with the active PID campaign. The corrected launch at
14:48:40 UTC completed both grids and plot/closure jobs by 15:13:49 UTC.
All 3,540 search fits have verified receipts; results are reported above.
See the resumption report (local evidence: `results_test/stage2-server-20261201/rapporto.md`).
The current UV ranker uses the frozen geometry23 kinematics. Calibrated covariance,
constrained fits and an equivalent experimental cluster reader remain pending. See the
implementation report and launch instructions (local evidence: `results_test/stage2-clusters-20261125/rapporto.md`)
and [server-resumption plan](https://github.com/AntoninoFulci/GRAAL_Analysis/blob/9e1bd99a8f10d1e2ed84c1d2d2e61808ad519d78/docs/plans/2026-11-25-stage2-cluster-grid-search.md).
No recurring monitoring or scheduled launch is configured.

Cluster crystal multiplicity, Emax/Ecluster, shower shape and measured correction sizes can describe photon measurement reliability beyond current four-vectors. These measured descriptors are now exported from the original native products. Local geometry/channel-quality calibration and calibrated energy/angular covariance remain separate work; the latter could support assignment-specific kinematic fits. These are not direct signatures of the meson mother. No compatible per-cluster BGO timing or calibrated covariance is currently available for deployment.

Next scientific work: qualify detector observables in both data and MC, validate proxy-label purity with genealogy, test physics/response changes and backgrounds, and confirm final-observable effects on independent origins. Frozen benchmark evidence does not revalidate later detector-response changes. No new large transport campaign follows automatically from this study.

See v2 report, sources and plots (local evidence: `results_test/stage2-pairing-v2-20261125/rapporto.md`), detector audit (local evidence: `results_test/stage2-pairing-v2-20261125/detector-audit.md`), numerical verification (local evidence: `results_test/stage2-pairing-v2-20261125/verification.json`), and independent numerical review (local evidence: `results_test/stage2-pairing-v2-20261125/numerical-review.md`). The immutable v1 report (local evidence: `results_test/stage2-pairing-20261125/rapporto.md`) and v1 checks (local evidence: `results_test/stage2-pairing-20261125/integration-tests.log`) preserve the preceding results.
