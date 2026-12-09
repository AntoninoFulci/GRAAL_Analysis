"""Pure identity audits and independent kinematic PID-control hypotheses.

Filesystem and ROOT operations belong to the wrapper. Optional signal
availability is inventoried separately from the kinematic hypotheses. Historical
source semantics do not establish which build produced any measured h70 file.
"""
from dataclasses import dataclass, replace
import itertools
import math
from numbers import Integral, Real
from types import MappingProxyType
from typing import Mapping

import numpy as np
from graal_common.physics.channels import M_PI0, M_ETA

ROLE_MAP = {'1321': 'training', '1324': 'tuning', '1325': 'calibration',
            '1326': 'calibration', '1328': 'test', '1329': 'test', '1322': 'excluded'}
ALLOWED_ROLES = frozenset({'training', 'tuning'})
PILOT_WINDOWS = {
    '1321': [[0, 8192], [146403, 154595], [292806, 300998], [439209, 447401]],
    '1324': [[0, 8192], [162001, 170193], [324003, 332195], [486004, 494196]],
}
KNOWN_ENTRY_COUNTS = {'1321': 585613, '1324': 648006}
# Identity/topology/direction fields only. Signals shared by charged and neutral
# slots are deliberately deferred to Task 2's isolated hypothesis/signal boundary.
DOMAIN_SCHEMA = {
    'Nass_3': (291, {'Itipo_track': 1, 'Iass_3': 3, 'I_bar_track': 1,
                     'Thet_centr_track': 1, 'Phi_centr_track': 1}),
    'Nparf': (90, {'Index_trf': 1, 'Theta_trf': 1, 'Phi_trf': 1}),
    'Nbclus': (30, {'Mclus': 1, 'Tetclus': 1, 'Phiclus': 1}),
    'Nbclus_sp': (30, {'Mclus_sp': 1, 'Tetclus_sp': 1, 'Phiclus_sp': 1}),
    'Nbar': (32, {'Ibar': 1}),
    'Nb_traces_cyl': (5, {'Teta_trace_cyl': 1, 'Phi_trace_cyl': 1}),
    'N_traf': (90, {'Iass_trf': 1, 'Ind_traf': 3}),
    'Nppln2': (20, {'X_pc': 1, 'Y_pc': 1}),
    'M_wal': (24, {'Wal_par': 8}),
    'Nshow': (16, {'Tetshow': 1, 'Phishow': 1}),
}
IDENTITY_FIELDS = tuple(dict.fromkeys(['Idrun', 'Idevt'] + [
    field for count, (_, fields) in DOMAIN_SCHEMA.items() for field in (count, *fields)]))


@dataclass(frozen=True)
class InputIdentity:
    sha256: str
    canonical_path: str
    aliases: tuple[str, ...]
    run: int
    role: str
    size_bytes: int
    prior_pid_use: str

    def __post_init__(self):
        object.__setattr__(self, 'aliases', tuple(self.aliases))


@dataclass(frozen=True, order=True)
class EventKey:
    sha256: str
    run: int
    source_entry: int
    event_number: int | None


@dataclass(frozen=True)
class CandidateKey:
    event: EventKey
    detector: str
    original_slot: int


@dataclass(frozen=True)
class CandidateAudit:
    key: CandidateKey
    direction_source: str
    raw_refs: Mapping[str, int | None]
    physical_barrel_id: int | None
    issues: tuple[str, ...]
    physical_uniqueness: str = 'unproven'

    def __post_init__(self):
        object.__setattr__(self, 'raw_refs', MappingProxyType(dict(self.raw_refs)))

    @property
    def technical_valid(self):
        """An audit with no recorded issues; this never certifies physics."""
        return not self.issues


def integer(value):
    return isinstance(value, Integral) and not isinstance(value, bool)


def validate_split(manifest: dict) -> None:
    """Validate frozen role/budget values without accessing any filesystem."""
    if manifest.get('schema') != 1 or manifest.get('role_map') != ROLE_MAP:
        raise ValueError('invalid frozen role map/schema')
    pilot = manifest.get('pilot', {})
    if (pilot.get('windows') != PILOT_WINDOWS or
            pilot.get('known_entry_counts') != KNOWN_ENTRY_COUNTS or
            pilot.get('chunk_size') != 1024 or pilot.get('max_entries_per_run') != 32768):
        raise ValueError('invalid frozen pilot bounds')
    inputs = manifest.get('inputs')
    if not isinstance(inputs, list) or not inputs:
        raise ValueError('manifest inputs must be nonempty')
    content = {}
    for item in inputs:
        if not isinstance(item, dict):
            raise ValueError('invalid input identity')
        run, role = item.get('run'), item.get('role')
        if not integer(run) or ROLE_MAP.get(str(run)) != role:
            raise ValueError('invalid input run/role')
        digest = item.get('sha256', '')
        if (not isinstance(digest, str) or len(digest) != 64 or
                any(c not in '0123456789abcdef' for c in digest)):
            raise ValueError('invalid SHA256 identity')
        if not integer(item.get('size_bytes')) or item['size_bytes'] < 0:
            raise ValueError('invalid input size')
        if not isinstance(item.get('canonical_path'), str) or not item['canonical_path']:
            raise ValueError('missing canonical path')
        if (not isinstance(item.get('aliases', []), list) or
                any(not isinstance(a, str) or not a for a in item.get('aliases', []))):
            raise ValueError('invalid input aliases')
        if not isinstance(item.get('prior_pid_use'), str) or not item['prior_pid_use']:
            raise ValueError('missing prior PID-use evidence')
        identity = (run, role, item['size_bytes'])
        if digest in content and content[digest] != identity:
            raise ValueError('content identity has conflicting run/role/size')
        content[digest] = identity


def event_issues(row: dict, source: InputIdentity, entry: int) -> tuple[str, ...]:
    """Event-level cutflow reasons survive even when no candidates exist."""
    issues = []
    if not integer(entry) or entry < 0:
        raise ValueError('invalid source entry')
    if row.get('Idrun') != source.run:
        raise ValueError('run disagreement between event and input identity')
    if not integer(row.get('Idevt')) or row['Idevt'] < 0:
        issues.append('unaudited:event_number')
    for count, (capacity, fields) in DOMAIN_SCHEMA.items():
        if count not in row:
            issues.append(f'unaudited:{count}')
            continue
        n = row[count]
        if not integer(n) or not 0 <= n <= capacity:
            issues.append(f'invalid_count:{count}')
            continue
        for field, width in fields.items():
            if field not in row:
                issues.append(f'unaudited:{field}')
                continue
            values = row[field]
            try:
                valid = len(values) == n
                if width != 1:
                    valid = valid and all(len(v) == width for v in values)
            except TypeError:
                valid = False
            if not valid:
                issues.append(f'invalid_shape:{field}')
                continue
            elements = [v for part in values for v in part] if width != 1 else values
            integral_fields = {'Itipo_track', 'Iass_3', 'I_bar_track', 'Mclus', 'Mclus_sp',
                               'Ibar', 'Index_trf', 'Iass_trf', 'Ind_traf'}
            supported = (all(integer(v) for v in elements) if field in integral_fields else
                         all(isinstance(v, Real) and not isinstance(v, bool) for v in elements))
            if not supported:
                issues.append(f'unsupported_schema:{field}')
    return tuple(issues)


def _at(row, field, slot):
    values = row.get(field)
    try:
        return values[slot] if values is not None and slot < len(values) else None
    except (TypeError, KeyError, IndexError):
        return None


def _reference(value, domain, count, issues):
    if not integer(value) or value < 0 or (integer(count) and value > count):
        issues.append(f'out_of_domain:{domain}')
        return None
    return value


def _direction_issues(theta, phi):
    try:
        if not (math.isfinite(theta) and math.isfinite(phi)):
            return ['nonfinite_direction']
    except TypeError:
        return ['unaudited:direction']
    result = []
    if not 0 <= theta <= 180:
        result.append('out_of_domain:theta')
    if not 0 <= phi <= 360:
        result.append('out_of_domain:phi')
    return result


