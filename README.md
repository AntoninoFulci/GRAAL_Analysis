# GRAAL Analysis

Analysis of γp → pηπ⁰ with η, π⁰ → γγ. The pipeline defaults to a Stage-1 BDT gate followed by [Stage-2 photon pairing for UV and VIS](wiki/stage2-pairing.md), then extracts beam asymmetry from measured calibrated flux. Compatible Geant4 and SpazioFasi Stage-1 gates are supported. χ² pairing and an ungated χ² reference branch remain explicit comparison options; physical χ² and missing-mass cuts remain shared. [Asymmetry extraction](wiki/08-observable-extraction.md) requires valid POL1/POL2 exposures; calibrated BREM is an independent optional control. This policy does not establish cross-section eligibility or normalization. Stage 09 theory was retired on 26 October 2026; see the [restart boundary](wiki/09-theory.md).

The [GitHub Wiki](https://github.com/AntoninoFulci/GRAAL_Analysis/wiki) is the current technical guide; its [source index](wiki/Home.md) is versioned here. Start with [setup](wiki/getting-started.md), [workflow](wiki/workflow.md), [commands](wiki/commands-and-configuration.md), and [scientific status](wiki/status.md).

**Per riprendere il lavoro con l’IA**, parti dalla [guida per chi collabora](wiki/lavorare-con-ia.md). Trovi gli [appunti originali](docs/reference/analysis-notes.md), le [verifiche sulle sistematiche](docs/reference/research/2026-12-14-sistematiche.md) e le [note su articolo, BDT e run 1508](docs/reference/research/2026-12-21-metodo.md).

The [analysis portal guide](wiki/analysis-portal.md) covers exporting completed campaigns into a searchable plot gallery with provenance, documentation and a GitHub Pages deployment workflow. Historical reports remain explicitly labelled; publication never reruns the analysis.

Use Python ≥3.10 compatible with CERN ROOT/PyROOT. Load ROOT, then:

```bash
./scripts/setup.sh --mode local
source .venv/bin/activate
python scripts/run_pipeline.py --help
```

For a farm use `--mode farm --python /path/to/pyroot-compatible-python --raw-target /farm/path/graal_data`. Setup validates imports and input links. See the wiki for user-site installation and wheel checkout requirements.

```bash
python scripts/run_pipeline.py --mode test_data
python scripts/run_pipeline.py --mode production --output-dir results/my-campaign
python scripts/run_pipeline.py config/pipeline.yaml --output-dir results/my-campaign
```

The [default YAML](config/pipeline.yaml) uses frozen **BDT-SpazioFasi+Geant4** bundles for UV/VIS, with Monte Carlo generation and BDT training disabled. The CLI without a YAML uses the same structured defaults. Use [the alternative YAML](config/pipeline_phase_space.yaml) for the frozen **BDT-SpazioFasi** reference. Neither choice starts new training. Bundle domains, saved automatic thresholds and remaining scientific work are documented in [stage 04](wiki/04-bdt-training.md#operational-default--25-november-2026). See the complete [stage configuration guide](wiki/pipeline-configuration.md); explicit legacy flat YAML remains supported.

These commands run scientific campaigns after preflight and confirmation. Restore missing local inputs first; see [availability after cleanup](wiki/data-and-artifacts.md#local-availability-after-cleanup). Their UV and VIS extractions include the reproducible [core-versus-tail candle test](wiki/core-tail-candle-test.md) using the 50% probability ellipse of a fitted raw-mass Gaussian (fit window `±0.05 GeV`, observed counts need not be equal). Best binning is enabled by default and chooses 8/12/16 azimuth bins per ratio point; `--no-best-binning` restores fixed `--phi-bins 8|12|16` (default 12, centered at zero). [Finite-bin correction](wiki/finite-bin-correction.md) applies only to the ratio estimator. The reduced UV+VIS input is diagnostic, not a normalized production dataset. Optional flux recovery remains experimental.

| Path | Contents |
| --- | --- |
| `00_common/`–`08_observable_extraction/` | Shared contracts and numbered analysis components |
| `graal_workflow/`, `scripts/`, `plots/` | Orchestration, entry points and output rendering |
| `config/`, `config/support/` | YAML di lancio; catalogo run, esclusioni e riferimenti verificati agli input |
| `data/`, `data_test/` | Production inputs, local raw/h80 test sources and reserved reduced-cohort path |
| `results/`, `results/_cache/` | Production campaigns and validated reusable products |
| `results_test/` | Tests, diagnostics, reports and explicit temporary/build roots |
| `wiki/` | Current technical documentation |
| `docs/reference_papers/`, `docs/papers_to_publish/`, `docs/plans/`, `docs/reference/` | Original papers, manuscripts, active plans and scientific evidence |

See [maintenance and tests](wiki/maintenance.md) for isolated verification commands and wiki synchronization. Scientific sources and historical results retain their provenance; software tests do not establish detector acceptance, theory convergence or a complete uncertainty budget.

See [Geant4 setup](wiki/geant4-setup.md) for platform-specific installation, transport and reconstruction commands. [Current work](wiki/status.md) distinguishes completed software from unresolved scientific qualification.
