from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Query, Request, status

from src.api.deps import AdminUser, CatalogServiceDep, SyncServiceDep
from src.schemas.sync import SyncJobRead
from src.services.sync_service import run_sync_job

router = APIRouter(prefix="/sync", tags=["sync"])


@router.post(
    "/platforms/{platform_slug}",
    response_model=SyncJobRead,
    status_code=status.HTTP_202_ACCEPTED,
)
async def trigger_platform_sync(
    platform_slug: str,
    request: Request,
    background_tasks: BackgroundTasks,
    admin: AdminUser,
    catalog: CatalogServiceDep,
    sync: SyncServiceDep,
) -> SyncJobRead:
    """Queue a catalog sync from an external platform. Returns immediately (202)
    with a job you can poll at `GET /sync/jobs/{id}`."""
    platform = await catalog.get_platform_by_slug(platform_slug)
    job = await sync.create_job(platform, requested_by=admin)
    background_tasks.add_task(
        run_sync_job,
        job.id,
        request.app.state.session_factory,
        request.app.state.platform_client,
    )
    return SyncJobRead.model_validate(job)


@router.get("/jobs", response_model=list[SyncJobRead])
async def list_sync_jobs(
    _: AdminUser, sync: SyncServiceDep, limit: Annotated[int, Query(ge=1, le=100)] = 20
) -> list[SyncJobRead]:
    return [SyncJobRead.model_validate(j) for j in await sync.list_jobs(limit)]


@router.get("/jobs/{job_id}", response_model=SyncJobRead)
async def get_sync_job(job_id: int, _: AdminUser, sync: SyncServiceDep) -> SyncJobRead:
    return SyncJobRead.model_validate(await sync.get_job(job_id))
