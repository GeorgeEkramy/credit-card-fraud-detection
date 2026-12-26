"""The real-time guard: score a payment as it happens and set what a mistake costs."""

from typing import Annotated

from fastapi import APIRouter, Depends, Query

from fraud_ml.guard_policy import Policy

from ...services.guard import GuardService
from ..deps import Admin, User, guard_service, user_limit
from ..guard_schemas import GuardRequest, GuardResponse, PolicyModel, PolicyOutcome

router = APIRouter(prefix="/guard", tags=["real-time guard"])
Guard = Annotated[GuardService, Depends(guard_service)]


@router.post("/score", status_code=201, dependencies=[user_limit("limit_predict")])
def score(body: GuardRequest, user: User, guard: Guard) -> GuardResponse:
    return GuardResponse.of(guard.decide(body.payment(), user.username))


@router.get("/recent", dependencies=[user_limit("limit_default")])
def recent(user: User, guard: Guard, limit: Annotated[int, Query(ge=1, le=100)] = 25) -> list[GuardResponse]:
    return [GuardResponse.of(decision) for decision in guard.recent(limit)]


@router.get("/policy", dependencies=[user_limit("limit_default")])
def policy(user: User, guard: Guard) -> PolicyOutcome:
    return PolicyOutcome.of(guard, guard.policy())


@router.post("/policy/preview", dependencies=[user_limit("limit_default")])
def preview(body: PolicyModel, user: User, guard: Guard) -> PolicyOutcome:
    """What these costs would have done on held-out payments, without saving them."""
    return PolicyOutcome.of(guard, Policy(**body.model_dump()))


@router.patch("/policy", dependencies=[user_limit("limit_default")])
def change_policy(body: PolicyModel, user: Admin, guard: Guard) -> PolicyOutcome:
    return PolicyOutcome.of(guard, guard.change_policy(Policy(**body.model_dump()), user.username))
