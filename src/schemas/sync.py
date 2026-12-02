from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from src.models.catalog import ContentType
from src.models.sync_job import SyncStatus


class SyncJobRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    platform_slug: str
    status: SyncStatus
    titles_created: int
    titles_updated: int
    error: str | None
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None


class ExternalTitle(BaseModel):
    """Shape of a title as returned by an (external / mock) OTT platform API.
    Validated before it is allowed anywhere near the database."""

    model_config = ConfigDict(extra="ignore", str_strip_whitespace=True)

    external_id: str = Field(min_length=1, max_length=100)
    name: str = Field(min_length=1, max_length=255)
    content_type: ContentType
    description: str | None = Field(default=None, max_length=5000)
    release_year: int = Field(ge=1888, le=2100)
    rating: float | None = Field(default=None, ge=0, le=10)
    popularity: int = Field(default=0, ge=0)
    runtime_minutes: int | None = Field(default=None, gt=0)
    seasons: int | None = Field(default=None, gt=0)
    genres: list[str] = Field(default_factory=list)
