#!/usr/bin/env python3
"""Measured selected26 WALL/SHOW plus NEW_PLAN forward diagnostic launcher."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys

import uproot

from mc_simulation.geant4.forward_reconstruction_config import (
    read_selected26_forward_reconstruction, write_forward_reconstruction_config,
)

MODULE = Path(__file__).resolve().parent
REPO = MODULE.parents[1]
from mc_simulation.geant4.response_data import DEFAULT_DATA, verify_sources


def sha256(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _exclusive_text(path, value):
    with Path(path).open("x") as stream:
        stream.write(value)
        stream.flush()
        os.fsync(stream.fileno())


def _write_provenance(path, value):
    with uproot.create(path, compression=uproot.ZSTD(5)) as root:
        root["metadata"] = json.dumps(value, sort_keys=True, allow_nan=False)
    with Path(path).open("rb") as stream:
        os.fsync(stream.fileno())


def _source_files():
    pending = [MODULE / "src/forward.cc"]
    sources = {MODULE / name for name in ("response_data.py", "forward.py", "forward_config.py", "forward_reconstruction_config.py", "CMakeLists.txt")}
    while pending:
        path = pending.pop().resolve(strict=True)
        if path in sources:
            continue
        sources.add(path)
        for name in re.findall(r'^\s*#\s*include\s*"([^\"]+)"', path.read_text(), re.M):
            include = path.parent / name
            if include.is_file():
                pending.append(include)
            elif name.endswith((".hh", ".inc")):
                raise FileNotFoundError(f"Missing production include: {include}")
    return sorted(sources)


def _pairs(pairs):
    value = {}
    for key, item in pairs:
        if key in value:
            raise ValueError("Duplicate JSON key")
        value[key] = item
    return value


def _json(value):
    return json.loads(str(value), object_pairs_hook=_pairs,
                      parse_constant=lambda value: (_ for _ in ()).throw(ValueError("Nonfinite JSON")))


def _unchanged(provenance, config, config_digest):
    for key in ("input", "tracking", "executable"):
        if sha256(provenance[key + "_path"]) != provenance[key + "_sha256"]:
            raise RuntimeError(f"{key} changed during forward reconstruction")
    if sha256(config) != config_digest:
        raise RuntimeError("configuration changed during forward reconstruction")
    for group in ("code_sha256", "configuration_source_sha256"):
        if any(sha256(path) != digest for path, digest in provenance[group].items()):
            raise RuntimeError("source changed during forward reconstruction")


def reconstruct(input_root, tracking_root, response_data, output, executable, seed, *, source_run=1321, truth_provenance=False, vertical14=None, horizontal13_14=None):
    if type(truth_provenance) is not bool:
        raise ValueError("truth_provenance must be bool")
    if type(seed) is not int or not 0 <= seed < 2**64:
        raise ValueError("seed must be uint64")
    if type(source_run) is not int or not 0 <= source_run <= 65535:
        raise ValueError("source_run must be explicit uint16")
    if vertical14 is None:
        vertical14 = "unit" if source_run == 1321 else "historical"
    if vertical14 not in ("unit", "historical", "own-channel") or (source_run != 1321 and vertical14 != "historical"):
        raise ValueError("unit and own-channel V14 modes require MC run 1321")
    if horizontal13_14 is None:
        horizontal13_14 = "unit" if source_run == 1321 else "historical"
    if horizontal13_14 not in ("unit", "historical") or (source_run != 1321 and horizontal13_14 != "historical"):
        raise ValueError("unit H13/H14 response requires MC run 1321")
    input_root, tracking_root = Path(input_root).resolve(strict=True), Path(tracking_root).resolve(strict=True)
    response_data, executable = Path(response_data).resolve(strict=True), Path(executable).resolve(strict=True)
    output = Path(os.path.abspath(output))
    if output.exists() or output.is_symlink():
        raise FileExistsError(f"Refusing to overwrite forward output: {output}")
    source_config = read_selected26_forward_reconstruction(response_data, source_run=source_run)
    verify_sources(source_config)
    configuration_sources = {entry['path']: entry['sha256'] for entry in source_config['sources']}
    provenance = dict(input_path=str(input_root), input_sha256=sha256(input_root),
                      tracking_path=str(tracking_root), tracking_sha256=sha256(tracking_root),
                      executable_path=str(executable), executable_sha256=sha256(executable),
                      code_sha256={str(path): sha256(path) for path in _source_files()},
                      configuration_source_sha256=configuration_sources, seed=seed, source_run=source_run,
                      mode="selected26_forward_reconstruction_diagnostic", physics_validation=False,
                      physical_validation=False, truth_provenance=truth_provenance, vertical14=vertical14,
                      horizontal13_14=horizontal13_14,
                      wall_response_identity=f"selected26_run{source_run}_v14_{vertical14}_h13h14_{horizontal13_14}",
                      hash_policy="current transitive sources and executed binary separately; no binary/source build equivalence assertion")
    # Native MD5 is independently checked too. SHA256 binds the matched tracking
    # launcher's immutable transport identity before native code consumes it.
    with uproot.open(tracking_root) as root:
        tm = _json(root["metadata"])
        if "launcher_provenance" in root:
            tp = _json(root["launcher_provenance"])
            if tp.get("input_sha256") != provenance["input_sha256"]:
                raise ValueError("Tracking references a different transport SHA256")
        digest = hashlib.md5()
        with input_root.open("rb") as stream:
            for block in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(block)
        if tm.get("input_md5") != digest.hexdigest():
            raise ValueError("Tracking references a different immutable transport")
    output.mkdir(parents=False, exist_ok=False)
    config = output / "forward_config.root"
    staging = output / "forward.pending"
    response = staging / "forward.root"
    try:
        if write_forward_reconstruction_config(response_data, config, source_run=source_run) != source_config:
            raise RuntimeError("Forward source configuration changed during preparation")
        with uproot.update(config) as root:
            root["launcher_provenance"] = json.dumps(provenance, sort_keys=True, allow_nan=False)
        config_digest = sha256(config)
        _unchanged(provenance, config, config_digest)
        command = [str(executable), str(input_root), str(tracking_root), str(config), str(staging), str(seed)]
        if truth_provenance:
            command += ["--truth-provenance", "on"]
        command += ["--vertical14", vertical14]
        command += ["--horizontal13-14", horizontal13_14]
        result = subprocess.run(command,
                                capture_output=True, text=True, check=False)
        _exclusive_text(output / "native.log", result.stdout + result.stderr)
        if result.returncode:
            raise RuntimeError(f"Native forward failed ({result.returncode}): {result.stderr[-4000:]}")
        _unchanged(provenance, config, config_digest)
        with uproot.open(response) as root:
            summary = _json(root["summary"])
            if (summary.get("status") != "selected26_forward_diagnostic_complete"
                    or summary.get("physical_validation") is not False
                    or summary.get("physics_validation") is not False
                    or type(summary.get("events")) is not int
                    or summary["events"] != root["forward_events"].num_entries):
                raise RuntimeError("Missing forward diagnostic completion summary")
            if _json(root["metadata"]).get("vertical14") != vertical14:
                raise RuntimeError("Native forward did not confirm requested V14 calibration")
            if _json(root["metadata"]).get("horizontal13_14") != horizontal13_14:
                raise RuntimeError("Native forward did not confirm requested H13/H14 response")
            if _json(root["metadata"]).get("wall_response_identity") != provenance["wall_response_identity"]:
                raise RuntimeError("Native forward response identity mismatch")
            if truth_provenance:
                member_columns = {"run", "event", "cluster_index", "orientation", "accepted_hit_index", "digit_index", "channel"}
                if ("metadata" not in root
                        or _json(root["metadata"]).get("truth_provenance") is not True
                        or "wall_cluster_members" not in root
                        or set(root["wall_cluster_members"].keys()) != member_columns
                        or "wall_membership_events" not in root
                        or set(root["wall_membership_events"].keys()) != {"run", "event", "available"}
                        or root["wall_membership_events"].num_entries != summary["events"]):
                    raise RuntimeError("Missing native exhaustive WALL membership contract")
        provenance.update(config_path=str(config), config_sha256=config_digest, response_sha256=sha256(response), summary=summary)
        _write_provenance(staging / "provenance.root", provenance)
        _unchanged(provenance, config, config_digest)
        if sha256(response) != provenance["response_sha256"]:
            raise RuntimeError("Forward output changed before publication")
        destination = output / "forward"
        if destination.exists() or destination.is_symlink():
            raise FileExistsError(destination)
        staging.rename(destination)
    except BaseException:
        if response.exists():
            try:
                os.link(response, staging / "forward.invalid.root")
            finally:
                response.unlink()
        raise
    return output / "forward/forward.root"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=["selected26_forward_reconstruction_diagnostic"], required=True)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--tracking", type=Path, required=True)
    parser.add_argument("--response-data", "--legacy-data", dest="response_data", type=Path, default=DEFAULT_DATA)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--executable", type=Path, default=os.environ.get("GRAAL_FORWARD_EXE"))
    parser.add_argument("--seed", type=int, required=True)
    parser.add_argument("--source-run", type=int, required=True)
    parser.add_argument("--truth-provenance", choices=("on", "off"), default="off")
    parser.add_argument("--vertical14", choices=("unit", "historical", "own-channel"),
                        help="V14 energy divisor: unit for MC1321 by default, historical for other runs")
    parser.add_argument("--horizontal13-14", choices=("historical", "unit"),
                        help="H13/H14 energy divisor: unit for MC1321 by default, historical for other runs")
    raw_args = list(sys.argv[1:] if argv is None else argv)
    for flag in ("--truth-provenance", "--vertical14", "--horizontal13-14"):
        if sum(value == flag or value.startswith(flag+"=") for value in raw_args) > 1:
            parser.error(f"duplicate {flag}")
    args = parser.parse_args(argv)
    if args.executable is None:
        parser.error("--executable or GRAAL_FORWARD_EXE is required")
    try:
        path = reconstruct(args.input, args.tracking, args.response_data, args.output,
                           args.executable, args.seed, source_run=args.source_run,
                           truth_provenance=args.truth_provenance == "on", vertical14=args.vertical14,
                           horizontal13_14=args.horizontal13_14)
    except (OSError, ValueError, RuntimeError) as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 1
    print(f"DIAGNOSTIC ONLY: measured WALL/SHOW/NEW_PLAN; physical_validation=false: {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
