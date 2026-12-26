"""Model transparency: what is deployed, how good it is, whether data has drifted."""

import json
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, Request

from ...services.monitoring import MonitoringService
from ..deps import User, monitoring_service, user_limit

router = APIRouter(prefix="/model", tags=["model"], dependencies=[user_limit("limit_default")])


@router.get("")
def card(request: Request, user: User) -> dict:
    hidden = {"drift_reference", "members"}
    deployed = request.app.state.scorer.card
    return {k: v for k, v in deployed.items() if k not in hidden} | {
        "members": [m["name"] for m in deployed["members"]]
    }


@router.get("/samples")
def samples(request: Request, user: User) -> list[dict]:
    path = Path(request.app.state.settings.artifacts_dir) / "samples.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else []


@router.get("/drift")
def drift(user: User, monitoring: Annotated[MonitoringService, Depends(monitoring_service)]) -> dict:
    return monitoring.drift()
