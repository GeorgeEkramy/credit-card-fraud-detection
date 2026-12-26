"""Probes for load balancers and orchestrators."""

from fastapi import APIRouter, Request
from sqlalchemy import text

from ..deps import DbSession

router = APIRouter(tags=["health"])


@router.get("/healthz")
def alive() -> dict:
    return {"status": "ok"}


@router.get("/readyz")
def ready(request: Request, session: DbSession) -> dict:
    session.execute(text("SELECT 1"))
    return {"status": "ready", "model_version": request.app.state.scorer.card["version"]}
