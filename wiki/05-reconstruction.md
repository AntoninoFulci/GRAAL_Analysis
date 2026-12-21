# Stage 05: pairing and missing mass

[Reconstruction core](https://github.com/AntoninoFulci/GRAAL_Analysis/blob/main/05_reconstruction/core) owns candidate and selection logic; [runtime](https://github.com/AntoninoFulci/GRAAL_Analysis/blob/main/05_reconstruction/runtime) owns ROOT I/O and BDT adaptation. The BDT path applies the Stage-1 gate, then defaults to [Stage-2 pairing](stage2-pairing.md): geometry23 ranker for UV within 1.10–1.50 GeV and mass2 classifier for VIS within 0.9313–1.10 GeV. Compatible Geant4 and SpazioFasi Stage-1 gates are accepted; transfers away from the benchmark gate are recorded as unmeasured. `--pairing-method chi2` restores that pairing explicitly; the physical χ² and missing-mass cuts remain unchanged.

For four photons there are three disjoint pair partitions and two η/π⁰ assignments. Minimize the sum of the two squared mass pulls. Current defaults retain relative mass resolution 0.08, χ² < 10, the meson-energy guard and recoil missing-mass window ±0.06 GeV around the proton mass. Reconstruction uses the first four photons when adapting a broader input; the current stage 02 contract selects exactly four.

Supported entry points are `reconstruct_eta_pi0_chi2.py`, `reconstruct_eta_pi0_bdt.py`, `reconstruct_eta_pi0_bdt_sideband.py`, `prepare_signal_mc_selected.py`, and `reconstruct_2pi0.py` under [05_reconstruction](https://github.com/AntoninoFulci/GRAAL_Analysis/blob/main/05_reconstruction). Use each script's `--help` for its declared inputs and outputs.

The operational BDT default is the frozen SpazioFasi+Geant4 model, selected separately for UV and VIS. The historical SpazioFasi model remains an explicit alternative. The direct BDT CLI uses `--profile uv|vis` and `--bdt-variant geant4|phase-space` (`geant4` by default); `--model-dir` explicitly overrides the registered bundle. For example, with an existing selected UV input:

```bash
python 05_reconstruction/reconstruct_eta_pi0_bdt.py \
  --input-dir data/external/selected/uv \
  --output-file results/nuova-campagna/reco_eta_pi0_bdt.root \
  --profile uv
```

Add `--bdt-variant phase-space` to use the alternative. Model lookup uses results/_cache/bdt_models/ (local evidence: `results/_cache/bdt_models`) under `geant4/<profile>` or `phase_space/<profile>`. Missing or incompatible models fail validation; no training or silent fallback follows. Feature order, energy-domain checks and saved automatic thresholds remain enforced. [Stage 04](04-bdt-training.md#operational-default--25-november-2026) records bundle domains, thresholds and scientific limits.

Named Stage-1 lookup applies to a source checkout or editable installation. For direct reconstruction from an installed wheel, pass the absolute checkout bundle path with `--model-dir`. The pipeline launcher resolves its checkout through `--repo-root`. A named Stage-1 path resolves Stage 2 from the profile sibling `bdt_models/stage2/default-20261201/{uv|vis}/selected-model`. With a custom Stage-1 path, use `--stage2-model-dir` to select the intended release. Without that option, direct reconstruction looks for the profile default relative to the installed code. Missing or incompatible releases stop reconstruction.

Products carry raw four-vectors, inclusive run/state cutflow, and reconstruction provenance `schema=2`, `selection_algorithm="pairing_missing_mass"`. Stage 08 exposes samples `raw` and `raw_bdt`. Historical reconstructed files with incompatible selection provenance are rejected by certified consumers even if they contain raw branches. Preserve those historical files; produce a new campaign from inputs when a compatible comparison is needed.
