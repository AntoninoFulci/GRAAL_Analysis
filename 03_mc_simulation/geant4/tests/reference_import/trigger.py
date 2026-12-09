"""Offline reference importer; preserves original table parsing."""
import re
import hashlib
from pathlib import Path
import numpy as np
import math
from numbers import Real
from mc_simulation.geant4.tests.reference_import.legacy_response import _f15_3

ARCHIVE=Path(__file__).resolve().parents[4]/"docs/reference/fortran/prog"
def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()

def _real32(value):
    if isinstance(value, (bool, np.bool_)) or not isinstance(value, Real):
        return None
    if value < 0 or value > float(np.finfo(np.float32).max) or not math.isfinite(value):
        return None
    return float(np.float32(value))

def read_trigger_config(data_directory, period, historical_run):
    """Only selected data09/data26 record 161, FORMAT(F15.3) -> REAL."""
    if period not in ("09", "26"):
        raise ValueError("Explicit legacy period must be 09 or 26")
    if type(historical_run) is not int or historical_run <= 0 or historical_run > 2**31-1:
        raise ValueError("Explicit positive historical_run required, distinct from transport run")
    path = (Path(data_directory) / f"base/data{period}.base").resolve(strict=True)
    digest = sha256(path)
    lines = path.read_text(encoding="ascii").splitlines()
    if len(lines) < 161 or not re.search(r"!\s*ETOTTHRES(?:\s|$)", lines[160]):
        raise ValueError("Missing source ETOTTHRES record 161")
    threshold = _real32(_f15_3(lines[160]))
    if threshold is None:
        raise ValueError("Invalid source trigger threshold")
    if sha256(path) != digest:
        raise RuntimeError("Trigger database changed while reading")
    return dict(schema=1, legacy_period=period, historical_run=historical_run,
                threshold_GeV=threshold, record=161, precision="F15.3 -> IEEE binary32",
                source_path=str(path), source_sha256=digest, physics_validation=False)
