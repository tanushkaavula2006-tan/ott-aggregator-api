"""SyncService: imports titles from an OTT platform in the background.

Flow: the API creates a PENDING SyncJob and returns 202 immediately; FastAPI's
BackgroundTasks then calls `run_sync_job`, which opens its *own* DB session
(the request session is closed by then), upserts titles, and records the result.
"""

import logging
from collections.abc import Callable
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from sqlalchemy.orm import selectinload

from src.models.catalog import Genre, Platform, Title
from src.models.sync_job import SyncJob, SyncStatus
from src.models.user import User
from src.schemas.catalog import slugify
from src.schemas.sync import ExternalTitle
from src.services.cache_service import CacheService
from src.services.exceptions import NotFoundError
from src.services.platform_clients import MockPlatformClient, PlatformClient

logger = logging.getLogger(__name__)


class SyncService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def create_job(self, platform: Platform, requested_by: User | None) -> SyncJob:
        job = SyncJob(
            platform_id=platform.id,
            platform_slug=platform.slug,
            requested_by_id=requested_by.id if requested_by else None,
            status=SyncStatus.PENDING,
            titles_created=0,
            titles_updated=0,
        )
        self.session.add(job)
        await self.session.commit()
        await self.session.refresh(job)
        return job

    async def get_job(self, job_id: int) -> SyncJob:
        job = await self.session.get(SyncJob, job_id)
        if job is None:
            raise NotFoundError(f"Sync job {job_id} not found")
        return job

    async def list_jobs(self, limit: int = 20) -> list[SyncJob]:
        result = await self.session.execute(
            select(SyncJob).order_by(SyncJob.id.desc()).limit(limit)
        )
        return list(result.scalars().all())

    # --------------------------------------------------------------- import
    async def import_titles(
        self, platform: Platform, items: list[ExternalTitle]
    ) -> tuple[int, int]:
        """Upsert titles keyed on (source platform, external_id). Returns (created, updated)."""
        genres = await self._ensure_genres({g for item in items for g in item.genres})

        ext_ids = [item.external_id for item in items]
        existing_rows = await self.session.execute(
            select(Title)
            .options(selectinload(Title.genres), selectinload(Title.platforms))
            .where(Title.source_platform_id == platform.id, Title.external_id.in_(ext_ids))
        )
        existing = {t.external_id: t for t in existing_rows.scalars().all()}

        created = updated = 0
        for item in items:
            fields = item.model_dump(exclude={"external_id", "genres"})
            title = existing.get(item.external_id)
            if title is None:
                title = Title(
                    external_id=item.external_id, source_platform_id=platform.id, **fields
                )
                title.platforms = [platform]
                self.session.add(title)
                created += 1
            else:
                for key, value in fields.items():
                    setattr(title, key, value)
                if platform not in title.platforms:
                    title.platforms.append(platform)
                updated += 1
            title.genres = [genres[slugify(name)] for name in dict.fromkeys(item.genres)]
        await self.session.flush()
        return created, updated

    async def _ensure_genres(self, names: set[str]) -> dict[str, Genre]:
        by_slug = {slugify(n): n for n in names}
        if not by_slug:
            return {}
        result = await self.session.execute(select(Genre).where(Genre.slug.in_(by_slug)))
        genres = {g.slug: g for g in result.scalars().all()}
        for slug, name in by_slug.items():
            if slug not in genres:
                genre = Genre(name=name, slug=slug)
                self.session.add(genre)
                genres[slug] = genre
        await self.session.flush()
        return genres


async def run_sync_job(
    job_id: int,
    session_factory: async_sessionmaker[AsyncSession] | Callable[[], AsyncSession],
    client: PlatformClient | None = None,
    cache: CacheService | None = None,
) -> None:
    """Background entry point. Never raises: failures are recorded on the job."""
    client = client or MockPlatformClient()
    cache = cache or CacheService()

    async with session_factory() as session:
        job = await session.get(SyncJob, job_id)
        if job is None:
            logger.error("Sync job %s vanished before it could run", job_id)
            return
        job.status = SyncStatus.RUNNING
        job.started_at = datetime.now(timezone.utc)
        await session.commit()

        try:
            platform = await session.get(Platform, job.platform_id)
            if platform is None:
                raise NotFoundError(f"Platform {job.platform_id} no longer exists")
            items = await client.fetch_catalog(platform.slug)
            created, updated = await SyncService(session).import_titles(platform, items)
            job.titles_created, job.titles_updated = created, updated
            job.status = SyncStatus.COMPLETED
            job.finished_at = datetime.now(timezone.utc)
            await session.commit()
            await cache.invalidate_catalog()
            logger.info("Sync job %s done: %s created, %s updated", job_id, created, updated)
        except Exception as exc:  # noqa: BLE001 - background task must not crash silently
            logger.exception("Sync job %s failed", job_id)
            await session.rollback()
            job = await session.get(SyncJob, job_id)
            if job is not None:
                job.status = SyncStatus.FAILED
                job.error = str(exc)[:2000]
                job.finished_at = datetime.now(timezone.utc)
                await session.commit()
