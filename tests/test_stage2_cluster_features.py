"""Measured cluster candidate features: native semantics and symmetry."""
import itertools

import numpy as np
import pytest


def api():
    from bdt_training.training import stage2_cluster_features
    return stage2_cluster_features


def vectors():
    xyz = np.array([[[.2, .1, .3], [-.1, .2, .4], [.1, -.1, .2], [-.2, -.3, .1]]])
    return (np.concatenate((xyz, np.linalg.norm(xyz, axis=-1)[..., None]), axis=-1),
            np.array([[.1, -.2, .3, 1.1]]), np.array([1.4]))


def clusters():
    # Good, good with undefined old shape, SP, and absent cluster respectively.
    values = dict(multiplicity=[1, 4, 2, np.nan], problem_index=[0, -4, 0, np.nan],
                  flag=[0, 2, 0, np.nan], status=[0, 16, 0, np.nan],
                  raw_energy_GeV=[.1, .2, .02, np.nan],
                  maximum_energy_GeV=[.1, .1, .015, np.nan],
                  corrected_energy_GeV=[.11, .24, .025, np.nan],
                  theta_deg=[90, 70, 120, np.nan], phi_deg=[359, 30, 70, np.nan],
                  corrected_theta_deg=[91, 68, 121, np.nan],
                  corrected_phi_deg=[1, 29, 75, np.nan],
                  sx1=[0, np.nan, np.nan, np.nan], sy1=[0, np.nan, np.nan, np.nan],
                  sx2=[0, 3, np.nan, np.nan], sy2=[0, 5, np.nan, np.nan])
    result = {'cluster_' + key: np.array([value], dtype=float) for key, value in values.items()}
    result.update(cluster_available=np.array([[True, True, True, False]]),
                  cluster_old_shape_available=np.array([[True, False, False, False]]),
                  cluster_new_shape_available=np.array([[True, True, False, False]]))
    return result


def test_controls_reuse_frozen_kinematics_and_schema_covers_every_column():
    from bdt_training.training.stage2_optimization import build_features
    m = api()
    for feature_set, width in [('mass2', 2), ('geometry23', 23), ('clusters', 73)]:
        result = m.build_features(*vectors(), feature_set, clusters=clusters())
        assert result.shape == (1, 6, width)
        assert result.dtype == np.float32
        schema = m.feature_schema(feature_set)
        assert len(schema['feature_names']) == len(set(schema['feature_names'])) == width
        assert [field['name'] for field in schema['features']] == schema['feature_names']
        assert all(field['unit'] and field['definition'] for field in schema['features'])
        control = 'geometry23' if feature_set == 'clusters' else feature_set
        expected = build_features(*vectors(), control)
        np.testing.assert_array_equal(result[..., :expected.shape[-1]], expected)


def test_native_good_undefined_old_sp_and_absent_are_distinct():
    m = api()
    names = m.feature_schema('clusters')['feature_names']
    result = m.build_features(*vectors(), 'clusters', clusters=clusters())[0, 0]
    value = lambda name: result[names.index(name)]
    # Maintained first candidate is eta photons (0,1), pi0 photons (2,3).
    assert value('eta_cluster_available_count') == 2
    assert value('eta_cluster_good_count') == 2
    assert value('eta_cluster_old_shape_count') == 1
    assert value('eta_cluster_multiplicity_min') == 1
    assert value('eta_cluster_multiplicity_max') == 4
    assert value('eta_cluster_max_raw_fraction_min') == .5
    assert value('eta_cluster_max_raw_fraction_max') == 1
    assert value('eta_cluster_sx1_min') == 0  # Real single-crystal width zero.
    assert value('eta_cluster_sx2_max') == 3
    assert value('eta_cluster_phi_correction_deg_min') == -1
    assert value('eta_cluster_phi_correction_deg_max') == 2  # Wrap through 360.
    np.testing.assert_allclose(value('eta_cluster_relative_energy_correction_max'), .2)
    assert value('eta_cluster_flag2_count') == 1
    assert value('eta_cluster_problem_count') == 1
    assert value('pi0_cluster_available_count') == 1
    assert value('pi0_cluster_good_count') == 0
    assert value('pi0_cluster_multiplicity_min') == 2
    assert np.isnan(value('pi0_cluster_sx2_min'))
    assert np.isnan(value('pi0_cluster_relative_energy_correction_min'))
    assert value('pi0_cluster_flag2_count') == 0  # Availability count disambiguates.


