from datetime import datetime, timezone
from types import SimpleNamespace
import uuid

import pytest
from fastapi import HTTPException
from sqlalchemy.dialects import postgresql

from app.api.v1.endpoints import youtube as youtube_endpoint
from app.integrations.youtube.client import YouTubeAPIError, YouTubeClient
from app.integrations.youtube import comment_service


class FakeScalarResult:
    def __init__(self, value):
        self.value = value

    def scalar_one_or_none(self):
        return self.value


class FakeScalars:
    def __init__(self, values):
        self.values = values

    def all(self):
        return self.values


class FakeInsertResult:
    def __init__(self, created_ids):
        self.created_ids = created_ids

    def scalars(self):
        return FakeScalars(self.created_ids)


class FakeSyncDatabase:
    def __init__(self, video, channel, credential, created_ids):
        self.values = [video, channel, credential]
        self.created_ids = created_ids
        self.statements = []

    async def execute(self, statement):
        self.statements.append(statement)
        if len(self.statements) <= 3:
            return FakeScalarResult(self.values[len(self.statements) - 1])
        return FakeInsertResult(self.created_ids)

    async def flush(self):
        return None


def youtube_thread(comment_id="comment-1", text="hello"):
    return {
        "snippet": {
            "topLevelComment": {
                "id": comment_id,
                "snippet": {
                    "authorDisplayName": "A 🎉 creator",
                    "authorChannelId": {"value": "author-1"},
                    "textDisplay": text,
                    "publishedAt": "2026-12-27T10:20:30Z",
                },
            }
        }
    }


@pytest.mark.asyncio
async def test_comment_client_paginates_and_limits_results(monkeypatch):
    client = YouTubeClient(None, None)
    calls = []
    responses = [
        {"items": [youtube_thread("one")], "nextPageToken": "page-2"},
        {"items": [youtube_thread("two")], "nextPageToken": "page-3"},
        {"items": [youtube_thread("three")]},
    ]

    async def fake_get(endpoint, params=None):
        calls.append(params)
        return responses.pop(0)

    monkeypatch.setattr(client, "get", fake_get)

    result = await client.get_video_comments("video-1", max_results=3)

    assert [item["snippet"]["topLevelComment"]["id"] for item in result] == [
        "one",
        "two",
        "three",
    ]
    assert [call["maxResults"] for call in calls] == [3, 2, 1]
    assert calls[1]["pageToken"] == "page-2"


@pytest.mark.asyncio
async def test_comment_client_rejects_repeated_page_token(monkeypatch):
    client = YouTubeClient(None, None)

    async def fake_get(endpoint, params=None):
        return {"items": [youtube_thread()], "nextPageToken": "same"}

    monkeypatch.setattr(client, "get", fake_get)

    with pytest.raises(YouTubeAPIError, match="repeated comment page token"):
        await client.get_video_comments("video-1", max_results=101)


@pytest.mark.asyncio
async def test_sync_is_workspace_scoped_and_reports_invalid_and_duplicates(
    monkeypatch,
):
    workspace_id = uuid.uuid4()
    video = SimpleNamespace(
        id=uuid.uuid4(),
        workspace_id=workspace_id,
        channel_id=uuid.uuid4(),
        youtube_video_id="video-1",
    )
    channel = SimpleNamespace(
        id=video.channel_id,
        workspace_id=workspace_id,
        is_active=True,
    )
    credential = SimpleNamespace(
        workspace_id=workspace_id,
        channel_id=channel.id,
        provider="youtube",
    )
    db = FakeSyncDatabase(video, channel, credential, [uuid.uuid4()])

    async def fake_comments(self, video_id, max_results):
        return [
            youtube_thread("comment-1", "line one\nline two 😀"),
            youtube_thread("comment-2", "already stored"),
            youtube_thread("missing-text", ""),
        ]

    monkeypatch.setattr(
        comment_service.YouTubeClient,
        "get_video_comments",
        fake_comments,
    )

    result = await comment_service.sync_video_comments(
        db=db,
        workspace_id=workspace_id,
        video_id=video.id,
    )

    assert result["total_fetched"] == 3
    assert result["created"] == 1
    assert result["invalid"] == 1
    assert result["duplicates"] == 1
    assert result["skipped"] == 2
    assert result["video_id"] == str(video.id)

    for statement in db.statements[:3]:
        compiled = statement.compile(dialect=postgresql.dialect())
        assert workspace_id in compiled.params.values()


@pytest.mark.asyncio
async def test_sync_repeated_run_creates_no_duplicate_rows(monkeypatch):
    workspace_id = uuid.uuid4()
    video = SimpleNamespace(
        id=uuid.uuid4(),
        workspace_id=workspace_id,
        channel_id=uuid.uuid4(),
        youtube_video_id="video-1",
    )
    channel = SimpleNamespace(
        id=video.channel_id,
        workspace_id=workspace_id,
        is_active=True,
    )
    credential = SimpleNamespace(
        workspace_id=workspace_id,
        channel_id=channel.id,
        provider="youtube",
    )

    async def fake_comments(self, video_id, max_results):
        return [youtube_thread()]

    monkeypatch.setattr(
        comment_service.YouTubeClient,
        "get_video_comments",
        fake_comments,
    )

    first_db = FakeSyncDatabase(video, channel, credential, [uuid.uuid4()])
    second_db = FakeSyncDatabase(video, channel, credential, [])

    first = await comment_service.sync_video_comments(
        first_db, workspace_id, video.id
    )
    second = await comment_service.sync_video_comments(
        second_db, workspace_id, video.id
    )

    assert first["created"] == 1
    assert second["created"] == 0
    assert second["duplicates"] == 1
    assert second["skipped"] == 1


@pytest.mark.asyncio
async def test_sync_rejects_inactive_channel(monkeypatch):
    workspace_id = uuid.uuid4()
    video = SimpleNamespace(
        id=uuid.uuid4(),
        workspace_id=workspace_id,
        channel_id=uuid.uuid4(),
        youtube_video_id="video-1",
    )
    channel = SimpleNamespace(
        id=video.channel_id,
        workspace_id=workspace_id,
        is_active=False,
    )
    db = FakeSyncDatabase(video, channel, None, [])

    with pytest.raises(ValueError, match="channel is inactive"):
        await comment_service.sync_video_comments(db, workspace_id, video.id)


class FakeRollbackDatabase:
    def __init__(self):
        self.rollback_called = False

    async def rollback(self):
        self.rollback_called = True


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("reason", "expected_status"),
    [("commentsDisabled", 409), ("videoNotFound", 404)],
)
async def test_endpoint_maps_unavailable_comment_states(
    monkeypatch, reason, expected_status
):
    async def failing_sync(**kwargs):
        raise YouTubeAPIError(
            "YouTube request failed",
            status_code=403,
            reason=reason,
        )

    monkeypatch.setattr(
        youtube_endpoint,
        "sync_video_comments",
        failing_sync,
    )
    db = FakeRollbackDatabase()
    workspace = SimpleNamespace(workspace=SimpleNamespace(id=uuid.uuid4()))

    with pytest.raises(HTTPException) as error:
        await youtube_endpoint.sync_video_comments_endpoint(
            video_id=uuid.uuid4(),
            max_results=100,
            workspace=workspace,
            db=db,
        )

    assert error.value.status_code == expected_status
    assert db.rollback_called
