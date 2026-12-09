# FLUKA geometry

For the one-command eta-pi0 source replay, ROOT output, audit and diagnostic plots, see [manual FLUKA tests](fluka-manual-tests.md). This runs the transport chain; digitization and reconstruction remain separate.

The period GDML is the source of detector geometry. The [converter](../03_mc_simulation/fluka/geometry/convert_geometry.py) emits native FLUKA combinatorial geometry while retaining the Geant4 effective-material report and sensitive-channel inventory. Physics settings and detector geometry have separate validation scopes.

## 23 November: one UV/VIS input and explicit physics (current)

Open [inputs/graal.inp](../03_mc_simulation/fluka/inputs/graal.inp). This is the single maintained, self-contained executable input; UV/VIS geometry fragments and provenance remain under their period directories for regeneration. The preceding complete period inputs are preserved in the unified campaign baseline (local evidence: `results_test/fluka_unified_20261123/baseline`), with relocation hashes and historical validation links.

The working input and [Flair project](../03_mc_simulation/fluka/inputs/graal.flair) were subsequently saved in Flair. Cleanup preserved both files byte-for-byte. The exact previously validated input, generation sidecar and publication manifest now live in verified-input (local evidence: `results_test/fluka_unified_20261123/verified-input`); the historical candidate link resolves there. The current manifest distinguishes the edited working input from that verified hash. Validation evidence applies to the preserved bytes, not automatically to later saves.

The cleanup record (local evidence: `results_test/fluka_unified_20261123/cleanup-20261123.json`) lists 41 discarded intermediate files and 18 identical snapshot copies replaced with relative links, reclaiming 10,498,410 file bytes. Final test logs, failure evidence, transport reference outputs and unified native physics outputs remain; discarded diagnostic inputs can be reconstructed from preserved bundles and runners. Maintained source, tests, regeneration products and all historical links were checked unchanged or resolving after cleanup.

The first line selects the period:

```text
*#define VIS
```

Leave it commented for **UV**. Remove the leading `*` for **VIS** (`#define VIS`). FLUKA's internal preprocessor evaluates `#if VIS` by whether VIS is defined; `#define VIS 0` still selects VIS. The same directives work directly with `rfluka` and in Flair. Flair's Run Define list can select VIS for a separate run; UV must leave VIS undefined. There is no external preprocessor or runtime include dependency. See the native preprocessor checks (local evidence: `results_test/fluka_unified_20261123/preprocessor-results.json`).

Only the 80 differing body records and the target-centred BEAMPOS use conditional branches. Common geometry, regions, materials, physics and run controls appear once. This preserves even the tiny floating-point differences between the exported periods instead of rounding them away. The source fragments, region maps and material provenance remain unchanged.

The shared physics block retains `DEFAULTS PRECISIO`, adds `PHOTONUC,1,,,3,@LASTMAT,1` for analogue real-photon nuclear interactions at all available energies in all real materials, and explicitly enables atomic fluorescence with `EMFFLUO,1,3,@LASTMAT,1`. Fluorescence was already enabled by PRECISIO; photonuclear interactions were not. No new transport/production cutoff or biasing is introduced. The installed FLUKA 4-5.2 manual and actual initialized cutoffs are documented in the physics assessment (local evidence: `results_test/fluka_unified_20261123/physics.md`).

The input remains a bounded diagnostic: 100 monoenergetic 1 GeV photons along +z, starting at the selected target centre. The experimental source spectrum, polarization, exclusive-event generator and detector ROOT scoring are separate from these transport settings. The legacy single-period/replay assembler APIs retain their earlier physics contract; the new shared cards belong to the unified photon input.

Regenerate from the maintained fragments into a fresh output path:

```sh
python3 -B 03_mc_simulation/fluka/geometry/assemble_input.py \
  03_mc_simulation/fluka/inputs/uv/geometry.inc NEW_OUTPUT.inp \
  --vis-geometry 03_mc_simulation/fluka/inputs/vis/geometry.inc
```

Both branches were checked with native Flair selection and direct FLUKA transport plus a target DEBUG mesh. The regression suite now contains 113 tests. Exact hashes and bounded validation evidence are recorded in the [manifest](../03_mc_simulation/fluka/inputs/manifest.json) and campaign (local evidence: `results_test/fluka_unified_20261123`).

## 23 November: CASC lead/Mylar contacts (preceding geometry revision)

