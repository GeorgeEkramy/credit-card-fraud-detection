"""Administrator-only: users and the audit trail."""

from typing import Annotated

from fastapi import APIRouter, Depends, Query

from ...infrastructure.repositories import SqlAuditLog, SqlUserRepository
from ...services.auth import AuthService
from ..deps import Admin, DbSession, auth_service, require_admin, user_limit
from ..schemas import AuditResponse, UserCreate, UserResponse

router = APIRouter(tags=["admin"], dependencies=[Depends(require_admin), user_limit("limit_default")])


@router.get("/users")
def list_users(session: DbSession) -> list[UserResponse]:
    return [UserResponse.model_validate(u) for u in SqlUserRepository(session).all()]


@router.post("/users", status_code=201)
def create_user(
    body: UserCreate, admin: Admin, auth: Annotated[AuthService, Depends(auth_service)]
) -> UserResponse:
    user = auth.create_user(body.username, body.password, body.role, admin.username)
    return UserResponse.model_validate(user)


@router.get("/audit")
def audit_trail(session: DbSession, limit: Annotated[int, Query(ge=1, le=500)] = 100) -> list[AuditResponse]:
    return [AuditResponse.model_validate(e) for e in SqlAuditLog(session).recent(limit)]
