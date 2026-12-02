from httpx import AsyncClient


async def test_sync_runs_in_background_and_imports_titles(
    client: AsyncClient, admin_headers: dict[str, str], user_headers: dict[str, str]
) -> None:
    await client.post("/platforms", json={"name": "Netflix"}, headers=admin_headers)

    resp = await client.post("/sync/platforms/netflix", headers=admin_headers)
    assert resp.status_code == 202
    job = resp.json()
    # Response is returned before the import runs.
    assert job["status"] == "pending"
    assert job["titles_created"] == 0

    # ASGITransport waits for background tasks, so the job has finished now.
    done = await client.get(f"/sync/jobs/{job['id']}", headers=admin_headers)
    assert done.json()["status"] == "completed", done.json()
    assert done.json()["titles_created"] == 12

    found = await client.get("/search", params={"platform": "netflix"}, headers=user_headers)
    assert found.json()["total"] == 12
    assert (await client.get("/genres")).json(), "genres are created on the fly"

    # Re-sync is idempotent: same external ids -> updates, no duplicates.
    again = await client.post("/sync/platforms/netflix", headers=admin_headers)
    second = await client.get(f"/sync/jobs/{again.json()['id']}", headers=admin_headers)
    assert second.json()["titles_created"] == 0
    assert second.json()["titles_updated"] == 12

    jobs = await client.get("/sync/jobs", headers=admin_headers)
    assert [j["id"] for j in jobs.json()] == [again.json()["id"], job["id"]]


async def test_sync_unknown_platform_and_permissions(
    client: AsyncClient, admin_headers: dict[str, str], user_headers: dict[str, str]
) -> None:
    assert (await client.post("/sync/platforms/nope", headers=admin_headers)).status_code == 404
    assert (await client.post("/sync/platforms/nope", headers=user_headers)).status_code == 403
    assert (await client.get("/sync/jobs/999", headers=admin_headers)).status_code == 404