def audit_event(row: dict, source: InputIdentity, entry: int) -> list[CandidateAudit]:
    """Check raw domains before lookups, retaining every declared original slot.

    Missing/invalid domains quarantine the whole event; no partially checked
    schema can appear as all-valid. Count-overflow events preserve at most the
    fixed schema capacity. ``event_issues`` retains reasons for empty events.
    """
    common = event_issues(row, source, entry)
    number = row.get('Idevt')
    key = EventKey(source.sha256, source.run, entry, number if integer(number) and number >= 0 else None)
    audits = []
    for detector, count_name, capacity in [('central', 'Nass_3', 291), ('forward', 'Nparf', 90)]:
        count = row.get(count_name)
        if not integer(count) or count < 0:
            continue
        for slot in range(min(count, capacity)):
            issues = list(common)
            refs = {}; physical = None; direction = 'unavailable'
            if detector == 'central':
                raw = _at(row, 'Iass_3', slot)
                try:
                    bgo, barrel, cylinder = raw if len(raw) == 3 else (None, None, None)
                except TypeError:
                    bgo = barrel = cylinder = None
                refs.update(bgo=bgo, barrel=barrel, cylinder=cylinder)
                normal, sp = row.get('Nbclus'), row.get('Nbclus_sp')
                bgo_count = normal + sp if integer(normal) and integer(sp) else None
                b = _reference(bgo, 'bgo', bgo_count, issues)
                bar = _reference(barrel, 'barrel', row.get('Nbar'), issues)
                cyl = _reference(cylinder, 'cylinder', row.get('Nb_traces_cyl'), issues)
                if bar and not any(reason in common for reason in (
                        'invalid_count:Nbar', 'invalid_shape:Ibar', 'unaudited:Ibar',
                        'unsupported_schema:Ibar', 'invalid_shape:Iass_3', 'unsupported_schema:Iass_3')):
                    mapped = _at(row, 'Ibar', bar - 1)
                    if not integer(mapped) or not 1 <= mapped <= 32:
                        issues.append('out_of_domain:physical_barrel_id')
                    else:
                        physical = mapped
                        if _at(row, 'I_bar_track', slot) != mapped:
                            issues.append('barrel_id_mismatch')
                elif bar == 0 and _at(row, 'I_bar_track', slot) not in (0, None):
                    issues.append('barrel_id_mismatch')
                kind = _at(row, 'Itipo_track', slot)
                if all(v is not None for v in (b, bar, cyl)):
                    expected = 1 + int(cyl > 0) + 2 * int(bar > 0) + 10 * int(b > 0)
                    if kind != expected:
                        issues.append('type_direction_mismatch')
                if not integer(kind) or kind not in (1, 2, 3, 4, 11, 12, 13, 14):
                    issues.append('unsupported_type')
                direction = 'chamber' if cyl else ('bgo' if b else 'unavailable')
                if direction == 'unavailable':
                    issues.append('unaudited:direction_source')
                issues.extend(_direction_issues(_at(row, 'Thet_centr_track', slot),
                                                _at(row, 'Phi_centr_track', slot)))
            else:
                association = _at(row, 'Index_trf', slot)
                refs['association'] = association
                index = _reference(association, 'association', row.get('N_traf'), issues)
                if index == 0:
                    # Production's LegacyAssociationIndex(0) remains untouched.
                    issues.append('legacy_zero_index_quarantined')
                if index and not any(reason in common for reason in (
                        'invalid_count:N_traf', 'invalid_shape:Ind_traf', 'unaudited:Ind_traf',
                        'unsupported_schema:Ind_traf')):
                    components = _at(row, 'Ind_traf', index - 1)
                    if components is not None and len(components) == 3:
                        for name, ref, count_field in zip(('pc', 'ow', 'rw'), components,
                                                        ('Nppln2', 'M_wal', 'Nshow')):
                            refs[name] = ref
                            _reference(ref, name, row.get(count_field), issues)
                direction = 'forward'
                issues.extend(_direction_issues(_at(row, 'Theta_trf', slot), _at(row, 'Phi_trf', slot)))
            audits.append(CandidateAudit(CandidateKey(key, detector, slot), direction, refs,
                                         physical, tuple(dict.fromkeys(issues))))
    # Shared raw rows and shared physical bars are different diagnostics. Neither
    # triggers a candidate merge nor proves two candidates are one particle.
    flags = [[] for _ in audits]
    for i, first in enumerate(audits):
        for j in range(i + 1, len(audits)):
            second = audits[j]
            if first.key.detector != second.key.detector:
                continue
            for name, ref in first.raw_refs.items():
                if integer(ref) and ref > 0 and ref == second.raw_refs.get(name):
                    flags[i].append(f'shared_reference:{name}'); flags[j].append(f'shared_reference:{name}')
            if first.physical_barrel_id is not None and first.physical_barrel_id == second.physical_barrel_id:
                flags[i].append('shared_physical_barrel_id'); flags[j].append('shared_physical_barrel_id')
    return [replace(a, issues=tuple(dict.fromkeys((*a.issues, *flag)))) for a, flag in zip(audits, flags)]


def angular_proximity(row: dict, audits: list[CandidateAudit]) -> list[dict]:
    """All defined pair separations, including central/forward; no quality cut."""
    directions = []
    for audit in audits:
        central = audit.key.detector == 'central'; slot = audit.key.original_slot
        theta = _at(row, 'Thet_centr_track' if central else 'Theta_trf', slot)
        phi = _at(row, 'Phi_centr_track' if central else 'Phi_trf', slot)
        if _direction_issues(theta, phi):
            continue
        t, p = math.radians(theta), math.radians(phi)
        directions.append((audit.key, (math.sin(t) * math.cos(p), math.sin(t) * math.sin(p), math.cos(t))))
    results = []
    for i, (first, u) in enumerate(directions):
        for second, v in directions[i + 1:]:
            cosine = sum(a * b for a, b in zip(u, v))
            results.append(dict(first=first, second=second,
                                separation_deg=math.degrees(math.acos(max(-1., min(1., cosine))))))
    return results


class EventIdentityAudit:
    """Separate exact-key double counting from unresolved event-number reuse."""
    def __init__(self):
        self._keys = set()
        self._numbers = {}
        self._collisions = []

    def add(self, key: EventKey):
        if key in self._keys:
            raise ValueError('duplicate event key')
        self._keys.add(key)
        if key.event_number is None:
            self._collisions.append({'reason': 'missing_event_number', 'key': key})
            return
        number = (key.run, key.event_number)
        if number in self._numbers:
            self._collisions.append({'reason': 'potential_correlated_copy_or_event_number_reuse',
                                     'first': self._numbers[number], 'second': key})
        else:
            self._numbers[number] = key

    def report(self):
        return dict(distinct_event_keys=len(self._keys),
                    potential_event_number_reuse=sum(c['reason'] != 'missing_event_number' for c in self._collisions),
                    unresolved_diagnostics=list(self._collisions), labels_permitted=False,
                    resolution_required=bool(self._collisions), physical_uniqueness='unproven')


# Audited algebra ported from dated diagnostic scripts, never imported at runtime.
# diagnose_controls.py SHA256 bdbc682a8c20c5961f902519fecac06aa77c9f2d484ce526063069afc733784f
# diagnose_three_directions.py SHA256 87edf5838a14cc905183a653bc240fda54956ac25e1655bd5329746b1bdf9516
# Preserve these diagnostic/historical masses, distinct from rounded common masses.
MP = 0.9382720813
MPI = 0.13957039
MN = 0.939485
CONDITION_BOUND = 1.e6
CONTROL_FIELDS = tuple(dict.fromkeys((*IDENTITY_FIELDS, 'Ncstrip', 'Eg_tag_strip',
    'Eclusc_track', 'Dedx_track', 'T_bar_track', 'Tof_trf', 'De_trf')))


@dataclass(frozen=True)
class ThreeDirectionResult:
    condition: float | None
    determinant: float | None
    momenta: tuple[float, ...] | None
    residuals: tuple[float, ...] | None
    ranking: tuple[tuple[int, ...], ...]
    gap: float | None
    status: str


@dataclass(frozen=True)
class ControlHypothesis:
    event: EventKey
    candidate_keys: tuple[CandidateKey, ...]
    photon_keys: tuple[CandidateKey, ...]
    channel: str
    four_vectors: dict
    residuals: dict
    alternatives: dict
    issues: tuple[str, ...]


