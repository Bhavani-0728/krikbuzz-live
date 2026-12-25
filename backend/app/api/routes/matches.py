"""Match listing, persisted ball retrieval, score summary, and admin simulation routes."""

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import require_admin
from app.core.config import get_settings
from app.core.database import get_db
from app.models.ball import Ball
from app.models.match import Match
from app.models.user import User
from app.schemas.match import BallListResponse, BallResponse, MatchListResponse, MatchResponse
from app.services.scoring import compute_match_summary
from app.services.simulator import simulator_manager

router = APIRouter(prefix="/matches", tags=["matches"])


class SimulateRequest(BaseModel):
    action: Literal["step", "start", "stop"] = "step"


@router.get("", response_model=MatchListResponse)
def list_matches(db: Session = Depends(get_db)) -> MatchListResponse:
    """Return all matches stored in the database."""
    matches = db.execute(select(Match).order_by(Match.created_at.asc())).scalars().all()
    return MatchListResponse(matches=[MatchResponse.model_validate(m) for m in matches])


@router.get("/{match_id}/score")
def get_match_score(match_id: str, db: Session = Depends(get_db)) -> dict:
    """Return live score summary computed strictly from persisted delivery rows."""
    match = db.get(Match, match_id)
    if match is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Match '{match_id}' not found",
        )
    balls = db.execute(
        select(Ball).where(Ball.match_id == match_id).order_by(Ball.seq.asc())
    ).scalars().all()
    meta = dict(match.metadata_json or {})
    cycle_start_seq = int(meta.get("cycle_start_seq", 1))
    summary = compute_match_summary(
        list(balls),
        current_innings=match.current_innings,
        total_overs=match.total_overs,
        target=match.target,
        cycle_start_seq=cycle_start_seq,
    )
    return {
        "match_id": match.id,
        "title": match.title,
        "status": match.status,
        "team_a": match.team_a,
        "team_b": match.team_b,
        "batting_team": match.batting_team,
        "bowling_team": match.bowling_team,
        "is_simulated": match.is_simulated,
        "simulator_running": simulator_manager.is_running(match_id),
        "cycle": int(meta.get("cycle", 1)),
        "cycle_start_seq": cycle_start_seq,
        **summary,
    }


@router.get("/{match_id}/balls", response_model=BallListResponse)
def get_match_balls(
    match_id: str,
    since: int = Query(
        default=0,
        ge=0,
        description="Return deliveries with seq strictly greater than this value.",
    ),
    db: Session = Depends(get_db),
) -> BallListResponse:
    """Return persisted deliveries for a match in ascending sequence order."""
    match = db.get(Match, match_id)
    if match is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Match '{match_id}' not found",
        )

    stmt = (
        select(Ball)
        .where(Ball.match_id == match_id, Ball.seq > since)
        .order_by(Ball.seq.asc())
    )
    balls = db.execute(stmt).scalars().all()
    return BallListResponse(balls=[BallResponse.model_validate(b) for b in balls])


@router.post("/{match_id}/simulate")
async def simulate_match(
    match_id: str,
    body: SimulateRequest | None = None,
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict:
    """ADMIN-only endpoint to trigger one delivery or start/stop the continuous simulator."""
    match = db.get(Match, match_id)
    if match is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Match '{match_id}' not found",
        )

    action = body.action if body is not None else "step"
    settings = get_settings()

    if action == "start":
        started = await simulator_manager.start(
            match_id, interval_seconds=settings.demo_ball_interval_seconds
        )
        return {
            "match_id": match_id,
            "action": "start",
            "started": started,
            "simulator_running": simulator_manager.is_running(match_id),
        }

    if action == "stop":
        stopped = await simulator_manager.stop(match_id)
        return {
            "match_id": match_id,
            "action": "stop",
            "stopped": stopped,
            "simulator_running": simulator_manager.is_running(match_id),
        }

    ball_payload = await simulator_manager.step_once(match_id)
    return {
        "match_id": match_id,
        "action": "step",
        "ball": ball_payload,
        "simulator_running": simulator_manager.is_running(match_id),
    }
