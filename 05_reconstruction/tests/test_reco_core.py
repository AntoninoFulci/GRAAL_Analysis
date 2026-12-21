"""ROOT-adapter contracts exercised with small in-memory test doubles."""

from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from graal_common.physics.pairing import Pairing
from reconstruction.runtime import reco_core
from reconstruction.core import reco_physics as rp
from reconstruction.core.event_logic import ReconstructedEvent


class _LorentzVector:
    def __init__(self, px=0.0, py=0.0, pz=0.0, energy=0.0):
        self.SetPxPyPzE(px, py, pz, energy)

    def SetPxPyPzE(self, px, py, pz, energy):
        self.values = tuple(float(value) for value in (px, py, pz, energy))

    def Px(self):
        return self.values[0]

    def Py(self):
        return self.values[1]

    def Pz(self):
        return self.values[2]

    def E(self):
        return self.values[3]


class _VectorList(list):
    def size(self):
        return len(self)


class _Chain:
    def __init__(self, events):
        self.events = events
        self.input_file_entries = []

    def GetEntries(self):
        return len(self.events)

    def GetEntry(self, index):
        event = self.events[index]
        self.gammas = _VectorList(_LorentzVector(*v) for v in event["photons"])
        self.protons = _VectorList([_LorentzVector(*event["proton"])])
        self.neutrons = _VectorList([_LorentzVector(*event["neutron"])])
        self.beam = _LorentzVector(*event["beam"])
        self.RunNumber = event["run_number"]
        self.Polarization = event["polarization"]
        self.Xstrip = event["strip"]
        return 1


class _Tree:
    def __init__(self, name, _title):
        self.name = name
        self.branches = {}
        self.entries = []

    def Branch(self, name, first, second):
        self.branches[name] = second if isinstance(first, str) else first

    def Fill(self):
        entry = {}
        for name, value in self.branches.items():
            if isinstance(value, _LorentzVector):
                entry[name] = value.values
            else:
                entry[name] = value[0]
        self.entries.append(entry)
        return 1

    def Write(self, *_args):
        return 1

    def GetEntries(self):
        return len(self.entries)


class _File:
    kWriteError = 1

    def __init__(self, path, mode):
        assert mode == "RECREATE"
        Path(path).write_bytes(b"test ROOT file")

    def TestBit(self, bit):
        return False

    def cd(self):
        return None

    def Close(self):
        return None


class _Gate:
    def __init__(self, accepted, score=0.73):
        self.threshold = 0.5
        self.score = score if accepted else 0.27

    def scores_many(self, photons, protons, beams):
        assert photons.shape == (1, 4, 4)
        assert protons.shape == (1, 4)
        assert beams.shape == (1, 4)
        return np.array([self.score])


class _RecordingGate:
    threshold = 0.5

    def __init__(self):
        self.scored_beam_energies = []

    def scores_many(self, photons, protons, beams):
        self.scored_beam_energies.extend(beams[:, 3].tolist())
        return np.full(len(beams), 0.9)


def _input_event():
    return {
        "photons": np.array(
            [
                [0.10, 0.00, 0.20, 0.30],
                [-0.10, 0.00, 0.20, 0.30],
                [0.00, 0.05, 0.10, 0.15],
                [0.00, -0.05, 0.10, 0.15],
                [0.20, 0.10, 0.30, 0.40],
            ]
        ),
        "proton": np.array([0.0, 0.0, 0.0, rp.M_PROTON]),
        "neutron": np.zeros(4),
        "beam": np.array([0.0, 0.0, 1.5, 1.5]),
        "run_number": 4242,
        "polarization": 2,
        "strip": 73.0,
    }


@pytest.fixture
def root_adapter(monkeypatch, tmp_path):
    trees = []

    def make_tree(name, title):
        tree = _Tree(name, title)
        trees.append(tree)
        return tree

    root = SimpleNamespace(
        TNamed=lambda *args: SimpleNamespace(Write=lambda: 1),
        TFile=_File,
        TTree=make_tree,
        TLorentzVector=_LorentzVector,
        TObject=SimpleNamespace(kOverwrite=1),
    )
    monkeypatch.setattr(reco_core, "ROOT", root)
    monkeypatch.setattr(
        reco_core,
        "_build_chain",
        lambda _input_dir, _input_tree: _Chain([_input_event()]),
    )
    config = reco_core.RecoConfig(
        input_dir=tmp_path / "input",
        output_file=tmp_path / "result.root",
        input_tree="h80",
        output_tree="reco",
        missing_mass_window=None,
    )
    return config, trees


