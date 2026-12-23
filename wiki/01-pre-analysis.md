# Stage 01: pre-analysis

[PreAnalysis.C](https://github.com/AntoninoFulci/GRAAL_Analysis/blob/main/01_pre_analysis/PreAnalysis.C), [CutManager.h](https://github.com/AntoninoFulci/GRAAL_Analysis/blob/main/01_pre_analysis/CutManager.h), and [period cuts](https://github.com/AntoninoFulci/GRAAL_Analysis/blob/main/01_pre_analysis/cuts) convert raw `h70` detector records to `h80`. [RawTrackContract.h](https://github.com/AntoninoFulci/GRAAL_Analysis/blob/main/01_pre_analysis/RawTrackContract.h) retains raw identities for later track diagnostics. The historical classification Fortran is preserved in [docs/reference/fortran](https://github.com/AntoninoFulci/GRAAL_Analysis/blob/main/docs/reference/fortran).

`scripts/run_preanalysis.py` runs isolated ROOT processes, applies the actual period-dependent cuts, validates accounting, and merges staged products. Events without tagger information are discarded with recorded counts. The contract checks input = written + discarded per run/state. Source identities and conversion provenance distinguish fresh h80 files from legacy fixtures.

```bash
python scripts/run_preanalysis.py --help
```

The complete analysis launcher consumes h80 and does not perform stage 01 implicitly. Use `--require-current-preanalysis` on the launcher when fresh raw-track identity/tagger-discard provenance is required. Preserve the detector cuts and original h70 files. Zero reconstructed charge in a period with an excluded detector does not prove physical absence; see [status](status).

## Interchangeable charged-track PID

The [offline model comparison](pid-model-comparison.md) covers six active families. The 22 December analysis includes separate neutron/photon and proton/deuteron controls. It also documents an apparent mismatch between the 1999 VIS pion contour and the measured forward signal. The diagnostic models remain outside the native reconstruction.

The first implementation block provides an in-memory C++ adapter at the existing charged-track decision point. The flow is `h70 → raw Candidate → historical PID or ML adapter → existing h80 constructors`. Central types 13/14 reach the adapter before period contours. Forward candidates reach it after association validation and period exclusions. Neutral and deuteron processing retains its established path. Default `auto` resolves the historical measured-data/MC policies separately for each detector. Since 2 December, MC contours and runtime provenance use the [versioned JSON bundle](https://github.com/AntoninoFulci/GRAAL_Analysis/tree/main/data/mc_pid/etadeu_v1), with unchanged lookup300/binary32 arithmetic, gates and species precedence. Preserved [Fortran originals](https://github.com/AntoninoFulci/GRAAL_Analysis/tree/main/docs/reference/fortran) serve only offline conversion and numerical tests for this path; the launcher and direct ROOT entry point work without that archive. [Format, conversion and verification](geant4-response-data.md#contorni-pid-mc).

`--central-pid-policy ml` and `--forward-pid-policy ml` select the native XGBoost adapter in [run_preanalysis.py](../scripts/run_preanalysis.py). Each enabled detector requires its corresponding `--central-pid-bundle` or `--forward-pid-bundle`. Preflight verifies the frozen model, split, feature/domain contract and native runtime before output creation. Unsupported candidates fall back to historical period cuts. The current models are exploratory weak-kinematic classifiers: both failed the primary calibration gate; the separately declared 0.5 argmax bundles support an uncalibrated sensitivity study, not scientific PID adoption. See the completed two-run comparison (local evidence: `results_test/pid_exploratory_comparison_20261119/uncalibrated_argmax_attempt_01/results.md`).

Optional `--pid-inference-cohort` binds an explicit transfer cohort to exact raw and active-bundle hashes without rewriting the historical split. The campaign must also enforce target, period, quality and flux/exposure eligibility. This routing declaration does not establish physical validity on new periods.

The Candidate carries actual source file, file-local entry, detector, original detector index and raw `Idrun`, plus central `Itipo_track` or resolved forward `Iass_trf`. Raw signals use the following contract, with units declared in the boundary header and values taken directly at the call sites. [PidBoundary.h](https://github.com/AntoninoFulci/GRAAL_Analysis/blob/main/01_pre_analysis/PidBoundary.h) [PreAnalysis.C](https://github.com/AntoninoFulci/GRAAL_Analysis/blob/main/01_pre_analysis/PreAnalysis.C)

| Signal | Central branch | Forward branch | Unit |
|---|---|---|---|
| energy | Eclusc_track | unavailable, Candidate NaN | GeV |
| dedx | Dedx_track | De_trf | MeV |
| tof | T_bar_track | Tof_trf | ns |
| theta | Thet_centr_track | Theta_trf | deg |
| phi | Phi_centr_track | Phi_trf | deg |

Missing or incompatible required ROOT branches fail ML preflight. Nonfinite measurements are represented separately and require adapter-declared handling. Zero remains a measurement. Model provenance declares model name/version/SHA-256, runtime name/version/config, ordered features with unit/transform/missingness, decision rule and finite proton/pion thresholds, domain, control/split IDs and input identity. Adapter decisions allow both flags false. Both true raises an ambiguity error. Native XGBoost policy objects record `requested=ml`, `algorithm=xgboost_c_api` and adapter precedence; downstream provenance preserves them with reconstruction schema 2 and `pairing_missing_mass`.

## Bounded raw-signal inventory

```bash
python scripts/audit_raw_tracks.py \
  data_test/raw_data/1998_uv/run1321.root \
  data_test/raw_data/1998_uv/run1324.root \
  --pid-signals --entries 256 \
  --output results_test/<campaign>/pid-signals.json
```

The output path must be new. The opt-in `pid_signals` section aggregates h70 schema, branch presence, finite/nonfinite/zero values, declared-count/array-length mismatches and run/type/association coverage. Each array read is bounded by its valid declared count and actual length. Invalid counts and associations are diagnostics. Legacy forward index zero retains its established lookup of association slot zero. The default audit output remains unchanged.

On 13 November 2026, the first 256 entries of each file yielded 512 sampled events. Runs 1321/1324 respectively had 1121/1111 central raw slots and 185/167 forward slots. Every inventoried branch was present. All inspected signal values were finite, with zero count zero, and no length mismatch, invalid count or invalid association was observed. These aggregates include raw neutral and period-excluded slots before PID eligibility. The complete bounded output is retained under `results_test/pid_ml_initial_20261113/task3-pid-signals.json`.

**PID label qualification, 13 November 2026:** the approved fixed split is 1321 training/development, 1324 tuning, 1325/1326 calibration and 1328/1329 test. The bounded development pilot read 65536 events and retained 91898 hypotheses in 64.65s; no labels or PID model were produced. Verification retained 189 full pre-fix tests plus 25 statistical and 6 publication tests covering the fix. Final block review is approved with no remaining findings. Nine additional focused ownership/publication tests passed; the pilot retains its actual pre-output-collision-fix producer version, while the current wrapper failure guard was tested separately. Independent applicable response, background/contamination and candidate-identity evidence is still required before scientific labels. The maintained [qualification CLI](../scripts/qualify_pid_labels.py), [split manifest](../config/support/pid_label_split_20261113.json) and qualification implementation report (local evidence: `results_test/pid_label_qualification_20261113/task3-report.md`) record access limits, provenance and conditional results.

The inventory provides no species truth, population or purity estimate. Independent scientific validation of labels, control selections, calibration and domain coverage remains incomplete. The later [weak-role training](../scripts/train_pid_weak.py) supplies an exploratory dataset, not independently qualified species labels. Historical test runs have already been inspected; subsequent comparisons on those runs are not new blind evaluations.
