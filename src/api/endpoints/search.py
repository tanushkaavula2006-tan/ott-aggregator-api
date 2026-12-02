from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, Response, status
from pydantic import ValidationError

from src.api.deps import CurrentUser, SearchServiceDep
from src.models.catalog import ContentType
from src.schemas.search import SearchParams, SearchResponse, SortField, SortOrder

router = APIRouter(prefix="/search", tags=["search"])


@router.get("", response_model=SearchResponse)
async def search_titles(
    response: Response,
    _: CurrentUser,
    search: SearchServiceDep,
    q: Annotated[str | None, Query(min_length=1, max_length=100)] = None,
    genre: Annotated[list[str] | None, Query(description="Genre slug; repeat for OR")] = None,
    platform: Annotated[list[str] | None, Query(description="Platform slug; repeat for OR")] = None,
    content_type: ContentType | None = None,
    year_from: Annotated[int | None, Query(ge=1888, le=2100)] = None,
    year_to: Annotated[int | None, Query(ge=1888, le=2100)] = None,
    min_rating: Annotated[float | None, Query(ge=0, le=10)] = None,
    sort_by: SortField = SortField.POPULARITY,
    order: SortOrder = SortOrder.DESC,
    page: Annotated[int, Query(ge=1)] = 1,
    size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> SearchResponse:
    """Filter by genre, release year, platform and type simultaneously.

    Example: `/search?genre=action&genre=thriller&platform=netflix&year_from=2015&year_to=2024`
    """
    try:
        params = SearchParams(
            q=q,
            genres=tuple(g.lower() for g in genre or []),
            platforms=tuple(p.lower() for p in platform or []),
            content_type=content_type,
            year_from=year_from,
            year_to=year_to,
            min_rating=min_rating,
            sort_by=sort_by,
            order=order,
            page=page,
            size=size,
        )
    except ValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=exc.errors(include_url=False, include_context=False),
        ) from exc
    result = await search.search(params)
    response.headers["X-Cache"] = "HIT" if result.cached else "MISS"
    return result


@router.get("/top", response_model=SearchResponse)
async def top_titles(
    response: Response,
    _: CurrentUser,
    search: SearchServiceDep,
    genre: str | None = None,
    content_type: ContentType | None = None,
    limit: Annotated[int, Query(ge=1, le=50)] = 10,
) -> SearchResponse:
    """Popular lists such as *Top 10 Action Movies*.

    Example: `/search/top?genre=action&content_type=movie`
    """
    result = await search.top(
        genre=genre.lower() if genre else None, content_type=content_type, limit=limit
    )
    response.headers["X-Cache"] = "HIT" if result.cached else "MISS"
    return result
