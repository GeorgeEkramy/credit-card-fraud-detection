"""Load the trained repayment-risk models and use them: probability, reasons and what would help."""

import json
from pathlib import Path

import numpy as np

from ..serving import ModelIntegrityError, sha256_of

WORTH_SAYING = 0.9  # suggest a change only if it cuts the risk by at least a tenth
SUGGESTIONS = 3


class CreditModel:
    def __init__(self, directory: Path):
        import lightgbm as lgb

        self.card = json.loads((directory / "card.json").read_text(encoding="utf-8"))
        path = directory / "model.txt"
        if sha256_of(path) != self.card["sha256"]:
            raise ModelIntegrityError(f"checksum mismatch for the {directory.name} model")
        self._booster = lgb.Booster(model_file=str(path))
        self.features: list[dict] = self.card["features"]
        self.names = [f["name"] for f in self.features]
        if self._booster.feature_name() != self.names:
            raise ModelIntegrityError(f"the {directory.name} model was trained on different inputs")
        self.version = self.card["version"]

    def _matrix(self, rows: list[dict]) -> np.ndarray:
        """Unknown values stay unknown (NaN): the trees have a branch for them."""
        return np.array(
            [[np.nan if row.get(n) is None else row[n] for n in self.names] for row in rows], float
        )

    def probabilities(self, rows: list[dict]) -> np.ndarray:
        raw = self._booster.predict(self._matrix(rows), raw_score=True, num_threads=1)
        return 1 / (1 + np.exp(-(self.card["a"] * raw + self.card["b"])))

    def reasons(self, values: dict, top: int = 5) -> list[tuple[str, float]]:
        """What pushed this borrower's risk up or down, strongest first."""
        parts = self._booster.predict(self._matrix([values]), pred_contrib=True, num_threads=1)[0][:-1]
        order = np.argsort(-np.abs(parts))[:top]
        return [(self.names[i], float(self.card["a"] * parts[i])) for i in order if parts[i]]

    def suggestions(self, values: dict, probability: float) -> list[tuple[str, float, float]]:
        """The single changes that would lower the risk most: (input, new value, new risk).

        An input only moves in its helpful direction, so the advice is never to take on more debt.
        """
        tries = [
            (feature["name"], candidate)
            for feature in self.features
            if feature["better"] and values.get(feature["name"]) is not None
            for candidate in sorted(feature["grid"], reverse=feature["better"] < 0)
            if (candidate - values[feature["name"]]) * feature["better"] > 0
        ]
        if not tries:
            return []
        risks = self.probabilities([values | {name: value} for name, value in tries])
        best: dict[str, tuple[float, float]] = {}
        for (name, value), risk in zip(tries, risks, strict=True):
            # among equal results prefer the smallest change, which comes first when moving away
            if risk <= probability * WORTH_SAYING and (name not in best or risk < best[name][1] - 1e-6):
                best[name] = (value, float(risk))
        ranked = sorted(best.items(), key=lambda item: item[1][1])[:SUGGESTIONS]
        return [(name, value, risk) for name, (value, risk) in ranked]


def load_all(folder: Path) -> dict[str, CreditModel]:
    return {d.name: CreditModel(d) for d in sorted(folder.iterdir()) if (d / "card.json").is_file()}
