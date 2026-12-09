# Stage 04: BDT training

The training chain measures the selected beam spectrum, builds weighted MC features, optionally searches hyperparameters, and trains the Stage-1 gate. Public entry points are `bdt_training.beam_spectrum`, `bdt_training.build_background_features`, `bdt_training.grid_search_stage1`, and `bdt_training.train_bdt_stage1`; each supports `--help`.

[00_common/stage1/features.py](https://github.com/AntoninoFulci/GRAAL_Analysis/blob/main/00_common/stage1/features.py) owns the exact 26-feature order used for training and inference. Features include six two-photon masses, pairing hypotheses, missing quantities, photon-energy/angular summaries and proton kinematics. The feature missing mass uses beam + target − measured proton; reconstruction's recoil missing mass uses beam + target − mesons. They are distinct quantities.

Only four surviving photons enter the feature sample. In the fast backend, photon order is randomized by the established seed convention; the Geant4 backend preserves stored order for runtime parity. Channel/beam/acceptance weights and photon-loss handling describe the fast-backend dataset contract. The UV and VIS training domains remain explicit. [Bundled hyperparameters](https://github.com/AntoninoFulci/GRAAL_Analysis/blob/main/04_bdt_training/artifacts/stage1/best_hyperparams.json) are versioned inputs, not permission to bypass provenance validation.

The runtime bundle includes the model, operating threshold, hypothesis, feature names and order, beam coverage and provenance. Stage 05 rejects incompatible bundles. Validation-derived threshold/metrics are not an untouched final physics test. Weighted ROC, score and feature diagnostics do not certify signal efficiencies or unknown channel normalizations.

The direct Stage-1 loader also checks the exact canonical feature order, model width of 26 and a finite threshold in [0,1]. Training threshold scans and reported validation/test decisions promote scores to float64 before comparison, matching runtime decisions at the stored decimal threshold. This avoids float32 rounding at the boundary; existing model bytes, thresholds and historical metrics are not rewritten. Local framework audit (local evidence: `results_test/asymmetry-framework-20261125/rapporto.md`).

## Operational default — 25 November 2026

The owner closed the BDT SpazioFasi+Geant4 implementation after the paired reconstruction and asymmetry comparison and adopted its frozen UV/VIS bundles as the operational default. [The default pipeline](../config/pipeline.yaml) reuses these models with Monte Carlo generation and BDT training disabled. [The phase-space alternative](../config/pipeline_phase_space.yaml) reuses the historical comparison bundles, without retraining. Best binning remains the ratio default in both configurations.

Reusable bundles live under results/_cache/bdt_models/ (local evidence: `results/_cache/bdt_models`), in `geant4/uv`, `geant4/vis`, `phase_space/uv`, and `phase_space/vis`. Their model bytes, operating thresholds and original provenance are preserved. This is an operational adoption, not a new physical-certification claim or a rewrite of the diagnostic training metadata.

| Operational model | Model energy domain (GeV) | Frozen threshold |
| --- | --- | --- |
| Geant4 UV, supplemental unit-beam weights | 1.10–1.50 | 0.5467839196 |
| Geant4 VIS, measured-spectrum weights | 0.9313–1.10 | 0.3596482412 |
| Phase-space UV | 0.93–1.50 | 0.399045 |
| Phase-space VIS | 0.93–1.10 | 0.295628 |

Nominal analysis domains remain UV 1.10–1.50 and VIS 0.9313–1.10 GeV. Neither variant may silently extend its model domain. The alternative UV bundle is the verified wide-domain historical model, not the unrelated low-energy UV model in the old mutable training cache. Direct reconstruction selection and explicit model overrides are documented in [stage 05](05-reconstruction.md).

The BDT implementation is operationally complete. Remaining scientific work concerns physical background normalization, differential detector response and acceptance, and the full systematic/covariance budget for asymmetries. Any extra MC must be sized from its contribution to final-observable precision; the rare η2π⁰ efficiency uncertainty of 20–33% per bin does not by itself establish the final asymmetry uncertainty. See [scientific status](status.md).

### Bands in the completed asymmetry comparison

At the owner's request, the current ratio and likelihood comparison figures omit the translucent bands. This is a presentation change only: ROOT/CSV values and stored systematic contributions remain unchanged; vertical conditional statistical error bars remain visible.

In the earlier figure, translucent rectangles spanned each mass bin. For the BDT ratio points, their half-height was `sqrt((0.03 * Sigma_ratio)^2 + ((Sigma_likelihood - Sigma_ratio) / 2)^2)`: a diagnostic 3% polarization-scale variation and half the ratio–likelihood difference, combined in quadrature. The photon-multiplicity variation was evaluated and is zero for these points; the fallback sine contribution occurs only in an unplotted control sample. These stored contributions are partial systematic diagnostics, not total uncertainty or a complete confidence interval, and do not measure the difference between BDTs. Missing background, threshold, flux, binning and period effects, and unvalidated source correlations, remain explicit in the final comparison report (local evidence: `results_test/bdt-asymmetry-20261125/rapporto.md`), which preserves the earlier presentation record.

## Geant4 Stage 1 training and preserved provenance

### Current empirical comparison protocol — 25 November 2026

The owner approved using the completed response-corrected UV/VIS samples for the BDT comparison and asymmetry extraction without requiring 2,000 training origins in every channel–energy cell. The operational UV model is the supplemental unit-beam-weight bundle; the VIS model is the completed measured-spectrum replay bundle. Their operating thresholds remain the weighted-F1 optima frozen on validation. The supplemental measured-spectrum UV model is a control, not a model selected by agreement with the measured asymmetry or Ajaka.

The 200-training-origin density safeguard still applies wherever measured-spectrum reweighting uses it. Sparse background cells and their zero-weight rows must be reported. A training count does not specify the uncertainty of an efficiency, contamination rate or asymmetry: report generated/selected denominators, surviving test counts and appropriate statistical errors in the analysis bins. The familiar `1/sqrt(N)` is a count approximation (7.1% at 200, 5% at 400), not a BDT-error estimate.

Acceptance for the comparison uses frozen-input/software checks and empirical per-channel performance through the complete declared selection. Existing test origins have already been inspected and are not a newly untouched final physics test. Detector-response, mixture and acceptance limitations remain explicit; bundle provenance is not rewritten to claim physical certification. See the completed execution plan (local evidence: `results_test/bdt-asymmetry-20261125/execution-plan.md`) and final comparison (local evidence: `results_test/bdt-asymmetry-20261125/rapporto.md`).

The older strict `--final-weighted` contract below remains an explicitly requested, versioned artifact contract. Its 2,000-origin requirement is **not** an admission requirement for the current empirical comparison; historical schema-2 products retain their original meaning.

Stage 1 can train from observed Geant4 response files using an explicit backend and manifest. The manifest declares `selection_stage: h85_pre_stage1`, profile, inclusive energy domain, signal channel, and the exact channel set. Each channel entry binds `observed`, `h70`, `h70_ledger`, `h70_provenance`, `beam_ledger`, and `transport` files by path and SHA-256. Paths are resolved relative to the manifest; the registered native channel and configured generator coverage are checked against the declaration. No channels are added implicitly. See the loader and builder in [observed_samples.py](../04_bdt_training/dataset/observed_samples.py) and [build_background_features.py](../04_bdt_training/build_background_features.py).

The split is assigned canonically to the complete exported origin universe before filtering to surviving h85 events or the model energy domain. Thus failed events remain in the generated denominator and an origin cannot leak between training and held-out sets. h85 inputs are the pre-Stage-1 reconstructed observations: their tagged beam energies already include detector response, so this path applies neither the fast photon-loss model nor another beam smearing. With no `--beam-spectrum`, beam weights are unity and provenance records `beam_reweighted=false`; this is a diagnostic mixture, not measured-flux weighting. With a measured spectrum, diagnostic datasets retain their historical 200-event density floor.

The historical strict weighted Geant4 protocol uses `--final-weighted --detector-backend geant4 --beam-spectrum <profile-spectrum.npz>` with signal `eta_pi0` and a complete observed manifest. It requires **2,000 independent, in-domain h85 training origins per reconstructed-energy bin in every required channel**, before beam weighting. UV uses nine channels and 40 bins from 1.10 to 1.50 GeV. VIS uses six channels and 17 bins from 0.9313 to 1.10 GeV. Reconstructed migrants contribute to their measured cell. Detector-training metadata schema 2 records the threshold, edges and train, validation and test counts for each channel. Historical detector-training schema 1 identifies the diagnostic protocol. Campaign sizing (local evidence: `results_test/stage1-fluka-20261119/analysis/sizing.md`)


For example, an explicitly declared UV two-channel diagnostic can be built and trained into an isolated candidate bundle:

```sh
python -m bdt_training.build_background_features \
  --detector-backend geant4 \
  --observed-manifest data_test/geant4/observed-manifest.json \
  --signal-channel eta_pi0 --background-channels pi0pi0 --profile uv \
  --output results_test/geant4-stage1/candidate/features.npz
python -m bdt_training.train_bdt_stage1 \
  --features results_test/geant4-stage1/candidate/features.npz \
  --out-dir results_test/geant4-stage1/candidate/bundle --nthread 1
```

Candidate provenance records the manifest identity, channel set, full-origin split and dataset hash. New training writes a separate candidate, never over the frozen operational bundles. The specialist feature builder still selects the fast backend when `--detector-backend` is omitted; this training-interface default does not select the operational reconstruction model. The stored test split (`split=2`) holds out MC origins for classifier evaluation. This Stage 1 diagnostic establishes software and inference-parity evidence, including h85 feature construction against the 26-feature runtime contract; it does not establish physical validation, full channel-mixture coverage, or improvement over the production model. Asymmetry comparisons use the same real-data input cohort and analysis conditions. Previously inspected test origins remain held out from training but are not a newly untouched final physics test.

[Scientific status](status) records the unresolved VIS central-proton topology, extended/shared-domain validation, background efficiencies and correlated inference.
