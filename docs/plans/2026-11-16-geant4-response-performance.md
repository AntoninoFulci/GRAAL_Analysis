# Detector-response performance implementation plan

> **For agentic workers:** use subagent-driven development. Main writes plans and orchestrates; Terra/Sol implement and independently review. No Astra subagents. User approved the first implementation milestone (Tasks1+2) on16November: implement and try isolated measurements/two-branch execution. The active campaign remains unchanged; Tasks3+4 remain conditional future work.

**Goal:** reduce digitization and reconstruction wall time while preserving the accepted scientific response, original event denominator and reproducible random streams.

**Architecture:** first reuse existing C++ executables with two concurrent, independent response branches inside one campaign controller. Measure remaining costs before introducing certified input projections or event-level parallelism. Python remains orchestration; C++ remains the response implementation.

**Tech stack:** existing Python subprocess controller, C++17, ROOT, unchanged frozen Geant4 transport products; no new dependency required for the first milestone.

**Specification:** user's 16 November request for a concrete plan to improve digitization/cylinders and central/forward reconstruction and use available CPUs. The historical training/comparison plan is retained in commit `9e1bd99a8f10d1e2ed84c1d2d2e61808ad519d78`. Scheduling Tasks 1/2/5/6 are complete; conditional Tasks 3/4 remain open in [current status](../../wiki/status.md).

## Established behavior

Read-only reports in `results_test/geant4-stage1-comparison-20261116/reports/`: `response-parallelism-boundaries.md`, `response-scheduling-plan-input.md`, `response-cost-options.md`, `performance-timing.md`.

- Native digitize, cylinders, central, NEW_PLAN and forward compile as C++17 and directly link ROOT. Algorithms include C++ ports/generated translations of historical Fortran; BGO cellular clustering derives from recovered original C. Python launches the binaries. Frozen forward link command has no direct Fortran library; ROOT transitive dependencies were not audited.
- Current controller invokes stages synchronously, one complete stream at a time. It configures preanalysis/selection with one worker. Trima exposes48 physical cores, two24-core sockets, eight NUMA nodes, SMT disabled.
- Digitization, cylinders, central and forward each consume one stage-local random stream across events with conditional draw counts. Equal seeds alone do not preserve results after changing event order or reseeding chunks. Cylinders additionally carries pending/input state across events.
- NEW_PLAN's admitted response has no RNG and is event-local after its ordered input projection. It is the first candidate for event-level concurrency.
- Nine logical full scans of132,894,999 retained step rows occur in the five large response stages for measured100kUV3pi0. This is source-derived work count, not measured per-pass cost. BGO is already aggregated in compact mode.

## Global constraints

- Do not alter the running sizing100k controller, immutable snapshots, configurations, output files or streams. Use separate work root `results_test/geant4-response-performance-20261116/`, matching remote root. Authorized implementation is campaign-local and cannot substitute current dirty scientific sources for the pinned snapshot.
- Reuse complete, hash-pinned historical transport inputs; do not rerun Geant4 merely to benchmark response. Preserve raw inputs and historical outputs. Retain one uninterrupted cylinder stream per input cohort.
- Freeze geometry, physics list, production cuts, neutron treatment, detector constants, PID policies,26features, thresholds and event order for this engineering study. Physics simplification is a separate experiment and must not be conflated with software speedup.
- Preserve original binary32/64 conversions, summation order, RNG algorithms/draw order, source links, unsupported statuses and schema2 pairing_missing_mass. No independent per-event seed change masquerading as equivalent execution.
- Preserve no-overwrite/no-retry behavior, one campaign lock, pinned inputs/source verification and provenance publication barriers. Concurrent stages require aggregate process-group resource accounting and sibling cleanup.
- Keep existing24GiB response-stream RSS envelope across all active groups, not24GiB per child; maintain live disk/memory reserve checks. CPU count is a ceiling, not a requirement to run48 competing readers.
- Existing checkout contains unrelated dirty changes. Snapshot owner files, compare incremental diffs against the frozen reference, do not use clean HEAD as a substitute or commit others' work. Disposable scratch/pytest caches and absolute TMPDIR/MPLCONFIGDIR stay in the new work root; bytecode disabled.

