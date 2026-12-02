from httpx import AsyncClient


def names(resp) -> list[str]:  # type: ignore[no-untyped-def]
    return [t["name"] for t in resp.json()["items"]]


async def test_search_default_sorted_by_popularity(
    client: AsyncClient, user_headers: dict[str, str], catalog: dict
) -> None:
    resp = await client.get("/search", headers=user_headers)
    assert resp.status_code == 200
    assert resp.json()["total"] == 6
    assert names(resp)[:2] == ["Harbor Nights", "Steel Rain"]


async def test_combined_filters(
    client: AsyncClient, user_headers: dict[str, str], catalog: dict
) -> None:
    resp = await client.get(
        "/search",
        params={
            "genre": "action",
            "platform": "netflix",
            "year_from": 2019,
            "year_to": 2021,
            "content_type": "movie",
        },
        headers=user_headers,
    )
    assert sorted(names(resp)) == ["Fast Lane", "Steel Rain"]


async def test_multi_value_filters_are_or_within_and_across(
    client: AsyncClient, user_headers: dict[str, str], catalog: dict
) -> None:
    resp = await client.get(
        "/search",
        params=[("genre", "comedy"), ("genre", "drama"), ("platform", "prime-video")],
        headers=user_headers,
    )
    assert names(resp) == ["Laugh Track"]
    assert resp.json()["total"] == 1  # count is not inflated by joins


async def test_text_rating_sort_and_pagination(
    client: AsyncClient, user_headers: dict[str, str], catalog: dict
) -> None:
    q = await client.get("/search", params={"q": "RAIN"}, headers=user_headers)
    assert names(q) == ["Steel Rain"]

    rated = await client.get(
        "/search",
        params={"min_rating": 8, "sort_by": "rating", "order": "asc"},
        headers=user_headers,
    )
    assert names(rated) == ["Quiet Hours", "Harbor Nights"]

    page2 = await client.get(
        "/search",
        params={"sort_by": "name", "order": "asc", "size": 2, "page": 2},
        headers=user_headers,
    )
    assert page2.json()["pages"] == 3
    assert names(page2) == ["Laugh Track", "Old Guard Rising"]


async def test_search_validation(client: AsyncClient, user_headers: dict[str, str]) -> None:
    bad_range = await client.get(
        "/search", params={"year_from": 2020, "year_to": 2010}, headers=user_headers
    )
    assert bad_range.status_code == 422
    assert (
        await client.get("/search", params={"size": 500}, headers=user_headers)
    ).status_code == 422
    assert (await client.get("/search")).status_code == 401


async def test_search_is_cached_and_invalidated_on_write(
    client: AsyncClient, user_headers: dict[str, str], admin_headers: dict[str, str], catalog: dict
) -> None:
    params = {"genre": "action"}
    first = await client.get("/search", params=params, headers=user_headers)
    assert first.headers["X-Cache"] == "MISS"
    second = await client.get("/search", params=params, headers=user_headers)
    assert second.headers["X-Cache"] == "HIT"
    assert second.json()["items"] == first.json()["items"]

    # Writing to the catalog must invalidate the cache.
    await client.post(
        "/titles",
        json={
            "name": "New Action Hit",
            "content_type": "movie",
            "release_year": 2024,
            "popularity": 5000,
            "genre_ids": [catalog["genres"]["action"]],
        },
        headers=admin_headers,
    )
    third = await client.get("/search", params=params, headers=user_headers)
    assert third.headers["X-Cache"] == "MISS"
    assert names(third)[0] == "New Action Hit"


async def test_cache_key_is_order_insensitive(
    client: AsyncClient, user_headers: dict[str, str], catalog: dict
) -> None:
    await client.get(
        "/search", params=[("genre", "action"), ("genre", "drama")], headers=user_headers
    )
    resp = await client.get(
        "/search", params=[("genre", "drama"), ("genre", "ACTION")], headers=user_headers
    )
    assert resp.headers["X-Cache"] == "HIT"


async def test_top_10_action_movies(
    client: AsyncClient, user_headers: dict[str, str], catalog: dict
) -> None:
    resp = await client.get(
        "/search/top",
        params={"genre": "Action", "content_type": "movie", "limit": 10},
        headers=user_headers,
    )
    assert resp.status_code == 200
    assert names(resp) == ["Steel Rain", "Fast Lane", "Old Guard Rising"]
    again = await client.get(
        "/search/top",
        params={"genre": "action", "content_type": "movie", "limit": 10},
        headers=user_headers,
    )
    assert again.headers["X-Cache"] == "HIT"


async def test_search_works_without_redis(
    client: AsyncClient, user_headers: dict[str, str], catalog: dict
) -> None:
    from src.core.cache import set_redis

    set_redis(None)
    resp = await client.get("/search", params={"genre": "drama"}, headers=user_headers)
    assert resp.status_code == 200
    assert resp.headers["X-Cache"] == "MISS"
    assert resp.json()["total"] == 3
