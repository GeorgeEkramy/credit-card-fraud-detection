"""SQL implementations of the repository ports."""

from dataclasses import asdict
from datetime import UTC, datetime

from sqlalchemy import case, delete, func, select, update
from sqlalchemy.orm import Session

from fraud_ml.guard_policy import ACTIONS

from ..domain.entities import (
    ApiKey,
    Assessment,
    AuditEvent,
    CardPayment,
    GuardDecision,
    Page,
    Prediction,
    Role,
    SecondFactor,
    User,
    Verdict,
    Webhook,
)
from .db import (
    ApiKeyRow,
    AssessmentRow,
    AuditRow,
    GuardReviewRow,
    GuardRow,
    PolicyRow,
    PredictionRow,
    RecoveryRow,
    RefreshTokenRow,
    SecondFactorRow,
    UserRow,
    WebhookRow,
)


def _user(row: UserRow) -> User:
    return User(row.id, row.username, row.password_hash, Role(row.role), row.active)


class SqlUserRepository:
    def __init__(self, session: Session):
        self._session = session

    def get(self, user_id):
        row = self._session.get(UserRow, user_id)
        return _user(row) if row else None

    def get_by_username(self, username):
        row = self._session.scalar(select(UserRow).where(UserRow.username == username))
        return _user(row) if row else None

    def add(self, username, password_hash, role):
        row = UserRow(username=username, password_hash=password_hash, role=role.value)
        self._session.add(row)
        self._session.commit()
        return _user(row)

    def all(self):
        return [_user(row) for row in self._session.scalars(select(UserRow).order_by(UserRow.id))]

    def taken(self, username):
        query = select(UserRow.id).where(func.lower(UserRow.username) == username.lower())
        return self._session.scalar(query) is not None

    def set_password(self, user_id, password_hash):
        self._session.execute(
            update(UserRow).where(UserRow.id == user_id).values(password_hash=password_hash)
        )
        self._session.commit()

    def set_active(self, user_id, active):
        self._session.execute(update(UserRow).where(UserRow.id == user_id).values(active=active))
        self._session.commit()


class SqlAccountStore:
    def __init__(self, session: Session):
        self._session = session

    def recovery_digest(self, user_id):
        row = self._session.get(RecoveryRow, user_id)
        return row.digest if row else None

    def set_recovery_digest(self, user_id, digest):
        self._session.merge(RecoveryRow(user_id=user_id, digest=digest))
        self._session.commit()

    def erase(self, user):
        decisions = select(GuardRow.id).where(GuardRow.created_by == user.username)
        for statement in (
            delete(GuardReviewRow).where(GuardReviewRow.decision_id.in_(decisions)),
            delete(PredictionRow).where(PredictionRow.created_by == user.username),
            delete(AssessmentRow).where(AssessmentRow.created_by == user.username),
            delete(GuardRow).where(GuardRow.created_by == user.username),
            delete(RefreshTokenRow).where(RefreshTokenRow.user_id == user.id),
            delete(RecoveryRow).where(RecoveryRow.user_id == user.id),
            delete(SecondFactorRow).where(SecondFactorRow.user_id == user.id),
            delete(ApiKeyRow).where(ApiKeyRow.user_id == user.id),
            delete(WebhookRow).where(WebhookRow.user_id == user.id),
            delete(UserRow).where(UserRow.id == user.id),
        ):
            self._session.execute(statement)
        self._session.commit()


class SqlWebhookStore:
    def __init__(self, session: Session):
        self._session = session

    def get(self, user_id):
        row = self._session.get(WebhookRow, user_id)
        if not row:
            return None
        last = _utc(row.last_at) if row.last_at else None
        return Webhook(row.sealed_url, row.sealed_secret, last, row.last_ok)

    def put(self, user_id, sealed_url, sealed_secret):
        row = WebhookRow(user_id=user_id, sealed_url=sealed_url, sealed_secret=sealed_secret)
        row.last_at = row.last_ok = None  # a new address has no history
        self._session.merge(row)
        self._session.commit()

    def record(self, user_id, delivered, at):
        statement = update(WebhookRow).where(WebhookRow.user_id == user_id)
        self._session.execute(statement.values(last_ok=delivered, last_at=at))
        self._session.commit()

    def remove(self, user_id):
        removed = self._session.execute(delete(WebhookRow).where(WebhookRow.user_id == user_id)).rowcount
        self._session.commit()
        return bool(removed)


