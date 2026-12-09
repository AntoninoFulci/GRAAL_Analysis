"""Optional measured-domain admission through the maintained flux boundary."""
from __future__ import annotations

import importlib
import importlib.util
import math

import numpy as np
import pytest


def domain_module():
    assert importlib.util.find_spec('calibration.domain_calibration') is not None, 'Stage06 domain producer is missing'
    return importlib.import_module('calibration.domain_calibration')


def own_group(strips=range(1, 128)):
    p = [0.8, .007, 2.e-6, -1.e-9, 1.e-12]
    return dict(run=1442, state='POL1', variant='target_observed', status='fit_succeeded',
                fit_success=True, model='pol4', removed_strips=[], parameters=p,
                observed_strips=list(strips), residuals=[dict(strip=s, observed_mean_gev=float(np.polynomial.polynomial.polyval(s,p)) + (s % 3 - 1)*1.e-5,
                     residual_gev=(s % 3 - 1)*1.e-5, event_count=10) for s in strips])


def test_own_support_hole_and_last_edge_never_offer_axis():
    module = domain_module()
    group = own_group([s for s in range(1, 128) if s != 121])
    built = module.calibrated_domain_group(group)
    bins = {row['strip']: row for row in built['bins']}
    assert bins[120]['axis'] is not None
    assert bins[121]['axis'] is None
    assert bins[121]['reasons'] == ['missing_own_cell']
    assert bins[127]['axis'] is None
    assert 'edge_outside_observed_support' in bins[127]['reasons']


def test_nonlinear_midpoint_operator_preserves_bin_correlations():
    module = domain_module()
    group = own_group()
    built = module.calibrated_domain_group(group)
    row = built['bins'][63]
    p = np.asarray(group['parameters'])
    expected = .5 * (np.polynomial.polynomial.polyval(63.5,p) + np.polynomial.polynomial.polyval(64.5,p))
    assert row['axis']['center_gev'] == expected
    assert expected != np.polynomial.polynomial.polyval(64,p)
    operator = module.midpoint_operator([64, 65])
    factor = np.asarray(built['uncertainty']['factor'])
    covariance = np.asarray(built['uncertainty']['covariance'])
    np.testing.assert_allclose((operator @ factor) @ (operator @ factor).T, operator @ covariance @ operator.T, rtol=1e-13, atol=1e-25)
    assert (operator @ covariance @ operator.T)[0,1] != 0
    assert built['uncertainty']['cross_fit'] == 'unknown'
    assert built['uncertainty']['physical'] == built['uncertainty']['total'] == 'unavailable'


def test_five_points_never_publish_zero_covariance():
    built = domain_module().calibrated_domain_group(own_group([10,30,50,70,90]))
    uncertainty = built['uncertainty']
    assert uncertainty['n'] == 5 and uncertainty['ndf'] == 0
    assert uncertainty['factor'] is uncertainty['covariance'] is None
    assert uncertainty['status'] == 'unavailable_n_equals_5'


@pytest.mark.parametrize('mutation', ['duplicate', 'too_few', 'wrong_state', 'nonmonotonic'])
def test_domain_fit_rejects_defective_own_evidence(mutation):
    group = own_group()
    if mutation == 'duplicate': group['observed_strips'].append(10)
    if mutation == 'too_few': group['observed_strips'] = [1,2,3,4]
    if mutation == 'wrong_state': group['state'] = 'POL2'
    if mutation == 'nonmonotonic': group['parameters'] = [1.,-.01,0.,0.,0.]
    with pytest.raises(ValueError):
        domain_module().calibrated_domain_group(group)


