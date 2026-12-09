# PID Signal Quadrature Optimization Implementation Plan

> One implementation worker owns Tasks 1 and 2. The integrator reviews the changes and controls the proof and single conditional pilot. Checkboxes track execution.

**Goal** Reduce the cost of correlated Gaussian tangent quadrature and finish the independent first-point partition proof within 300 seconds of aggregate scientific work.

**Architecture** At the Gaussian tangent leaf, use one scalar SciPy integral and propagate its proportional pointwise roundoff analytically. Keep the generic integration of inherited error for the surrounding mass and missing-mass integrals.

**Tech stack** Existing `/opt/local/bin/python3 -B`, NumPy, SciPy and pytest.

**Spec** [Quadrature design](../../results_test/pid_signal_quadrature_20261119/design.md) · [Scientific design](2026-11-17-pid-joint-response-background-design.md) · [Partition proof contract](2026-11-18-pid-partition-optimization.md)

## Scope and budgets

- The user authorized work to accelerate integration with “Ok prosegui”. The integrator selected the specialized scalar Python callback. The existing correlated Gaussian density, normal interval calculation, physical support, breakpoints, masks, error gates, parameter variants and partition coverage remain authoritative.
- `D` is `results_test/pid_joint_response_design_20261117`, `C` is `results_test/pid_signal_quadrature_20261119`, and `E` is `results_test/pid_partition_optimization_20261118`. The worker owns `D/{model.py,test_model.py,run_pilot.py,test_pilot.py}` and `C/benchmark.py`. The runner change is limited to adding the new design and plan to declaration provenance. Preserve all recorded source identities and histories in `E` and in `D/pilot`, `D/pilot-02` and the existing diagnostic evidence. Work inside the current checkout with the installed dependencies.
- Start a distinct ledger with 300 seconds aggregate external scientific wall time. Charge matched microprobes, every test process and the full proof, including failed or interrupted invocations. Charge every test process against the separate 180-second focused ceiling as well. The matched before/after microprobe uses at most 20 seconds of the scientific budget. Use parent process timing and terminate children within the remaining allowance, allowing time for terminal evidence. Prior ledgers remain immutable.

## Task 1 — Freeze and specialize the Gaussian tangent leaf

- [ ] Before any source edit, copy `D/model.py` byte-for-byte to `C/model_before.py`. Hash it and record the four starting source identities and the protected history manifest. Keep the copy at campaign-root depth so its existing repository-relative imports resolve. Freeze the design and this plan in the current campaign declaration.
- [ ] In `D/test_model.py`, add `test_correlated_normal_rectangle_uses_one_scalar_quad`. Mock `model.quad` to evaluate positive samples and return a successful integral with known error. Assert one invocation in the correlated path with unchanged rule and breakpoints, one callback for each mock abscissa and the expected evaluation count, with a conservative positive roundoff contribution. Run it before editing the model and confirm it fails because the wrapper uses two solves. Use separate focused process records for the failing and passing runs.
- [ ] Preserve `_normal_rectangle(mean, factors, bounds, check_deadline, accuracy, edges)` and its `(value, error, evaluations)` result. Keep the independent-coordinate path. For the correlated path, retain breakpoints, the stable normal interval branches and QUADPACK settings. Integrate the nonnegative scalar density once. Bound the proportional term using the value plus its quadrature error and upward roundoff as specified in the design. Keep cancellation checks inside the callback, warning/failure propagation, subdivision and finite/nonnegative checks, and the existing local error budget. Leave `_quad_with_error` and outer integration paths intact.
- [ ] Verify diagonal rectangles against an analytic product and small correlated rectangles against the frozen scalar oracle and analytic quadrant fixture. Cover both correlation signs, full and observed bounds, narrow or far-tail intervals, coarse/refined modes and a subnormal used in error propagation. Inject nonfinite and negative samples or output, warnings in both SciPy forms, subdivision exhaustion, excessive propagated error and an in-callback deadline. Keep existing scientific and runner regressions. In `D/test_pilot.py`, assert the two new declaration paths have their actual file hashes and the previous binding remains intact.

## Task 2 — Matched microprobe and source review

- [ ] Implement `C/benchmark.py micro --seconds LIMIT` to load both model sources, use identical mean/covariance/bounds/edges/rule in representative correlated rectangles, and compare the same original production-path signal numerator including its historical normalizer lower bound. Freeze fixture identities, coarseness, source/reference hashes and call order ahead of compute. Record each value, error, evaluation count and external process wall time. Record the matched timing ratio for each complete path comparison. Report incomplete comparisons explicitly. Do not re-integrate an old full box for the microprobe.
- [ ] Integrator reviews the reviewed-source hashes, comparison paired inputs, numerical accounting and model/runner diff. Run both full focused suites under the watchdog. Preserve failure detail and proved versus unproved scope. Reject changes to frozen gates, support, normalization, rules or historical files.

