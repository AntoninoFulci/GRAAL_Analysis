"""ROOT compatibility and identity boundaries for explicit azimuth policies."""
from dataclasses import replace
import json

import numpy as np
import pytest
import ROOT

from observable_extraction import combine_profiles
from observable_extraction.io.root_input import read_output_contract, read_output_uncertainties
from observable_extraction.io.root_output import ordered_point_keys, point_key_label, write_root_output
from observable_extraction.tests.test_root_output import _covariance_payload
from observable_extraction.tests.test_root_input import _replace_provenance
from observable_extraction.tests.test_combine_profiles import _stub_combined_writers, _vis_points


@pytest.mark.parametrize('policy', ['pair_sum', 'complementary'])
def test_policy_roundtrip_is_explicit_in_all_identities(tmp_path, policy):
    path = tmp_path / 'policy.root'
    payload = replace(_covariance_payload(), provenance=f'profile=uv\nazimuth_policy={policy}',
                      point_context={'azimuth_policy': policy}, extraction_metadata={'azimuth_policy': policy})
    write_root_output(path, payload)
    assert read_output_contract(path).azimuth_policy == policy
    assert read_output_uncertainties(path).point_keys[0]['azimuth_policy'] == policy
    source = ROOT.TFile(str(path))
    try:
        assert json.loads(source.Get('extraction_metadata').GetTitle())['azimuth_policy'] == policy
    finally:
        source.Close()


def test_undeclared_payload_writes_explicit_historical_default(tmp_path):
    path = tmp_path / 'default.root'
    write_root_output(path, _covariance_payload())
    assert read_output_contract(path).azimuth_policy == 'pair_sum'
    assert read_output_uncertainties(path).point_keys[0]['azimuth_policy'] == 'pair_sum'


@pytest.mark.parametrize('change', [
    {'provenance': 'azimuth_policy=unknown'},
    {'provenance': 'azimuth_policy=pair_sum\nazimuth_policy=pair_sum'},
    {'point_context': {'azimuth_policy': 'unknown'}},
    {'provenance': 'azimuth_policy=complementary', 'point_context': {'azimuth_policy': 'pair_sum'}},
    {'provenance': 'azimuth_policy=complementary', 'extraction_metadata': {'azimuth_policy': 'pair_sum'}},
    {'provenance': 'azimuth_policy=complementary', 'uncertainty_metadata': {'azimuth_policy': 'pair_sum'}},
    {'uncertainty_metadata': {'azimuth_policy': 'unknown'}},
])
def test_writer_rejects_invalid_or_disagreeing_policy_atomically(tmp_path, change):
    path = tmp_path / 'protected.root'
    path.write_bytes(b'previous')
    with pytest.raises(ValueError, match='azimuth'):
        write_root_output(path, replace(_covariance_payload(), **change))
    assert path.read_bytes() == b'previous'


@pytest.mark.parametrize('text', ['azimuth_policy=', 'azimuth_policy=unknown',
                                 'azimuth_policy=pair_sum\nazimuth_policy=pair_sum'])
def test_reader_rejects_invalid_policy(tmp_path, text):
    path = tmp_path / 'invalid.root'
    write_root_output(path, _covariance_payload())
    _replace_provenance(path, text)
    with pytest.raises(RuntimeError, match='azimuth'):
        read_output_contract(path)


def test_reader_rejects_metadata_disagreement(tmp_path):
    path = tmp_path / 'disagreement.root'
    write_root_output(path, _covariance_payload())
    _replace_provenance(path, 'azimuth_policy=complementary')
    with pytest.raises(RuntimeError, match='azimuth'):
        read_output_contract(path)


@pytest.mark.parametrize('policy', ['complementary', 'unknown'])
def test_reader_rejects_uncertainty_metadata_disagreement(tmp_path, policy):
    path = tmp_path / 'uncertainty.root'
    write_root_output(path, _covariance_payload())
    source = ROOT.TFile(str(path), 'UPDATE')
    try:
        source.cd('covariance')
        ROOT.TNamed('uncertainty_metadata', json.dumps({'azimuth_policy': policy})).Write(
            'uncertainty_metadata', ROOT.TObject.kOverwrite)
    finally:
        source.Close()
    with pytest.raises(RuntimeError, match='azimuth'):
        read_output_contract(path)
    with pytest.raises(RuntimeError, match='azimuth'):
        read_output_uncertainties(path)


def test_covariance_keys_distinguish_policy():
    points = _covariance_payload().points
    baseline = ordered_point_keys(points, {})
    candidate = ordered_point_keys(points, {'azimuth_policy': 'complementary'})
    assert baseline != candidate
    assert baseline[0]['azimuth_policy'] == 'pair_sum'
    legacy = dict(baseline[0]); legacy.pop('azimuth_policy')
    assert point_key_label(legacy) == point_key_label(baseline[0])


def test_context_only_declaration_is_published_consistently(tmp_path):
    path = tmp_path / 'context.root'
    write_root_output(path, replace(_covariance_payload(), point_context={'azimuth_policy': 'complementary'}))
    assert read_output_contract(path).azimuth_policy == 'complementary'
    assert read_output_uncertainties(path).point_keys[0]['azimuth_policy'] == 'complementary'


