"""Complete FLUKA input composition without hidden user-routine dependencies."""
import hashlib
import importlib.util
import json
from pathlib import Path

import pytest


SOURCE = Path(__file__).resolve().parents[1] / "geometry/assemble_input.py"
SPEC = importlib.util.spec_from_file_location("fluka_input_assembler", SOURCE)
assembler = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(assembler)
GEOMETRY = ("FREE\nGEOBEGIN,1,,,,,,COMBNAME\n    0    0\nRPP BOX1 -1 1 -1 1 -1 1\nEND\n"
            "REG1 5 +BOX1\nEND\nGEOEND\nMATERIAL,1,,0.0708,,,1,HYDROGEN\n"
            "ASSIGNMA,HYDROGEN,REG1\n")
UNIFIED_PHYSICS = ("* Photonuclear reactions for all materials and photon energies.\n"
                   "PHOTONUC,1,,,3,@LASTMAT,1\n"
                   "* Explicit atomic fluorescence, already enabled by PRECISIO.\n"
                   "EMFFLUO,1,3,@LASTMAT,1\n")


def replay_fixture():
    return ("!#define VIS\nTITLE\nGRAAL manual test\nFREE\nDEFAULTS,,,,,,,PRECISIO\n"
            "BEAM      , 1,,,,,,PHOTON\n#if VIS\nBEAMPOS,0,0,-.14\n#else\n"
            "BEAMPOS,0,0,.17\n#endif\n" + GEOMETRY.removeprefix("FREE\n") +
            UNIFIED_PHYSICS + "RANDOMIZ  ,1,42\nSTART     ,100\nSTOP\n")


def test_manual_replay_preserves_geometry_and_physics_and_is_idempotent():
    source = replay_fixture()
    replay = assembler.prepare_replay(source, period="uv", histories=7, seed=123)
    block = source[source.index("GEOBEGIN"):source.index("RANDOMIZ")]
    assert block in replay
    assert "BEAM,1,,,,,,PROTON\nSOURCE\n" in replay
    assert "START,7\n" in replay and "RANDOMIZ,1,123\n" in replay
    assert replay.count("USRICALL,1\n") == replay.count("USERDUMP,100,49,0,1\n") == 1
    assert replay.count("USROCALL,1\n") == 1
    assert assembler.prepare_replay(replay, period="uv", histories=7, seed=123) == replay


def test_manual_replay_selects_vis_explicitly():
    replay = assembler.prepare_replay(replay_fixture(), period="vis", histories=1, seed=1)
    assert replay.startswith("#define VIS\n")
    uv = assembler.prepare_replay(replay, period="uv", histories=1, seed=1)
    assert uv.startswith("*#define VIS\n")


def test_manual_replay_accepts_repeated_free_format_marker_from_flair():
    source = replay_fixture().replace("GEOEND\n", "GEOEND\nFREE\n")
    replay = assembler.prepare_replay(source, period="uv", histories=1, seed=1)
    assert replay.count("FREE\n") == 2


def test_manual_replay_preserves_fixed_low_pwxs_string_blank():
    card = (f"{'LOW-PWXS':<10}{'0.0':>10}{'':>10}{'296.0':>10}"
            f"{'BLCKHOLE':>10}{'M013':>10}{'1.0':>10}{'JEFF-3.3':<8}\n")
    block = "FIXED\n" + card + "FREE\n"
    source = replay_fixture().replace("RANDOMIZ", block + "RANDOMIZ")
    replay = assembler.prepare_replay(source, period="uv", histories=7, seed=123)
    assert block in replay
    assert card[20:30] == " " * 10
    assert assembler.prepare_replay(replay, period="uv", histories=7, seed=123) == replay


@pytest.mark.parametrize("block", ["FIXED\nSTART             7\nFREE\n",
                                  "FIXED\nLOW-PWXS\n",
                                  "FIXED\nFIXED\nFREE\n",
                                  "#if VIS\nFIXED\nFREE\n#endif\n"])
def test_manual_replay_rejects_unsupported_fixed_blocks(block):
    source = replay_fixture().replace("RANDOMIZ", block + "RANDOMIZ")
    with pytest.raises(ValueError):
        assembler.prepare_replay(source, period="uv", histories=7, seed=123)


