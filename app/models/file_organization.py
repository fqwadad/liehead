from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class FileOrganizationBatch(Base):
    __tablename__ = "file_organization_batches"

    id: Mapped[int] = mapped_column(primary_key=True)
    source_dir: Mapped[str] = mapped_column(String(800), nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="applied", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now, nullable=False)
    undone_at: Mapped[datetime | None] = mapped_column(DateTime)


class FileOrganizationMove(Base):
    __tablename__ = "file_organization_moves"

    id: Mapped[int] = mapped_column(primary_key=True)
    batch_id: Mapped[int] = mapped_column(ForeignKey("file_organization_batches.id"), nullable=False, index=True)
    source_path: Mapped[str] = mapped_column(String(1200), nullable=False)
    target_path: Mapped[str] = mapped_column(String(1200), nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
