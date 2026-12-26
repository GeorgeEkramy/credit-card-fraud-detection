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
        contributions = self._model.contributions(features)
        order = np.argsort(-np.abs(contributions), axis=1)[:, : self._top]
        return [
            Scored(float(p), [(FEATURE_NAMES[i], float(row[i])) for i in top])
            for p, row, top in zip(probabilities, contributions, order, strict=True)
        ]
