"""Measured Stage-2 cluster features, separate from the frozen v2 contract.

Native meanings follow BgoMeasurements.hh and central.cc. Shapes are shower
descriptors, never calibrated uncertainties. All summaries are symmetric inside
each meson pair; cluster source identities and absolute azimuth are excluded.
"""
from __future__ import annotations

from collections.abc import Mapping

import numpy as np

from bdt_training.training import stage2_optimization as _v2

FEATURE_SETS = ('mass2', 'geometry23', 'clusters')
_NUMERIC = ('multiplicity', 'problem_index', 'flag', 'status', 'raw_energy_GeV',
            'maximum_energy_GeV', 'corrected_energy_GeV', 'theta_deg', 'phi_deg',
            'corrected_theta_deg', 'corrected_phi_deg', 'sx1', 'sy1', 'sx2', 'sy2')
_MASKS = ('available', 'old_shape_available', 'new_shape_available')
_OBSERVABLES = {
    'multiplicity': ('crystals', 'Native member count, including producer good-cluster cap at 50.', 'available'),
    'max_raw_fraction': ('dimensionless', 'Maximum-crystal energy / stored raw cluster energy; can exceed 1 after native raw-energy clipping at 2 GeV.', 'available'),
    'sx1': ('native crystal-index units', 'Legacy rotated crystal-index shower descriptor sx1; not an uncertainty.', 'old'),
    'sy1': ('native crystal-index units', 'Legacy rotated crystal-index shower descriptor sy1; not an uncertainty.', 'old'),
    'sx2': ('native angular descriptor', 'Native sx2 angular covariance/eigenvalue descriptor in degree coordinates; historical degenerate branches can retain an unsquare-rooted variance. Not an uncertainty.', 'good'),
    'sy2': ('native angular descriptor', 'Native sy2 angular covariance/eigenvalue descriptor in degree coordinates; historical degenerate branches can retain an unsquare-rooted variance. Not an uncertainty.', 'good'),
    'relative_energy_correction': ('dimensionless', '(Corrected energy - stored raw energy) / stored raw energy, including native clipping convention; good clusters only.', 'good'),
    'theta_correction_deg': ('degree', 'Corrected theta - raw theta; good clusters with both corrected angles defined.', 'angular'),
    'phi_correction_deg': ('degree', 'Wrapped corrected phi - raw phi in [-180,180); good clusters with both corrected angles defined.', 'angular'),
}
_COUNTS = {
    'available_count': 'Number of linked native clusters in this two-photon pair.',
    'good_count': 'Number of native good clusters, identified by new_shape_available; SP is excluded.',
    'old_shape_count': 'Number of available legacy shapes (good and no UndefinedOldShape bit).',
    'angular_correction_count': 'Number of good clusters with defined corrected theta and phi; native -1 sentinel excluded.',
}


def _base_fields(feature_set):
    definitions = {
        'eta_mass': ('GeV', 'Invariant mass of the candidate eta photon pair.'),
        'pi0_mass': ('GeV', 'Invariant mass of the candidate pi0 photon pair.'),
        'eta_mass_pull': ('dimensionless', 'Eta mass residual / fixed relative mass resolution times eta mass.'),
        'pi0_mass_pull': ('dimensionless', 'Pi0 mass residual / fixed relative mass resolution times pi0 mass.'),
        'chi2': ('dimensionless', 'Sum of squared fixed-resolution eta and pi0 mass pulls.'),
        'eta_energy': ('GeV', 'Sum of eta-pair photon energies.'),
        'pi0_energy': ('GeV', 'Sum of pi0-pair photon energies.'),
        'eta_energy_asym': ('dimensionless', 'Absolute eta-pair photon energy difference / pair energy.'),
        'pi0_energy_asym': ('dimensionless', 'Absolute pi0-pair photon energy difference / pair energy.'),
        'eta_opening_cos': ('dimensionless', 'Cosine between eta-pair photon momenta.'),
        'pi0_opening_cos': ('dimensionless', 'Cosine between pi0-pair photon momenta.'),
        'eta_costheta': ('dimensionless', 'Eta candidate momentum cosine to the beam axis.'),
        'pi0_costheta': ('dimensionless', 'Pi0 candidate momentum cosine to the beam axis.'),
        'eta_pi0_cos': ('dimensionless', 'Cosine between candidate eta and pi0 momenta.'),
        'eta_proton_cos': ('dimensionless', 'Cosine between eta and proton momenta.'),
        'pi0_proton_cos': ('dimensionless', 'Cosine between pi0 and proton momenta.'),
        'beam_energy': ('GeV', 'Measured beam energy.'),
        'proton_momentum': ('GeV/c', 'Magnitude of measured proton three-momentum.'),
        'eta_photon_costheta_min': ('dimensionless', 'Minimum photon beam-axis cosine within eta pair.'),
        'eta_photon_costheta_max': ('dimensionless', 'Maximum photon beam-axis cosine within eta pair.'),
        'pi0_photon_costheta_min': ('dimensionless', 'Minimum photon beam-axis cosine within pi0 pair.'),
        'pi0_photon_costheta_max': ('dimensionless', 'Maximum photon beam-axis cosine within pi0 pair.'),
        'proton_costheta': ('dimensionless', 'Proton momentum cosine to the beam axis, zero for zero momentum.'),
    }
    return [dict(name=name, unit=definitions[name][0], definition=definitions[name][1],
                 availability='finite measured kinematics')
            for name in _v2.feature_schema(feature_set)['feature_names']]