def unit(theta_deg: float, phi_deg: float) -> np.ndarray:
    """Unit lab direction from degrees; negative azimuths are periodic."""
    if not (_finite(theta_deg) and _finite(phi_deg)) or not 0 <= theta_deg <= 180:
        raise ValueError('invalid angular direction')
    theta, phi = math.radians(theta_deg), math.radians(phi_deg)
    return np.array([math.sin(theta)*math.cos(phi), math.sin(theta)*math.sin(phi), math.cos(theta)])


def mass2(q: np.ndarray) -> float:
    """Signed invariant in GeV squared, with four-vector order (E,px,py,pz)."""
    q = np.asarray(q, dtype=float)
    if q.shape != (4,):
        raise ValueError('four-vector must have four components')
    return float(q[0]**2 - np.dot(q[1:], q[1:]))


def _finite(value):
    return isinstance(value, Real) and not isinstance(value, bool) and math.isfinite(value)


def solve_three(directions: np.ndarray, eg_gev: float) -> ThreeDirectionResult:
    """Solve all three pππ assignments; ranking is a dependent diagnostic.

    Rows of directions are original slot-ordered unit vectors. Equal absolute
    residuals within 1e-12 GeV share one numerical ranking group. No assignment
    becomes a species label. Conditioning measures numerical admissibility.
    """
    empty = dict(condition=None, determinant=None, momenta=None, residuals=None, ranking=(), gap=None)
    if not _finite(eg_gev) or eg_gev <= 0:
        return ThreeDirectionResult(**empty, status='invalid_beam')
    try:
        directions = np.asarray(directions, dtype=float)
    except (ValueError, TypeError):
        return ThreeDirectionResult(**empty, status='invalid_directions')
    if (directions.shape != (3, 3) or not np.all(np.isfinite(directions)) or
            not np.allclose(np.linalg.norm(directions, axis=1), 1., atol=1e-8, rtol=0)):
        return ThreeDirectionResult(**empty, status='invalid_directions')
    matrix = directions.T
    try:
        condition = float(np.linalg.cond(matrix))
        determinant = float(np.linalg.det(matrix))
        empty.update(condition=condition if math.isfinite(condition) else None,
                     determinant=determinant if math.isfinite(determinant) else None)
        if not math.isfinite(condition) or condition >= CONDITION_BOUND:
            return ThreeDirectionResult(**empty, status='ill_conditioned')
        momenta = np.linalg.solve(matrix, [0., 0., eg_gev])
    except np.linalg.LinAlgError:
        return ThreeDirectionResult(**empty, status='numerical_failure')
    residuals = []
    for proton in range(3):
        masses = np.full(3, MPI); masses[proton] = MP
        residuals.append(float(np.sum(np.hypot(momenta, masses))-eg_gev-MP))
    if not np.all(np.isfinite(momenta)) or not all(math.isfinite(r) for r in residuals):
        return ThreeDirectionResult(**empty, status='nonfinite_solution')
    ordered = sorted(range(3), key=lambda i: abs(residuals[i]))
    groups = []
    for index in ordered:
        if groups and abs(abs(residuals[index])-abs(residuals[groups[-1][0]])) <= 1e-12:
            groups[-1].append(index)
        else:
            groups.append([index])
    gap = 0. if len(groups[0]) > 1 else abs(residuals[ordered[1]])-abs(residuals[ordered[0]])
    return ThreeDirectionResult(empty['condition'], empty['determinant'], tuple(map(float, momenta)),
        tuple(residuals), tuple(tuple(sorted(group)) for group in groups), float(gap),
        'ok' if np.all(momenta > 0) else 'nonpositive_momenta')


def _candidate_direction(row, audit):
    central = audit.key.detector == 'central'
    slot = audit.key.original_slot
    theta = _at(row, 'Thet_centr_track' if central else 'Theta_trf', slot)
    phi = _at(row, 'Phi_centr_track' if central else 'Phi_trf', slot)
    blocking = [issue for issue in audit.issues
                if not issue.startswith('shared_reference:') and issue != 'shared_physical_barrel_id']
    if blocking or _direction_issues(theta, phi):
        return None
    return unit(theta, phi)


def _vector(value):
    return tuple(map(float, value)) if value is not None else None


def _direction_residual(prediction, measured):
    """Lab-z projected tangent basis, lab-x fallback at a beam-axis pole.

    A coordinate-plane projection within 32 float64 eps of zero is numerically
    undefined for unit directions. Preserve the predicted direction and mark
    the residual pair null so covariance consumers can skip it explicitly.
    """
    if prediction is None:
        return dict(predicted_direction=None, direction_tangent_rad=None), ('missing_prediction',)
    norm = float(np.linalg.norm(prediction[1:]))
    if norm == 0:
        return dict(predicted_direction=None, direction_tangent_rad=None), ('zero_missing_momentum',)
    if not np.all(np.isfinite(prediction)) or prediction[0] <= 0 or not math.isfinite(norm):
        return dict(predicted_direction=None, direction_tangent_rad=None), ('nonphysical_prediction',)
    predicted = prediction[1:]/norm
    result = dict(predicted_direction=_vector(predicted), direction_tangent_rad=None)
    if measured is None:
        return result, ('undefined_charged_direction',)
    dot = float(np.clip(np.dot(measured, predicted), -1., 1.))
    if dot < 0 and np.linalg.norm(np.cross(measured, predicted)) <= 1e-12:
        return result, ('antipodal_direction',)
    axis = np.array([0., 0., 1.])
    basis = axis - np.dot(axis, predicted)*predicted
    if np.linalg.norm(basis) <= 1e-12:
        axis = np.array([1., 0., 0.])
        basis = axis - np.dot(axis, predicted)*predicted
    basis /= np.linalg.norm(basis)
    companion = np.cross(predicted, basis)
    numerators = (float(np.dot(measured, basis)), float(np.dot(measured, companion)))
    projection_tolerance = 32 * np.finfo(float).eps
    undefined = tuple(f'undefined_tangent_component:{index}'
                      for index, numerator in enumerate(numerators)
                      if math.hypot(numerator, dot) <= projection_tolerance)
    if undefined:
        return result, undefined
    result['direction_tangent_rad'] = tuple(math.atan2(numerator, dot) for numerator in numerators)
    return result, ()


def _tagger(row):
    count = row.get('Ncstrip'); energies = row.get('Eg_tag_strip')
    if not integer(count) or not 0 <= count <= 128 or not isinstance(energies, (list, tuple)) or len(energies) != count:
        return None, ('invalid_tagger_schema',)
    if count != 1:
        return None, ('tagger_not_exactly_one',)
    if not _finite(energies[0]) or energies[0] <= 0:
        return None, ('invalid_beam',)
    return float(energies[0]), ()


def control_event_issues(row: dict) -> tuple[str, ...]:
    """Beam failures survive even when an event contains no candidate slots."""
    return _tagger(row)[1]


def _association(row, audit):
    index = audit.raw_refs.get('association')
    count = row.get('N_traf')
    if not integer(count) or not integer(index) or not 1 <= index <= count:
        return None
    return _at(row, 'Iass_trf', index-1)


def _hypothesis(event, candidates, photons, channel, vectors, residuals, alternatives, issues):
    return ControlHypothesis(event, tuple(a.key for a in candidates), tuple(a.key for a in photons),
        channel, vectors, residuals, alternatives, tuple(dict.fromkeys(issues)))