## Review focus

1. Failure or cancellation leaves a concurrent sibling running: verify all owned descendants terminate, unrelated jobs survive, result remains incomplete.
2. Consumer starts before parent provenance/rename finishes: dependencies are successful wrapper completion, not file existence.
3. Parallel events alter RNG consumption, cylinder state or float order: compare semantic output arrays and explicit stream-boundary fixtures before timing claims.
4. Cached input bypasses corruption detection: all projected products must bind exact source bytes/schema/config; reject mutation and mismatched role/count/order evidence.
5. High CPU utilization hides slower I/O or higher memory use: measure wall/CPU/I/O/RSS separately; select worker counts from observed throughput, not utilization alone.

## Task1 — Establish isolated response benchmark and attribution

**Owner:** Terra worker; campaign-local scripts/manifests/reports only. Read current frozen wrappers and native source pins rather than substituting mutable local files.

- [ ] Pin completed same-channel10k and100k transports and corresponding reference response outputs. Add a small VIS transfer and cylinder carry/passive-reset fixture to correctness coverage; preserve existing scientific artifacts.
- [ ] Record wall, CPU, peak group RSS and read/write bytes for each stage, separating hashing/integrity checks, ROOT decode/projection, detector kernel and output where instrumentation is needed. Any instrumented build uses a separate source snapshot and proves unchanged semantic results.
- [ ] Establish reference comparison of ledgers, links, digits, track/particle arrays, statuses, h70/h85 selections,26features and fixed-model scores. Exclude only declared nonphysical metadata such as new paths/timestamps/hashes. Default requirement: identical scientific values on identical runtime; a tolerance requires an explicit numerical justification, not relaxed tests after failure.
- [ ] Prefer idle-host timing runs. A small, separately admitted correctness replay may coexist with production using bounded resources/low priority; record host load and label its timing exploratory/contended. Such timing does not certify isolated speedup or100k scaling. Record cache state/repetition/order and uncertainty; do not claim a profiler decomposition from static scan counts.

## Task2 — Smallest scheduling change: overlap two existing branches

**Owner:** Terra worker; isolated copy of sizing100k `controller.py` and its controller tests/config only. Keep native kernels and stage wrappers unchanged.

After generator → truth → transport → beam-ledger publication:

```
branch A: digitize → cylinders → central
branch B: NEW_PLAN → forward
join A+B → trigger → tagger → h70 → preanalysis → selection → audit
```

- [x] Add a fixed two-branch execution mode in the new controller, using existing subprocess stage calls. No general scheduling framework, no concurrent rebuild, no event slicing and no simultaneous controllers within the replay campaign.
- [x] Track both active stage process groups; preserve exclusive logs/process records and input checks. Sum active RSS under24GiB. On either failure/interrupt, terminate/reap both owned branches, preserve partial products and publish incomplete status.
- [x] Test dependency/publication barriers, sibling failure/cancellation, aggregate resource overrun, unchanged seed arguments, stale/mutated pins, no-overwrite and unrelated-process preservation. Reuse existing controller test patterns.
- [x] Independent review, then run Task1 comparison on identical pinned inputs. Scientific arrays/ledgers agree; wall time was lower in both observed single contended pairs, with no resource violations. This accepts the bounded trial, not a general/isolated performance guarantee.

From one measured100kUV3pi0 stream, ideal overlap saves2443s (~41min):151min end-to-end becomes about110min if stage costs/overhead stay unchanged. This is dependency arithmetic, not a predicted or measured speedup. Concurrent ROOT decoding/I/O can reduce the gain.

## Task3 — Remove measured repeated work at its owner

**Owner:** assigned Terra worker after Task1 attribution; shared `03_mc_simulation/geant4/src/TransportStorage.hh` and the smallest required consumer boundary, with associated tests. Separate from scheduler changes for measurement/review.

