# Completed PID models through paired asymmetries

> **For agentic workers:** Use subagent-driven-development for implementation and independent review. Owner already authorized execution and non-Astra delegation; no additional plan approval required.

**Goal:** Retire TabICL from active work, evaluate finished PID models, and carry frozen models through paired reconstruction and Stage 08 asymmetries.

**Architecture:** Reuse full-training receipts and model adapters without retraining. A full-receipt evaluation module owns frozen declaration, disk-backed heldout preparation, calibration and test. A hash-bound score replay adapter bridges generic models to the existing native PID boundary; existing downstream selection, reconstruction and observable code remains authoritative.

**Tech stack:** Existing Python, NumPy, SQLite, uproot, model runtimes and ROOT/C++.

**Spec:** Owner request 2 December 2026; original scientific scope in [end-to-end plan](2026-11-19-pid-end-to-end.md), [server campaign](https://github.com/AntoninoFulci/GRAAL_Analysis/blob/9e1bd99a8f10d1e2ed84c1d2d2e61808ad519d78/docs/plans/2026-11-23-pid-server-campaign.md), and [full training](https://github.com/AntoninoFulci/GRAAL_Analysis/blob/9e1bd99a8f10d1e2ed84c1d2d2e61808ad519d78/docs/plans/2026-11-24-pid-full-training.md).

## Global constraints

- Active families: xgboost, logistic_regression, random_forest, mlp, resnet, transformer. Preserve historical T-JEPA/TabICL evidence; never resume their old queued jobs.
- Preserve raw inputs, frozen training caches/splits/domains/artifacts and unrelated working-tree changes. No commits or publication by this worker session.
- Central features `(energy,dedx,tof)`, forward `(dedx,tof)`; do not touch unrelated 26-feature event BDT.
- Calibration uses all covered candidates and reciprocal covered event/detector multiplicity weights. Threshold eligibility uses unweighted counts, grid `.5,.6,.7,.8,.9,.95`, minimum 20, agreement >=90%, both species required, exact .5 abstains.
- No threshold/model/configuration selection from test or final mass/asymmetry. Full-fraction models are primary transfer models; smaller fractions provide learning curves. Non-estimable detector cells remain explicit.
- Weak labels and prior evaluation exposure remain explicit. Owner-authorized exploratory transfer does not imply independent purity or physics qualification. Failed primary calibration remains failed; any exploratory policy is separately frozen before test/replay.
- Same period cuts, neutral decisions, source identity, schema-2 pairing_missing_mass reconstruction, common flux/exposure and bins. Stage 09 stays inactive.
- New work under `results_test/pid_completed_models_20261202`, server equivalent `/data/graal/results_test/pid_completed_models_20261202`. Frozen old roots unchanged.
- Inspect resources and competing jobs before launch. New extraction uses bounded independent processes; no sequential single-core default. Start within 24 CPU/48 GiB previously assigned PID budget; Stage2 allocation has been released.

## Review focus

- Partial receipts with three logistic-central failures must not erase 33 completed cells.
- Candidate duplication, source/run/role mismatch or changed artifact must fail closed.
- Empty covered populations, exact .5 ties and infinite losses must remain explicit.
- Test evaluation must bind calibration decisions and cannot silently recalibrate.
- Replay must authenticate source, entry, original detector slot, raw features and model identity; absent records cannot silently fall back.

## Execution ledger

- [x] Stop TabICL controller before child; preserve cancellation sidecar and original raw status.
- [x] Exclude both retired families from active defaults/new plans. Targeted tests: 75 passed, 3 skipped; final full-suite check 17 passed, 1 skipped.
- [x] Implement and review `scripts/evaluate_pid_full.py` plus `tests/test_pid_full_evaluation.py`: declaration validation, disk-backed heldout preparation, calibration/test evaluation. Local 78 passed / 3 optional skips; frozen Linux runtime 80 passed / 1 skip. Independent evaluator and controller reviews passed; controller/order proof five tests passed.
- [x] Freeze server declaration binding cohort, all 36 full cells, artifact/receipt/prepared hashes, extractor and evaluation source identities; copy cancellation evidence locally. Declaration SHA-256 `8908cd7b998eca0ec1af78be0e192e5726c51bed175c2452af386a185f252f6a`. tmux `pid-eval-20261202`, launched 09:56 UTC. Calibration extraction began only after verification.
- [x] Pilot then extract original 175 calibration runs with existing extractor. Prepare heldout arrays under frozen training domains; evaluate all finished cells. Freeze calibration decisions before test extraction. All eleven estimable full cells fail primary eligibility; logistic central remains not estimable. No gate changed.
- [x] Extract/evaluate original 175 test runs without changing models. Aggregate completed 11:02:58 UTC, SHA-256 `0806a76413fbadef48a437139452c7a77cb0590dc04a320550196c9a6f1d3837`; all 36 declared cells retained. Matched descriptive report and learning curves generated from verified real aggregates; artifacts/populations match across families/fractions and rendering checked.
- [x] Implement/review generic score replay at existing Stage01 adapter boundary; test identity/domain/fallback and prediction/decision parity against Python model adapters. Local 35 passed/3 torch skips, historical native regression 36 passed/1 skip, server six-family serialization/native decision parity 6 passed. Review fixed shared producer fingerprint mismatch; adapter identities remain independently authenticated. One acquisition per invocation preserves existing ledger contract.
- [ ] Pilot paired replay on admitted 1998 UV cohort, then other UV/VIS pilots and complete admitted cohort. Reuse existing Stage02/05/08 and comparator; preserve common exposure and explicit unavailable bins.
- [ ] Record scientific outcomes, verification and remaining limitations in wiki; remove disposable fixtures/caches once no active process uses them.

Ruling: retain historical foundation artifacts while cancelling active/queued use. Repository protects scientific provenance; owner intent is removing unfinished models from present work.

Ruling: use existing dirty checkout because required PID sources are uncommitted here. A clean worktree would omit current implementation and require duplicating unrelated sources; ownership boundaries and scoped review preserve concurrent work.

Calibration resource pilot completed two whole sources in 383.62 seconds; aggregate sampled peak RSS 576,233,472 bytes. The conservative 24-worker admission projection passed. Full calibration extraction is active; current server status is authoritative, not this dated ledger.

Ruling: prospectively preserve the existing named `uncalibrated_argmax_sensitivity` secondary policy (thresholds .5/.5, exact tie and unsupported/invalid inputs take historical cuts), separately from the unchanged primary calibration gate. Full-fraction paired asymmetry comparisons use this common secondary rule across families, without selecting models or thresholds from final observables. Logistic central remains historical cuts, explicitly labelled as a forward-only ML arm.

2 December continuation: calibration extraction finished all 175 runs; heldout preparation active at 10:25 UTC. No result-based selection made. Comparator synthetic integration passed 59 tests after updating fixture metadata to current explicit azimuth identity and disabling newly default adaptive binning. The comparator now rejects complementary azimuth and binds failed-fit keys to pair_sum. Independent review passed. Original November snapshot confirms the same center-zero 12-bin grid and 0.9549 divisor, so this retains the original scientific convention.

Physics pipeline source snapshot: 288 files, archive SHA-256 `11a22c99eb807548e659c727511e2808035191204fb934e96cf4de9b2af71de6`. Separate server `physics-source`, leaving active evaluator `source` unchanged. Exact-runtime Linux integration runs before deployment. Multi-family driver implementation and review remain pending; no physics replay is claimed complete.

2 December, 10:49 UTC continuation: exact-runtime Linux integration passed 97 tests; controller passed 15 tests locally and on Linux, with independent review. Final snapshot adds only the required inventory reader to the 288 unchanged tested sources: 289 files, archive SHA-256 `e08677c65b46ad42bac98dd32e5e1d28bf69d2fbce9b6f5f60481035844aaf5a`. Authenticated original flux/inventory preflight reproduces 1,647 admitted runs/12 acquisitions, including 172 from 1998 UV; 2001 UV has no qualified paired exposure. Test extraction remains active. Physics launcher waits for the authenticated completed test aggregate, then checks current resources before transferring the same 24 CPU/48 GiB budget. No physics result is claimed at this checkpoint.

2 December, 10:52 UTC: queued approved sequence in `pid-physics-20261202`, with separate progress window; config SHA-256 `5d14256678f7d8690170f1cb4aea5edba8a28800f3ca9b84e279db1eff35d893`. Final independent review verified exact control/source/artifact mapping. Queue resource/failure tests passed ten cases on Linux. Queue is waiting for completed test aggregation; no scientific replay had started at this observation. Local comparator fixtures/caches and duplicate old source archive removed after confirming no users; retained logs, tested manifest and final snapshot.

2 December, 11:04 UTC: test aggregate completed and authenticated; automatic handoff started the real 1998 UV pilot on runs 1390 and 1452 (836,708 h70 entries). Baseline Stage01 finished with 759,673 written and 77,035 zero-tagger skips; all six ML Stage01 jobs are active. This is running pilot evidence, not completed asymmetry validation. Exact test aggregate copied locally and hash verified; descriptive summary/learning curves being generated.

4 December, 10:56 UTC read-only check: pilot finished all stages and comparisons on 2 December at 12:00:41 UTC in 57m23s; all 116 product hashes reverified. Every model comparison has 240 `neither_estimable` bins, so the two-run pilot yields no numerical sigma comparison. Full 1998 UV is active on 172 runs/86,610,531 entries. Baseline Stage01 is complete; five full-detector ML scorers are at approximately 42–43% of entries, forward-only logistic at 85.6%, with no recorded failures. Linear current-throughput projection leaves about 62–65 hours of scoring for the slowest arms, before remaining full-period stages and later acquisitions. Scoring uses about six cores and 2.6 GiB RSS; thread-bound candidate traversal remains the performance bottleneck. No active source, process or output changed. Dated evidence: `results_test/pid_completed_models_20261202/status-20261204.json`.

7 December recovery, owner authorized: original full-1998 Stage01/02 finished; controller stopped at 02:12:22 UTC after Transformer Stage05 returned zero with lingering descendants. Original failure remains preserved. New recovery controller/importer passed 38 Linux tests; all seven original outputs passed the full 27-branch reader check. New tmux `pid-physics-recovery-20261207` was queued at 12:11 UTC behind authenticated upstream preflight; it reuses 20 accepted upstream steps, reruns seven short Stage05 jobs, requires exact event-array parity, then continues Stage08/comparisons and the original other-period pilot/full order. See [recovery report](../../results_test/pid_physics_recovery_20261207/report.md). Scientific completion remains unchecked.
