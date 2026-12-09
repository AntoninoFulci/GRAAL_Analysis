"""Strict selected26 OLD_CYL configuration, independent of legacy09 response.

Original CONSTAN record formats and REAL conversion apply. The ROOT product
contains source configuration, LAGFILL-derived constants and provenance only.
"""
import json
from mc_simulation.geant4.response_data import load_profile, verify_sources
import os
from pathlib import Path
import tempfile

RECORDS = {
    "rc1_cm": (79, "RC1"), "rc2_cm": (80, "RC2"),
    "zc1_cm": (81, "ZC1"), "zc2_cm": (82, "ZC2"),
    "pc1_cm": (90, "PC1"), "pc2_cm": (91, "PC2"),
    "nf1": (92, "NF1"), "nf2": (93, "NF2"),
    "nfc1": (94, "NFC1"), "nfc2": (95, "NFC2"),
    **{f"nb{i}": (95+i, f"NB{i}") for i in range(1, 5)},
    "bl_cm": (100, "BL"), "dfca_cm": (101, "DFCA"),
    "sccat": (103, "SCCAT"), "vsccat": (104, "VSCCAT"),
    "conv": (105, "CONV"), "cythre": (106, "CYTHRE"),
    "sigce1": (107, "SIGCE(1)"), "sigct": (108, "SIGCT"),
    **{f"angle{i}_deg": (109+i, f"ANG({i})") for i in range(1, 6)},
    "effcyc1": (116, "EFFCYC(1)"), "effcyc2": (117, "EFFCYC(2)"),
    "nbord": (162, "NBORD"),
    **{f"sigce{i}": (164+i, f"SIGCE({i})") for i in range(2, 5)},
}
INTEGER_KEYS = {"nf1", "nf2", "nfc1", "nfc2", "nb1", "nb2", "nb3", "nb4", "nbord"}


def read_selected26_cylinder(data_directory):
    return load_profile('cylinders', data_directory)


def write_cylinder_config(data_directory, output_root):
    """Publish new ROOT scalars + JSON TObjString metadata; refuse replacement."""
    import numpy as np
    import uproot
    output = Path(output_root)
    if output.exists() or output.is_symlink():
        raise FileExistsError(f"Refusing to overwrite cylinder configuration: {output}")
    config = read_selected26_cylinder(data_directory)
    scalars = {key: value for key, value in config.items() if type(value) in (int, float)}
    # schema/physical flags belong in metadata, not detector constants.
    scalars.pop("schema")
    descriptor, temporary = tempfile.mkstemp(prefix=f".{output.name}.", suffix=".partial", dir=output.parent)
    os.close(descriptor)
    partial = Path(temporary)
    try:
        with uproot.recreate(partial, compression=uproot.ZSTD(5)) as root:
            types = {key: "int32" if key in INTEGER_KEYS else "float64" for key in scalars}
            tree = root.mktree("scalars", types)
            tree.extend({key: np.asarray([value], dtype=types[key]) for key, value in scalars.items()})
            root["metadata"] = json.dumps(config, sort_keys=True, allow_nan=False)
        with partial.open("rb") as stream:
            os.fsync(stream.fileno())
        verify_sources(config)
        os.link(partial, output)
    finally:
        partial.unlink(missing_ok=True)
    return config
