# Exact PID Partition Optimization Implementation Plan

> One implementation worker owns Task 1 and its test cycle. The designated integrator owns review and authorizes the execution worker to run Task 3. Checkboxes track implementation and verification.

**Goal** Reduce the cost of the independent PID partition gate and measure whether one optimized pilot can complete under the existing budget.

**Architecture** Reuse invariant kernel preparation within each parameter/geometry/variant batch. Compare a refined sum of original mass/missing-mass slabs with the separately integrated full-box normalizer, preserving the original scalar checkpoints and numerical gates.

**Tech stack** Existing `/opt/local/bin/python3 -B`, NumPy, SciPy and pytest.

**Spec** [Optimization design](../../results_test/pid_partition_optimization_20261118/design.md) · [Scientific design](2026-11-17-pid-joint-response-background-design.md) · [Frozen operational declaration](2026-11-17-pid-joint-response-background-implementation.md#frozen-operational-declaration)

## Files and limits

- `D = results_test/pid_joint_response_design_20261117`. The designated implementation worker owns `D/model.py`, `D/run_pilot.py`, `D/test_model.py`, `D/test_pilot.py` and implementation evidence under `E = results_test/pid_partition_optimization_20261118`. Preserve concurrent edits, `D/pilot`, `D/pilot-02` and historical snapshots. No Git integration, new worktrees, production changes or new scientific inputs.
- The 300-second aggregate benchmark starts with a baseline microprofile capped at 20 seconds. Count every benchmark process, expensive probe and reference calculation against the aggregate limit. Focused tests have a separate 180-second ceiling. Store logs and disposable artifacts under absolute campaign-local paths, disable bytecode, and use absolute `TMPDIR`, `MPLCONFIGDIR`, pytest `--basetemp` and `-o cache_dir`.
- The sole new full pilot uses a 300-second inner deadline, a 305-second external termination safeguard and a fresh `D/pilot-03`. The same selection, numerical tolerances, 20/22/27 parameter variants, synthetic challenges and downstream scientific stages are mandatory. Fit progression follows the frozen gates.

## Review focus

- Split inverse support, clipped original edges and both conditioned branches, including an empty support bin and a boundary crossing (Tasks 1 and 2).
- Correlated Gaussian and enriched exponential cross terms, including asymmetric tangent indices and the continuous zero-slope limit (Tasks 1 and 2).
- Invariant preparation across changed parameters, branch/geometry or variant and accuracy-specific integration/error budgets (Task 1).
- Broken partition coverage, invalid sums or an independent denominator discrepancy (Task 1).
- Deadline or quadrature failure within a slab during a suppressed write, with preceding scalar results intact (Task 1).

## Task 1 — Baseline microprofile, prepared integration and runner

**Files** `D/model.py`, `D/test_model.py`, `D/run_pilot.py`, `D/test_pilot.py` and implementation evidence under `E`.

**Interfaces** Preserve `component_integrals(geometry, theta, box, variant, check_deadline, *, accuracy, normalizer_lower_bounds)` and `cell_probabilities(geometry, theta, cells, variant, check_deadline, *, accuracy)`. Provide a diagnostic-private way to prepare a kernel batch and integrate each box with the same returned three integrals, errors and evaluation counters. Reuse it for normalizer plus scalar cells and separately for the slab batch. Per-call bounds, accuracy, denominator lower bounds and deadline remain explicit. Use existing native helpers when possible.

Keep `closure(geometry, theta, variant, cells, check, partition=True, save=None)` and its stage sequence. Continue producing the coarse and refined individual probabilities, comparison evidence and mixture checks. Its partition record must declare original group/represented-cell totals, completed group/represented-cell counts, current pair and bounds when attempting a slab, cumulative integrals/errors, and terminal closure results when available.

- [ ] Before source edits, start one 20-second baseline clock before imports. Profile existing preparation, representative scalar and fixed-mean tangent integrals, JSON encoding and atomic writes with realistic synthetic evidence sizes. Record wall time, counts, bytes and source/fixture identity. Use hashed historical first-point normalizer results in the baseline comparison. Label untimed estimates and incomplete samples. [Profile design and historical timings](../../results_test/pid_partition_optimization_20261118/cost-audit.md#proposed-bounded-baseline-profile)
- [ ] Add focused regressions for preparation reuse and invalidation across a changed theta, geometry/branch and variant, with unchanged errors and deadline propagation. Test physical `d` intervals split by a gap with an endpoint crossing a frozen edge, an empty gap bin, and a clipped edge cell against analytic uniform-background area. Verify the existing diagonal Gaussian and tangent zero/near-zero effective-slope references.
- [ ] Test exactly 260 unique `(m,d)` index pairs, 1,296 represented cells per slab and 336,960 overall. A missing, duplicated or shifted original interval must fail edge/index validation. A perturbed independent denominator or missing positive contribution must fail closure. Inject numerical failure and timeout after earlier completed slabs during the throttling interval. Verify the forced terminal write retains the exact counts, failing group bounds and prior scalar comparison results.
- [ ] Move constant covariance factors, log determinants, full-box shifts and conditional tangent covariance out of repeated box integration. After covariance validation, use `qmin = 0` for an in-box mean and the current active-set calculation for an off-box mean. Keep scaled quadrature and per-cell error allocation intact.
- [ ] Build slab bounds from the original four edge vectors, validate the original edges and index/multiplicity contract and integrate each slab separately at refined precision. Require finite, nonnegative errors and a positive `Z - E_Z` from the independent refined `BOX` normalizer. Pass `normalizer_lower_bounds = Z - E_Z` to the slab calculation. Sum each component and its errors with roundoff. Record `abs(S/Z - 1)` and `(E_S + (S/Z) E_Z) / (Z - E_Z)` separately. Require `abs(S/Z - 1) + propagated_ratio_error <= 1e-6` for each component. This tightens the original closure test by including estimated error. Preserve the original full, observed and mixture refinement limits and all scalar probes.
- [ ] Record exact progress in memory at every iteration, writing during the loop at most about once per second and forcing entry, completion and exception writes. Keep completed and attempted counters distinct throughout exception handling and preserve completed evidence. Verify explicit reporting of 260 integrated slabs and 336,960 represented cells.
- [ ] Run the affected focused tests. Record elapsed time, outcomes and any expected failing test results recorded before the fix.

## Task 2 — Review and bounded equivalence proof

- [ ] Review the source changes and focused test results against the design and frozen operational declaration. Run `/opt/local/bin/python3 -B -m pytest "$campaign_model/test_model.py" "$campaign_model/test_pilot.py" --basetemp="$campaign_evidence/pytest-tmp" -o "cache_dir=$campaign_evidence/pytest-cache"`, substituting absolute `D` and `E` paths. Use a standard Python `subprocess` timeout wrapper with the remaining focused-test budget out of 180 seconds. Persist command, elapsed time, remaining budget, exit status and whether the watchdog fired.
- [ ] Within the remaining aggregate benchmark budget, run the optimized frozen first-point refined full-box normalizer once. Compare it to the historical refined full-box result and use the newly integrated denominator for the independent slab sum. Compare old and new coarse/refined observed-cell results via the production numerator path using the original tolerances. Supply cached full-box values explicitly when needed for those observed-cell comparisons and record that scope. Hash each historical reference file and source and identify the geometry, branch and theta. Measure new elapsed time and counts. The baseline uses zero new full-box calls. A budget stop must show the last completed comparison.
- [ ] Compare a small grouped tangent block with literal refined original-cell sums on real geometry for a correlated-response point with rho `(0.8, -0.8)` and an enriched-background point with nonzero tangent and recoil/mass coupling. Cover both branches, interior and asymmetric boundary blocks, and bound/support-gap checks. Report component-wise agreement using propagated quadrature and roundoff evidence. Report an unavailable result if a required probe does not finish. Evidence for these scalar cells extends only to the tested cells.

## Task 3 — One pilot and closure

- [ ] After successful review and final verification, the designated execution worker waits for the integrator's go-ahead and runs `/opt/local/bin/python3 -B "$campaign_model/run_pilot.py" --output "$campaign_model/pilot-03" --budget-seconds 300` once. Follow the existing Python `subprocess` watchdog pattern using 305 seconds for termination only. Persist command, elapsed time, exit status and whether the watchdog fired. The pilot computes all required normalizers and gate evidence afresh. Retain input and source provenance, the process log and the actual completed stages and terminal reason. No automatic restart follows a stop. [Existing watchdog](../../results_test/pid_joint_response_design_20261117/attempt2_execution/execute.py)
- [ ] Review the resulting evidence and historical hashes and update campaign status through the designated integrator. Remove unused disposable test artifacts after checking for running jobs. Keep compact proof, timings and terminal records. Report any incomplete verification, numerical stop, timeout or unresolved inference with its actual scope.
