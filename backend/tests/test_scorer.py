import numpy as np
import pytest

from app.infrastructure import scorer as scorer_module
from fraud_ml.features import FEATURE_NAMES, RAW_COLUMNS


class CountingModel:
    """Flags a transaction when its amount is above 100 and counts the rows it explains."""

    explained = 0

    def predict_proba(self, features):
        return np.where(features[:, FEATURE_NAMES.index("LogAmount")] > np.log1p(100), 0.9, 0.1)

    def contributions(self, features):
        self.explained += len(features)
        return np.ones((len(features), len(FEATURE_NAMES)))


@pytest.fixture
def model(monkeypatch):
    fake = CountingModel()
    monkeypatch.setattr(scorer_module, "load_model", lambda _: (fake, {"threshold": 0.5}))
    return fake


def transactions(*amounts):
    raw = np.zeros((len(amounts), len(RAW_COLUMNS)))
    raw[:, -1] = amounts
    return raw


def test_a_batch_explains_only_its_alerts(model):
    results = scorer_module.EnsembleScorer("unused").score(transactions(5, 500, 7, 900))
    assert model.explained == 2
    assert [bool(r.contributions) for r in results] == [False, True, False, True]


def test_a_single_transaction_is_always_explained(model):
    [result] = scorer_module.EnsembleScorer("unused").score(transactions(5))
    assert len(result.contributions) == 8


def test_a_batch_without_alerts_explains_nothing(model):
    scorer_module.EnsembleScorer("unused").score(transactions(1, 2))
    assert model.explained == 0
