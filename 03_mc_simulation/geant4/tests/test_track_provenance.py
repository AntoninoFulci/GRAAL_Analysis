"""Synthetic dictionary/callback/CLI checks. No initialization or transport."""
import importlib.util
import json
import shlex
import os
from pathlib import Path
import subprocess

import pytest
import uproot

SOURCE = Path(__file__).resolve().parents[1]


def checker_path():
    value = os.environ.get("GRAAL_TRACK_PROVENANCE_CHECK")
    if not value:
        pytest.skip("Set GRAAL_TRACK_PROVENANCE_CHECK to the synthetic checker")
    checker = Path(value)
    assert checker.is_file(), "Build graal_track_provenance_check (synthetic only)"
    return checker


def check(name, *args):
    checker = checker_path()
    result = subprocess.run([str(checker), name, *map(str, args)], text=True, capture_output=True, timeout=30)
    assert result.returncode == 0, result.stdout + result.stderr


def test_passive_parent_and_zero_hit_track():
    check("passive")


def test_identical_primaries_use_actual_object_identity():
    check("identical")


def test_created_not_tracked_and_abort_incomplete():
    check("untracked")


def test_duplicate_cycle_missing_parent_and_event_reuse():
    check("invalid")


def test_diagnostic_option_gate(tmp_path):
    check("options")
    assert not (Path.cwd() / "missing-output").exists()


def test_truth_tables_and_unavailable_primary(tmp_path):
    check("tables", tmp_path)
    with uproot.open(tmp_path / "transport.root") as root:
        tracks = root["truth_tracks"].arrays(library="np")
        assert list(tracks["track"]) == [10, 20]
        assert list(tracks["tracking_status"]) == ["tracked", "created_not_tracked"]
        assert tracks["creation_x_mm"].dtype.name == "float64"
        primaries = root["truth_primary_tracks"].arrays(library="np")
        assert list(primaries["track"]) == [10, -1]
        assert list(primaries["status"]) == ["mapped", "unavailable"]
        events = root["truth_events"].arrays(library="np")
        assert list(events["status"]) == ["incomplete", "aborted"]
        metadata = json.loads(str(root["truth_provenance_metadata"]))
        assert metadata["schema_version"] == 1
        assert metadata["boundary"] == "physical_sensitive_element"
        assert "sha256" in metadata["file_identity"]
        assert "callback-observed" in metadata["creation_census_scope"]
        assert "zero-energy" in metadata["creation_census_scope"]


def test_observational_callback_and_existing_schema_contract():
    source = (SOURCE / "src/transport.cc").read_text()
    callbacks = source.split("class PrimaryIdentityLookup", 1)[1].split("// Validate our flat", 1)[0]
    assert "stackManager->GetDefaultClassification()" in callbacks
    assert "GetPrimaryParticle()" in source
    for call in ("G4Random", "G4UniformRand", "setTheSeed", "SetTrackStatus", "SetTrackID"):
        assert call not in callbacks
    assert source.index("truth_mode.Validate") < source.index("fs::create_directory(output)")
    assert source.index("truth_mode.Validate") < source.index("std::make_unique<OrderedTransport>")
    hits = (SOURCE / "src/DetectorHits.hh").read_text()
    fields = hits.split('} else steps = &output.Book("detector_steps", {', 1)[1].split('primaries =', 1)[0]
    assert '"pre_boundary"' in fields and '"creator_process"' in fields
    assert '"creation_status"' not in fields


