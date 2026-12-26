"""Plain data objects, independent of the web framework and the database."""

from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum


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
