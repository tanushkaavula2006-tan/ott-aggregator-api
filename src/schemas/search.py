from enum import Enum
from typing import Generic, TypeVar

from pydantic import BaseModel, ConfigDict, Field, model_validator

from src.models.catalog import ContentType
from src.schemas.catalog import TitleRead

T = TypeVar("T")


class SortField(str, Enum):
    POPULARITY = "popularity"
    RATING = "rating"
    RELEASE_YEAR = "release_year"
    NAME = "name"


class SortOrder(str, Enum):
    ASC = "asc"
    DESC = "desc"


class SearchParams(BaseModel):
    """Normalised search filters. All filters are combined with AND;
    multiple genres/platforms within one filter are combined with OR."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    q: str | None = Field(default=None, min_length=1, max_length=100)
    genres: tuple[str, ...] = ()
    platforms: tuple[str, ...] = ()
    content_type: ContentType | None = None
    year_from: int | None = Field(default=None, ge=1888, le=2100)
    year_to: int | None = Field(default=None, ge=1888, le=2100)
    min_rating: float | None = Field(default=None, ge=0, le=10)
    sort_by: SortField = SortField.POPULARITY
    order: SortOrder = SortOrder.DESC
    page: int = Field(default=1, ge=1)
    size: int = Field(default=20, ge=1, le=100)

    @model_validator(mode="after")
    def check_year_range(self) -> "SearchParams":
        if self.year_from and self.year_to and self.year_from > self.year_to:
            raise ValueError("year_from must be <= year_to")
        return self

    def cache_key_parts(self) -> dict[str, object]:
        data = self.model_dump(mode="json")
        # Order-insensitive filters -> canonical cache key.
        data["genres"] = sorted(self.genres)
        data["platforms"] = sorted(self.platforms)
        if data["q"]:
            data["q"] = data["q"].lower()
        return data


class Page(BaseModel, Generic[T]):
    items: list[T]
    total: int
    page: int
    size: int
    pages: int


class SearchResponse(Page[TitleRead]):
    cached: bool = False
