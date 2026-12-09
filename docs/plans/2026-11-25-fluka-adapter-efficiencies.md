# FLUKA adapter and diagnostic efficiencies — implementation plan

> **For agentic workers:** Use `superpowers:subagent-driven-development`. Complete tasks and independent review in dependency order. No Astra agents. Parent orchestrates; workers own implementation and tests.

**Goal:** Export FLUKA genealogy, validated timing information and native boundary/termination evidence, then run the shared reconstruction and estimate diagnostic efficiencies against Geant4 with inspectable plots.

**Architecture:** Extend the existing native Fortran/C++ scorer and Python translator. Preserve the common response contract, add explicitly versioned native information and availability, and retain support for historical v1 input. Reuse existing replay, response and reconstruction components; add an event-identity-based efficiency audit rather than changing scientific estimators.

**Tech Stack:** FLUKA 4-5.2 user routines, Fortran, C++/ROOT, Python/Uproot/NumPy/Matplotlib, existing Geant4 response and reconstruction.

**Spec:** User decisions of 25 November 2026 plus [research report](../../results_test/fluka_adapter_research_20261125/report.md), [parentage](../../results_test/fluka_adapter_research_20261125/parentage.md), [timing](../../results_test/fluka_adapter_research_20261125/timing.md), [states and efficiencies](../../results_test/fluka_adapter_research_20261125/states_efficiency.md).

## Global constraints

- User explicitly authorizes plan execution, input changes, local simulations and reconstruction. No additional approval gate between these tasks.
- No biasing now. Freeze an analog baseline for the user's later biasing changes; subsequent biased regression runs wait for those changes.
- Work on the current authoritative sources, including uncommitted FLUKA and response work. Preserve all unrelated edits; no commit, reset, publication, farm changes or historical-output rewrites.
- Preserve raw scientific inputs, immutable cohorts, Fortran references, manifests, BDT provenance, detector cuts, 26-feature order, flux/exposure policy, approved binning and finite-bin divisors. Stage 05 remains schema 2 / `pairing_missing_mass`; stage 09 remains inactive.
- All execution artifacts live under `results_test/fluka_adapter_upgrade_20261125/`; bytecode off, absolute TMPDIR/MPLCONFIGDIR, explicit pytest basetemp/cache_dir. Keep logs and necessary provenance; remove disposable builds/caches after jobs and review finish.
- Existing missing-energy diagnostic around 1% does not block this exploratory campaign.
- Native quantities remain distinguishable from inferred quantities. Never invent parent IDs, times, or Geant4 status equivalents; unknown information must remain explicit.
- Preserve strict input hashes, atomic publication, unique ROOT cycles and row-count verification. Old v1 products remain immutable and readable with their original limitations.
- Initial campaign: existing matched UV 1000 truth origins and vertices, same detector-response settings as the previous comparison, plus small VIS transport coverage. Report diagnostic trigger/response limitations; do not label exploratory efficiencies as production validation.

## Review focus

1. Electromagnetic continuations keep the same identity and parent; new daughters inherit direct parent, not themselves or ultimate ancestor.
2. Callback stream is not chronological across tracks. First callback, delayed births, point deposits, repeated crossings and discontinuities cannot create fabricated positive-duration segments.
3. Escape/time-kill records preserve cause without becoming material energy; boundary exit records cannot duplicate deposits or change camera reset semantics accidentally.
4. Native v1/v2 provenance pairs are explicitly accepted/rejected; schema upgrades cannot bypass strict beam-ledger verification or fabricate historical metadata.
5. Generated events without hits, rejected events, unavailable responses and multiple candidates remain distinct in denominators, joins and uncertainty estimates.

## Task 1 — Native collection and adapter contract

**Owner:** One Sol implementer; tightly coupled Fortran/C++/Python changes remain in one task. Independent Terra review afterward.

