"""Publish optional own-state calibrated domains from authenticated fit evidence.

This sidecar is diagnostic. The canonical full-span writer and its fit remain
unchanged. Historical helper-produced fits may be reused without rereading h80.
"""
from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path

import numpy as np

from calibration.calibrated_flux_root import minimum_pol4_derivative
from calibration.run_manifest import validate_manifest
from calibration.run_quality import load_run_quality


SCHEMA_VERSION = 1
KIND = 'raw_measured_domain_calibration'


def sha256(path):
    digest = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(chunk)
    return digest.hexdigest()


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f'duplicate JSON key: {key}')
        result[key] = value
    return result


def read_json(path):
    return json.loads(Path(path).read_text(), object_pairs_hook=_unique_object)


def authenticate(identities):
    """Verify every pinned file, returning nothing on success."""
    for item in identities.values():
        if sha256(item['path']) != item['sha256']:
            raise ValueError(f"domain input identity changed: {item['path']}")


def _basis(strips):
    return np.polynomial.polynomial.polyvander((np.asarray(strips) - 64.5) / 64., 4)


def midpoint_operator(strips):
    """Map centered coefficients to mean-of-edge centers, retaining correlations."""
    strips = np.asarray(strips, dtype=float)
    return .5 * (_basis(strips - .5) + _basis(strips + .5))


class _Polynomial:
    def __init__(self, parameters):
        self.parameters = parameters

    def GetParameter(self, index):
        return self.parameters[index]

    def Derivative(self, value):
        return np.polynomial.polynomial.polyval(value, np.polynomial.polynomial.polyder(self.parameters))


def calibrated_domain_group(group):
    """Validate an own POL1 fit and expose axes only for observed supported bins."""
    strips = group['observed_strips']
    parameters = np.asarray(group['parameters'], dtype=float)
    if (group['state'] != 'POL1' or group.get('status') != 'fit_succeeded'
            or group.get('fit_success') is not True or group.get('model') != 'pol4'
            or group.get('removed_strips') or len(strips) < 5
            or len(set(strips)) != len(strips)
            or any(type(s) is not int or not 1 <= s <= 128 for s in strips)
            or parameters.shape != (5,) or not np.isfinite(parameters).all()):
        raise ValueError('invalid own-state quartic evidence')
    rows = group['residuals']
    if sorted(row['strip'] for row in rows) != sorted(strips):
        raise ValueError('fit points differ from observed strips')
    observed = np.asarray([row['observed_mean_gev'] for row in rows], dtype=float)
    residuals = np.asarray([row['residual_gev'] for row in rows], dtype=float)
    x = np.asarray([row['strip'] for row in rows], dtype=float)
    if (not np.isfinite(observed).all() or not np.isfinite(residuals).all()
            or not np.allclose(observed - np.polynomial.polynomial.polyval(x, parameters), residuals, rtol=0., atol=2.e-12)):
        raise ValueError('fit residuals conflict with coefficients')
    fit = _Polynomial(parameters)
    native_min = minimum_pol4_derivative(fit, .5, 128.5)
    support_min = minimum_pol4_derivative(fit, min(strips), max(strips))
    if not math.isfinite(native_min) or min(native_min, support_min) <= 0.:
        raise ValueError('own fit is not strictly increasing')
    n = len(strips)
    sse = float(residuals @ residuals)
    factor = covariance = None
    if n > 5:
        _, singular, vt = np.linalg.svd(_basis(x), full_matrices=False)
        if singular[-1] <= 0.:
            raise ValueError('rank-deficient own fit')
        factor = (vt.T / singular) * math.sqrt(sse / (n - 5))
        covariance = factor @ factor.T
    bins = []
    for strip in range(1, 129):
        reasons = []
        if strip not in strips:
            reasons.append('missing_own_cell')
        if strip - .5 < min(strips) or strip + .5 > max(strips):
            reasons.append('edge_outside_observed_support')
        axis = None
        if not reasons:
            low, high = map(float, np.polynomial.polynomial.polyval([strip - .5, strip + .5], parameters))
            if not (math.isfinite(low) and math.isfinite(high) and 0. < low < high):
                reasons.append('invalid_own_axis')
            else:
                axis = dict(low_gev=low, high_gev=high, center_gev=.5 * (low + high))
        bins.append(dict(strip=strip, observed_cell=strip in strips, admissible=not reasons,
                         reasons=reasons, axis=axis))
    return dict(run=group['run'], state='POL1', fit=dict(model='pol4', options='QSWN',
        coefficient_basis='powers_of_integer_strip', coefficients=parameters.tolist(),
        observed_strips=sorted(strips), points=rows, minimum_derivative_native=native_min,
        minimum_derivative_support=support_min, support=[min(strips), max(strips)], status='succeeded'),
        bins=bins, uncertainty=dict(status='available_conditional' if n > 5 else 'unavailable_n_equals_5',
        n=n, ndf=n-5, sse_gev2=sse, basis='powers_of_z=(strip-64.5)/64',
        factor=None if factor is None else factor.tolist(), covariance=None if covariance is None else covariance.tolist(),
        assumptions='Unweighted own-profile residual regression; other axes and physical parameters fixed.',
        cross_fit='unknown', physical='unavailable', total='unavailable',
        threshold_crossing='replay_required_with_migration_accounting'))


