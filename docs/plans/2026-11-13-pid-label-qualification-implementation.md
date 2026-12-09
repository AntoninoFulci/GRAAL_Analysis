# PID Label Qualification Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement task-by-task, preserving the execution method already supplied by the user. This plan
> does not request another execution-method approval.

**Goal:** Produce a functioning, bounded qualification analysis of candidate identity, independent kinematic controls, uncertainty and identifiability before any PID training.

**Architecture:** Keep the production h70→PID→h80 boundary unchanged. One maintained pure analysis module under its preanalysis owner implements the audited diagnostic algebra and qualification statistics; one script
owns manifest enforcement, bounded reads and publication. Historical exploratory scripts remain immutable evidence, never runtime dependencies.

**Tech Stack:** Existing Python ≥3.10, NumPy, uproot 5.7.4, awkward 2.9.1 and pytest; no new dependencies, model runtime, simulation or training.

**Spec:** `docs/plans/2026-11-13-pid-label-qualification-design.md`, approved by the user's “Approvo protocollo e split”; read with `results_test/pid_label_feasibility_20261113/{scientific_review,identity_contract}.md`.

## Global Constraints

- Approved roles: 1321 training/development, 1324 tuning, 1325/1326 calibration, 1328/1329 test; 1322 excluded from analysis/training/recovery. Only 1321/1324 payloads may be opened in this phase.
- Acquisition/stat/hash verification of new inputs is separate metadata work; never open their ROOT headers, branches, features or labels here. Absent/incomplete acquired identities remain explicit, not invented.
- Freeze role assignment now. Later calibration permits only operations explicitly defined in the future frozen protocol (possibly physical response, probability calibration and working points). This block authorizes
  no calibration/test access and no choice of channels, features or background forms on those runs. Test remains excluded from tuning and pretraining.
- All candidates, combinations and copies of an event retain the same role. File aliases resolve to content identity; conflicting hashes/roles or repeated event identities fail before output publication.
- Production/historical inputs, detector cuts, Fortran, GEANT4 snapshots, manifests, existing BDT bundles, flux/exposure conventions, 26-feature order, schema 2 / `pairing_missing_mass` and inactive stage 09 remain
  unchanged.
- Preserve all three mass assignments, signed residuals, failures, alternatives and missingness. Candidate charged E/dE/dx/TOF never enter label assignment; neutral energy and the other object's qualified neutron TOF
  have explicit separate roles.
- `cond(A)<10^6` is only numerical admissibility. Type13/cylinder0 is legitimate BGO direction; type14 uses chamber direction. No cylinder-presence quality cut, automatic candidate merge, charge-sign inference or
  physical-uniqueness claim from reference flags.
- Outcome may be quantitatively negative/unidentifiable per species/domain. No purity threshold, physical covariance, signal fraction or calibration constant is guessed. No label artifact is emitted without supported
  identity, response, contamination and assignment-error evidence and an explicitly frozen acceptance rule.
- Run only the declared bounded pilot below, no full-run analysis, new MC, farm campaign or original production plots. Outputs live in `results_test/pid_label_qualification_20261113/`; retain evidence/logs and remove
  disposable temporary products after checking jobs/source preservation.
- Implementers are not alone: preserve concurrent raw acquisition/docs changes. Capture dirty baseline/diff, make no commit/branch integration/publication; designated integrator owns Git integration.

## Review Focus

- A protected-run alias or misleading filename must be rejected before any ROOT open (Task 1).
- Correct references can still describe split clusters or central/forward duplicates; physical uniqueness remains unproven (Tasks 1/3).
- γγ direction residual contains charged, neutral, tagger and contamination contributions; its width cannot identify charged covariance alone (Task 3).
- Minimum residual and gap are dependent selections; each null/replica must rerun all hypotheses and ranking (Tasks 2/3).
- Sparse strata, undefined directions and missing response evidence must preserve counts and reasons without fabricating physical-error estimates or labels (Tasks 2/3).

## File Map and Evidence

- Create `01_pre_analysis/pid_label_qualification.py`: pure dataclasses, identity checks, audited kinematics and conditional/empirical statistics; no filesystem, ROOT or CLI side effects.
- Create `scripts/qualify_pid_labels.py`: load the module using the existing script/importlib convention; role gate, exact branch reads, chunking, CLI and atomic new-output publication. Do not extend production
  `PreAnalysis.C` or duplicate its PID policy.