def build_controls(row: dict, audits: list[CandidateAudit]) -> list[ControlHypothesis]:
    """All observed photon pairs/matches, charged triples and nπ alternatives.

    Target E/dE/dx/TOF is unused. Type and association describe topology only.
    Invalid objects retain combinations and reasons with undefined quantities.
    Caller retains event-level identity/audit failures even for empty events.
    """
    if not audits:
        return []
    event = audits[0].key.event
    if any(a.key.event != event for a in audits) or len({a.key for a in audits}) != len(audits):
        raise ValueError('mixed event or repeated candidate keys')
    eg, issues = _tagger(row)
    if issues:
        return [_hypothesis(event, audits, (), 'event_failure', {}, {}, {}, issues)]
    initial = np.array([eg+MP, 0., 0., eg])
    charged, photons, neutrons = [], [], []
    for audit in audits:
        if audit.key.detector == 'central':
            kind = _at(row, 'Itipo_track', audit.key.original_slot)
            if kind in (13, 14):
                charged.append(audit)
            elif kind == 11:
                photons.append(audit)
        else:
            association = _association(row, audit)
            if association == 1:
                neutrons.append(audit)
            elif integer(association) and association != 1 and not 4577 < event.run < 4606:
                charged.append(audit)
    results = []
    for pair in itertools.combinations(photons, 2):
        vectors, failures = [], []
        for photon in pair:
            failures.extend(photon.issues)
            direction = _candidate_direction(row, photon)
            energy = _at(row, 'Eclusc_track', photon.key.original_slot)
            if not _finite(energy) or energy <= 0:
                failures.append('invalid_neutral_energy' if energy is not None else 'missing_neutral_energy')
            vectors.append(np.r_[energy, energy*direction] if direction is not None and _finite(energy) and energy > 0 else None)
        pair_vector = sum(vectors) if all(v is not None for v in vectors) else None
        missing = initial-pair_vector if pair_vector is not None else None
        pair_mass2 = mass2(pair_vector) if pair_vector is not None else None
        pair_mass = math.sqrt(pair_mass2) if pair_mass2 is not None and pair_mass2 >= 0 else None
        if pair_mass2 is not None and pair_mass2 < 0:
            failures.append('negative_pair_mass2')
        # Retain an unmatched pair when no charged direction exists.
        targets = charged or [None]
        for target in targets:
            direction = _candidate_direction(row, target) if target else None
            residuals, reasons = _direction_residual(missing, direction)
            residuals.update(pair_mass2_gev2=pair_mass2, pair_mass_gev=pair_mass,
                missing_mass2_minus_proton2_gev2=mass2(missing)-MP*MP if missing is not None else None,
                named_mass_residuals_gev={name: pair_mass-mass if pair_mass is not None else None
                                         for name, mass in (('pi0', M_PI0), ('eta', M_ETA))})
            target_audits = [target] if target else []
            results.append(_hypothesis(event, target_audits, pair, 'gamma_gamma',
                dict(initial=_vector(initial), photon_1=_vector(vectors[0]), photon_2=_vector(vectors[1]), missing=_vector(missing)),
                residuals, dict(candidate_audits=tuple((*target_audits, *pair)),
                    extra_photon_multiplicity=len(photons)-2),
                (*failures, *(target.issues if target else ('no_charged_candidate',)), *reasons)))
    for triple in itertools.combinations(charged, 3):
        directions = [_candidate_direction(row, a) for a in triple]
        solution = solve_three(np.array(directions) if all(d is not None for d in directions) else None, eg)
        assignments = []
        for proton in range(3):
            masses = [MP if i == proton else MPI for i in range(3)]
            four_vectors = None
            if solution.momenta is not None:
                four_vectors = tuple(_vector(np.r_[math.hypot(p, mass), p*direction])
                    for p, mass, direction in zip(solution.momenta, masses, directions))
            assignments.append(dict(proton_key=triple[proton].key,
                pion_keys=tuple(a.key for i,a in enumerate(triple) if i != proton),
                four_vectors=four_vectors,
                signed_residual_gev=solution.residuals[proton] if solution.residuals else None))
        results.append(_hypothesis(event, triple, (), 'three_charged', dict(initial=_vector(initial)),
            dict(assignment_signed_gev=solution.residuals),
            dict(three_direction=solution, mass_assignments=tuple(assignments), candidate_audits=triple,
                 extra_photon_multiplicity=len(photons), charged_multiplicity=len(charged)),
            (*[reason for audit in triple for reason in audit.issues],
             *((solution.status,) if solution.status != 'ok' else ()))))
    for neutron in neutrons:
        direction = _candidate_direction(row, neutron)
        tof = _at(row, 'Tof_trf', neutron.key.original_slot)
        failures = [*neutron.issues, 'neutron_path_and_nature_unqualified']
        neutron_vector = None
        if tof is None:
            failures.append('missing_neutral_timing')
        elif not _finite(tof) or tof < 12:
            failures.append('invalid_neutral_timing')
        elif direction is not None:
            beta = 335./(tof*29.9792458)
            if 0 < beta < 1:
                energy = MN/math.sqrt(1-beta*beta)
                neutron_vector = np.r_[energy, energy*beta*direction]
            else:
                failures.append('invalid_neutron_beta')
        missing = initial-neutron_vector if neutron_vector is not None else None
        for target in charged or [None]:
            residuals, reasons = _direction_residual(missing, _candidate_direction(row,target) if target else None)
            residuals['missing_mass2_minus_pion2_gev2'] = mass2(missing)-MPI*MPI if missing is not None else None
            results.append(_hypothesis(event, [target, neutron] if target else [neutron], (), 'neutron_pion',
                dict(initial=_vector(initial), neutron=_vector(neutron_vector), missing=_vector(missing)),
                residuals, dict(candidate_audits=tuple([target, neutron] if target else [neutron]),
                    neutron_key=neutron.key, target_key=target.key if target else None,
                    path_cm=335., tof_ns=float(tof) if _finite(tof) else None,
                    path_timing_and_nature='unqualified'),
                (*failures, *(target.issues if target else ('no_charged_candidate',)), *reasons)))
    replay = kinematic_inputs(row, audits)
    objects = {item['key']: item for item in replay['objects']}
    return [replace(h, alternatives={**h.alternatives, 'kinematic_inputs': dict(
        beam=replay['beam'], objects=tuple(objects[key] for key in (*h.candidate_keys, *h.photon_keys)))})
        for h in results]


def signal_inventory(row: dict, audits: list[CandidateAudit]) -> list[dict]:
    """Attach optional-signal availability only after building the hypotheses.

    A measured zero remains measured. Forward calorimetric energy is absent.
    No signal is promoted to a model feature, species assignment or label.
    """
    result = []
    for audit in audits:
        fields = ('Eclusc_track', 'Dedx_track', 'T_bar_track') if audit.key.detector == 'central' else (None, 'De_trf', 'Tof_trf')
        signals = {}
        for name, field in zip(('energy', 'dedx', 'tof'), fields):
            value = _at(row, field, audit.key.original_slot) if field else None
            status = 'absent'
            if field in row:
                expected = row.get('Nass_3' if audit.key.detector == 'central' else 'Nparf')
                values = row[field]
                if not isinstance(values, (list, tuple)) or len(values) != expected:
                    status = 'invalid_shape'
                elif _finite(value):
                    status = 'measured'
                else:
                    status = 'nonfinite' if isinstance(value, Real) else 'invalid'
            signals[name] = dict(branch=field, status=status, finite=_finite(value), zero=bool(_finite(value) and value == 0))
        result.append(dict(candidate=audit.key, signals=signals))
    return result


def _measurement(value):
    if value is None:
        return dict(value=None, status='absent')
    if _finite(value):
        return dict(value=float(value), status='measured')
    return dict(value=None, status='nonfinite' if isinstance(value, Real) else 'invalid')


def kinematic_inputs(row: dict, audits: list[CandidateAudit]) -> dict:
    """Replay inputs for propagation/mixing without rereading ROOT or PID.

    Raw measured angles survive invalid geometry/audits. Only neutral topology
    carries energy or the other association-1 object's historical neutron TOF.
    Direction vectors are original measured directions, independent of the
    sign of a solved momentum. All taggers survive a multiple-tagger failure.
    """
    energies = row.get('Eg_tag_strip')
    count = row.get('Ncstrip')
    beam = dict(ncstrip=count if integer(count) else None,
                taggers_gev=tuple(_measurement(e) for e in energies) if isinstance(energies,(list,tuple)) else (),
                issues=control_event_issues(row))
    objects = []
    for audit in audits:
        central = audit.key.detector == 'central'
        slot = audit.key.original_slot
        kind = _at(row,'Itipo_track',slot) if central else None
        association = _association(row,audit) if not central else None
        objects.append(dict(key=audit.key, direction_source=audit.direction_source,
            topology=dict(central_type=kind if integer(kind) else None,
                          forward_association=association if integer(association) else None),
            theta_deg=_measurement(_at(row,'Thet_centr_track' if central else 'Theta_trf',slot)),
            phi_deg=_measurement(_at(row,'Phi_centr_track' if central else 'Phi_trf',slot)),
            direction=_vector(_candidate_direction(row,audit)),
            neutral_energy_gev=_measurement(_at(row,'Eclusc_track',slot)) if central and kind==11 else None,
            neutron_tof_ns=_measurement(_at(row,'Tof_trf',slot)) if not central and association==1 else None))
    return dict(beam=beam, objects=tuple(objects))


