"""Seed reference data (genres + OTT platforms) and optionally bulk demo titles.

Usage:
    python -m scripts.seed               # genres + platforms only
    python -m scripts.seed --titles 5000 # plus 5000 random titles (for latency testing)
"""

import argparse
import asyncio
import random

from sqlalchemy import select

from src.core.database import SessionFactory, engine
from src.models import ContentType, Genre, Platform, Title
from src.schemas.catalog import slugify

GENRES = [
    "Action",
    "Adventure",
    "Animation",
    "Comedy",
    "Crime",
    "Documentary",
    "Drama",
    "Fantasy",
    "Horror",
    "Romance",
    "Sci-Fi",
    "Thriller",
]
PLATFORMS = [
    ("Netflix", "https://www.netflix.com"),
    ("Hulu", "https://www.hulu.com"),
    ("Prime Video", "https://www.primevideo.com"),
    ("Disney Plus", "https://www.disneyplus.com"),
    ("Max", "https://www.max.com"),
    ("Apple TV Plus", "https://tv.apple.com"),
]


async def seed(n_titles: int) -> None:
    async with SessionFactory() as session:
        genres = {g.slug: g for g in (await session.execute(select(Genre))).scalars()}
        for name in GENRES:
            if slugify(name) not in genres:
                genres[slugify(name)] = Genre(name=name, slug=slugify(name))
                session.add(genres[slugify(name)])
        platforms = {p.slug: p for p in (await session.execute(select(Platform))).scalars()}
        for name, url in PLATFORMS:
            if slugify(name) not in platforms:
                platforms[slugify(name)] = Platform(name=name, slug=slugify(name), website_url=url)
                session.add(platforms[slugify(name)])
        await session.flush()

        rng = random.Random(42)
        g_list, p_list = list(genres.values()), list(platforms.values())
        for i in range(n_titles):
            is_movie = rng.random() < 0.65
            t = Title(
                name=f"Demo Title {i:05d}",
                content_type=ContentType.MOVIE if is_movie else ContentType.SHOW,
                release_year=rng.randint(1970, 2026),
                rating=round(rng.uniform(1, 10), 1),
                popularity=rng.randint(0, 100_000),
                runtime_minutes=rng.randint(75, 200) if is_movie else None,
                seasons=None if is_movie else rng.randint(1, 10),
            )
            t.genres = rng.sample(g_list, k=rng.randint(1, 3))
            t.platforms = rng.sample(p_list, k=rng.randint(1, 3))
            session.add(t)
            if i % 1000 == 999:
                await session.flush()
        await session.commit()
    await engine.dispose()
    print(f"Seeded {len(GENRES)} genres, {len(PLATFORMS)} platforms, {n_titles} titles")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--titles", type=int, default=0)
    asyncio.run(seed(parser.parse_args().titles))