The errors reported around `R0702`, `B070901` and `B071001` were reproduced as positive-volume Pb/Mylar overlaps. `R0702` is the first PLOM plate of CASC module 1; the two named bodies are GMMR layers 5/6 around PLOM3 (`R0704`). The same defect occurs at all six contacts in each of 16 modules: **96 overlaps per period**, approximately 0.0373 nm at PLOM1 and 1.9744 nm at PLOM2/3. The original [lagcalo.F](../docs/reference/fortran/prog/laggen/src/lagcalo.F) defines contacting layers; independently rounded single-precision placements and dimensions in the GDML break those contacts. Source diagnosis (local evidence: `results_test/fluka_casc_20261123/structure/source-diagnosis.md`)

The native converter now anchors each Mylar inner face exactly to its corresponding lead face, translating only the 96 Mylar RPP bodies along z while preserving their exported thickness. No extra body or region is introduced. Lead, CASC outer envelopes, channel IDs, region expressions, material assignments and all other body records remain unchanged. Moving each Mylar outer face also changes the sensitive CASC scintillator complement in the corresponding nanometre slab; this is recorded explicitly in `geometry.json` under `casc_interfaces`. Raw and working GDML remain unchanged. Guards reject changed source topology, placement pattern, dimensions, materials or sensitive identities before modifying any body.

Validation of this revision:

- 102 regression tests (local evidence: `results_test/fluka_casc_20261123/tests-final.log`) pass, including all contacts, preserved thickness, outer scintillator complements, idempotence and unsupported-input rejection.
- Independent audit checks **576 points per period** against all regions: the 96 former double memberships become unique; inner/outer offset points also remain unique. It compares all other body records, maps, material assignments and region expressions. UV (local evidence: `results_test/fluka_casc_20261123/structure/candidate-audit-uv.json`) · VIS (local evidence: `results_test/fluka_casc_20261123/structure/candidate-audit-vis.json`) · Implementation review (local evidence: `results_test/fluka_casc_20261123/structure/review.md`)
- Native FLUKA DEBUG reaches its 20-error cap in each of the three old UV overlap slabs. The same three meshes report **zero errors in both corrected periods**. Complete-input and local CASC transport controls also finish normally: ten runs total, each with 100 photons and no geometry errors or GEOFAR messages. Before (local evidence: `results_test/fluka_casc_20261123/native-baseline.log`) · After (local evidence: `results_test/fluka_casc_20261123/native-checks.log`)
- Native Flair targeted UV views change **34/8/21/21 → 0/0/0/0**; VIS XZ changes **34 → 0**, and its three additional targeted sections also return zero. Full-width XZ sections through all 16 modules return zero for both periods: ten candidate projections, normal cleanup and exit 0. Native assessment (local evidence: `results_test/fluka_casc_20261123/flair/native-assessment.md`)

The inventory stays **3,424 bodies and 859 regions**, with 592 sensitive placements including 480 BGO crystals. General, PRECISIO physics, photon-source and run-control cards remain present. This closes the reported CASC geometry defect; physics optimization remains separate. Published hashes are in the [input manifest](../03_mc_simulation/fluka/inputs/manifest.json). The previous bundles (local evidence: `results_test/fluka_casc_20261123/baseline`) are retained because the preceding campaign's historical validation links now resolve to them; relocation hashes (local evidence: `results_test/fluka_casc_20261123/baseline/relocation-hashes.json`) preserve their identity. Compact diagnostic evidence and reproduction scripts remain in this campaign (local evidence: `results_test/fluka_casc_20261123`); staged dependencies and disposable caches are removed after checks.

## 23 November: planar chamber interfaces and shared axial cutters (preceding revision)

The remaining downstream error was reproduced in native Flair on both periods: 20 multiple-region errors in XZ at y=0, x=[−62,62], z=[130,138] cm. PLG2 gas and each PLF2 foil overlapped by approximately 57.37 nm. PLG1 had two corresponding 18.92 nm gaps, occupied by the surrounding region. These discrepancies already exist in the exported GDML. The original [lagplch.F](../docs/reference/fortran/prog/laggen/src/lagplch.F) explicitly defines contacting gas/foil faces: gas half-length 1 cm, foil half-length .0035 cm, foil centres at ZP ±1.0035 cm.

The converter now reconstructs only these four source-proven contacts. Gas positions, sensitive daughters and exported foil thicknesses stay fixed; foil centres move within bounds derived from the original single-precision export. The working GDML records those shifts; the original GDML and Fortran remain untouched. Native foil/gas regions use the same plane with opposite signs, including mother complements. Both inner and outer foil faces move consistently with the preserved thickness. Unsupported dimensions, topology, orientation or larger discrepancies are rejected. Each bundle's geometry provenance records source hashes, shifts, bounds and shared faces.

