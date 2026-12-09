# FLUKA LPBEMF validation plan

**Goal:** Test the user-added biasing against the selected hybrid analog reference, quantify useful speed versus scientific losses, investigate a bounded threshold range and recommend suitable alternatives.

**Architecture:** Reuse frozen native replay and analysis evidence. First determine whether biasing is active. Keep the non-unit callback-weight rejection at the response boundary: weighted linear scoring and nonlinear event reconstruction are different estimators. No speculative weighted-response implementation.

**Spec:** User request after adding `EMF-BIAS 255,0.001,0.0001,R0003,@LASTREG,LPBEMF`; electron kinetic1MeV/photon0.1MeV production and transport cuts remain fixed.

## Constraints

- Parent orchestrates non-Astra agents; runtime owns native runs and maintained input changes, scientific reviewer owns estimator contract, reference researcher owns official documentation. Preserve concurrent edits and historical scientific products.
- Evidence root `results_test/fluka_biasing_20261125/`; freeze exact user input/Flair before changes. No farm jobs, commits, unrelated edits, new biasing types or arbitrary removal of weight validation.
- Serial native timing with resource checks; bounded local pilots before enlargement. Use absolute scoped temporary paths and disable bytecode. Preserve provenance dependencies; clean disposable artifacts after review.
- Version-matched FLUKA4-5.2 documentation governs thresholds and energy conventions. Context7 has no relevant FLUKA corpus; record official source citations instead.
- Judge biasing by estimator variance and CPU cost, not raw speed alone. Retain zero-contribution origins and correlations within each generated history. Do not interpret missing event correlations as a software bug repairable by multiplying energies by weights.

## Tasks

### 1. Identify activity and scientific contract

- [x] Runtime: freeze current input/Flair/canonical/manifest, exact diff and effective scopes; compare matched current/analog UV8 native runs, weights, callbacks and printed settings. All physical tree contents identical, 74238callbacks/8756tracks and unit weights; timing fields excluded.
- [x] Research: document LPBEMF bitmask, below-threshold semantics, electron/positron energy conventions, region restrictions and alternatives from official sources. Card covers all859regions in definition order.
- [x] Reviewer: trace raw weights through translator and response; define valid linear estimators, required per-origin uncertainty and invalid nonlinear conclusions.

### 2. Bounded threshold experiment

- [x] Select small active threshold variants after Task1 evidence; hold transport/production cuts and all other physics fixed. Analog and active LPB2/0.2MeV,5/0.5MeV completed matchedUV64. No current-cardUV64 repetition needed after null-activity proof in UV8.
- [x] Compare native timings, non-unit weights, weighted energy per generated origin, detector-region deposits, variance and estimator-specific CPU efficiency. UV64 probes suffice for bounded diagnostics; no event-efficiency recommendation or optimal threshold claim follows.
- [x] Verify current unit-weight stream translates successfully and active LPBEMF is rejected as expected; no active nonlinear response or redundant full reconstruction. Four reviewed plots, paired origin-level intervals, fixed-timing FOM and scientific recommendation published in campaign analysis/comparison/.

### 3. Consistent handoff

- [x] Preserve the user's exact input/Flair and original card; no active-threshold promotion. Canonical generation and manifest synchronized, existing regression RED→GREEN with51tests, positive translation and expected nonunit rejection verified. Parent checked all scoped source/diff and evidence hashes.
- [x] Independent scientific review passed for bounded additive diagnostics; current wiki/handoff updated and27campaign-relative links checked. Assessed cleanup removed198177bytes of temporary artifacts while preserving required evidence. Suggested alternatives and limits recorded in bias-reference.md and handoff.md; no other biasing types implemented.

## Execution findings

Blanket callback deposit×WTRACK failed the independent native region scorer. Diagnosis separated continuous DTRACK (multiply by WTRACK for these observed LPB cases) from local ENDRAW RULL (already includes WSCRNG). Official installed FLUKA template supports RULL's scoring-weight convention; TRACKR distinguishes WSCRNG from WTRACK. Corrected LPB-only diagnostics close all858material regions in both active arms within printed precision. Preserve initial failed receipts; this is not a general weighted-response implementation or validation of nonlinear event estimators.

Operating decision: preserve exact user input/Flair and thresholds; do not promote active LPB thresholds for full-event reconstruction. Synchronize canonical generation and current manifest so regeneration retains the user card. Analysis may quantify bounded linear-score tradeoffs without changing this event-correlation limitation.
