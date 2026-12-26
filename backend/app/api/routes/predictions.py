"""Scoring, history and analyst review."""

import csv
import io
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request, Response, UploadFile
from pydantic import ValidationError

from ...core.errors import InvalidInputError
from ...infrastructure.repositories import SqlPredictionRepository
from ...services.scoring import ScoringService
from ..deps import User, predictions_repository, scoring_service, user_limit
from ..schemas import (
    BatchRequest,
    BatchResponse,
    PredictionPage,
    PredictionResponse,
    PredictRequest,
    ReviewRequest,
    Transaction,
)

router = APIRouter(prefix="/predictions", tags=["predictions"])
Scoring = Annotated[ScoringService, Depends(scoring_service)]
History = Annotated[SqlPredictionRepository, Depends(predictions_repository)]
_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


@router.post("", status_code=201, dependencies=[user_limit("limit_predict")])
def predict(body: PredictRequest, user: User, scoring: Scoring) -> PredictionResponse:
    [record] = scoring.score([body.transaction.model_dump()], [body.reference], user.username)
    return PredictionResponse.of(record)


def _score_batch(request: Request, scoring: ScoringService, rows: list[dict], actor: str) -> BatchResponse:
    if len(rows) > (limit := request.app.state.settings.max_batch_size):
        raise InvalidInputError(
            "There are too many transactions. The most allowed at once is {limit}.", limit=limit
        )
    records = scoring.score(rows, [f"batch row {i}" for i in range(1, len(rows) + 1)], actor)
    records.sort(key=lambda r: -r.probability)
    return BatchResponse(
        total=len(records),
        flagged=sum(r.flagged for r in records),
        items=[PredictionResponse.of(r) for r in records],
    )


@router.post("/batch", status_code=201, dependencies=[user_limit("limit_batch")])
def predict_batch(body: BatchRequest, request: Request, user: User, scoring: Scoring) -> BatchResponse:
    return _score_batch(request, scoring, [t.model_dump() for t in body.transactions], user.username)


@router.post("/upload", status_code=201, dependencies=[user_limit("limit_batch")])
def predict_csv(file: UploadFile, request: Request, user: User, scoring: Scoring) -> BatchResponse:
    try:
        reader = csv.DictReader(io.StringIO(file.file.read().decode("utf-8-sig")))
        columns = Transaction.model_fields
        if missing := sorted(set(columns) - set(reader.fieldnames or [])):
            raise InvalidInputError(
                "The file is missing these columns: {columns}. Download the example to see the layout.",
                columns=", ".join(missing[:5]),
            )
        rows = []
        for line, row in enumerate(reader, start=2):
            if len(rows) > request.app.state.settings.max_batch_size:
                break
            try:
                rows.append(Transaction.model_validate({c: row[c] for c in columns}).model_dump())
            except ValidationError as error:
                field = error.errors()[0]["loc"][0]
                raise InvalidInputError(
                    "Line {line} of the file: the value in the {column} column is not a valid number.",
                    line=line,
                    column=field,
                ) from error
    except (UnicodeDecodeError, csv.Error) as error:
        raise InvalidInputError(
            "The file is not a CSV text file. Save it as CSV (UTF-8) and try again."
        ) from error
    if not rows:
        raise InvalidInputError("The file has a header line but no transactions.")
    return _score_batch(request, scoring, rows, user.username)


@router.get("", dependencies=[user_limit("limit_default")])
def history(
    user: User,
    repository: History,
    flagged: bool | None = None,
    page: Annotated[int, Query(ge=1, le=10_000)] = 1,
    size: Annotated[int, Query(ge=1, le=100)] = 25,
) -> PredictionPage:
    found = repository.search(flagged, (page - 1) * size, size)
    return PredictionPage(items=[PredictionResponse.of(p) for p in found.items], total=found.total)


@router.get("/summary", dependencies=[user_limit("limit_default")])
def summary(user: User, repository: History) -> dict:
    return repository.summary()


def _safe_cell(value) -> str:
    """Stop spreadsheets executing user text as a formula (CSV injection)."""
    text = "" if value is None else str(value)
    return f"'{text}" if isinstance(value, str) and text.startswith(_FORMULA_PREFIXES) else text


@router.get("/export.csv", dependencies=[user_limit("limit_batch")])
def export(user: User, repository: History, flagged: bool | None = None) -> Response:
    columns = (
        "id",
        "created_at",
        "reference",
        "amount",
        "probability",
        "flagged",
        "verdict",
        "note",
        "created_by",
        "reviewed_by",
    )
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(columns)
    for prediction in repository.search(flagged, 0, 10_000).items:
        writer.writerow([_safe_cell(getattr(prediction, column)) for column in columns])
    return Response(
        output.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="predictions.csv"'},
    )


@router.get("/{prediction_id}", dependencies=[user_limit("limit_default")])
def detail(prediction_id: int, user: User, scoring: Scoring) -> PredictionResponse:
    return PredictionResponse.of(scoring.get(prediction_id))


@router.patch("/{prediction_id}/review", dependencies=[user_limit("limit_default")])
def review(prediction_id: int, body: ReviewRequest, user: User, scoring: Scoring) -> PredictionResponse:
    return PredictionResponse.of(scoring.review(prediction_id, body.verdict, body.note, user.username))