def test_all_photon_permutations_covary_with_candidate_and_cluster_order():
    from graal_common.physics.channels import ETA_PI0_HYP
    from graal_common.physics.pairing import pairings
    m = api()
    photons, proton, beam = vectors()
    data = clusters()
    reference = m.build_features(photons, proton, beam, 'clusters', clusters=data)
    assignments = pairings(ETA_PI0_HYP)
    for order in itertools.permutations(range(4)):
        actual = m.build_features(photons[:, order], proton, beam, 'clusters',
                                  clusters={key: v[:, order] for key, v in data.items()})
        for i, candidate in enumerate(assignments):
            eta = {order[j] for j in candidate.heavy}
            old = next(j for j, c in enumerate(assignments) if set(c.heavy) == eta)
            np.testing.assert_allclose(actual[:, i], reference[:, old], rtol=1e-6, atol=1e-6)


def test_rotation_has_no_absolute_azimuth_or_sector_feature():
    m = api()
    photons, proton, beam = vectors()
    data = clusters()
    reference = m.build_features(photons, proton, beam, 'clusters', clusters=data)
    angle = .73
    rotation = np.array([[np.cos(angle), -np.sin(angle)], [np.sin(angle), np.cos(angle)]])
    photons[..., :2] = photons[..., :2] @ rotation.T
    proton[..., :2] = proton[..., :2] @ rotation.T
    for name in ('cluster_phi_deg', 'cluster_corrected_phi_deg'):
        data[name] = (data[name] + np.rad2deg(angle)) % 360
    np.testing.assert_allclose(m.build_features(photons, proton, beam, 'clusters', clusters=data),
                               reference, rtol=1e-6, atol=1e-6)


def test_empty_and_totally_unavailable_batches_keep_columns_and_nan_values():
    m = api()
    photons, proton, beam = vectors()
    data = clusters()
    empty = m.build_features(photons[:0], proton[:0], beam[:0], 'clusters',
                             clusters={key: value[:0] for key, value in data.items()})
    assert empty.shape == (0, 6, 73)
    absent = {key: np.zeros((1, 4), bool) if value.dtype.kind == 'b'
              else np.full((1, 4), np.nan) for key, value in data.items()}
    result = m.build_features(*vectors(), 'clusters', clusters=absent)
    names = m.feature_schema('clusters')['feature_names']
    for index, name in enumerate(names[23:], start=23):
        assert np.all(result[..., index] == 0) if name.endswith('_count') else np.isnan(result[..., index]).all()


@pytest.mark.parametrize('key,value', [
    ('cluster_available', np.ones((1, 4), int)),
    ('cluster_multiplicity', np.array([[0, 4, 2, np.nan]])),
    ('cluster_multiplicity', np.array([[1.5, 4, 2, np.nan]])),
    ('cluster_flag', np.array([[0, 3, 0, np.nan]])),
    ('cluster_problem_index', np.array([[0, -2, 0, np.nan]])),
    ('cluster_status', np.array([[0, 32, 0, np.nan]])),
    ('cluster_raw_energy_GeV', np.array([[0, .2, .02, np.nan]])),
    ('cluster_maximum_energy_GeV', np.array([[np.inf, .1, .015, np.nan]])),
    ('cluster_sx2', np.array([[np.nan, 3, np.nan, np.nan]])),
    ('cluster_sx1', np.array([[0, 0, np.nan, np.nan]])),
    ('cluster_new_shape_available', np.array([[True, True, False, True]])),
    ('cluster_old_shape_available', np.array([[True, True, False, False]])),
    ('cluster_theta_deg', np.array([[181, 70, 120, np.nan]])),
    ('cluster_corrected_phi_deg', np.array([[1, 29, 75, 0.]])),
    ('cluster_flag', np.array([[0, 2, 1, np.nan]])),
    ('cluster_problem_index', np.array([[0, -4, -1, np.nan]])),
    ('cluster_raw_energy_GeV', np.array([[2.1, .2, .02, np.nan]])),
    ('cluster_multiplicity', np.array([[51, 4, 2, np.nan]])),
    ('cluster_maximum_energy_GeV', np.array([[.11, .1, .015, np.nan]])),
    ('cluster_sx2', np.array([[-1, 3, np.nan, np.nan]])),
    ('cluster_sx2', np.array([[1e39, 3, np.nan, np.nan]])),
    ('cluster_corrected_theta_deg', np.array([[-1, 68, 121, np.nan]])),
    ('cluster_multiplicity', np.ones((1, 3))),
])
def test_rejects_malformed_masks_ranges_and_nonfinite_observed_values(key, value):
    data = clusters()
    data[key] = value
    with pytest.raises(ValueError):
        api().build_features(*vectors(), 'clusters', clusters=data)


