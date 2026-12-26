"""Pydantic schemas for predictions, leaderboard, and chat messages."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

PredictionBucket = Literal["0-5", "6-10", "11+"]


class PredictionCreateRequest(BaseModel):
    """Exact Accio contract: {"innings": 1, "over": 5, "bucket": "6-10"}."""

    innings: int = Field(..., ge=1, le=2)
    over: int = Field(..., ge=1, le=50, description="1-based over number (e.g. 1..20 for T20).")
    bucket: PredictionBucket


class PredictionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    match_id: str
    user_id: int
    cycle: int
    innings: int
    over: int
    over_number: int
    bucket: PredictionBucket
    actual_runs: int | None = None
    actual_bucket: PredictionBucket | None = None
    points_awarded: int | None = None
    scored_at: datetime | None = None
    created_at: datetime


class PredictionListResponse(BaseModel):
    predictions: list[PredictionResponse]


class LeaderboardEntry(BaseModel):
    rank: int
    user_id: int
    username: str
    name: str
    total_points: int
    correct_predictions: int
    adjacent_predictions: int
    scored_predictions: int
    total_predictions: int


class LeaderboardResponse(BaseModel):
    match_id: str
    leaderboard: list[LeaderboardEntry]


class ChatCreateRequest(BaseModel):
    """Exact Accio contract: {"text": "Great six!"}."""

    text: str = Field(..., min_length=1, max_length=500)


class ChatMessageResponse(BaseModel):
    id: int
    match_id: str
    user_id: int
    user_name: str
    text: str
    created_at: datetime


class ChatHistoryResponse(BaseModel):
    messages: list[ChatMessageResponse]
