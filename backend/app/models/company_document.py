from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import CheckConstraint, DateTime, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from backend.app.database import Base


class CompanyDocument(Base):
    __tablename__ = "company_documents"
    __table_args__ = (
        UniqueConstraint("normalized_name", name="uq_company_documents_normalized_name"),
        UniqueConstraint("file_key", name="uq_company_documents_file_key"),
        CheckConstraint(
            "visibility IN ('company', 'management', 'admin')",
            name="ck_company_documents_visibility",
        ),
        CheckConstraint(
            "status IN ('processing', 'completed', 'failed')",
            name="ck_company_documents_status_allowed",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    document_name: Mapped[str] = mapped_column(String(255), nullable=False)
    normalized_name: Mapped[str] = mapped_column(String(255), nullable=False)
    file_key: Mapped[str | None] = mapped_column(String(80), nullable=True)
    media_type: Mapped[str] = mapped_column(String(120), nullable=False)
    file_size: Mapped[int | None] = mapped_column(Integer, nullable=True)
    sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="processing")
    visibility: Mapped[str | None] = mapped_column(String(16), nullable=True)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    uploaded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )


class KnowledgeIndexGeneration(Base):
    __tablename__ = "knowledge_index_generation"
    __table_args__ = (
        CheckConstraint("id = 1", name="ck_knowledge_index_singleton"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    snapshot_name: Mapped[str] = mapped_column(String(80), nullable=False)
