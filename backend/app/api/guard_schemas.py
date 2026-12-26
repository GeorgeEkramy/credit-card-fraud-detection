"""Contracts of the real-time guard."""

from dataclasses import asdict
from datetime import UTC, datetime, timedelta
from typing import Annotated, Literal

from pydantic import AfterValidator, AwareDatetime, Field, StringConstraints
from pydantic_core import PydanticCustomError

from fraud_ml import countries
from fraud_ml.guard_features import CATEGORIES

from ..domain.entities import CardPayment, Verdict
from .schemas import Contribution, Strict

_CLOCK_SKEW = timedelta(minutes=5)


def _luhn(digits: str) -> bool:
    doubled = [int(d) * (1 + i % 2) for i, d in enumerate(reversed(digits))]
    return sum(n - 9 if n > 9 else n for n in doubled) % 10 == 0


def _not_a_card_number(value: str) -> str:
    """Card numbers must never reach this service (PCI DSS): callers send a token or a hash."""
    digits = value.replace("-", "").replace("_", "")
    if digits.isdigit() and 12 <= len(digits) <= 19 and _luhn(digits):
        raise PydanticCustomError("card_number", "looks like a card number: send a token or a hash instead")
    return value


def _not_in_the_future(value: datetime) -> datetime:
    if value > datetime.now(UTC) + _CLOCK_SKEW:
        raise PydanticCustomError("future_time", "is in the future")
    return value


CardId = Annotated[
    str, StringConstraints(pattern=r"^[A-Za-z0-9_\-]{1,64}$"), AfterValidator(_not_a_card_number)
]


def _currency(value: str) -> str:
    if value and value not in countries.table()["rates"]:
        raise PydanticCustomError("unknown_currency", "unknown currency (use an ISO 4217 code such as EGP)")
    return value


def _country(value: str) -> str:
    if value not in countries.table()["countries"]:
        raise PydanticCustomError("unknown_country", "unknown country (use an ISO 3166 code such as EG)")
    return value


Currency = Annotated[str, AfterValidator(_currency)]


class GuardRequest(Strict):
    card_id: CardId
    amount: float = Field(gt=0, le=1e12)  # some currencies are very small
    merchant: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
    category: Literal["", *CATEGORIES] = ""
    currency: Currency = Field("", description="ISO 4217 code; the policy's currency when empty")
    at: Annotated[AwareDatetime, AfterValidator(_not_in_the_future)] | None = Field(
        None, description="When it happened, with the cardholder's UTC offset: the hour of day matters"
    )

    def payment(self) -> CardPayment:
        return CardPayment(
            self.card_id,
            self.at or datetime.now(UTC),
            self.amount,
            self.merchant,
            self.category,
            self.currency,
        )


class GuardResponse(Strict):
    id: int
    card_id: str
    at: datetime
    amount: float
    merchant: str
    category: str
    currency: str
    probability: float
    action: str
    expected_costs: dict[str, float]
    reasons: list[Contribution]
    history_size: int
    model_version: str
    verdict: Verdict | None = None

    @classmethod
    def of(cls, decision):
        return cls(
            **asdict(decision.payment),
            **{
                k: getattr(decision, k)
                for k in (
                    "id",
                    "probability",
                    "action",
                    "expected_costs",
                    "history_size",
                    "model_version",
                    "verdict",
                )
            },
            reasons=[Contribution(feature=f, value=v) for f, v in decision.reasons],
        )


class GuardReview(Strict):
    verdict: Verdict


class PolicyModel(Strict):
    gross_margin: float = Field(ge=0, le=1)
    dispute_fee: float = Field(ge=0, le=1e12)
    operations_overhead: float = Field(ge=0, le=1e12)
    churn_penalty: float = Field(ge=0, le=1e12)
    review_cost: float = Field(ge=0, le=1e12)
    card_issuer: bool = False
    country: Annotated[str, AfterValidator(_country)] = "US"
    currency: Annotated[str, StringConstraints(min_length=3, max_length=3), AfterValidator(_currency)] = "USD"


class Outcome(Strict):
    cost: float
    cost_approving_everything: float
    recall: float
    precision: float
    review_share: float
    block_share: float


class PolicyOutcome(Strict):
    policy: PolicyModel
    outcome: Outcome
    payments: int

    @classmethod
    def of(cls, guard, policy):
        outcome, payments = guard.outcome(policy)
        return cls(policy=PolicyModel(**asdict(policy)), outcome=Outcome(**outcome), payments=payments)