@pytest.fixture
def domain_inputs(tmp_path):
    import json
    from array import array
    from pathlib import Path
    import ROOT
    from calibration.run_manifest import RunRecord, write_manifest
    from calibration.run_quality import load_run_quality
    from calibration.domain_calibration import calibrated_domain_group, domain_code_identities, sha256
    raw_path, canonical_path, reconstruction = [tmp_path / name for name in ('raw.root','canonical.root','reco.root')]
    for path, states in ((raw_path, ('POL1',)), (canonical_path, ('POL2','BREM'))):
        source = ROOT.TFile.Open(str(path),'RECREATE')
        for state in states:
            h = ROOT.TH1D(f'run1442_{state}', '', 128, array('d', np.linspace(.8,1.8,129)))
            for i in range(1,129): h.SetBinContent(i, 100. if state != 'BREM' else 0.)
            if state == 'POL1': h.SetBinContent(70,-9.)
            h.Write()
        source.Close()
    source = ROOT.TFile.Open(str(reconstruction),'RECREATE')
    ROOT.TNamed('reconstruction_provenance',json.dumps(dict(schema_version=2, selection=dict(method='pairing_missing_mass'),
        counts_by_run_state=[dict(run=1442,polarization=1,input=0,written=0),dict(run=1442,polarization=2,input=0,written=0)]))).Write()
    source.Close()
    manifest = tmp_path / 'manifest.csv'
    write_manifest([RunRecord(1442,'1998_uv','P','UV','P_UV','automatic','run1442.root')], manifest)
    quality = load_run_quality()
    quality_path = Path(quality['path'])
    from calibration import calibrated_flux_root
    from calibration.domain_calibration import write_domain_calibration
    repo=Path(calibrated_flux_root.__file__).resolve().parents[1]
    group=own_group([s for s in range(1,128) if s != 121])
    cells=tmp_path/'cells.npz'
    values=np.array([(1442,1,p['strip'],10,float(p['strip']),p['observed_mean_gev']) for p in group['residuals']],
        dtype=[('run_number','i8'),('polarization','i1'),('xstrip','i2'),('event_count','i8'),('xstrip_mean','f8'),('energy_mean_gev','f8')])
    np.savez(cells,cells=values)
    uuids={}
    for path,role in ((raw_path,'raw_uuid'),(canonical_path,'measured_uuid')):
        source=ROOT.TFile.Open(str(path),'READ');uuids[role]=str(source.GetUUID().AsString());source.Close()
    evidence=tmp_path/'evidence.json'
    evidence.write_text(json.dumps(dict(schema_version=1,kind='raw_measured_domain_calibration_diagnostic',groups=[group],
        input_sha256={str(raw_path.relative_to(repo)):sha256(raw_path)},
        source_sha256={'06_calibration/calibrated_flux_root.py':sha256(calibrated_flux_root.__file__)},
        cells=dict(path=str(cells.relative_to(repo)),sha256=sha256(cells)),h80=[],input_root_identities=uuids)))
    support=dict(accepted=False,first_strip=1,last_strip=127,missing_strips=[121,128],observed_strip_count=126)
    coverage=dict(run_number=1442,state='POL1',accepted=False,h80_present=True,reason='insufficient_coverage',strip_coverage=support)
    qa=tmp_path/'qa.json'
    qa.write_text(json.dumps(dict(inputs=dict(raw_flux=sha256(raw_path),manifest=sha256(manifest),h80=[]),coverage=[coverage],
        calibrated_sha256='synthetic-distinct-qa-output')))
    contract=tmp_path/'contract.json';contract.write_text('{}')
    paths=dict(raw_flux=raw_path,canonical_flux=canonical_path,canonical_qa=qa,manifest=manifest,run_quality=quality_path,
        evidence=evidence,cells=cells,contract=contract)
    options={role+'_path':path for role,path in paths.items()}
    expected={role:sha256(path) for role,path in paths.items()}
    payload=write_domain_calibration(tmp_path/'producer.json',**options,run_numbers=[1442],expected_sha256=expected)
    sidecar=tmp_path/'sidecar.json';sidecar.write_text(json.dumps(payload))
    return dict(canonical=canonical_path,reconstruction=reconstruction,manifest=manifest,quality=quality,sidecar=sidecar,
        payload=payload,raw=raw_path,producer_options=options,producer_expected=expected)



def load_optional(inputs, **kwargs):
    from calibration.domain_calibration import sha256
    from observable_extraction.calibration.flux_v2 import load_exposures
    return load_exposures(inputs['canonical'],manifest_path=inputs['manifest'],run_quality=inputs['quality'],
        domain_calibration_path=inputs['sidecar'],domain_calibration_sha256=sha256(inputs['sidecar']),
        reconstruction_path=inputs['reconstruction'],reconstruction_sha256=sha256(inputs['reconstruction']), **kwargs)


def test_maintained_consumer_keeps_zero_row_universe_and_negative_raw(domain_inputs):
    audit = {}
    result = load_optional(domain_inputs, audit=audit)
    assert result and all(run == 1442 for run, _ in result)
    assert (1442,70) not in result
    assert all(value.flux_horizontal == 100. for value in result.values())
    assert all(value.flux_brem == 0. and value.brem_status == 'measured_valid' for value in result.values())
    assert audit['_domain_calibration']['run_universe'] == [1442]
    assert audit['_domain_calibration']['counts_by_run_state'][0]['written'] == 0
    assert domain_inputs['payload']['groups'][0]['bins'][69]['raw_content'] == -9.