def test_reader_rejects_covariance_policy_disagreement(tmp_path):
    path = tmp_path / 'keys.root'
    write_root_output(path, _covariance_payload())
    source = ROOT.TFile(str(path), 'UPDATE')
    try:
        directory = source.GetDirectory('covariance')
        keys = json.loads(directory.Get('point_keys').GetTitle())
        keys[0]['azimuth_policy'] = 'complementary'
        directory.cd()
        ROOT.TNamed('point_keys', json.dumps(keys)).Write('point_keys', ROOT.TObject.kOverwrite)
    finally:
        source.Close()
    with pytest.raises(RuntimeError, match='azimuth'):
        read_output_uncertainties(path)


def test_historical_covariance_keys_and_axes_normalize_to_pair_sum(tmp_path):
    path = tmp_path / 'historical.root'
    write_root_output(path, _covariance_payload())
    source = ROOT.TFile(str(path), 'UPDATE')
    try:
        source.cd()
        ROOT.TNamed('provenance', 'profile=uv').Write('provenance', ROOT.TObject.kOverwrite)
        ROOT.TNamed('extraction_metadata', '{}').Write('extraction_metadata', ROOT.TObject.kOverwrite)
        directory = source.GetDirectory('covariance')
        keys = json.loads(directory.Get('point_keys').GetTitle())
        for key in keys: key.pop('azimuth_policy', None)
        directory.cd()
        ROOT.TNamed('point_keys', json.dumps(keys)).Write('point_keys', ROOT.TObject.kOverwrite)
        def legacy_axes(folder):
            for key in list(folder.GetListOfKeys()):
                obj = folder.Get(key.GetName())
                if obj.InheritsFrom('TDirectory'): legacy_axes(obj)
                elif obj.InheritsFrom('TH2'):
                    for i, entry in enumerate(keys, 1):
                        label = json.dumps(entry, sort_keys=True, separators=(',', ':'))
                        obj.GetXaxis().SetBinLabel(i, label); obj.GetYaxis().SetBinLabel(i, label)
                    folder.cd(); obj.Write(key.GetName(), ROOT.TObject.kOverwrite)
        legacy_axes(directory)
    finally:
        source.Close()
    assert read_output_contract(path).azimuth_policy == 'pair_sum'
    result = read_output_uncertainties(path)
    assert result.point_keys[0]['azimuth_policy'] == 'pair_sum'


def test_historical_bootstrap_labels_normalize_to_pair_sum(tmp_path):
    from observable_extraction.core.systematics import PairedBootstrapResult
    from observable_extraction.io.root_input import read_bootstrap_diagnostics
    payload = _covariance_payload()
    labels = tuple(point_key_label(key) for key in ordered_point_keys(payload.points, {}))
    diagnostic = PairedBootstrapResult(labels, np.array([[.1], [.2]]), ((1,), (2,)), {},
                                       None, None, None, {}, 2., 4)
    path = tmp_path / 'bootstrap.root'
    write_root_output(path, replace(payload, bootstrap_diagnostics=diagnostic))
    source = ROOT.TFile(str(path), 'UPDATE')
    try:
        directory = source.GetDirectory('diagnostics/paired_bootstrap')
        metadata = json.loads(directory.Get('metadata').GetTitle())
        historical = []
        for label in metadata['point_keys']:
            key = json.loads(label); key.pop('azimuth_policy')
            historical.append(json.dumps(key, sort_keys=True, separators=(',', ':')))
        metadata['point_keys'] = historical
        directory.cd()
        ROOT.TNamed('metadata', json.dumps(metadata)).Write('metadata', ROOT.TObject.kOverwrite)
    finally:
        source.Close()
    assert read_bootstrap_diagnostics(path).point_keys == labels


@pytest.mark.parametrize('same', [True, False])
def test_combination_rejects_mixed_policy_and_labels_matching_policy(tmp_path, monkeypatch, same):
    from observable_extraction.io.root_input import RootOutputContract
    from graal_common.physics.beam_profiles import get_beam_profile
    paths = {p: tmp_path / f'{p}.root' for p in ('uv', 'vis')}
    uv_points = _covariance_payload().points
    monkeypatch.setattr(combine_profiles, 'read_output_points',
                        lambda path: _vis_points(uv_points) if path == paths['vis'] else uv_points)
    def contract(path):
        p = 'vis' if path == paths['vis'] else 'uv'
        return RootOutputContract(p, tuple(get_beam_profile(p).energy_edges_gev),
                                  azimuth_policy='complementary' if p == 'uv' or same else 'pair_sum')
    monkeypatch.setattr(combine_profiles, 'read_output_contract', contract)
    _stub_combined_writers(monkeypatch)
    policies = []
    for name in ('write_profile_figure4_comparison_pdf', 'write_profile_estimator_comparison_pdf',
                 'write_profile_fit_diagnostics_pdf'):
        monkeypatch.setattr(combine_profiles, name, lambda *args, **kwargs: policies.append(kwargs['azimuth_policy']))
    argv = ['--uv-root', str(paths['uv']), '--vis-root', str(paths['vis']), '--output-dir', str(tmp_path / 'out')]
    if same:
        assert combine_profiles.main(argv) == 0
        assert policies == ['complementary'] * 4
    else:
        with pytest.raises(RuntimeError, match='azimuth'):
            combine_profiles.main(argv)
        assert not (tmp_path / 'out').exists()