def test_root_adapter_routes_accepted_event_through_pure_core(
    root_adapter,
    monkeypatch,
):
    config, trees = root_adapter
    photons = _input_event()["photons"][[2, 3, 0, 1]]
    observed = {}
    reconstructed = ReconstructedEvent(
        pairing=Pairing(heavy=(2, 3), light=(0, 1)),
        photons=photons,
        proton=np.array([0.1, 0.2, 0.3, 1.1]),
        neutron=np.array([0.4, 0.5, 0.6, 1.2]),
        beam=np.array([0.0, 0.0, 1.4, 1.4]),
        heavy=np.array([0.0, 0.0, 0.2, 0.3]),
        light=np.array([0.0, 0.0, 0.4, 0.6]),
        missing=np.array([0.0, 0.0, 0.8, 1.438272]),
        heavy_mass=0.22,
        light_mass=0.44,
        chi2=2.5,
        run_number=4242,
        polarization=2,
        strip=73.0,
    )

    def decide(event, channel, cfg, *, pairing_fn):
        observed.update(
            event=event,
            channel=channel,
            config=cfg,
            pairing_fn=pairing_fn,
        )
        return reconstructed

    monkeypatch.setattr(reco_core, "reconstruct_event", decide)

    assert reco_core.run_reconstruction(config, rp.ETA_PI0) == 1

    assert observed["channel"] is rp.ETA_PI0
    assert observed["config"] is config
    assert observed["pairing_fn"] is reco_core.pr.best_pairing
    assert observed["event"].run_number == 4242
    assert observed["event"].polarization == 2
    assert observed["event"].strip == 73.0
    entry = trees[0].entries[0]
    assert entry["chi2"] == pytest.approx(2.5)
    assert entry["eta_mass"] == pytest.approx(0.22)
    assert entry["pi0_mass"] == pytest.approx(0.44)
    assert entry["RunNumber"] == 4242
    assert entry["Polarization"] == 2
    assert entry["Xstrip"] == pytest.approx(73.0)
    assert entry["n_photons_input"] == 5
    assert "bdt_score" not in entry
    assert entry["eta_gamma1"] == tuple(photons[0])
    assert entry["eta_gamma2"] == tuple(photons[1])
    assert entry["pi0_gamma1"] == tuple(photons[2])
    assert entry["pi0_gamma2"] == tuple(photons[3])
    assert entry["eta"] == tuple(reconstructed.heavy)
    assert entry["pi0"] == tuple(reconstructed.light)
    assert entry["missing"] == tuple(reconstructed.missing)


def test_accept_all_gate_matches_ungated_output(root_adapter, monkeypatch):
    config, trees = root_adapter
    config.pairing_method = 'chi2'
    monkeypatch.setattr(
        reco_core.pr,
        "best_pairing",
        lambda _photons, _hypothesis: (
            Pairing(heavy=(0, 1), light=(2, 3)),
            0.0,
        ),
    )

    assert reco_core.run_reconstruction(config, rp.ETA_PI0) == 1
    ungated_entry = trees[-1].entries[0]

    config.output_file = Path(config.output_file).with_name("gated.root")
    assert reco_core.run_reconstruction(config, rp.ETA_PI0, gate=_Gate(True)) == 1
    gated_entry = trees[-1].entries[0]

    assert gated_entry["bdt_score"] == pytest.approx(0.73)
    assert gated_entry["n_photons_input"] == 5
    assert {
        key: value for key, value in gated_entry.items() if key != "bdt_score"
    } == ungated_entry


def test_reject_all_gate_writes_nothing_without_pairing(
    root_adapter,
    monkeypatch,
):
    config, trees = root_adapter
    config.pairing_method = 'chi2'

    def forbidden(*_args, **_kwargs):
        raise AssertionError("pairing ran after gate rejection")

    monkeypatch.setattr(reco_core.pr, "best_pairing", forbidden)

    assert reco_core.run_reconstruction(config, rp.ETA_PI0, gate=_Gate(False)) == 0
    assert trees[-1].entries == []


@pytest.mark.parametrize("scores", [[], [.8, .7], [[.8]], [np.nan], [np.inf], [-.1], [1.01]])
def test_invalid_gate_scores_cannot_drop_or_misclassify_events(root_adapter, scores):
    config, trees = root_adapter
    config.pairing_method = "chi2"
    gate = SimpleNamespace(threshold=.5, scores_many=lambda *_: np.array(scores))
    with pytest.raises(ValueError, match="Stage-1.*scores"):
        reco_core.run_reconstruction(config, rp.ETA_PI0, gate)
    assert trees[-1].entries == []
    assert not config.output_file.exists()