- Create `config/support/pid_label_split_20261113.json`: schema1, approved role map, known file identities/aliases, access policy, historical-use audit references and exact pilot ranges. Record available acquisition-log
  identities; unresolved metadata has a reason and blocks only that role's future use.
- Create `tests/test_pid_label_qualification.py` and `tests/test_pid_label_qualification_io.py`: pure analytical/statistical tests and tiny synthetic ROOT I/O/leakage tests respectively.
- Create campaign products only: `input_audit.json`, `candidate_hypotheses.jsonl`, `qualification.json`, `report.md`, `protocol.json`, `logs/`. This phase emits no label artifact; any future label publication requires
  independent scientific evidence and a dedicated accepted rule. JSONL rows are diagnostics, never implicit truth.
- Reuse read patterns from `scripts/audit_raw_tracks.py`; port `unit`, `angle`, `mass2`, `neutron`, and `solve` from the two dated `data_controls/diagnose_*.py` into the maintained owner with source SHA/line attribution
  and analytical parity tests. Do not import campaign scripts or create a second selectable physics engine.

### Task 1: Freeze Access Roles and Audit Original Candidate Identity

**Files:** New manifest, both maintained source files, both test files.
**Consumes:** Approved role map; existing acquisition logs, feasibility aggregates, `PreAnalysis.h`, `RawTrackContract.h`, `PidBoundary.h`, historical identity contract.
**Produces:** Immutable `InputIdentity(sha256, canonical_path, aliases, run, role, size_bytes, prior_pid_use)`; `EventKey(sha256, run, source_entry, event_number)`; `CandidateKey(event, detector, original_slot)`;
`CandidateAudit(key, direction_source, raw_refs, physical_barrel_id, issues, physical_uniqueness)`.

- [x] **1. Write failing role/identity tests.** `test_protected_roles_rejected_before_open` spies on the opener and requires zero calls for 1325/1326/1328/1329, unknown roles and1322. `test_copy_cannot_cross_roles`
  rejects duplicate SHA with different roles, same resolved file under different names and run disagreement; same-role copies collapse to one content identity. `test_metadata_only_does_not_open_root` verifies even
  headers stay closed.
- [x] **2. Write failing reference tests.** Cover all cardinality/array-length failures and lower/upper bounds, valid absent components, shared raw references, distinct barrel rows mapping to the same physical ID, shared
  forward PC/OW/RW, and absent `Ind_traf`. Type13+zero cylinder remains usable with BGO source; type14+positive chamber is chamber source. Zero `Index_trf` is quarantined, preserving the production legacy-zero contract
  elsewhere.
- [x] **3. Run RED.** Use the Task 1 command in Verification; failures must be missing new interfaces/assertions, not environment import failures.
- [x] **4. Implement `load_split(path: Path) -> dict`, `authorize_inputs(manifest: dict, paths: list[Path]) -> list[InputIdentity]`, `audit_event(row: dict, source: InputIdentity, entry: int) -> list[CandidateAudit]`.**
  Gate path/run role before hash/header access; hash approved development files once by streamed bytes, compare identities before/after analysis, reject mutation. Protected paths may have bytes hashed only by the
  separate acquisition process; qualification consumes those logged values.
- [x] **5. Enforce exact raw domains before indexing.** BGO reference `0` absent, `1..Nbclus` normal, `Nbclus+1..Nbclus+Nbclus_sp` SP; independently check both cluster array counts/capacities30. Barrel reference is row
  `1..Nbar` (capacity32), mapped through `Ibar[row-1]`; verify physical bar ID `1..32` (`openntuple_out.F:235`) against `I_bar_track`, never equate row to bar ID. Cylinder `1..Nb_traces_cyl` (capacity5), zero absent.
  Forward association `1..N_traf` (capacity90), `Ind_traf=(PC,OW,RW)` positive domains `Nppln2`(20), `M_wal`(24), `Nshow`(16), zero absent. Validate each component array length and reference independently; missing schema
  yields explicit unaudited domain, never a partial “all valid”.
- [x] **6. Store technical and physical ambiguity separately.** Keys retain SHA, run, `Idevt`, source entry, detector and original slot; retain ROOT UUID/entry count as observed development provenance. Detect repeated
  run/event numbers across inputs as potential correlated copies, requiring resolution before any labels. Report reference reuse and angular proximity separately; no shared refs does not certify physical uniqueness.
  Preserve missing historical-build/HBOOK-conversion linkage as an evidence gap.
