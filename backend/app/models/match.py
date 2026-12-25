"""Match ORM model representing a cricket match and its current metadata."""

from datetime import datetime
from enum import Enum
from typing import TYPE_CHECKING, Any

from sqlalchemy import JSON, Boolean, CheckConstraint, DateTime, Index, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base

if TYPE_CHECKING:
    from app.models.ball import Ball


class MatchStatus(str, Enum):
    """Lifecycle states for a match."""

    UPCOMING = "UPCOMING"
    LIVE = "LIVE"
    INNINGS_BREAK = "INNINGS_BREAK"
    COMPLETED = "COMPLETED"


class Match(Base):
    __tablename__ = "matches"
    __table_args__ = (
        CheckConstraint(
            "status IN ('UPCOMING', 'LIVE', 'INNINGS_BREAK', 'COMPLETED')",
            name="ck_matches_status",
        ),
        CheckConstraint("current_innings IN (1, 2)", name="ck_matches_current_innings"),
        CheckConstraint("total_overs >= 1", name="ck_matches_total_overs"),
        Index("ix_matches_status", "status"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    team_a: Mapped[str] = mapped_column(String(100), nullable=False)
    team_b: Mapped[str] = mapped_column(String(100), nullable=False)
    batting_team: Mapped[str | None] = mapped_column(String(100), nullable=True)
    bowling_team: Mapped[str | None] = mapped_column(String(100), nullable=True)
    status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default=MatchStatus.UPCOMING.value,
        server_default=MatchStatus.UPCOMING.value,
    )
    current_innings: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=1,
        server_default="1",
    )
    total_overs: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=20,
        server_default="20",
    )
    target: Mapped[int | None] = mapped_column(Integer, nullable=True)
    is_simulated: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default="true",
    )
    metadata_json: Mapped[dict[str, Any]] = mapped_column(
        "metadata",
        JSON,
        nullable=False,
        default=dict,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )

    balls: Mapped[list["Ball"]] = relationship(
        "Ball",
        back_populates="match",
        order_by="Ball.seq.asc()",
        cascade="all, delete-orphan",
    )
