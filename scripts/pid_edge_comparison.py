"""Paired h70 PID comparisons around fixed historical boundaries.

Geometric proximity and additional selections are descriptive. Neither
establishes the species of a candidate or a gain in physical efficiency.
"""
import numpy as np

from scripts.pid_raw_reference import _inside, cut_vertices, overlap


def _vector(values):
    a = np.asarray(values)
    if a.ndim != 1 or a.dtype.kind not in "fiu" or not np.isfinite(a).all():
        raise ValueError("expected a finite numeric vector")
    return a.astype(float, copy=False)


def signed_polygon_distance(x, y, vertices):
    """Nearest finite edge after scaling each axis by the polygon's own span.

    Negative inside, positive outside. Distances within 32 binary64 epsilons
    of a segment are set to zero to absorb projection roundoff. Actual manual
    acceptance, including edge conventions, comes from the caller's PID mask.
    """
    x, y = _vector(x), _vector(y)
    v = np.asarray(vertices, dtype=float)
    if x.shape != y.shape:
        raise ValueError("misaligned polygon coordinates")
    if v.ndim != 2 or v.shape[1] != 2 or len(v) < 3 or not np.isfinite(v).all():
        raise ValueError("invalid polygon vertices")
    span = np.ptp(v, axis=0)
    if (not np.all(np.isfinite(span) & (span > 0))
            or np.linalg.matrix_rank((v - v[0]) / span) < 2):
        raise ValueError("degenerate polygon")

    # One vector per operation, independent of the number of segments.
    nearest = np.full(x.shape, np.inf)
    for i, (ax, ay) in enumerate(v):
        dx, dy = (v[i - 1] - v[i]) / span
        length2 = dx * dx + dy * dy
        if length2 == 0:  # repeated vertex or explicitly closed polygon
            continue
        px, py = (x - ax) / span[0], (y - ay) / span[1]
        t = np.clip((px * dx + py * dy) / length2, 0., 1.)
        np.minimum(nearest, np.hypot(px - t * dx, py - t * dy), out=nearest)
    nearest[_inside(x, y, v)] *= -1
    nearest[np.abs(nearest) <= 32 * np.finfo(float).eps] = 0.
    return nearest


def candidate_distance(period, detector, species, *, dedx=None, energy=None, tof=None):
    """Charged distances are dimensionless. Forward neutral distances are in ns."""
    if detector == "neutral":
        t = _vector(tof)
        if species == "neutron":
            return 12. - t
        if species == "photon":
            # The neutron branch has precedence starting at exactly 12 ns.
            return np.maximum(7.5 - t, t - 12.)
        raise ValueError("no such neutral PID boundary")
    vertices = cut_vertices(period, detector, species)
    x = energy if detector == "central" else tof
    return signed_polygon_distance(x, dedx, vertices)


def comparison(manual, ml, other_manual, distance, edges, eligible=None, other_ml=None):
    """Compare two masks for one species on the same candidate identities.

    other_manual and other_ml are unions over *other* species. Ambiguous
    historical hits including this species count as selected by the manual
    method. A loss is classified as a switch only if another ML species was
    selected. Without other_ml the destination of losses is unknown.

    Signed bins partition the sample by side and min_abs < |d| <= max_abs,
    plus a separate exact-edge bin. Bands are cumulative |d| <= radius.
    All rates are fractions. Use distance=None and edges=[] for counts alone.
    """
    manual, ml, other_manual = map(np.asarray, (manual, ml, other_manual))
    eligible = np.ones_like(manual, bool) if eligible is None else np.asarray(eligible)
    if other_ml is not None:
        other_ml = np.asarray(other_ml)
    for mask in (manual, ml, other_manual, eligible, other_ml):
        if mask is not None and (mask.ndim != 1 or mask.dtype != bool or mask.shape != manual.shape):
            raise ValueError("expected aligned 1-D boolean masks")
    edges = _vector(edges)
    if np.any(edges <= 0) or np.any(np.diff(edges) <= 0):
        raise ValueError("distance edges must be positive and strictly increasing")

    unknown = ~manual & ~other_manual
    switched = manual & ~ml & other_ml if other_ml is not None else None

    def counts(mask):
        result = overlap(manual, ml, mask)
        n = result["n_compared"]
        before = result["n_manual"]
        gained = result["ml_only"]
        lost = result["manual_only"]
        prior_unknown = int(np.count_nonzero(mask & unknown))
        recovered = int(np.count_nonzero(mask & unknown & ml))
        to_other = int(np.count_nonzero(mask & switched)) if switched is not None else None
        net = gained - lost
        result.update(
            n_unknown_manual=prior_unknown, from_unknown=recovered, from_other=gained - recovered,
            to_other=to_other, to_unknown=lost - to_other if to_other is not None else None,
            recovered_over_unknown=recovered / prior_unknown if prior_unknown else None,
            net_gain=net, net_over_manual=net / before if before else None,
            net_over_compared=net / n if n else None,
        )
        return result

    result = dict(overall=counts(eligible), bins=[], bands=[])
    if distance is None:
        if edges.size:
            raise ValueError("distance required for nonempty edges")
        return result
    distance = _vector(distance)
    if distance.shape != manual.shape:
        raise ValueError("misaligned distance")
    radius = np.abs(distance)
    for edge in edges.tolist():
        result["bands"].append(dict(radius=edge, **counts(eligible & (radius <= edge))))

    def intervals(side, sign):
        limits = [0., *edges.tolist(), None]
        bins = []
        for low, high in zip(limits, limits[1:]):
            mask = eligible & sign & (radius > low)
            if high is not None:
                mask &= radius <= high
            bins.append(dict(side=side, min_abs=low, max_abs=high, **counts(mask)))
        return bins

    boundary = dict(side="edge", min_abs=0., max_abs=0., **counts(eligible & (distance == 0)))
    result["bins"] = [*reversed(intervals("inside", distance < 0)), boundary,
                      *intervals("outside", distance > 0)]
    return result
