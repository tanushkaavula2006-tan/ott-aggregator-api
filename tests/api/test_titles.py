from httpx import AsyncClient


async def _create_refs(client: AsyncClient, admin: dict[str, str]) -> tuple[int, int]:
    genre = await client.post("/genres", json={"name": "Sci-Fi"}, headers=admin)
    platform = await client.post(
        "/platforms",
        json={"name": "Netflix", "website_url": "https://www.netflix.com"},
        headers=admin,
    )
    assert genre.status_code == 201 and platform.status_code == 201
    assert genre.json()["slug"] == "sci-fi"
    return genre.json()["id"], platform.json()["id"]


async def test_title_crud_flow(client: AsyncClient, admin_headers: dict[str, str]) -> None:
    genre_id, platform_id = await _create_refs(client, admin_headers)
    payload = {
        "name": "Orbit",
        "content_type": "movie",
        "release_year": 2023,
        "rating": 7.8,
        "runtime_minutes": 128,
        "genre_ids": [genre_id, genre_id],
        "platform_ids": [platform_id],
    }
    created = await client.post("/titles", json=payload, headers=admin_headers)
    assert created.status_code == 201, created.text
    title = created.json()
    assert [g["name"] for g in title["genres"]] == ["Sci-Fi"]
    assert title["platforms"][0]["slug"] == "netflix"

    fetched = await client.get(f"/titles/{title['id']}", headers=admin_headers)
    assert fetched.status_code == 200 and fetched.json()["name"] == "Orbit"

    listing = await client.get("/titles?page=1&size=10", headers=admin_headers)
    assert listing.json()["total"] == 1 and listing.json()["pages"] == 1

    patched = await client.patch(
        f"/titles/{title['id']}",
        json={"rating": 8.2, "platform_ids": []},
        headers=admin_headers,
    )
    assert patched.status_code == 200
    assert patched.json()["rating"] == 8.2
    assert patched.json()["platforms"] == []
    assert patched.json()["name"] == "Orbit"

    deleted = await client.delete(f"/titles/{title['id']}", headers=admin_headers)
    assert deleted.status_code == 204
    missing = await client.get(f"/titles/{title['id']}", headers=admin_headers)
    assert missing.status_code == 404


async def test_title_validation_rejects_bad_payloads(
    client: AsyncClient, admin_headers: dict[str, str]
) -> None:
    base = {"name": "X", "content_type": "movie", "release_year": 2020}
    cases = [
        {**base, "rating": 11},
        {**base, "release_year": 1700},
        {**base, "content_type": "podcast"},
        {**base, "seasons": 2},  # movie with seasons
        {**base, "content_type": "show", "runtime_minutes": 50},
        {**base, "unexpected": "field"},
        {**base, "genre_ids": [-1]},
        {"content_type": "movie", "release_year": 2020},  # missing name
    ]
    for payload in cases:
        resp = await client.post("/titles", json=payload, headers=admin_headers)
        assert resp.status_code == 422, payload


async def test_title_unknown_references(client: AsyncClient, admin_headers: dict[str, str]) -> None:
    resp = await client.post(
        "/titles",
        json={"name": "X", "content_type": "movie", "release_year": 2020, "genre_ids": [999]},
        headers=admin_headers,
    )
    assert resp.status_code == 422
    assert "999" in resp.json()["detail"]


async def test_non_admin_cannot_write(client: AsyncClient, user_headers: dict[str, str]) -> None:
    payload = {"name": "X", "content_type": "movie", "release_year": 2020}
    assert (await client.post("/titles", json=payload, headers=user_headers)).status_code == 403
    assert (
        await client.post("/genres", json={"name": "Noir"}, headers=user_headers)
    ).status_code == 403
    assert (await client.delete("/titles/1", headers=user_headers)).status_code == 403


async def test_titles_require_auth(client: AsyncClient) -> None:
    assert (await client.get("/titles")).status_code == 401


async def test_missing_title_operations(client: AsyncClient, admin_headers: dict[str, str]) -> None:
    assert (
        await client.patch("/titles/42", json={"rating": 5}, headers=admin_headers)
    ).status_code == 404
    assert (await client.delete("/titles/42", headers=admin_headers)).status_code == 404