@pytest.mark.parametrize("read_result", [0, -1])
def test_unreadable_entry_does_not_reuse_previous_event(root_adapter, monkeypatch, read_result):
    config, _ = root_adapter
    chain = _Chain([_input_event(), _input_event()])
    read = chain.GetEntry
    monkeypatch.setattr(chain, "GetEntry", lambda i: read(i) if i == 0 else read_result)
    monkeypatch.setattr(reco_core, "_build_chain", lambda *_: chain)
    with pytest.raises(OSError, match="entry 1"):
        reco_core.run_reconstruction(config, rp.ETA_PI0)
    assert not config.output_file.exists()


@pytest.mark.parametrize("failure", ["fill", "tree", "provenance", "close"])
def test_root_write_failure_keeps_previous_reconstruction(root_adapter, monkeypatch, failure):
    config, _ = root_adapter
    config.output_file.write_bytes(b"previous")
    config.chi2_cut = float("inf")
    if failure == "fill":
        monkeypatch.setattr(_Tree, "Fill", lambda self: -1)
    elif failure == "tree":
        monkeypatch.setattr(_Tree, "Write", lambda *_: 0)
    elif failure == "provenance":
        monkeypatch.setattr(reco_core.ROOT, "TNamed", lambda *_: SimpleNamespace(Write=lambda: 0))
    else:
        monkeypatch.setattr(_File, "TestBit", lambda self, bit: bit == self.kWriteError)

    with pytest.raises(OSError, match="failed to .*reconstruction"):
        reco_core.run_reconstruction(config, rp.ETA_PI0)
    assert config.output_file.read_bytes() == b"previous"


def test_energy_profile_filters_before_gate_and_keeps_exact_boundaries(
    root_adapter, monkeypatch
):
    config, trees = root_adapter
    config.pairing_method = 'chi2'
    config.energy_range_gev = (0.9313, 1.10)
    events = []
    for energy in (0.9312, 0.9313, 1.10, 1.1001):
        event = dict(_input_event())
        event["beam"] = np.array([0.0, 0.0, energy, energy])
        events.append(event)
    monkeypatch.setattr(
        reco_core,
        "_build_chain",
        lambda _input_dir, _input_tree: _Chain(events),
    )

    def keep(event, *_args, **_kwargs):
        photons = event.photons[:4]
        return ReconstructedEvent(
            pairing=Pairing(heavy=(0, 1), light=(2, 3)),
            photons=photons,
            proton=event.proton,
            neutron=event.neutron,
            beam=event.beam,
            heavy=photons[0] + photons[1],
            light=photons[2] + photons[3],
            missing=np.zeros(4),
            heavy_mass=0.5,
            light_mass=0.1,
            chi2=1.0,
            run_number=event.run_number,
            polarization=event.polarization,
            strip=event.strip,
        )

    monkeypatch.setattr(reco_core, "reconstruct_event", keep)
    gate = _RecordingGate()

    assert reco_core.run_reconstruction(config, rp.ETA_PI0, gate=gate) == 2
    assert gate.scored_beam_energies == pytest.approx([0.9313, 1.10])
    assert [entry["beam"][3] for entry in trees[-1].entries] == pytest.approx(
        [0.9313, 1.10]
    )


def test_stage2_scores_only_survivors_in_order_across_chunks(root_adapter, monkeypatch):
    config, trees = root_adapter
    config.chi2_cut = float('inf')
    events = []
    for index in range(5):
        event = _input_event()
        event['photons'] = event['photons'][:4] * (1 + .01 * index)
        event['strip'] = index
        events.append(event)
    monkeypatch.setattr(reco_core, '_build_chain', lambda *_: _Chain(events))
    monkeypatch.setattr(reco_core, '_GATE_CHUNK', 2)
    class Gate:
        threshold = .5
        calls = 0
        def scores_many(self, photons, protons, beams):
            self.calls += 1
            return np.array([.2, .8]) if self.calls < 3 else np.array([.2])
    class Pairer:
        provenance = {}
        pairing_identity = {'algorithm': 'stage2_candidate_bdt'}
        seen = []
        def choose_many(self, photons, protons, energy):
            self.seen.append(photons.copy())
            return [(Pairing((0, 1), (2, 3)), 7.) for _ in photons]
    pairer = Pairer()
    assert reco_core._run_serial(config, rp.ETA_PI0, Gate(), snapshot={}, stage2=pairer) == 2
    assert len(pairer.seen) == 2
    np.testing.assert_array_equal(pairer.seen[0][0], events[1]['photons'])
    np.testing.assert_array_equal(pairer.seen[1][0], events[3]['photons'])
    assert [r['Xstrip'] for r in trees[-1].entries] == [1., 3.]
    assert [r['bdt_score'] for r in trees[-1].entries] == pytest.approx([.8, .8])
    assert [r['chi2'] for r in trees[-1].entries] == [7., 7.]


