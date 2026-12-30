from datetime import datetime, timezone
from types import SimpleNamespace
import uuid

import httpx
import pytest
from fastapi import HTTPException
from sqlalchemy.dialects import postgresql

from app.api.deps import get_current_workspace
from app.api.v1.endpoints.youtube import list_video_comments
from app.main import app
from app.schemas.common import APIResponse
from app.schemas.youtube import CommentListData


class FakeResult:
    def __init__(self, *, scalar=None, entity=None, rows=None):
        self.scalar = scalar
        self.entity = entity
        self.rows = rows or []

    def scalar_one(self):
        return self.scalar

    def scalar_one_or_none(self):
        return self.entity

    def scalars(self):
        return SimpleNamespace(all=lambda: self.rows)

    def all(self):
        return [(row, None) if not isinstance(row, tuple) else row for row in self.rows]


class FakeCommentsDatabase:
    def __init__(self, video, comments, total=None):
        self.video = video
        self.comments = comments
        self.total = len(comments) if total is None else total
        self.statements = []

    async def execute(self, statement):
        self.statements.append(statement)
        if len(self.statements) == 1:
            return FakeResult(entity=self.video)
        if len(self.statements) == 2:
            return FakeResult(scalar=self.total)
        return FakeResult(rows=self.comments)


def make_comment(video_id, *, name, text, published_at, suffix):
    return SimpleNamespace(
        id=uuid.uuid4(),
        video_id=video_id,
        youtube_comment_id=f"youtube-comment-{suffix}",
        author_channel_id=f"author-channel-{suffix}",
        author_name=name,
        text=text,
        published_at=published_at,
        processing_status="received",
        created_at=published_at,
    )


def make_workspace():
    return SimpleNamespace(workspace=SimpleNamespace(id=uuid.uuid4()))


@pytest.mark.asyncio
async def test_retrieves_comments_newest_first_with_pagination_metadata():
    workspace = make_workspace()
    video_id = uuid.uuid4()
    newest = datetime(2026, 12, 27, 12, tzinfo=timezone.utc)
    older = datetime(2026, 12, 26, 12, tzinfo=timezone.utc)
    comments = [
        make_comment(video_id, name="Newest", text="new", published_at=newest, suffix="1"),
        make_comment(video_id, name="Older", text="old", published_at=older, suffix="2"),
    ]
    db = FakeCommentsDatabase(SimpleNamespace(id=video_id), comments, total=7)

    response = await list_video_comments(
        video_id=video_id,
        page=2,
        page_size=2,
        search=None,
        workspace=workspace,
        db=db,
    )
    validated = APIResponse[CommentListData].model_validate(response)

    assert validated.data is not None
    assert [item.author_name for item in validated.data.items] == ["Newest", "Older"]
    assert validated.data.page == 2
    assert validated.data.page_size == 2
    assert validated.data.total == 7
    assert validated.data.total_pages == 4


@pytest.mark.asyncio
async def test_empty_comment_list_returns_zero_total():
    workspace = make_workspace()
    video_id = uuid.uuid4()
    db = FakeCommentsDatabase(SimpleNamespace(id=video_id), [], total=0)

    response = await list_video_comments(
        video_id=video_id,
        page=1,
        page_size=20,
        search=None,
        workspace=workspace,
        db=db,
    )
    data = APIResponse[CommentListData].model_validate(response).data

    assert data is not None
    assert data.items == []
    assert data.total == 0
    assert data.total_pages == 0


@pytest.mark.asyncio
async def test_search_is_applied_to_comment_text_and_author():
    workspace = make_workspace()
    video_id = uuid.uuid4()
    db = FakeCommentsDatabase(SimpleNamespace(id=video_id), [], total=1)

    await list_video_comments(
        video_id=video_id,
        page=1,
        page_size=20,
        search="launch_%",
        workspace=workspace,
        db=db,
    )

    compiled = db.statements[1].compile(dialect=postgresql.dialect())
    assert "%launch\\_\\%%" in compiled.params.values()
    assert workspace.workspace.id in compiled.params.values()
    assert video_id in compiled.params.values()


@pytest.mark.asyncio
async def test_video_from_another_workspace_is_not_found():
    workspace = make_workspace()
    video_id = uuid.uuid4()
    db = FakeCommentsDatabase(None, [])

    with pytest.raises(HTTPException) as error:
        await list_video_comments(
            video_id=video_id,
            page=1,
            page_size=20,
            search=None,
            workspace=workspace,
            db=db,
        )

    assert error.value.status_code == 404
    compiled = db.statements[0].compile(dialect=postgresql.dialect())
    assert workspace.workspace.id in compiled.params.values()
    assert video_id in compiled.params.values()


@pytest.mark.asyncio
async def test_unauthenticated_request_is_rejected():
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://testserver",
    ) as client:
        response = await client.get(
            f"/api/v1/youtube/oauth/videos/{uuid.uuid4()}/comments"
        )

    assert response.status_code == 401


@pytest.mark.asyncio
@pytest.mark.parametrize("query", ["page=0", "page_size=0", "page_size=101"])
async def test_invalid_pagination_parameters_are_rejected(query):
    app.dependency_overrides[get_current_workspace] = make_workspace
    try:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://testserver",
        ) as client:
            response = await client.get(
                f"/api/v1/youtube/oauth/videos/{uuid.uuid4()}/comments?{query}"
            )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 422