@pytest.mark.parametrize('defect', ['duplicate','invalid_axis','present'])
def test_maintained_consumer_never_replaces_present_or_defective_state(domain_inputs, defect):
    import ROOT
    source = ROOT.TFile.Open(str(domain_inputs['canonical']),'UPDATE')
    if defect == 'duplicate': source.Get('run1442_POL2').Write()
    else:
        name = 'POL1' if defect == 'present' else 'POL2'
        h = ROOT.TH1D(f'run1442_{name}', '', 128, -1. if defect == 'invalid_axis' else .8,1.8)
        for i in range(1,129): h.SetBinContent(i,100.)
        h.Write('',ROOT.TObject.kOverwrite)
    source.Close()
    # Re-pin the altered canonical input: rejection must be structural, not just hash mismatch.
    import json
    from calibration.domain_calibration import sha256
    domain_inputs['payload']['inputs']['canonical_flux']['sha256'] = sha256(domain_inputs['canonical'])
    domain_inputs['sidecar'].write_text(json.dumps(domain_inputs['payload']))
    with pytest.raises(ValueError,match='canonical'):
        load_optional(domain_inputs)


def test_maintained_consumer_authenticates_inputs_before_extraction(domain_inputs):
    with domain_inputs['raw'].open('ab') as stream: stream.write(b'changed')
    with pytest.raises(ValueError,match='identity changed'):
        load_optional(domain_inputs)


def test_maintained_consumer_rejects_quality_excluded_target(domain_inputs):
    altered = dict(domain_inputs['quality'])
    altered['excluded_runs'] = [*altered['excluded_runs'],dict(run=1442)]
    domain_inputs['quality'] = altered
    with pytest.raises(ValueError,match='run quality|quality'):
        load_optional(domain_inputs)


def test_pair_energy_range_is_applied_after_own_pol_midpoints(domain_inputs):
    # At strip 60 the synthetic POL1 center is below 1.24, while the paired
    # center is above it; a POL1-only pre-cut would incorrectly remove the bin.
    result = load_optional(domain_inputs,energy_range=(1.24,1.4))
    assert (1442,60) in result
    assert domain_inputs['payload']['groups'][0]['bins'][59]['axis']['center_gev'] < 1.24
    assert result[(1442,60)].energy_gev >= 1.24


@pytest.mark.parametrize('brem_state', ['missing','negative'])
def test_brem_absence_or_defect_does_not_block_polarized_pair(domain_inputs, brem_state):
    import json
    import ROOT
    from calibration.domain_calibration import sha256
    source=ROOT.TFile.Open(str(domain_inputs['canonical']),'UPDATE')
    if brem_state=='missing': source.Delete('run1442_BREM;*')
    else:
        h=source.Get('run1442_BREM');h.SetBinContent(60,-1.);h.Write('',ROOT.TObject.kOverwrite)
    source.Close()
    domain_inputs['payload']['inputs']['canonical_flux']['sha256']=sha256(domain_inputs['canonical'])
    domain_inputs['sidecar'].write_text(json.dumps(domain_inputs['payload']))
    result=load_optional(domain_inputs)
    assert (1442,60) in result
    assert result[(1442,60)].flux_brem is None
    assert result[(1442,60)].brem_status==('missing' if brem_state=='missing' else 'invalid_content')


def test_sidecar_hash_and_reconstruction_hash_required(domain_inputs):
    from observable_extraction.calibration.flux_v2 import load_exposures
    from calibration.domain_calibration import sha256
    with pytest.raises(ValueError,match='pinned'):
        load_exposures(domain_inputs['canonical'],manifest_path=domain_inputs['manifest'],
            domain_calibration_path=domain_inputs['sidecar'],domain_calibration_sha256=sha256(domain_inputs['sidecar']))
    with pytest.raises(ValueError,match='identity changed'):
        load_exposures(domain_inputs['canonical'],manifest_path=domain_inputs['manifest'],
            domain_calibration_path=domain_inputs['sidecar'],domain_calibration_sha256='0'*64,
            reconstruction_path=domain_inputs['reconstruction'],reconstruction_sha256=sha256(domain_inputs['reconstruction']))


