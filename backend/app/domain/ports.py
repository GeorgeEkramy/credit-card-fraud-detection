"""Interfaces the services depend on (dependency inversion).

Each is deliberately small: a service asks only for what it uses.
"""

from datetime import datetime
from typing import Protocol

import numpy as np

from .entities import (
    ApiKey,
    Assessment,
    AuditEvent,
    CardPayment,
    GuardDecision,
    Page,
    Prediction,
    Role,
    Scored,
    SecondFactor,
    User,
    Verdict,
    Webhook,
)


class UserRepository(Protocol):
    def get(self, user_id: int) -> User | None: ...
    def get_by_username(self, username: str) -> User | None: ...
    def add(self, username: str, password_hash: str, role: Role) -> User: ...
    def all(self) -> list[User]: ...
    def taken(self, username: str) -> bool:
        """Whether the name is in use, ignoring capitals."""

    def set_password(self, user_id: int, password_hash: str) -> None: ...
    def set_active(self, user_id: int, active: bool) -> None: ...


class AccountStore(Protocol):
    def recovery_digest(self, user_id: int) -> str | None: ...
    def set_recovery_digest(self, user_id: int, digest: str) -> None: ...
    def erase(self, user: User) -> None:
        """Delete the account and everything recorded under it, all or nothing."""


class SecondFactorStore(Protocol):
    def get(self, user_id: int) -> SecondFactor | None: ...
    def put(self, user_id: int, factor: SecondFactor) -> None: ...
    def use(self, user_id: int, step: int) -> bool:
        """Record a step as used, which also confirms the app. False if it already was."""

    def remove(self, user_id: int) -> None: ...


class ApiKeyStore(Protocol):
    def add(self, user_id: int, name: str, prefix: str, digest: str) -> ApiKey: ...
    def list(self, user_id: int) -> list[ApiKey]: ...
    def find(self, digest: str) -> tuple[ApiKey, int] | None:
        """The key and whose it is."""

    def touch(self, key_id: int, at: datetime) -> None: ...
    def remove(self, user_id: int, key_id: int) -> bool: ...
    def remove_all(self, user_id: int) -> None: ...


class WebhookStore(Protocol):
    def get(self, user_id: int) -> Webhook | None: ...
    def put(self, user_id: int, sealed_url: str, sealed_secret: str) -> None: ...
    def record(self, user_id: int, delivered: bool, at: datetime) -> None: ...
    def remove(self, user_id: int) -> bool: ...


class WebhookSender(Protocol):
    def check(self, url: str) -> None:
        """Raise if the address may not be called."""

    def send(self, url: str, secret: str, body: bytes) -> bool: ...


class RefreshTokenStore(Protocol):
    def add(self, digest: str, user_id: int, expires_at: datetime) -> None: ...

    def consume(self, digest: str) -> tuple[int | None, bool]:
        """Revoke a token. Returns (user id, whether it was already revoked)."""

    def revoke_all(self, user_id: int) -> None: ...


class PredictionRepository(Protocol):
    def add_many(self, predictions: list[Prediction]) -> list[Prediction]: ...
    def get(self, prediction_id: int) -> Prediction | None: ...
    def search(self, flagged: bool | None, offset: int, limit: int) -> Page[Prediction]: ...
    def review(self, prediction_id: int, verdict: Verdict, note: str, reviewer: str) -> Prediction | None: ...
    def recent_transactions(self, limit: int) -> list[list[float]]: ...
    def summary(self) -> dict: ...


class CardHistory(Protocol):
    def before(self, card_id: str, at: datetime, since: datetime) -> list[CardPayment]:
        """The card's payments from ``since`` up to but not including ``at``, oldest first."""

    def add(self, decision: GuardDecision) -> GuardDecision: ...
    def recent(self, limit: int) -> list[GuardDecision]: ...
    def tally(self) -> dict[str, int]:
        """How many payments got each action, and how many a person judged fraud or legitimate."""

    def review(self, decision_id: int, verdict: Verdict, reviewer: str) -> GuardDecision | None:
        """None if there is no such decision to be seen."""


class AssessmentHistory(Protocol):
    def add(self, assessment: Assessment) -> Assessment: ...
    def recent(self, limit: int) -> list[Assessment]: ...


class PolicyStore(Protocol):
    def load(self) -> dict | None: ...
    def save(self, values: dict) -> None: ...


class RiskModel(Protocol):
    version: str
    sample: dict[str, np.ndarray]  # held-out probability, amount, label and weight, to try costs on

    def assess(self, row: list[float]) -> Scored:
        """Fraud probability and reasons for one feature row."""


class AuditLog(Protocol):
    def record(self, event: AuditEvent) -> None: ...
    def recent(self, limit: int, actor: str | None = None) -> list[AuditEvent]: ...


class Scorer(Protocol):
    card: dict

    def score(self, raw: np.ndarray) -> list[Scored]:
        """Score an ``(n, 30)`` array of raw transactions."""


class PasswordHasher(Protocol):
    def hash(self, password: str) -> str: ...
    def verify(self, password_hash: str | None, password: str) -> bool: ...


class RateLimiter(Protocol):
    def check(self, key: str, rule: str) -> int:
        """Count one hit. Returns 0 if allowed, else seconds until retry."""
