"""Compare live traffic with the training data."""

import numpy as np

from fraud_ml.drift import psi
from fraud_ml.features import FEATURE_NAMES, build_features

from ..domain.ports import PredictionRepository, Scorer

MIN_SAMPLE = 200  # PSI on fewer rows is mostly noise
# Training spans whole days, a live window a few hours: the clock would always read as shifted.
NOT_MONITORED = {"HourOfDay"}


class MonitoringService:
    def __init__(self, scorer: Scorer, predictions: PredictionRepository):
        self._scorer, self._predictions = scorer, predictions

    def drift(self, window: int = 5000) -> dict:
        rows = self._predictions.recent_transactions(window)
        if len(rows) < MIN_SAMPLE:
            return {"sample": len(rows), "required": MIN_SAMPLE, "features": []}
        features = build_features(np.array(rows, dtype=float))
        reference = self._scorer.card["drift_reference"]
        scores = [
            {"feature": name, "psi": psi(reference[name], features[:, i])}
            for i, name in enumerate(FEATURE_NAMES)
            if name not in NOT_MONITORED
        ]
        for entry in scores:
            entry["status"] = (
                "stable" if entry["psi"] < 0.1 else "watch" if entry["psi"] < 0.25 else "shifted"
            )
        return {
            "sample": len(rows),
            "required": MIN_SAMPLE,
            "features": sorted(scores, key=lambda e: -e["psi"]),
        }
