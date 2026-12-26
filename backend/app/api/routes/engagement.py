"""Predictions, leaderboard, and real-time moderated chat routes."""

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_role
from app.core.database import get_db
from app.models.ball import Ball
from app.models.chat_message import ChatMessage
from app.models.match import Match, MatchStatus
from app.models.prediction import Prediction
from app.models.user import User, UserRole
from app.schemas.engagement import (
    ChatCreateRequest,
    ChatHistoryResponse,
    ChatMessageResponse,
    LeaderboardEntry,
    LeaderboardResponse,
    PredictionCreateRequest,
    PredictionListResponse,
    PredictionResponse,
)
from app.services.event_hub import event_hub
from app.services.moderation import moderate_chat_message
from app.services.predictions import get_match_leaderboard
from app.services.rate_limiter import chat_rate_limiter

router = APIRouter(prefix="/matches", tags=["engagement"])

require_fan = require_role(UserRole.FAN)


def _to_prediction_response(pred: Prediction) -> PredictionResponse:
    return PredictionResponse(
        id=pred.id,
        match_id=pred.match_id,
        user_id=pred.user_id,
        cycle=pred.cycle,
        innings=pred.innings,
        over=pred.over_number + 1,  # 1-based over for API/UI
        over_number=pred.over_number,
        bucket=pred.bucket,  # type: ignore[arg-type]
        actual_runs=pred.actual_runs,
        actual_bucket=pred.actual_bucket,  # type: ignore[arg-type]
        points_awarded=pred.points_awarded,
        scored_at=pred.scored_at,
        created_at=pred.created_at,
    )


@router.post(
    "/{match_id}/predictions",
    response_model=PredictionResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_prediction(
    match_id: str,
    payload: PredictionCreateRequest,
    current_user: User = Depends(require_fan),
    db: Session = Depends(get_db),
) -> PredictionResponse:
    """Submit a prediction for an upcoming over before its first delivery is recorded."""
    match = db.get(Match, match_id)
    if match is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Match '{match_id}' not found",
        )

    if match.status == MatchStatus.COMPLETED.value:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Predictions are closed because this match has completed.",
        )

    if payload.over > match.total_overs:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Over must be between 1 and {match.total_overs} for this match.",
        )

    if payload.innings < match.current_innings:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Innings {payload.innings} has already concluded.",
        )

    meta = dict(match.metadata_json or {})
    cycle = int(meta.get("cycle", 1))
    cycle_start_seq = int(meta.get("cycle_start_seq", 1))
    over_number = payload.over - 1  # Convert 1-based API over to 0-based DB over_number

    # Lock predictions as soon as the first delivery of the target over exists in DB.
    first_ball_exists = db.execute(
        select(Ball.id)
        .where(
            Ball.match_id == match_id,
            Ball.seq >= cycle_start_seq,
            Ball.innings == payload.innings,
            Ball.over_number == over_number,
        )
        .limit(1)
    ).scalar_one_or_none()
    if first_ball_exists is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Predictions for innings {payload.innings}, over {payload.over} are locked.",
        )

    existing = db.execute(
        select(Prediction.id).where(
            Prediction.match_id == match_id,
            Prediction.user_id == current_user.id,
            Prediction.cycle == cycle,
            Prediction.innings == payload.innings,
            Prediction.over_number == over_number,
        )
    ).scalar_one_or_none()
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="You have already submitted a prediction for this over.",
        )

    pred = Prediction(
        match_id=match_id,
        user_id=current_user.id,
        cycle=cycle,
        innings=payload.innings,
        over_number=over_number,
        bucket=payload.bucket,
        created_at=datetime.now(timezone.utc),
    )
    db.add(pred)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="You have already submitted a prediction for this over.",
        ) from exc

    db.refresh(pred)
    return _to_prediction_response(pred)


@router.get("/{match_id}/predictions/me", response_model=PredictionListResponse)
def get_my_predictions(
    match_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PredictionListResponse:
    """Return the authenticated user's predictions for a match."""
    match = db.get(Match, match_id)
    if match is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Match '{match_id}' not found",
        )

    preds = (
        db.execute(
            select(Prediction)
            .where(Prediction.match_id == match_id, Prediction.user_id == current_user.id)
            .order_by(Prediction.created_at.desc())
        )
        .scalars()
        .all()
    )
    return PredictionListResponse(predictions=[_to_prediction_response(p) for p in preds])


@router.get("/{match_id}/leaderboard", response_model=LeaderboardResponse)
def read_leaderboard(
    match_id: str,
    db: Session = Depends(get_db),
) -> LeaderboardResponse:
    """Return ranked prediction leaderboard computed strictly from persisted predictions."""
    match = db.get(Match, match_id)
    if match is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Match '{match_id}' not found",
        )

    entries = get_match_leaderboard(db, match_id)
    return LeaderboardResponse(
        match_id=match_id,
        leaderboard=[LeaderboardEntry(**entry) for entry in entries],
    )


@router.get("/{match_id}/chat", response_model=ChatHistoryResponse)
def get_chat_history(
    match_id: str,
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
) -> ChatHistoryResponse:
    """Return recent persisted chat messages in chronological order."""
    match = db.get(Match, match_id)
    if match is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Match '{match_id}' not found",
        )

    rows = (
        db.execute(
            select(ChatMessage)
            .where(ChatMessage.match_id == match_id)
            .order_by(ChatMessage.id.desc())
            .limit(limit)
        )
        .scalars()
        .all()
    )
    rows.reverse()
    return ChatHistoryResponse(
        messages=[
            ChatMessageResponse(
                id=m.id,
                match_id=m.match_id,
                user_id=m.user_id,
                user_name=m.user_name,
                text=m.text,
                created_at=m.created_at,
            )
            for m in rows
        ]
    )


@router.post(
    "/{match_id}/chat",
    response_model=ChatMessageResponse,
    status_code=status.HTTP_201_CREATED,
)
async def post_chat_message(
    match_id: str,
    payload: ChatCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ChatMessageResponse:
    """Post a moderated, rate-limited chat message and broadcast it over WebSocket."""
    match = db.get(Match, match_id)
    if match is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Match '{match_id}' not found",
        )

    cleaned_text = payload.text.strip()
    if not cleaned_text:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Message cannot be empty.",
        )

    # Server-side sliding-window rate limit: 5 messages per 10 seconds per user.
    allowed, retry_after = chat_rate_limiter.check_and_record(current_user.id)
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Rate limit exceeded (max 5 messages per 10 seconds). Retry in {retry_after}s.",
            headers={"Retry-After": str(retry_after)},
        )

    # Run moderation strictly before persisting or broadcasting.
    mod_result = await moderate_chat_message(cleaned_text)
    if not mod_result.allowed:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=mod_result.reason or "Message violated community guidelines.",
        )

    now = datetime.now(timezone.utc)
    message = ChatMessage(
        match_id=match_id,
        user_id=current_user.id,
        user_name=current_user.name,
        text=cleaned_text,
        created_at=now,
    )
    db.add(message)
    db.commit()
    db.refresh(message)

    broadcast_payload = {
        "type": "chat",
        "id": message.id,
        "match_id": message.match_id,
        "user_id": message.user_id,
        "user_name": message.user_name,
        "text": message.text,
        "created_at": message.created_at.isoformat(),
    }
    await event_hub.publish(match_id, broadcast_payload)

    return ChatMessageResponse(
        id=message.id,
        match_id=message.match_id,
        user_id=message.user_id,
        user_name=message.user_name,
        text=message.text,
        created_at=message.created_at,
    )