- [x] **7. Freeze bounded reads.** Pilot uses four 8192-entry half-open windows per run: 1321 `[0,8192)`, `[146403,154595)`, `[292806,300998)`, `[439209,447401)`; 1324 `[0,8192)`, `[162001,170193)`, `[324003,332195)`,
  `[486004,494196)`. Maximum32768 entries/run, chunk1024; validate against known entry counts585613/648006. Nonrandom windows imply conditional pilot estimates, never full-run yields. Record prior overlaps; event keys
  prevent double counting the earlier8192-event exploratory cohort.
- [x] **8. Implement CLI `--manifest PATH --inputs PATH [PATH ...] --output-dir PATH --metadata-only --max-runtime-seconds 300` and tests.** No glob discovery or role override. Read only explicitly allowed identity/topology/angular/neutral/tagger
  fields plus isolated optional raw-signal inventory; output root must be new/empty, reject source/output aliases. `--metadata-only` consumes manifest/acquisition metadata without ROOT opens; missing new files cannot
  trigger payload discovery.
- [x] **9. Run GREEN and review Task 1 diff.** Keep malformed events in cutflow with reasons; published candidate rows retain original slots. Report measured identity cardinalities/collisions and unproven physical
  uniqueness independently.

Task1 bookkeeping: Spec✅ / Quality approved, zero findings (`results_test/pid_label_qualification_20261113/task1-review.md`); 123 tests passed. Completion covers implemented identity/access boundary, synthetic ROOT and metadata CLI. Actual raw-schema/cardinality measurements remain deferred to the Task3 pilot; no real pilot is claimed at Task1.

### Task 2: Preserve Complete Independent Kinematic Hypotheses

**Files:** Same maintained module/script and tests; no historical-script edits.
**Consumes:** Task 1 identities/audits and admitted development rows.
**Produces:** `ThreeDirectionResult(condition, determinant, momenta, residuals, ranking, gap, status)`; `ControlHypothesis(event, candidate_keys, photon_keys, channel, four_vectors, residuals, alternatives, issues)`;
append-only diagnostic rows keyed to original objects.

- [x] **1. Write analytical failing tests before payload access.** Port the γγ two-body boosted conservation fixture and three-body CM-triangle boost fixture. Assert four-momentum/true signed residual agreement within
  `1e-12 GeV`, all six slot permutations map momenta/proton index correctly, degree/radian roundtrip, negative missing-mass-squared retained, nearly singular matrix rejected numerically, negative momenta
  recorded/nonphysical, equal-momentum hypotheses retain ties/no forced assignment.
- [x] **2. Add independence/failure tests.** Replacing target-candidate E/dE/dx/TOF by arbitrary finite/NaN/zero values leaves hypotheses identical. Invalid/multiple taggers, nonfinite angles, zero missing momentum,
  out-of-domain references and absent neutral timing remain explicit. `test_all_pairs_and_assignments_retained` asserts nγ(nγ−1)/2 pairs and three mass assignments, signed residuals before ranking, no best-only
  reduction. Synthetic fixtures and monkeypatched openers prove pretests complete before any raw file opens.
- [x] **3. Run Task 2 RED, then implement `unit(theta_deg: float, phi_deg: float) -> ndarray`, `mass2(q: ndarray) -> float`, `solve_three(directions: ndarray, eg_gev: float) -> ThreeDirectionResult`, `build_controls(row:
  dict, audits: list[CandidateAudit]) -> list[ControlHypothesis]`.** Match audited algebra exactly: `P0=(Eg+mp,0,0,Eg)`, `Qp=P0−q1−q2`, `A=[n1 n2 n3]`, `A p=(0,0,Eg)`, `ra=sum(sqrt(pi²+mi(a)²))−Eg−mp`. Use audited
  diagnostic constants `mp=0.9382720813`, `mπ±=0.13957039`, historical neutron `mn=0.939485`; cite their distinction from rounded common registry constants. Import registry `M_PI0=0.134977`, `M_ETA=0.547862` for named
  hypotheses; never fit or silently replace masses.
