# Stage 02: event selection

[select_events.py](https://github.com/AntoninoFulci/GRAAL_Analysis/blob/main/02_event_selector/select_events.py) selects `h80` into `h85`, retaining input branches and publishing output atomically. It requires exactly four central photons, exactly one identified proton, and zero identified pion candidates. Proton/vector cardinalities are checked before indexing.

| Proton angle | Required forward charged tracks |
| --- | --- |
| θ < 25° | Exactly 1 |
| θ ≥ 25° | Exactly 0 |

The selection compares angles in radians. Proton and pion PID cuts are assumed disjoint; a veto on identified pions does not certify the absence of unidentified charges. Required branch failures are explicit.

```bash
python -m event_selector.select_events --help
```

Output goes to the campaign artifact root or production cache; input h80 remains immutable. The 23 October central-proton study demonstrated recovery in the selector, while VIS BDT acceptance of this topology remains an [open validation](status).

## Optional fourth photon in UV ηπ⁰ events

A converted photon can leave energy in the barrel and still form a BGO cluster. The optional selector tests a single type 13, 14 or 17 association when a measured forward proton and exactly three type 11 photons predict a missing photon. It uses the BGO cluster energy and direction, including for type 14 where the cylinder also supplied a direction. It preserves the original h70 association and any PID decision on the probe.

Run the selector for one h70 source against its ordinary h80 with embedded preanalysis provenance. A merged h80 is supported. The UV beam window is 1.10–1.50 GeV. The MC h70 must contain the measured BGO directions. An older h70 without them can be re-exported if its central reconstruction retained them.

```sh
python3 -m event_selector.recover_barrel_photons \
  --raw /path/to/run1321.root --h80 /path/to/pre_analisi_1998_uv.root \
  --model-dir data_test/geant4_stage1_inputs/baseline_uv_093_150 \
  --output-dir /path/to/new/probe-directory
```

The new directory contains `probes.csv.gz` with one row per positive prediction and `manifest.json` with input and model identities, cuts and counts. With a model supplied, take the rows where **both `eta_only` and `pass_bdt` are true** to count additional exclusive ηπ⁰ candidates. Join to nominal candidates by the raw source and its zero-based entry. Without a model, only the kinematic decisions are written.

Agreement requires |E_miss − |p_miss|| < 100 MeV in units with c = 1, an opening angle < 15°, and |E_BGO − E_miss| < 100 MeV. The exclusive category requires recoil within 60 MeV of the proton mass, a pairing within 60 MeV of η and 25 MeV of π⁰, and excludes events that also admit two π⁰. Standard χ² and BDT decisions use the measured four-vectors. In two UV runs and nine MC samples these decisions were checked event by event against an independent reconstruction through h85. Study and limitations (local evidence: `results_test/barrel-genealogia-20261123/rapporto.md`) · Event-level checks (local evidence: `results_test/barrel-genealogia-20261123/verifica-recupero-opzionale/parita-11-prodotti.json`)
