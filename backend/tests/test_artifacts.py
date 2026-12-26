"""The committed model: a fresh clone must be able to score without training."""

import json
from pathlib import Path

import numpy as np

from app.infrastructure.scorer import EnsembleScorer
from fraud_ml.features import RAW_COLUMNS

ARTIFACTS = Path(__file__).parents[2] / "artifacts"


def test_committed_model_separates_the_held_out_samples():
    scorer = EnsembleScorer(str(ARTIFACTS))  # also verifies the checksums
    samples = json.loads((ARTIFACTS / "samples.json").read_text(encoding="utf-8"))
    raw = np.array([[s["transaction"][column] for column in RAW_COLUMNS] for s in samples])

    flagged = np.array([scored.probability for scored in scorer.score(raw)]) >= scorer.card["threshold"]
    fraud = np.array([s["label"] for s in samples], dtype=bool)

    assert flagged[fraud].mean() >= 0.6
    assert flagged[~fraud].mean() <= 0.1