- [x] **4. Preserve measured-object provenance.** Type13/14 source metadata survives every combination; include all eligible three-charged topologies with extra-photon multiplicity as a category, not a tuned veto. γγ
  considers all observed neutral pairs and all charged angular matches; record signed `Qp²−mp²`, pair mass, predicted direction and two tangent-plane direction residuals without assigning purity. Form the basis by
  projecting the lab-z axis perpendicular to the predicted direction (lab-x fallback at a beam-axis pole), normalizing it and taking its cross-product companion; residual coordinates are `atan2(n_ch·e_i,n_ch·n_pred)` in
  radians, with antipodal/undefined cases flagged. Neutron control reproduces `β=335/(TOF·29.9792458)` and TOF≥12ns only for the other association1 object, with path/zero-timing/nature explicitly unqualified.
- [x] **5. Keep raw signals separate.** Branches shared by charged and neutral slots may be read but target signals never enter hypothesis APIs; attach availability/finite/zero inventory after hypotheses are frozen.
  Missing optional signals are explicit, zero is measured, forward energy absent. Never interpret `Itipo`/association as species truth. Store no model feature matrix or training labels.
- [x] **6. Run GREEN and a tiny synthetic end-to-end fixture.** Require deterministic candidate/event counts across chunk boundaries, no duplicate rows for same hypothesis key, full failure accounting and identical
  output under chunk-size1/2. No real pilot runs before Tasks1–3 tests pass.

Task2 bookkeeping: Spec✅ / Quality approved after scoped fix-round1 review (`results_test/pid_label_qualification_20261113/task2-fix1-review.md`). Sole P2 undefined tangent component addressed; 34 focused pure Task2 tests passed post-fix, while the 161-pass full-suite log is pre-fix evidence. No real pilot claimed.

### Task 3: Measure Conditional Qualification, Sensitivity and Identifiability

**Files:** Same maintained module/script, tests and campaign report/protocol; update only directly relevant wiki status after concrete evidence exists, coordinated with its owner.
**Consumes:** Task 2 event-correlated hypotheses, Task 1 identity gaps, a local inventory of potentially relevant response evidence, with applicability and provenance assessed explicitly.
**Produces:** `summarize_controls(rows: list[ControlHypothesis], seed: int) -> dict`; `propagate_covariance(hypothesis: ControlHypothesis, covariance: ndarray, seed: int) -> dict`; `qualify_domains(summary: dict,
evidence_inventory: dict) -> dict` with measured/conditional/not-identifiable fields and reasons per period/detector/direction-source/species. No unconditional “not qualified” stub.

- [x] **1. Write failing statistical tests.** Paired resampling keeps every pair/three hypotheses/candidate from one event together; no combination-wise bootstrap. Repeated seeds reproduce summaries; synthetic
  overlapping controls show correlated uncertainties. Run-separated results remain visible; two development runs are not a robust run-population estimate. Empty/single-event strata return unavailable intervals and
  counts, never fake zeros.
- [x] **2. Test joint selection and uncertainty.** Synthetic null with three residuals demonstrates min/gap sculpting; rebuilding each replica preserves dependence. Equal assignments remain ambiguous; known perturbed
  analytical events exercise sign flips, proton-role swaps and threshold migration. Zero covariance reproduces nominal output, malformed/non-PSD covariance is rejected; conditional results never become a claim of
  calibrated physical error. A γγ residual alone must never populate a charged covariance.
- [x] **3. Implement empirical summaries available without additional response assumptions.** Per run and central-type13/type14/forward topology, report empirical joint distributions of three signed residuals, best/gap,
  momenta/condition, reference conflicts, photon multiplicity and γγ pair/missing-mass/tangent residuals. Report quantiles16/50/84% and empirical covariance of observed control residuals as a convolution including
  contamination; not detector resolution. Keep all values/overflows in JSONL, histogram edges recorded in protocol: signed energy residuals `linspace(-2,2,161)`, best absolute residual `linspace(0,2,101)`, gap
  `linspace(0,1,101)`, pair mass `linspace(0,1.2,61)`, missing mass² `linspace(-4,4,81)`, tangent residuals `linspace(-pi/2,pi/2,73)`; retain under/overflow and nonfinite counts.
- [x] **4. Implement uncertainty and declared exploratory cuts.** Use256 stratified event-bootstrap replicas within each run, paired across nominal/alternatives, seed20261113; report per-run intervals2.5/97.5% and paired
  differences. Reproduce the existing exploratory `(abs(rbest)<{.02,.05,.10}GeV, gap>{.02,.05}GeV)` and γγ matching `{5,10,20}deg` compatibility counts only, with original π0/η bands clearly marked diagnostic. No
  optimization or automatic freeze. Report mass-assignment sensitivity as switch/tie rates and residual differences among all three hypotheses, not measured wrong-species frequency.