BOOTSTRAP_REPLICAS = 256
PROPAGATION_REPLICAS = 128
EXPLORATORY_THREE_CUTS = tuple((residual, gap) for residual in (.02, .05, .10) for gap in (.02, .05))
GAMMA_MATCH_DEGREES = (5, 10, 20)
DIAGNOSTIC_MASS_BANDS = {'pi0': (.09, .18), 'eta': (.45, .65),
    'pi0_left': (0., .09), 'pi0_right': (.18, .27),
    'eta_left': (.25, .45), 'eta_right': (.65, .85)}
HISTOGRAM_EDGES = dict(assignment_signed_gev=np.linspace(-2,2,161).tolist(),
    best_absolute_gev=np.linspace(0,2,101).tolist(), gap_gev=np.linspace(0,1,101).tolist(),
    pair_mass_gev=np.linspace(0,1.2,61).tolist(),
    missing_mass2_minus_proton2_gev2=np.linspace(-4,4,81).tolist(),
    direction_tangent_rad=np.linspace(-math.pi/2,math.pi/2,73).tolist())


def empirical_distribution(values, edges=None):
    """Observed convolution, retaining support and finite/overflow accounting."""
    values = np.asarray(values, dtype=float)
    if values.ndim == 1:
        values = values[:, None]
    finite = np.isfinite(values)
    complete = values[np.all(finite, axis=1)]
    quantiles = [np.quantile(values[finite[:,i],i],[.16,.5,.84]).tolist()
                 if finite[:,i].any() else None for i in range(values.shape[1])]
    histograms = []
    if edges is not None:
        for column in values.T:
            valid = column[np.isfinite(column)]
            histograms.append(dict(edges=list(edges), counts=np.histogram(valid,edges)[0].tolist(),
                underflow=int(np.sum(valid < edges[0])), overflow=int(np.sum(valid > edges[-1])),
                nonfinite=int(np.sum(~np.isfinite(column)))))
    return dict(quantiles_16_50_84=quantiles, covariance_support=len(complete),
        empirical_covariance=np.atleast_2d(np.cov(complete,rowvar=False)).tolist() if len(complete)>1 else None,
        finite_counts=finite.sum(axis=0).tolist(), histograms=histograms,
        interpretation='observed_convolution_including_contamination')


def _coordinates(hypothesis):
    replay = hypothesis.alternatives.get('kinematic_inputs')
    if replay is None:
        raise ValueError('original measured kinematic inputs required')
    objects = {obj['key']: obj for obj in replay['objects']}
    beam = replay['beam']['taggers_gev']
    eg = beam[0]['value'] if len(beam)==1 else None
    keys = (*hypothesis.photon_keys, *hypothesis.candidate_keys) if hypothesis.channel=='gamma_gamma' else hypothesis.candidate_keys
    coordinates = [eg]
    for key in keys:
        obj = objects[key]
        if key in hypothesis.photon_keys:
            coordinates.append(obj['neutral_energy_gev']['value'])
        coordinates.extend(math.radians(obj[field]['value']) if obj[field]['value'] is not None else np.nan
                           for field in ('theta_deg','phi_deg'))
    if hypothesis.channel=='gamma_gamma' and not hypothesis.candidate_keys:
        coordinates.extend([np.nan,np.nan])
    return np.array(coordinates,dtype=float)


def _units_from_radians(angles):
    theta, phi = angles[...,0], angles[...,1]
    return np.stack((np.sin(theta)*np.cos(phi),np.sin(theta)*np.sin(phi),np.cos(theta)),axis=-1)


def _replay_batch(channel, coordinates, eligible=None, neutral_eligible=None):
    """Vectorized solves and complete ranking, including signed/nonphysical output."""
    n = len(coordinates)
    eg = coordinates[:,0]
    valid = np.isfinite(coordinates).all(axis=1) & (eg>0)
    if eligible is not None:
        valid &= eligible
    if channel=='three_charged':
        angles = coordinates[:,1:].reshape(n,3,2)
        valid &= ((angles[:,:,0]>=0)&(angles[:,:,0]<=math.pi)).all(axis=1)
        directions = _units_from_radians(angles)
        matrix = directions.transpose(0,2,1).copy()
        matrix[~valid] = np.eye(3)
        condition = np.linalg.cond(matrix)
        admissible = valid & (condition<CONDITION_BOUND)
        matrix[~admissible] = np.eye(3)
        rhs = np.zeros((n,3)); rhs[:,2] = np.where(admissible,eg,0.)
        momenta = np.linalg.solve(matrix,rhs[...,None])[...,0]
        masses = np.full((3,3),MPI); np.fill_diagonal(masses,MP)
        residuals = np.hypot(momenta[:,None,:],masses).sum(axis=2)-eg[:,None]-MP
        momenta[~admissible] = np.nan; residuals[~admissible] = np.nan
        absolute = np.abs(residuals)
        ordered = np.sort(absolute,axis=1)
        best = np.argmin(np.where(np.isfinite(absolute),absolute,np.inf),axis=1)
        ties = np.sum(np.abs(absolute-ordered[:,:1])<=1e-12,axis=1)>1
        gap = ordered[:,1]-ordered[:,0]
        gap[ties] = 0.
        positive = admissible & (momenta>0).all(axis=1)
        cuts = np.stack([positive & (ordered[:,0]<r) & (gap>g) for r,g in EXPLORATORY_THREE_CUTS],axis=1)
        condition[~valid] = np.nan
        return dict(assignment_signed_gev=residuals,best_absolute_gev=ordered[:,0],gap_gev=gap,
            momenta_gev=momenta,condition=condition,best_assignment=best,tie=ties,
            admissible=admissible,positive=positive,cuts=cuts)
    if channel!='gamma_gamma':
        raise ValueError('unsupported conditional control channel')
    charged_angles = coordinates[:,7:9]
    # (Eg,E1,theta1,phi1,E2,theta2,phi2,theta_ch,phi_ch)
    photon_angles = coordinates[:,[2,3,5,6]].reshape(n,2,2)
    energies = coordinates[:,[1,4]]
    valid = np.isfinite(coordinates[:,:7]).all(axis=1) & (eg>0) & (energies>0).all(axis=1)
    valid &= ((photon_angles[:,:,0]>=0)&(photon_angles[:,:,0]<=math.pi)).all(axis=1)
    if neutral_eligible is not None:
        valid &= neutral_eligible
    charged_valid = np.isfinite(charged_angles).all(axis=1) & (charged_angles[:,0]>=0)&(charged_angles[:,0]<=math.pi)
    if eligible is not None:
        charged_valid &= eligible
    photons = _units_from_radians(photon_angles)*energies[:,:,None]
    pair_e = energies.sum(axis=1); pair_p = photons.sum(axis=1)
    pair_m2 = pair_e**2-np.sum(pair_p**2,axis=1)
    missing_e = eg+MP-pair_e
    missing_p = -pair_p.copy(); missing_p[:,2] += eg
    missing_m2 = missing_e**2-np.sum(missing_p**2,axis=1)-MP**2
    norm = np.linalg.norm(missing_p,axis=1)
    predicted = np.divide(missing_p,norm[:,None],out=np.full_like(missing_p,np.nan),where=norm[:,None]>0)
    measured = _units_from_radians(charged_angles)
    dot = np.clip(np.sum(predicted*measured,axis=1),-1,1)
    axis = np.tile([0.,0.,1.],(n,1))
    basis = axis-np.sum(axis*predicted,axis=1)[:,None]*predicted
    pole = np.linalg.norm(basis,axis=1)<=1e-12
    axis[pole] = [1.,0.,0.]
    basis = axis-np.sum(axis*predicted,axis=1)[:,None]*predicted
    basis /= np.linalg.norm(basis,axis=1)[:,None]
    companion = np.cross(predicted,basis)
    numerators = np.stack((np.sum(measured*basis,axis=1),np.sum(measured*companion,axis=1)),axis=1)
    tangent = np.arctan2(numerators,dot[:,None])
    defined = valid & charged_valid & (norm>0)&(missing_e>0)
    defined &= (np.hypot(numerators,dot[:,None])>32*np.finfo(float).eps).all(axis=1)
    defined &= ~((dot<0)&(np.linalg.norm(np.cross(measured,predicted),axis=1)<=1e-12))
    tangent[~defined] = np.nan
    angle = np.arccos(dot); angle[~defined] = np.nan
    pair_mass = np.sqrt(np.maximum(pair_m2,0)); pair_mass[(pair_m2<0)|~valid]=np.nan
    missing_m2[~valid] = np.nan
    cuts = np.stack([defined & (angle<math.radians(deg)) for deg in GAMMA_MATCH_DEGREES],axis=1)
    return dict(pair_mass_gev=pair_mass,missing_mass2_minus_proton2_gev2=missing_m2,
        direction_tangent_rad=tangent,matching_angle_rad=angle,admissible=defined,positive=defined,cuts=cuts)


