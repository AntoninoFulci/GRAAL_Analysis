# Stage 2: cluster information and broader hyperparameter search

Date: 25 November 2026. Updated 1 December 2026. Status: **diagnostic execution
complete; retired as an operating plan, retained as the frozen search protocol**.
Open scientific qualification is tracked in [current scope](../../wiki/stage2-pairing.md)
and [project status](../../wiki/status.md).
Owner approved parallel implementation and server resumption.
Owner request: clarify what v2 actually implemented; expand the hyperparameter
search and repeat training/evaluation when the server is available.

## Current implementation versus proposed work

The completed v2 campaign retrained candidate classifiers/rankers on retained
SpazioFasi+Geant4 events. Its 48 fits compare mass2, full18 and geometry23 across
UV/VIS, two objectives and four tree-count/depth combinations. Learning rate is
fixed at 0.05; sampling and regularization are not searched. The existing runtime
supports an explicitly experimental UV option; chi-square remains default.

At the start of this plan, **no cluster-shape/context features, calibrated photon covariance or constrained
kinematic fit were added to Stage-2 training/inference.** Finding native fields
is not implementing their export or demonstrating their usefulness. The current
NPZ files omit both these fields and original photon-to-cluster pointers.

Evidence: [completed v2 report](../../results_test/stage2-pairing-v2-20261125/rapporto.md),
[source/field/join audit](../../results_test/stage2-pairing-v2-20261125/detector-audit.md),
and [current training implementation](../../04_bdt_training/training/stage2_optimization.py).

## Approach and sequence

Expand the existing candidate-feature/training architecture after recovering
measured cluster observables. A larger search using only old kinematics remains
a control, not a substitute for adding information. Calibrated covariance and
kinematic fitting form a later step with separate response validation.

1. **Qualify source products.** Once TRIMA is available, read exact native central
   paths from the three cohorts' h70 provenance; verify identities, schema and
   persistence. Reconcile any intervening detector-response changes. Reuse
   preserved products when consistent; do not mix old/new responses silently.
   If products are missing, report the required response replay separately;
   missing stored fields cannot be recovered from the NPZ alone. No automatic
   new transport or modification of active campaigns.
2. **Implement and verify aligned export.** Use the audited origin → h85 → h70
   slot → native association → cluster chain. Verify event identity, unique
   references, exact photon four-vector/order parity and complete accounting
   for missing fields. Preserve original split and immutable inputs.
3. **Add measured cluster features.** Initial candidates: crystal multiplicity,
   maximum/raw-cluster energy fraction, available legacy shapes, multi-centre
   flag and measured correction sizes. Availability indicators accompany values;
   unavailable shape is not a physical zero. Confirm equivalent meaning and
   availability in experimental data before enabling real-data inference.
   Geometry/channel-quality features require verified definitions and coverage.
   Exclude simulation truth, absolute azimuth/sector and polarization from the
   initial deployable feature set. Use pair-symmetric summaries retaining which
   candidate meson receives each pair; require permutation covariance.
4. **Run controlled ablations and search.** Compare mass2, geometry23 and
   geometry23 plus qualified cluster features, both classifier and ranker, for
   each profile. Use identical event denominators and origin grouping. Retain
   events with unavailable cluster observations explicitly and report coverage;
   do not improve apparent accuracy by silently dropping difficult events.
5. **Evaluate and integrate.** Freeze model choice before test scoring. Compare
   paired correctness, recovered/spoiled counts, nominal-selection migrations,
   masses, angular residuals, dependence on energy/cluster quality and zero/nonzero
   asymmetry response. Update optional runtime only for a qualified new bundle
   with matching feature schema, provenance, Stage-1 binding and deployable input
   reader. Preserve v2 artifacts and chi-square default.

## Proposed bounded grid

The runner implements these settings; the 1 December campaign has frozen
manifests after native export and resource/repeatability pilots. Reuse existing fit/selection/bundle helpers where
appropriate, but preserve the frozen v2 loader and its model/schema checks.

Two-stage exhaustive grids avoid the full Cartesian product of every setting:

| Stage | Parameters | Maximum configurations per feature family/objective/profile |
| --- | --- | ---: |
| A: tree structure and learning rate | depth {2,3,4}; trees {150,300,600}; learning rate {0.03,0.06,0.10}; fixed initial sampling/regularization | 27 |
| B: sampling and regularization, using the best A structure | minimum child weight {1,5,15}; row fraction {0.8,1.0}; column fraction {0.8,1.0}; L2 {1,5,20}; L1 {0,0.5} | 72 |

Initial Stage-A settings: minimum child weight 1, row/column fractions 1, L2 1,
L1 0, split-loss penalty 0. Stage B keeps the selected Stage-A tree count, depth
and learning rate; split-loss penalty remains 0. Preserve unit total event weight
and six-candidate groups. Record all fixed estimator settings and seed.

Maximum 99 configurations per family/objective/profile, before deduplication.
With three feature families, two objectives, two profiles and three grouped
training folds: **at most 3,564 fold fits**, excluding final refits and limited
seed-stability checks. This is staged grid search, not exhaustive search over
all joint parameter interactions. Do not extend the grid because test results
look disappointing.

Group folds by generator origin within the existing training split; all six
assignments and any response replicas of an origin stay together. Select
hyperparameters on pooled out-of-fold event correctness. Use the existing
validation split for final family/objective choice, with a declared simplicity
tie-break. Test labels never select hyperparameters, seeds or missingness policy.
Report fold stability and compare against chi-square on the same folds.

The old test has already been inspected: further results on it remain exploratory.
Seek independent, unused origins for stronger confirmation; identify overlap
with relevant Stage-1/Stage-2 development before calling a sample independent.
No fresh sample is assumed available, and this plan does not invent one.

Before launch: inspect CPU/GPU/RAM and competing workloads; time representative
fits, check numerical repeatability and freeze aggregate process/thread/memory
budgets. Use allocated compute effectively. Persist a resumable manifest and
completed-model receipts; do not alter an active frozen campaign to change budgets.

## Covariance and kinematic-fit follow-up

Photon energy/angular covariance needs residual calibration against simulation
truth on training origins, validated with held-out pull/coverage checks and
data/MC controls. The deployable covariance predictor must depend only on
measured inputs. Shower shape alone is not an uncertainty estimate.

Only after that validation, compare assignment-specific fits using eta/pi0 mass
constraints and measurement covariance. Global energy-momentum conservation
alone cannot distinguish permutations of the same four photons. Benchmark an
improved covariance-based chi-square as well as the BDT: improvements from better
uncertainties must not be attributed exclusively to machine learning.

## Execution and remaining qualification

Server recovered on 1 December. Original source hashes, response lineage, cluster
joins, frozen Stage-1 and splits verified; 184 affected checks passed remotely.
UV/VIS grids ran on 12 single-thread workers each, 24 CPU and 32 GiB aggregate,
coordinated with the PID campaign. Original response predates H13/H14 corrections;
this comparison does not qualify the corrected response or experimental reader.
See the [server campaign](../../results_test/stage2-server-20261201/rapporto.md).

- [x] Verify original native bulk products and exact export parity.
- [ ] Qualify equivalent data/MC field compatibility and corrected response.
- [x] Implement aligned export and candidate cluster features with focused tests.
- [x] Implement broader search and provenance while preserving v2 compatibility.
- [x] Freeze manifests, folds, grid, tie-breaks and compute budget.
- [x] Train, compare, create plots and independently review: 3,540 grid fits;
  UV 23 recovered/eight spoiled, VIS zero/three. Cluster features do not win validation.
- [x] Decide optional deployment: new bundles stay diagnostic; existing v2 option
  unchanged. Empirical UV count criterion passes, but response and independent
  scientific qualification remain open in the wiki.
- [ ] Separately calibrate covariance before testing constrained fits.

Implementation evidence and current blockers belong to the
[cluster campaign report](../../results_test/stage2-clusters-20261125/rapporto.md).
Local source-to-feature pilot is engineering evidence, not a new pairing or
asymmetry performance measurement.