- [x] **5. Define one explicit combinatoric null stress.** Cyclically borrow a charged direction from a different event within the same run and detector/direction-source topology; retain original beam and all other
  objects. For γγ retain the neutral pair; for three-direction controls replace each slot in turn. Sort donor pools by original event key; record parent keys, same event weights and unavailable pools. Rebuild mixing
  inside each event-bootstrap replica; repeated resample instances of the same physical event cannot donate to one another, and a pool with fewer than two distinct events is unavailable. Rerun solve, signs, all
  assignments, ranking and cuts. Mixing breaks correlation and measures accidental compatibility/selection sensitivity. It is explicitly **not a physical-background model**, contamination estimate or subtraction
  template.
- [x] **6. Validate and report the stress's limited meaning.** Synthetic uncorrelated samples must be invariant to donor cycling within event-resampling uncertainty, while injected analytical signal loses correlation; a
  correlated-background counterexample must demonstrate why mixing cannot establish purity. Compare original/mixed joint residuals and compatibility rates with paired event-bootstrap intervals, separately for1321/1324.
  Record true background closure/normalization and component purity as non-identifiable where no independent anchors exist. Do not normalize arbitrary sideband widths, subtract mixed counts as background or fit an
  unanchored mixture.
- [x] **7. Audit existing response evidence before physical propagation.** Record source file/hash, producer/build link, run/period, units, supported kinematic domain, calibration method and correlations for charged
  tangent-angle covariance, neutral energy/directions and tagger energy. Existing legacy digitization/target widths or `TAGGER_SIGMA_GEV` are not automatically qualified inputs. Missing separation of
  charged/neutral/tagger response means only the total observed convolution is measured; no deconvolution by subtraction or guessed constants.
- [x] **8. Implement a pure conditional covariance calculation.** `propagate_covariance` accepts explicitly supplied covariance in three-body coordinates `(Eg,theta1,phi1,theta2,phi2,theta3,phi3)` or γγ coordinates
  `(Eg,E1,theta1,phi1,E2,theta2,phi2,theta_ch,phi_ch)`, with declared GeV/radian units, using128 seeded multivariate-normal replicas and preserving supplied correlations. Recompute the solve, all residuals/ranking and γγ
  predictions where applicable; report sign flips, assignment switches/ties and compatibility-threshold migrations. Zero/known covariance analytical fixtures prove behavior. The scalar helper is a pure conditional numerical operation, not
  a response framework, calibration importer or label publisher: real pilot propagation is omitted unless locally documented measurements establish its applicability, with exact source/hash/domain/correlations recorded; absent evidence
  yields a measured limitation. Do not invent covariances from γγ widths or legacy constants. Missing parameter uncertainty remains explicit; non-Gaussian response cannot silently become Gaussian.
- [x] **9. Resolve domain outcomes from measured evidence.** Publish separate fields for identity/build/physical-uniqueness evidence, observed support, empirical convolution, conditional stability, response
  identifiability, background closure and assignment-error identifiability. Never turn an input flag named “validated/calibrated” into species qualification. Physical wrong assignment/contamination cannot be inferred
  from mass-switch sensitivity or numerical solvability; report them as not identifiable with the missing independent anchors. Tests must show different empirical outcomes for conserved/ambiguous/nonphysical/duplicated
  synthetic events and demonstrate that adding a claimed-calibration flag cannot create labels. This phase publishes candidate hypotheses and quantitative limitations, **no `labels.jsonl`, species truth or training
  input**.
- [x] **10. Run bounded development pilot and publish review package.** Use NumPy batch solves/vectorized ranking and event-index/weight aggregations per replica; never millions of Python scalar solver calls. Keep
  I/O chunks1024 and a monotonic300s whole-invocation watchdog (including hashes/reads/bootstrap/publication), default and CLI-pinned; check deadline between bounded operations. Unit tests use a fake clock to force
  expiry and assert nonzero exit, `pilot.failed/failure.json` with completed ranges/stage/counters and explicit incomplete status, and no definitive `pilot/qualification.json` or final publication. Retain necessary
  failure evidence but no success-like partial report. If over budget, report to the root; never silently decimate replicas, ranges, controls or thresholds. Run exact command below after tests; log branches, ranges, versions, code/manifest/input hashes and bootstrap/mixing settings before reads. Compare
  overlap with historical4096/run diagnostic windows to explain count differences; never rewrite earlier outputs. Produce report tables for measured support, conditional sensitivity, unidentifiable quantities and next
  required evidence. Do not claim M3, freeze final thresholds, train, evaluate holdout or adopt PID automatically.
