import json

import numpy as np
import pytest
from sklearn.metrics import precision_recall_curve
from synthetic_data import synthetic

from fraud_ml import evaluate, pipeline
from fraud_ml.features import FEATURE_NAMES, RAW_COLUMNS
from fraud_ml.serving import ModelIntegrityError, load_model


def test_best_threshold_weighs_money():
    labels = np.array([1, 0, 1, 0])
    probability = np.array([0.9, 0.8, 0.7, 0.1])
    amounts = np.array([500.0, 10.0, 400.0, 10.0])
    threshold = evaluate.best_threshold(labels, probability, amounts, review_cost=5)
    assert threshold == pytest.approx(0.7)
    assert evaluate.cost(labels, probability, amounts, threshold, 5) == pytest.approx(15)
    point = evaluate.at_threshold(labels, probability, amounts, threshold, 5)
    assert (point["tp"], point["fp"], point["fn"]) == (2, 1, 0)


def test_pr_curve_keeps_every_step_of_a_rare_class():
    rng = np.random.default_rng(0)
    labels = np.r_[np.ones(40, int), np.zeros(20_000, int)]
    probability = np.r_[rng.uniform(0.5, 1, 40), rng.uniform(0, 0.8, 20_000)]
    curve = evaluate.pr_curve(labels, probability)
    assert [r for r, _ in curve] == sorted({i / 40 for i in range(41)})
    precision, recall, _ = precision_recall_curve(labels, probability)
    for r, p in curve:
        assert p == pytest.approx(precision[recall == r].max())


@pytest.fixture(scope="module")
def trained(tmp_path_factory):
    folder = tmp_path_factory.mktemp("model")
    synthetic().to_csv(folder / "data.csv", index=False)
    config = pipeline.Config(
        data_path=str(folder / "data.csv"),
        artifacts_dir=str(folder / "artifacts"),
        trials={"logistic": 2, "lightgbm": 2},
        cv_folds=3,
    )
    return config, pipeline.run(config)


def test_pipeline_learns_and_round_trips(trained):
    config, card = trained
    assert card["metrics"]["test"]["pr_auc"] > 0.8
    model, loaded = load_model(config.artifacts_dir)
    features = pipeline.prepare(config)[1].features[:20]
    probability = model.predict_proba(features)
    assert ((probability >= 0) & (probability <= 1)).all()
    assert model.contributions(features).shape == (20, len(FEATURE_NAMES))
    assert set(loaded["inputs"]) == set(RAW_COLUMNS)


def test_tampered_artifacts_are_refused(trained, tmp_path):
    config, card = trained
    for name in ("model_card.json", *(m["file"] for m in card["members"])):
        (tmp_path / name).write_bytes((pipeline.Path(config.artifacts_dir) / name).read_bytes())
    target = tmp_path / card["members"][0]["file"]
    target.write_bytes(target.read_bytes() + b" ")
    with pytest.raises(ModelIntegrityError, match="checksum"):
        load_model(tmp_path)


def test_model_file_cannot_escape_the_artifacts_folder(tmp_path):
    card = {"members": [{"file": "../secret", "kind": "logistic", "sha256": "", "a": 1, "b": 0}]}
    (tmp_path / "model_card.json").write_text(json.dumps(card))
    with pytest.raises(ModelIntegrityError, match="escapes"):
        load_model(tmp_path)
