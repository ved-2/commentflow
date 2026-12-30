import type { ApiFetch } from "@/lib/channels-api";

export type YouTubeVideo = {
  id: string;
  channel_id: string;
  youtube_video_id: string;
  title: string;
  description: string | null;
  thumbnail_url: string | null;
  published_at: string | null;
  duration_seconds: number | null;
  created_at: string;
  updated_at: string;
  channel_title: string;
  channel_youtube_channel_id: string;
  comment_count: number;
};

export type VideoListData = {
  items: YouTubeVideo[];
  page: number;
  page_size: number;
  total: number;
  total_pages: number;
};

export type VideoListQuery = {
  page: number;
  pageSize: number;
  channelId: string;
  search: string;
};

const videoRequests = new Map<string, Promise<VideoListData>>();

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null;
}

function isNullableString(value: unknown): value is string | null {
  return typeof value === "string" || value === null;
}

function isVideo(value: unknown): value is YouTubeVideo {
  return (
    isRecord(value) &&
    typeof value.id === "string" &&
    typeof value.channel_id === "string" &&
    typeof value.youtube_video_id === "string" &&
    typeof value.title === "string" &&
    isNullableString(value.description) &&
    isNullableString(value.thumbnail_url) &&
    isNullableString(value.published_at) &&
    (typeof value.duration_seconds === "number" ||
      value.duration_seconds === null) &&
    typeof value.created_at === "string" &&
    typeof value.updated_at === "string" &&
    typeof value.channel_title === "string" &&
    typeof value.channel_youtube_channel_id === "string" &&
    typeof value.comment_count === "number"
  );
}

function isVideoListData(value: unknown): value is VideoListData {
  return (
    isRecord(value) &&
    Array.isArray(value.items) &&
    value.items.every(isVideo) &&
    typeof value.page === "number" &&
    typeof value.page_size === "number" &&
    typeof value.total === "number" &&
    typeof value.total_pages === "number"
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

async function fetchVideos(
  apiFetch: ApiFetch,
  workspaceId: string,
  query: VideoListQuery,
): Promise<VideoListData> {
  const params = new URLSearchParams({
    page: String(query.page),
    page_size: String(query.pageSize),
  });

  if (query.channelId) {
    params.set("channel_id", query.channelId);
  }

  if (query.search) {
    params.set("search", query.search);
  }

  const response = await apiFetch(
    `/youtube/oauth/videos?${params.toString()}`,
    {
      headers: { "X-Workspace-ID": workspaceId },
    },
  );
  const payload = await readResponse(response);

  if (
    !isRecord(payload) ||
    payload.success !== true ||
    !isVideoListData(payload.data)
  ) {
    throw new Error("The server returned an invalid video list.");
  }

  return payload.data;
}

export function listVideos(
  apiFetch: ApiFetch,
  userId: string,
  workspaceId: string,
  query: VideoListQuery,
): Promise<VideoListData> {
  const requestKey = [
    userId,
    workspaceId,
    query.page,
    query.pageSize,
    query.channelId,
    query.search,
  ].join(":");
  const currentRequest = videoRequests.get(requestKey);

  if (currentRequest) {
    return currentRequest;
  }

  const request = fetchVideos(apiFetch, workspaceId, query).finally(() => {
    if (videoRequests.get(requestKey) === request) {
      videoRequests.delete(requestKey);
    }
  });

  videoRequests.set(requestKey, request);
  return request;
}
