import numpy as np
import pandas as pd
import pytest
from synthetic_data import synthetic

from fraud_ml import data
from fraud_ml.drift import psi, reference_bins
from fraud_ml.features import FEATURE_NAMES, build_features


def test_features():
    raw = np.zeros((1, 30))
    raw[0, 0], raw[0, -1] = 86_400 + 7_200, np.e - 1
    features = build_features(raw)
    assert features.shape == (1, len(FEATURE_NAMES))
    assert features[0, -1] == pytest.approx(2.0) and features[0, -2] == pytest.approx(1.0)


@pytest.mark.parametrize(
    "break_it",
    [
        lambda f: f.drop(columns="V3"),
        lambda f: f.assign(V3=np.nan),
        lambda f: f.assign(Amount=-1.0),
        lambda f: f.assign(Class=2),
    ],
    ids=["missing-column", "nan", "negative-amount", "bad-label"],
)
def test_validation_rejects_bad_data(break_it):
    with pytest.raises(data.DataValidationError):
        data.validate(break_it(synthetic(50)))


def test_load_removes_duplicates_and_orders_by_time(tmp_path):
    frame = synthetic(100)
    pd.concat([frame, frame.head(10)]).sample(frac=1, random_state=1).to_csv(tmp_path / "d.csv", index=False)
    loaded = data.load(tmp_path / "d.csv")
    assert len(loaded) == 100 and loaded.Time.is_monotonic_increasing


def test_temporal_split_never_looks_ahead():
    train, test = data.temporal_split(synthetic(1000), 0.2)
    assert (len(train), len(test)) == (800, 200)
    assert train.raw[:, 0].max() <= test.raw[:, 0].min()


def test_psi_detects_shift():
    rng = np.random.default_rng(0)
    reference = reference_bins(rng.normal(size=5000))
    assert psi(reference, rng.normal(size=5000)) < 0.02
    assert psi(reference, rng.normal(1.0, size=5000)) > 0.25