def _neutral_eligibility(rows):
    return np.array([all(obj['direction'] is not None for obj in h.alternatives['kinematic_inputs']['objects']
                         if obj['key'] in h.photon_keys) for h in rows])


def replay_controls(rows):
    """Replay one channel from measured inputs. Never infer directions from p."""
    if not rows or len({h.channel for h in rows})!=1:
        raise ValueError('replay requires a nonempty homogeneous channel')
    coordinates = np.stack([_coordinates(h) for h in rows])
    eligible = np.array([all(obj['direction'] is not None for obj in h.alternatives['kinematic_inputs']['objects']) for h in rows])
    neutral_eligible = _neutral_eligibility(rows)
    return _replay_batch(rows[0].channel,coordinates,eligible,neutral_eligible)


def propagate_covariance(hypothesis: ControlHypothesis, covariance: np.ndarray, seed: int) -> dict:
    """Pure explicitly conditional Gaussian sensitivity in GeV/radian coordinates."""
    channel = hypothesis.channel
    size = {'three_charged':7,'gamma_gamma':9}.get(channel)
    covariance = np.asarray(covariance,dtype=float)
    if size is None or covariance.shape!=(size,size) or not np.isfinite(covariance).all():
        raise ValueError('covariance shape/finite values do not match channel coordinates')
    if not np.allclose(covariance,covariance.T,rtol=0,atol=1e-14):
        raise ValueError('covariance must be symmetric')
    eigenvalues = np.linalg.eigvalsh(covariance)
    if eigenvalues.min() < -1e-12*max(float(np.max(np.abs(covariance))),1e-30):
        raise ValueError('covariance must be positive semidefinite')
    center = _coordinates(hypothesis)
    if (not np.isfinite(center).all() or
            any(obj['direction'] is None for obj in hypothesis.alternatives['kinematic_inputs']['objects'])):
        raise ValueError('finite original coordinates required for propagation')
    rng = np.random.default_rng(seed)
    draws = rng.multivariate_normal(center,covariance,size=PROPAGATION_REPLICAS,check_valid='raise')
    nominal = _replay_batch(channel,center[None,:])
    propagated = _replay_batch(channel,draws)
    result = dict(interpretation='conditional_numerical_sensitivity',physical_error_calibrated=False,
        gaussian_assumption='explicitly_conditional_not_response_evidence',parameter_uncertainty='not_supplied',
        units='energy_GeV_angles_radian',coordinate_order=(['Eg','theta1','phi1','theta2','phi2','theta3','phi3']
        if size==7 else ['Eg','E1','theta1','phi1','E2','theta2','phi2','theta_ch','phi_ch']),
        supplied_covariance=covariance.tolist(),seed=int(seed),replicas=PROPAGATION_REPLICAS,
        nominal_admissible=bool(nominal['admissible'][0]),replica_admissible=int(propagated['admissible'].sum()),
        threshold_migration_counts=np.sum(propagated['cuts']!=nominal['cuts'][0],axis=0).tolist(),
        empirical={key:empirical_distribution(value,HISTOGRAM_EDGES.get(key)) for key,value in propagated.items()
                   if key in HISTOGRAM_EDGES or key in ('momenta_gev','condition')})
    if channel=='three_charged':
        comparable = propagated['admissible'] & nominal['admissible'][0]
        support = int(comparable.sum())
        unique = comparable & ~propagated['tie'] & ~nominal['tie'][0]
        unique_support = int(unique.sum())
        result.update(comparable_replicas=support,
            sign_flip_rate=float(np.mean(np.any(np.sign(propagated['momenta_gev'][comparable])!=np.sign(nominal['momenta_gev'][0]),axis=1))) if support else None,
            assignment_switch_support=unique_support,
            assignment_switch_rate=float(np.mean(propagated['best_assignment'][unique]!=nominal['best_assignment'][0])) if unique_support else None,
            tie_rate=float(np.mean(propagated['tie'][comparable])) if support else None)
    return result


def _topology(obj):
    return '/'.join((obj['key'].detector,str(obj['topology']['central_type'] if obj['key'].detector=='central'
                    else obj['topology']['forward_association']),obj['direction_source']))


def _stratum(h):
    objects = {obj['key']:obj for obj in h.alternatives.get('kinematic_inputs',{}).get('objects',())}
    return '|'.join((str(h.event.run),h.channel,*(_topology(objects[k]) for k in h.candidate_keys if k in objects)))


def _interval(values, available):
    return np.quantile(values,[.025,.975],axis=0).T.tolist() if available else None


def _counts(cuts, weights):
    return np.sum(cuts*weights[:,None],axis=0)


def _residual_matrix(replay, channel):
    names = (('assignment_signed_gev','best_absolute_gev','gap_gev') if channel=='three_charged'
             else ('pair_mass_gev','missing_mass2_minus_proton2_gev2','direction_tangent_rad'))
    columns = []
    labels = []
    for name in names:
        value = replay[name]
        value = value[:,None] if value.ndim==1 else value
        columns.append(value)
        labels.extend(f'{name}[{i}]' for i in range(value.shape[1]))
    return np.column_stack(columns),labels


def _joint_mean_difference(nominal, alternative, weights):
    joint = np.isfinite(nominal).all(axis=1) & np.isfinite(alternative).all(axis=1)
    support = int(weights[joint].sum())
    if support==0:
        return np.full(nominal.shape[1],np.nan),0
    difference = np.sum((alternative[joint]-nominal[joint])*weights[joint,None],axis=0)/support
    return difference,support


def _mixing_pool(rows, event_index):
    """Original-key sorted candidates, one deterministic donor per active event."""
    objects = {}
    for h in rows:
        for obj in h.alternatives['kinematic_inputs']['objects']:
            if obj['key'] in h.candidate_keys and obj['direction'] is not None:
                objects[obj['key']] = obj
    pools = {}
    for key,obj in sorted(objects.items(),key=lambda item:(item[0].event,item[0].detector,item[0].original_slot)):
        pools.setdefault(_topology(obj),{}).setdefault(event_index[key.event],obj)
    return {name:(np.array(list(events)),np.array([[math.radians(obj[f]['value']) for f in ('theta_deg','phi_deg')]
                    for obj in events.values()]),[obj['key'] for obj in events.values()]) for name,events in pools.items()}


def _mixing_layout(rows, event_index, slot):
    groups = {}
    for index,h in enumerate(rows):
        if len(h.candidate_keys)<=slot:
            continue
        key = h.candidate_keys[slot]
        obj = next(obj for obj in h.alternatives['kinematic_inputs']['objects'] if obj['key']==key)
        if obj['direction'] is not None:
            groups.setdefault(_topology(obj),[]).append(index)
    return {name:(np.array(indices),np.array([event_index[rows[i].event] for i in indices]))
            for name,indices in groups.items()}


def _mixed_coordinates(rows, coordinates, pools, event_index, event_weights, slot,
                       *, layout=None, record_donors=True):
    mixed = coordinates.copy()
    available = np.zeros(len(rows),dtype=bool)
    donors = [None]*len(rows) if record_donors else None
    if layout is None:
        layout = _mixing_layout(rows,event_index,slot)
    for topology,(indices,parents) in layout.items():
        events,angles,keys = pools[topology]
        active = np.flatnonzero(event_weights[events]>0)
        if len(active)<2:
            continue
        # First active event strictly after the parent, cycling at the boundary.
        chosen = active[np.searchsorted(events[active],parents,side='right')%len(active)]
        offset = 1+2*slot if rows[0].channel=='three_charged' else 7
        mixed[indices,offset:offset+2] = angles[chosen]
        available[indices] = events[chosen]!=parents
        if record_donors:
            for i,j in zip(indices,chosen):
                donors[i] = keys[j]
    return mixed,available,donors


