from fastapi import APIRouter, Response, status

from src.api.deps import AdminUser, CatalogServiceDep
from src.schemas.catalog import GenreCreate, GenreRead

router = APIRouter(prefix="/genres", tags=["genres"])


@router.get("", response_model=list[GenreRead])
async def list_genres(catalog: CatalogServiceDep) -> list[GenreRead]:
    return [GenreRead.model_validate(g) for g in await catalog.list_genres()]


@router.post("", response_model=GenreRead, status_code=status.HTTP_201_CREATED)
async def create_genre(payload: GenreCreate, _: AdminUser, catalog: CatalogServiceDep) -> GenreRead:
    return GenreRead.model_validate(await catalog.create_genre(payload))


@router.delete("/{genre_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_genre(genre_id: int, _: AdminUser, catalog: CatalogServiceDep) -> Response:
    await catalog.delete_genre(genre_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