- [ ] Fix source-visible quadratic duplicate-event checking in `LegacyCylinderInput.hh::begin_event` with an indexed identity set if attribution warrants it; preserve duplicate rejection, event order and all state transitions. Do not promise a major gain solely from complexity analysis.
- [ ] If repeated integrity/decode dominates, design one source-bound certified projection pass at the transport/response boundary. Reuse existing BGO aggregates; preserve exact ordered barrel/wall groups, planar crossings, source links, full ledger and cylinder context/state. Do not replace ordered records with simple energy sums.
- [ ] Before implementation, choose between extending the existing storage representation with reusable projections or another existing reader mechanism. Document concrete producer/consumer contract and mutation rejection. A new cross-process cache is conditional on measured benefit, not a prerequisite for Task2.
- [ ] Validate corruption rejection and exact response equivalence; compare representative10k/100k timing and retained bytes. Remove disposable derived prototypes after retaining necessary evidence.

## Task4 — Event-level parallelism where state permits

**Owner:** Terra worker after the earlier measured boundary; first `src/newplan.cc` and related native tests, with any narrowly required launcher option. Do not change unrelated kernels in the same patch.

- [ ] Read/project ROOT input deterministically, compute independent NEW_PLAN events with bounded workers, and serialize outputs in original order. Workers must not concurrently manipulate a shared ROOT reader/writer or unsafe shared kernel state.
- [ ] Verify exact results at1/2/4/8workers, then consider16/24/48 only while wall time improves within total CPU/RAM budget. Measure NUMA/I/O effects before affinity or thread-pool tuning.
- [ ] Central/forward event concurrency is a later, separately reviewed task: prove event-local kernel state and assign exactly the original variable-length RNG stream segments, or keep the random-response part serial and parallelize only deterministic work. Cylinder input state remains continuous. If exact partitioning costs more than it saves, keep that boundary serial.
- [ ] Consider multiple independent sample streams only in a future controller policy with one global CPU/RAM budget. Separate sample state is safer than chunking a cylinder stream, but multiplying48-thread transports is not an admissible resource policy.

## Acceptance and handoff

- Report measured improvements by change and end-to-end, resource use and scientific equivalence on full inclusive origins, not only selected events. No change to BDT/default model or claims about asymmetry improvement follow from engineering performance.
- Independent review before new execution policy is admitted. Keep a serial reference path and source/config identity; never splice changed execution into an active frozen stream.
- Update wiki/status only after actual implementation/validation; retire completed operating plan after preserving unique evidence. Training/comparison objective remains active and separate.

**Recommended first implementation scope:** Task1 plus Task2. Use measurements to choose Task3 versus Task4 next. The remaining tasks define concrete later boundaries, not authorization to build an unmeasured cache or rewrite all response kernels.

## Execution ledger

See `results_test/geant4-response-performance-20261116/reports/progress.md`. Terra owns isolated controller/replay/comparison/tests; Sol readiness agent owns input/runtime/resource inventory. Independent code/spec review precedes native replay. Timings with production contention cannot be labelled uncontended; find an isolated benchmark opportunity without silently pausing or changing the active campaign.

Ruling during implementation: keep the Linux target and reuse pinned native binaries. Do not build a portability layer merely to avoid waiting for the active campaign. Permit bounded small correctness replays alongside production after review and resource admission; timings are explicitly observations under load. Internal native hashing/decode/kernel attribution remains unknown unless measured; stage wall/CPU/RSS/I/O measurements are sufficient for this first scheduling trial. Neither ruling relaxes semantic equivalence or authorizes changing active production.

## First milestone outcome — 16 November 2026

Tasks1+2's bounded trial is accepted by independent `reports/final-review.md`:20focusedtests, fourcompleted/auditedresponse runs, exactcomparison of tenartifacts,26features andfrozenmodel scores perpair. VIS1k yields261h70/41h85;UV10k yields2,219h70/506h85,withcompleteoriginledgers. Samefrozenbinaries/inputs/seeds/runtime used; nophysicalkernel oractiveproduction change.

Measured response-only controllerwall:VIS106.131→75.623s;UV611.096→360.503s. Singlepair perprofile,serialfirst,sharedcache andactiveproduction: noisolated/generalized/full-chainGeant4speedclaim. StageCPU andfilesystemblockcounts retained; I/Obytes/internalnativephaseattribution andsimultaneousaggregateRSSpeak remainunmeasured (aggregate24GiBguard wasactive). Existingkernelstate is preserved bywhole-stream execution; noeventchunking ornewnativekernel modification was tested. Task1's deeperattribution/isolated100kbenchmark remain futuremeasurement, not completedclaims.

