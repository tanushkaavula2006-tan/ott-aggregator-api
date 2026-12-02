"""Import every model so Base.metadata is complete (needed by Alembic)."""

from src.models.base import Base
from src.models.catalog import ContentType, Genre, Platform, Title, title_genres, title_platforms
from src.models.sync_job import SyncJob, SyncStatus
from src.models.user import User

__all__ = [
    "Base",
    "ContentType",
    "Genre",
    "Platform",
    "SyncJob",
    "SyncStatus",
    "Title",
    "User",
    "title_genres",
    "title_platforms",
]