def _histogram(source, name):
    keys = [key for key in source.GetListOfKeys() if key.GetName() == name]
    if len(keys) != 1:
        raise ValueError(f'missing or duplicate own raw histogram: {name}')
    histogram = keys[0].ReadObj()
    if (not histogram.InheritsFrom('TH1') or histogram.GetDimension() != 1 or histogram.GetNbinsX() != 128):
        raise ValueError(f'invalid own raw histogram: {name}')
    return histogram


def verify_h80(headers):
    """Authenticate stat and UUID without claiming a freshly recomputed large hash."""
    import ROOT
    for item in headers:
        path = Path(item['path'])
        stat = path.stat()
        if stat.st_size != item['size'] or stat.st_mtime_ns != item['mtime_ns']:
            raise ValueError(f'h80 stat changed: {path}')
        source = ROOT.TFile.Open(str(path), 'READ')
        if not source or source.IsZombie():
            raise ValueError(f'cannot read h80 header: {path}')
        try:
            if str(source.GetUUID().AsString()) != item['uuid']:
                raise ValueError(f'h80 UUID changed: {path}')
        finally:
            source.Close()


def validate_coverage(qa, group, inputs):
    """Require authenticated canonical coverage failure for exactly these own cells."""
    if (qa['inputs']['raw_flux'] != inputs['raw_flux']['sha256']
            or qa['inputs']['manifest'] != inputs['manifest']['sha256']):
        raise ValueError('canonical QA source identity conflicts')
    rows = [row for row in qa['coverage'] if row['run_number'] == group['run'] and row['state'] == group['state']]
    if len(rows) != 1:
        raise ValueError('missing or duplicate canonical coverage row')
    row = rows[0]
    support = row['strip_coverage']
    strips = group['fit']['observed_strips']
    if (row['accepted'] is not False or row['h80_present'] is not True
            or row['reason'] != 'insufficient_coverage' or support['accepted'] is not False
            or support['first_strip'] != min(strips) or support['last_strip'] != max(strips)
            or support['observed_strip_count'] != len(strips)
            or support['missing_strips'] != sorted(set(range(1,129)) - set(strips))
            or (1 in strips and 128 in strips)):
        raise ValueError('canonical absence is not own coverage-only failure')
    return row


