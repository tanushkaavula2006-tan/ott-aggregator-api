"""Read-through cache for search results.

Invalidation strategy: every cache key embeds a *catalog version* number.
Any write to the catalog increments the version (one atomic INCR), which makes
every previously cached search unreachable instantly; stale keys simply expire
via their TTL. This is O(1) and avoids slow KEYS/SCAN-based deletes.
"""

import hashlib
import json
import logging
from typing import Any

from redis.exceptions import RedisError

from src.core.cache import get_redis
from src.core.settings import settings

logger = logging.getLogger(__name__)

CATALOG_VERSION_KEY = "catalog:version"


class CacheService:
    def __init__(self, ttl_seconds: int | None = None) -> None:
        self.ttl = ttl_seconds or settings.cache_ttl_seconds

    @property
    def _redis(self):  # type: ignore[no-untyped-def]
        return get_redis()

    async def _catalog_version(self) -> str:
        redis = self._redis
        if redis is None:
            return "0"
        try:
            version = await redis.get(CATALOG_VERSION_KEY)
        except RedisError:
            logger.warning("Redis unavailable while reading catalog version", exc_info=True)
            return "0"
        return str(version or "0")

    async def build_key(self, namespace: str, params: dict[str, Any]) -> str:
        version = await self._catalog_version()
        digest = hashlib.sha256(
            json.dumps(params, sort_keys=True, default=str).encode()
        ).hexdigest()[:32]
        return f"{namespace}:v{version}:{digest}"

    async def get_json(self, key: str) -> Any | None:
        redis = self._redis
        if redis is None:
            return None
        try:
            raw = await redis.get(key)
        except RedisError:
            logger.warning("Redis GET failed for %s", key, exc_info=True)
            return None
        return json.loads(raw) if raw else None

    async def set_json(self, key: str, value: Any) -> None:
        redis = self._redis
        if redis is None:
            return
        try:
            await redis.set(key, json.dumps(value, default=str), ex=self.ttl)
        except RedisError:
            logger.warning("Redis SET failed for %s", key, exc_info=True)

    async def invalidate_catalog(self) -> None:
        redis = self._redis
        if redis is None:
            return
        try:
            await redis.incr(CATALOG_VERSION_KEY)
        except RedisError:
            logger.warning("Redis INCR failed; cached searches may be stale", exc_info=True)

    async def ping(self) -> bool:
        redis = self._redis
        if redis is None:
            return False
        try:
            return bool(await redis.ping())
        except RedisError:
            return False
