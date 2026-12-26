"""Prediction ORM model for over-by-over run bucket predictions and scoring."""

from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class Prediction(Base):
    __tablename__ = "predictions"
    __table_args__ = (
        UniqueConstraint(
            "match_id",
            "user_id",
            "cycle",
            "innings",
            "over_number",
            name="uq_predictions_user_match_cycle_inn_over",
        ),
        CheckConstraint("cycle >= 1", name="ck_predictions_cycle"),
        CheckConstraint("innings IN (1, 2)", name="ck_predictions_innings"),
        CheckConstraint("over_number >= 0", name="ck_predictions_over_number"),
        CheckConstraint(
            "bucket IN ('0-5', '6-10', '11+')",
            name="ck_predictions_bucket",
        ),
        CheckConstraint(
            "actual_bucket IS NULL OR actual_bucket IN ('0-5', '6-10', '11+')",
            name="ck_predictions_actual_bucket",
        ),
        CheckConstraint(
            "points_awarded IS NULL OR points_awarded IN (0, 3, 10)",
            name="ck_predictions_points_awarded",
        ),
        Index(
            "ix_predictions_match_cycle_inn_over",
            "match_id",
            "cycle",
            "innings",
            "over_number",
        ),
        Index("ix_predictions_match_user", "match_id", "user_id"),
        Index("ix_predictions_unscored", "match_id", "scored_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    match_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("matches.id", ondelete="CASCADE"),
        nullable=False,
    )
    user_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    cycle: Mapped[int] = mapped_column(Integer, nullable=False, default=1, server_default="1")
    innings: Mapped[int] = mapped_column(Integer, nullable=False)
    # 0-based over index matching Ball.over_number (API accepts 1-based `over`).
    over_number: Mapped[int] = mapped_column(Integer, nullable=False)
    bucket: Mapped[str] = mapped_column(String(10), nullable=False)

    actual_runs: Mapped[int | None] = mapped_column(Integer, nullable=True)
    actual_bucket: Mapped[str | None] = mapped_column(String(10), nullable=True)
    points_awarded: Mapped[int | None] = mapped_column(Integer, nullable=True)
    scored_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
