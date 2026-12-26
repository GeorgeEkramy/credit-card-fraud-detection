"""Composition root for each request: the only place concrete classes are chosen."""

from collections.abc import Iterator
from typing import Annotated

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from ..core.errors import AuthenticationError, PermissionDeniedError, RateLimitedError, UnavailableError
from ..domain.entities import DEMO_USERNAME, Principal, Role
from ..infrastructure.repositories import (
    SqlAuditLog,
    SqlCardHistory,
    SqlPolicyStore,
    SqlPredictionRepository,
    SqlRefreshTokenStore,
    SqlUserRepository,
)
from ..services.auth import AuthService
from ..services.guard import GuardService
from ..services.monitoring import MonitoringService
from ..services.scoring import ScoringService

_bearer = HTTPBearer(auto_error=False)


def get_session(request: Request) -> Iterator[Session]:
    with request.app.state.sessions() as session:
        yield session


DbSession = Annotated[Session, Depends(get_session)]


def client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def auth_service(request: Request, session: DbSession) -> AuthService:
    state = request.app.state
    return AuthService(
        SqlUserRepository(session),
        SqlRefreshTokenStore(session),
        state.hasher,
        state.tokens,
        SqlAuditLog(session),
        state.settings.refresh_token_days,
    )


def scoring_service(request: Request, session: DbSession) -> ScoringService:
    return ScoringService(request.app.state.scorer, SqlPredictionRepository(session), SqlAuditLog(session))


def guard_service(request: Request, session: DbSession) -> GuardService:
    if request.app.state.guard is None:
        raise UnavailableError("The real-time guard is not installed on this server.")
    return GuardService(
        request.app.state.guard, SqlCardHistory(session), SqlPolicyStore(session), SqlAuditLog(session)
    )


def monitoring_service(request: Request, session: DbSession) -> MonitoringService:
    return MonitoringService(request.app.state.scorer, SqlPredictionRepository(session))


def predictions_repository(session: DbSession) -> SqlPredictionRepository:
    return SqlPredictionRepository(session)


def current_user(
    request: Request,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
) -> Principal:
    if not credentials:
        raise AuthenticationError("Please sign in to continue.", {"WWW-Authenticate": "Bearer"})
    return request.app.state.tokens.verify(credentials.credentials)


User = Annotated[Principal, Depends(current_user)]


def require_admin(user: User) -> Principal:
    if user.role is not Role.ADMIN:
        raise PermissionDeniedError
    return user


Admin = Annotated[Principal, Depends(require_admin)]


def require_reader(user: User) -> Principal:
    """Who may read the admin screens: administrators, and demo visitors, who can change nothing."""
    if user.role is not Role.ADMIN and user.username != DEMO_USERNAME:
        raise PermissionDeniedError
    return user


Reader = Annotated[Principal, Depends(require_reader)]


def enforce_limit(request: Request, key: str, rule: str) -> None:
    if retry_after := request.app.state.limiter.check(key, rule):
        raise RateLimitedError(headers={"Retry-After": str(retry_after)})


def user_limit(setting: str):
    """Limit per authenticated user with the rule named by a ``Settings`` field."""

    def dependency(request: Request, user: User) -> None:
        enforce_limit(request, f"{setting}:{user.id}", getattr(request.app.state.settings, setting))

    return Depends(dependency)


def ip_limit(setting: str):
    def dependency(request: Request) -> None:
        rule = getattr(request.app.state.settings, setting)
        enforce_limit(request, f"{setting}:{client_ip(request)}", rule)

    return Depends(dependency)
