# Geant4: installazione e avvio

## Geant4 quick start

`03_mc_simulation/geant4` builds the preserved GRAAL geometry, runs diagnostic transport of particles or exported generator truth, and opens a Qt viewer. It needs **Python ≥3.10, CMake ≥3.16, a C++17 compiler, Geant4 ≥11.4 with GDML/Xerces-C and its physics datasets**. Qt 6/OpenGL are needed only for the viewer. The current CMake project also requires CERN ROOT ≥6.30 (Core/RIO/Tree/TreePlayer) for compressed transport output; PyROOT is used for truth generation/export. Load ROOT so `root-config` is on PATH, or set `ROOT_DIR`/`CMAKE_PREFIX_PATH` to its CMake package. No installed Geant4 examples are needed. Tested locally with Geant4 11.4.3 on macOS arm64; Linux and Windows commands below have not been executed here.

From the repository root, after selecting an installation as described below:

```bash
python3 -B 03_mc_simulation/geant4/run.py geometry
python3 -B 03_mc_simulation/geant4/run.py smoke
python3 -B 03_mc_simulation/geant4/run.py view
```

Each command creates a new `results_test/geant4-<mode>-<timestamp>/` directory, builds there, and regenerates GDML from the frozen snapshot. `geometry` checks sampled overlaps; `smoke` transports ten 200 MeV photons toward the BGO and writes `events/transport.root`: compressed event/step/primary/channel/vertex trees, BGO aggregates, material composition, random-engine state and diagnostic metadata. Failed transport retains only `transport.partial.root`; old CSV outputs remain historical evidence. `view` opens the interactive detector. Logs and SHA-256 provenance are in the run directory. Existing output directories are refused; select a new one with `--work-dir results_test/my-new-check`. Once reviewed, remove disposable build/test directories; retain only needed diagnostic evidence.

Use `--geant4-prefix /path/to/install` to select Geant4 explicitly, `--gdml /path/to/geometry.gdml` to reuse a geometry, or `smoke --macro /path/to/run.mac` for another diagnostic. An explicit GDML bypasses conversion/overlap checking. `bash 03_mc_simulation/geant4/view_native.sh [geometry.gdml]` remains available on Unix. Paths with spaces are supported. Batch execution needs no display.

### macOS — external Spack

