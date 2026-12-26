"""The real-time guard: score a payment as it happens and set what a mistake costs."""

from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, Query, Request, Response

from fraud_ml.guard_policy import Policy

from ...services.guard import GuardService
from ..deps import MACHINE, Admin, User, guard_service, send_alert, user_limit
from ..guard_schemas import GuardRequest, GuardResponse, GuardReview, PolicyModel, PolicyOutcome
from ..spreadsheet import csv_download

router = APIRouter(prefix="/guard", tags=["real-time guard"])
Guard = Annotated[GuardService, Depends(guard_service)]


@router.post("/score", status_code=201, dependencies=[user_limit("limit_predict")], openapi_extra=MACHINE)
def score(
    body: GuardRequest, user: User, guard: Guard, request: Request, later: BackgroundTasks
) -> GuardResponse:
    answer = GuardResponse.of(guard.decide(body.payment(), user.username))
    if answer.action != "approve":
        later.add_task(send_alert, request.app.state, user.id, answer.model_dump(mode="json"))
    return answer


@router.get("/recent", dependencies=[user_limit("limit_default")])
def recent(user: User, guard: Guard, limit: Annotated[int, Query(ge=1, le=100)] = 25) -> list[GuardResponse]:
    return [GuardResponse.of(decision) for decision in guard.recent(limit)]


@router.get("/summary", dependencies=[user_limit("limit_default")])
def summary(user: User, guard: Guard) -> dict[str, int]:
    return guard.tally()


@router.patch("/{decision_id}/review", dependencies=[user_limit("limit_default")])
def review(decision_id: int, body: GuardReview, user: User, guard: Guard) -> GuardResponse:
    return GuardResponse.of(guard.review(decision_id, body.verdict, user.username))


@router.get("/export.csv", dependencies=[user_limit("limit_batch")])
def export(user: User, guard: Guard) -> Response:
    """Decisions with the verdicts: what a retraining run needs to learn from."""
    columns = ("id", "at", "card_id", "amount", "currency", "merchant", "category", "probability", "action")
    rows = (
        [GuardResponse.of(d).model_dump(mode="json")[c] for c in columns]
        + [d.verdict.value if d.verdict else ""]
        for d in guard.recent(10_000)
    )
    return csv_download("guard-decisions.csv", (*columns, "verdict"), rows)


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