Task2 implementation and boundedacceptance are complete. Tasks3+4 and productionintegration remain unexecuted conditionalwork. Keepthisplanactive for those openitems; executionreport/receipts/reviews in `results_test/geant4-response-performance-20261116/reports/` preserve completedmilestone evidence.

## Second milestone — approved 16 November 2026

User approved repeated 100,000-origin UV/VIS response benchmarks and conditional integration for future production. This supersedes the earlier pending-authorization status for those actions. Physics changes, native event parallelism and changes to the already running campaign remain outside this milestone.

### Task5 — Repeated 100k whole-stream replay

**Owners/files:** Terra readiness owns `reports/benchmark100k-readiness.md`; separate Terra implementer owns `benchmark100k/` and `reports/benchmark100k-preparation.md` beneath the existing trial root. Main owns this plan and progress ledger; Sol owns independent review reports.

**Consumes:** completed original 100k transport and beam-ledger inputs, original seeds/source/runtime/binaries, reviewed replay controller and fix3 strict comparator. **Produces:** separately named run outputs, complete-origin audits, exact comparison receipts, per-run timing/resource observations and retained launch identities.

- [x] Inventory current remote availability and production load. Prefer UV/VIS 3pi0, without substituting a smaller sample or rerunning transport. Missing VIS input must be reported as pending; available UV work can proceed independently.
- [x] Reuse the accepted controller and comparison logic. Prepare four runs per available profile in serial/overlap/overlap/serial order, with exclusive output names. Compare each overlap against its paired serial and all repetitions against the same scientific reference. Do not overwrite or retry partial scientific outputs automatically.
- [x] Independently review concrete configurations, source/input pins, sequencing, guards and commands before execution. Test only newly introduced behavior; reuse prior reviewed evidence for unchanged components.
- [x] Admit one response replay at a time after live memory/disk checks, low priority while production is active, unchanged aggregate 24 GiB response guard. Record cache/order/load limitations; do not pause production or flush shared caches.
- [x] Run strict ten-artifact, full-origin, 26-feature and frozen-score comparison; stop advancement on failure. Record wall/CPU/I/O counters and available memory metrics without relabelling block counts as bytes or stage RSS as aggregate peak.
- [x] Summarize both paired reductions and variability. Repeated contended timings remain contended; no certified idle-host or full-chain gain claim.

### Task6 — Integrate accepted scheduling for future campaigns

**Owner:** Terra implementer, exact maintained controller files assigned after owner discovery; Sol independent review. No edits to frozen source snapshots or running controllers.

- [x] Identify the existing production-controller owner and smallest supported integration boundary; record exact files before editing. Reuse accepted scheduling/cleanup/resource behavior rather than creating a second competing implementation.
- [x] Gate production adoption on completed requested benchmark evidence. Retain an explicit serial reference mode, existing default compatibility, original seed/order semantics and failure publication barriers.
- [x] Verify the affected integration boundary, review incremental changes against existing dirty files, update wiki/status with dated evidence and remaining blockers, and clean disposable scratch after process checks.

**Scope ruling:** production integration means making reviewed scheduling available to future campaigns. It does not authorize replacing an active frozen stream or launching final training/asymmetry production before its separate statistical-input gates pass. Unavailable 100k VIS input cannot be replaced silently; preserve progress and finish its measurements when original production provides it.

### Task5 partial outcome — 17 November 2026

UV100k S/O/O/S completed at 02:15 Europe/Rome. All four full-origin audits pass (100,000 origins, 22,009 h70, 4,911 h85, zero native aborts); all four exact comparisons pass for ten artifacts, selected entries, 26 features and frozen-model scores. Original source/input/seed identities remain fixed. Retained comparison success is the feature/score evidence; separate byte-digest receipts were not generated in this milestone.

Controller wall seconds: S1 5658.18, O2 3253.75, O3 3316.82, S4 5612.54. Paired reductions 42.49% and 40.90% under shared-host load. These response-only observations exclude Geant4 transport and comparison cost; no isolated/full-chain guarantee follows. Reports: `benchmark100k-results-20261117.md` and independent `benchmark100k-results-review-20261117.md` in the existing trial reports directory.