@pytest.mark.parametrize("options", [dict(histories=0), dict(histories=1.5), dict(seed=0),
                                     dict(seed=900000000), dict(period="other")])
def test_manual_replay_rejects_invalid_controls(options):
    values = dict(period="uv", histories=1, seed=1) | options
    with pytest.raises(ValueError):
        assembler.prepare_replay(replay_fixture(), **values)


@pytest.mark.parametrize("change", [
    lambda text: text.replace("FREE\n", "FIXED\n"),
    lambda text: text.replace("STOP\n", "STOP\nSTART,5\n"),
    lambda text: text.replace("STOP\n", "STOP\n#include other.inp\n"),
    lambda text: text.replace("STOP\n", "STOP\n#define VIS\n"),
    lambda text: text.replace("START     ,100\n", "#if VIS\nSTART,100\n#endif\n"),
    lambda text: text.replace("RANDOMIZ  ,1,42\n", ""),
])
def test_manual_replay_rejects_ambiguous_or_external_decks(change):
    with pytest.raises(ValueError):
        assembler.prepare_replay(change(replay_fixture()), period="uv", histories=1, seed=1)


def test_photon_default_is_complete_and_has_no_user_routine_dependency():
    deck = assembler.compose(GEOMETRY, position_cm=(0., 0., .17))
    assert deck.startswith("TITLE\nGRAAL native standalone photon diagnostic\nFREE\nDEFAULTS,,,,,,,PRECISIO\n")
    assert "BEAM,1,,,,,,PHOTON\n" in deck
    position = next(line for line in deck.splitlines() if line.startswith("BEAMPOS,")).split(",")[1:]
    assert list(map(float, position)) == pytest.approx([0, 0, .17, 0, 0])
    assert deck.endswith("RANDOMIZ,1,26111931\nSTART,100\nSTOP\n")
    assert all(card not in deck.splitlines() for card in ["SOURCE", "USRICALL,1", "USERDUMP,100,49,0,1", "USROCALL,1"])
    assert deck.count("FREE\n") == 1
    assert GEOMETRY.removeprefix("FREE\n") in deck


def test_replay_retains_existing_source_bridge_composition():
    deck = assembler.compose(GEOMETRY, mode="replay", histories=2)
    assert "BEAM,1,,,,,,PROTON\nSOURCE\n" in deck
    assert "BEAMPOS" not in deck
    assert deck.endswith("RANDOMIZ,1,26111931\nUSRICALL,1\nUSERDUMP,100,49,0,1\nSTART,2\nUSROCALL,1\nSTOP\n")


@pytest.mark.parametrize("options", [{"histories": 0}, {"histories": 1.5}, {"seed": 0},
                                    {"momentum_gev": float("nan")}, {"momentum_gev": -1},
                                    {"position_cm": [0, 0, float("inf")]}, {"mode": "other"},
                                    {"mode": "replay"}])
def test_invalid_run_controls_are_rejected(options):
    with pytest.raises(ValueError):
        assembler.compose(GEOMETRY, **options)


def test_already_complete_input_is_rejected_instead_of_duplicating_cards():
    with pytest.raises(ValueError, match="geometry-only"):
        assembler.compose(GEOMETRY + "START,2\nSTOP\n")


def test_assembly_records_geometry_source_and_default_position(tmp_path, monkeypatch):
    monkeypatch.delattr(hashlib, "file_digest", raising=False)  # Python 3.10
    geometry = tmp_path / "geometry.inp"
    geometry.write_text(GEOMETRY)
    (tmp_path / "geometry.json").write_text(json.dumps({"target": {"centre_mm": [0, 0, 1.7]}}))
    output = tmp_path / "photon.inp"
    manifest = assembler.assemble(geometry, output)
    position = next(line for line in output.read_text().splitlines() if line.startswith("BEAMPOS,")).split(",")[1:]
    assert list(map(float, position)) == pytest.approx([0, 0, .17, 0, 0])
    assert manifest["geometry_sha256"] == hashlib.sha256(geometry.read_bytes()).hexdigest()
    assert manifest["assembler_sha256"] == hashlib.sha256(SOURCE.read_bytes()).hexdigest()
    assert manifest["dependencies"] == []
    assert json.loads((tmp_path / "photon.inp.json").read_text()) == manifest
    assert geometry.read_text() == GEOMETRY


