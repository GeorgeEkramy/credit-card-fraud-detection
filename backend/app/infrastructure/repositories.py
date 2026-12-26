"""SQL implementations of the repository ports."""

from dataclasses import asdict
from datetime import UTC, datetime

from sqlalchemy import case, func, select, update
from sqlalchemy.orm import Session

from ..domain.entities import AuditEvent, CardPayment, GuardDecision, Page, Prediction, Role, User, Verdict
from .db import AuditRow, GuardRow, PolicyRow, PredictionRow, RefreshTokenRow, UserRow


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
    def __init__(self, session: Session):
        self._session = session

    def add_many(self, predictions):
        rows = [
            PredictionRow(**{k: v for k, v in asdict(p).items() if k not in {"id", "created_at"}})
            for p in predictions
        ]
        self._session.add_all(rows)
        self._session.commit()
        return [_prediction(row) for row in rows]

    def get(self, prediction_id):
        row = self._session.get(PredictionRow, prediction_id)
        return _prediction(row) if row else None

    def search(self, flagged, offset, limit):
        query = select(PredictionRow)
        count = select(func.count()).select_from(PredictionRow)
        if flagged is not None:
            query = query.where(PredictionRow.flagged.is_(flagged))
            count = count.where(PredictionRow.flagged.is_(flagged))
        rows = self._session.scalars(query.order_by(PredictionRow.id.desc()).offset(offset).limit(limit))
        return Page([_prediction(row) for row in rows], self._session.scalar(count))

    def review(self, prediction_id, verdict, note, reviewer):
        row = self._session.get(PredictionRow, prediction_id)
        if not row:
            return None
        row.verdict, row.note, row.reviewed_by = verdict.value, note, reviewer
        self._session.commit()
        return _prediction(row)

    def recent_transactions(self, limit):
        query = select(PredictionRow.transaction).order_by(PredictionRow.id.desc()).limit(limit)
        return list(self._session.scalars(query))

    def summary(self):
        def total_where(condition, value=1):
            return func.coalesce(func.sum(case((condition, value), else_=0)), 0)

        total, alerts, amount, reviewed, confirmed = self._session.execute(
            select(
                func.count(),
                total_where(PredictionRow.flagged),
                total_where(PredictionRow.flagged, PredictionRow.amount),
                func.count(PredictionRow.verdict),
                total_where(PredictionRow.verdict == Verdict.CONFIRMED_FRAUD.value),
            )
        ).one()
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

    def recent(self, limit):
        rows = self._session.scalars(select(AuditRow).order_by(AuditRow.id.desc()).limit(limit))
        return [
            AuditEvent(r.actor, r.action, r.detail, r.ip, r.at.replace(tzinfo=r.at.tzinfo or UTC))
            for r in rows
        ]


def _utc(moment: datetime) -> datetime:
    """SQLite drops the time zone; everything stored is UTC."""
    return moment.replace(tzinfo=moment.tzinfo or UTC).astimezone(UTC)


def _guard_decision(row: GuardRow) -> GuardDecision:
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
    )


class SqlCardHistory:
    def __init__(self, session: Session):
        self._session = session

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
        rows = self._session.scalars(query).all()
        return [_guard_decision(row).payment for row in reversed(rows)]

    def add(self, decision):
        fields = {k: v for k, v in asdict(decision).items() if k not in {"payment", "id"}}
        payment = asdict(decision.payment) | {"at": decision.payment.at.astimezone(UTC)}
        row = GuardRow(**fields, **payment)
        self._session.add(row)
        self._session.commit()
        return _guard_decision(row)

    def recent(self, limit):
        rows = self._session.scalars(select(GuardRow).order_by(GuardRow.id.desc()).limit(limit))
        return [_guard_decision(row) for row in rows]


class SqlPolicyStore:
    def __init__(self, session: Session):
        self._session = session

    def load(self):
        row = self._session.get(PolicyRow, 1)
        return row.values if row else None

    def save(self, values):
        self._session.merge(PolicyRow(id=1, values=values))
        self._session.commit()