class SqlApiKeyStore:
    def __init__(self, session: Session):
        self._session = session

    def add(self, user_id, name, prefix, digest):
        row = ApiKeyRow(user_id=user_id, name=name, prefix=prefix, digest=digest)
        self._session.add(row)
        self._session.commit()
        return _key(row)

    def list(self, user_id):
        rows = select(ApiKeyRow).where(ApiKeyRow.user_id == user_id).order_by(ApiKeyRow.id)
        return [_key(row) for row in self._session.scalars(rows)]

    def find(self, digest):
        row = self._session.scalar(select(ApiKeyRow).where(ApiKeyRow.digest == digest))
        return (_key(row), row.user_id) if row else None

    def touch(self, key_id, at):
        self._session.execute(update(ApiKeyRow).where(ApiKeyRow.id == key_id).values(last_used_at=at))
        self._session.commit()

    def remove(self, user_id, key_id):
        mine = delete(ApiKeyRow).where(ApiKeyRow.id == key_id, ApiKeyRow.user_id == user_id)
        removed = self._session.execute(mine).rowcount == 1
        self._session.commit()
        return removed

    def remove_all(self, user_id):
        self._session.execute(delete(ApiKeyRow).where(ApiKeyRow.user_id == user_id))
        self._session.commit()


def _key(row: ApiKeyRow) -> ApiKey:
    last = row.last_used_at
    return ApiKey(row.id, row.name, row.prefix, _utc(row.created_at), _utc(last) if last else None)


class SqlSecondFactorStore:
    def __init__(self, session: Session):
        self._session = session

    def get(self, user_id):
        row = self._session.get(SecondFactorRow, user_id)
        return SecondFactor(row.sealed_secret, row.confirmed, row.last_step) if row else None

    def put(self, user_id, factor):
        self._session.merge(
            SecondFactorRow(
                user_id=user_id,
                sealed_secret=factor.sealed_secret,
                confirmed=factor.confirmed,
                last_step=factor.last_step,
            )
        )
        self._session.commit()

    def use(self, user_id, step):
        # one statement, so that the same code sent twice at once is accepted only once
        change = update(SecondFactorRow).where(
            SecondFactorRow.user_id == user_id, SecondFactorRow.last_step < step
        )
        used = self._session.execute(change.values(last_step=step, confirmed=True)).rowcount == 1
        self._session.commit()
        return used

    def remove(self, user_id):
        self._session.execute(delete(SecondFactorRow).where(SecondFactorRow.user_id == user_id))
        self._session.commit()


class SqlRefreshTokenStore:
    def __init__(self, session: Session):
        self._session = session

    def add(self, digest, user_id, expires_at):
        self._session.add(RefreshTokenRow(digest=digest, user_id=user_id, expires_at=expires_at))
        self._session.commit()

    def consume(self, digest):
        row = self._session.get(RefreshTokenRow, digest)
        if not row:
            return None, False
        expires = row.expires_at.replace(tzinfo=row.expires_at.tzinfo or UTC)  # SQLite drops it
        if expires < datetime.now(UTC):
            return None, False
        # Conditional update: two concurrent refreshes cannot both win.
        won = self._session.execute(
            update(RefreshTokenRow)
            .where(RefreshTokenRow.digest == digest, RefreshTokenRow.revoked.is_(False))
            .values(revoked=True)
        ).rowcount
        self._session.commit()
        return row.user_id, not won

    def revoke_all(self, user_id):
        self._session.execute(
            update(RefreshTokenRow).where(RefreshTokenRow.user_id == user_id).values(revoked=True)
        )
        self._session.commit()


