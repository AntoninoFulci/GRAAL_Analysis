"""Public command-line contracts for reconstruction entry points."""

from pathlib import Path
import importlib
import math
import subprocess
import sys

import pytest

from graal_common.io import trees
from reconstruction import reconstruct_2pi0
from reconstruction import reconstruct_eta_pi0_bdt
from reconstruction import reconstruct_eta_pi0_chi2
from reconstruction.core import reco_physics as rp


COMMON_OPTIONS = {
    "--input-dir",
    "--output-file",
    "--input-tree",
    "--chi2-cut",
    "--partner",
    "--missing-mass-window",
}


@pytest.mark.parametrize(
    ("module", "extra_options", "absent_options"),
    [
        (
            "reconstruction.reconstruct_eta_pi0_chi2",
            set(),
            {"--model-dir"},
        ),
        (
            "reconstruction.reconstruct_eta_pi0_bdt",
            {"--model-dir", "--profile", "--bdt-variant", "--stage2-model-dir", "--pairing-method"},
            set(),
        ),
        (
            "reconstruction.reconstruct_eta_pi0_bdt_sideband",
            {"--model-dir", "--profile", "--bdt-variant", "--stage2-model-dir", "--pairing-method"},
            set(),
        ),
        (
            "reconstruction.reconstruct_2pi0",
            set(),
            {"--model-dir"},
        ),
    ],
)
def test_help_exposes_expected_options(module, extra_options, absent_options):
    result = subprocess.run(
        [sys.executable, "-m", module, "--help"],
        text=True,
        capture_output=True,
    )

    assert result.returncode == 0, result.stderr
    for option in COMMON_OPTIONS | extra_options:
        assert option in result.stdout
    for option in absent_options:
        assert option not in result.stdout


def test_eta_pi0_chi2_defaults_build_expected_configuration(monkeypatch):
    observed = {}
    monkeypatch.setattr(
        reconstruct_eta_pi0_chi2,
        "run_reconstruction",
        lambda cfg, channel, gate=None: observed.update(
            cfg=cfg, channel=channel, gate=gate
        ),
    )
    monkeypatch.setattr(sys, "argv", ["reconstruct_eta_pi0_chi2"])

    reconstruct_eta_pi0_chi2.main()

    cfg = observed["cfg"]
    assert cfg.input_dir == Path("results/_cache/03_selected")
    assert cfg.output_file == Path("results/reco/reco_eta_pi0_chi2.root")
    assert cfg.input_tree == trees.AUTO
    assert cfg.output_tree == "reco_eta_pi0_chi2"
    assert cfg.chi2_cut == 10.0
    assert cfg.partner_mass == rp.M_PROTON
    assert cfg.missing_mass_window == 0.06
    assert observed["channel"] is rp.ETA_PI0
    assert observed["gate"] is None


class _Gate:
    def __init__(self):
        self.checked = None
        self.checked_profile = None

    def check_hypothesis(self, hypothesis):
        self.checked = hypothesis

    def check_profile(self, profile, *, energy_range_gev=None):
        self.checked_profile = profile


def test_eta_pi0_bdt_defaults_load_gate_and_build_expected_configuration(monkeypatch):
    observed = {}
    gate = _Gate()

    def load_gate(_cls, path):
        observed["model_dir"] = path
        return gate

    monkeypatch.setattr(
        reconstruct_eta_pi0_bdt.Stage1Gate,
        "load",
        classmethod(load_gate),
    )
    monkeypatch.setattr(
        reconstruct_eta_pi0_bdt,
        "run_reconstruction",
        lambda cfg, channel, gate=None: observed.update(
            cfg=cfg, channel=channel, gate=gate
        ),
    )
    monkeypatch.setattr(sys, "argv", ["reconstruct_eta_pi0_bdt", "--profile", "uv"])

    reconstruct_eta_pi0_bdt.main()

    cfg = observed["cfg"]
    assert observed["model_dir"] == reconstruct_eta_pi0_bdt.resolve_model_dir("uv")
    assert cfg.input_dir == Path("results/_cache/03_selected")
    assert cfg.output_file == Path("results/reco/reco_eta_pi0_bdt.root")
    assert cfg.input_tree == trees.AUTO
    assert cfg.output_tree == "reco_eta_pi0_bdt"
    assert cfg.chi2_cut == 10.0
    assert cfg.partner_mass == rp.M_PROTON
    assert cfg.missing_mass_window == 0.06
    assert gate.checked is rp.ETA_PI0.hypothesis
    assert gate.checked_profile.name == "uv"
    assert cfg.energy_range_gev == (1.1, 1.5)
    assert observed["channel"] is rp.ETA_PI0
    assert observed["gate"] is gate
    assert cfg.stage2_model_dir is None
    assert cfg.pairing_method == 'stage2'


