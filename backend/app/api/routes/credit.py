"""Repayment risk: what the models are, how risky a borrowing looks, and what would help."""

from typing import Annotated

from fastapi import APIRouter, Depends, Query

from ...services.credit import CreditService
from ..credit_schemas import PRODUCTS, AssessmentResponse, BatchProbabilities, batch_model, values_model
from ..deps import User, credit_service, user_limit

router = APIRouter(prefix="/credit", tags=["repayment risk"])
Credit = Annotated[CreditService, Depends(credit_service)]


@router.get("/models", dependencies=[user_limit("limit_default")])
def models(credit: Credit) -> list[dict]:
    """Inputs, test scores, calibration, fairness and drift of every model."""
    return credit.catalogue()


@router.get("/history", dependencies=[user_limit("limit_default")])
def history(credit: Credit, limit: Annotated[int, Query(ge=1, le=100)] = 20) -> list[AssessmentResponse]:
    return [AssessmentResponse.of(a) for a in credit.recent(limit)]


def _add_product_routes(product: str) -> None:
    """One typed pair of routes per model, so the API documents and checks each one's own inputs."""
    values, batch_of = values_model(product), batch_model(product)

    def score(body: values, user: User, credit: Credit) -> AssessmentResponse:
        return AssessmentResponse.of(credit.assess(product, body.model_dump(), user.username))

    def batch(body: batch_of, user: User, credit: Credit) -> BatchProbabilities:
        rows = [row.model_dump() for row in body.transactions]
        return BatchProbabilities(probabilities=credit.batch(product, rows, user.username))

    router.add_api_route(
        f"/{product}/score",
        score,
        methods=["POST"],
        status_code=201,
        dependencies=[user_limit("limit_predict")],
        name=f"score_{product}",
    )
    router.add_api_route(
        f"/{product}/batch",
        batch,
        methods=["POST"],
        dependencies=[user_limit("limit_batch")],
        name=f"batch_{product}",
    )


for _product in PRODUCTS:
    _add_product_routes(_product)
