from httpx import AsyncClient


async def test_register_login_and_me(client: AsyncClient) -> None:
    resp = await client.post(
        "/auth/register",
        json={"email": "New.User@Example.com", "password": "secret123", "full_name": "New User"},
    )
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["email"] == "new.user@example.com"
    assert body["is_admin"] is False
    assert "hashed_password" not in body

    login = await client.post(
        "/auth/login", data={"username": "new.user@example.com", "password": "secret123"}
    )
    assert login.status_code == 200
    token = login.json()["access_token"]
    assert login.json()["token_type"] == "bearer"

    me = await client.get("/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200
    assert me.json()["full_name"] == "New User"


async def test_register_duplicate_email_conflicts(client: AsyncClient) -> None:
    payload = {"email": "dup@example.com", "password": "secret123"}
    assert (await client.post("/auth/register", json=payload)).status_code == 201
    resp = await client.post("/auth/register", json=payload)
    assert resp.status_code == 409


async def test_register_validation(client: AsyncClient) -> None:
    weak = await client.post("/auth/register", json={"email": "a@b.co", "password": "short"})
    assert weak.status_code == 422
    no_digit = await client.post(
        "/auth/register", json={"email": "a@b.co", "password": "onlyletters"}
    )
    assert no_digit.status_code == 422
    bad_email = await client.post(
        "/auth/register", json={"email": "not-an-email", "password": "secret123"}
    )
    assert bad_email.status_code == 422
    extra = await client.post(
        "/auth/register",
        json={"email": "a@b.co", "password": "secret123", "is_admin": True},
    )
    assert extra.status_code == 422, "privilege escalation via extra fields must be rejected"


async def test_login_wrong_password(client: AsyncClient) -> None:
    await client.post("/auth/register", json={"email": "x@example.com", "password": "secret123"})
    resp = await client.post(
        "/auth/login", data={"username": "x@example.com", "password": "nope1234"}
    )
    assert resp.status_code == 401
    unknown = await client.post(
        "/auth/login", data={"username": "ghost@example.com", "password": "secret123"}
    )
    assert unknown.status_code == 401
    assert unknown.json() == resp.json()


async def test_protected_route_rejects_bad_tokens(client: AsyncClient) -> None:
    assert (await client.get("/auth/me")).status_code == 401
    bad = await client.get("/auth/me", headers={"Authorization": "Bearer garbage"})
    assert bad.status_code == 401