def feature_schema(feature_set: str) -> dict:
    """Return a fresh, JSON-serializable schema with units and missing policy."""
    if feature_set not in FEATURE_SETS:
        raise ValueError('unknown feature set')
    base = 'geometry23' if feature_set == 'clusters' else feature_set
    schema = _v2.feature_schema(base)
    fields = _base_fields(base)
    if feature_set == 'clusters':
        for role in ('eta', 'pi0'):
            for name, definition in _COUNTS.items():
                fields.append(dict(name=f'{role}_cluster_{name}', unit='clusters',
                                   definition=definition, availability='always; integer 0..2'))
            for name, (unit, definition, availability) in _OBSERVABLES.items():
                for summary in ('min', 'max'):
                    fields.append(dict(name=f'{role}_cluster_{name}_{summary}', unit=unit,
                                       definition=f'Pair {summary} of: {definition}',
                                       availability=f'{availability}; NaN when no eligible pair member'))
            for flag in (1, 2):
                definition = ('Distant second maximum >=20% of maximum and distance >1.5 crystal-index units.'
                              if flag == 1 else 'Accumulated energy outside distance 1.5 exceeds 20% of maximum, after flag1 test failed.')
                fields.append(dict(name=f'{role}_cluster_flag{flag}_count', unit='clusters',
                                   definition=definition, availability='good only; interpret with good_count'))
            fields.append(dict(name=f'{role}_cluster_problem_count', unit='clusters',
                               definition='Count of nonzero native good-cluster problem_index (codes -1,-3,-4,-15); categorical context only, preserving historical output-slot indexing.',
                               availability='good only; interpret with good_count'))
    schema.update(schema_version=1, contract='stage2-measured-clusters-v1', feature_set=feature_set,
                  feature_names=[field['name'] for field in fields], features=fields,
                  missing_value='NaN for unobserved physical summaries; explicit pair counts',
                  cluster_policy={
                      'source': 'BgoMeasurements.hh and central.cc native measured fields',
                      'good_mask': 'cluster_new_shape_available; native SP has no computed shapes or flag/problem context',
                      'old_mask': 'good and status bit UndefinedOldShape=16 absent',
                      'corrections': 'Conservatively good only. SP energy/direction corrections are source-computed but intentionally unused. Corrected angle -1/-1 is missing.',
                      'problem_codes': {'0': 'no recorded problem', '-1': 'first ring without adjacent barrel channel',
                                        '-3': 'membership/capacity or producer clipping context',
                                        '-4': 'ADC problem context', '-15': 'last crystal ring'},
                      'status': 'Only usable native status 0 or UndefinedOldShape=16 accepted.',
                      'unavailable': 'Missing native numbers and unavailable shapes must be NaN, never inf/default zero.',
                      'azimuth': 'Only wrapped angular correction; no absolute azimuth or sector.',
                      'shapes': 'Native shower descriptors, not covariance estimates or uncertainties.',
                  })
    return schema