At 11:36 Europe/Rome original production had completed all nine UV cohorts (9/15 total) and was transporting VIS3pi0. No audited complete VIS100k replay input was available. Task5 remains open for VIS; Task6 integration remains pending its gate. No benchmark retry, new scientific launch, physics modification or active-production change occurred during this status check.

### VIS continuation — authorized 17 November 2026

User confirmed proceeding with VIS validation then conditional integration. Reuse the completed UV benchmark design in a separate `results_test/geant4-response-performance-20261116/benchmark100k-vis/` root (same remote suffix). Terra owns its package and `reports/benchmark100k-vis-preparation.md`; readiness owns `reports/benchmark100k-vis-readiness-20261117.md`; Sol owns `reports/benchmark100k-vis-review.md`. Accepted UV evidence/package and active production are immutable.

Prepare only the required VIS acquisition, original whole-stream seed/input/model identity and named-output substitutions. Reuse exact reviewed controller, strict comparator and cleanup semantics. Original completed VIS audit/result and concrete pins gate launch; candidate configuration without final input hashes is not executable admission. Four arms S/O/O/S retain common-reference and second-pair comparisons. If original VIS is still in production, finish independent preparation/review and report the precise pending stage; do not regenerate inputs or silently substitute the small VIS trial. Integration adoption remains conditional on completed VIS comparisons.

VIS input became available and audited (100,000 origins,24,946h70,4,914h85,zeroabort). Prepared package passed six specialized sequence tests and independent scoped review. After fresh remote admission, four-arm VIS sequence launched17November and first native digitization was observed at14:34:20 Europe/Rome (sequence1044678,controller1044697). See `benchmark100k-vis-launch.md` and retained machine-readable preflight. Task5 VIS measurements/comparisons remain running, not completed; Task6 remains conditional. Active production and accepted UV outputs are unchanged.

### Task5 acceptance and Task6 execution — 18 November 2026

VIS four-arm sequence completed17November20:05:15 Europe/Rome. All four full100k audits and four strict scientific/26feature/frozen-score comparisons pass; paired response-only reductions38.74% and38.90% under shared-host load. UV previously accepted42.49%/40.90%. Independent final VIS review accepts this bounded engineering gate. All15original development cohorts also completed:1,500,000origins,281,309h70,59,266h85,zeroabort; these are not final independent training/test data.

Task6 owner decision: no maintained full-response caller exists. Promote the accepted response-only controller and audit into `03_mc_simulation/geant4/response_controller.py` and `response_audit.py`, with explicit root/source/manifest binding, serial default and overlap option. This usable CLI is the future-campaign entrypoint; avoid an unused scheduler abstraction or generic framework. Do not modify accepted campaigns or deploy a new scientific campaign. Exact implementation/review brief: `results_test/geant4-response-performance-20261116/reports/task6-integration-brief.md`. Terra owns new modules/tests and usage docs; main owns plan/ledger, Sol review. Implementation gate now satisfied; new adapter still requires focused tests and independent review before adoption.

### Task6 outcome — 18 November 2026

Maintained response-only CLI implemented with explicit pinned source/manifest/output roots, default serial and explicit overlap. Code/spec review PASS; Linux synthetic actual-CLI tests11plus a separate aggregateRSS test pass. Native same-input wholeVIS1k serial/overlap pair completed with full1000origin audits,261h70/41h85/zeroabort. Three strict comparisons (between new modes, each against accepted serial) pass for ten artifacts, selected entries,26feature bytes and fixed-score bytes. Independent integrated acceptance recorded in `integration/final-review.md`; native results in `integration/native-smoke-results.md`. No generation/transport rerun or scientific production/training launched. Original campaigns and historical outputs preserved. Disposable scratch cleanup is separately recorded after no-live checks; retained products are necessary parity evidence.

Tasks5and6 are complete for the authorized scheduling/integration milestone. Tasks3and4, deeper internal-cost attribution and isolated repeat performance remain future conditional work; keep this plan active without treating those items as authorized new implementation. Final independent MC streams,BDTtraining and asymmetry comparison remain governed by the separate scientific plan.
