"""Prediction bucket classification, scoring, and leaderboard aggregation."""

from datetime import datetime, timezone
from typing import Any

from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from app.models.ball import Ball
from app.models.prediction import Prediction
from app.models.user import User

BUCKETS: tuple[str, ...] = ("0-5", "6-10", "11+")
BUCKET_INDEX: dict[str, int] = {bucket: idx for idx, bucket in enumerate(BUCKETS)}


def classify_runs_bucket(runs: int) -> str:
    """Map an over's total runs into one of the three prediction buckets."""
    if runs <= 5:
        return "0-5"
    if runs <= 10:
        return "6-10"
    return "11+"


def calculate_prediction_points(predicted_bucket: str, actual_bucket: str) -> int:
    """Award 10 for exact match, 3 for adjacent bucket, 0 otherwise."""
    pred_idx = BUCKET_INDEX[predicted_bucket]
    actual_idx = BUCKET_INDEX[actual_bucket]
    distance = abs(pred_idx - actual_idx)
    if distance == 0:
        return 10
    if distance == 1:
        return 3
    return 0


def score_completed_over(
    db: Session,
    match_id: str,
    cycle: int,
    innings: int,
    over_number: int,
    cycle_start_seq: int,
) -> dict[str, Any] | None:
    """Score all unscored predictions for a completed over inside the caller's transaction.

    Guarantees:
    - Never scores incomplete overs (verifies 6 legal deliveries exist).
    - Scores each prediction strictly once (`scored_at IS NULL`).
    - Returns a broadcast payload if one or more predictions were scored, else None.
    """
    over_stats = db.execute(
        select(
            func.coalesce(func.sum(Ball.total_runs), 0),
            func.coalesce(func.sum(case((Ball.is_legal.is_(True), 1), else_=0)), 0),
        ).where(
            Ball.match_id == match_id,
            Ball.seq >= cycle_start_seq,
            Ball.innings == innings,
            Ball.over_number == over_number,
        )
    ).one()

    actual_runs = int(over_stats[0])
    legal_balls = int(over_stats[1])
    if legal_balls < 6:
        return None

    unscored = (
        db.execute(
            select(Prediction).where(
                Prediction.match_id == match_id,
                Prediction.cycle == cycle,
                Prediction.innings == innings,
                Prediction.over_number == over_number,
                Prediction.scored_at.is_(None),
            )
        )
        .scalars()
        .all()
    )
    if not unscored:
        return None

    actual_bucket = classify_runs_bucket(actual_runs)
    scored_at = datetime.now(timezone.utc)

    for pred in unscored:
        pred.actual_runs = actual_runs
        pred.actual_bucket = actual_bucket
        pred.points_awarded = calculate_prediction_points(pred.bucket, actual_bucket)
        pred.scored_at = scored_at

    return {
        "type": "predictions_scored",
        "match_id": match_id,
        "cycle": cycle,
        "innings": innings,
        "over": over_number + 1,  # 1-based matching API/UI
        "actual_runs": actual_runs,
        "actual_bucket": actual_bucket,
        "scored_count": len(unscored),
    }


def get_match_leaderboard(db: Session, match_id: str) -> list[dict[str, Any]]:
    """Return ranked prediction standings computed strictly from persisted rows.

    Tie-breaking rule (consistent & deterministic):
    1. total_points DESC
    2. exact_predictions DESC
    3. scored_predictions DESC
    4. user_name ASC
    5. user_id ASC
    """
    rows = db.execute(
        select(
            User.id.label("user_id"),
            User.name.label("name"),
            func.coalesce(func.sum(Prediction.points_awarded), 0).label("total_points"),
            func.count(Prediction.id).label("total_predictions"),
            func.coalesce(
                func.sum(case((Prediction.scored_at.is_not(None), 1), else_=0)), 0
            ).label("scored_predictions"),
            func.coalesce(
                func.sum(case((Prediction.points_awarded == 10, 1), else_=0)), 0
            ).label("correct_predictions"),
            func.coalesce(
                func.sum(case((Prediction.points_awarded == 3, 1), else_=0)), 0
            ).label("adjacent_predictions"),
        )
        .join(Prediction, Prediction.user_id == User.id)
        .where(Prediction.match_id == match_id)
        .group_by(User.id, User.name)
        .order_by(
            func.coalesce(func.sum(Prediction.points_awarded), 0).desc(),
            func.coalesce(
                func.sum(case((Prediction.points_awarded == 10, 1), else_=0)), 0
            ).desc(),
            func.coalesce(
                func.sum(case((Prediction.scored_at.is_not(None), 1), else_=0)), 0
            ).desc(),
            User.name.asc(),
            User.id.asc(),
        )
    ).all()

    leaderboard: list[dict[str, Any]] = []
    for idx, row in enumerate(rows, start=1):
        leaderboard.append(
            {
                "rank": idx,
                "user_id": int(row.user_id),
                "username": row.name,
                "name": row.name,
                "total_points": int(row.total_points),
                "correct_predictions": int(row.correct_predictions),
                "adjacent_predictions": int(row.adjacent_predictions),
                "scored_predictions": int(row.scored_predictions),
                "total_predictions": int(row.total_predictions),
            }
        )
    return leaderboard