Following the official manual and training review (local evidence: `results_test/fluka_geometry_20261123/documentation.md`), all 91 remaining RCC and 32 TRC per period now use infinite analytic radial bodies and explicit axial cutters. Equal surfaces are shared exactly; nearby unrelated coordinates are not snapped. A negative finite-body operand remains the complement of its complete radial-and-cap intersection. Real BGO twists remain QUA. The resulting inventory is **3,424 bodies: 226 RPP, 2,090 PLA, 926 QUA, 54 ZCC and 128 XYP; zero RCC/TRC/BOX/ARB**. Explicit cutters increase body count relative to 20 November; this repair targets interface correctness, not a claimed count or speed reduction. The 859 region identities remain necessary for the existing detector/material and scoring mapping.

Validation on that revision's exact input hashes, now preserved in the CASC baseline:

- 94 regression tests (local evidence: `results_test/fluka_geometry_20261123/tests-final.log`) pass, covering interface guards, signed aliases, parent complements and axial primitive equivalence.
- Native Flair's original downstream view changes **20→0 errors for each period**. Expanded XZ at y=20, orthogonal YZ at x=20 and XY inside the former overlap also report zero: eight completed downstream projections, all process exits 0. Native assessment (local evidence: `results_test/fluka_geometry_20261123/flair/native-assessment.md`)
- Native FLUKA DEBUG reproduces 20 errors at its configured cap in each old UV overlap slab. Both repaired slabs and a displaced full-extent 41×17×79-interval mesh report zero geometry errors for each period. The unchanged full input and each debugger variant complete 100 photon histories normally, with no GEOFAR recovery messages. Bounded native checks (local evidence: `results_test/fluka_geometry_20261123/native-checks.log`)
- Independent comparison checks 5,564 points per period: one region everywhere, only 24 expected changes across the eight moved inner/outer slabs. Region maps, effective-material reports and assignments remain identical. UV comparison (local evidence: `results_test/fluka_geometry_20261123/structure/candidate-comparison-uv.json`) · VIS comparison (local evidence: `results_test/fluka_geometry_20261123/structure/candidate-comparison-vis.json`)
- All **72,516 archived off-surface probes per period** have single membership matching their archived native identity, including the crystal-orientation probes. Exact surfaces retain two double classifications in UV and one in VIS at numerical precision; these are reported separately. UV membership (local evidence: `results_test/fluka_geometry_20261123/structure/archived-audit-uv-candidate.json`) · VIS membership (local evidence: `results_test/fluka_geometry_20261123/structure/archived-audit-vis-candidate.json`)

Flair still emits touching/coincident-body warnings, including near-equal axial caps and NID planes. Body warnings alone are not region overlaps; neither finite sampling nor these completed views proves global separation. Broad BGO and full-extent baseline projections and the candidate's optional NID-oblique projection exceeded the 115-second diagnostic limit and have no verdict. No viewer speedup or physics qualification is claimed. The previous harness's exit 139 was independently traced to an unexposed native/Tk viewer; the new harness initializes and destroys it normally without patching installed Flair.

The preserved 20 November bundles (local evidence: `results_test/fluka_geometry_20261123/baseline`) now back historical validation links; relocation hashes (local evidence: `results_test/fluka_geometry_20261123/baseline/relocation-hashes.json`) preserve their identity. Dated evidence and reproducible diagnostic scripts are retained under this campaign (local evidence: `results_test/fluka_geometry_20261123`); disposable dependencies and caches are removed after verification. Physics optimization, broad acceptance validation and measured viewport optimization remain open work.

## Maintained FLUKA layout

