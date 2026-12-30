from datetime import datetime, timezone
import uuid
from types import SimpleNamespace

import pytest
from sqlalchemy.dialects import postgresql

from app.api.v1.endpoints.youtube import list_youtube_videos
from app.schemas.common import APIResponse
from app.schemas.youtube import VideoListData


class FakeScalarResult:
    def __init__(self, value):
        self.value = value

    def scalar_one(self):
        return self.value


class FakeRowsResult:
    def __init__(self, rows):
        self.rows = rows

    def all(self):
        return self.rows


class FakeDatabase:
    def __init__(self, total, rows):
        self.total = total
        self.rows = rows
        self.statements = []

    async def execute(self, statement):
        self.statements.append(statement)

        if len(self.statements) == 1:
            return FakeScalarResult(self.total)

        return FakeRowsResult(self.rows)


@pytest.mark.asyncio
async def test_video_list_is_workspace_scoped_filterable_and_paginated():
    workspace_id = uuid.uuid4()
    channel_id = uuid.uuid4()
    video_id = uuid.uuid4()
    published_at = datetime(2025, 1, 1, tzinfo=timezone.utc)
    now = datetime(2025, 1, 2, tzinfo=timezone.utc)
    video = SimpleNamespace(
        id=video_id,
        channel_id=channel_id,
        youtube_video_id="youtube-video-1",
        title="Product launch",
        description="A launch announcement",
        thumbnail_url="https://example.com/thumbnail.jpg",
        published_at=published_at,
        duration_seconds=93,
        created_at=now,
        updated_at=now,
    )
    db = FakeDatabase(
        total=12,
        rows=[(video, "CommentFlow Channel", "youtube-channel-1", 4)],
    )
    workspace = SimpleNamespace(
        workspace=SimpleNamespace(id=workspace_id),
    )

    response = await list_youtube_videos(
        page=2,
        page_size=5,
        channel_id=channel_id,
        search="launch",
        workspace=workspace,
        db=db,
    )
    validated_response = APIResponse[VideoListData].model_validate(response)

    data = validated_response.data
    assert data is not None
    item = data.items[0]

    assert data.page == 2
    assert data.page_size == 5
    assert data.total == 12
    assert data.total_pages == 3
    assert item.title == "Product launch"
    assert item.channel_title == "CommentFlow Channel"
    assert item.comment_count == 4

    compiled = db.statements[1].compile(
        dialect=postgresql.dialect(),
    )
    bound_values = list(compiled.params.values())

    assert workspace_id in bound_values
    assert channel_id in bound_values
    assert "%launch%" in bound_values
