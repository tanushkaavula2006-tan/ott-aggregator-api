from fastapi import APIRouter, status

from src.api.deps import AdminUser, CatalogServiceDep
from src.schemas.catalog import PlatformCreate, PlatformRead

router = APIRouter(prefix="/platforms", tags=["platforms"])


@router.get("", response_model=list[PlatformRead])
async def list_platforms(catalog: CatalogServiceDep) -> list[PlatformRead]:
    return [PlatformRead.model_validate(p) for p in await catalog.list_platforms()]


@router.post("", response_model=PlatformRead, status_code=status.HTTP_201_CREATED)
async def create_platform(
    payload: PlatformCreate, _: AdminUser, catalog: CatalogServiceDep
) -> PlatformRead:
    return PlatformRead.model_validate(await catalog.create_platform(payload))