Working components are grouped under [03_mc_simulation/fluka](https://github.com/AntoninoFulci/GRAAL_Analysis/tree/main/03_mc_simulation/fluka):

| Location | Contents |
| --- | --- |
| [inputs/graal.inp](../03_mc_simulation/fluka/inputs/graal.inp) | Single complete input, UV default and VIS preprocessor branch, shared physics/run cards |
| [inputs/uv](https://github.com/AntoninoFulci/GRAAL_Analysis/tree/main/03_mc_simulation/fluka/inputs/uv) | UV regeneration fragment, region map, materials, normalized GDML and provenance |
| [inputs/vis](https://github.com/AntoninoFulci/GRAAL_Analysis/tree/main/03_mc_simulation/fluka/inputs/vis) | Matching VIS regeneration products |
| [geometry](https://github.com/AntoninoFulci/GRAAL_Analysis/tree/main/03_mc_simulation/fluka/geometry) | Native converter, complete-input assembler and headless import wrapper |
| [source](https://github.com/AntoninoFulci/GRAAL_Analysis/tree/main/03_mc_simulation/fluka/source) | Primary export and native Fortran SOURCE routine |
| [bridge](https://github.com/AntoninoFulci/GRAAL_Analysis/tree/main/03_mc_simulation/fluka/bridge) | Existing scoring, ROOT translation, bridge check and build script |
| [tests](https://github.com/AntoninoFulci/GRAAL_Analysis/tree/main/03_mc_simulation/fluka/tests) | 87 geometry/interface and 26 input-assembly regression cases |
| [validation](https://github.com/AntoninoFulci/GRAAL_Analysis/tree/main/03_mc_simulation/fluka/validation) | Native GEOREG probe source and links to dated validation campaigns |

The input products were moved here at the user's explicit request. The current main input is `graal.inp`; each period's `geometry.inc` is a reusable geometry/material fragment. The rest of the repository's input/output placement policy is unchanged.

The initial [relocation manifest](../03_mc_simulation/fluka/relocation-manifest.json) records old/new paths and hashes. All ten bundle files were byte-identical immediately after relocation. The later complete-input/plane-sharing revision is pinned by the [current input manifest](../03_mc_simulation/fluka/inputs/manifest.json); earlier evidence paths now resolve to preserved pre-correction bundles. Relative links preserve old campaign input paths and central pytest discovery. Historical helper/probe originals remain preserved; their maintained copies are byte-identical. Only the relocated test's converter import path changed. Evidence, logs and diagnostic scripts stay under `results_test/`, accessible through validation/2026-11-20 (local evidence: `results_test/fluka_native_20261120`). Those scripts retain their dated local environment assumptions; no new portable runner is implied. Documentation remains in this wiki, with no additional project README.

Post-relocation checks: all 26 focused tests passed from their canonical path, central pytest discovery still collected 26 cases, and Flair parsed both moved decks through the compatibility links. All relocation hashes and documentation links passed. Layout verification (local evidence: `results_test/fluka_layout_20261120/verification.json`) · Test log (local evidence: `results_test/fluka_layout_20261120/focused.log`) · Flair parser log (local evidence: `results_test/fluka_layout_20261120/flair-parser.log`)

## Complete inputs

Open the [unified input](../03_mc_simulation/fluka/inputs/graal.inp) in Flair. It contains `TITLE`, `FREE`, `DEFAULTS PRECISIO`, `BEAM`, period-selected `BEAMPOS`, geometry/material assignments, `PHOTONUC`, `EMFFLUO`, `RANDOMIZ`, `START 100` and `STOP`.

The declared diagnostic is 100 monoenergetic 1 GeV/c photons along +z, starting at that period's target centre. It exercises geometry/transport and writes standard FLUKA diagnostics. It is not the experiment's exclusive-event sample and does not produce detector ROOT scoring. The current photonuclear activation is described above; the 20 November assembly report (local evidence: `results_test/fluka_complete_20261120/assembly-report.md`) describes the preceding PRECISIO-only inputs.

The [assembler](../03_mc_simulation/fluka/geometry/assemble_input.py) also supports explicit `--mode replay --histories N --primaries PATH/graal_primaries.dat --executable PATH/graal_fluka`. This retains the existing SOURCE and ROOT-bridge callbacks and records their dependencies. The pinned executable must contain those routines and the primary file must supply the requested origins; the assembler does not validate their physics or content. Assemble replay from `geometry.inc`, never from the already complete `geometry.inp`.

## Native representation

The November 2026 source has tubes, cones, boxes, BGO `arb8`, square frames, unions and subtractions, with no tessellated solids. Polygonal surfaces drawn by a viewer do not imply a tessellated transport geometry.

The 20 November update simplifies the analytic representation:

- Coplanar BGO sides use oriented `PLA`; genuine twisted sides retain analytic `QUA`. Four coplanar corners imply a planar bilinear side. The float64 construction bound is documented in the converter; no adjustable physical flattening tolerance is introduced. The remaining twists are approximately 2.9–6.9 µm in the source geometry.
- Axis-aligned `BOX` becomes `RPP`. Eleven rotated boxes become intersections of six planes; a nonzero rotation is never rounded to zero.
- Negative composite operands remain parenthesized complements. `GEOBEGIN WHAT(1)=1` keeps native online parentheses instead of expanding large Boolean expressions.
- The proven zero `IDENT` transform and its 480 wrappers are removed. Nonzero transforms are preserved.
- Ninety-six additional coincident PLA definitions now share their first oriented half-space. Exact rational comparison of the stored float64 normal and plane offset recognizes different anchor points and positive normal scales. Opposite half-spaces and nearby planes remain distinct; no tolerance is used.
- Sixty-six unreferenced planes are removed; 154 exact numeric duplicate definitions share their first referenced body. Signed region operands retain their meaning. Near-equal surfaces are never merged, and remaining transform context disables this compaction.

This follows [FLUKA advice on deprecated BOX/ARB bodies](https://fluka-forum.web.cern.ch/t/about-deprecated-bodies-box-wed-raw-arb/6581). The representation retains curves required by the detector rather than replacing them with flat approximations. [Online parentheses](https://fluka.cern/news/release-fluka-40-and-flair-31) are supported by the installed FLUKA 4-5.2.

| Native body | Original deck | 20 November deck, each period |
| --- | ---: | ---: |
| RPP | 1 | 229 |
| BOX | 257 | 0 |
| PLA | 1,156 | 2,084 |
| QUA | 1,920 | 896 |
| RCC | 167 | 91 |
| TRC | 120 | 32 |

At that revision, quadric count fell 53.3%; total body count fell from 3,621 to 3,332 (intermediate revisions had 3,456 and 3,360). Geometry-fragment size was 685,949 bytes for UV and 685,960 for VIS. Current counts after explicit axial cutters appear in the 23 November section above. These are representation metrics, not transport-performance benchmarks.

## Corrected ARIC region overlaps

Actual native Flair projection reproduced 124 errors in the central UV XZ view, in both the preserved baseline and the first candidate. Independent all-region evaluation then located positive-volume overlaps between passive ARIC air shells, already present in the GDML: the largest measured axial overlap is approximately 0.215 µm. The earlier shifted-grid tests missed these thin slabs. The affected regions are passive air cavities, not BGO crystals. Source diagnosis (local evidence: `results_test/fluka_complete_20261120/geometry-source-diagnosis.md`)

The converter now resolves 32 proven same-parent, same-material ARIC pairs per period. The earlier registry region owns each intersection; later regions subtract the original earlier expression, including all preceding intersecting regions in a chain. The identity `A ∪ (B − A) = A ∪ B` preserves the occupied air volume and material field. Source gaps, dimensions, region names and sensitive channels remain unchanged. This is an explicit FLUKA ownership policy for an invalid multiple assignment, not a claim about which region Geant4 chooses inside an overlapping source volume.

All 56 ARIC regions also reuse the exact matching enclosing inner cylinder. The guarded identity applies both to child regions and their original envelopes subtracted from the mother; 28 redundant inner TRCs disappear. Unmatched body operands are untouched. The converter records every ownership pair and cylinder substitution in `geometry.json`. The implementation rejects unsupported eligible shapes rather than applying geometric tolerances or snapping junctions. Implementation and tests (local evidence: `results_test/fluka_overlap_20261120/aric-implementation-report.md`) · Independent review (local evidence: `results_test/fluka_overlap_20261120/review.md`)

## Period products and invariants

Verified geometry fragments: [UV](../03_mc_simulation/fluka/inputs/uv/geometry.inc), [VIS](../03_mc_simulation/fluka/inputs/vis/geometry.inc), combined in the [complete input](../03_mc_simulation/fluka/inputs/graal.inp). Their sibling `geometry.json` files pin converter source, source GDML and transport ROOT hashes, target conditions and body counts. Generation leaves status `candidate_pending_native_navigation`; dated validation evidence is recorded separately rather than silently certifying every future conversion.

Both retain 858 placements, 859 native regions, 592 sensitive paths and BGO channels 1–480. Region CSV and effective-material JSON remain byte-identical to the historical products. Since 23 November, the working normalized GDML differs only in the four declared foil positions; raw source GDML is unchanged. Region names are not ordinal IDs: `R0003` is ordinal 1. Always use the emitted map for scoring. Earlier identity and hash comparison (local evidence: `results_test/fluka_native_20261120/equivalence-inputs.json`)

UV target: H-1, density 0.0708 g/cm³, diameter 50 mm, length 62.1320571540775 mm, centre z=+1.70148098368387 mm. VIS target: same material/diameter, length 62.5713651692552 mm, centre z=−1.43381187184812 mm. Non-target isotope policy remains FLUKA natural elemental data. Historical decks and scientific results are unchanged.

## Reproduction

With NumPy, Uproot and pyg4ometry 1.4.6 available, run from the repository root. Use an absolute, fresh campaign directory and matching period inputs:

```sh
export PYTHONDONTWRITEBYTECODE=1
campaign="$PWD/results_test/my-fluka-geometry-check"
mkdir -p "$campaign/tmp" "$campaign/mpl"
export TMPDIR="$campaign/tmp" MPLCONFIGDIR="$campaign/mpl"
python3 -B 03_mc_simulation/fluka/geometry/convert_geometry.py \
  PERIOD.gdml MATCHING_GEANT4_TRANSPORT.root "$campaign/geometry"
mv "$campaign/geometry/geometry.inp" "$campaign/geometry/geometry.inc"
python3 -B 03_mc_simulation/fluka/geometry/assemble_input.py \
  "$campaign/geometry/geometry.inc" "$campaign/geometry/geometry.inp"
python3 -B -m pytest 03_mc_simulation/fluka/tests \
  --basetemp "$campaign/pytest-tmp" -o cache_dir="$campaign/pytest-cache"
```

The geometry destination must not already exist. The converter verifies target conditions, effective materials and sensitive identities before accepting the input. General GDML features outside this experiment's export are not a promised interface; [pyg4ometry conversion limits](https://github.com/g4edge/pyg4ometry/blob/main/docs/source/manual/converting.rst) still apply.

On the tested macOS arm64 installation, the maintained [headless wrapper](../03_mc_simulation/fluka/geometry/headless.py) and historical bootstrap recipe (local evidence: `results_test/stage1-fluka-20261119/source/bootstrap-macos.sh`) document optional graphics import handling. Stage dependencies in a fresh campaign, adapting the recipe's output directory; do not run it in the historical campaign or source tree. With those dependencies staged, invoke `python3 -B 03_mc_simulation/fluka/geometry/headless.py 03_mc_simulation/fluka/geometry/convert_geometry.py PERIOD.gdml MATCHING_GEANT4_TRANSPORT.root NEW_OUTPUT`. The unused OpenCascade import warning does not affect analytic conversion. Remove staged wheels and build directories after checks.

## 20 November validation scope (preserved inputs)

All 59 focused tests passed after the ARIC correction. Both complete inputs then ran 100 photon histories with standard FLUKA 4-5.2 and normal termination. Tests (local evidence: `results_test/fluka_overlap_20261120/tests-final.log`) · UV transport (local evidence: `results_test/fluka_overlap_20261120/standalone-uv/native-evidence.json`) · VIS transport (local evidence: `results_test/fluka_overlap_20261120/standalone-vis/native-evidence.json`) · Review (local evidence: `results_test/fluka_overlap_20261120/review.md`)

The independent all-region check around ARIC junctions sampled 500 points per period: 204 had multiple memberships before correction, zero afterward, with no sampled holes or material-set changes. All 72,516 applicable off-surface archived probes per period retain one region and the archived native identity. Normalized GDML, effective-material reports and region maps remain byte-identical. Exact target-window surface ambiguities at float-roundoff scale remain; this finite audit is not a proof of separation everywhere. UV local ownership (local evidence: `results_test/fluka_overlap_20261120/membership/ownership-compare-uv.json`) · VIS local ownership (local evidence: `results_test/fluka_overlap_20261120/membership/ownership-compare-vis.json`) · Preserved inputs (local evidence: `results_test/fluka_overlap_20261120/membership/preserved-input-hashes.json`)

Before the ARIC correction, both complete inputs ran 100 photon histories normally and 43 tests passed. Their exact bytes remain under pre-overlap (local evidence: `results_test/fluka_complete_20261120/pre-overlap`). The earlier GEOREG query returned one region, so it could not independently exclude multiple memberships. An all-region auditor found single membership for 72,516 applicable off-surface archived points, 212,803 shifted-slice points and 6,384 RPP offset points per period. Those finite samples missed the ARIC slabs subsequently found by actual Flair projection. Exact target-window faces also retain rounding-level membership ambiguity; neither sampled success nor a completed transport run proves global separation. Earlier membership report (local evidence: `results_test/fluka_complete_20261120/membership/report.md`)

Actual Flair projection uses a different native scan from parser/derive. The corrected central UV XZ view reports **0 errors, versus 124 before correction**; corrected UV YZ and VIS XZ also report zero. All use bounds ±60 cm. Their single-run times were 72.08, 88.86 and 70.46 seconds: no viewport speedup is established. Each diagnostic process saved the completed projection result, then exited with status 139 during native/Tk teardown; this harness limitation is distinct from the reported region checks. These views do not prove global absence of overlaps. Final Flair assessment (local evidence: `results_test/fluka_overlap_20261120/flair/native-overlap-assessment.md`) · Historical reproduction (local evidence: `results_test/fluka_complete_20261120/flair/native-overlap-assessment.md`)

## First revision validation (3,456 bodies)

The following results belong to the preserved first revision, before exact plane sharing and complete-input assembly; they are dated evidence rather than new checks on every later export.

The retained validation harness (local evidence: `results_test/fluka_native_20261120/validate.py`) reuses archived independent Geant4 point assignments and inputs, then runs fresh native FLUKA `GEOREG` queries on baseline and updated decks. It checks full record counts, region name/ordinal consistency, discard/error flags and path assignments. UV comparison (local evidence: `results_test/fluka_native_20261120/candidate-uv/comparison.json`) · VIS comparison (local evidence: `results_test/fluka_native_20261120/candidate-vis/comparison.json`)

Each period has 79,263 input records; 21 local records belong to the other period. All 79,242 applicable assignments match baseline FLUKA. All 72,516 strictly off-surface assignments agree with Geant4, including 10 nm BGO offsets and sampled box/frame/Boolean boundaries, with zero discard/error flags. Exact-surface comparisons retain the previous 3,486 differences: 3,484 BGO and two target points. The historical count 72,519 included three zero-distance `geofar` records; this report separates them explicitly without changing any historical evidence.

Each native run also completed the two unchanged photon/proton source controls. Single-run wall times, including initialization, probes and these controls, were UV 14.47→11.74 s and VIS 13.78→11.93 s. These measurements are diagnostic and do not establish a general speedup.

Both final decks also completed a bounded [GEOEND DEBUG mesh](https://www.fluka.eu/content/manuals/online/GEOEND.html): 41 × 17 × 79 intervals over X=[−190.137,190.23], Y=[−185.13,185.27], Z=[−365.11,365.31] cm, with an error cap of 20. No geometry errors were reported. The retained matches distinguish generic Dnear Boolean-OR notices and material-fit warnings from geometry errors. This coarse mesh cannot resolve all thin layers; finite point and mesh checks cannot prove global absence of overlaps. UV native evidence (local evidence: `results_test/fluka_native_20261120/native-evidence-uv.log`) · VIS native evidence (local evidence: `results_test/fluka_native_20261120/native-evidence-vis.log`)

Installed Flair 3.4-5.4 and geoviewer 3.4-5.4 parsed both final decks without diagnostics and completed native headless body/region loading and derive: 3,456 bodies, 859 regions, zero loader/derive errors and zero unused bodies. The global body-pair precheck still reported 65 coincident and 39 touching pairs before its warning cap. Distinct numeric PLA definitions can describe the same infinite plane; for example, B000205 and B024305 differ only by a point displacement along their shared plane. These warnings are separate from invalid region expressions and do not by themselves establish overlapping regions. No approximate plane merging was introduced to suppress them. Baseline parsing was already clean. The specific user-reported GUI error and viewport loading delay remain unconfirmed because direct screen inspection was unavailable. Parser evidence (local evidence: `results_test/fluka_native_20261120/flair-baseline/flair-candidates-parser.log`) · Native viewer evidence (local evidence: `results_test/fluka_native_20261120/flair-baseline/flair-native-geometry.log`)

The first-revision converter tests passed all 26 cases. Independent review found and resolved malformed ARB face-cycle acceptance and whitespace-separated signed operand handling; no actionable issue remained in the scoped review. A repository-wide pytest attempt stopped during collection with 28 unrelated environment/import errors; it is not a passing full-suite result. Focused log (local evidence: `results_test/fluka_native_20261120/task-2-whitespace-green.log`) · Implementation report (local evidence: `results_test/fluka_native_20261120/task-2-report.md`) · Review (local evidence: `results_test/fluka_native_20261120/review.md`)

## Execution decision and remaining work

The requested plan was executed with Sol for implementation, Terra for review/native validation and Luna for Flair diagnostics. Extending the existing analytic conversion boundary preserves one detector source. An independent handwritten detector would duplicate geometry ownership; blanket planar replacement would erase real BGO twists. The completed operating plan was retired after recording its decisions and evidence here.

Each revision is bound to the exact input bytes tested in its own evidence. The first revision is preserved, and the current complete-input manifest records the later correction. The campaign retains final UV/VIS products, original converter baseline, final diff, diagnostic scripts and compact evidence so those conclusions remain auditable. Disposable staged dependencies, native build products and caches are removed after verification. Historical decks, scientific inputs and results remain unchanged; no Git integration was performed.

Physics optimization and full transport/acceptance validation remain separate work. The source GDML still contains the diagnosed ARIC overlaps; FLUKA resolves their ownership without editing that shared scientific input. Remaining scientific work is tracked in [status](status.md).

## Ponte di replay e invarianti geometriche

Il ponte nativo aggiornato registra tracce, parentela diretta, callback e passaggi di bordo in tabelle additive del ROOT; queste informazioni non modificano i corpi, le regioni o i materiali della geometria mantenuta. Il replay usa `USERDUMP,100,49,0,1`; il confronto degli input eseguiti (local evidence: `results_test/fluka_adapter_upgrade_20261125/task2/matched-contract.json`) verifica che questa sia l'unica variazione rispetto al replay UV storico, con geometria, materiali, fisica, seed e numero di origini invariati. L'input standalone Flair rimane utilizzabile.

## Scansione EMFCUT del 25 novembre 2026

La scelta operativa richiesta dall'utente è `hybrid-e1-gamma01`: elettroni 1 MeV cinetici e fotoni 0,1 MeV, per produzione e trasporto, `FUDGEM=1` e scope originali. L'utente accetta il deficit barrel misurato del 10,3% (−0,108 digit/origine [95%: −0,203, −0,014]) rispetto a `low01`; i digit BGO tornano compatibili nel confronto. L'ibrido usa 99,34 s CPU nativa e ricostruisce 129/1000, contro 161,90 s e 120/1000 con `low01`. È un compromesso accettato, non equivalenza. La precedente raccomandazione indipendente di mantenere `low01` resta immutata nella relazione storica. La scelta è applicata a input (SHA-256 `58a69bc5fe7ead10e2485409a9ffb07392211ad75e71f929d44c0574f86d3dac`) e Flair (`d340ded9a554c23012a3f375c56a3bf13bc170922a8e6b9ebdbcc7cc26a997dd`); il nuovo round-trip passa e gli smokes UV8/VIS8 già validati si applicano agli stessi byte di input. Ecut totale/Pcut effettivi sono 1,511/0,1 MeV. La revisione parent del bundle hash è passata. Verifica e ricevute (local evidence: `results_test/fluka_emf_optimization_20261125/selection-hybrid/verification.json`). Biasing non è attivo e il bridge corrente rifiuta pesi non unitari. Handoff (local evidence: `results_test/fluka_emf_optimization_20261125/handoff.md`) · Confronto e galleria (local evidence: `results_test/fluka_emf_optimization_20261125/analysis/comparison-hybrid/index.html`).

Dopo la scelta delegata, la carta LPB è stata rimossa da input, Flair e generazione canonica: il riferimento operativo resta l’ibrido analogico. Nessun biasing attivo è qualificato per risposta/efficienza evento. Verifica e diff della scelta (local evidence: `results_test/fluka_biasing_20261125/analog-handoff/verification.json`). La carta LPB studiata `EMF-BIAS ... LPBEMF` usava gli stessi tagli 1/0,1 MeV e copre gli 859 indici regione dal primo `R0003` a `@LASTREG`, quindi include volumi di scoring e adiacenze. Smoke matched 8 origini: 74.238 callback unitari e alberi fisici identici all'analog entro le sole differenze temporali di RunSummary; è controllo di attività limitato, non prova che la carta sia universalmente inerte. Le prove LPB volutamente attive mostrano una closure materiale nativa solo con la convenzione callback mista misurata. Nel campione UV64, gli intervalli appaiati al 95% delle medie includono zero e i FOM per origine sono score-specifici; il miglior rapporto puntuale e5/γ0,5 per BGO è 1,115 [1,059–1,183] con CPU di una sola coorte tenuta fissa, senza incertezza temporale. Non è dimostrazione di precisione/velocità robusta né di risposta del rivelatore. La geometria/risposta di riferimento resta analogica e il bridge continua a rifiutare pesi nonunitari. Dettaglio, metriche e ricevute (local evidence: `results_test/fluka_biasing_20261125/handoff.md`) · Galleria FOM (local evidence: `results_test/fluka_biasing_20261125/analysis/comparison/index.html`).
