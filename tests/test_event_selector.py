"""Publication behavior for event-selection outputs."""

from array import array
import math
from pathlib import Path
import sys

import pytest

from event_selector import select_events


def _write_preanalysis_fixture(path: Path, *, events=None, omit=()) -> None:
    import ROOT

    output = ROOT.TFile(str(path), "RECREATE")
    tree = ROOT.TTree("h80", "h80")
    vector_type = "ROOT::Math::LorentzVector<ROOT::Math::PxPyPzE4D<double> >"
    vector = getattr(ROOT, vector_type)
    vector_list = ROOT.std.vector(vector_type)
    gammas = vector_list()
    protons = vector_list()
    pions_theta = ROOT.std.vector("double")()
    charged_theta = ROOT.std.vector("float")()
    run_number = array("i", [1321])
    polarization = array("i", [1])
    xstrip = array("f", [3.75])
    tree.Branch("gammas", vector_list.__cpp_name__, gammas)
    if "protons" not in omit:
        tree.Branch("protons", vector_list.__cpp_name__, protons)
    if "pions_theta" not in omit:
        tree.Branch("pions_theta", pions_theta)
    tree.Branch("fcharged_theta", charged_theta)
    tree.Branch("RunNumber", run_number, "RunNumber/I")
    tree.Branch("Polarization", polarization, "Polarization/I")
    tree.Branch("Xstrip", xstrip, "Xstrip/F")

    if events is None:
        events = [(4, [10.0], 1, []), (1, [10.0], 1, [])]
    for ngamma, proton_angles, nforward, pion_angles in events:
        gammas.clear()
        protons.clear()
        charged_theta.clear()
        pions_theta.clear()
        for _ in range(ngamma):
            gammas.push_back(vector(0.1, 0.0, 0.2, 0.3))
        for angle in proton_angles:
            theta = math.radians(angle)
            protons.push_back(vector(math.sin(theta), 0.0, math.cos(theta), 1.4))
        for _ in range(nforward):
            charged_theta.push_back(0.1)
        for angle in pion_angles:
            pions_theta.push_back(angle)
        tree.Fill()
    tree.Write()
    output.Close()


@pytest.mark.parametrize("event, accepted", [
    ((4, [10.0], 1, []), True),
    ((4, [60.0], 0, []), True),
    ((4, [24.999], 1, []), True),
    ((4, [25.0], 0, []), True),
    ((4, [25.001], 0, []), True),
    ((4, [25.0], 1, []), False),
    ((4, [10.0], 0, []), False),
    ((4, [10.0], 2, []), False),
    ((4, [60.0], 1, []), False),
    ((3, [10.0], 1, []), False),
    ((5, [10.0], 1, []), False),
    ((4, [], 1, []), False),
    ((4, [10.0, 60.0], 1, []), False),
    ((4, [10.0], 1, [5.0]), False),
    ((4, [60.0], 0, [60.0]), False),
])
def test_recoil_topology_selection(tmp_path, event, accepted):
    import ROOT

    source = tmp_path / "pre_sample.root"
    target = tmp_path / "selected.root"
    _write_preanalysis_fixture(source, events=[event])

    select_events._select_file(source, target)

    selected = ROOT.TFile.Open(str(target))
    try:
        assert selected.Get("h85").GetEntries() == int(accepted)
    finally:
        selected.Close()


@pytest.mark.parametrize("missing", ["protons", "pions_theta"])
def test_missing_pid_branch_preserves_previous_dataset(tmp_path, missing):
    source_dir = tmp_path / "pre"
    source_dir.mkdir()
    _write_preanalysis_fixture(source_dir / "pre_sample.root", omit=[missing])
    output_dir = tmp_path / "selected"
    output_dir.mkdir()
    sentinel = output_dir / "previous.root"
    sentinel.write_text("previous complete dataset")

    with pytest.raises(RuntimeError, match=f"missing branches:.*{missing}"):
        select_events.run(source_dir, output_dir)

    assert sentinel.read_text() == "previous complete dataset"
    assert list(output_dir.iterdir()) == [sentinel]


def test_cli_defaults_follow_numbered_data_layout(monkeypatch):
    monkeypatch.setattr(sys, "argv", ["select_events"])

    args = select_events.parse_args()

    assert args.input_dir == "data/02_pre_analyzed"
    assert args.output_dir == "results/_cache/03_selected"
    assert args.pattern == "pre_*.root"
    assert args.threads >= 1


def test_cli_accepts_explicit_rdataframe_thread_count(monkeypatch):
    monkeypatch.setattr(sys, "argv", ["select_events", "--threads", "3"])

    args = select_events.parse_args()

    assert args.threads == 3


