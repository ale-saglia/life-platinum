from datetime import UTC, date, datetime
from uuid import uuid4

from sqlalchemy import (
    CheckConstraint,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    UniqueConstraint,
    false,
    text,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


def now():
    return datetime.now(UTC).replace(tzinfo=None)


def uid():
    return str(uuid4())


class Base(DeclarativeBase):
    pass


class Installation(Base):
    __tablename__ = "installation"
    id: Mapped[int] = mapped_column(primary_key=True)


class User(Base):
    __tablename__ = "users"
    id: Mapped[str] = mapped_column(primary_key=True, default=uid)
    login: Mapped[str] = mapped_column(unique=True)
    password_hash: Mapped[str]
    display_name: Mapped[str]
    timezone: Mapped[str] = mapped_column(default="Europe/Rome")
    language: Mapped[str] = mapped_column(default="it")
    admin: Mapped[bool] = mapped_column(default=False)
    created_at: Mapped[datetime] = mapped_column(default=now)


class Owned:
    id: Mapped[str] = mapped_column(primary_key=True, default=uid)
    owner_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    created_at: Mapped[datetime] = mapped_column(default=now)


class Credential(Owned, Base):
    __tablename__ = "credentials"
    digest: Mapped[str] = mapped_column(unique=True)
    scope: Mapped[str]
    name: Mapped[str]
    expires_at: Mapped[datetime]


class Collection(Owned, Base):
    __tablename__ = "collections"
    __table_args__ = (
        UniqueConstraint("owner_id", "id"),
        Index(
            "uq_default_per_owner",
            "owner_id",
            unique=True,
            sqlite_where=text("is_default"),
            postgresql_where=text("is_default"),
        ),
    )
    is_default: Mapped[bool] = mapped_column(server_default=false())
    name: Mapped[str]
    description: Mapped[str]
    icon: Mapped[str]
    season: Mapped[str | None]
    archived_at: Mapped[datetime | None]


class Achievement(Owned, Base):
    __tablename__ = "achievements"
    __table_args__ = (
        UniqueConstraint("owner_id", "id"),
        ForeignKeyConstraint(
            ["owner_id", "collection_id"],
            ["collections.owner_id", "collections.id"],
            ondelete="CASCADE",
        ),
        CheckConstraint("progress >= 0 AND (target IS NULL OR target > 0)"),
        CheckConstraint("rarity IN ('bronze','silver','gold','platinum')"),
        CheckConstraint(
            "(type='manual' AND target IS NULL) OR (type='count' AND target IS NOT NULL AND rarity!='platinum')"
        ),
        CheckConstraint("(unlocked_at IS NULL) = (achieved_on IS NULL)"),
    )
    collection_id: Mapped[str] = mapped_column(index=True)
    title: Mapped[str]
    description: Mapped[str]
    criterion: Mapped[str]
    icon: Mapped[str]
    rarity: Mapped[str] = mapped_column(index=True)
    type: Mapped[str]
    target: Mapped[int | None]
    progress: Mapped[int] = mapped_column(default=0)
    hidden: Mapped[bool]
    required_for_platinum: Mapped[bool]
    unlocked_at: Mapped[datetime | None] = mapped_column(index=True)
    achieved_on: Mapped[date | None]
    archived_at: Mapped[datetime | None] = mapped_column(index=True)


class Event(Owned, Base):
    __tablename__ = "achievement_events"
    __table_args__ = (
        ForeignKeyConstraint(
            ["owner_id", "achievement_id"],
            ["achievements.owner_id", "achievements.id"],
            ondelete="CASCADE",
        ),
        UniqueConstraint("owner_id", "idempotency_key"),
    )
    achievement_id: Mapped[str] = mapped_column(index=True)
    event_type: Mapped[str]
    value: Mapped[int]
    note: Mapped[str]
    evidence_url: Mapped[str | None]
    source: Mapped[str]
    occurred_on: Mapped[date]
    idempotency_key: Mapped[str | None]
    fingerprint: Mapped[str | None]


class SyncReceipt(Owned, Base):
    """Deduplicate a device command without retaining its private payload."""

    __tablename__ = "sync_receipts"
    __table_args__ = (UniqueConstraint("owner_id", "command_id"),)
    command_id: Mapped[str]
    fingerprint: Mapped[str]
    resource_id: Mapped[str]
    revision: Mapped[str]