def test_eta_pi0_bdt_vis_profile_checks_gate_and_sets_exact_energy_range(
    monkeypatch,
):
    observed = {}
    gate = _Gate()
    monkeypatch.setattr(
        reconstruct_eta_pi0_bdt.Stage1Gate,
        "load",
        classmethod(lambda _cls, _path: gate),
    )
    monkeypatch.setattr(
        reconstruct_eta_pi0_bdt,
        "run_reconstruction",
        lambda cfg, channel, gate=None: observed.update(
            cfg=cfg, channel=channel, gate=gate
        ),
    )
    monkeypatch.setattr(
        sys, "argv", ["reconstruct_eta_pi0_bdt", "--profile", "vis"]
    )

    reconstruct_eta_pi0_bdt.main()

    assert gate.checked_profile.name == "vis"
    assert observed["cfg"].energy_range_gev == (0.9313, 1.10)


def test_eta_pi0_bdt_sideband_defaults_build_broad_control_configuration(
    monkeypatch,
):
    module = importlib.import_module(
        "reconstruction.reconstruct_eta_pi0_bdt_sideband"
    )
    observed = {}
    gate = _Gate()
    monkeypatch.setattr(module.Stage1Gate, "load", classmethod(lambda _cls, _path: gate))
    monkeypatch.setattr(
        module,
        "run_reconstruction",
        lambda cfg, channel, gate=None: observed.update(
            cfg=cfg, channel=channel, gate=gate
        ),
    )
    monkeypatch.setattr(sys, "argv", ["reconstruct_eta_pi0_bdt_sideband", "--profile", "uv"])

    module.main()

    cfg = observed["cfg"]
    assert cfg.output_file == Path("results/reco/reco_eta_pi0_bdt_sideband.root")
    assert cfg.output_tree == "reco_eta_pi0_bdt_sideband"
    assert math.isinf(cfg.chi2_cut)
    assert cfg.missing_mass_window == 0.0
    assert cfg.pairing_method == 'stage2'
    assert gate.checked is rp.ETA_PI0.hypothesis
    assert observed["channel"] is rp.ETA_PI0
    assert observed["gate"] is gate


@pytest.mark.parametrize("module_name", ["reconstruct_eta_pi0_bdt", "reconstruct_eta_pi0_bdt_sideband"])
def test_named_bdt_requires_profile_before_loading(module_name, monkeypatch, capsys):
    module = importlib.import_module(f"reconstruction.{module_name}")
    monkeypatch.setattr(sys, "argv", [module_name])
    with pytest.raises(SystemExit) as error:
        module.main()
    assert error.value.code == 2
    assert "--profile" in capsys.readouterr().err


@pytest.mark.parametrize("module_name", ["reconstruct_eta_pi0_bdt", "reconstruct_eta_pi0_bdt_sideband"])
@pytest.mark.parametrize("options,expected", [
    (["--profile", "vis", "--bdt-variant", "phase-space"], "phase_space/vis"),
    (["--model-dir", "/explicit/bundle", "--pairing-method", "chi2"], "/explicit/bundle"),
    (["--profile", "uv", "--bdt-variant", "phase-space", "--model-dir", "/explicit/bundle"], "/explicit/bundle"),
])
def test_bdt_variant_and_explicit_override_reach_reconstruction(module_name, options, expected, monkeypatch):
    module = importlib.import_module(f"reconstruction.{module_name}")
    observed = {}
    monkeypatch.setattr(module.Stage1Gate, "load", classmethod(lambda _cls, path: observed.update(path=path) or _Gate()))
    monkeypatch.setattr(module, "run_reconstruction", lambda cfg, *_args, **_kwargs: observed.update(cfg=cfg))
    monkeypatch.setattr(sys, "argv", [module_name, *options])
    module.main()
    assert str(observed["path"]).endswith(expected)
    assert observed["cfg"].model_dir == observed["path"]


@pytest.mark.parametrize('module_name', ['reconstruct_eta_pi0_bdt', 'reconstruct_eta_pi0_bdt_sideband'])
@pytest.mark.parametrize('method', ['auto', 'chi2', 'stage2'])
def test_pairing_method_reaches_bdt_runtime(module_name, method, monkeypatch):
    module = importlib.import_module(f'reconstruction.{module_name}')
    observed = {}
    monkeypatch.setattr(module.Stage1Gate, 'load', classmethod(lambda _cls, _path: _Gate()))
    monkeypatch.setattr(module, 'run_reconstruction', lambda cfg, *_args, **_kwargs: observed.update(cfg=cfg))
    monkeypatch.setattr(sys, 'argv', [module_name, '--profile', 'uv', '--pairing-method', method])
    module.main()
    assert observed['cfg'].pairing_method == method