def domain_code_identities():
    """Return the complete code identity contract shared by writer and reader."""
    from graal_common.physics import beam_profiles, compton
    from observable_extraction.calibration import domain_flux, flux_v2
    from calibration import calibrated_flux_root, strip_energy_root, run_manifest, run_quality
    from observable_extraction.core import models
    from observable_extraction.io import reconstructed_events
    code = {str(Path(module.__file__).resolve()): dict(path=str(Path(module.__file__).resolve()), sha256=sha256(module.__file__))
            for module in (beam_profiles, compton, domain_flux, flux_v2, calibrated_flux_root, strip_energy_root, run_manifest, run_quality, models, reconstructed_events)}
    code[str(Path(__file__).resolve())] = dict(path=str(Path(__file__).resolve()), sha256=sha256(__file__))
    return code


def authenticated_domain_evidence(inputs, run_numbers):
    """Derive own domains only from pinned historical fits/cells and raw inputs.

    Shared by publication and consumption: the sidecar may describe these
    results, but cannot supply an alternate fit or provenance relationship.
    No fit or historical h80 scan is performed.
    """
    import ROOT
    authenticate(inputs)
    evidence_path=inputs['evidence']['path']
    cells_path=inputs['cells']['path']
    raw_flux_path=inputs['raw_flux']['path']
    canonical_flux_path=inputs['canonical_flux']['path']
    canonical_qa_path=inputs['canonical_qa']['path']
    manifest_path=inputs['manifest']['path']
    run_quality_path=inputs['run_quality']['path']
    evidence = read_json(evidence_path)
    if (evidence.get('schema_version') != 1 or evidence.get('kind') != 'raw_measured_domain_calibration_diagnostic'
            or '06_calibration/calibrated_flux_root.py' not in evidence.get('source_sha256', {})):
        raise ValueError('unsupported historical helper-fit evidence')
    repo = Path(__file__).resolve().parents[1]
    for relative, digest in {**evidence['input_sha256'], **evidence['source_sha256'],
                             evidence['cells']['path']: evidence['cells']['sha256']}.items():
        if sha256(repo / relative) != digest:
            raise ValueError(f'historical fit identity changed: {relative}')
    if (evidence['input_sha256'].get(str(Path(raw_flux_path).resolve().relative_to(repo))) != inputs['raw_flux']['sha256']
            or evidence['cells']['sha256'] != inputs['cells']['sha256']):
        raise ValueError('own evidence inputs conflict')
    headers = evidence['h80']
    verify_h80(headers)
    qa = read_json(canonical_qa_path)
    qa_h80 = {Path(row[0]).resolve(): row[1:] for row in qa['inputs']['h80']}
    if any(qa_h80.get(Path(row['path']).resolve()) != [row['size'],row['mtime_ns'],row['reused_historical_sha256']] for row in headers):
        raise ValueError('canonical QA h80 identity conflicts')
    records = {row.run_number: row for row in validate_manifest(manifest_path)}
    quality = load_run_quality(run_quality_path)
    excluded = {row['run'] for row in quality['excluded_runs']}
    runs = list(run_numbers)
    if not runs or len(set(runs)) != len(runs):
        raise ValueError('empty or duplicate domain runs')
    groups = []
    raw = ROOT.TFile.Open(str(raw_flux_path), 'READ')
    canonical = ROOT.TFile.Open(str(canonical_flux_path), 'READ')
    if not raw or raw.IsZombie() or not canonical or canonical.IsZombie():
        raise ValueError('cannot open flux inputs')
    try:
        if (str(raw.GetUUID().AsString()) != evidence['input_root_identities']['raw_uuid']
                or str(canonical.GetUUID().AsString()) != evidence['input_root_identities']['measured_uuid']):
            raise ValueError('historical ROOT UUID conflicts')
        with np.load(cells_path) as saved:
            cells = saved['cells']
            for run in runs:
                if run in excluded:
                    raise ValueError(f'quality-excluded domain run: {run}')
                record = records[run]
                candidates = [g for g in evidence['groups'] if g['run'] == run and g['state'] == 'POL1' and g['variant'] == 'target_observed']
                if len(candidates) != 1:
                    raise ValueError('missing or duplicate own target fit')
                group = calibrated_domain_group(candidates[0])
                own = cells[(cells['run_number'] == run) & (cells['polarization'] == 1)]
                points = group['fit']['points']
                own_map = {int(row['xstrip']): row for row in own}
                if sorted(own_map) != group['fit']['observed_strips'] or len(own) != len(own_map):
                    raise ValueError('own cell identity conflicts')
                for point in points:
                    if (not math.isclose(float(own_map[point['strip']]['energy_mean_gev']), point['observed_mean_gev'], rel_tol=0., abs_tol=2.e-12)
                            or int(own_map[point['strip']]['event_count']) != point.get('count', point.get('event_count'))):
                        raise ValueError('own cell energy conflicts')
                group.update(source_period=record.source_period, target=record.target, beam_type=record.beam_type)
                group['canonical_coverage'] = validate_coverage(qa, group, inputs)
                if any(key.GetName() == f'run{run}_POL1' for key in canonical.GetListOfKeys()):
                    raise ValueError('cannot replace an existing canonical state')
                histogram = _histogram(raw, f'run{run}_POL1')
                for row in group['bins']:
                    strip = row['strip']
                    row.update(raw_content=float(histogram.GetBinContent(strip)), raw_error=float(histogram.GetBinError(strip)))
                group['flow'] = [dict(bin=i, raw_content=float(histogram.GetBinContent(i)), raw_error=float(histogram.GetBinError(i))) for i in (0,129)]
                group['raw_error_convention'] = dict(origin='ROOT.TH1.GetBinError', sumw2_length=int(histogram.GetSumw2N()),
                    convention='stored Sumw2 square root when present; otherwise sqrt(abs(content))')
                groups.append(group)
    finally:
        raw.Close()
        canonical.Close()
    authenticate(inputs)
    verify_h80(headers)
    return dict(h80=headers, groups=groups,
        canonical_qa_output_sha256=qa['calibrated_sha256'],
        canonical_qa_scope='Coverage replay on identical raw/manifest/h80; its output is distinct from frozen legacy canonical input.',
        raw_root_uuid=str(evidence['input_root_identities']['raw_uuid']))


