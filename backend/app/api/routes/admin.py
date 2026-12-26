"""Users and the audit trail. Only administrators change anything."""

from typing import Annotated

from fastapi import APIRouter, Depends, Query

from ...domain.entities import Role
from ...infrastructure.repositories import SqlAuditLog, SqlUserRepository
from ...services.auth import AuthService
from ..deps import Admin, DbSession, Reader, auth_service, user_limit
from ..schemas import AuditResponse, UserCreate, UserResponse

router = APIRouter(tags=["admin"], dependencies=[user_limit("limit_default")])


@router.get("/users")
def list_users(reader: Reader, session: DbSession) -> list[UserResponse]:
    return [UserResponse.model_validate(u) for u in SqlUserRepository(session).all()]


@router.post("/users", status_code=201)
def create_user(
    body: UserCreate, admin: Admin, auth: Annotated[AuthService, Depends(auth_service)]
) -> UserResponse:
    user = auth.create_user(body.username, body.password, body.role, admin.username)
    return UserResponse.model_validate(user)


@router.get("/audit")
def audit_trail(
    reader: Reader, session: DbSession, limit: Annotated[int, Query(ge=1, le=500)] = 100
) -> list[AuditResponse]:
    events = [AuditResponse.model_validate(e) for e in SqlAuditLog(session).recent(limit)]
    if reader.role is Role.ADMIN:
        return events
    # A visitor must not learn other people's addresses, or what they mistyped into the sign-in form.
    return [e.model_copy(update={"ip": ""}) for e in events if e.action != "login_failed"]
