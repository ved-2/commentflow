import uuid
from types import SimpleNamespace

from fastapi import Request
from httpx import ASGITransport, AsyncClient
import pytest

import app.api.v1.endpoints.auth as auth
from app.main import app


class FakeGoogleClient:
    async def authorize_access_token(self, request):
        return {
            "userinfo": {
                "sub": "google-user-id",
                "email": "oauth-test@example.com",
                "email_verified": True,
                "name": "OAuth Test User",
            }
        }


class FakeDatabaseResult:
    def __init__(self, user):
        self.user = user

    def scalar_one_or_none(self):
        return self.user


class FakeDatabase:
    def __init__(self, user):
        self.user = user
        self.committed = False

    async def execute(self, statement):
        return FakeDatabaseResult(self.user)

    async def commit(self):
        self.committed = True


@pytest.mark.asyncio
async def test_google_callback_redirects_with_httponly_refresh_cookie(
    monkeypatch,
):
    user = SimpleNamespace(
        id=uuid.uuid4(),
        is_active=True,
    )
    db = FakeDatabase(user)

    async def ensure_workspace(session, current_user):
        return None

    async def create_refresh_token(**kwargs):
        return "test-only-refresh-token"

    async def authorize_access_token(request):
        return await FakeGoogleClient().authorize_access_token(request)

    monkeypatch.setattr(
        auth,
        "oauth",
        SimpleNamespace(
            google=SimpleNamespace(
                authorize_access_token=authorize_access_token
            )
        ),
    )
    monkeypatch.setattr(auth, "ensure_default_workspace", ensure_workspace)
    monkeypatch.setattr(auth, "create_refresh_token", create_refresh_token)
    monkeypatch.setattr(
        auth,
        "get_settings",
        lambda: SimpleNamespace(
            FRONTEND_URL="http://localhost:3000",
            DEBUG=True,
            REFRESH_TOKEN_EXPIRE_DAYS=7,
        ),
    )

    request = Request(
        {
            "type": "http",
            "asgi": {"version": "3.0"},
            "http_version": "1.1",
            "method": "GET",
            "scheme": "http",
            "path": "/api/v1/auth/google/callback",
            "raw_path": b"/api/v1/auth/google/callback",
            "query_string": b"",
            "headers": [(b"user-agent", b"pytest")],
            "client": ("127.0.0.1", 12345),
            "server": ("localhost", 8000),
        }
    )

    response = await auth.google_callback(request, db=db)

    assert db.committed
    assert response.status_code == 303
    assert response.headers["location"] == "http://localhost:3000/auth/callback"

    set_cookie = response.headers["set-cookie"].lower()
    assert "httponly" in set_cookie
    assert "path=/api/v1/auth" in set_cookie
    assert "test-only-refresh-token" not in response.headers["location"]


@pytest.mark.asyncio
async def test_cors_allows_frontend_credentials():
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://localhost:8000",
    ) as client:
        response = await client.options(
            "/api/v1/auth/refresh",
            headers={
                "Origin": "http://localhost:3000",
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": (
                    "authorization,content-type,x-workspace-id"
                ),
            },
        )

    assert response.status_code == 200
    assert (
        response.headers["access-control-allow-origin"]
        == "http://localhost:3000"
    )
    assert response.headers["access-control-allow-credentials"] == "true"
    assert "x-workspace-id" in response.headers[
        "access-control-allow-headers"
    ]