Install Xcode command-line tools (`xcode-select --install`), CMake, Python and [Spack](https://spack.readthedocs.io/en/latest/getting_started.html). Keep Spack itself and its environments outside the checkout. On this workstation the existing environment was moved, with file hashes verified, to `~/.local/share/graal/spack-macos-qt`; installed packages were preserved:

```bash
export SPACK_BIN="$HOME/Software/spack/bin/spack"  # adjust to your installation
export SPACK_ENV="$HOME/.local/share/graal/spack-macos-qt"
python3 -B 03_mc_simulation/geant4/run.py smoke
python3 -B 03_mc_simulation/geant4/run.py view
```

For a **new** installation, load Spack's shell setup and create an external environment from the portable recipe:

```bash
source /path/to/spack/share/spack/setup-env.sh
spack repo add "$PWD/03_mc_simulation/geant4/spack-repo/spack_repo/graal"
spack env create -d "$HOME/.local/share/graal/spack-macos-qt" 03_mc_simulation/geant4/spack.yaml
spack -e "$HOME/.local/share/graal/spack-macos-qt" install
export SPACK_ENV="$HOME/.local/share/graal/spack-macos-qt"
```

The recipe includes Qt and datasets. Its small package override selects Apple's native OpenGL framework rather than XQuartz, avoiding incompatible Cocoa contexts. The checkout contains only this recipe/package source, not a concretized environment or lockfile. If multiple installations match, set `SPACK_SPEC=/your-installation-hash`, or use `--geant4-prefix`. `Geant4_DIR` and `GEANT4_PREFIX` are also accepted.

### Linux

Use an existing Geant4 11.4 installation with GDML and datasets, or build the [official Geant4 source](https://geant4.web.cern.ch/download/) outside this repository. On Debian/Ubuntu, base build dependencies are `build-essential cmake python3 libxerces-c-dev`; add `qt6-base-dev libgl1-mesa-dev libxmu-dev libxi-dev` for the viewer. For example, after extracting the source into `$HOME/src/geant4-v11.4.3`:

```bash
cmake -S "$HOME/src/geant4-v11.4.3" -B "$HOME/build/geant4" \
  -DCMAKE_INSTALL_PREFIX="$HOME/.local/geant4-11.4.3" \
  -DCMAKE_BUILD_TYPE=Release -DGEANT4_USE_GDML=ON \
  -DGEANT4_INSTALL_DATA=ON -DGEANT4_USE_QT=ON
cmake --build "$HOME/build/geant4" --parallel 4
cmake --install "$HOME/build/geant4"
source "$HOME/.local/geant4-11.4.3/bin/geant4.sh"
export GEANT4_PREFIX="$HOME/.local/geant4-11.4.3"
python3 -B 03_mc_simulation/geant4/run.py smoke
```

For servers, omit Qt packages and set `-DGEANT4_USE_QT=OFF`; `geometry` and `smoke` still work. For `view`, use a graphical session with functioning Qt/OpenGL. `Geant4_DIR` supports installations with a nonstandard CMake package directory, including `lib64`.

### Windows — native PowerShell

Install Python ≥3.10, CMake, Visual Studio 2022 with **Desktop development with C++**, and an x64 Xerces-C build. Use Geant4 11.4.x and dependencies built for the same MSVC architecture/runtime; Qt 6 MSVC is optional. In Developer PowerShell, build the [official source](https://geant4.web.cern.ch/documentation/pipelines/master/ig_html/InstallationGuide/installguide.html), adjusting these paths:

```powershell
cmake -S C:/src/geant4-v11.4.3 -B C:/build/geant4 -A x64 `
  -DCMAKE_INSTALL_PREFIX=C:/Geant4/11.4.3 -DGEANT4_USE_GDML=ON `
  -DGEANT4_INSTALL_DATA=ON -DGEANT4_USE_QT=OFF `
  -DCMAKE_PREFIX_PATH=C:/deps/xerces
cmake --build C:/build/geant4 --config Release --parallel 4
cmake --install C:/build/geant4 --config Release
$env:GEANT4_PREFIX = 'C:/Geant4/11.4.3'
$env:PATH = "C:/Geant4/11.4.3/bin;C:/deps/xerces/bin;$env:PATH"
py -3 -B 03_mc_simulation/geant4/run.py smoke
```

For the viewer, rebuild Geant4 with `-DGEANT4_USE_QT=ON` and `'-DCMAKE_PREFIX_PATH=C:/deps/xerces;C:/Qt/6.x/msvc2022_64'`; add Qt's `bin` to `PATH`, then run `py -3 -B 03_mc_simulation/geant4/run.py view`. The launcher handles `.exe` and `Release/` output directories. Bash/Spack are not required. WSL follows the Linux instructions.

All platforms need datasets from the **same Geant4 release**. Missing-data errors require fixing the installation, not disabling processes: source `geant4.sh` on Unix, or set `GEANT4_DATA_DIR` to the directory containing the installed `G4NDL*`, `G4EMLOW*`, etc. Existing per-dataset `G4…DATA` variables take precedence and must not point to another release. Qt/DLL errors require matching dependency paths; `Geant4_DIR` must contain `Geant4Config.cmake`.

### ROOT truth → Geant4

All nine nominal generators now retain unsmeared beam, proton and photon four-vectors. Existing smeared branches and seeded random streams are preserved. Old background files without truth must be regenerated into a **new diagnostic directory**; the exporter refuses smeared-only input. Existing signal truth is accepted when its generator metadata is valid.

With ROOT/PyROOT loaded and this checkout installed (`python3 -m pip install -e . --no-deps` after the normal setup), generate ten signal events and export them on macOS/Linux:

```bash
mkdir -p results_test/g4-example
root -l -b -q '03_mc_simulation/generators/generate_eta_pi0_dataset.C(10,1.10,1.50,"results_test/g4-example/eta_pi0_mc.root",71)'
python3 -B 03_mc_simulation/geant4/export_truth.py results_test/g4-example/eta_pi0_mc.root results_test/g4-example/truth --max-events 10
python3 -B 03_mc_simulation/geant4/run.py replay --truth-dir results_test/g4-example/truth --period 1998_uv --seed 72 --work-dir results_test/g4-example/transport
```

Choose a fresh example directory on reruns: export/transport refuse existing output directories, while the ROOT generator itself can overwrite its output file. Substitute another `generate_<channel>_dataset.C` and `<channel>_mc.root` for backgrounds. `--channel` allows a nonstandard ROOT filename. Export defaults to at most ten events, checks generator metadata, on-shell four-vectors and four-momentum conservation, and never applies detector smearing.

ROOT replay defaults to **one job with all available CPU threads** (`--threads auto`),
requiring a multithread-capable Geant4 installation. Use `--threads N` to limit
workers, or `--threads serial` for the historical sequential random stream.
With `--period`, omit `--seed` to draw a seed from OS entropy and save it before
execution; supply `--seed N` to reproduce a declared run. Campaign stage seeds
are drawn once and frozen in their manifest.
The launcher rejects a concurrent transport job. MT output retains source event
order and cylinder context; its random stream is separately identified. GPS and
legacy HEPEvt remain serial. See [execution policy](03-monte-carlo-simulation#exclusive-truth-replay)
for lock scope, platform limits and provenance.

Windows uses the same local export/replay workflow with compatible ROOT/PyROOT and access to the original generator ROOT:

```powershell
py -3 -B 03_mc_simulation/geant4/run.py replay --truth-dir C:/inputs/truth --period 1998_uv --seed 72 --work-dir results_test/g4-replay-windows
```

Hydrogen replay uses optimized atomic production cuts by default. To reproduce historical hydrogen simulations, pass `--atomic-cuts reference`. [Geant4 transport settings](geant4-hits)

New exports use **`truth.root` schema 2**: unsmeared final-state particles plus event/source-entry, incident energy and unit-weight ledger. No new CSV or HEPEvt files are needed. `run.py` validates the original generator identity and exact vectors, then rechecks source stability after transport. Native `--root-events` checks ROOT structure, kinematics and consumed-file identity; use the Python launcher for complete generator-provenance validation. Schema-1 HEPEvt/CSV inputs remain readable for historical compatibility (`--format hepevt` requests an explicit legacy export).

ROOT replay requires `--period` and `--seed`; free-proton truth requires a hydrogen period such as `1998_uv`. Conditions supply sampled vertices; the beam is an incident-response input, not an extra transported particle. `events/transport.root` retains all events, sensitive steps, primaries and metadata. `beam_ledger.py` binds incident energy and generation weights to the actual transported ROOT, then tagger response and the measured h70 bridge feed the common PID/selection. The 128-event reaction pilot reached 32 h70 / 32 h80 and 0 h85; both reconstruction outputs were correctly empty, so no BDT event was scored. See [current reconstruction evidence](geant4-reconstruction). Weights remain unweighted-generation units with no flux, cross-section or branching-ratio normalization; polarization is not modeled.

### Physics and the ROOT replacement boundary

The diagnostic uses **FTFP_BERT_HP + electromagnetic option4 (`FTFP_BERT_HP_EMZ`)**, with 0.1 mm γ/e⁻/e⁺ production range cuts and zero proton range cut. This is an accuracy-oriented starting point for photon calorimetry and secondary neutron transport, not a demonstrated universally “most accurate” choice. Range cuts are secondary-production thresholds, not track-length or detector thresholds. Cut convergence and physics-model comparisons remain required.

**Do not replace the current ROOT-generated analysis samples yet.** The ROOT → Geant4 diagnostic bridge works for signal and backgrounds; production still needs period-specific geometry/material validation, beam/vertex/polarization and normalization, calibrated response, trigger, digitization and analysis event format. The frozen geometry has a **deuterium** target, while the generators describe a free proton. Runtime material interpretation is explicit and diagnostic; the original snapshot remains unchanged. ROOT remains useful for generation and I/O, with Geant4 supplying transport. See [material policy, verification and migration requirements](03-monte-carlo-simulation).
