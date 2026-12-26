"""Interfaces the services depend on (dependency inversion).

Each is deliberately small: a service asks only for what it uses.
"""

from datetime import datetime
from typing import Protocol

import numpy as np

from .entities import AuditEvent, CardPayment, GuardDecision, Page, Prediction, Role, Scored, User, Verdict


class UserRepository(Protocol):
    def get(self, user_id: int) -> User | None: ...
    def get_by_username(self, username: str) -> User | None: ...
    def add(self, username: str, password_hash: str, role: Role) -> User: ...
    def all(self) -> list[User]: ...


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
    def recent(self, limit: int) -> list[AuditEvent]: ...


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