@pytest.mark.parametrize('accepted', [False, True])
def test_stage2_exactly_four_requirement_applies_only_after_gate(root_adapter, accepted):
    config, trees = root_adapter  # Existing fixture has five photons.
    pairer = SimpleNamespace(provenance={}, pairing_identity={},
                            choose_many=lambda *_: pytest.fail('unsupported input reached Stage2'))
    if accepted:
        with pytest.raises(ValueError, match='exactly four'):
            reco_core._run_serial(config, rp.ETA_PI0, _Gate(True), snapshot={}, stage2=pairer)
    else:
        assert reco_core._run_serial(config, rp.ETA_PI0, _Gate(False), snapshot={}, stage2=pairer) == 0
        assert trees[-1].entries == []


@pytest.mark.parametrize('workers,profile,partner,channel,reason', [
    (2, 'uv', rp.M_PROTON, rp.ETA_PI0, 'serial'),
    (1, None, rp.M_PROTON, rp.ETA_PI0, 'profile'),
    (1, 'uv', 1., rp.ETA_PI0, 'proton'),
    (1, 'uv', rp.M_PROTON, rp.TWO_PI0, 'eta_pi0'),
])
def test_stage2_unsupported_run_fails_before_output(root_adapter, workers, profile, partner, channel, reason):
    config, trees = root_adapter
    config.stage2_model_dir = Path('missing')
    config.workers, config.beam_profile, config.partner_mass = workers, profile, partner
    config.energy_range_gev = (1.1, 1.5)
    with pytest.raises(ValueError, match=reason):
        reco_core.run_reconstruction(config, channel)
    assert trees == []


def test_existing_positional_config_keeps_profile_and_workers():
    config = reco_core.RecoConfig(Path('input'), Path('output'), 'h85', 'reco', 10.,
                                 rp.M_PROTON, .06, (1.1, 1.5), Path('stage1'), 'uv', 2)
    assert config.beam_profile == 'uv'
    assert config.workers == 2
    assert config.stage2_model_dir is None
    assert config.pairing_method == 'auto'


def test_auto_pairing_reaches_loaded_adapter_before_output(root_adapter, monkeypatch):
    from reconstruction.runtime import stage2_pairing
    config, trees = root_adapter
    config.model_dir = Path('stage1')
    config.beam_profile, config.energy_range_gev = 'uv', (1.1, 1.5)
    pairer = object()
    calls = []
    def resolve(method, directory, **kwargs):
        calls.append((method, directory, kwargs))
        return Path('released-model')
    def load(directory, **kwargs):
        assert directory == Path('released-model')
        assert kwargs['gate'] is gate
        return pairer
    def run(cfg, channel, bound_gate, *, stage2):
        assert stage2 is pairer and bound_gate is gate
        return 17
    gate = _Gate(True)
    monkeypatch.setattr(stage2_pairing, 'resolve_stage2_model_dir', resolve)
    monkeypatch.setattr(stage2_pairing, 'load_stage2_pairing', load)
    monkeypatch.setattr(reco_core, '_run_serial', run)
    assert reco_core.run_reconstruction(config, rp.ETA_PI0, gate) == 17
    assert calls[0][:2] == ('auto', None)
    assert trees == []


def test_automatic_stage2_still_rejects_parallel_execution(root_adapter, monkeypatch):
    from reconstruction.runtime import stage2_pairing
    config, trees = root_adapter
    config.workers = 2
    monkeypatch.setattr(stage2_pairing, 'resolve_stage2_model_dir', lambda *args, **kwargs: Path('released'))
    with pytest.raises(ValueError, match='serial'):
        reco_core.run_reconstruction(config, rp.ETA_PI0, _Gate(True))
    assert trees == []