def test_producer_exclusive_publication_preserves_root_negative_error(domain_inputs, tmp_path):
    from calibration.domain_calibration import write_domain_calibration
    options=domain_inputs['producer_options'];expected=domain_inputs['producer_expected']
    output=tmp_path/'published.json'
    product=write_domain_calibration(output,**options,run_numbers=[1442],expected_sha256=expected)
    negative=product['groups'][0]['bins'][69]
    assert negative['raw_content']==-9. and negative['raw_error']==3.
    assert product['production_adopted'] is False
    assert product['groups'][0]['raw_error_convention']['origin']=='ROOT.TH1.GetBinError'
    assert product['groups'][0]['bins'][120]['axis'] is None
    before=output.read_bytes()
    with pytest.raises(FileExistsError):
        write_domain_calibration(output,**options,run_numbers=[1442],expected_sha256=expected)
    assert output.read_bytes()==before
    options['contract_path'].write_text('{"changed":true}')
    with pytest.raises(ValueError,match='identity changed'):
        write_domain_calibration(tmp_path/'mutated.json',**options,run_numbers=[1442],expected_sha256=expected)
    assert not (tmp_path/'mutated.json').exists()


def test_iterable_run_filter_keeps_declared_zero_row_run(domain_inputs):
    result=load_optional(domain_inputs,run_numbers=(run for run in [1442]))
    assert result and all(run==1442 for run,_ in result)


def test_optional_range_must_increase(domain_inputs):
    with pytest.raises(ValueError,match='energy_range'):
        load_optional(domain_inputs,energy_range=(1.4,1.1),allow_empty=True)


def test_maintained_consumer_requires_code_authentication(domain_inputs):
    import json
    domain_inputs['payload']['code']={}
    domain_inputs['sidecar'].write_text(json.dumps(domain_inputs['payload']))
    with pytest.raises(ValueError,match='code identity'):
        load_optional(domain_inputs)


@pytest.mark.parametrize('attack', ['failed_status','coherent_residual_rebuild','coherent_point_rebuild',
    'coefficient_basis','derivative_minimum','fit_options','h80_substitution','raw_uuid',
    'qa_output_identity','raw_error_convention','flow_substitution'])
def test_maintained_consumer_binds_fit_and_metadata_to_pinned_evidence(domain_inputs, attack):
    import copy
    import json
    import ROOT
    from calibration.domain_calibration import calibrated_domain_group, sha256
    original=copy.deepcopy(domain_inputs['payload'])
    altered=domain_inputs['payload']
    group=altered['groups'][0]
    if attack=='failed_status': group['fit']['status']='failed'
    elif attack in ('coherent_residual_rebuild','coherent_point_rebuild'):
        # Keep every input byte and hash unchanged; only the newly pinned
        # sidecar advertises a different, internally self-consistent fit.
        changed=own_group([s for s in range(1,128) if s != 121])
        changed['parameters'][0]+=.01
        for point in changed['residuals']:
            if attack=='coherent_point_rebuild': point['observed_mean_gev']+=.01
            point['residual_gev']=point['observed_mean_gev']-float(np.polynomial.polynomial.polyval(point['strip'],changed['parameters']))
        rebuilt=calibrated_domain_group(changed)
        group['fit']=rebuilt['fit'];group['uncertainty']=rebuilt['uncertainty']
        for row,new in zip(group['bins'],rebuilt['bins']):row.update(new)
    elif attack=='coefficient_basis': group['fit']['coefficient_basis']='different_basis'
    elif attack=='derivative_minimum': group['fit']['minimum_derivative_native']=1.
    elif attack=='fit_options': group['fit']['options']='different_options'
    elif attack=='h80_substitution':
        raw=domain_inputs['raw'];stat=raw.stat()
        source=ROOT.TFile.Open(str(raw),'READ');uuid=str(source.GetUUID().AsString());source.Close()
        altered['h80']=[dict(path=str(raw),size=stat.st_size,mtime_ns=stat.st_mtime_ns,uuid=uuid,
            reused_historical_sha256=sha256(raw))]
    elif attack=='raw_uuid': altered['raw_root_uuid']='substituted_uuid'
    elif attack=='qa_output_identity': altered['canonical_qa_output_sha256']='substituted_qa_output'
    elif attack=='raw_error_convention': group['raw_error_convention']['origin']='different_reader'
    elif attack=='flow_substitution': group['flow'][0]['raw_content']+=1.
    assert altered['inputs']==original['inputs']
    assert altered['code']==original['code']
    domain_inputs['sidecar'].write_text(json.dumps(altered))
    with pytest.raises(ValueError):
        load_optional(domain_inputs)
