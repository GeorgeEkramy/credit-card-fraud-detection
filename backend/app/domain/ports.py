"""Interfaces the services depend on (dependency inversion).

Each is deliberately small: a service asks only for what it uses.
"""

from datetime import datetime
from typing import Protocol

from .entities import AuditEvent, Role, User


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


class AuditLog(Protocol):
    def record(self, event: AuditEvent) -> None: ...
    def recent(self, limit: int) -> list[AuditEvent]: ...


class PasswordHasher(Protocol):
    def hash(self, password: str) -> str: ...
    def verify(self, password_hash: str | None, password: str) -> bool: ...


class RateLimiter(Protocol):
    def check(self, key: str, rule: str) -> int:
        """Count one hit. Returns 0 if allowed, else seconds until retry."""
