"""ORM model registry.

Models will be imported here as they are added in Phase 2 so Alembic
autogenerate can discover all tables via `Base.metadata`.
"""

from app.core.database import Base

__all__ = ["Base"]
