"""Bundle checks apply to direct callers as well as the pipeline coordinator."""
import json

import pytest

from reconstruction.runtime.stage1_gate import Stage1Gate


@pytest.fixture
def bundle(tmp_path, monkeypatch):
    # A maintained test fixture, independent of optional cached runtime bundles.
    from graal_common.stage1.features import FEATURE_NAMES_S1
    metadata = dict(signal_channel="eta_pi0", hypothesis="eta_pi0", signal_prior=.5,
                    beam_reweighted=False, phase_space_sampling="test", tagger_resolution_fwhm_gev=.016,
                    tagger_resolution_sigma_gev=.0068, detector_covariance_status="unknown",
                    feature_names=FEATURE_NAMES_S1)
    (tmp_path / "stage1_provenance.json").write_text(json.dumps(metadata))
    (tmp_path / "stage1_threshold.txt").write_text("0.5")
    (tmp_path / "bdt_stage1.json").write_text("mock")
    class Model:
        count = 26
        def load_model(self, path): pass
        def set_params(self, **kwargs): pass
        def get_booster(self): return self
        def set_param(self, value): pass
        def num_features(self): return self.count
    monkeypatch.setattr("xgboost.XGBClassifier", lambda **kwargs: Model())
    return tmp_path, metadata, Model


@pytest.mark.parametrize("threshold", ["nan", "inf", "-0.01", "1.01"])
def test_direct_loader_rejects_invalid_threshold(bundle, threshold):
    path, _, _ = bundle
    (path / "stage1_threshold.txt").write_text(threshold)
    with pytest.raises(ValueError, match="threshold"):
        Stage1Gate.load(path)


@pytest.mark.parametrize("mutation", [lambda x: [], lambda x: x[::-1], lambda x: x[:-1]])
def test_direct_loader_rejects_changed_feature_order(bundle, mutation):
    path, metadata, _ = bundle
    metadata["feature_names"] = mutation(metadata["feature_names"])
    (path / "stage1_provenance.json").write_text(json.dumps(metadata))
    with pytest.raises(ValueError, match="feature"):
        Stage1Gate.load(path)


def test_direct_loader_rejects_wrong_model_width(bundle):
    path, _, model = bundle
    model.count = 25
    with pytest.raises(ValueError, match="feature"):
        Stage1Gate.load(path)


@pytest.mark.parametrize("threshold", ["0", "0.5", "1"])
def test_canonical_legacy_bundle_and_inclusive_threshold_bounds_remain_valid(bundle, threshold):
    path, _, _ = bundle
    (path / "stage1_threshold.txt").write_text(threshold)
    assert Stage1Gate.load(path).threshold == float(threshold)
