from types import SimpleNamespace

import pytest

from app.integrations.youtube.client import YouTubeClient


class FakeResponse:
    status_code = 200

    def json(self):
        return {"id": "reply-123", "snippet": {"parentId": "comment-123"}}


class FakeAsyncClient:
    last_json = None

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return None

    async def post(self, url, *, json, headers):
        self.last_json = json
        self.last_headers = headers
        return FakeResponse()


@pytest.mark.asyncio
async def test_insert_reply_uses_official_comments_insert_payload(monkeypatch):
    import app.integrations.youtube.client as client_module

    fake_http = FakeAsyncClient()
    monkeypatch.setattr(client_module.httpx, "AsyncClient", lambda **kwargs: fake_http)
    monkeypatch.setattr(
        client_module,
        "get_valid_youtube_access_token",
        lambda db, credential: _async_value("access-token"),
    )

    result = await YouTubeClient(None, SimpleNamespace()).insert_reply(
        "comment-123", "Approved answer"
    )

    assert result["id"] == "reply-123"
    assert fake_http.last_json == {
        "snippet": {
            "parentId": "comment-123",
            "textOriginal": "Approved answer",
        }
    }
    assert fake_http.last_headers["Authorization"] == "Bearer access-token"


async def _async_value(value):
    return value