def _clusters(clusters, n):
    if not isinstance(clusters, Mapping):
        raise ValueError('clusters requires the aligned native export mapping')
    arrays = {}
    for name in _MASKS + _NUMERIC:
        key = 'cluster_' + name
        if key not in clusters:
            raise ValueError(f'missing cluster field {key}')
        value = np.asarray(clusters[key])
        if value.shape != (n, 4):
            raise ValueError(f'{key} must have shape (N,4)')
        if name in _MASKS:
            if value.dtype.kind != 'b':
                raise ValueError(f'{key} must be boolean')
        else:
            if value.dtype.kind not in 'fiu':
                raise ValueError(f'{key} must be real numeric')
            value = value.astype(np.float64)
        arrays[name] = value
    available, good, old = (arrays[name] for name in ('available', 'new_shape_available', 'old_shape_available'))
    if np.any(good & ~available) or np.any(old & ~good):
        raise ValueError('shape availability requires an available good cluster')
    for name in _NUMERIC:
        observed = old if name in ('sx1', 'sy1') else good if name in ('sx2', 'sy2') else available
        value = arrays[name]
        if not np.isfinite(value[observed]).all() or not np.isnan(value[~observed]).all():
            raise ValueError(f'cluster_{name}: observed values must be finite and missing values NaN')
    for name, allowed in (('status', (0, 16)), ('flag', (0, 1, 2)), ('problem_index', (0, -1, -3, -4, -15))):
        if not np.isin(arrays[name][available], allowed).all():
            raise ValueError(f'unsupported native cluster_{name}')
    status = np.where(available, arrays['status'], 0).astype(np.int64)
    if not np.array_equal(old, good & ((status & 16) == 0)) or np.any((status == 16) & ~good):
        raise ValueError('native status and old/new shape masks disagree')
    sp = available & ~good
    if np.any(arrays['flag'][sp] != 0) or np.any(arrays['problem_index'][sp] != 0):
        raise ValueError('SP flag/problem context must remain native default zero')
    multiplicity = arrays['multiplicity'][available]
    if np.any((multiplicity < 1) | (multiplicity > 480) | (multiplicity != np.floor(multiplicity))) or np.any(arrays['multiplicity'][good] > 50):
        raise ValueError('invalid native cluster multiplicity')
    for name in ('raw_energy_GeV', 'maximum_energy_GeV', 'corrected_energy_GeV'):
        if np.any(arrays[name][available] <= 0):
            raise ValueError(f'cluster_{name} must be positive when observed')
    if np.any(arrays['raw_energy_GeV'][good] > 2):
        raise ValueError('native good raw energy exceeds producer cap')
    # Native maximum is computed before raw-energy clipping. Elsewhere a
    # maximum cannot exceed the summed energy (allow binary32 summation noise).
    unclipped = available & ~(good & (arrays['raw_energy_GeV'] == 2))
    if np.any(arrays['maximum_energy_GeV'][unclipped] > arrays['raw_energy_GeV'][unclipped] * (1 + 2e-6)):
        raise ValueError('maximum crystal energy exceeds unclipped raw energy')
    for name in ('sx1', 'sy1', 'sx2', 'sy2'):
        observed = old if name in ('sx1', 'sy1') else good
        if np.any(arrays[name][observed] < 0):
            raise ValueError(f'cluster_{name} cannot be negative')
    for name, upper in (('theta_deg', 180), ('phi_deg', 360)):
        if np.any((arrays[name][available] < 0) | (arrays[name][available] > upper)):
            raise ValueError(f'cluster_{name} outside angular range')
    theta, phi = arrays['corrected_theta_deg'], arrays['corrected_phi_deg']
    sentinel = (theta == -1) & (phi == -1)
    defined = available & ~sentinel
    if np.any(defined & ((theta < 0) | (theta > 180) | (phi < 0) | (phi > 360))):
        raise ValueError('invalid native corrected angles or mismatched -1 sentinels')
    arrays['angular'] = good & ~sentinel
    return arrays


def _minmax(values, observed):
    """Pair summaries with NaN for no observation, without all-NaN warnings."""
    any_observed = observed.any(axis=1)
    low = np.where(observed, values, np.inf).min(axis=1)
    high = np.where(observed, values, -np.inf).max(axis=1)
    return np.where(any_observed, low, np.nan), np.where(any_observed, high, np.nan)


def build_features(photons, proton, beam_energy, feature_set, *, clusters=None):
    """Build float32 ``(N,6,F)`` in maintained eta/pi0 candidate order.

    Numeric arrays use the exact retained photon order. No input is mutated.
    Control families ignore the optional cluster mapping and reuse frozen v2.
    """
    schema = feature_schema(feature_set)
    base = _v2.build_features(photons, proton, beam_energy,
                              'geometry23' if feature_set == 'clusters' else feature_set)
    if feature_set != 'clusters':
        return base
    data = _clusters(clusters, len(base))
    masks = {'available': data['available'], 'good': data['new_shape_available'],
             'old': data['old_shape_available'], 'angular': data['angular']}
    with np.errstate(invalid='ignore', divide='ignore', over='ignore'):
        values = {name: data[name] for name in ('multiplicity', 'sx1', 'sy1', 'sx2', 'sy2')}
        values.update(max_raw_fraction=data['maximum_energy_GeV'] / data['raw_energy_GeV'],
                      relative_energy_correction=(data['corrected_energy_GeV'] - data['raw_energy_GeV']) / data['raw_energy_GeV'],
                      theta_correction_deg=data['corrected_theta_deg'] - data['theta_deg'],
                      phi_correction_deg=(data['corrected_phi_deg'] - data['phi_deg'] + 180) % 360 - 180)
    for name, value in values.items():
        if not np.isfinite(value[masks[_OBSERVABLES[name][2]]]).all():
            raise ValueError(f'nonfinite derived cluster observable {name}')
    candidates = []
    for assignment in schema['pairing_order']:
        columns = []
        for pair in (assignment['heavy'], assignment['light']):
            for mask in ('available', 'good', 'old', 'angular'):
                columns.append(masks[mask][:, pair].sum(axis=1))
            for name, (_, _, mask) in _OBSERVABLES.items():
                columns.extend(_minmax(values[name][:, pair], masks[mask][:, pair]))
            for flag in (1, 2):
                columns.append((masks['good'][:, pair] & (data['flag'][:, pair] == flag)).sum(axis=1))
            columns.append((masks['good'][:, pair] & (data['problem_index'][:, pair] != 0)).sum(axis=1))
        candidates.append(np.column_stack(columns))
    with np.errstate(over='ignore'):
        result = np.concatenate((base, np.stack(candidates, axis=1)), axis=2).astype(np.float32)
    if np.isinf(result).any():
        raise ValueError('cluster features exceed finite float32 range')
    return result
