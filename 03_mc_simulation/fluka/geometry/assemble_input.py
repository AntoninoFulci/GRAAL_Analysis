"""Assemble complete native FLUKA diagnostic inputs from geometry exports."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import re


DEFAULT_SEED = 26111931
UNIFIED_PHYSICS = (
    "* Photonuclear reactions for all materials and photon energies.\n"
    "PHOTONUC  , 1, , , HYDROGEN, @LASTMAT, 1\n"
    "PHOTONUC  , 1, , , HYDROGEN, @LASTMAT,  ,ELECTNUC\n"
    "PHYSICS   , 1, , , 4-HELIUM, @LASTPAR,  ,DECAYS\n"
    "PHYSICS   , 3,  , , , , ,EVAPORAT\n"
    "PHYSICS   , 1,  , , , , ,COALESCE\n"
    "DELTARAY  , 0.001, , , HYDROGEN, @LASTMAT\n"
    "LOW-NEUT  , , , , , , 4\n"
    "FIXED\n"
    "LOW-PWXS         0.0               296.0  BLCKHOLE      M013       1.0JEFF-3.3\n"
    "FREE\n"
    "EMFCUT    , -0.001, 0.0001, 1, HYDROGEN, @LASTMAT,  ,PROD-CUT\n"
    "EMFCUT    , -0.001, 0.0001, , R0003, R0883\n"
    "*AUTOIMBS\n"
)

RUN_CARDS = {"TITLE", "DEFAULTS", "BEAM", "BEAMPOS", "SOURCE", "RANDOMIZ", "START",
             "STOP", "USRICALL", "USROCALL", "USERDUMP"}


def prepare_replay(text, *, period, histories, seed):
    """Adapt a self-contained deck with FREE run controls; retain physics.

    Supports the maintained UV/VIS selector, or an already period-specific
    deck. Explicit FIXED data-card blocks preserve string blanks verbatim and
    must return to FREE before run controls. Conditional controls, format
    switches and external includes are rejected rather than reinterpreted.
    """
    if period not in {"uv", "vis"} or type(histories) is not int or histories < 1:
        raise ValueError("expected uv/vis and a positive integer history count")
    if type(seed) is not int or not 0 < seed < 900000000:
        raise ValueError("seed must be between 1 and 899999999")
    lines = text.splitlines(keepends=True)
    if not lines:
        raise ValueError("empty input")
    selector = re.fullmatch(r"[!*]?\s*#define\s+VIS\s*", lines[0].strip())
    if selector:
        lines[0] = "#define VIS\n" if period == "vis" else "*#define VIS\n"
    replaced = {"BEAM", "SOURCE", "RANDOMIZ", "START", "USRICALL", "USERDUMP", "USROCALL"}
    counts, output, depth, stopped = {}, [], 0, False
    fixed_block = False
    title_next = False
    for index, line in enumerate(lines):
        stripped = line.strip()
        if title_next:
            output.append(line)
            title_next = False
            continue
        if not stripped or stripped.startswith(("*", "!")):
            output.append(line)
            continue
        if stopped:
            raise ValueError("active records after STOP are unsupported")
        if stripped.startswith("#"):
            if index == 0 and selector:
                pass
            elif stripped == "#if VIS" and selector and depth == 0:
                depth = 1
            elif stripped == "#else" and depth == 1:
                depth = 2
            elif stripped == "#endif" and depth:
                depth = 0
            else:
                raise ValueError("only the self-contained top-level VIS selector is supported")
            output.append(line)
            continue
        card = re.split(r"[,\s]", stripped, maxsplit=1)[0]
        if card in {"FREE", "FIXED"}:
            if depth or (card == "FIXED" and (fixed_block or not counts.get("FREE"))):
                raise ValueError("expected unconditional FIXED data blocks bracketed by FREE")
            fixed_block = card == "FIXED"
        elif fixed_block and card in RUN_CARDS | {"GEOBEGIN", "GEOEND"}:
            raise ValueError("run and geometry controls require FREE format")
        if card in replaced | {"STOP"} and depth:
            raise ValueError("conditional run controls are unsupported")
        if card in RUN_CARDS | {"FREE", "FIXED", "GEOBEGIN", "GEOEND"}:
            counts[card] = counts.get(card, 0) + 1
        title_next = card == "TITLE"
        if card == "BEAM":
            output.append("BEAM,1,,,,,,PROTON\nSOURCE\n")
        elif card == "RANDOMIZ":
            output.append(f"RANDOMIZ,1,{seed}\n")
        elif card == "START":
            output.append(f"USRICALL,1\nUSERDUMP,100,49,0,1\nSTART,{histories}\nUSROCALL,1\n")
        elif card not in replaced:
            output.append(line)
        stopped = card == "STOP"
    required = {"TITLE", "DEFAULTS", "BEAM", "GEOBEGIN", "GEOEND", "RANDOMIZ", "START", "STOP"}
    if (any(counts.get(card) != 1 for card in required) or not counts.get("FREE") or fixed_block or depth
            or any(counts.get(card, 0) > 1 for card in replaced)):
        raise ValueError("expected a complete FREE input with single unconditional run controls")
    return "".join(output)


def compose(geometry, *, mode="photon", histories=None, seed=DEFAULT_SEED,
            momentum_gev=1., position_cm=(0., 0., 0.)):
    """Compose existing PRECISIO physics and bounded diagnostic run controls.

    Photon mode uses the standard FLUKA executable. Replay mode deliberately
    retains the existing SOURCE and ROOT bridge callbacks and requires their
    custom executable and graal_primaries.dat at runtime.
    """
    if mode not in {"photon", "replay"}:
        raise ValueError("mode must be photon or replay")
    if histories is None:
        if mode == "replay":
            raise ValueError("replay requires an explicit history count")
        histories = 100
    if type(histories) is not int or histories < 1:
        raise ValueError("histories must be a positive integer")
    if type(seed) is not int or not 0 < seed < 900000000:
        raise ValueError("seed must be an integer between 1 and 899999999")
    if not math.isfinite(momentum_gev) or momentum_gev <= 0:
        raise ValueError("momentum_gev must be finite and positive")
    if len(position_cm) != 3 or not all(math.isfinite(value) for value in position_cm):
        raise ValueError("position_cm must contain three finite coordinates")
    if mode == "replay" and (momentum_gev != 1. or any(position_cm)):
        raise ValueError("replay phase space comes from graal_primaries.dat")
    cards = [line.strip().split(",")[0].split()[0]
             for line in geometry.splitlines() if line.strip() and not line.lstrip().startswith("*")]
    if (RUN_CARDS.intersection(cards) or cards.count("GEOBEGIN") != 1
            or cards.count("GEOEND") != 1 or cards.count("END") != 2
            or "ASSIGNMA" not in cards):
        raise ValueError("expected a geometry-only export with material assignments")
    title = "standalone photon diagnostic" if mode == "photon" else "paired replay diagnostic"
    header = f"TITLE\nGRAAL native {title}\nFREE\nDEFAULTS,,,,,,,PRECISIO\n"
    if mode == "photon":
        coordinates = ",".join(f"{value:.17g}" for value in position_cm)
        header += f"BEAM,{momentum_gev:.17g},,,,,,PHOTON\nBEAMPOS,{coordinates},0,0\n"
    else:
        header += "BEAM,1,,,,,,PROTON\nSOURCE\n"
    footer = f"RANDOMIZ,1,{seed}\n"
    if mode == "replay":
        footer += "USRICALL,1\nUSERDUMP,100,49,0,1\n"
    footer += f"START,{histories}\n"
    if mode == "replay":
        footer += "USROCALL,1\n"
    return header + geometry.removeprefix("FREE\n").rstrip("\n") + "\n" + footer + "STOP\n"


def sha256(path):
    """Keep the geometry and replay CLIs usable without an installed package."""
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        while block := stream.read(1024 * 1024):
            digest.update(block)
    return digest.hexdigest()


def _geometry_records(geometry):
    """Split a geometry export into its header, ordered body records and tail."""
    lines = geometry.splitlines(keepends=True)
    begin = [i for i, line in enumerate(lines) if line.startswith("GEOBEGIN")]
    ends = [i for i, line in enumerate(lines) if line.strip() == "END"]
    if len(begin) != 1 or len(ends) != 2 or not begin[0] < ends[0] < ends[1]:
        raise ValueError("expected geometry-only exports with two END cards")
    kinds = r"RPP|PLA|QUA|RCC|TRC|SPH|XCC|YCC|ZCC|XYP|XZP|YZP|BOX|ARB"
    pattern = re.compile(rf"^({kinds})\s+(\w+)\b")
    start, end = begin[0] + 1, ends[0]
    records, names = [], set()
    for line in lines[start:end]:
        match = pattern.match(line)
        if match:
            if match[2] in names:
                raise ValueError(f"duplicate geometry body {match[2]}")
            names.add(match[2])
            records.append(((match[1], match[2]), line))
        elif line[:1].isspace() and line.strip() and records and records[-1][0] is not None:
            key, text = records[-1]
            records[-1] = key, text + line
        else:
            records.append((None, line))
    return "".join(lines[:start]), records, "".join(lines[end:])


def compose_unified(uv_geometry, vis_geometry, *, uv_position_cm, vis_position_cm,
                    histories=None, seed=DEFAULT_SEED, momentum_gev=1.):
    """Compose one preprocessor-selectable photon input, defaulting to UV.

    Select VIS by uncommenting ``#define VIS`` before preprocessing with
    FLUKA/Flair. Every selected body record remains byte-identical to its
    period input; only period-specific body definitions and BEAMPOS branch.
    """
    uv_deck = compose(uv_geometry, histories=histories, seed=seed,
                      momentum_gev=momentum_gev, position_cm=uv_position_cm)
    vis_deck = compose(vis_geometry, histories=histories, seed=seed,
                       momentum_gev=momentum_gev, position_cm=vis_position_cm)
    uv_head, uv_records, uv_tail = _geometry_records(uv_geometry)
    vis_head, vis_records, vis_tail = _geometry_records(vis_geometry)
    if (uv_head != vis_head or uv_tail != vis_tail or len(uv_records) != len(vis_records)
            or [item[0] for item in uv_records] != [item[0] for item in vis_records]):
        raise ValueError("period geometry layouts, region expressions or materials differ")
    merged = []
    for (key, uv), (_, vis) in zip(uv_records, vis_records, strict=True):
        if uv == vis:
            merged.append(uv)
        elif key is None:
            raise ValueError("period geometry structure differs outside body records")
        else:
            merged.append(f"#if VIS\n{vis}#else\n{uv}#endif\n")
    geometry = uv_head + "".join(merged) + uv_tail
    original = uv_geometry.removeprefix("FREE\n").rstrip("\n") + "\n"
    replacement = geometry.removeprefix("FREE\n").rstrip("\n") + "\n"
    if uv_deck.count(original) != 1:
        raise ValueError("unable to locate geometry in assembled deck")
    deck = uv_deck.replace(original, replacement, 1)
    uv_position = next(line for line in uv_deck.splitlines(keepends=True) if line.startswith("BEAMPOS,"))
    vis_position = next(line for line in vis_deck.splitlines(keepends=True) if line.startswith("BEAMPOS,"))
    if uv_position != vis_position:
        deck = deck.replace(uv_position, f"#if VIS\n{vis_position}#else\n{uv_position}#endif\n", 1)
    deck = deck.replace("RANDOMIZ,", UNIFIED_PHYSICS + "RANDOMIZ,", 1)
    return "*#define VIS\n" + deck


def assemble_unified(uv_path, vis_path, output, *, histories=None, seed=DEFAULT_SEED, momentum_gev=1.):
    """Write one unified photon input and provenance; never overwrite files."""
    uv_path, vis_path, output = Path(uv_path), Path(vis_path), Path(output)
    sidecar = output.with_suffix(output.suffix + ".json")
    for destination in (output, sidecar):
        if destination.exists():
            raise FileExistsError(destination)
    metadata = [path.with_suffix(".json") for path in (uv_path, vis_path)]
    positions = [tuple(float(value) / 10 for value in json.loads(path.read_text())["target"]["centre_mm"])
                 for path in metadata]
    deck = compose_unified(uv_path.read_text(), vis_path.read_text(), uv_position_cm=positions[0],
                           vis_position_cm=positions[1], histories=histories, seed=seed,
                           momentum_gev=momentum_gev)
    manifest = {"mode": "unified_photon", "default_period": "uv",
                "selector": "uncomment #define VIS and preprocess with FLUKA/Flair",
                "physics": "DEFAULTS PRECISIO; maintained photonuclear, nuclear, delta-ray, pointwise-neutron and EMFCUT cards",
                "physics_cards_sha256": hashlib.sha256(UNIFIED_PHYSICS.encode()).hexdigest(),
                "histories": 100 if histories is None else histories, "seed": seed,
                "particle": "PHOTON", "momentum_GeV_c": momentum_gev, "direction": [0., 0., 1.],
                "positions_cm": {"uv": list(positions[0]), "vis": list(positions[1])},
                "geometry_uv_path": str(uv_path.resolve()), "geometry_uv_sha256": sha256(uv_path),
                "geometry_vis_path": str(vis_path.resolve()), "geometry_vis_sha256": sha256(vis_path),
                "position_metadata_uv_sha256": sha256(metadata[0]),
                "position_metadata_vis_sha256": sha256(metadata[1]),
                "assembler_sha256": sha256(__file__), "input_sha256": hashlib.sha256(deck.encode()).hexdigest(),
                "dependencies": [], "status": "complete_input_pending_native_validation"}
    with output.open("x") as stream:
        stream.write(deck)
    with sidecar.open("x") as stream:
        stream.write(json.dumps(manifest, indent=2) + "\n")
    return manifest


def assemble(geometry_path, output, *, mode="photon", histories=None, seed=DEFAULT_SEED,
             momentum_gev=1., position_cm=None, primaries=None, executable=None):
    """Write a new complete input and an adjacent provenance/dependency JSON."""
    geometry_path, output = Path(geometry_path), Path(output)
    sidecar = output.with_suffix(output.suffix + ".json")
    for destination in (output, sidecar):
        if destination.exists():
            raise FileExistsError(destination)
    dependencies, metadata = [], None
    if mode == "replay":
        if primaries is None or executable is None:
            raise ValueError("replay requires explicit primaries and custom executable dependencies")
        primaries, executable = Path(primaries), Path(executable)
        if primaries.name != "graal_primaries.dat":
            raise ValueError("replay SOURCE requires a file named graal_primaries.dat")
        for role, path in (("replay_primaries", primaries), ("custom_executable", executable)):
            dependencies.append({"role": role, "path": str(path.resolve(strict=True)), "sha256": sha256(path)})
    elif primaries is not None or executable is not None:
        raise ValueError("replay dependencies apply only to replay mode")
    if position_cm is None:
        if mode == "photon":
            metadata = geometry_path.with_suffix(".json")
            position_cm = tuple(float(value) / 10 for value in json.loads(metadata.read_text())["target"]["centre_mm"])
        else:
            position_cm = (0., 0., 0.)
    deck = compose(geometry_path.read_text(), mode=mode, histories=histories, seed=seed,
                   momentum_gev=momentum_gev, position_cm=position_cm)
    manifest = {
        "mode": mode, "physics": "DEFAULTS PRECISIO; existing transport settings unchanged",
        "histories": 100 if histories is None else histories, "seed": seed,
        "geometry_path": str(geometry_path.resolve()), "geometry_sha256": sha256(geometry_path),
        "assembler_sha256": sha256(__file__), "input_sha256": hashlib.sha256(deck.encode()).hexdigest(),
        "dependencies": dependencies,
        "status": "complete_input_pending_native_validation",
    }
    if mode == "photon":
        manifest.update(particle="PHOTON", momentum_GeV_c=momentum_gev, position_cm=list(position_cm),
                        direction=[0., 0., 1.])
        if metadata is not None:
            manifest["position_metadata_sha256"] = sha256(metadata)
    else:
        manifest["runtime_contract"] = (
            "Run with the pinned SOURCE+ROOT bridge executable; stage graal_primaries.dat in the run directory. "
            "It must contain valid exported origins for the requested histories. No standalone source fallback.")
    with output.open("x") as stream:
        stream.write(deck)
    with sidecar.open("x") as stream:
        stream.write(json.dumps(manifest, indent=2) + "\n")
    return manifest


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("geometry", type=Path, help="native geometry-only input")
    parser.add_argument("output", type=Path, help="new complete .inp; never overwrite")
    parser.add_argument("--vis-geometry", type=Path, help="VIS geometry-only export for a unified UV/VIS photon input")
    parser.add_argument("--mode", choices=("photon", "replay"), default="photon")
    parser.add_argument("--histories", type=int, help="default 100 for photon; mandatory for replay")
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    parser.add_argument("--momentum-gev", type=float, default=1., help="standalone photon momentum in GeV/c")
    parser.add_argument("--position-cm", type=float, nargs=3, help="default: geometry.json target centre converted mm to cm")
    parser.add_argument("--primaries", type=Path, help="replay graal_primaries.dat; must be staged in run directory")
    parser.add_argument("--executable", type=Path, help="replay executable linked with SOURCE and ROOT scoring bridge")
    args = parser.parse_args(argv)
    if args.vis_geometry is not None:
        if args.mode != "photon" or args.position_cm is not None or args.primaries is not None or args.executable is not None:
            parser.error("--vis-geometry requires photon mode and geometry.json target positions")
        manifest = assemble_unified(args.geometry, args.vis_geometry, args.output, histories=args.histories,
                                    seed=args.seed, momentum_gev=args.momentum_gev)
    else:
        manifest = assemble(args.geometry, args.output, mode=args.mode, histories=args.histories, seed=args.seed,
                            momentum_gev=args.momentum_gev, position_cm=args.position_cm,
                            primaries=args.primaries, executable=args.executable)
    print(json.dumps(manifest))


if __name__ == "__main__":
    main()