**Files:** Modify `03_mc_simulation/fluka/bridge/{mgdraw.f,scoring.cc,build.sh,translate.py,check_bridge.py}`, `03_mc_simulation/fluka/source/source.f`, `03_mc_simulation/fluka/geometry/assemble_input.py`, affected `03_mc_simulation/fluka/tests/`, `03_mc_simulation/geant4/beam_ledger.py` and its tests. Add bridge-local stack routines/helper only when required by native invariants. Update maintained input comments/metadata where appropriate; runtime input must contain the new callback activation. Native design notes are supporting evidence, not a substitute for tests.

**Interfaces:** Keep `translate(dump, mapping, output, period, *, truth=None, vertex_reference=None)` and common response schema 3. New scorer identity `graal_fluka_scoring_v2`; explicit old-v1 reader path. Metadata declares native schema, parent availability, timing derivation/status and native status semantics. Use additive native tables/fields for information not faithfully represented by existing Geant4-shaped fields.

- [x] Snapshot touched current files and record baseline hashes/test results before editing. Do not compare against HEAD alone: FLUKA currently includes untracked sources.
- [x] Add meaningful failing regressions for direct-parent inheritance, EM continuation, track-local timing/cache reset, unknown-start timing, boundary origin/destination, escaped energy exclusion, v1 compatibility and malformed v2 provenance rejection.
- [x] Implement direct `parent_track_id` with primary parent 0, native current IDs preserved, stable per-event identity and dedicated user storage. Check stack insertion order for STUPRE/STUPRF; do not assume USDRAW precedes all stack operations. Record birth position/time/process where available. Preserve standard native continuation behavior.
- [x] Export callback time, birth evidence and previous-endpoint continuity. Derive finite-step start time only where identity, endpoint position and temporal order establish continuity; expose derivation status. Boundary/point events have one physical time. Unknown starts retain explicit availability and documented compatibility representation. No path-length/beta interpolation presented as native timing.
- [x] Export native callback kind, ICODE and old/new regions, including escape/time-kill lifecycle information separately from material energy. Map only demonstrated boundary/termination semantics into response fields; keep unsupported cases explicit. Prevent extra lifecycle records from changing response energy or passive-reset counters.
- [x] Enable `USERDUMP WHAT(4)>=1` in both replay assembly routes. Preserve geometry bodies/materials and standalone photon input usability; do not convert Flair default into a custom-executable-only replay by accident. Record current-input and assembler hashes without relabeling historical validation.
- [x] Extend strict beam-ledger provenance validation for exactly supported v1/v2 combinations; keep existing input hashing and v1 behavior.
- [x] Run affected module/bridge/ledger tests, compile native routines, then a bounded smoke run to expose real callback ordering. Record known/unknown timing counts and genealogy closure. Resolve genuine failures before handoff.
- [x] Write implementation report and a task-scoped diff against the frozen working baseline. Independent reviewer checks spec and quality, including native callback evidence.

## Task 2 — Native and reconstruction integration

**Owner:** Sol validation worker after Task 1 review; source fixes return to Task 1 owner.

**Files:** Reusable audit/check source within `03_mc_simulation/fluka/bridge/` if needed; campaign-local runners/reports under the campaign root. Reuse historical comparison scripts as references, without editing their outputs.

**Interfaces:** Task 1 v2 dump and common response ROOT; existing `run_replay.py`, beam ledger and response chain. Prior matched truth/vertex pair remains immutable. Use `--keep-raw` wherever reconstruction provenance requires it.

- [x] Run targeted parent/continuation and timing checks on actual native output: no self-parent/cycles, stable parent, valid primary roots or explicit unresolved evidence, nonnegative elapsed time where defined, unknowns counted, crossing regions consistent, lifecycle energy excluded.
- [x] Run UV small sample and VIS small sample with v2, zero aborts and no unexplained geometry errors. Compare deposit accounting against native scorers.
- [x] Run 1000 UV events with the matched historical truth/vertices into a new directory. Preserve input, source, build and seed provenance. Reuse matching Geant4 transport after hash verification; rerun both response/reconstruction arms under current shared code/settings.
- [x] Execute beam → digitization/tracking → central/forward → trigger → h70 → h80 → h85 → schema-2 reconstruction. Validate identities/counts/ROOT cycles at boundaries and retain failure reasons rather than dropping events.
- [x] Produce FLUKA vs Geant4 transport and reconstruction plots; include historical measured run1324 only as an explicitly labeled shape reference with unsubtracted background and common measured-energy window.
- [x] Independent review checks integration receipts and any helper changes. Record measured changes from historical 125/1000 and 135/1000 without requiring those counts to remain unchanged.