## Task 3 — Independent proof and conditional pilot

- [ ] Adapt the proven comparison phases of `E/optimized_benchmark.py` to `C/benchmark.py proof --seconds LIMIT`, using the new campaign ledger and immutable historical references. Use exactly the prior first point and four prior real literal/grouped blocks with their original terms, branches and bounds. Compute a fresh refined full-box normalizer and compare it to the historical refined result. Compare each original production-path observed-cell numerator at both accuracies using the explicitly declared historical denominators and preserve the original probability, refinement and mixture constraints. Complete all four real block comparisons within their propagated tolerances.
- [ ] Integrate all 260 original slabs at refined precision, representing 336,960 cells. Compare their sum against the fresh independent `BOX` result. For each component require `abs(S/Z - 1) + propagated_ratio_error <= 1e-6`. Preserve progress including the attempted pair, last completed slab and represented count. A partial proof, timeout, missing phase or hash mismatch leaves the pilot ineligible. Require complete passing evidence, successful external process closure, unchanged reviewed source and protected artifact hashes, and compliant budgets before pilot launch.
- [ ] After integrator go-ahead, run the one previously authorized fresh `D/pilot-03` with a 300-second internal scientific deadline and 305-second external termination safeguard. Recompute all required pilot evidence afresh through the existing runner. Capture source, dependency, reference and input provenance and the run's terminal state. No automatic retry follows a stop. Review the diff and protect prior attempts. Remove disposable campaign artifacts after confirming no active process uses them. Retain compact proof, ledger, process logs and review evidence.

## Commands

Run from the repository root. Export these absolute paths before invoking the watchdog. Before each invocation, compute `focused_remaining` as the lower of remaining focused and scientific time. Compute `micro_remaining` and `proof_remaining` from remaining scientific time. Use externally timed prior process records and leave a margin for termination and recording. `micro_remaining` is also capped at 20 seconds in aggregate. Working directories are created before use.

```sh
campaign_model="$PWD/results_test/pid_joint_response_design_20261117"
campaign_signal="$PWD/results_test/pid_signal_quadrature_20261119"
proof_watchdog="$PWD/results_test/pid_partition_optimization_20261118/watchdog.py"
export PYTHONDONTWRITEBYTECODE=1 TMPDIR="$campaign_signal/tmp" MPLCONFIGDIR="$campaign_signal/mpl"
mkdir -p "$TMPDIR" "$MPLCONFIGDIR"
/opt/local/bin/python3 -B "$proof_watchdog" "$campaign_signal/focused-red-process" "$focused_remaining" \
  /opt/local/bin/python3 -B -m pytest "$campaign_model/test_model.py::test_correlated_normal_rectangle_uses_one_scalar_quad" \
  --basetemp="$campaign_signal/pytest-tmp" -o "cache_dir=$campaign_signal/pytest-cache"
/opt/local/bin/python3 -B "$proof_watchdog" "$campaign_signal/focused-full-process" "$focused_remaining" \
  /opt/local/bin/python3 -B -m pytest "$campaign_model/test_model.py" "$campaign_model/test_pilot.py" \
  --basetemp="$campaign_signal/pytest-tmp" -o "cache_dir=$campaign_signal/pytest-cache"
/opt/local/bin/python3 -B "$proof_watchdog" "$campaign_signal/micro-process" "$micro_remaining" \
  /opt/local/bin/python3 -B "$campaign_signal/benchmark.py" micro --seconds "$micro_remaining"
/opt/local/bin/python3 -B "$proof_watchdog" "$campaign_signal/proof-process" "$proof_remaining" \
  /opt/local/bin/python3 -B "$campaign_signal/benchmark.py" proof --seconds "$proof_remaining"
/opt/local/bin/python3 -B "$proof_watchdog" "$campaign_signal/pilot-03-process" 305 \
  /opt/local/bin/python3 -B "$campaign_model/run_pilot.py" --output "$campaign_model/pilot-03" --budget-seconds 300
```

Use distinct process stems for each invocation. Verify source, proof and budget records before executing the corresponding proof or pilot command. The pilot command is conditional on the complete proof and the integrator's launch decision.
