"""SQLAlchemy models. All queries are built by the ORM, so values are always bound parameters."""

from datetime import UTC, datetime

from sqlalchemy import JSON, DateTime, ForeignKey, String, create_engine, event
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
