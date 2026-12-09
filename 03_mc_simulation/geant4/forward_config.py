"""Strict source configuration for selected26 WALL_DEV + run340 SHOW_DEV.

WALL uses calib_4300. Simulation shower reconstruction uses run340 from the
144..391 RW file; SHOW_DEV's separate literal electronics are retained too.
"""
import json
from mc_simulation.geant4.response_data import load_profile, verify_sources
import os
from pathlib import Path
import tempfile

WALL_FIELDS = ("pedestals", "tdccal", "gaincards", "timewalk", "tdcoffset", "gainpms")


def read_selected26_forward(data_directory):
    return load_profile('forward', data_directory)


def write_forward_config(data_directory, output_root):
    """Atomically publish source tables and JSON metadata in a new ROOT file."""
    import numpy as np
    import uproot
    output = Path(output_root)
    if output.exists() or output.is_symlink():
        raise FileExistsError(f"Refusing to overwrite forward configuration: {output}")
    config = read_selected26_forward(data_directory)
    descriptor, temporary = tempfile.mkstemp(prefix=f".{output.name}.", suffix=".partial", dir=output.parent)
    os.close(descriptor)
    partial = Path(temporary)
    try:
        with uproot.recreate(partial, compression=uproot.ZSTD(5)) as root:
            def table(name, values):
                tree = root.mktree(name, {key: "float32" for key in values})
                tree.extend({key: np.asarray(value, dtype="float32") for key, value in values.items()})
            table("wall", config["wall"])
            table("shower", {key: value for key, value in config["shower"].items() if key != "ay"})
            table("scalars", {"shower_ay": [config["shower"]["ay"]], "simulation_rw_ay": [config["simulation_rw"]["ay"]]})
            table("simulation_rw", {key: value for key, value in config["simulation_rw"].items() if key != "ay"})
            for key, values in config["attenuation"].items():
                table(key, {"coefficient": values})
            root["metadata"] = json.dumps(config, sort_keys=True, allow_nan=False)
        with partial.open("rb") as stream:
            os.fsync(stream.fileno())
        verify_sources(config)
        os.link(partial, output)
    finally:
        partial.unlink(missing_ok=True)
    return config
