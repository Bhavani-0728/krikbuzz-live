"""ORM model registry.

All SQLAlchemy models are imported here so Alembic autogenerate and
metadata creation discover every table via `Base.metadata`.
"""

from app.core.database import Base
from app.models.ball import Ball
from app.models.chat_message import ChatMessage
from app.models.match import Match, MatchStatus
from app.models.prediction import Prediction
from app.models.user import User, UserRole

__all__ = [
    "Base",
    "User",
    "UserRole",
    "Match",
    "MatchStatus",
    "Ball",
    "Prediction",
    "ChatMessage",
]
