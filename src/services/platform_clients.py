"""Clients for external OTT platform catalogues.

`MockPlatformClient` simulates a slow third-party API (async sleep + deterministic
fake data) so the sync pipeline can be developed and tested offline.
`HttpPlatformClient` shows the real-world version using async httpx.
"""

import asyncio
import random
from typing import Any, Protocol

import httpx

from src.core.settings import settings
from src.models.catalog import ContentType
from src.schemas.sync import ExternalTitle

_ADJECTIVES = ["Silent", "Crimson", "Last", "Hidden", "Electric", "Broken", "Golden", "Midnight"]
_NOUNS = ["Horizon", "Empire", "Signal", "Harbor", "Protocol", "Garden", "Frontier", "Echo"]
_GENRES = ["Action", "Drama", "Comedy", "Thriller", "Sci-Fi", "Documentary", "Horror", "Romance"]


class PlatformClient(Protocol):
    async def fetch_catalog(self, platform_slug: str) -> list[ExternalTitle]: ...


class MockPlatformClient:
    def __init__(self, latency: float | None = None, catalog_size: int = 12) -> None:
        self.latency = settings.mock_platform_latency if latency is None else latency
        self.catalog_size = catalog_size

    async def fetch_catalog(self, platform_slug: str) -> list[ExternalTitle]:
        await asyncio.sleep(self.latency)  # simulate network I/O without blocking the loop
        rng = random.Random(platform_slug)  # deterministic per platform -> idempotent syncs
        items: list[ExternalTitle] = []
        for i in range(self.catalog_size):
            is_movie = rng.random() < 0.6
            items.append(
                ExternalTitle(
                    external_id=f"{platform_slug}-{i:04d}",
                    name=f"{rng.choice(_ADJECTIVES)} {rng.choice(_NOUNS)} {i + 1}",
                    content_type=ContentType.MOVIE if is_movie else ContentType.SHOW,
                    description=f"An original title streaming on {platform_slug}.",
                    release_year=rng.randint(1995, 2026),
                    rating=round(rng.uniform(4.0, 9.5), 1),
                    popularity=rng.randint(0, 10_000),
                    runtime_minutes=rng.randint(80, 180) if is_movie else None,
                    seasons=None if is_movie else rng.randint(1, 8),
                    genres=rng.sample(_GENRES, k=rng.randint(1, 3)),
                )
            )
        return items


class HttpPlatformClient:
    """Fetches `{base_url}/{slug}/catalog` and validates every record."""

    def __init__(self, base_url: str, timeout: float = 10.0) -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout

    async def fetch_catalog(self, platform_slug: str) -> list[ExternalTitle]:
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            response = await client.get(f"{self.base_url}/{platform_slug}/catalog")
            response.raise_for_status()
            payload: list[dict[str, Any]] = response.json()
        return [ExternalTitle.model_validate(item) for item in payload]
