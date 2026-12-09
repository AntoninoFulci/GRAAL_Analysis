# FLUKA physics-card validation and EMFCUT optimization

> Execute with non-Astra subagents. Parent orchestrates; preserve the user's input snapshot and all earlier scientific results.

**Goal:** Test the user's new physics/cut cards, resolve EMFCUT semantics, and select a measured transport/production cutoff compromise before any biasing.

**Architecture:** Reuse native replay, native audits, response/reconstruction and diagnostic efficiency tools. Execute immutable input variants in a new campaign; change maintained input only after measured validation. Keep transport and production thresholds separate and verify effective settings in FLUKA output.

**Tech stack:** Installed FLUKA 4-5.2, Fortran/C++ bridge, ROOT, existing Python analysis.

**Spec:** User request of 25 November 2026; [campaign evidence](../../results_test/fluka_emf_optimization_20261125/); prior [analog handoff](../../results_test/fluka_adapter_upgrade_20261125/handoff.md).

## Constraints and decisions

- No biasing, farm work, commits, unrelated edits, or historical output rewrites. Preserve the exact user-authored input before editing. Current working files, including untracked code, are authoritative.
- Artifacts use `results_test/fluka_emf_optimization_20261125/`. Use absolute temporary/Matplotlib paths and disable bytecode. Retain only required provenance, scientific comparisons and compact verification evidence.
- Local hardware: 14 CPU cores, 24 GiB RAM; native FLUKA uses CPU. Memory pressure requires one heavy native/translation job at a time. Benchmark transport sequentially, recording native CPU time separately from launcher wall time; independent light analysis may overlap.
- Compare identical generated origins, vertices, seed and non-EMFCUT physics across optimization variants. Equal seeds do not guarantee equal stochastic showers. Preserve unit-weight policy, reconstruction schema 2 and established cuts/binning.
- Syntax validity, speed and physical fidelity are distinct. Zero abort/geometry errors, genealogy/timing/material bookkeeping, source identities and strict provenance remain required. Missing-energy diagnostic around 1% is already accepted, but changes must be reported.
- Optimization is diagnostic: report uncertainties and sensitivity. Failure to resolve a difference is not proof of equivalence. Prefer the least aggressive setting on a measured useful speed plateau; retain user settings if no defensible gain appears.

## Task 1 — Freeze, reference and current-deck validation

Owners: Terra inventory/review; Sol reference research; Sol runtime.

- [x] Snapshot current input/Flair and compare with the exact previous source and executed deck. Identify all active additions and input precedence; preserve historical hash contracts.
- [x] Consult Context7, then version-matched official documentation where no relevant corpus exists. Record EMFCUT signs, transport-region versus production-material assignment, FUDGEM, defaults and effective cut reporting; audit other added physics cards.
- [x] Rebuild native executable and run affected existing replay/input checks. Execute current input UV8/VIS8 before edits; inspect warnings, native effective thresholds and independent material accounting.
- [x] Review current-deck findings. Correct actual configuration/bridge failures at the responsible layer with focused regression checks before proceeding.

## Task 2 — Controlled cutoff scan and selected full-chain comparison

Owner: Sol runtime/implementation; independent Terra review.

- [x] Freeze a small candidate grid using Task 1 evidence and detector-response sensitivity. Include exact user baseline, corrected explicit semantics/FUDGEM, and bounded separate transport/production changes. Document material/region coverage and actual effective thresholds.
- [x] Execute matched pilot cohorts sequentially; measure native CPU, wall time, callback counts/output size, total/BGO deposits, multiplicity and energy balance. Retain repeat/seed evidence where timing scatter or physical fluctuations prevent a choice.
- [x] Reject candidates with errors or material distortion; enlarge only promising comparisons. Do not infer speed from fixed launcher polling overhead.
- [x] Run corrected user-current and selected settings on matched UV1000, plus selected VIS smoke. Original user deck failed initialization and is not a performance baseline. Four variants completed shared response/reconstruction; historical Geant4 remains dated context.
- [x] Produce inspectable speed/physics tradeoff and reconstruction plots, an HTML index, machine-readable metrics, and independent review of execution/input/physics-scope evidence.

## Task 3 — Apply measured choice and handoff

Owner: runtime for input; documentation worker or parent for coordination; independent final review.

- [x] Apply only justified EMFCUT changes to maintained input and consistent Flair representation, preserving other user cards. Address any demonstrated regeneration path that discards the intended cards with the smallest owner-level change and regression.
- [x] Verify maintained input equals the validated candidate in relevant physics, and regeneration/launch uses it as intended. Record source hashes and scoped working-baseline diff.
- [x] Update current wiki status/manual guidance with measured gains, limitations, effective transport/production cuts and future biasing boundary. Final review and dependency-safe cleanup passed; 33 documentation links verified. Final choice and retained evidence are recorded in the [handoff](../../results_test/fluka_emf_optimization_20261125/handoff.md).

## User-selected operating configuration — follow-up

The user explicitly selected the already-tested hybrid: electron kinetic 1 MeV and photon 0.1 MeV for production and transport, accepting the measured response tradeoff. This supersedes low01 as the maintained operating choice; the earlier conservative recommendation and scientific results remain historical evidence.

- [x] Runtime owner: synchronize maintained input, Flair, canonical unified generation, manifest and affected tests; verify with focused checks and retained hybrid evidence. 51 tests, native Flair roundtrip and UV8/VIS8 smokes passed. Parent verified source/diff and evidence hashes. No repeat UV1000 campaign or biasing.
- [x] Documentation owner: synchronize current wiki/handoff and preserve the distinction between the measured recommendation and user choice. New evidence under campaign `selection-hybrid/`; 30 documentation links pass and disposable new artifacts cleaned.
