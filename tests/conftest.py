"""Test fixtures: in-memory SQLite (aiosqlite) + fakeredis, so the suite runs
with no external services. Production uses PostgreSQL + Redis."""

import os

os.environ.setdefault("DATABASE_URL", "sqlite+aiosqlite:///:memory:")
os.environ.setdefault("JWT_SECRET_KEY", "test-secret-key-that-is-long-enough-for-hs256")

from collections.abc import AsyncIterator  # noqa: E402

import pytest  # noqa: E402
from fakeredis import aioredis as fake_aioredis  # noqa: E402
from fastapi import FastAPI  # noqa: E402
from httpx import ASGITransport, AsyncClient  # noqa: E402
from sqlalchemy import event  # noqa: E402
from sqlalchemy.ext.asyncio import (  # noqa: E402
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import StaticPool  # noqa: E402

from src.core.cache import set_redis  # noqa: E402
from src.core.database import get_db  # noqa: E402
from src.core.security import hash_password  # noqa: E402
from src.main import create_app  # noqa: E402
from src.models import Base, ContentType, Genre, Platform, Title, User  # noqa: E402
from src.services.platform_clients import MockPlatformClient  # noqa: E402


@pytest.fixture
async def engine() -> AsyncIterator[AsyncEngine]:
    eng = create_async_engine(
        "sqlite+aiosqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    @event.listens_for(eng.sync_engine, "connect")
    def _fk_on(dbapi_conn, _):  # type: ignore[no-untyped-def]
        dbapi_conn.execute("PRAGMA foreign_keys=ON")

    async with eng.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield eng
    await eng.dispose()


@pytest.fixture
def session_factory(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(engine, expire_on_commit=False, autoflush=False)


@pytest.fixture
async def session(session_factory: async_sessionmaker[AsyncSession]) -> AsyncIterator[AsyncSession]:
    async with session_factory() as s:
        yield s


@pytest.fixture
async def redis() -> AsyncIterator[fake_aioredis.FakeRedis]:
    client = fake_aioredis.FakeRedis(decode_responses=True)
    set_redis(client)
    yield client
    await client.flushall()
    await client.aclose()
    set_redis(None)


@pytest.fixture
def app(session_factory: async_sessionmaker[AsyncSession], redis: object) -> FastAPI:
    application = create_app()

    async def _get_db() -> AsyncIterator[AsyncSession]:
        async with session_factory() as s:
            yield s

    application.dependency_overrides[get_db] = _get_db
    application.state.session_factory = session_factory
    application.state.platform_client = MockPlatformClient(latency=0)
    return application


@pytest.fixture
async def client(app: FastAPI) -> AsyncIterator[AsyncClient]:
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test/api/v1") as c:
        yield c


# ------------------------------------------------------------------ users
async def _make_user(session: AsyncSession, email: str, *, is_admin: bool) -> User:
    user = User(email=email, hashed_password=hash_password("Passw0rd!"), is_admin=is_admin)
    session.add(user)
    await session.commit()
    return user


async def _token(client: AsyncClient, email: str) -> str:
    resp = await client.post("/auth/login", data={"username": email, "password": "Passw0rd!"})
    assert resp.status_code == 200, resp.text
    return resp.json()["access_token"]


@pytest.fixture
async def user_headers(client: AsyncClient, session: AsyncSession) -> dict[str, str]:
    await _make_user(session, "viewer@example.com", is_admin=False)
    return {"Authorization": f"Bearer {await _token(client, 'viewer@example.com')}"}


@pytest.fixture
async def admin_headers(client: AsyncClient, session: AsyncSession) -> dict[str, str]:
    await _make_user(session, "admin@example.com", is_admin=True)
    return {"Authorization": f"Bearer {await _token(client, 'admin@example.com')}"}


# ---------------------------------------------------------------- catalog
@pytest.fixture
async def catalog(session: AsyncSession) -> dict[str, object]:
    """A small, known catalog for search assertions."""
    action = Genre(name="Action", slug="action")
    drama = Genre(name="Drama", slug="drama")
    comedy = Genre(name="Comedy", slug="comedy")
    netflix = Platform(name="Netflix", slug="netflix")
    hulu = Platform(name="Hulu", slug="hulu")
    prime = Platform(name="Prime Video", slug="prime-video")

    def movie(name: str, year: int, pop: int, rating: float, genres, platforms) -> Title:  # type: ignore[no-untyped-def]
        t = Title(
            name=name,
            content_type=ContentType.MOVIE,
            release_year=year,
            popularity=pop,
            rating=rating,
            runtime_minutes=120,
        )
        t.genres, t.platforms = genres, platforms
        return t

    titles = [
        movie("Fast Lane", 2019, 900, 7.1, [action], [netflix]),
        movie("Steel Rain", 2021, 950, 6.5, [action, drama], [netflix, hulu]),
        movie("Quiet Hours", 2015, 300, 8.4, [drama], [hulu]),
        movie("Laugh Track", 2022, 500, 6.0, [comedy], [prime]),
        movie("Old Guard Rising", 2005, 100, 5.5, [action], [prime]),
    ]
    show = Title(
        name="Harbor Nights",
        content_type=ContentType.SHOW,
        release_year=2020,
        popularity=990,
        rating=8.9,
        seasons=3,
    )
    show.genres, show.platforms = [drama, action], [netflix]
    titles.append(show)

    session.add_all([action, drama, comedy, netflix, hulu, prime, *titles])
    await session.commit()
    return {
        "genres": {g.slug: g.id for g in (action, drama, comedy)},
        "platforms": {p.slug: p.id for p in (netflix, hulu, prime)},
        "titles": {t.name: t.id for t in titles},
    }
