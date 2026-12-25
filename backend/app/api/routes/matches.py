"""Match listing and persisted ball retrieval routes."""

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models.ball import Ball
from app.models.match import Match
from app.schemas.match import BallListResponse, BallResponse, MatchListResponse, MatchResponse

router = APIRouter(prefix="/matches", tags=["matches"])


@router.get("", response_model=MatchListResponse)
def list_matches(db: Session = Depends(get_db)) -> MatchListResponse:
    """Return all matches stored in the database."""
    matches = db.execute(select(Match).order_by(Match.created_at.asc())).scalars().all()
    return MatchListResponse(matches=[MatchResponse.model_validate(m) for m in matches])


@router.get("/{match_id}/balls", response_model=BallListResponse)
def get_match_balls(
    match_id: str,
    since: int = Query(default=0, ge=0, description="Return deliveries with seq strictly greater than this value."),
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