def test_rdataframe_selection_preserves_metadata_in_h85(tmp_path):
    input_dir = tmp_path / "pre"
    input_dir.mkdir()
    _write_preanalysis_fixture(input_dir / "pre_sample.root")
    output_dir = tmp_path / "selected"

    select_events.run(input_dir, output_dir, threads=2)

    import ROOT

    selected = ROOT.TFile.Open(str(output_dir / "sample.root"), "READ")
    try:
        tree = selected.Get("h85")
        assert tree and tree.GetEntries() == 1
        branches = {branch.GetName() for branch in tree.GetListOfBranches()}
        assert {"RunNumber", "Polarization", "Xstrip"} <= branches
        assert "RVec" not in tree.GetBranch("gammas").GetClassName()
        tree.GetEntry(0)
        assert tree.RunNumber == 1321
        assert tree.Polarization == 1
        assert tree.Xstrip == pytest.approx(3.75)
    finally:
        selected.Close()


@pytest.mark.parametrize("layout", ["same", "ancestor", "directory_alias", "file_alias"])
def test_selection_cannot_replace_its_h80_inputs(tmp_path, monkeypatch, layout):
    source = tmp_path / "data" / "pre"
    source.mkdir(parents=True)
    original = source / "pre_run.root"
    original.write_text("original h80")
    output = source.parent if layout == "ancestor" else source
    inputs = source
    if layout == "directory_alias":
        inputs = tmp_path / "linked"
        inputs.symlink_to(source, target_is_directory=True)
    elif layout == "file_alias":
        inputs = tmp_path / "linked"
        inputs.mkdir()
        (inputs / original.name).symlink_to(original)

    def unexpected_selection(*args):
        pytest.fail("overlap must be rejected before selection")

    monkeypatch.setattr(select_events, "_select_file", unexpected_selection)
    with pytest.raises(ValueError, match="output directory.*input"):
        select_events.run(inputs, output)
    assert original.read_text() == "original h80"


def test_successful_selection_replaces_stale_output_dataset(tmp_path, monkeypatch):
    input_dir = tmp_path / "pre_analisi"
    input_dir.mkdir()
    (input_dir / "pre_analisi_1998_uv.root").touch()
    (input_dir / "pre_analisi_2002_vis1.root").touch()

    output_dir = tmp_path / "selected"
    output_dir.mkdir()
    (output_dir / "analisi_obsoleta.root").write_text("stale")

    def select_file(input_path: Path, output_path: Path) -> None:
        output_path.write_text(input_path.name)

    monkeypatch.setattr(select_events, "_select_file", select_file)

    select_events.run(input_dir, output_dir)

    assert sorted(path.name for path in output_dir.iterdir()) == [
        "analisi_1998_uv.root",
        "analisi_2002_vis1.root",
    ]


def test_failed_selection_preserves_previous_output_dataset(tmp_path, monkeypatch):
    input_dir = tmp_path / "pre_analisi"
    input_dir.mkdir()
    (input_dir / "pre_analisi_1998_uv.root").touch()
    (input_dir / "pre_analisi_2002_vis1.root").touch()

    output_dir = tmp_path / "selected"
    output_dir.mkdir()
    sentinel = output_dir / "analisi_verificata.root"
    sentinel.write_text("previous complete dataset")

    def fail_on_second_file(input_path: Path, output_path: Path) -> None:
        if input_path.name == "pre_analisi_2002_vis1.root":
            raise RuntimeError("broken ROOT input")
        output_path.write_text(input_path.name)

    monkeypatch.setattr(select_events, "_select_file", fail_on_second_file)

    with pytest.raises(RuntimeError, match="broken ROOT input"):
        select_events.run(input_dir, output_dir)

    assert sorted(path.name for path in output_dir.iterdir()) == [sentinel.name]
    assert sentinel.read_text() == "previous complete dataset"


def test_run_processes_only_requested_preanalysis_pattern(tmp_path, monkeypatch):
    input_dir = tmp_path / "pre"
    input_dir.mkdir()
    (input_dir / "pre_analisi_1998_uv.root").touch()
    (input_dir / "pre_analisi_1999_vis.root").touch()
    seen = []

    def select_file(source: Path, target: Path) -> None:
        seen.append((source.name, target.name))
        target.touch()

    monkeypatch.setattr(select_events, "_select_file", select_file)

    select_events.run(
        input_dir,
        tmp_path / "selected",
        threads=1,
        pattern="pre_analisi_1999_vis.root",
    )

    assert seen == [("pre_analisi_1999_vis.root", "analisi_1999_vis.root")]


def test_run_rejects_pattern_with_directory_component(tmp_path):
    with pytest.raises(ValueError, match="basename glob"):
        select_events.run(
            tmp_path,
            tmp_path / "out",
            pattern="other/pre_*.root",
        )
