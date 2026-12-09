#!/usr/bin/env python3
"""Offline, uncalibrated period09 BGO/barrel diagnostic; never an efficiency chain."""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import subprocess
import sys

import uproot

from mc_simulation.geant4.legacy_response import write_response_config

MODULE = Path(__file__).resolve().parent
RUN_MANIFEST = MODULE.parents[1] / "config/support/run_manifest.csv"
from mc_simulation.geant4.response_data import DEFAULT_DATA, verify_sources


def sha256(path):
    result = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            result.update(chunk)
    return result.hexdigest()


def _write_provenance(path, provenance):
    with uproot.create(path, compression=uproot.ZSTD(5)) as root:
        root["metadata"] = json.dumps(provenance, sort_keys=True)


def digitize(input_root, historical_run, response_data, output, executable, seed, *,
             transfer_acquisition_period=None, transfer_acquisition_run=None):
    """No rebuild or input mutation. Publish digits only after SHA256 rechecks."""
    input_root, executable = Path(input_root).resolve(strict=True), Path(executable).resolve(strict=True)
    if isinstance(seed, bool) or not isinstance(seed, int) or not 0 <= seed < 2**64:
        raise ValueError("seed must be an integer in [0,2**64)")
    transfer = None
    if transfer_acquisition_period is not None or transfer_acquisition_run is not None:
        if (not isinstance(transfer_acquisition_period, str) or type(transfer_acquisition_run) is not int
                or historical_run not in (1321, 1324) or type(historical_run) is not int):
            raise ValueError("Explicit proton transfer requires period, run and supported response source")
        manifest_hash = sha256(RUN_MANIFEST)
        with RUN_MANIFEST.open(newline='') as stream:
            rows = [row for row in csv.DictReader(stream) if row['run_number'] == str(transfer_acquisition_run)]
        if (len(rows) != 1 or rows[0]['target'] != 'P'
                or rows[0]['source_period'] != transfer_acquisition_period):
            raise ValueError("Transfer acquisition must match a catalog proton run and period")
        transfer = dict(acquisition_period=transfer_acquisition_period, acquisition_run=transfer_acquisition_run,
                        target='P', response_period='1998_uv', response_run=historical_run,
                        run_manifest_path=str(RUN_MANIFEST), run_manifest_sha256=manifest_hash)
    output = Path(output).resolve()
    # Atomic directory creation provides the launcher-wide no-overwrite boundary.
    output.mkdir(parents=False, exist_ok=False)
    config = output / "response_config.root"
    sources = [MODULE / "digitize.py", MODULE / "response_data.py", MODULE / "legacy_response.py", MODULE / "src/digitize.cc",
               MODULE / "src/LegacyDigitization.hh", MODULE / "src/RootOutput.hh", MODULE / "src/RootInput.hh", MODULE / "src/TransportStorage.hh"]
    provenance = {
        "input_path": str(input_root), "input_sha256": sha256(input_root),
        "executable_path": str(executable), "executable_sha256": sha256(executable),
        "code_sha256": {str(path): sha256(path) for path in sources},
        "seed": seed, "mode": "legacy09_diagnostic", "physics_validation": False,
        "hash_policy": "actual files; source hashes identify present sources, binary hash identifies executed build",
    }
    if transfer is not None:
        provenance["response_transfer"] = transfer
    applied_config = write_response_config(response_data, historical_run, config)
    provenance['configuration_source_sha256'] = {row['path']: row['sha256'] for row in applied_config['sources']}
    with uproot.update(config) as root:
        root["launcher_provenance"] = json.dumps(provenance, sort_keys=True)
        if transfer is not None:
            root["response_transfer"] = json.dumps(transfer, sort_keys=True)
    config_digest = sha256(config)
    staging = output / "digits.pending"
    verify_sources(applied_config)
    result = subprocess.run([str(executable), str(input_root), str(config), str(staging), str(seed)],
                            capture_output=True, text=True, check=False)
    # Retain stdout/stderr as diagnostic evidence, never a substitute success file.
    (output / "native.log").write_text(result.stdout + result.stderr)
    response = staging / "response.root"
    try:
        if result.returncode:
            raise RuntimeError(f"Native diagnostic failed ({result.returncode}): {result.stderr[-4000:]}")
        if transfer is not None and sha256(RUN_MANIFEST) != transfer["run_manifest_sha256"]:
            raise RuntimeError("Run manifest changed during digitization; response invalidated")
        if sha256(input_root) != provenance["input_sha256"] or sha256(config) != config_digest:
            raise RuntimeError("Input/config changed during digitization; response invalidated")
        if sha256(executable) != provenance["executable_sha256"] or any(
                sha256(path) != digest for path, digest in provenance["code_sha256"].items()):
            raise RuntimeError("Executable/source changed during digitization; response invalidated")
        with uproot.open(response) as root:
            summary = json.loads(str(root["summary"]))
            if summary.get("status") != "legacy09_diagnostic_complete" or summary.get("physics_validation") is not False:
                raise RuntimeError("Missing diagnostic completion summary")
        provenance["config_sha256"] = config_digest
        provenance["response_sha256"] = sha256(response)
        provenance["historical_run"] = historical_run
        provenance["summary"] = summary
        # The manifest is ROOT launcher success evidence. Publish the directory
        # only after every checked write and recheck, so failures stay pending.
        _write_provenance(staging / "provenance.root", provenance)
        if transfer is not None and sha256(RUN_MANIFEST) != transfer["run_manifest_sha256"]:
            raise RuntimeError("Run manifest changed during digitization; response invalidated")
        if sha256(input_root) != provenance["input_sha256"] or sha256(config) != config_digest:
            raise RuntimeError("Input/config changed before publication; response invalidated")
        verify_sources(applied_config)
        staging.rename(output / "digits")
    except BaseException:
        if response.exists():
            response.rename(staging / "response.invalid.root")
        raise
    return output / "digits/response.root"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=["legacy09_diagnostic"], required=True)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--historical-run", type=int, choices=[1321, 1324], required=True)
    parser.add_argument("--response-data", "--legacy-data", dest="response_data", type=Path, default=DEFAULT_DATA)
    parser.add_argument("--output", type=Path, required=True, help="new directory; response is digits/response.root")
    parser.add_argument("--executable", type=Path, required=True)
    parser.add_argument("--seed", type=int, required=True)
    parser.add_argument("--transfer-acquisition-period")
    parser.add_argument("--transfer-acquisition-run", type=int)
    args = parser.parse_args(argv)
    try:
        path = digitize(args.input, args.historical_run, args.response_data, args.output, args.executable, args.seed,
                        transfer_acquisition_period=args.transfer_acquisition_period,
                        transfer_acquisition_run=args.transfer_acquisition_run)
    except (OSError, ValueError, RuntimeError) as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 1
    print(f"DIAGNOSTIC ONLY: unqualified 1998 geometry, uncalibrated response: {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
