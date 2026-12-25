"""ORM model registry.

All SQLAlchemy models are imported here so Alembic autogenerate and
metadata creation discover every table via `Base.metadata`.

Future phases will add Prediction, ChatMessage, and related models
referencing `users.id` and `matches.id`.
"""

from app.core.database import Base
from app.models.ball import Ball
from app.models.match import Match, MatchStatus
from app.models.user import User, UserRole

__all__ = ["Base", "User", "UserRole", "Match", "MatchStatus", "Ball"]
