"""SearchService: multi-filter catalog search with Redis read-through caching.

Query design for the <150 ms target:
* genre/platform filters use EXISTS sub-queries on indexed association tables
  (no row multiplication, so no DISTINCT and an accurate COUNT);
* relationships are fetched with selectinload -> 3 queries total, never N+1;
* results are cached per canonical parameter set and per catalog version.
"""

import math
from typing import Any

from sqlalchemy import Select, and_, exists, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.models.catalog import ContentType, Genre, Platform, Title, title_genres, title_platforms
from src.schemas.catalog import TitleRead
from src.schemas.search import SearchParams, SearchResponse, SortField, SortOrder
from src.services.cache_service import CacheService
from src.services.catalog_service import TITLE_LOAD_OPTIONS

_SORT_COLUMNS = {
    SortField.POPULARITY: Title.popularity,
    SortField.RATING: Title.rating,
    SortField.RELEASE_YEAR: Title.release_year,
    SortField.NAME: Title.name,
}


class SearchService:
    def __init__(self, session: AsyncSession, cache: CacheService | None = None) -> None:
        self.session = session
        self.cache = cache or CacheService()

    async def search(self, params: SearchParams) -> SearchResponse:
        key = await self.cache.build_key("search", params.cache_key_parts())
        cached = await self.cache.get_json(key)
        if cached is not None:
            return SearchResponse.model_validate({**cached, "cached": True})

        response = await self._search_db(params)
        await self.cache.set_json(key, response.model_dump(mode="json", exclude={"cached"}))
        return response

    async def top(
        self, *, genre: str | None, content_type: ContentType | None, limit: int
    ) -> SearchResponse:
        """'Top N' lists, e.g. Top 10 Action Movies, ranked by popularity."""
        params = SearchParams(
            genres=(genre,) if genre else (),
            content_type=content_type,
            sort_by=SortField.POPULARITY,
            order=SortOrder.DESC,
            page=1,
            size=limit,
        )
        return await self.search(params)

    # ------------------------------------------------------------------ query
    def _apply_filters(self, stmt: Select[Any], params: SearchParams) -> Select[Any]:
        conditions = []
        if params.q:
            conditions.append(func.lower(Title.name).contains(params.q.lower()))
        if params.content_type:
            conditions.append(Title.content_type == params.content_type)
        if params.year_from is not None:
            conditions.append(Title.release_year >= params.year_from)
        if params.year_to is not None:
            conditions.append(Title.release_year <= params.year_to)
        if params.min_rating is not None:
            conditions.append(Title.rating >= params.min_rating)
        if params.genres:
            conditions.append(
                exists()
                .where(title_genres.c.title_id == Title.id)
                .where(title_genres.c.genre_id == Genre.id)
                .where(Genre.slug.in_(params.genres))
            )
        if params.platforms:
            conditions.append(
                exists()
                .where(title_platforms.c.title_id == Title.id)
                .where(title_platforms.c.platform_id == Platform.id)
                .where(Platform.slug.in_(params.platforms))
            )
        return stmt.where(and_(*conditions)) if conditions else stmt

    async def _search_db(self, params: SearchParams) -> SearchResponse:
        count_stmt = self._apply_filters(select(func.count(Title.id)), params)
        total = await self.session.scalar(count_stmt) or 0

        sort_col = _SORT_COLUMNS[params.sort_by]
        ordering = sort_col.desc() if params.order is SortOrder.DESC else sort_col.asc()
        stmt = (
            self._apply_filters(select(Title), params)
            .options(*TITLE_LOAD_OPTIONS)
            .order_by(ordering.nulls_last(), Title.id)
            .offset((params.page - 1) * params.size)
            .limit(params.size)
        )
        titles = (await self.session.execute(stmt)).scalars().all()
        return SearchResponse(
            items=[TitleRead.model_validate(t) for t in titles],
            total=total,
            page=params.page,
            size=params.size,
            pages=math.ceil(total / params.size) if total else 0,
        )