- [x] **11. Verify affected integration boundary, review against dirty baseline and clean temporary outputs.** The final checks are the two new test files, including analytical physics, actual synthetic ROOT integration,
  chunk equivalence and protected-role opener spies. Do not repeat the previously verified97 legacy checks when only these five new files change; run narrowly selected existing audit/launcher tests only if their
  owner/import behavior is actually affected, recording the exact reason and selector. Retain machine-readable results, logs, source/protocol hashes and concise report as dated evidence; remove
  test ROOT fixtures, bytecode/cache/build/tmp outputs only after no job uses them. Final diff review must show no raw/historical/production changes, no unreviewed concurrent edits included and no Git publication.

Task3 bookkeeping: scoped fix-round1 re-review Spec✅ / Quality approved (`results_test/pid_label_qualification_20261113/task3-fix1-review.md`), F1/F2 addressed; overall block review remains pending. Final pilot65536 events/91898 hypotheses,64.65418s, no labels.

## Verification Commands

Use the already available Python/ROOT environment documented in the earlier PID implementation; do not install or source an unverified environment. All commands run from repository root. Create campaign directories
before exporting absolute paths.

```sh
mkdir -p results_test/pid_label_qualification_20261113/tmp results_test/pid_label_qualification_20261113/mpl results_test/pid_label_qualification_20261113/logs
export PYTHONDONTWRITEBYTECODE=1
export TMPDIR="$PWD/results_test/pid_label_qualification_20261113/tmp"
export MPLCONFIGDIR="$PWD/results_test/pid_label_qualification_20261113/mpl"
python -m pytest tests/test_pid_label_qualification.py tests/test_pid_label_qualification_io.py -k 'identity or role or copy or metadata or reference' --basetemp="$TMPDIR/pytest-task1" -o cache_dir="$TMPDIR/cache-task1" > results_test/pid_label_qualification_20261113/logs/task1.log 2>&1
python -m pytest tests/test_pid_label_qualification.py tests/test_pid_label_qualification_io.py -k 'kinematic or conservation or permutation or degenerate or independence or hypothesis or chunk' --basetemp="$TMPDIR/pytest-task2" -o cache_dir="$TMPDIR/cache-task2" > results_test/pid_label_qualification_20261113/logs/task2.log 2>&1
python -m pytest tests/test_pid_label_qualification.py tests/test_pid_label_qualification_io.py --basetemp="$TMPDIR/pytest-task3" -o cache_dir="$TMPDIR/cache-task3" > results_test/pid_label_qualification_20261113/logs/task3.log 2>&1
python scripts/qualify_pid_labels.py --manifest config/support/pid_label_split_20261113.json --inputs data_test/raw_data/1998_uv/run1321.root data_test/raw_data/1998_uv/run1324.root --output-dir results_test/pid_label_qualification_20261113/pilot --max-runtime-seconds 300 > results_test/pid_label_qualification_20261113/logs/pilot.log 2>&1
git diff --check
```

Inspect every exit status/log: RED must fail for the intended absent behavior; GREEN must pass without required-test skips. Do not silently bypass environment failures or broaden to full scientific runs. Pilot success
means complete declared input accounting, valid provenance and useful measured/conditional limitations; it does not mean qualified species labels.

## Self-Review and Handoff

All design sections map to Tasks1(identity/split),2(conservation/alternatives),3(response/background/qualification/provenance). Five review-focus risks have explicit tests. Interfaces use original keys throughout and
distinguish empirical convolution, numerical conditioning and physical error. The smallest deliverable has two source files, two tests and one manifest; no plugin/fit framework or alternate physics engine. Statistical
operations complete on existing development inputs even if contamination and physical uniqueness remain unidentifiable; no response framework or calibrated-flag qualification path is introduced. This plan preserves the
approved protocol/split and existing execution method; it adds no training or new scientific campaign authorization.

Self-review amendment: calibration-role scope preserves future probability/working-point calibration when explicitly frozen. Compute is vectorized and capped at300s with tested incomplete-failure publication rules;
no automatic budget-driven science changes. Required integration is exercised by the new synthetic ROOT and opener-spy tests; unchanged legacy boundaries do not trigger repeated suites.
