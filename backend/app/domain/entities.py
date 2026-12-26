"""Plain data objects, independent of the web framework and the database."""

from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum

DEMO_USERNAME = "demo-visitor"  # the shared account of the optional public demo


class Role(StrEnum):
    ANALYST = "analyst"
    ADMIN = "admin"


class Verdict(StrEnum):
    CONFIRMED_FRAUD = "confirmed_fraud"
    FALSE_POSITIVE = "false_positive"


@dataclass(frozen=True)
class User:
    id: int
    username: str
    password_hash: str
    role: Role
    active: bool = True


@dataclass(frozen=True)
class Webhook:
    """Where a person wants alerts sent, encrypted, and how the last one went."""

    sealed_url: str
    sealed_secret: str
    last_at: datetime | None = None
    last_ok: bool | None = None


@dataclass(frozen=True)
class SecondFactor:
    """An authenticator app on an account. In use once a first code has confirmed it."""

    sealed_secret: str
    confirmed: bool = False
    last_step: int = 0  # the 30-second step of the last accepted code, which cannot be used again


@dataclass(frozen=True)
class ApiKey:
    """A key a program uses. Only its first characters are kept in the clear, to tell keys apart."""

    id: int
    name: str
    prefix: str
    created_at: datetime
    last_used_at: datetime | None = None


@dataclass(frozen=True)
class Principal:
    """The authenticated caller, as proven by the access token."""

    id: int
    username: str
    role: Role


@dataclass(frozen=True)
class Scored:
    probability: float
    contributions: list[tuple[str, float]]  # largest first


@dataclass(frozen=True)
class Prediction:
    reference: str
    amount: float
    probability: float
    flagged: bool
    threshold: float
    model_version: str
    transaction: list[float]
    contributions: list[tuple[str, float]]
    created_by: str
    id: int | None = None
    created_at: datetime | None = None
    verdict: Verdict | None = None
    note: str = ""
    reviewed_by: str | None = None


@dataclass(frozen=True)
class AuditEvent:
    actor: str
    action: str
    detail: str = ""
    ip: str = ""
    at: datetime | None = None


@dataclass(frozen=True)
class Page[T]:
    items: list[T] = field(default_factory=list)
    total: int = 0


@dataclass(frozen=True)
class CardPayment:
    """A payment as a merchant or issuer sees it at the moment of deciding."""

    card_id: str  # a token or hash, never the card number
    at: datetime
    amount: float
    merchant: str
    category: str = ""
    currency: str = ""  # ISO 4217


@dataclass(frozen=True)
class GuardDecision:
    payment: CardPayment
    probability: float
    action: str  # approve, review or block
    expected_costs: dict[str, float]
    reasons: list[tuple[str, float]]  # largest first
    history_size: int
    model_version: str
    created_by: str
    id: int | None = None
    verdict: Verdict | None = None  # what a person found out later


@dataclass(frozen=True)
class Assessment:
    """How risky one borrowing looks, and why."""

    product: str
    values: dict[str, float | None]
    probability: float
    reasons: list[tuple[str, float]]
    suggestions: list[tuple[str, float, float]]
    model_version: str
    created_by: str
    at: datetime | None = None
    id: int | None = None