def legacy_module(name):
    spec = importlib.util.spec_from_file_location(name, SOURCE / "tests" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def writer_wrapper(tmp_path, mode):
    checker = checker_path()
    wrapper = tmp_path / "graal_mt_writer_check"
    wrapper.write_text(f"#!/bin/sh\nexec {shlex.quote(str(checker))} {mode} \"$@\"\n")
    wrapper.chmod(0o700)
    return wrapper


def test_existing_root_writer_basket_flushes(tmp_path, monkeypatch):
    module = legacy_module("test_root_output")
    wrapper = writer_wrapper(tmp_path, "legacy_root_writer")
    monkeypatch.setattr(module, "root_writer", lambda: wrapper)
    module.test_root_writer_preserves_uint64_across_basket_flushes(tmp_path)


@pytest.mark.skipif(os.name != "posix", reason="POSIX file-size limit fixture")
def test_existing_root_writer_failure_retains_partial(tmp_path, monkeypatch):
    module = legacy_module("test_root_output")
    wrapper = writer_wrapper(tmp_path, "legacy_root_writer")
    monkeypatch.setattr(module, "root_writer", lambda: wrapper)
    module.test_storage_write_failure_never_promotes_partial_root(tmp_path)


@pytest.mark.parametrize("mode", ["ordered", "failure"])
def test_existing_ordered_writer_offsets_and_failure(tmp_path, mode):
    module = legacy_module("test_multithread_transport")
    wrapper = writer_wrapper(tmp_path, "legacy_ordered_writer")
    module.test_ordered_writer_offsets_and_cancels_waiting_workers([str(wrapper)], tmp_path, mode)


@pytest.mark.parametrize("scenario", ["urgent", "waiting", "postponed", "configured_status", "configured_particle", "configured_kill"])
def test_native_stack_classification_adapter(scenario):
    check("native_classification", scenario)


def test_deleted_secondary_address_reuse_adapter():
    check("deleted_secondary_reuse")


def material_conditions(tmp_path, material):
    path = tmp_path / f"{material}.dat"
    path.write_text(f"GRAAL_PERIOD_V1 fixture {material} 10 0 50 42\n-1 1 -1 1 1\n")
    return path


def material_cli(tmp_path, options, reason="GDML file not found", replay=False):
    macro = tmp_path / "empty.mac"
    macro.write_text("")
    output = tmp_path / "must-not-exist"
    args = [tmp_path / "missing.gdml"]
    if replay:
        args.append("--root-events")
    check("material_policy", reason, *args, macro, output, *options)
    assert not output.exists()


def test_material_policy_resolves_legacy_conditions_and_static_declarations(tmp_path):
    check("material_policy", "resolver", material_conditions(tmp_path, "P"), material_conditions(tmp_path, "D"))


@pytest.mark.parametrize("options,reason", [
    (["--target-material", "x"], "must be hydrogen or deuterium"),
    (["--target-material", ""], "must be hydrogen or deuterium"),
    (["--target-material", "hydrogen", "--target-material", "deuterium"], "Duplicate --target-material"),
    (["--target-material"], "Malformed or misplaced --target-material"),
    (["--target-material=hydrogen"], "Malformed or misplaced --target-material"),
    (["--target-material", "hydrogen", "extra"], "Malformed or misplaced --target-material"),
])
def test_material_policy_rejects_invalid_cli_before_output(tmp_path, options, reason):
    material_cli(tmp_path, options, reason)


@pytest.mark.parametrize("material,value", [("P", "hydrogen"), ("D", "deuterium")])
@pytest.mark.parametrize("reverse", [False, True])
def test_material_policy_matching_conditions_in_either_option_order(tmp_path, material, value, reverse):
    groups = [["--conditions", material_conditions(tmp_path, material)],
              ["--target-material", value], ["--storage", "full"], ["--truth-provenance", "off"]]
    if reverse:
        groups.reverse()
    material_cli(tmp_path, [arg for group in groups for arg in group])


@pytest.mark.parametrize("material,value", [("P", "deuterium"), ("D", "hydrogen")])
@pytest.mark.parametrize("reverse", [False, True])
def test_material_policy_conflicts_fail_before_output(tmp_path, material, value, reverse):
    groups = [["--conditions", material_conditions(tmp_path, material)], ["--target-material", value]]
    if reverse:
        groups.reverse()
    material_cli(tmp_path, [arg for group in groups for arg in group],
                 "--target-material conflicts with --conditions")


@pytest.mark.parametrize("options", [[], ["--target-material", "hydrogen"], ["--target-material", "deuterium"]])
def test_material_policy_static_options_preserve_preflight_and_rng(tmp_path, options):
    material_cli(tmp_path, options)


@pytest.mark.parametrize("material,value,reason", [
    ("D", "deuterium", "Free-proton replay cannot represent a deuterium period"),
    ("P", "hydrogen", "GDML file not found"),
])
def test_material_policy_keeps_conditions_replay_gate(tmp_path, material, value, reason):
    material_cli(tmp_path, ["--conditions", material_conditions(tmp_path, material),
                            "--target-material", value], reason, replay=True)


def test_material_policy_static_hydrogen_still_requires_replay_conditions(tmp_path):
    material_cli(tmp_path, ["--target-material", "hydrogen"],
                 "ROOT replay requires hydrogen period conditions", replay=True)
