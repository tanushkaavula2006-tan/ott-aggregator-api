from fastapi import APIRouter
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from src.api.deps import DbSession
from src.schemas.common import HealthStatus
from src.services.cache_service import CacheService

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthStatus)
async def health(session: DbSession) -> HealthStatus:
    try:
        await session.execute(text("SELECT 1"))
        db = "ok"
    except SQLAlchemyError:
        db = "unavailable"
    cache = "ok" if await CacheService().ping() else "unavailable"
    return HealthStatus(status="ok" if db == "ok" else "degraded", database=db, cache=cache)
