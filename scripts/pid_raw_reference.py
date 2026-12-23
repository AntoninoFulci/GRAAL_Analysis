"""Offline data-period reference masks for measured h70 candidates.

These are historical selections, never particle truth. The caller supplies one
verified acquisition folder, the h70 run(s), and aligned original candidate
slots. Event-level selections such as the Stage 01 tagger requirement are
deliberately separate. Monte Carlo uses other contours and routing.
"""
from functools import cache
from pathlib import Path
import re

import numpy as np


CUTS = Path(__file__).resolve().parents[1] / "01_pre_analysis" / "cuts"
DETECTORS = {"central": "Cnt", "forward": "Fwd"}
SPECIES = ("proton", "pion", "neutron", "deuteron", "photon")


@cache
def cut_vertices(period, detector, species):
    """Read the actual ordered SetPoint calls without executing C++ macros."""
    if (detector not in DETECTORS or species not in ("proton", "pion", "deuteron")
            or not re.fullmatch(r"\d{4}_(?:d|fuv|uv|vis)\d*", period)):
        raise ValueError("invalid period, detector or contour species")
    name = f"{species.title()}{DETECTORS[detector]}Cut_{period}"
    path = CUTS / f"{name}.cpp"
    text = path.read_text()
    initial = re.findall(r'new\s+TCutG\(\s*"([^"]+)"\s*,\s*(\d+)\s*\)', text)
    points = re.findall(r"^\s*cutg->SetPoint\(\s*(\d+)\s*,\s*([^,]+),\s*([^)]*)\);", text, re.M)
    # TGraph::SetPoint expands the graph. DeuteronFwdCut_2002_d1 starts
    # with 16 allocated points, then actually sets 18.
    if (len(initial) != 1 or initial[0][0] != name or int(initial[0][1]) > len(points)
            or len(points) < 3 or len(points) != text.count("SetPoint")
            or any(int(i) != j for j, (i, _, _) in enumerate(points))):
        raise ValueError(f"invalid PID contour: {path}")
    vertices = tuple((float(x), float(y)) for _, x, y in points)
    if not np.isfinite(vertices).all():
        raise ValueError(f"nonfinite PID contour: {path}")
    return vertices


def _inside(x, y, vertices):
    """ROOT TMath::IsInside crossing order and inequalities, including edges."""
    result = np.zeros(x.shape, dtype=bool)
    xj, yj = vertices[-1]
    for xi, yi in vertices:
        if yj != yi:
            crossing = (yi < y) != (yj < y)
            result ^= crossing & (xi + (y - yi) / (yj - yi) * (xj - xi) < x)
        xj, yj = xi, yi
    return result


def reference_masks(period, detector, run, code, *, dedx, tof, energy=None):
    """Evaluate the measured-data branches of PreAnalysis.C on 1-D arrays.

    code = Itipo_track centrally or Iass_trf after validated legacy lookup
    forward. Use Eclusc_track [GeV], Dedx_track or De_trf [MeV], TOF [ns].
    run may be scalar. Required nonfinite measurements are unsupported.

    polygon_* records independent charged contours before precedence and beta
    gates. Species masks count historical particles (pion angles, deuteron
    four-vectors). Forward masks may overlap. Unknown includes unsupported
    slots, while supported includes eligible slots outside all contours.
    """
    code, run = np.asarray(code), np.asarray(run)
    if detector not in DETECTORS or code.ndim != 1 or code.dtype.kind not in "iu":
        raise ValueError("expected central or forward and a 1-D integer code array")
    if run.dtype.kind not in "iu" or run.shape not in ((), code.shape) or np.any(run <= 0):
        raise ValueError("invalid run identifiers")
    if detector == "forward" and (np.any(code < 0) or np.any(code > 255)):
        raise ValueError("invalid forward association")

    def signal(values):
        array = np.asarray(values, dtype=np.float64)
        if array.shape != code.shape:
            raise ValueError("missing or misaligned candidate signal")
        return array

    y = signal(dedx)
    central = detector == "central"
    x = signal(energy if central else tof)
    finite = np.isfinite(x)
    if central:
        neutral = (code == 11) & finite
        charged = ((code == 13) | (code == 14)) & finite & np.isfinite(y)
    else:
        neutral = (code == 1) & finite
        excluded = (run > 4577) & (run < 4606)
        charged = (code != 1) & finite & np.isfinite(y) & ~excluded

    def contour(species):
        mask = np.zeros(code.shape, dtype=bool)
        if not central and np.all(excluded) and period == "2005_d1":
            return mask
        vertices = cut_vertices(period, detector, species)
        mask[charged] = _inside(x[charged], y[charged], vertices)
        return mask

    p = contour("proton")
    pi = contour("pion")
    d = (contour("deuteron") if not central and period.split("_")[-1].startswith("d")
         else np.zeros_like(p))
    result = dict(polygon_proton=p, polygon_pion=pi, polygon_deuteron=d,
                  supported=neutral | charged)
    if central:
        mass = 0.9382720813
        result.update(proton=p & ((x + mass) ** 2 >= mass ** 2), pion=pi & ~p,
                      deuteron=d, photon=neutral, neutron=np.zeros_like(p))
    else:
        # Association 1 uses the 335 cm neutral path; association 5 uses the
        # same path for charged tracks. No beta gate for pion angles.
        distance = np.where((code == 5) | (code == 1), 335., 301.53)
        with np.errstate(divide="ignore", invalid="ignore"):
            beta = distance / (x * 29979245800. * 1.e-9)
        physical = (1 - beta * beta) > 0
        result.update(proton=p & physical, pion=pi, deuteron=d & physical,
                      photon=neutral & (x >= 7.5) & (x < 12),
                      neutron=neutral & (x >= 12) & physical)
    count = sum(result[species].astype(np.uint8) for species in SPECIES)
    result.update(ambiguous=count > 1, unknown=count == 0)
    return result


def overlap(reference, selected, eligible=None):
    """Paired, per-species agreement counts. No inferred efficiency or purity."""
    reference, selected = np.asarray(reference), np.asarray(selected)
    eligible = np.ones_like(reference, dtype=bool) if eligible is None else np.asarray(eligible)
    if any(a.ndim != 1 or a.dtype != bool or a.shape != reference.shape
           for a in (reference, selected, eligible)):
        raise ValueError("expected aligned 1-D boolean masks")
    both = int(np.count_nonzero(eligible & reference & selected))
    manual = int(np.count_nonzero(eligible & reference))
    ml = int(np.count_nonzero(eligible & selected))
    n = int(np.count_nonzero(eligible))
    union = manual + ml - both
    return dict(n_compared=n, n_excluded=reference.size - n, both=both,
                manual_only=manual - both, ml_only=ml - both, neither=n - union,
                n_manual=manual, n_ml=ml, n_union=union,
                jaccard=both / union if union else None,
                common_over_manual=both / manual if manual else None,
                common_over_ml=both / ml if ml else None)