def _prediction(row: PredictionRow) -> Prediction:
    values = {name: getattr(row, name) for name in Prediction.__dataclass_fields__}
    values["contributions"] = [tuple(item) for item in row.contributions]
    values["verdict"] = Verdict(row.verdict) if row.verdict else None
    values["created_at"] = row.created_at.replace(tzinfo=row.created_at.tzinfo or UTC)
    return Prediction(**values)


class SqlPredictionRepository:
    """``owner`` limits everything read or changed to one account's records; None means all."""

    def __init__(self, session: Session, owner: str | None = None):
        self._session, self._owner = session, owner

    def _mine(self, query):
        return query if self._owner is None else query.where(PredictionRow.created_by == self._owner)

    def _row(self, prediction_id):
        row = self._session.get(PredictionRow, prediction_id)
        return row if row and self._owner in (None, row.created_by) else None

    def add_many(self, predictions):
        rows = [
            PredictionRow(**{k: v for k, v in asdict(p).items() if k not in {"id", "created_at"}})
            for p in predictions
        ]
        self._session.add_all(rows)
        self._session.commit()
        return [_prediction(row) for row in rows]

    def get(self, prediction_id):
        row = self._row(prediction_id)
        return _prediction(row) if row else None

    def search(self, flagged, offset, limit):
        query = self._mine(select(PredictionRow))
        count = self._mine(select(func.count()).select_from(PredictionRow))
        if flagged is not None:
            query = query.where(PredictionRow.flagged.is_(flagged))
            count = count.where(PredictionRow.flagged.is_(flagged))
        rows = self._session.scalars(query.order_by(PredictionRow.id.desc()).offset(offset).limit(limit))
        return Page([_prediction(row) for row in rows], self._session.scalar(count))

    def review(self, prediction_id, verdict, note, reviewer):
        row = self._row(prediction_id)
        if not row:
            return None
        row.verdict, row.note, row.reviewed_by = verdict.value, note, reviewer
        self._session.commit()
        return _prediction(row)

    def recent_transactions(self, limit):
        query = self._mine(select(PredictionRow.transaction)).order_by(PredictionRow.id.desc()).limit(limit)
        return list(self._session.scalars(query))

    def summary(self):
        def total_where(condition, value=1):
            return func.coalesce(func.sum(case((condition, value), else_=0)), 0)

        query = select(
            func.count(),
            total_where(PredictionRow.flagged),
            total_where(PredictionRow.flagged, PredictionRow.amount),
            func.count(PredictionRow.verdict),
            total_where(PredictionRow.verdict == Verdict.CONFIRMED_FRAUD.value),
        ).select_from(PredictionRow)
        total, alerts, amount, reviewed, confirmed = self._session.execute(self._mine(query)).one()
        return {
            "scored": total,
            "flagged": alerts,
            "flagged_amount": float(amount),
            "reviewed": reviewed,
            "confirmed_fraud": confirmed,
        }


class SqlAuditLog:
    def __init__(self, session: Session):
        self._session = session

    def record(self, event: AuditEvent):
        self._session.add(
            AuditRow(
                actor=event.actor[:64],
                action=event.action[:64],
                detail=event.detail[:255],
                ip=event.ip[:64],
            )
        )
        self._session.commit()

    def recent(self, limit, actor=None):
        query = select(AuditRow).order_by(AuditRow.id.desc()).limit(limit)
        rows = self._session.scalars(query if actor is None else query.where(AuditRow.actor == actor))
        return [
            AuditEvent(r.actor, r.action, r.detail, r.ip, r.at.replace(tzinfo=r.at.tzinfo or UTC))
            for r in rows
        ]


def _utc(moment: datetime) -> datetime:
    """SQLite drops the time zone; everything stored is UTC."""
    return moment.replace(tzinfo=moment.tzinfo or UTC).astimezone(UTC)


def _guard_decision(row: GuardRow, verdict: str | None = None) -> GuardDecision:
    return GuardDecision(
        payment=CardPayment(row.card_id, _utc(row.at), row.amount, row.merchant, row.category, row.currency),
        probability=row.probability,
        action=row.action,
        expected_costs=row.expected_costs,
        reasons=[tuple(item) for item in row.reasons],
        history_size=row.history_size,
        model_version=row.model_version,
        created_by=row.created_by,
        id=row.id,
        verdict=Verdict(verdict) if verdict else None,
    )