def write_domain_calibration(output_path, *, evidence_path, cells_path, raw_flux_path,
                             canonical_flux_path, canonical_qa_path, manifest_path,
                             run_quality_path, contract_path, run_numbers, expected_sha256):
    """Publish one exclusive sidecar from pinned historical own-state fits."""
    paths = dict(evidence=evidence_path, cells=cells_path, raw_flux=raw_flux_path,
                 canonical_flux=canonical_flux_path, canonical_qa=canonical_qa_path,
                 manifest=manifest_path, run_quality=run_quality_path, contract=contract_path)
    inputs = {role: dict(path=str(Path(path).resolve()), sha256=expected_sha256[role]) for role, path in paths.items()}
    authenticate(inputs)
    output_path = Path(output_path)
    if output_path.exists():
        raise FileExistsError(output_path)
    validated = authenticated_domain_evidence(inputs, run_numbers)
    code = domain_code_identities()
    payload = dict(schema_version=SCHEMA_VERSION, kind=KIND, production_adopted=False,
        scientific_qualified=False, inputs=inputs, code=code, **validated)
    authenticate(inputs)
    authenticate(code)
    verify_h80(validated['h80'])
    text = json.dumps(payload, indent=2, allow_nan=False) + '\n'
    # Exclusive publication after complete validation; no historical output rewrite.
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open('x') as stream:
        stream.write(text)
    try:
        authenticate(inputs)
        authenticate(code)
        verify_h80(validated['h80'])
    except Exception:
        # Only remove the new publication if it still contains our exact bytes.
        if output_path.read_text() == text:
            output_path.unlink()
        raise
    return payload
