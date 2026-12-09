# Scientific status and open work

Updated **9 December 2026**, from retained campaign reports. This page separates completed software from unresolved scientific qualification. It does not poll the farm or authorize new jobs. Earlier observations, exact counts and evidence links remain in the [dated validation history](validation-history).

## Current position

| Area | Completed or adopted | Remaining boundary |
| --- | --- | --- |
| Stage 1 and Stage 2 | Frozen SpazioFasi+Geant4 event gates and Stage-2 photon pairing are the UV/VIS defaults. Alternative Stage-1 and χ² branches remain explicit comparisons. | Independent physical response, background, period transfer and coverage remain unqualified. See [training](04-bdt-training) and [pairing](stage2-pairing). |
| Charged PID | Thirty-three fits completed; six model families evaluated. Full-1998 reconstruction/asymmetries and all acquisition pilots completed by the dated 9 December report. | Primary species-calibration gates failed. The separately frozen argmax comparison is exploratory. Full 1999 UV was running at the last observation; this is not live queue state. See [model comparison](pid-model-comparison). |
| Measured flux | Domain sidecar and Stage-2 consumption verified; 108 UV exposure keys recovered, adding 27 selected UV rows in the diagnostic. VIS unchanged. | Physical energy/polarization scale, cross-fit covariance, production adoption and T6/T7 remain open. The 2001 pilot is legacy h80 evidence, not a Stage-2 event-gain measurement. See [flux recovery](flux-energy-recovery). |
| Post-BDT asymmetries | Final bounded diagnostic acceptance passed 322 software checks; response decomposition received independent review. | Final physical inference remains unqualified: background, relative V/H acceptance, period response, physical population and total nuisance covariance are unidentified. See [qualification](asimmetrie-closure-e-qualificazione). |
| Geant4 and FLUKA | Current Geant4 chain, portable response/PID references, FLUKA adapters and bounded comparisons delivered. | Development cohorts and UV1321 response do not qualify physical efficiencies, absolute luminosity or cross sections. See [Geant4 validation](geant4-validation) and [FLUKA tests](fluka-manual-tests). |
| Theory | The separately authorized Fix-2010 source/ingredient investigation is preserved. | G0 remains incomplete; amplitudes and predictions are not implemented. Retired Stage 09 stays inactive in the experimental pipeline. See [Fix inputs](theory-fix-inputs) and [restart boundary](09-theory). |

## Active scientific work

Eleven plans remain operational or preserve an unresolved scientific specification. Dated approvals/checklists in them are historical context; this maintenance pass does not launch, resume or change their campaigns.

| Work | Open requirement and owning plan |
| --- | --- |
| Current PID comparison campaign | Continue only under frozen controls; preserve failed primary calibration and exploratory status. [Completed-models campaign](../docs/plans/2026-12-02-pid-completed-models.md). |
| Independently qualified PID | Obtain independent species controls and close M2/M3; technical truth provenance and weak-role agreement do not establish purity. [Label qualification](../docs/plans/2026-11-13-pid-label-qualification-design.md), [end-to-end scope](../docs/plans/2026-11-19-pid-end-to-end.md). |
| Joint response/background model | Full numerical gates, synthetic recovery, identifiability and independent species qualification remain unresolved. [Scientific design](../docs/plans/2026-11-17-pid-joint-response-background-design.md), [implementation gates](../docs/plans/2026-11-17-pid-joint-response-background-implementation.md). |
| Flux recovery and adoption | Preserve measured controls, physical scale requirements, total covariance and T6/T7. Hybrid ML recovery is not qualified. [Original protocol](../docs/plans/2026-11-10-flux-recovery-design.md), [validation](../docs/plans/2026-12-01-flux-recovery-validation.md). |
| Physical post-BDT inference | Qualify residual background, V/H acceptance, response/migrations, physical population, shared-event covariance and total uncertainty, including core/tail studies. The chosen target is true-bin Σ weighted by the unpolarized population; `min(0.05, 0.25*s_event)` residual bias and prospective coverage remain requirements, not achieved precision. [Physical-validation plan](../docs/plans/2026-12-01-post-bdt-physics-validation.md). |
| Efficiencies and cross sections | Qualify independent MC, period geometry/target and response, missing background channels, central-topology generalization, absolute luminosity and signal/background yields. Keep UV1998 and VIS1999 distinct. [Efficiency plan](../docs/plans/2026-12-01-geant4-efficienze-sezioni-urto.md). |
| Conditional response optimization | Scheduling integration is complete. Tasks 3/4 (cost attribution, repeated work, event parallelism) remain deferred until measured need and preserved physics/reproducibility justify them. [Performance plan](../docs/plans/2026-11-16-geant4-response-performance.md). |
| Fix-2010 ingredients | Resolve amplitudes, endpoint/normalization and bibliography conventions before calculations; authorized laboratory domain is 1.0–1.4 GeV. No automatic fit or Stage-08 coupling. [Theory plan](../docs/plans/2026-11-06-fix2010-model-implementation.md). |

## Preservation and interpretation

Raw inputs, period cuts, the ordered 26-feature schema, immutable reduced cohort, manifests, models, geometry snapshots, original papers and historical results retain their contracts. Local input availability is documented separately in [data and artifacts](data-and-artifacts); missing inputs are not replaced with synthetic or differently normalized samples.

Nineteen completed/superseded plans were retired on 9 December after their original contents were preserved in Git. The [retirement registry](../docs/reference/retired-plans-20261209.json) records exact paths, SHA-256 values and the retrieval commit. [Maintenance](maintenance) describes verification and temporary-artifact lifecycle. Dated diagnostics and passing tests do not imply a qualified physical release.
