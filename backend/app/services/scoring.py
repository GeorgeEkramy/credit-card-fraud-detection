"""Score transactions, keep the evidence, take analyst feedback."""

import numpy as np

from fraud_ml.features import RAW_COLUMNS

from ..core.errors import NotFoundError
from ..domain.entities import AuditEvent, Prediction, Verdict
from ..domain.ports import AuditLog, PredictionRepository, Scorer


class ScoringService:
    def __init__(self, scorer: Scorer, predictions: PredictionRepository, audit: AuditLog):
        self._scorer, self._predictions, self._audit = scorer, predictions, audit

    def score(
        self, transactions: list[dict[str, float]], references: list[str], actor: str
    ) -> list[Prediction]:
        raw = np.array([[t[column] for column in RAW_COLUMNS] for t in transactions], dtype=float)
        threshold, version = self._scorer.card["threshold"], self._scorer.card["version"]
        records = [
            Prediction(
                reference=reference,
                amount=float(row[-1]),
                probability=scored.probability,
                flagged=scored.probability >= threshold,
                threshold=threshold,
                model_version=version,
                transaction=row.tolist(),
                contributions=scored.contributions,
                created_by=actor,
            )
            for row, scored, reference in zip(raw, self._scorer.score(raw), references, strict=True)
        ]
        saved = self._predictions.add_many(records)
        flagged = sum(p.flagged for p in saved)
        self._audit.record(AuditEvent(actor, "scored", f"{len(saved)} transactions, {flagged} flagged"))
        return saved

    def get(self, prediction_id: int) -> Prediction:
        if prediction := self._predictions.get(prediction_id):
            return prediction
        raise NotFoundError("That transaction could not be found. It may have been removed.")

    def review(self, prediction_id: int, verdict: Verdict, note: str, actor: str) -> Prediction:
        if not (updated := self._predictions.review(prediction_id, verdict, note, actor)):
            raise NotFoundError("That transaction could not be found. It may have been removed.")
        self._audit.record(AuditEvent(actor, "reviewed", f"#{prediction_id} {verdict}"))
        return updated