def test_existing_output_is_never_overwritten(tmp_path):
    geometry = tmp_path / "geometry.inp"
    geometry.write_text(GEOMETRY)
    output = tmp_path / "photon.inp"
    output.write_text("preserved")
    with pytest.raises(FileExistsError):
        assembler.assemble(geometry, output, position_cm=(0, 0, 0))
    assert output.read_text() == "preserved"


def test_replay_requires_real_explicit_dependencies_before_writing(tmp_path):
    geometry = tmp_path / "geometry.inp"
    geometry.write_text(GEOMETRY)
    output = tmp_path / "replay.inp"
    with pytest.raises(ValueError, match="replay.*dependencies"):
        assembler.assemble(geometry, output, mode="replay", histories=2)
    assert not output.exists()


def test_replay_manifest_pins_external_source_and_executable(tmp_path):
    geometry = tmp_path / "geometry.inp"
    geometry.write_text(GEOMETRY)
    primaries = tmp_path / "graal_primaries.dat"
    primaries.write_text("0 1 0 0 0\n7 0 0 1\n")
    executable = tmp_path / "graal_fluka"
    executable.write_bytes(b"test dependency bytes")
    manifest = assembler.assemble(geometry, tmp_path / "replay.inp", mode="replay", histories=1,
                                  primaries=primaries, executable=executable)
    assert {item["role"] for item in manifest["dependencies"]} == {"replay_primaries", "custom_executable"}
    assert all(item["sha256"] and item["path"] for item in manifest["dependencies"])


def selected_deck(deck, *, vis):
    """Test helper for the limited conditional syntax used by the assembler."""
    output, active = [], True
    for line in deck.splitlines(keepends=True):
        if line == "#if VIS\n": active = vis
        elif line == "#else\n": active = not active
        elif line == "#endif\n": active = True
        elif line == "*#define VIS\n": continue
        elif active: output.append(line)
    return "".join(output)


def test_unified_input_selects_exact_period_records_and_target_positions():
    uv = GEOMETRY.replace("RPP BOX1 -1 1 -1 1 -1 1\n", "RPP BOX1 -1 1 -1 1 -1 1\nRPP BOX2 0 1 0 1\n        0 1\n")
    vis = uv.replace("RPP BOX2 0 1 0 1\n        0 1\n", "RPP BOX2 0 1 0 1\n        0 1.000000000000001\n")
    deck = assembler.compose_unified(uv, vis, uv_position_cm=(0, 0, .17), vis_position_cm=(0, 0, -.14))
    assert selected_deck(deck, vis=False).replace(assembler.UNIFIED_PHYSICS, "") == assembler.compose(uv, position_cm=(0, 0, .17))
    assert selected_deck(deck, vis=True).replace(assembler.UNIFIED_PHYSICS, "") == assembler.compose(vis, position_cm=(0, 0, -.14))
    assert deck.count("RPP BOX1 ") == 1
    assert deck.count("RPP BOX2 ") == 2
    assert deck.count("ASSIGNMA,") == 1


def test_unified_physics_is_shared_after_materials_before_run():
    deck = assembler.compose_unified(GEOMETRY, GEOMETRY, uv_position_cm=(0, 0, 0), vis_position_cm=(0, 0, 0))
    maintained = (SOURCE.parents[1] / "inputs/graal.inp").read_text()
    start = maintained.index("* Photonuclear reactions")
    physics = maintained[start:maintained.index("RANDOMIZ", start)]
    assert deck.count(physics) == 1
    for vis in (False, True):
        selected = selected_deck(deck, vis=vis)
        assert selected.index("ASSIGNMA,") < selected.index(physics) < selected.index("RANDOMIZ,")


def test_unified_physics_keeps_executable_emf_and_neutron_string_contract():
    cards = [line.split(",") for line in assembler.UNIFIED_PHYSICS.splitlines() if line.startswith("EMFCUT")]
    assert len(cards) == 2, "preserve both maintained EMFCUT cards during regeneration"
    production = next(fields for fields in cards if fields[-1].strip() == "PROD-CUT")
    transport = next(fields for fields in cards if fields[-1].strip() != "PROD-CUT")
    assert float(production[1]) == float(transport[1]) < 0
    assert float(production[2]) == float(transport[2]) == 0.0001
    assert float(production[1]) == -0.001
    assert float(production[3]) == 1
    low_pwxs = next(line for line in assembler.UNIFIED_PHYSICS.splitlines() if line.startswith("LOW-PWXS"))
    assert "FIXED\n" + low_pwxs + "\nFREE\n" in assembler.UNIFIED_PHYSICS
    assert low_pwxs[20:30] == " " * 10
    assert low_pwxs[40:60] == f"{'BLCKHOLE':>10}{'M013':>10}"


