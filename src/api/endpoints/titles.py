import math
from typing import Annotated

from fastapi import APIRouter, Query, Response, status

from src.api.deps import AdminUser, CatalogServiceDep, CurrentUser
from src.schemas.catalog import TitleCreate, TitleRead, TitleUpdate
from src.schemas.search import Page

router = APIRouter(prefix="/titles", tags=["titles"])


@router.get("", response_model=Page[TitleRead])
async def list_titles(
    _: CurrentUser,
    catalog: CatalogServiceDep,
    page: Annotated[int, Query(ge=1)] = 1,
    size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> Page[TitleRead]:
    titles, total = await catalog.list_titles(offset=(page - 1) * size, limit=size)
    return Page[TitleRead](
        items=[TitleRead.model_validate(t) for t in titles],
        total=total,
        page=page,
        size=size,
        pages=math.ceil(total / size) if total else 0,
    )


@router.get("/{title_id}", response_model=TitleRead)
async def get_title(title_id: int, _: CurrentUser, catalog: CatalogServiceDep) -> TitleRead:
    return TitleRead.model_validate(await catalog.get_title(title_id))


@router.post("", response_model=TitleRead, status_code=status.HTTP_201_CREATED)
async def create_title(payload: TitleCreate, _: AdminUser, catalog: CatalogServiceDep) -> TitleRead:
    return TitleRead.model_validate(await catalog.create_title(payload))


@router.patch("/{title_id}", response_model=TitleRead)
async def update_title(
    title_id: int, payload: TitleUpdate, _: AdminUser, catalog: CatalogServiceDep
) -> TitleRead:
    return TitleRead.model_validate(await catalog.update_title(title_id, payload))


@router.delete("/{title_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_title(title_id: int, _: AdminUser, catalog: CatalogServiceDep) -> Response:
    await catalog.delete_title(title_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
