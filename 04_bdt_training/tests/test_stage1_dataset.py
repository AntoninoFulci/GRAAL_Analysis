"""Stage-1 feature-dataset storage and validation contracts."""

from dataclasses import replace
import json
from pathlib import Path

import numpy as np
import pytest

import bdt_training.grid_search_stage1 as grid_search
import bdt_training.dataset.stage1_dataset as stage1_dataset
import bdt_training.train_bdt_stage1 as trainer
from graal_common.stage1.features import FEATURE_NAMES_S1


DATASET_KEYS = {
    "X",
    "y",
    "w",
    "feature_names",
    "signal_channel",
    "hypothesis",
    "signal_prior",
    "beam_reweighted",
}
PROFILE_KEYS = {"beam_profile", "energy_min_gev", "energy_max_gev"}


def _arrays(n: int = 20) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    y = np.tile(np.array([0, 1], dtype=np.int8), n // 2)
    X = np.zeros((n, 26), dtype=np.float32)
    X[:, 0] = y
    w = np.linspace(0.5, 1.5, n, dtype=np.float32)
    return X, y, w


def _dataset():
    X, y, w = _arrays()
    metadata = stage1_dataset.Stage1DatasetMetadata(
        feature_names=tuple(FEATURE_NAMES_S1),
        signal_channel="eta_pi0",
        hypothesis="eta_pi0",
        signal_prior=0.5,
        beam_reweighted=True,
    )
    return stage1_dataset.Stage1Dataset(X=X, y=y, w=w, metadata=metadata)


def _write_old_format(path: Path, **overrides) -> None:
    X, y, w = _arrays()
    values = {
        "X": X,
        "y": y,
        "w": w,
        "feature_names": np.array(FEATURE_NAMES_S1),
        "signal_channel": np.array("eta_pi0"),
        "hypothesis": np.array("eta_pi0"),
    }
    values.update(overrides)
    np.savez(path, **values)


def test_save_load_round_trip_preserves_arrays_metadata_and_exact_keys(tmp_path):
    expected = _dataset()
    path = tmp_path / "features_stage1.npz"

    stage1_dataset.save_stage1_dataset(path, expected)
    actual = stage1_dataset.load_stage1_dataset(path)

    np.testing.assert_array_equal(actual.X, expected.X)
    np.testing.assert_array_equal(actual.y, expected.y)
    np.testing.assert_array_equal(actual.w, expected.w)
    assert actual.metadata == expected.metadata
    with np.load(path) as stored:
        assert set(stored.files) == DATASET_KEYS


def test_loader_accepts_old_format_without_optional_metadata(tmp_path):
    path = tmp_path / "old_features_stage1.npz"
    _write_old_format(path)

    dataset = stage1_dataset.load_stage1_dataset(path)

    assert dataset.metadata.signal_prior is None
    assert dataset.metadata.beam_reweighted is None
    assert dataset.metadata.beam_profile is None
    assert dataset.metadata.energy_min_gev is None
    assert dataset.metadata.energy_max_gev is None


def test_vis_profile_metadata_survives_dataset_round_trip(tmp_path):
    expected = _dataset()
    metadata = replace(
        expected.metadata,
        beam_profile="vis",
        energy_min_gev=0.9313,
        energy_max_gev=1.10,
    )
    expected = replace(expected, metadata=metadata)
    path = tmp_path / "vis_features_stage1.npz"

    stage1_dataset.save_stage1_dataset(path, expected)

    assert stage1_dataset.load_stage1_dataset(path).metadata == metadata
    with np.load(path) as stored:
        assert set(stored.files) == DATASET_KEYS | PROFILE_KEYS


def test_saver_rejects_partial_profile_metadata(tmp_path):
    dataset = _dataset()
    metadata = replace(
        dataset.metadata,
        beam_profile="vis",
        energy_min_gev=0.9313,
    )

    with pytest.raises(ValueError, match="profile energy metadata must be complete"):
        stage1_dataset.save_stage1_dataset(
            tmp_path / "partial.npz",
            replace(dataset, metadata=metadata),
        )


@pytest.mark.parametrize(
    "labels",
    [np.ones(20, dtype=np.int8), np.tile([0, 2], 10)],
)
def test_saver_rejects_missing_or_nonbinary_training_class(tmp_path, labels):
    dataset = replace(_dataset(), y=labels)

    with pytest.raises(ValueError, match="both signal and background|exactly 0 and 1"):
        stage1_dataset.save_stage1_dataset(tmp_path / "one_class.npz", dataset)


@pytest.mark.parametrize("missing", ["signal_channel", "hypothesis"])
def test_missing_identity_metadata_keeps_explicit_failure(tmp_path, missing):
    path = tmp_path / "missing_metadata.npz"
    X, y, w = _arrays()
    values = {
        "X": X,
        "y": y,
        "w": w,
        "feature_names": np.array(FEATURE_NAMES_S1),
        "signal_channel": np.array("eta_pi0"),
        "hypothesis": np.array("eta_pi0"),
    }
    del values[missing]
    np.savez(path, **values)

    with pytest.raises(KeyError, match=missing):
        stage1_dataset.load_stage1_dataset(path)


@pytest.mark.parametrize(
    ("override", "message"),
    [
        ({"X": np.zeros(26)}, "X must be a 2D array"),
        ({"y": np.zeros((20, 1))}, "y must be a 1D array"),
        ({"w": np.zeros((20, 1))}, "w must be a 1D array"),
        ({"y": np.zeros(19)}, "same number of events"),
        ({"X": np.zeros((20, 25))}, "26 feature columns"),
        (
            {"feature_names": np.array([FEATURE_NAMES_S1])},
            "feature_names must be a 1D array",
        ),
        ({"feature_names": np.array(FEATURE_NAMES_S1[:-1])}, "26 feature names"),
        ({"w": np.full(20, np.nan)}, "weights must be finite"),
        (
            {"signal_channel": np.array(["eta_pi0"])},
            "signal_channel must be a scalar",
        ),
        ({"hypothesis": np.array(["eta_pi0"])}, "hypothesis must be a scalar"),
        ({"signal_channel": np.array("not_a_channel")}, "unknown signal channel"),
        ({"hypothesis": np.array("not_a_hypothesis")}, "unknown hypothesis"),
    ],
)
def test_loader_rejects_malformed_dataset(tmp_path, override, message):
    path = tmp_path / "malformed.npz"
    _write_old_format(path, **override)

    with pytest.raises(ValueError, match=message):
        stage1_dataset.load_stage1_dataset(path)


def test_saver_rejects_non_finite_weights(tmp_path):
    dataset = _dataset()
    bad = replace(dataset, w=np.full(len(dataset.w), np.inf))

    with pytest.raises(ValueError, match="weights must be finite"):
        stage1_dataset.save_stage1_dataset(tmp_path / "bad.npz", bad)


@pytest.mark.parametrize("field", ["signal_prior", "beam_reweighted"])
def test_saver_requires_complete_metadata(tmp_path, field):
    dataset = _dataset()
    metadata = replace(dataset.metadata, **{field: None})

    with pytest.raises(ValueError, match=field):
        stage1_dataset.save_stage1_dataset(
            tmp_path / "incomplete.npz",
            replace(dataset, metadata=metadata),
        )


class _FakeClassifier:
    feature_importances_ = np.zeros(26)

    def __init__(self, **_kwargs):
        pass

    def fit(self, *_args, **_kwargs):
        return self

    def predict_proba(self, X):
        scores = np.where(X[:, 0] > 0.5, 0.9, 0.1)
        return np.column_stack([1.0 - scores, scores])

    def save_model(self, path):
        Path(path).write_text("{}\n")


def test_trainer_accepts_old_format_valid_fixture(tmp_path, monkeypatch):
    features = tmp_path / "old_features_stage1.npz"
    _write_old_format(features)
    monkeypatch.setattr(trainer.xgb, "XGBClassifier", _FakeClassifier)
    monkeypatch.setattr(trainer, "_HAVE_MPL", False)

    output = tmp_path / "model"
    trainer.train(str(features), str(output), n_estimators=1, verbose=False)

    provenance = json.loads((output / "stage1_provenance.json").read_text())
    assert provenance["signal_prior"] is None
    assert provenance["beam_reweighted"] is None


def test_trainer_stamps_vis_profile_into_provenance(tmp_path, monkeypatch):
    dataset = _dataset()
    dataset = replace(
        dataset,
        metadata=replace(
            dataset.metadata,
            beam_profile="vis",
            energy_min_gev=0.9313,
            energy_max_gev=1.10,
        ),
    )
    features = tmp_path / "vis_features_stage1.npz"
    stage1_dataset.save_stage1_dataset(features, dataset)
    monkeypatch.setattr(trainer.xgb, "XGBClassifier", _FakeClassifier)
    monkeypatch.setattr(trainer, "_HAVE_MPL", False)

    output = tmp_path / "model"
    trainer.train(str(features), str(output), n_estimators=1, verbose=False)

    provenance = json.loads((output / "stage1_provenance.json").read_text())
    assert provenance["beam_profile"] == "vis"
    assert provenance["energy_min_gev"] == pytest.approx(0.9313)
    assert provenance["energy_max_gev"] == pytest.approx(1.10)


def test_grid_search_accepts_old_format_valid_fixture(tmp_path, monkeypatch):
    features = tmp_path / "old_features_stage1.npz"
    _write_old_format(features)

    def fake_train(*_args, **_kwargs):
        return 0.8, 5

    monkeypatch.setattr(grid_search, "_train_single", fake_train)

    output = tmp_path / "model"
    grid_search.run_search(str(features), str(output), n_iter=1)

    best = json.loads((output / "best_hyperparams.json").read_text())
    assert best["auc"] == 0.8
    assert best["n_estimators"] == 5


def test_grid_search_fails_when_every_candidate_fails_without_replacing_previous_results(
    tmp_path, monkeypatch
):
    features = tmp_path / "features.npz"
    _write_old_format(features)
    output = tmp_path / "model"
    output.mkdir()
    previous = output / "best_hyperparams.json"
    previous.write_text('{"max_depth": 3}\n')

    def failed_train(*_args, **_kwargs):
        raise RuntimeError("fit failed")

    monkeypatch.setattr(grid_search, "_train_single", failed_train)

    with pytest.raises(RuntimeError, match="no.*configuration|all.*failed"):
        grid_search.run_search(str(features), str(output), n_iter=1)

    assert previous.read_text() == '{"max_depth": 3}\n'


@pytest.mark.parametrize("policy", ["legacy", "channel-v1"])
def test_dataset_preserves_explicit_loss_seed_policy(tmp_path, policy):
    dataset = _dataset()
    dataset = replace(dataset, metadata=replace(dataset.metadata, loss_seed=42, loss_seed_policy=policy))
    path = tmp_path / "seeded.npz"
    stage1_dataset.save_stage1_dataset(path, dataset)
    assert stage1_dataset.load_stage1_dataset(path).metadata == dataset.metadata


@pytest.mark.parametrize("seed,policy", [(None, "channel-v1"), (42, None), (-1, "legacy"), (42, "unknown")])
def test_dataset_rejects_incomplete_or_invalid_loss_seed_policy(tmp_path, seed, policy):
    dataset = _dataset()
    dataset = replace(dataset, metadata=replace(dataset.metadata, loss_seed=seed, loss_seed_policy=policy))
    with pytest.raises(ValueError, match="loss.seed|seed.policy"):
        stage1_dataset.save_stage1_dataset(tmp_path / "invalid.npz", dataset)


def test_geant4_metadata_requires_identity_and_round_trips(tmp_path):
    detector = dict(schema=1, backend='geant4', input_manifest_sha256='a' * 64,
                    selection_stage='h85_pre_stage1', response_status='diagnostic_uncertified',
                    channels=['eta_pi0', 'pi0pi0'])
    expected = _dataset()
    rows = stage1_dataset.Stage1Rows(
        origin_id=np.array([f"{'b' * 64}:{i}" for i in range(20)]),
        channel=np.where(expected.y == 1, "eta_pi0", "pi0pi0"), profile=np.full(20, "uv"),
        detector_variant=np.full(20, "synthetic"), split=np.tile([0, 1, 2, 0, 1], 4))
    expected = replace(expected, rows=rows, split_origins=rows.origin_id, split_assignment=rows.split, split_channels=rows.channel, metadata=replace(expected.metadata, detector_training=detector,
        beam_profile="uv", energy_min_gev=1.1, energy_max_gev=1.5))
    path = tmp_path / 'observed.npz'
    stage1_dataset.save_stage1_dataset(path, expected)
    actual = stage1_dataset.load_stage1_dataset(path)
    assert actual.metadata.detector_training == detector
    assert actual.rows.reconstructed_beam_energy_gev is None
    with np.load(path) as stored:
        assert "reconstructed_beam_energy_gev" not in stored
    with pytest.raises(ValueError):
        stage1_dataset.save_stage1_dataset(path, replace(expected, metadata=replace(expected.metadata, detector_training={**detector, 'input_manifest_sha256': 'bad'})))


def test_final_weighted_roundtrip_rechecks_cell_counts_and_beam_precision(tmp_path):
    from graal_common.stage1.training_support import MIN_FINAL_TRAIN_PER_CELL, required_channels

    channels = sorted(required_channels("vis"))
    edges = np.linspace(.9313, 1.1, 18)
    centers = (edges[:-1] + edges[1:]) / 2
    just_below = np.nextafter(edges[1], -np.inf)
    assert np.float32(just_below) == np.float32(edges[1])
    one_channel = np.r_[just_below, np.repeat(centers, MIN_FINAL_TRAIN_PER_CELL),
                        edges[0], edges[-1]]
    energy = np.tile(one_channel, len(channels))
    split = np.tile(np.r_[np.zeros(len(one_channel) - 2, dtype=np.int8), 1, 2], len(channels))
    labels = np.repeat(channels, len(one_channel))
    origins = np.arange(len(energy)).astype(str)
    rows = stage1_dataset.Stage1Rows(
        origin_id=origins, channel=labels, profile=np.full(len(energy), "vis"),
        detector_variant=np.full(len(energy), "geant4_diagnostic"), split=split,
        reconstructed_beam_energy_gev=energy,
    )
    support = dict(
        profile="vis", minimum_train_per_cell=MIN_FINAL_TRAIN_PER_CELL, energy_edges_gev=edges.tolist(),
        counts={name: dict(train=[MIN_FINAL_TRAIN_PER_CELL + 1] + [MIN_FINAL_TRAIN_PER_CELL] * 16,
                           validation=[1] + [0] * 16, test=[0] * 16 + [1]) for name in channels},
    )
    response = dict(run=1321, period="1998_uv", acquisition_run=1964, acquisition_period="1999_vis")
    detector = dict(
        schema=2, backend="geant4", input_manifest_sha256="a" * 64,
        selection_stage="h85_pre_stage1", response_status="diagnostic_uncertified", channels=channels,
        response_sources={name: response for name in channels}, final_weighted_support=support,
    )
    metadata = replace(
        _dataset().metadata, beam_profile="vis", energy_min_gev=edges[0], energy_max_gev=edges[-1],
        detector_training=detector,
    )
    X = np.zeros((len(energy), 26), dtype=np.float32)
    beam_feature = FEATURE_NAMES_S1.index("beam_E")
    X[:, beam_feature] = energy
    dataset = stage1_dataset.Stage1Dataset(
        X, (labels == "eta_pi0").astype(np.int8), np.ones(len(energy)),
        metadata, rows, origins, split, labels,
    )
    path = tmp_path / "final.npz"
    stage1_dataset.save_stage1_dataset(path, dataset)
    actual = stage1_dataset.load_stage1_dataset(path)
    np.testing.assert_array_equal(actual.rows.reconstructed_beam_energy_gev, energy)
    assert actual.rows.reconstructed_beam_energy_gev.dtype == np.float64

    with np.load(path) as stored:
        mutated = dict(stored)
    counts = support["counts"][channels[0]]["train"]
    counts[0], counts[1] = counts[1], counts[0]
    mutated["detector_training"] = np.array(json.dumps(detector))
    np.savez(path, **mutated)
    with pytest.raises(ValueError, match="cell counts disagree"):
        stage1_dataset.load_stage1_dataset(path)
    counts[0], counts[1] = counts[1], counts[0]
    mutated["detector_training"] = np.array(json.dumps(detector))

    mutated["reconstructed_beam_energy_gev"][0] = edges[1]
    np.savez(path, **mutated)
    with pytest.raises(ValueError, match="cell counts disagree"):
        stage1_dataset.load_stage1_dataset(path)
    mutated["reconstructed_beam_energy_gev"][0] = centers[0]
    np.savez(path, **mutated)
    with pytest.raises(ValueError, match="disagrees with beam_E"):
        stage1_dataset.load_stage1_dataset(path)