@pytest.mark.parametrize("change", [
    lambda text: text.replace("RPP BOX1", "RPP BOX2"),
    lambda text: text.replace("RPP BOX1", "PLA BOX1"),
    lambda text: text.replace("REG1 5 +BOX1", "REG2 5 +BOX1"),
    lambda text: text.replace("HYDROGEN,REG1", "HYDROGEN,REG2"),
    lambda text: text.replace("GEOBEGIN,1", "GEOBEGIN,0"),
])
def test_unified_input_rejects_incompatible_period_layouts(change):
    with pytest.raises(ValueError):
        assembler.compose_unified(GEOMETRY, change(GEOMETRY), uv_position_cm=(0, 0, 0), vis_position_cm=(0, 0, 0))


def test_unified_input_rejects_duplicate_body_names_even_if_periods_match():
    duplicated = GEOMETRY.replace("END\n", "RPP BOX1 -2 2 -2 2 -2 2\nEND\n", 1)
    with pytest.raises(ValueError, match="duplicate"):
        assembler.compose_unified(duplicated, duplicated, uv_position_cm=(0, 0, 0), vis_position_cm=(0, 0, 0))


def test_unified_assembly_reads_each_target_and_records_both_inputs(tmp_path):
    paths = []
    for period, z in (("uv", 1.7), ("vis", -1.4)):
        directory = tmp_path / period
        directory.mkdir()
        path = directory / "geometry.inc"
        path.write_text(GEOMETRY)
        (directory / "geometry.json").write_text(json.dumps({"target": {"centre_mm": [0, 0, z]}}))
        paths.append(path)
    output = tmp_path / "unified.inp"
    manifest = assembler.assemble_unified(*paths, output)
    for vis, expected in ((False, .17), (True, -.14)):
        selected = selected_deck(output.read_text(), vis=vis)
        position = next(line for line in selected.splitlines() if line.startswith("BEAMPOS,"))
        assert list(map(float, position.split(",")[1:])) == pytest.approx([0, 0, expected, 0, 0])
    assert manifest["geometry_uv_sha256"] == hashlib.sha256(paths[0].read_bytes()).hexdigest()
    assert manifest["geometry_vis_sha256"] == hashlib.sha256(paths[1].read_bytes()).hexdigest()
    assert manifest["position_metadata_uv_sha256"] == hashlib.sha256(paths[0].with_suffix(".json").read_bytes()).hexdigest()
    assert manifest["position_metadata_vis_sha256"] == hashlib.sha256(paths[1].with_suffix(".json").read_bytes()).hexdigest()
    assert json.loads(output.with_suffix(".inp.json").read_text()) == manifest
    with pytest.raises(FileExistsError):
        assembler.assemble_unified(*paths, output)


def test_unified_cli_rejects_replay_dependencies(tmp_path):
    with pytest.raises(SystemExit):
        assembler.main([str(tmp_path / "uv.inc"), str(tmp_path / "out.inp"),
                        "--vis-geometry", str(tmp_path / "vis.inc"), "--mode", "replay"])


def test_unified_cli_writes_input_and_sidecar(tmp_path, capsys):
    paths = []
    for period in ("uv", "vis"):
        directory = tmp_path / period
        directory.mkdir()
        path = directory / "geometry.inc"
        path.write_text(GEOMETRY)
        path.with_suffix(".json").write_text(json.dumps({"target": {"centre_mm": [0, 0, 0]}}))
        paths.append(path)
    output = tmp_path / "out.inp"
    assembler.main([str(paths[0]), str(output), "--vis-geometry", str(paths[1])])
    assert json.loads(capsys.readouterr().out)["mode"] == "unified_photon"
    assert output.exists() and output.with_suffix(".inp.json").exists()
