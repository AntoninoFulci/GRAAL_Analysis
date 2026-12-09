"""Offline reference importer; preserves original table parsing."""
import re
import hashlib
from pathlib import Path
import numpy as np
from mc_simulation.geant4.tests.reference_import.cylinder_config import _f15_3, _list_real
MODE="legacy09_simulated_tagger_diagnostic"

ARCHIVE=Path(__file__).resolve().parents[4]/"docs/reference/fortran/prog"
def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()

def _r(value):
    return np.float32(value)

def read_config(acquisition_run):
    if type(acquisition_run) is not int or not 0 < acquisition_run < 2**31:
        raise ValueError("Explicit positive int32 acquisition_run required")
    path = ARCHIVE / "data/base/data09.base"
    lines = path.read_text().splitlines()
    parameters = {}
    for key, record, label in (("offset_mm", 157, "XOFFMS"), ("pitch_um", 158, "PITCHMS"),
                               ("length_mm", 159, "LENMS"), ("ee_GeV", 163, "EE"),
                               ("a0_mm", 164, "A0")):
        if not re.match(r"\s*" + label + r"(?:\s|$)", lines[record-1].split("!", 1)[-1]):
            raise ValueError(f"Missing legacy09 {label} record {record}")
        parameters[key] = (_list_real if record >= 163 else _f15_3)(lines[record-1])
    parameters["pitch_mm"] = float(_r(_r(parameters.pop("pitch_um")) / _r(1000)))
    # TAG uses beam.inc constants; PREAN uses data09 values. Check both, explicitly.
    beam = (ARCHIVE / "lagdig/include/beam.inc").read_text()
    active = beam.split("#if !defined(GRAAL_EGOLD)", 1)[1].split("#endif", 1)[0]
    for name, key in (("EE", "ee_GeV"), ("A0", "a0_mm")):
        match = re.search(r"PARAMETER\(" + name + r"=([0-9.]+)\)", active)
        if not match or float(_r(float(match[1]))) != parameters[key]:
            raise ValueError("Active beam.inc and legacy09 PREAN constants differ")
    paths = [path] + [ARCHIVE / item for item in (
        "lagdig/src/tag.F", "lagdig/src/initag.F", "lagdig/src/constan.F",
        "lagdig/include/beam.inc", "lagdig/pilot.h", "prean/src/anastrip_tag.F",
        "prean/src/eg_tag_sim.F", "prean/src/swap_strip.F", "prean/src/constan.F")]
    return dict(schema=1, profile="legacy09", acquisition_run=acquisition_run,
                mode=MODE, **parameters, sources={str(p): sha256(p) for p in paths},
                precision="Fortran REAL IEEE binary32 expression operations",
                swap_odd_even=3173 <= acquisition_run < 4512,
                physics_validation=False)
