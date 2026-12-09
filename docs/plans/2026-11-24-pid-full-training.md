# Full-statistics initial PID training implementation plan

**Goal:** Execute the owner's requested complete admissible proton UV/VIS training campaign on trima in tmux, expose a monitoring command, and preserve run-level evaluation separation.

**Architecture:** New streaming per-run weak-label producer reuses existing physical selection and feature joins without changing historical bounded readers. New disk-indexed numeric benchmark reuses exact model adapters/configuration grids. A campaign driver freezes run roles before feature reads, runs a bounded resource pilot, prepares all training/tuning entries, and launches independent model-family jobs. All scientific outputs remain exploratory weak-label products.

**Specification:** Owner request and maintained `wiki/pid-model-comparison.md`. Full inventory 1,818 eligible raw files, 1,914,052,965 entries, 13 P UV/VIS periods. Exclude known QA failures, D/unknown target and run1509 identity mismatch. Missing flux only limits later asymmetries. Preserve six historical run roles; remaining whole runs assigned deterministically within period (70/10/10/10, rounding remainder to training). No label-informed reassignment.

## Ownership and tasks

- [x] Parent: freeze `results_test/pid_full_training_20261124/cohort.json` before real feature access; derive run/source/period split and prior-exposure declaration. Current counts: 1,293 training, 175 tuning, 175 calibration, 175 test runs.
- [x] Producer owner: new `scripts/build_pid_full_dataset.py` and `tests/test_pid_full_dataset.py`. Full-entry streaming, conservative prefilter, unchanged charged-three selection, original-slot joins, full source hash/stat/entry checks, disk-backed repeated-event audit, exclusive per-run atomic outputs. Prefix mode is explicitly pilot-only.
- [x] Benchmark owner: new `scripts/benchmark_pid_full.py` and `tests/test_pid_full.py`; factor array-fit implementation in existing extended runner without changing its behavior. Streaming SHA/JSONL checks, disk unique identity/event selection, numeric memmaps and fixed tuning weights; independent family artifacts and full configuration grids. No silent TabICL context truncation.
- [ ] Parent: campaign orchestration, source and runtime freeze, per-period real resource pilot, bounded extraction concurrency, complete training/tuning preparation and family training jobs. Full-training-only feature bounds frozen as common prior across fractions; no calibration/test access for selection. Calibration/test source identities remain declared but heldout candidate extraction is deferred beyond training.
- [ ] Independent reviewer: inspect source contracts, split/domain policy, source packaging, pilot evidence and actual tmux state before handoff.
- [ ] Parent: retained launch report/status/monitor command; live runtime and incomplete scientific outputs must remain while jobs run. Disposable test-only fixtures removed after verification; do not clean active campaign products.

## Execution policy

Run three nested training-event fractions 0.1/0.3/1.0 with common event representatives for each family; preserve original covered tuning population/weights. The entire training cohort supplies domain bounds, so fractional curves are conditional on that full-training prior. Maintain provisional weak-kinematic labels and exposure history; no species-purity or native-asymmetry claim.

TabICL strategy has been asked asynchronously: recommended full-statistics seven-family experiment plus a separate, explicitly capped common-context eight-family experiment. No answer changes private authorization requirements; preserve all raw entries regardless. Do not pretend capped context is full-statistics training. Default common cap100,000 event representatives per detector. Admission guards must fail visibly, not silently truncate or discard prior family artifacts.

No commits, resets, remote checkout modification, existing campaign replacement, physical cuts changes or long job outside requested tmux campaign. User explicitly authorized execution and previous source transfer to trima. Automatic approval review subsequently rejected the new source archive transfer, requiring explicit authorization for its exact payload and destination. Local preparation is complete; this transfer must remain pending until that authorization arrives.

## Launch checkpoint, 24 November 2026

Local integrated verification: 110 passed, 3 optional-dependency skips. Independent source review found no remaining launch-blocking issue; real resource admission remains unverified. Remote session `pid-full-20261124`, setup pane exited successfully, isolated runtime present. Training has not started. Exact 223,637-byte source archive and transfer identity are recorded in [transfer receipt](../../results_test/pid_full_training_20261124/transfer-receipt.json). After approval: verify transfer and checkpoint, run server tests, resource pilot, then launch complete training in tmux. Keep runtime pending campaign execution; retain local logs, source snapshot and cohort as launch evidence.

## Verification focus

Whole entry coverage and matching Idrun; deterministic identity selection independent of labels; all-original-feature order/units; unchanged selection parity; malformed/duplicate/source-mutation failures; hash-bound roles and no heldout payload reads; capacity guard before fitting; model reload parity; tmux survives disconnection and exposes stage/failure/progress. Synthetic software verification must precede full job. A resource pilot informs bounded concurrency, never model selection from heldout data.

## Authorized launch update

Owner explicitly authorized the exact transfer. Archive and 28 source hashes verified on trima; 144 server tests passed without skips. Real 26-source pilot and three-family reload checks passed. Full extraction with four workers started in tmux at 14:23 UTC, with automatic preparation and training to follow. [Launch evidence](../../results_test/pid_full_training_20261124/launch-status.md). Earlier transfer block is resolved. Plan remains active while full campaign runs; training completion, heldout evaluation and native integration are not implied by launch.
