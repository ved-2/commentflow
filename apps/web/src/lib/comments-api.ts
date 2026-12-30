import type { ApiFetch } from "@/lib/channels-api";

export type CommentItem = {
  id: string;
  video_id: string;
  youtube_comment_id: string;
  author_channel_id: string | null;
  author_name: string;
  text: string;
  published_at: string | null;
  processing_status: string;
  created_at: string;
  reply?: ReplyDraft | null;
};

export type CommentListData = {
  items: CommentItem[];
  page: number;
  page_size: number;
  total: number;
  total_pages: number;
};

export type CommentListQuery = {
  page: number;
  pageSize: number;
  search: string;
};

export type CommentSyncResult = {
  video_id: string;
  total_fetched: number;
  created: number;
  invalid?: number;
  duplicates?: number;
  skipped: number;
  message: string;
};

export type ReplyDraft = {
  id: string;
  comment_id: string;
  video_id: string;
  generated_text: string;
  approved_text: string | null;
  status: string;
  youtube_reply_id: string | null;
  error_message: string | null;
  published_at: string | null;
};

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null;
}

function isNullableString(value: unknown): value is string | null {
  return typeof value === "string" || value === null;
}

function isComment(value: unknown): value is CommentItem {
  return (
    isRecord(value) &&
    typeof value.id === "string" &&
    typeof value.video_id === "string" &&
    typeof value.youtube_comment_id === "string" &&
    isNullableString(value.author_channel_id) &&
    typeof value.author_name === "string" &&
    typeof value.text === "string" &&
    isNullableString(value.published_at) &&
    typeof value.processing_status === "string" &&
    typeof value.created_at === "string"
  );
}

function isCommentListData(value: unknown): value is CommentListData {
  return (
    isRecord(value) &&
    Array.isArray(value.items) &&
    value.items.every(isComment) &&
    typeof value.page === "number" &&
    typeof value.page_size === "number" &&
    typeof value.total === "number" &&
    typeof value.total_pages === "number"
  );
}

function isSyncResult(value: unknown): value is CommentSyncResult {
  return (
    isRecord(value) &&
    typeof value.video_id === "string" &&
    typeof value.total_fetched === "number" &&
    typeof value.created === "number" &&
    typeof value.skipped === "number" &&
    typeof value.message === "string"
  );
}

function getErrorMessage(payload: unknown, status: number): string {
  if (isRecord(payload)) {
    if (typeof payload.detail === "string") {
      return payload.detail;
    }

    if (typeof payload.message === "string") {
      return payload.message;
    }
  }

  return `Request failed (${status}). Please try again.`;
}

async function readResponse(response: Response): Promise<unknown> {
  let payload: unknown;

  try {
    payload = await response.json();
  } catch {
    payload = null;
  }

  if (!response.ok) {
    throw new Error(getErrorMessage(payload, response.status));
  }

  if (payload === null) {
    throw new Error("The server returned an invalid response.");
  }

  return payload;
}

export async function listComments(
  apiFetch: ApiFetch,
  workspaceId: string,
  videoId: string,
  query: CommentListQuery,
): Promise<CommentListData> {
  const params = new URLSearchParams({
    page: String(query.page),
    page_size: String(query.pageSize),
  });

  if (query.search) {
    params.set("search", query.search);
  }

  const response = await apiFetch(
    `/youtube/oauth/videos/${encodeURIComponent(videoId)}/comments?${params.toString()}`,
    {
      headers: { "X-Workspace-ID": workspaceId },
    },
  );
  const payload = await readResponse(response);

  if (
    !isRecord(payload) ||
    payload.success !== true ||
    !isCommentListData(payload.data)
  ) {
    throw new Error("The server returned an invalid comment list.");
  }

  return payload.data;
}

export async function syncComments(
  apiFetch: ApiFetch,
  workspaceId: string,
  videoId: string,
): Promise<CommentSyncResult> {
  const response = await apiFetch(
    `/youtube/oauth/videos/${encodeURIComponent(videoId)}/comments/sync`,
    {
      method: "POST",
      headers: { "X-Workspace-ID": workspaceId },
    },
  );
  const payload = await readResponse(response);

  if (
    !isRecord(payload) ||
    payload.success !== true ||
    !isSyncResult(payload.data)
  ) {
    throw new Error("The server returned an invalid synchronization result.");
  }

  return payload.data;
}

async function replyRequest(
  apiFetch: ApiFetch,
  workspaceId: string,
  path: string,
  init?: RequestInit,
): Promise<ReplyDraft> {
  const response = await apiFetch(path, {
    ...init,
    headers: { ...(init?.headers ?? {}), "X-Workspace-ID": workspaceId },
  });
  const payload = await readResponse(response);
  if (!isRecord(payload) || payload.success !== true || !isRecord(payload.data)) {
    throw new Error("The server returned an invalid reply response.");
  }
  return payload.data as ReplyDraft;
}

export function generateReplyDraft(apiFetch: ApiFetch, workspaceId: string, commentId: string) {
  return replyRequest(apiFetch, workspaceId, `/comments/${encodeURIComponent(commentId)}/draft`, { method: "POST" });
}

export function updateReply(apiFetch: ApiFetch, workspaceId: string, commentId: string, approvedText: string) {
  return replyRequest(apiFetch, workspaceId, `/comments/${encodeURIComponent(commentId)}/reply`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ approved_text: approvedText }),
  });
}