## Task 3 — Diagnostic efficiency and migration products

**Owner:** Terra/Sol analysis worker after Task 1 review. Fixture-based implementation may overlap Task 2 execution because it owns separate analysis sources; final evaluation/publication uses Task 2's validated outputs only. Reuse [efficiency design](../../results_test/fluka_adapter_upgrade_20261125/efficiency-design.md).

**Files:** Add a small maintained analysis module under `03_mc_simulation/fluka/` or the existing shared MC analysis owner, with focused tests; campaign-specific configuration, JSON and plots under the campaign root. Do not modify Stage 08 estimators.

**Interfaces:** Hash-bound truth, common response/h70 ledger and reconstructed outputs for both engines. Join by generated origin through h70_entry and RawSourceFile/RawSourceEntry; never assume row indices equal generated IDs.

- [x] Write join/denominator tests: zero-hit, known rejection, unavailable response, duplicate candidates, orphan/mismatched origin, empty bin, last edge and nonunit weights.
- [x] Implement per-origin cutflow with mutually exclusive availability states and subset checks at every stage; aborts/provenance failures invalidate publication rather than becoming inefficiency.
- [x] Use UV energy edges 1.10,1.20,1.30,1.40,1.50 GeV with approved last-edge convention; retain out-of-range counts. Use approved mass/azimuth bins only if generating those views; no hidden rebinning.
- [x] Save generated/pass/rejected/unavailable counts, sumw/sumw2, diagnostic pass/generated, conditional pass/known and missing-response bounds. Unit-weight Wilson intervals; paired-origin bootstrap for FLUKA−Geant4 difference with recorded seed. Reject unsupported weighted inference.
- [x] Build truth-energy→reconstructed-energy migration matrices with rejection/unavailable/out-of-range accounting and column closure. Reconstruct additional truth observables only from labeled true generator branches, never smeared branches.
- [x] Generate visible efficiency, difference, migration and cutflow plots plus HTML/Markdown index and machine-readable audit. Quantify low-statistics/empty bins and qualification limits; no efficiency inferred from measured data alone.
- [x] Run focused tests and product-closure checks, inspect plots, then independent review.

## Task 4 — Handoff, retained evidence and future biasing regression

**Owner:** Documentation/validation worker plus parent final synthesis.

- [x] Update `wiki/fluka-manual-tests.md`, relevant geometry/MC status documentation and this plan's completion state. Preserve historical evidence and distinguish technical checks from physical qualification.
- [x] Publish analog baseline manifest: source/input hashes, schema versions, truth identities, seeds, raw/provenance dependencies, test commands, observable summaries and actual statistical precision.
- [x] Document future post-biasing rerun: native collection, genealogy/timing/state tests, geometry/material checks, event/track weights, splitting/roulette identities and weighted energy/efficiency accounting, shared reconstruction, comparison with analog baseline including uncertainties. Do not claim arbitrary biasing is compatible with today's unit-weight response.
- [x] Final review of task-scoped diffs and runtime evidence. Fix blocking findings; retain explicit limits where no physical qualification is possible from available data.
- [x] Remove only owned disposable builds/caches/snapshots once no jobs/review need them, retaining minimal diff/log/hash evidence and raw dependencies. No deletion of protected inputs/results.
- [x] Tell user what completed, provide plan/plot/report links, and state baseline ready for their biasing work. Post-biasing tests remain a future phase awaiting their modified input.