def summarize_controls(rows: list[ControlHypothesis], seed: int, *, event_universe=None, check_deadline=None) -> dict:
    """Run-stratified event bootstrap and paired per-slot cyclic null stress."""
    check = check_deadline or (lambda:None)
    universe = list({h.event for h in rows}) if event_universe is None else list(event_universe)
    if any(not isinstance(key,EventKey) for key in universe):
        raise ValueError('event universe must contain original EventKey objects')
    if len(set(universe))!=len(universe):
        raise ValueError('duplicate physical event key in bootstrap universe')
    if not {h.event for h in rows}.issubset(set(universe)):
        raise ValueError('bootstrap universe omits control event keys')
    result = dict(seed=int(seed),bootstrap=dict(replicas=BOOTSTRAP_REPLICAS,unit='physical_event',
        stratification='within_run',interval_percentiles=[2.5,97.5],run_population_uncertainty='unavailable_two_development_runs'),
        histogram_edges=HISTOGRAM_EDGES,exploratory_three_cuts=[list(c) for c in EXPLORATORY_THREE_CUTS],
        gamma_matching_degrees=list(GAMMA_MATCH_DEGREES),diagnostic_mass_bands=DIAGNOSTIC_MASS_BANDS,
        mixing_interpretation='accidental_compatibility_stress_not_physical_background_model',
        gamma_count_semantics=dict(compatible_counts='angle_only_all_pair_masses',
            diagnostic_band_compatibility='mass_band_times_angle_without_missing_mass_or_nearest_pair_reduction'),domains={})
    groups = {}
    for h in rows:
        groups.setdefault(_stratum(h),[]).append(h)
    run_events = {run:sorted([event for event in universe if event.run==run],
                  key=lambda event:(event.sha256,event.run,event.source_entry,
                                    -1 if event.event_number is None else event.event_number))
                  for run in sorted({event.run for event in universe})}
    result['bootstrap']['events_per_run'] = {str(run):len(events) for run,events in run_events.items()}
    result['bootstrap']['event_universe'] = 'explicit_audited_events' if event_universe is not None else 'events_represented_by_hypotheses'
    result['bootstrap']['rate_estimand'] = 'compatibility_per_common_base_hypothesis_support'

    for run,events in run_events.items():
        check()
        event_index = {event:i for i,event in enumerate(events)}
        run_rows = [h for h in rows if h.event.run==run and h.channel in ('three_charged','gamma_gamma')]
        pools = _mixing_pool(run_rows,event_index)
        rng = np.random.default_rng(np.random.SeedSequence([seed,run]))
        # One set of run-level event weights shared across every topology/control.
        bootstrap_weights = [np.bincount(rng.integers(0,len(events),len(events)),minlength=len(events))
                             for _ in range(BOOTSTRAP_REPLICAS)]
        for name,group in groups.items():
            if group[0].event.run!=run:
                continue
            check()
            issues = {}
            for h in group:
                for issue in h.issues:
                    issues[issue] = issues.get(issue,0)+1
            domain = dict(run=run,channel=group[0].channel,events=len({h.event for h in group}),hypotheses=len(group),
                issues=issues,physical_uniqueness='unproven',empirical={},mixing=[])
            result['domains'][name] = domain
            if group[0].channel not in ('three_charged','gamma_gamma'):
                domain['unavailable_reason']='channel_not_supported_for_conditional_stress'
                continue
            coordinates = np.stack([_coordinates(h) for h in group])
            eligible = np.array([all(obj['direction'] is not None for obj in h.alternatives['kinematic_inputs']['objects']) for h in group])
            neutral_eligible = _neutral_eligibility(group)
            nominal = _replay_batch(group[0].channel,coordinates,eligible,neutral_eligible)
            event_ids = np.array([event_index[h.event] for h in group])
            for key,value in nominal.items():
                if key in HISTOGRAM_EDGES or key in ('momenta_gev','condition'):
                    domain['empirical'][key] = empirical_distribution(value,HISTOGRAM_EDGES.get(key))
            domain['admissible_hypotheses'] = int(nominal['admissible'].sum())
            domain['positive_hypotheses'] = int(nominal['positive'].sum())
            domain['extra_photon_multiplicity'] = empirical_distribution([h.alternatives.get('extra_photon_multiplicity',0) for h in group])
            domain['reference_conflict_hypotheses'] = sum(any(i.startswith('shared_') for i in h.issues) for h in group)
            if group[0].channel=='gamma_gamma':
                domain['diagnostic_band_compatibility'] = {band:np.sum(nominal['cuts']&((nominal['pair_mass_gev']>=lo)&(nominal['pair_mass_gev']<hi))[:,None],axis=0).tolist()
                    for band,(lo,hi) in DIAGNOSTIC_MASS_BANDS.items()}
            else:
                valid = nominal['admissible']
                domain['mass_assignment_sensitivity'] = dict(tie_count=int(nominal['tie'].sum()),
                    tie_rate=float(nominal['tie'][valid].mean()) if valid.any() else None,
                    best_unique_assignment_counts=np.bincount(nominal['best_assignment'][valid & ~nominal['tie']],minlength=3).tolist(),
                    signed_pairwise_differences_gev=empirical_distribution(nominal['assignment_signed_gev'][:,[0,0,1]]-nominal['assignment_signed_gev'][:,[1,2,2]]),
                    interpretation='mass_assumption_sensitivity_not_wrong_species_frequency')
            count_replicas = np.array([_counts(nominal['cuts'],weights[event_ids]) for weights in bootstrap_weights])
            domain['compatible_counts'] = nominal['cuts'].sum(axis=0).tolist()
            domain['bootstrap'] = dict(unit='physical_event',compatible_count_interval=_interval(count_replicas,domain['events']>1))
            slots = range(3) if group[0].channel=='three_charged' else range(1)
            for slot in slots:
                check()
                layout = _mixing_layout(group,event_index,slot)
                mixed_coordinates,available,donors = _mixed_coordinates(group,coordinates,pools,event_index,np.ones(len(events)),slot,layout=layout)
                mixed = _replay_batch(group[0].channel,mixed_coordinates,eligible,neutral_eligible)
                support = available
                entry = dict(slot=slot,common_support=dict(events=len(set(event_ids[support])),hypotheses=int(support.sum())),
                    unavailable_hypotheses=int((~available).sum()),
                    parent_donors=[dict(parent=h.event,donor=donor) for h,donor in zip(group,donors)],
                    nominal=dict(compatible_counts=np.sum(nominal['cuts'][support],axis=0).tolist()),
                    mixed=dict(compatible_counts=np.sum(mixed['cuts'][support],axis=0).tolist()),
                    joint_empirical={key:empirical_distribution(value[support],HISTOGRAM_EDGES.get(key)) for key,value in mixed.items() if key in HISTOGRAM_EDGES})
                residual_nominal,residual_labels = _residual_matrix(nominal,group[0].channel)
                residual_mixed,_ = _residual_matrix(mixed,group[0].channel)
                point_difference,joint_support = _joint_mean_difference(residual_nominal,residual_mixed,support.astype(int))
                entry['joint_residual_comparison'] = dict(coordinates=residual_labels,
                    finite_paired_hypotheses=joint_support,
                    mean_difference_mixed_minus_nominal=point_difference.tolist() if joint_support else None)
                denominator = int(support.sum())
                entry['nominal']['compatible_rates'] = (np.sum(nominal['cuts'][support],axis=0)/denominator).tolist() if denominator else None
                entry['mixed']['compatible_rates'] = (np.sum(mixed['cuts'][support],axis=0)/denominator).tolist() if denominator else None
                differences=[]; nominal_replicas=[]; mixed_replicas=[]; rate_differences=[]; support_replicas=[]
                residual_differences=[]
                switches=[]; ties=[]
                for weights in bootstrap_weights:
                    check()
                    replica_coordinates,replica_support,_ = _mixed_coordinates(group,coordinates,pools,event_index,weights,slot,layout=layout,record_donors=False)
                    replica = _replay_batch(group[0].channel,replica_coordinates,eligible,neutral_eligible)
                    paired_weights = weights[event_ids]*replica_support
                    replica_residuals,_ = _residual_matrix(replica,group[0].channel)
                    residual_difference,_ = _joint_mean_difference(residual_nominal,replica_residuals,paired_weights)
                    residual_differences.append(residual_difference)
                    a = _counts(nominal['cuts'],paired_weights); b = _counts(replica['cuts'],paired_weights)
                    denominator = int(paired_weights.sum())
                    nominal_replicas.append(a); mixed_replicas.append(b); differences.append(b-a)
                    support_replicas.append(denominator)
                    rate_differences.append((b-a)/denominator if denominator else np.full(a.shape,np.nan))
                    if group[0].channel=='three_charged':
                        comparable = replica_support & nominal['admissible'] & replica['admissible']
                        total = weights[event_ids][comparable].sum()
                        unique = comparable & ~nominal['tie'] & ~replica['tie']
                        unique_total = weights[event_ids][unique].sum()
                        switches.append(float(np.sum(weights[event_ids][unique]*(replica['best_assignment'][unique]!=nominal['best_assignment'][unique]))/unique_total) if unique_total else np.nan)
                        ties.append(float(np.sum(weights[event_ids][comparable]*replica['tie'][comparable])/total) if total else np.nan)
                if group[0].channel=='three_charged':
                    comparable = support & nominal['admissible'] & mixed['admissible']
                    unique = comparable & ~nominal['tie'] & ~mixed['tie']
                    entry['assignment_switch_support'] = int(unique.sum())
                    entry['assignment_switch_rate'] = float(np.mean(nominal['best_assignment'][unique]!=mixed['best_assignment'][unique])) if unique.any() else None
                    entry['assignment_tie_rate'] = float(mixed['tie'][comparable].mean()) if comparable.any() else None
                enough = entry['common_support']['events']>1
                entry.update(paired_count_difference_interval=_interval(differences,enough),
                    nominal_count_interval=_interval(nominal_replicas,enough),mixed_count_interval=_interval(mixed_replicas,enough),
                    bootstrap_common_support_hypotheses_interval=_interval(support_replicas,enough),
                    bootstrap_unavailable_replicas=int(sum(n==0 for n in support_replicas)),
                    paired_rate_difference_interval=_interval(np.array(rate_differences)[np.isfinite(rate_differences).all(axis=1)],enough and any(n>0 for n in support_replicas)))
                finite_differences = np.array(residual_differences)
                finite_differences = finite_differences[np.isfinite(finite_differences).all(axis=1)]
                entry['joint_residual_comparison']['paired_mean_difference_interval'] = _interval(finite_differences,enough and len(finite_differences)>0)
                entry['joint_residual_comparison']['unavailable_replicas'] = BOOTSTRAP_REPLICAS-len(finite_differences)
                if switches:
                    finite_switches = np.array(switches)[np.isfinite(switches)]
                    finite_ties = np.array(ties)[np.isfinite(ties)]
                    entry['assignment_switch_rate_interval'] = _interval(finite_switches,enough and len(finite_switches)>0)
                    entry['assignment_tie_rate_interval'] = _interval(finite_ties,enough and len(finite_ties)>0)
                domain['mixing'].append(entry)
    return result


