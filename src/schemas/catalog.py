"""Pydantic DTOs for genres, platforms and titles."""

import re
from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, field_validator, model_validator

from src.models.catalog import ContentType

_MAX_YEAR = date.today().year + 5
_SLUG_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")


def slugify(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")


class _StrictInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


# ---------- Genre ----------
class GenreCreate(_StrictInput):
    name: str = Field(min_length=2, max_length=50)


class GenreRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    slug: str


# ---------- Platform ----------
class PlatformCreate(_StrictInput):
    name: str = Field(min_length=2, max_length=80)
    slug: str | None = Field(default=None, max_length=80)
    website_url: HttpUrl | None = None

    @field_validator("slug")
    @classmethod
    def validate_slug(cls, value: str | None) -> str | None:
        if value is not None and not _SLUG_RE.match(value):
            raise ValueError("slug must be lowercase letters, digits and single hyphens")
        return value


class PlatformRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    slug: str
    website_url: str | None


# ---------- Title ----------
class _TitleFields(_StrictInput):
    name: str = Field(min_length=1, max_length=255)
    content_type: ContentType
    description: str | None = Field(default=None, max_length=5000)
    release_year: int = Field(ge=1888, le=_MAX_YEAR)
    rating: float | None = Field(default=None, ge=0, le=10)
    popularity: int = Field(default=0, ge=0)
    runtime_minutes: int | None = Field(default=None, gt=0, le=1000)
    seasons: int | None = Field(default=None, gt=0, le=100)
    genre_ids: list[int] = Field(default_factory=list, max_length=20)
    platform_ids: list[int] = Field(default_factory=list, max_length=50)

    @field_validator("genre_ids", "platform_ids")
    @classmethod
    def unique_ids(cls, value: list[int]) -> list[int]:
        if any(i <= 0 for i in value):
            raise ValueError("ids must be positive integers")
        return list(dict.fromkeys(value))


class TitleCreate(_TitleFields):
    @model_validator(mode="after")
    def check_type_specific_fields(self) -> "TitleCreate":
        if self.content_type is ContentType.MOVIE and self.seasons is not None:
            raise ValueError("a movie cannot have seasons")
        if self.content_type is ContentType.SHOW and self.runtime_minutes is not None:
            raise ValueError("use 'seasons' for shows, not 'runtime_minutes'")
        return self


class TitleUpdate(_StrictInput):
    """Partial update (PATCH semantics): only provided fields are changed."""

    name: str | None = Field(default=None, min_length=1, max_length=255)
    content_type: ContentType | None = None
    description: str | None = Field(default=None, max_length=5000)
    release_year: int | None = Field(default=None, ge=1888, le=_MAX_YEAR)
    rating: float | None = Field(default=None, ge=0, le=10)
    popularity: int | None = Field(default=None, ge=0)
    runtime_minutes: int | None = Field(default=None, gt=0, le=1000)
    seasons: int | None = Field(default=None, gt=0, le=100)
    genre_ids: list[int] | None = Field(default=None, max_length=20)
    platform_ids: list[int] | None = Field(default=None, max_length=50)

    @field_validator("genre_ids", "platform_ids")
    @classmethod
    def unique_ids(cls, value: list[int] | None) -> list[int] | None:
        if value is None:
            return None
        if any(i <= 0 for i in value):
            raise ValueError("ids must be positive integers")
        return list(dict.fromkeys(value))


class TitleRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    content_type: ContentType
    description: str | None
    release_year: int
    rating: float | None
    popularity: int
    runtime_minutes: int | None
    seasons: int | None
    genres: list[GenreRead]
    platforms: list[PlatformRead]
    created_at: datetime
    updated_at: datetime
