"""Strict, source-backed configuration for the diagnostic GRAAL_09 response.

This is the simulation ADC/direct-TDC convention. Data gains, pedestals, CBAR,
nonlinearity and timing windows are never applied to simulated deposits here.
It does not qualify the frozen GRAAL_26 detector as a 1998 detector.
"""
import json
from mc_simulation.geant4.response_data import load_profile, verify_sources
import os
from pathlib import Path
import tempfile


# One-based source records in data/base/data09.base, read with FORMAT(F15.3).
SCALAR_RECORDS = {
    "scbgo": 2, "vscbgo_GeV": 3, "thres_GeV": 4,
    "scdeb": 40, "vscdeb_GeV": 41, "debdis": 42, "dthres_GeV": 43,
    "zc3_cm": 83, "sdetof": 152, "vdetof_s": 153, "ddetof_s": 154,
}
SCALAR_KEYS = (*SCALAR_RECORDS, "dlight_cm_s", "dedxat", "historical_run")


def _channel(channel, maximum, detector):
    if type(channel) is not int or not 1 <= channel <= maximum:
        raise ValueError(f"{detector} channel must be an integer in 1..{maximum}")
    return channel - 1


def bgo_electronics(channel):
    """Crystal copy 1..480 -> LAGCRI theta/phi and DETECTB FERA address."""
    index = _channel(channel, 480, "BGO")
    return dict(theta_index=index//32+1, phi_index=index%32+1,
                fera_vsn=index//16, fera_sub=index%16)


def barrel_electronics(channel):
    """Bar 1..32 -> physical copy 101..132 and DETECTB ADC/TDC addresses."""
    index = _channel(channel, 32, "Barrel")
    return dict(physical_copy=channel+100, tdc_vsn=31+index//16,
                adc_vsn=34+index//16, fera_sub=index%16)


def read_legacy09_response(data_directory, historical_run):
    """Load converted legacy09 parameters; original archive is not required."""
    if type(historical_run) is not int or historical_run not in (1321, 1324):
        raise ValueError("Historical run must be integer 1321 or 1324")
    return load_profile(f'response09_{historical_run}', data_directory)


def write_response_config(data_directory, historical_run, output_root):
    """Publish one new ROOT config file with TTrees and JSON TObjString metadata.

    Write and close a same-directory partial, then hard-link it to the final
    name: link creation is atomic and fails if any writer already owns the
    destination. Unlike rename/replace, this cannot clobber a publication race.
    """
    import numpy as np
    import uproot

    destination = Path(output_root)
    if destination.exists() or destination.is_symlink():
        raise FileExistsError(f"Refusing to overwrite response config: {destination}")
    response = read_legacy09_response(data_directory, historical_run)
    metadata = json.dumps(response, sort_keys=True, allow_nan=False)
    descriptor, temporary = tempfile.mkstemp(prefix=f".{destination.name}.", suffix=".partial",
                                            dir=destination.parent)
    os.close(descriptor)
    partial = Path(temporary)
    try:
        with uproot.recreate(partial, compression=uproot.ZSTD(5)) as root:
            types = {key: ("int32" if key in ("dedxat", "historical_run") else "float64")
                     for key in SCALAR_KEYS}
            tree = root.mktree("scalars", types)
            tree.extend({key: np.asarray([response[key]], dtype=dtype) for key, dtype in types.items()})
            types = dict(channel="int32", x1="float64", x2="float64", x3="float64", x4="float64")
            tree = root.mktree("attenuation", types)
            rows = np.asarray(response["attenuation"], dtype=np.float64)
            tree.extend(dict(channel=np.arange(1, 33, dtype=np.int32),
                             **{f"x{i+1}": rows[:, i] for i in range(4)}))
            root["metadata"] = uproot.writing.identify.to_TObjString(metadata)
        with partial.open("rb") as stream:
            os.fsync(stream.fileno())
        verify_sources(response)
        os.link(partial, destination)
    finally:
        partial.unlink(missing_ok=True)
    return response


NEWPLAN_RECORDS = {
    "xp1_cm": (84, "XP1"), "xp2_cm": (85, "XP2"),
    "zp1_cm": (86, "ZP1"), "zp2_cm": (87, "ZP2"),
    "nf1": (92, "NF1"), "nf2": (93, "NF2"), "angle_deg": (114, "ANG(5)"),
    **{f"efficiency_{i}": (118+i, f"EFFPLA({i+1})") for i in range(4)},
}


def read_selected26_newplan(data_directory):
    return load_profile('newplan', data_directory)


def write_newplan_config(data_directory, output_root):
    """Atomically publish a new typed ROOT config; never replace an existing file."""
    import numpy as np
    import uproot

    destination = Path(output_root)
    if destination.exists() or destination.is_symlink():
        raise FileExistsError(f"Refusing to overwrite NEW_PLAN config: {destination}")
    response = read_selected26_newplan(data_directory)
    descriptor, temporary = tempfile.mkstemp(prefix=f".{destination.name}.", suffix=".partial", dir=destination.parent)
    os.close(descriptor)
    partial = Path(temporary)
    try:
        with uproot.recreate(partial, compression=uproot.ZSTD(5)) as root:
            types = {key: "int32" if key in ("nf1", "nf2") else "float64" for key in NEWPLAN_RECORDS}
            tree = root.mktree("scalars", types)
            tree.extend({key: np.asarray([response[key]], dtype=dtype) for key, dtype in types.items()})
            root["metadata"] = json.dumps(response, sort_keys=True, allow_nan=False)
        verify_sources(response)
        os.link(partial, destination)
    finally:
        partial.unlink(missing_ok=True)
    return response
