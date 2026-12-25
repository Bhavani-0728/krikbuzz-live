"""Ball ORM model representing a single persisted, sequence-numbered delivery."""

from datetime import datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base

if TYPE_CHECKING:
    from app.models.match import Match


class Ball(Base):
    __tablename__ = "balls"
    __table_args__ = (
        UniqueConstraint("match_id", "seq", name="uq_balls_match_seq"),
        CheckConstraint("innings IN (1, 2)", name="ck_balls_innings"),
        CheckConstraint("over_number >= 0", name="ck_balls_over_number"),
        CheckConstraint("ball_number >= 1", name="ck_balls_ball_number"),
        CheckConstraint("seq >= 1", name="ck_balls_seq"),
        CheckConstraint("runs >= 0", name="ck_balls_runs"),
        CheckConstraint("extras >= 0", name="ck_balls_extras"),
        CheckConstraint("total_runs >= 0", name="ck_balls_total_runs"),
        Index("ix_balls_match_seq", "match_id", "seq"),
        Index("ix_balls_match_innings_over", "match_id", "innings", "over_number"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    match_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("matches.id", ondelete="CASCADE"),
        nullable=False,
    )
    innings: Mapped[int] = mapped_column(Integer, nullable=False)
    over_number: Mapped[int] = mapped_column(Integer, nullable=False)
    ball_number: Mapped[int] = mapped_column(Integer, nullable=False)
    seq: Mapped[int] = mapped_column(Integer, nullable=False)

    batter: Mapped[str] = mapped_column(String(120), nullable=False, default="", server_default="")
    bowler: Mapped[str] = mapped_column(String(120), nullable=False, default="", server_default="")

    runs: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    extras: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    extra_type: Mapped[str | None] = mapped_column(String(20), nullable=True)
    total_runs: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    is_legal: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default="true",
    )

    is_wicket: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default="false",
    )
    wicket_info: Mapped[dict[str, Any] | None] = mapped_column("wickets", JSON, nullable=True)

    commentary: Mapped[str | None] = mapped_column(Text, nullable=True)
    commentary_source: Mapped[str | None] = mapped_column(String(20), nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    match: Mapped["Match"] = relationship("Match", back_populates="balls")
