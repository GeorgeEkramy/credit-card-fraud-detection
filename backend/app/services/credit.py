"""Repayment risk: score one borrower or many, explain it, keep a history."""

from ..core.errors import UnavailableError
from ..domain.entities import Assessment, AuditEvent
from ..domain.ports import AssessmentHistory, AuditLog


class CreditService:
    def __init__(self, models: dict, history: AssessmentHistory, audit: AuditLog):
        self._models, self._history, self._audit = models, history, audit

    def catalogue(self) -> list[dict]:
        return [model.card for model in self._models.values()]

    def _model(self, product: str):
        if product not in self._models:
            raise UnavailableError("The repayment-risk models are not installed on this server.")
        return self._models[product]

    def assess(self, product: str, values: dict, actor: str) -> Assessment:
        model = self._model(product)
        probability = float(model.probabilities([values])[0])
        saved = self._history.add(
            Assessment(
                product=product,
                values=values,
                probability=probability,
                reasons=model.reasons(values),
                suggestions=model.suggestions(values, probability),
                model_version=model.version,
                created_by=actor,
            )
        )
        self._audit.record(AuditEvent(actor, "credit_assessed", f"#{saved.id} {product}"))
        return saved

    def batch(self, product: str, rows: list[dict], actor: str) -> list[float]:
        probabilities = self._model(product).probabilities(rows)
        self._audit.record(AuditEvent(actor, "credit_batch", f"{len(rows)} {product}"))
        return [float(p) for p in probabilities]

    def recent(self, limit: int) -> list[Assessment]:
        return self._history.recent(limit)
