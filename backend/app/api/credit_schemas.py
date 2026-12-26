"""Contracts of repayment risk. The inputs of each model come from the same list it was trained on."""

from datetime import datetime
from typing import Annotated, Any

from pydantic import Field, create_model

from fraud_ml.credit import business, cardholder, company

from ..domain.entities import Assessment
from .schemas import Contribution, Strict

PRODUCTS = {"business": business.FEATURES, "cardholder": cardholder.FEATURES, "company": company.FEATURES}
MAX_BATCH = 1_000
# tighter limits where a value outside them can only be a mistake
_LIMITS = {"amount": (1, 1e9), "rate": (0, 100), "jobs": (0, 100_000)}


def _field(feature) -> Any:
    """Every input must be sent. A number may be null (unknown); a choice may not."""
    if feature.kind == "choice":
        return (Annotated[int, Field(ge=0, le=len(feature.choices) - 1)], ...)
    low, high = _LIMITS.get(feature.name, (0, 10) if feature.kind == "percent" else (-1e12, 1e12))
    return (Annotated[float, Field(ge=low, le=high)] | None, ...)


def values_model(product: str) -> type[Strict]:
    fields = {f.name: _field(f) for f in PRODUCTS[product]}
    return create_model(f"{product.title()}Values", __base__=Strict, **fields)


def batch_model(product: str) -> type[Strict]:
    rows = (list[values_model(product)], Field(min_length=1, max_length=MAX_BATCH))
    return create_model(f"{product.title()}Batch", __base__=Strict, transactions=rows)


class Suggestion(Strict):
    feature: str
    value: float
    probability: float


class AssessmentResponse(Strict):
    id: int
    product: str
    at: datetime
    values: dict[str, float | None]
    probability: float
    reasons: list[Contribution]
    suggestions: list[Suggestion]
    model_version: str
    created_by: str

    @classmethod
    def of(cls, a: Assessment):
        return cls(
            id=a.id,
            product=a.product,
            at=a.at,
            values=a.values,
            probability=a.probability,
            reasons=[Contribution(feature=f, value=v) for f, v in a.reasons],
            suggestions=[Suggestion(feature=f, value=v, probability=p) for f, v, p in a.suggestions],
            model_version=a.model_version,
            created_by=a.created_by,
        )


class BatchProbabilities(Strict):
    probabilities: list[float]