class SqlCardHistory:
    """With an ``owner``, a card token means that account's card: nobody else can read or add to it."""

    def __init__(self, session: Session, owner: str | None = None):
        self._session, self._owner = session, owner

    def _mine(self, query):
        return query if self._owner is None else query.where(GuardRow.created_by == self._owner)

    def before(self, card_id, at, since):
        query = (
            select(GuardRow)
            .where(
                GuardRow.card_id == card_id,
                GuardRow.at >= since.astimezone(UTC),
                GuardRow.at < at.astimezone(UTC),
            )
            .order_by(GuardRow.at.desc())
            .limit(2_000)  # enough for the busiest real card; bounds the work one request can ask for
        )
        rows = self._session.scalars(self._mine(query)).all()
        return [_guard_decision(row).payment for row in reversed(rows)]

    def add(self, decision):
        fields = {k: v for k, v in asdict(decision).items() if k not in {"payment", "id", "verdict"}}
        payment = asdict(decision.payment) | {"at": decision.payment.at.astimezone(UTC)}
        row = GuardRow(**fields, **payment)
        self._session.add(row)
        self._session.commit()
        return _guard_decision(row)

    def recent(self, limit):
        query = select(GuardRow, GuardReviewRow.verdict).outerjoin(
            GuardReviewRow, GuardReviewRow.decision_id == GuardRow.id
        )
        rows = self._session.execute(self._mine(query).order_by(GuardRow.id.desc()).limit(limit))
        return [_guard_decision(row, verdict) for row, verdict in rows]

    def tally(self):
        by_action = select(GuardRow.action, func.count()).group_by(GuardRow.action)
        by_verdict = (
            select(GuardReviewRow.verdict, func.count())
            .join(GuardRow, GuardReviewRow.decision_id == GuardRow.id)
            .group_by(GuardReviewRow.verdict)
        )
        counts = dict.fromkeys((*ACTIONS, *(v.value for v in Verdict)), 0)
        for query in (by_action, by_verdict):
            counts.update(dict(self._session.execute(self._mine(query)).all()))
        return counts

    def review(self, decision_id, verdict, reviewer):
        row = self._session.get(GuardRow, decision_id)
        if not row or self._owner not in (None, row.created_by):
            return None
        self._session.merge(
            GuardReviewRow(decision_id=decision_id, verdict=verdict.value, reviewed_by=reviewer)
        )
        self._session.commit()
        return _guard_decision(row, verdict.value)


class SqlPolicyStore:
    def __init__(self, session: Session):
        self._session = session

    def load(self):
        row = self._session.get(PolicyRow, 1)
        return row.values if row else None

    def save(self, values):
        self._session.merge(PolicyRow(id=1, values=values))
        self._session.commit()


def _assessment(row: AssessmentRow) -> Assessment:
    return Assessment(
        product=row.product,
        values=row.values,
        probability=row.probability,
        reasons=[tuple(r) for r in row.reasons],
        suggestions=[tuple(x) for x in row.suggestions],
        model_version=row.model_version,
        created_by=row.created_by,
        at=row.at if row.at.tzinfo else row.at.replace(tzinfo=UTC),  # SQLite drops the zone
        id=row.id,
    )


class SqlAssessmentHistory:
    def __init__(self, session: Session, owner: str | None = None):
        self._session, self._owner = session, owner

    def add(self, assessment):
        fields = {k: v for k, v in asdict(assessment).items() if k not in {"id", "at"}}
        row = AssessmentRow(**fields)
        self._session.add(row)
        self._session.commit()
        return _assessment(row)

    def recent(self, limit):
        query = select(AssessmentRow).order_by(AssessmentRow.id.desc()).limit(limit)
        if self._owner is not None:
            query = query.where(AssessmentRow.created_by == self._owner)
        return [_assessment(row) for row in self._session.scalars(query)]
