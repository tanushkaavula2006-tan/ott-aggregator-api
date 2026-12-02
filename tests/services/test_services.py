"""Unit tests for services, isolated from HTTP."""

from datetime import timedelta

import httpx
import pytest
from redis.exceptions import ConnectionError as RedisConnectionError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from src.core.cache import set_redis
from src.core.security import create_access_token, decode_access_token
from src.models import Platform, SyncJob, SyncStatus, Title
from src.schemas.sync import ExternalTitle
from src.schemas.user import UserCreate
from src.services.cache_service import CacheService
from src.services.exceptions import AuthenticationError
from src.services.platform_clients import HttpPlatformClient, MockPlatformClient
from src.services.sync_service import SyncService, run_sync_job
from src.services.user_service import UserService


# ----------------------------------------------------------------- security
def test_jwt_roundtrip_and_expiry() -> None:
    token = create_access_token(7)
    assert decode_access_token(token) == "7"
    expired = create_access_token(7, expires_delta=timedelta(seconds=-1))
    assert decode_access_token(expired) is None
    assert decode_access_token("not.a.jwt") is None


async def test_inactive_user_cannot_authenticate(session: AsyncSession) -> None:
    users = UserService(session)
    user = await users.register(UserCreate(email="off@example.com", password="secret123"))
    user.is_active = False
    await session.commit()
    with pytest.raises(AuthenticationError, match="disabled"):
        await users.authenticate("off@example.com", "secret123")


# -------------------------------------------------------------------- cache
class _BrokenRedis:
    async def get(self, *_: object, **__: object) -> None:
        raise RedisConnectionError("down")

    set = incr = ping = get


async def test_cache_degrades_gracefully_when_redis_fails() -> None:
    set_redis(_BrokenRedis())  # type: ignore[arg-type]
    try:
        cache = CacheService()
        key = await cache.build_key("search", {"a": 1})
        assert key.startswith("search:v0:")
        assert await cache.get_json(key) is None
        await cache.set_json(key, {"x": 1})  # must not raise
        await cache.invalidate_catalog()  # must not raise
        assert await cache.ping() is False
    finally:
        set_redis(None)


async def test_cache_noop_without_client() -> None:
    set_redis(None)
    cache = CacheService()
    await cache.set_json("k", 1)
    await cache.invalidate_catalog()
    assert await cache.get_json("k") is None
    assert await cache.ping() is False


async def test_invalidation_changes_key(redis: object) -> None:
    cache = CacheService(ttl_seconds=60)
    before = await cache.build_key("search", {"genre": "action"})
    await cache.set_json(before, {"items": []})
    assert await cache.get_json(before) == {"items": []}
    await cache.invalidate_catalog()
    after = await cache.build_key("search", {"genre": "action"})
    assert before != after
    assert await cache.get_json(after) is None


# --------------------------------------------------------------------- sync
class _FailingClient:
    async def fetch_catalog(self, platform_slug: str) -> list[ExternalTitle]:
        raise RuntimeError(f"{platform_slug} API timed out")


async def _platform_and_job(session: AsyncSession) -> tuple[Platform, SyncJob]:
    platform = Platform(name="Hulu", slug="hulu")
    session.add(platform)
    await session.commit()
    job = await SyncService(session).create_job(platform, requested_by=None)
    return platform, job


async def test_failed_sync_is_recorded(
    session: AsyncSession, session_factory: async_sessionmaker[AsyncSession], redis: object
) -> None:
    _, job = await _platform_and_job(session)
    await run_sync_job(job.id, session_factory, client=_FailingClient())
    await session.refresh(job)
    assert job.status is SyncStatus.FAILED
    assert "timed out" in (job.error or "")
    assert job.finished_at is not None


async def test_sync_missing_job_is_noop(session_factory: async_sessionmaker[AsyncSession]) -> None:
    await run_sync_job(12345, session_factory, client=MockPlatformClient(latency=0))


async def test_sync_attaches_platform_to_existing_title(session: AsyncSession) -> None:
    platform, _ = await _platform_and_job(session)
    other = Platform(name="Max", slug="max")
    session.add(other)
    await session.commit()
    item = ExternalTitle(
        external_id="hulu-1",
        name="Shared",
        content_type="movie",
        release_year=2020,
        genres=["Drama", "drama"],
    )
    service = SyncService(session)
    assert await service.import_titles(platform, [item]) == (1, 0)
    await session.commit()
    assert await service.import_titles(platform, [item.model_copy(update={"name": "Renamed"})]) == (
        0,
        1,
    )
    await session.commit()
    title = (
        await session.execute(Title.__table__.select().where(Title.external_id == "hulu-1"))
    ).one()
    assert title.name == "Renamed"


async def test_mock_client_is_deterministic() -> None:
    client = MockPlatformClient(latency=0, catalog_size=5)
    a = await client.fetch_catalog("netflix")
    b = await client.fetch_catalog("netflix")
    assert a == b and len(a) == 5
    for item in a:
        assert (item.seasons is None) == (item.content_type == "movie")


async def test_http_platform_client_validates_payload(monkeypatch: pytest.MonkeyPatch) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/v1/netflix/catalog"
        return httpx.Response(
            200,
            json=[
                {
                    "external_id": "n1",
                    "name": "Remote",
                    "content_type": "show",
                    "release_year": 2021,
                    "seasons": 2,
                    "genres": ["Drama"],
                    "unknown": "ignored",
                }
            ],
        )

    real_client = httpx.AsyncClient
    monkeypatch.setattr(
        httpx,
        "AsyncClient",
        lambda **kw: real_client(transport=httpx.MockTransport(handler), **kw),
    )
    items = await HttpPlatformClient("https://partner.example/v1/").fetch_catalog("netflix")
    assert items[0].name == "Remote" and items[0].seasons == 2