def qualify_domains(summary: dict, evidence_inventory: dict) -> dict:
    """Resolve measured support separately from the outstanding physical anchors."""
    domains = {}
    for name,measured in summary['domains'].items():
        comparable_support = [dict(slot=item['slot'],hypotheses=item['joint_residual_comparison']['finite_paired_hypotheses'])
                              for item in measured['mixing']]
        measured_slots = [item['slot'] for item in comparable_support if item['hypotheses']>0]
        reason = None
        if not measured_slots:
            if not measured['mixing']:
                reason = 'channel_has_no_mixing_stress'
            elif not any(item['common_support']['hypotheses']>0 for item in measured['mixing']):
                reason = 'no_available_distinct_event_donor_or_charged_target'
            else:
                reason = 'no_finite_nominal_mixed_joint_residual_pairs'
        domains[name] = dict(run=measured['run'],species={'three_charged':['proton','pion'],'gamma_gamma':['proton','pi0','eta'],'neutron_pion':['neutron','pion']}.get(measured['channel'],[]),
            identity_build_physical_uniqueness=dict(identity='content_event_slot_audited',historical_build='unestablished',physical_uniqueness='unproven',
                reference_conflict_hypotheses=measured.get('reference_conflict_hypotheses',0)),
            observed_support=dict(events=measured['events'],hypotheses=measured['hypotheses'],
                admissible_hypotheses=measured.get('admissible_hypotheses',0),positive_hypotheses=measured.get('positive_hypotheses',0),issues=measured['issues']),
            empirical_convolution=dict(status='measured' if measured['empirical'] else 'unavailable',distributions=measured['empirical']),
            conditional_stability=dict(status='measured_combinatoric_stress' if measured_slots else 'unavailable',
                measured_slots=measured_slots,comparable_support_by_slot=comparable_support,reason=reason,
                mixing=measured['mixing'],physical_covariance_propagation='omitted_no_applicable_joint_response_measurement'),
            response_identifiability=dict(status='not_identifiable',charged_covariance=None,
                reason='observed residual convolves charged neutral tagger vertex and contamination; no independently measured joint covariance'),
            background_closure=dict(status='not_identifiable',reason='no independent normalization or component anchors; mixing only breaks event correlations'),
            assignment_error_identifiability=dict(status='not_identifiable',reason='mass assignment sensitivity lacks independent species truth and contamination anchors'),
            labels_published=False)
    return dict(domains=domains,labels_published=False,qualification_status='empirical_controls_with_quantitative_limitations')


def historical_gamma_diagnostic(rows):
    """Declared historical mass/missing-mass/nearest diagnostics on all matches.

    Preserve candidate matches while reporting the distinct photon-pair and
    event reductions used by the earlier exploratory tables. No pair is chosen
    across different neutral combinations, and no result becomes a label.
    """
    pairs = {}
    matches = []
    runs = sorted({h.event.run for h in rows if h.channel=='gamma_gamma'})
    for h in rows:
        if h.channel!='gamma_gamma' or not h.candidate_keys:
            continue
        predicted = h.residuals.get('predicted_direction')
        missing = h.four_vectors.get('missing')
        measured = next(obj['direction'] for obj in h.alternatives['kinematic_inputs']['objects']
                        if obj['key']==h.candidate_keys[0])
        if predicted is None or measured is None or missing is None or missing[0]<=0:
            continue
        angle = math.degrees(math.acos(float(np.clip(np.dot(predicted,measured),-1.,1.))))
        pair_mass = h.residuals['pair_mass_gev']
        missing_mass2 = h.residuals['missing_mass2_minus_proton2_gev2']
        if pair_mass is None or missing_mass2 is None:
            continue
        missing_mass2 += MP**2
        for detector in (h.candidate_keys[0].detector,'all'):
            key = (h.event,h.photon_keys,detector)
            value = (h.event,pair_mass,missing_mass2,angle)
            if key not in pairs or angle<pairs[key][3]:
                pairs[key] = value
            matches.append((detector,*value))
    result = dict(semantics='diagnostic_mass_band_and_missing_proton_mass_and_nearest_per_photon_pair_detector',
        matching_degrees=list(GAMMA_MATCH_DEGREES),comparison='candidate_hypothesis_matches_retain_all_alternatives',
        missing_proton_mass_gev=[.8,1.1],mass_bands=DIAGNOSTIC_MASS_BANDS,runs={})
    for run in runs:
        result['runs'][str(run)] = {}
        for detector in ('central','forward','all'):
            detector_result = {}
            for band,(low,high) in DIAGNOSTIC_MASS_BANDS.items():
                selected_pairs = [value for (event,photons,domain),value in pairs.items()
                                  if event.run==run and domain==detector and low<=value[1]<high and .8**2<=value[2]<1.1**2]
                selected_matches = [value for domain,*value in matches if domain==detector and value[0].run==run
                                    and low<=value[1]<high and .8**2<=value[2]<1.1**2]
                detector_result[band] = dict(
                    events=[len({value[0] for value in selected_pairs if value[3]<=angle}) for angle in GAMMA_MATCH_DEGREES],
                    pair_combinations=[sum(value[3]<=angle for value in selected_pairs) for angle in GAMMA_MATCH_DEGREES],
                    candidate_hypothesis_matches=[sum(value[3]<=angle for value in selected_matches) for angle in GAMMA_MATCH_DEGREES])
            result['runs'][str(run)][detector] = detector_result
    return result
