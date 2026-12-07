from datetime import datetime, timezone

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .database import Base


class Scan(Base):
    __tablename__ = "scans"

    scan_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    submitted_url: Mapped[str] = mapped_column(String(2048))
    scan_date: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(timezone.utc))
    total_links: Mapped[int] = mapped_column(Integer, default=0)
    working_count: Mapped[int] = mapped_column(Integer, default=0)
    redirected_count: Mapped[int] = mapped_column(Integer, default=0)
    broken_count: Mapped[int] = mapped_column(Integer, default=0)
    inaccessible_count: Mapped[int] = mapped_column(Integer, default=0)
    unknown_count: Mapped[int] = mapped_column(Integer, default=0)
    results: Mapped[list["LinkResult"]] = relationship(back_populates="scan", cascade="all, delete-orphan", passive_deletes=True)


class LinkResult(Base):
    __tablename__ = "link_results"

    result_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    scan_id: Mapped[int] = mapped_column(ForeignKey("scans.scan_id", ondelete="CASCADE"), index=True)
    url: Mapped[str] = mapped_column(String(4096))
    link_type: Mapped[str] = mapped_column(String(16))
    http_status: Mapped[int | None] = mapped_column(Integer, nullable=True)
    classification: Mapped[str] = mapped_column(String(20))
    final_url: Mapped[str | None] = mapped_column(String(4096), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    scan: Mapped[Scan] = relationship(back_populates="results")
