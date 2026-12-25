"""Pydantic schemas for match metadata and ball-by-ball delivery responses."""

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class MatchResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True, populate_by_name=True)

    id: str
    title: str
    team_a: str
    team_b: str
    batting_team: str | None = None
    bowling_team: str | None = None
    status: str
    current_innings: int
    total_overs: int
    target: int | None = None
    is_simulated: bool
    metadata: dict[str, Any] = Field(alias="metadata_json")
    created_at: datetime
    updated_at: datetime


class MatchListResponse(BaseModel):
    matches: list[MatchResponse]


class BallResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True, populate_by_name=True)

    id: int
    match_id: str
    innings: int
    over_number: int
    ball_number: int
    seq: int
    batter: str
    bowler: str
    runs: int
    extras: int
    extra_type: str | None = None
    total_runs: int
    is_legal: bool
    is_wicket: bool
    wickets: dict[str, Any] | None = Field(default=None, alias="wicket_info")
    commentary: str | None = None
    commentary_source: str | None = None
    created_at: datetime


class BallListResponse(BaseModel):
    """Exact Accio contract shape: {"balls": [...]}."""

    balls: list[BallResponse]
