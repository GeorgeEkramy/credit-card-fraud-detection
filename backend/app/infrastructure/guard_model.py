"""The real-time guard's model, loaded from its checksummed files. No pickle."""

import gzip
import json
from pathlib import Path

import numpy as np

from fraud_ml import guard_features
from fraud_ml.serving import ModelIntegrityError, sha256_of

from ..domain.entities import Scored


class LightGBMRiskModel:
    def __init__(self, directory: Path):
        import lightgbm as lgb

        card = json.loads((directory / "card.json").read_text(encoding="utf-8"))
        path = directory / "model.txt"
        if sha256_of(path) != card["sha256"]:
            raise ModelIntegrityError("checksum mismatch for the guard model")
        if card["features"] != guard_features.FEATURES:
            raise ModelIntegrityError("the guard model was trained on different features")
        self._booster = lgb.Booster(model_file=str(path))
        self._a, self._b = card["a"], card["b"]  # Platt calibration
        self.version, self.card = card["version"], card
        with gzip.open(directory / "sample.json.gz", "rt", encoding="utf-8") as stream:
            self.sample = {name: np.array(values) for name, values in json.load(stream).items()}

    def assess(self, row):
        parts = self._booster.predict(np.array([row], dtype=float), pred_contrib=True, num_threads=1)[0]
        logit = self._a * parts.sum() + self._b
        order = np.argsort(-np.abs(parts[:-1]))[:5]
        return Scored(
            float(1 / (1 + np.exp(-logit))),
            [(guard_features.FEATURES[i], float(self._a * parts[i])) for i in order],
        )
