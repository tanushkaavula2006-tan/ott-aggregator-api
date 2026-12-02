"""Redis connection management.

The cache is an optimisation, never a dependency: if Redis is unreachable the
API keeps serving straight from PostgreSQL (see CacheService).
"""

from redis.asyncio import Redis

from src.core.settings import settings

_redis: Redis | None = None


def get_redis() -> Redis | None:
    return _redis


def set_redis(client: Redis | None) -> None:
    """Swap the client (used at startup and by tests to inject fakeredis)."""
    global _redis
    _redis = client


async def init_redis() -> None:
    if not settings.cache_enabled:
        return
    set_redis(Redis.from_url(settings.redis_url, decode_responses=True))


async def close_redis() -> None:
    client = get_redis()
    if client is not None:
        await client.aclose()
    set_redis(None)
