"""SQLAlchemy models. All queries are built by the ORM, so values are always bound parameters."""

from datetime import UTC, datetime

from sqlalchemy import JSON, DateTime, Float, ForeignKey, Index, String, Text, create_engine, event
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker


def now() -> datetime:
    return datetime.now(UTC)


class Base(DeclarativeBase):
    type_annotation_map = {datetime: DateTime(timezone=True)}


class UserRow(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(64), unique=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(16))
    active: Mapped[bool] = mapped_column(default=True)


class RefreshTokenRow(Base):
    __tablename__ = "refresh_tokens"
    digest: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    expires_at: Mapped[datetime]
    revoked: Mapped[bool] = mapped_column(default=False)


class RecoveryRow(Base):
    """What resets a forgotten password: the digest of a code only its owner has seen."""

    __tablename__ = "recovery_codes"
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), primary_key=True)
    digest: Mapped[str] = mapped_column(String(64))


class SecondFactorRow(Base):
    """An authenticator app: its secret encrypted, and the last code used."""

    __tablename__ = "second_factors"
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), primary_key=True)
    sealed_secret: Mapped[str] = mapped_column(String(255))
    confirmed: Mapped[bool] = mapped_column(default=False)
    last_step: Mapped[int] = mapped_column(default=0)


class ApiKeyRow(Base):
    """A program's key: its digest, and enough of it to recognise it in a list."""

    __tablename__ = "api_keys"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    name: Mapped[str] = mapped_column(String(40))
    prefix: Mapped[str] = mapped_column(String(16))
    digest: Mapped[str] = mapped_column(String(64), unique=True)
    created_at: Mapped[datetime] = mapped_column(default=now)
    last_used_at: Mapped[datetime | None] = mapped_column(default=None)


class WebhookRow(Base):
    """Where alerts go. The address and the signing secret are both encrypted."""

    __tablename__ = "webhooks"
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), primary_key=True)
    sealed_url: Mapped[str] = mapped_column(Text)
    sealed_secret: Mapped[str] = mapped_column(String(255))
    last_at: Mapped[datetime | None] = mapped_column(default=None)
    last_ok: Mapped[bool | None] = mapped_column(default=None)


class PredictionRow(Base):
    __tablename__ = "predictions"
    id: Mapped[int] = mapped_column(primary_key=True)
    created_at: Mapped[datetime] = mapped_column(default=now, index=True)
    created_by: Mapped[str] = mapped_column(String(64))
    reference: Mapped[str] = mapped_column(String(64))
    amount: Mapped[float]
    probability: Mapped[float]
    flagged: Mapped[bool] = mapped_column(index=True)
    threshold: Mapped[float]
    model_version: Mapped[str] = mapped_column(String(32))
    transaction: Mapped[list] = mapped_column(JSON)
    contributions: Mapped[list] = mapped_column(JSON)
    verdict: Mapped[str | None] = mapped_column(String(32))
    note: Mapped[str] = mapped_column(String(500), default="")
    reviewed_by: Mapped[str | None] = mapped_column(String(64))


class GuardRow(Base):
    __tablename__ = "guard_decisions"
    __table_args__ = (Index("ix_guard_card_time", "card_id", "at"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    card_id: Mapped[str] = mapped_column(String(64))
    at: Mapped[datetime]
    amount: Mapped[float]
    merchant: Mapped[str] = mapped_column(String(100))
    category: Mapped[str] = mapped_column(String(32))
    currency: Mapped[str] = mapped_column(String(3), default="")
    probability: Mapped[float]
    action: Mapped[str] = mapped_column(String(8))
    expected_costs: Mapped[dict] = mapped_column(JSON)
    reasons: Mapped[list] = mapped_column(JSON)
    history_size: Mapped[int]
    model_version: Mapped[str] = mapped_column(String(32))
    created_by: Mapped[str] = mapped_column(String(64))


class AssessmentRow(Base):
    __tablename__ = "credit_assessments"
    id: Mapped[int] = mapped_column(primary_key=True)
    product: Mapped[str] = mapped_column(String(32))
    values: Mapped[dict] = mapped_column(JSON)
    probability: Mapped[float]
    reasons: Mapped[list] = mapped_column(JSON)
    suggestions: Mapped[list] = mapped_column(JSON)
    model_version: Mapped[str] = mapped_column(String(32))
    created_by: Mapped[str] = mapped_column(String(64), index=True)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class GuardReviewRow(Base):
    __tablename__ = "guard_reviews"
    decision_id: Mapped[int] = mapped_column(ForeignKey("guard_decisions.id"), primary_key=True)
    verdict: Mapped[str] = mapped_column(String(32))
    reviewed_by: Mapped[str] = mapped_column(String(64))


class PolicyRow(Base):
    __tablename__ = "guard_policy"
    id: Mapped[int] = mapped_column(primary_key=True)  # one row, id 1
    values: Mapped[dict] = mapped_column(JSON)


class RateLimitRow(Base):
    """A counted request, shared by every instance. See ``rate_limit.SqlRateLimiter``."""

    __tablename__ = "rate_limit_hits"

    id: Mapped[int] = mapped_column(primary_key=True)
    key: Mapped[str] = mapped_column(String(200), index=True)
    until: Mapped[float] = mapped_column(Float, index=True)  # seconds since 1970


class AuditRow(Base):
    __tablename__ = "audit_events"
    id: Mapped[int] = mapped_column(primary_key=True)
    at: Mapped[datetime] = mapped_column(default=now, index=True)
    actor: Mapped[str] = mapped_column(String(64))
    action: Mapped[str] = mapped_column(String(64))
    detail: Mapped[str] = mapped_column(String(255))
    ip: Mapped[str] = mapped_column(String(64))


def build_sessions(url: str) -> sessionmaker:
    sqlite = url.startswith("sqlite")
    options = (
        {"connect_args": {"check_same_thread": False, "timeout": 30}}
        if sqlite
        else {"pool_size": 10, "max_overflow": 20, "pool_pre_ping": True, "pool_recycle": 1800}
    )
    engine = create_engine(url, **options)
    if sqlite:

        @event.listens_for(engine, "connect")
        def _wal(connection, _):
            connection.execute("PRAGMA journal_mode=WAL")  # readers do not block the writer
            connection.execute("PRAGMA synchronous=NORMAL")

    return sessionmaker(engine, expire_on_commit=False)


def create_schema(sessions: sessionmaker) -> None:
    # ponytail: create_all covers a first release; add Alembic with the first schema change.
    Base.metadata.create_all(sessions.kw["bind"])
