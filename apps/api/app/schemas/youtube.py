from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class VideoListItem(BaseModel):
    id: UUID
    channel_id: UUID
    youtube_video_id: str
    title: str
    description: str | None
    thumbnail_url: str | None
    published_at: datetime | None
    duration_seconds: int | None
    created_at: datetime
    updated_at: datetime
    channel_title: str
    channel_youtube_channel_id: str
    comment_count: int


class VideoListData(BaseModel):
    items: list[VideoListItem]
    page: int
    page_size: int
    total: int
    total_pages: int


class CommentReplySummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    comment_id: UUID
    video_id: UUID
    generated_text: str
    approved_text: str | None
    status: str
    youtube_reply_id: str | None
    error_message: str | None
    published_at: datetime | None
    created_at: datetime
    updated_at: datetime


class CommentListItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    video_id: UUID
    youtube_comment_id: str
    author_channel_id: str | None
    author_name: str
    text: str
    published_at: datetime | None
    processing_status: str
    created_at: datetime
    reply: CommentReplySummary | None = None


class CommentListData(BaseModel):
    items: list[CommentListItem]
    page: int
    page_size: int
    total: int
    total_pages: int


class ReplyEditRequest(BaseModel):
    approved_text: str = Field(min_length=1, max_length=10000)


class PublishReplyRequest(BaseModel):
    approved: bool = True


class ThreadReplyDraftRequest(BaseModel):
    reply_text: str = Field(min_length=1, max_length=10000)
    author_name: str = Field(default="", max_length=255)


class ThreadReplyPublishRequest(BaseModel):
    text: str = Field(min_length=1, max_length=10000)
    approved: bool = True
