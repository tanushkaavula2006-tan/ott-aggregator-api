from httpx import AsyncClient


async def test_genre_lifecycle(client: AsyncClient, admin_headers: dict[str, str]) -> None:
    created = await client.post("/genres", json={"name": "Film Noir"}, headers=admin_headers)
    assert created.status_code == 201
    assert created.json()["slug"] == "film-noir"

    dup = await client.post("/genres", json={"name": "Film Noir"}, headers=admin_headers)
    assert dup.status_code == 409

    listed = await client.get("/genres")
    assert [g["name"] for g in listed.json()] == ["Film Noir"]

    gid = created.json()["id"]
    assert (await client.delete(f"/genres/{gid}", headers=admin_headers)).status_code == 204
    assert (await client.delete(f"/genres/{gid}", headers=admin_headers)).status_code == 404


async def test_deleting_genre_detaches_it_from_titles(
    client: AsyncClient, admin_headers: dict[str, str], catalog: dict
) -> None:
    gid = catalog["genres"]["comedy"]
    assert (await client.delete(f"/genres/{gid}", headers=admin_headers)).status_code == 204
    tid = catalog["titles"]["Laugh Track"]
    title = await client.get(f"/titles/{tid}", headers=admin_headers)
    assert title.json()["genres"] == []


async def test_platform_create_and_validation(
    client: AsyncClient, admin_headers: dict[str, str]
) -> None:
    ok = await client.post(
        "/platforms", json={"name": "Disney Plus", "slug": "disney-plus"}, headers=admin_headers
    )
    assert ok.status_code == 201
    bad_slug = await client.post(
        "/platforms", json={"name": "Apple TV", "slug": "Apple TV!"}, headers=admin_headers
    )
    assert bad_slug.status_code == 422
    bad_url = await client.post(
        "/platforms", json={"name": "Max", "website_url": "not a url"}, headers=admin_headers
    )
    assert bad_url.status_code == 422
    dup = await client.post("/platforms", json={"name": "Disney Plus"}, headers=admin_headers)
    assert dup.status_code == 409
    assert [p["slug"] for p in (await client.get("/platforms")).json()] == ["disney-plus"]


async def test_health(client: AsyncClient) -> None:
    resp = await client.get("/health")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok", "database": "ok", "cache": "ok"}
