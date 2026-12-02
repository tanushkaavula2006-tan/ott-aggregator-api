"""CatalogService: CRUD for titles, genres and platforms.

Every write invalidates the search cache via CacheService.
"""

from collections.abc import Sequence

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from src.models.catalog import Genre, Platform, Title
from src.schemas.catalog import GenreCreate, PlatformCreate, TitleCreate, TitleUpdate, slugify
from src.services.cache_service import CacheService
from src.services.exceptions import ConflictError, InvalidReferenceError, NotFoundError

TITLE_LOAD_OPTIONS = (selectinload(Title.genres), selectinload(Title.platforms))


class CatalogService:
    def __init__(self, session: AsyncSession, cache: CacheService | None = None) -> None:
        self.session = session
        self.cache = cache or CacheService()

    # ------------------------------------------------------------------ genres
    async def list_genres(self) -> Sequence[Genre]:
        result = await self.session.execute(select(Genre).order_by(Genre.name))
        return result.scalars().all()

    async def create_genre(self, data: GenreCreate) -> Genre:
        genre = Genre(name=data.name, slug=slugify(data.name))
        self.session.add(genre)
        await self._commit_or_conflict(f"Genre '{data.name}' already exists")
        await self.cache.invalidate_catalog()
        return genre

    async def delete_genre(self, genre_id: int) -> None:
        genre = await self.session.get(Genre, genre_id)
        if genre is None:
            raise NotFoundError(f"Genre {genre_id} not found")
        await self.session.delete(genre)
        await self.session.commit()
        await self.cache.invalidate_catalog()

    # --------------------------------------------------------------- platforms
    async def list_platforms(self) -> Sequence[Platform]:
        result = await self.session.execute(select(Platform).order_by(Platform.name))
        return result.scalars().all()

    async def get_platform_by_slug(self, slug: str) -> Platform:
        result = await self.session.execute(select(Platform).where(Platform.slug == slug))
        platform = result.scalar_one_or_none()
        if platform is None:
            raise NotFoundError(f"Platform '{slug}' not found")
        return platform

    async def create_platform(self, data: PlatformCreate) -> Platform:
        platform = Platform(
            name=data.name,
            slug=data.slug or slugify(data.name),
            website_url=str(data.website_url) if data.website_url else None,
        )
        self.session.add(platform)
        await self._commit_or_conflict(f"Platform '{data.name}' already exists")
        await self.cache.invalidate_catalog()
        return platform

    # ------------------------------------------------------------------ titles
    async def get_title(self, title_id: int) -> Title:
        result = await self.session.execute(
            select(Title).options(*TITLE_LOAD_OPTIONS).where(Title.id == title_id)
        )
        title = result.scalar_one_or_none()
        if title is None:
            raise NotFoundError(f"Title {title_id} not found")
        return title

    async def list_titles(self, *, offset: int = 0, limit: int = 20) -> tuple[Sequence[Title], int]:
        total = await self.session.scalar(select(func.count(Title.id))) or 0
        result = await self.session.execute(
            select(Title)
            .options(*TITLE_LOAD_OPTIONS)
            .order_by(Title.id)
            .offset(offset)
            .limit(limit)
        )
        return result.scalars().all(), total

    async def create_title(self, data: TitleCreate) -> Title:
        title = Title(**data.model_dump(exclude={"genre_ids", "platform_ids"}))
        title.genres = await self._load_genres(data.genre_ids)
        title.platforms = await self._load_platforms(data.platform_ids)
        self.session.add(title)
        await self._commit_or_conflict("Title conflicts with an existing record")
        await self.cache.invalidate_catalog()
        return await self.get_title(title.id)

    async def update_title(self, title_id: int, data: TitleUpdate) -> Title:
        title = await self.get_title(title_id)
        changes = data.model_dump(exclude_unset=True, exclude={"genre_ids", "platform_ids"})
        for field, value in changes.items():
            setattr(title, field, value)
        if data.genre_ids is not None:
            title.genres = await self._load_genres(data.genre_ids)
        if data.platform_ids is not None:
            title.platforms = await self._load_platforms(data.platform_ids)
        await self._commit_or_conflict("Title conflicts with an existing record")
        await self.cache.invalidate_catalog()
        self.session.expire(title)
        return await self.get_title(title_id)

    async def delete_title(self, title_id: int) -> None:
        title = await self.session.get(Title, title_id)
        if title is None:
            raise NotFoundError(f"Title {title_id} not found")
        await self.session.delete(title)
        await self.session.commit()
        await self.cache.invalidate_catalog()

    # ----------------------------------------------------------------- helpers
    async def _load_genres(self, ids: list[int]) -> list[Genre]:
        if not ids:
            return []
        result = await self.session.execute(select(Genre).where(Genre.id.in_(ids)))
        genres = list(result.scalars().all())
        missing = set(ids) - {g.id for g in genres}
        if missing:
            raise InvalidReferenceError(f"Unknown genre ids: {sorted(missing)}")
        return genres

    async def _load_platforms(self, ids: list[int]) -> list[Platform]:
        if not ids:
            return []
        result = await self.session.execute(select(Platform).where(Platform.id.in_(ids)))
        platforms = list(result.scalars().all())
        missing = set(ids) - {p.id for p in platforms}
        if missing:
            raise InvalidReferenceError(f"Unknown platform ids: {sorted(missing)}")
        return platforms

    async def _commit_or_conflict(self, message: str) -> None:
        try:
            await self.session.commit()
        except IntegrityError as exc:
            await self.session.rollback()
            raise ConflictError(message) from exc
