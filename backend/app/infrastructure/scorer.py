"""The ``Scorer`` port backed by the trained ensemble."""

import numpy as np

from fraud_ml.features import FEATURE_NAMES, build_features
from fraud_ml.serving import load_model

from ..domain.entities import Scored


class EnsembleScorer:
    def __init__(self, artifacts_dir: str, top_features: int = 8):
        self._model, self.card = load_model(artifacts_dir)  # verifies checksums
        self._top = top_features

    def score(self, raw: np.ndarray) -> list[Scored]:
        features = build_features(raw)
        probabilities = self._model.predict_proba(features)
        return [
            Scored(float(p), reasons)
            for p, reasons in zip(probabilities, self._explain(features, probabilities), strict=True)
        ]

    def _explain(self, features: np.ndarray, probabilities: np.ndarray) -> list[list[tuple[str, float]]]:
        """Explaining costs about 100 times more than scoring, so a batch explains only its alerts."""
        reasons: list[list[tuple[str, float]]] = [[] for _ in probabilities]
        wanted = np.flatnonzero((probabilities >= self.card["threshold"]) | (len(probabilities) == 1))
        if wanted.size:
            for index, row in zip(wanted, self._model.contributions(features[wanted]), strict=True):
                top = np.argsort(-np.abs(row))[: self._top]
                reasons[index] = [(FEATURE_NAMES[i], float(row[i])) for i in top]
        return reasons