@pytest.mark.parametrize('module_name', ['reconstruct_eta_pi0_bdt', 'reconstruct_eta_pi0_bdt_sideband'])
def test_chi2_override_rejects_stage2_bundle_before_loading(module_name, monkeypatch, capsys):
    module = importlib.import_module(f'reconstruction.{module_name}')
    monkeypatch.setattr(sys, 'argv', [module_name, '--profile', 'uv', '--pairing-method', 'chi2',
                                    '--stage2-model-dir', '/stage2'])
    with pytest.raises(SystemExit) as error:
        module.main()
    assert error.value.code == 2
    assert 'cannot combine' in capsys.readouterr().err


@pytest.mark.parametrize("module_name", ["reconstruct_eta_pi0_bdt", "reconstruct_eta_pi0_bdt_sideband"])
def test_source_bdt_cli_resolves_checkout_independently_of_imported_package(module_name, monkeypatch, tmp_path):
    module = importlib.import_module(f"reconstruction.{module_name}")
    from reconstruction.runtime import stage1_gate
    monkeypatch.setattr(stage1_gate, "MODEL_ROOT", tmp_path / "installed-package/cache")
    monkeypatch.chdir(tmp_path)
    observed = {}
    monkeypatch.setattr(module.Stage1Gate, "load", classmethod(lambda _cls, path: observed.update(path=path) or _Gate()))
    monkeypatch.setattr(module, "run_reconstruction", lambda *_args, **_kwargs: None)
    monkeypatch.setattr(sys, "argv", [module_name, "--profile", "uv"])
    module.main()
    expected = Path(module.__file__).resolve().parents[1] / "results/_cache/bdt_models/geant4/uv"
    assert observed["path"] == expected


def test_2pi0_defaults_build_expected_configuration(monkeypatch):
    observed = {}
    monkeypatch.setattr(
        reconstruct_2pi0,
        "run_reconstruction",
        lambda cfg, channel, gate=None: observed.update(
            cfg=cfg, channel=channel, gate=gate
        ),
    )
    monkeypatch.setattr(sys, "argv", ["reconstruct_2pi0"])

    reconstruct_2pi0.main()

    cfg = observed["cfg"]
    assert cfg.input_dir == Path("results/_cache/03_selected")
    assert cfg.output_file == Path("results/reco/reco_2pi0.root")
    assert cfg.input_tree == trees.AUTO
    assert cfg.output_tree == "reco_2pi0"
    assert cfg.chi2_cut == 10.0
    assert cfg.partner_mass == rp.M_PROTON
    assert cfg.missing_mass_window == 0.06
    assert observed["channel"] is rp.TWO_PI0
    assert observed["gate"] is None


@pytest.mark.parametrize('module', [
    'reconstruction.reconstruct_eta_pi0_chi2',
    'reconstruction.reconstruct_eta_pi0_bdt',
    'reconstruction.reconstruct_eta_pi0_bdt_sideband',
    'reconstruction.reconstruct_2pi0',
])
@pytest.mark.parametrize('option', ['--no-fit', '--with-kinematic-fit', '--fit-cl'])
def test_retired_selection_options_are_rejected(module, option, monkeypatch):
    monkeypatch.setattr(sys, "argv", [module, option] + (["0.01"] if option == "--fit-cl" else []))
    with pytest.raises(SystemExit) as error:
        importlib.import_module(module).main()
    assert error.value.code == 2


@pytest.mark.parametrize('module_name', ['reconstruct_eta_pi0_bdt', 'reconstruct_eta_pi0_bdt_sideband'])
@pytest.mark.parametrize('options,reason', [
    (['--model-dir', '/explicit/stage1'], '--profile'),
    (['--profile', 'uv', '--workers', '2'], 'serial'),
])
def test_stage2_cli_requires_explicit_profile_and_serial_before_loading(module_name, options, reason, monkeypatch, capsys):
    monkeypatch.setattr(sys, 'argv', ['reco', '--stage2-model-dir', '/stage2', *options])
    with pytest.raises(SystemExit) as error:
        importlib.import_module(f'reconstruction.{module_name}').main()
    assert error.value.code == 2
    assert reason in capsys.readouterr().err
