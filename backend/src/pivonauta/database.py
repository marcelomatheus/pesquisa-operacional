"""SQLAlchemy storage for user-owned models; production uses an existing PostgreSQL server."""
from __future__ import annotations

import os
import uuid
from datetime import datetime, timezone
from functools import lru_cache

from sqlalchemy import JSON, DateTime, ForeignKey, Index, Integer, String, UniqueConstraint, create_engine
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, relationship

def utcnow() -> datetime:
    return datetime.now(timezone.utc)

def new_uuid() -> str:
    return str(uuid.uuid4())

class Base(DeclarativeBase):
    pass

class UserRecord(Base):
    __tablename__ = "pivonauta_users"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    issuer: Mapped[str] = mapped_column(String(255), nullable=False)
    subject: Mapped[str] = mapped_column(String(255), nullable=False)
    email: Mapped[str | None] = mapped_column(String(320), nullable=True, unique=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False, default="Usuário")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    __table_args__ = (UniqueConstraint("issuer", "subject", name="uq_pivonauta_identity"),)

class ModelRecord(Base):
    __tablename__ = "pivonauta_models"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    owner_id: Mapped[str] = mapped_column(ForeignKey("pivonauta_users.id"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    sense: Mapped[str] = mapped_column(String(3), nullable=False)
    schema_version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    payload: Mapped[dict] = mapped_column(JSON().with_variant(JSONB, "postgresql"), nullable=False)
    revision: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    source_id: Mapped[str | None] = mapped_column(String(120), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    __table_args__ = (
        UniqueConstraint("owner_id", "source_id", name="uq_pivonauta_source"),
        Index("ix_pivonauta_models_listing", "owner_id", "updated_at"),
    )

class ShareRecord(Base):
    __tablename__ = "pivonauta_model_shares"
    model_id: Mapped[str] = mapped_column(ForeignKey("pivonauta_models.id", ondelete="CASCADE"), primary_key=True)
    recipient_id: Mapped[str] = mapped_column(ForeignKey("pivonauta_users.id"), primary_key=True)
    permission: Mapped[str] = mapped_column(String(8), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    __table_args__ = (Index("ix_pivonauta_shares_recipient", "recipient_id"),)

@lru_cache(maxsize=2)
def engine():
    url = os.getenv("DATABASE_URL")
    if not url:
        raise RuntimeError("DATABASE_URL is required for cloud library")
    options = {"pool_pre_ping": True}
    if url.startswith("postgresql"):
        options.update(pool_size=3, max_overflow=2, pool_timeout=5, connect_args={"connect_timeout": 4})
    return create_engine(url, **options)

def db_session():
    with Session(engine()) as session:
        yield session