export type YouTubeThreadReply = {
  id: string;
  author_name: string;
  author_channel_id: string | null;
  text: string;
  like_count: number;
  published_at: string | null;
  is_channel_owner: boolean;
};

export type YouTubeThreadRepliesData = {
  items: YouTubeThreadReply[];
  total: number;
};

export type ThreadReplyDraftData = {
  generated_text: string;
  generation_status: string;
  is_abstained: boolean;
  abstention_reason: string | null;
};

export type VideoKnowledgeSource = {
  id: string;
  video_id: string | null;
  name: string;
  source_type: string;
  original_filename: string | null;
  status: string;
  error_message: string | null;
  chunk_count: number;
  created_at: string | null;
  updated_at: string | null;
};

export async function listVideoKnowledgeSources(
  apiFetch: ApiFetch,
  workspaceId: string,
  videoId: string,
): Promise<VideoKnowledgeSource[]> {
  const response = await apiFetch(
    `/knowledge/videos/${encodeURIComponent(videoId)}/sources`,
    {
      headers: { "X-Workspace-ID": workspaceId },
    },
  );
  const payload = await readResponse(response);
  if (
    !isRecord(payload) ||
    payload.success !== true ||
    !isRecord(payload.data) ||
    !Array.isArray(payload.data.items)
  ) {
    throw new Error("The server returned an invalid knowledge sources list.");
  }
  return payload.data.items as VideoKnowledgeSource[];
}

export async function uploadVideoDocument(
  apiFetch: ApiFetch,
  workspaceId: string,
  videoId: string,
  file: File,
): Promise<{
  source_id: string;
  document_id: string;
  name: string;
  source_type: string;
  chunk_count: number;
  embedded_count: number;
}> {
  const formData = new FormData();
  formData.append("file", file);
  const response = await apiFetch(
    `/knowledge/videos/${encodeURIComponent(videoId)}/documents`,
    {
      method: "POST",
      headers: { "X-Workspace-ID": workspaceId },
      body: formData,
    },
  );
  const payload = await readResponse(response);
  if (!isRecord(payload) || payload.success !== true || !isRecord(payload.data)) {
    throw new Error("The server returned an invalid upload response.");
  }
  return payload.data as {
    source_id: string;
    document_id: string;
    name: string;
    source_type: string;
    chunk_count: number;
    embedded_count: number;
  };
}

export async function deleteVideoKnowledgeSource(
  apiFetch: ApiFetch,
  workspaceId: string,
  videoId: string,
  sourceId: string,
): Promise<void> {
  const response = await apiFetch(
    `/knowledge/videos/${encodeURIComponent(videoId)}/sources/${encodeURIComponent(sourceId)}`,
    {
      method: "DELETE",
      headers: { "X-Workspace-ID": workspaceId },
    },
  );
  await readResponse(response);
}

export function publishReply(apiFetch: ApiFetch, workspaceId: string, commentId: string) {
  return replyRequest(apiFetch, workspaceId, `/comments/${encodeURIComponent(commentId)}/publish`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ approved: true }),
  });
}

export async function generateThreadReplyDraft(
  apiFetch: ApiFetch,
  workspaceId: string,
  commentId: string,
  replyText: string,
  authorName: string,
): Promise<ThreadReplyDraftData> {
  const response = await apiFetch(
    `/comments/${encodeURIComponent(commentId)}/thread-replies/draft`,
    {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "X-Workspace-ID": workspaceId,
      },
      body: JSON.stringify({
        reply_text: replyText,
        author_name: authorName,
      }),
    },
  );
  const payload = await readResponse(response);
  if (!isRecord(payload) || payload.success !== true || !isRecord(payload.data)) {
    throw new Error("The server returned an invalid reply draft.");
  }
  return payload.data as ThreadReplyDraftData;
}

export async function publishThreadReply(
  apiFetch: ApiFetch,
  workspaceId: string,
  commentId: string,
  text: string,
): Promise<{ youtube_reply_id: string | null; text: string }> {
  const response = await apiFetch(
    `/comments/${encodeURIComponent(commentId)}/thread-replies/publish`,
    {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "X-Workspace-ID": workspaceId,
      },
      body: JSON.stringify({ text, approved: true }),
    },
  );
  const payload = await readResponse(response);
  if (!isRecord(payload) || payload.success !== true || !isRecord(payload.data)) {
    throw new Error("The server returned an invalid publish response.");
  }
  return payload.data as { youtube_reply_id: string | null; text: string };
}

export async function listCommentThreadReplies(
  apiFetch: ApiFetch,
  workspaceId: string,
  commentId: string,
): Promise<YouTubeThreadRepliesData> {
  const response = await apiFetch(
    `/comments/${encodeURIComponent(commentId)}/thread-replies`,
    {
      headers: { "X-Workspace-ID": workspaceId },
    },
  );
  const payload = await readResponse(response);
  if (
    !isRecord(payload) ||
    payload.success !== true ||
    !isRecord(payload.data) ||
    !Array.isArray(payload.data.items)
  ) {
    throw new Error("The server returned an invalid replies response.");
  }
  return payload.data as YouTubeThreadRepliesData;
}