def test_requires_all_cluster_fields_and_rejects_unknown_feature_family():
    m = api()
    with pytest.raises(ValueError):
        m.build_features(*vectors(), 'clusters')
    data = clusters()
    del data['cluster_sy2']
    with pytest.raises(ValueError):
        m.build_features(*vectors(), 'clusters', clusters=data)
    with pytest.raises(ValueError):
        m.feature_schema('full18')


def test_native_angular_sentinel_is_missing_and_clipped_raw_fraction_is_retained():
    m = api()
    data = clusters()
    data['cluster_corrected_theta_deg'][0, :2] = -1
    data['cluster_corrected_phi_deg'][0, :2] = -1
    data['cluster_raw_energy_GeV'][0, 1] = 2  # Native good-cluster raw cap.
    data['cluster_maximum_energy_GeV'][0, 1] = 2.1
    result = m.build_features(*vectors(), 'clusters', clusters=data)[0, 0]
    names = m.feature_schema('clusters')['feature_names']
    assert result[names.index('eta_cluster_angular_correction_count')] == 0
    assert np.isnan(result[names.index('eta_cluster_phi_correction_deg_min')])
    np.testing.assert_allclose(result[names.index('eta_cluster_max_raw_fraction_max')], 1.05)


def test_native_central_rows_keep_shape_units_and_measured_correction_semantics():
    # Literal first native good multi-crystal and first status16 examples from
    # fluka_adapter_upgrade_20261125/.../central.root; no runtime fixture dependency.
    # A transposed shape descriptor or raw/corrected-energy swap breaks these checks.
    data = clusters()
    rows = [
        [5, -1, 0, 0, .5278826951980591, .2387440949678421, .5671975016593933,
         30.956493377685547, 122.93749237060547, 31.190990447998047, 121.52618408203125,
         .49795687198638916, .33601894974708557, 3.1554174423217773, 3.8483381271362305],
        [6, 0, 0, 16, .2891386151313782, .22425566613674164, .30108514428138733,
         89.70679473876953, 282.91131591796875, 89.46773529052734, 284.9968566894531,
         np.nan, np.nan, 2.754054546356201, 5.523873805999756],
    ]
    fields = ('multiplicity', 'problem_index', 'flag', 'status', 'raw_energy_GeV',
              'maximum_energy_GeV', 'corrected_energy_GeV', 'theta_deg', 'phi_deg',
              'corrected_theta_deg', 'corrected_phi_deg', 'sx1', 'sy1', 'sx2', 'sy2')
    for column, field in enumerate(fields):
        data['cluster_' + field][0, :2] = np.array(rows)[:, column]
    m = api()
    names = m.feature_schema('clusters')['feature_names']
    result = m.build_features(*vectors(), 'clusters', clusters=data)[0, 0]
    for name, expected in [('eta_cluster_multiplicity_min', 5),
                           ('eta_cluster_sx1_max', .497956872),
                           ('eta_cluster_sx2_min', 2.75405455),
                           ('eta_cluster_sy2_max', 5.52387381),
                           ('eta_cluster_max_raw_fraction_min', .452267326),
                           ('eta_cluster_max_raw_fraction_max', .77559915),
                           ('eta_cluster_relative_energy_correction_min', .04131765),
                           ('eta_cluster_relative_energy_correction_max', .07447641),
                           ('eta_cluster_phi_correction_deg_min', -1.41130829),
                           ('eta_cluster_phi_correction_deg_max', 2.08554077)]:
        np.testing.assert_allclose(result[names.index(name)], expected, atol=1e-7, rtol=1e-6)
