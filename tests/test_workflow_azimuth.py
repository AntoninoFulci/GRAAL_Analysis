"""Azimuth definitions must survive planning and explicit product reuse."""
from pathlib import Path
from types import SimpleNamespace

import pytest
import yaml

from graal_workflow.cli import parse_args
from graal_workflow.stage_configuration import normalize_stage_configuration
from graal_workflow import models, paths, planning, stage_inputs


def configuration():
    return dict(schema_version=1, campaign=dict(mode='test_data'),
                profiles={p: dict(enabled=True) for p in ('uv', 'vis')},
                stages={
                    **{s: dict(common=dict(enabled=False)) for s in
                       ('selection', 'monte_carlo', 'bdt', 'reconstruction', 'extraction', 'plots')},
                    **{s: dict(enabled=False) for s in
                       ('preanalysis', 'calibration', 'flux_study', 'comparison')},
                })


def test_default_is_historical_and_cli_override_reaches_both_profiles(tmp_path):
    data = configuration()
    default = normalize_stage_configuration(data).data
    assert all(default['stages']['extraction'][p]['azimuth_policy'] == 'pair_sum'
               for p in ('uv', 'vis'))
    path = tmp_path / 'campaign.yaml'
    path.write_text(yaml.safe_dump(data))
    parsed = parse_args([str(path), '--azimuth-policy', 'complementary'])
    assert all(parsed.stage_configuration.data['stages']['extraction'][p]['azimuth_policy']
               == 'complementary' for p in ('uv', 'vis'))


@pytest.mark.parametrize('value', ['auto', '', None, True])
def test_invalid_policy_fails_during_configuration(value):
    data = configuration()
    data['stages']['extraction']['common']['azimuth_policy'] = value
    with pytest.raises(ValueError, match='azimuth_policy'):
        normalize_stage_configuration(data)


def test_mixed_profile_definitions_cannot_be_combined():
    data = configuration()
    data['stages']['comparison']['enabled'] = True
    data['stages']['extraction']['uv'] = dict(azimuth_policy='complementary')
    with pytest.raises(ValueError, match='matching UV/VIS azimuth_policy'):
        normalize_stage_configuration(data)


@pytest.mark.parametrize('policy', ['pair_sum', 'complementary'])
def test_legacy_plan_and_parser_carry_policy(tmp_path, policy):
    parsed = parse_args(['--legacy-phase-space-training', '--mode', 'test_data',
                         '--azimuth-policy', policy, '--check'])
    assert parsed.azimuth_policy == policy
    mode = paths.mode_config('test_data', tmp_path)
    locations = paths.build_paths(mode)
    plan = planning.build_pipeline_plan(mode, locations, models.PreflightResult('root'),
                                        azimuth_policy=policy)
    extraction = [s for s in models.flatten_stages(plan) if s.kind == 'extract']
    assert len(extraction) == 2
    assert all(s.argv[s.argv.index('--azimuth-policy') + 1] == policy for s in extraction)


def test_structured_extraction_plan_is_explicit_and_does_not_launch_upstream(tmp_path):
    from graal_workflow.stage_planning import build_stage_plan
    data = configuration()
    data['campaign'].update(repo_root=str(Path(__file__).resolve().parents[1]),
                            output_dir=str(tmp_path / 'out'))
    data['profiles']['vis']['enabled'] = False
    data['stages']['extraction']['common'].update(enabled=True, azimuth_policy='complementary')
    data['inputs'] = dict(calibration=dict(root=str(tmp_path/'flux.root'), qa=str(tmp_path/'flux.qa.json')),
                          reconstruction=dict(uv=dict(chi2=str(tmp_path/'raw.root'), bdt=str(tmp_path/'bdt.root'))))
    plan = build_stage_plan(normalize_stage_configuration(data))
    assert len(plan.entries) == 1
    stage = plan.entries[0]
    assert stage.kind == 'extract'
    assert stage.argv[stage.argv.index('--azimuth-policy') + 1] == 'complementary'


@pytest.mark.parametrize('recorded,requested', [('pair_sum', 'complementary'),
                                              ('complementary', 'pair_sum')])
def test_external_product_rejects_policy_mismatch_before_opening_payload(monkeypatch, recorded, requested):
    from observable_extraction.io import root_input
    monkeypatch.setattr(root_input, 'read_output_contract',
                        lambda _: SimpleNamespace(azimuth_policy=recorded))
    config = dict(stages=dict(extraction=dict(uv=dict(azimuth_policy=requested))))
    with pytest.raises(ValueError, match='azimuth_policy'):
        stage_inputs._extraction(Path('unused.root'), config, 'uv')
