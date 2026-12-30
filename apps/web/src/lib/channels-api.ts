import type { Workspace } from "@/lib/workspaces-api";

export type YouTubeChannel = {
  id: string;
  youtube_channel_id: string;
  title: string;
  custom_url: string | null;
  thumbnail_url: string | null;
  connected_at: string | null;
};

export type ChannelSyncResult = {
  id: string;
  youtube_channel_id: string;
  title: string;
  custom_url: string | null;
  thumbnail_url: string | null;
  is_active: boolean;
};

export type VideoSyncResult = {
  channel_id: string;
  total_fetched: number;
  created: number;
  updated: number;
  skipped: number;
  message: string;
};

export type YouTubeAuthorization = {
  authorization_url: string;
  message: string;
};

export type ApiFetch = (
  path: string,
  init?: RequestInit,
) => Promise<Response>;

const workspaceRequests = new Map<string, Promise<Workspace[]>>();
const channelRequests = new Map<string, Promise<YouTubeChannel[]>>();

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null;
}

function isWorkspace(value: unknown): value is Workspace {
  return (
    isRecord(value) &&
    typeof value.id === "string" &&
    typeof value.name === "string" &&
    typeof value.slug === "string" &&
    typeof value.role === "string"
  );
}

function isChannel(value: unknown): value is YouTubeChannel {
  return (
    isRecord(value) &&
    typeof value.id === "string" &&
    typeof value.youtube_channel_id === "string" &&
    typeof value.title === "string" &&
    (typeof value.custom_url === "string" || value.custom_url === null) &&
    (typeof value.thumbnail_url === "string" ||
      value.thumbnail_url === null) &&
    (typeof value.connected_at === "string" || value.connected_at === null)
  );
}

function isChannelSyncResult(value: unknown): value is ChannelSyncResult {
  return (
    isRecord(value) &&
    typeof value.id === "string" &&
    typeof value.youtube_channel_id === "string" &&
    typeof value.title === "string" &&
    (typeof value.custom_url === "string" || value.custom_url === null) &&
    (typeof value.thumbnail_url === "string" ||
      value.thumbnail_url === null) &&
    typeof value.is_active === "boolean"
  );
}

function isVideoSyncResult(value: unknown): value is VideoSyncResult {
  return (
    isRecord(value) &&
    typeof value.channel_id === "string" &&
    typeof value.total_fetched === "number" &&
    typeof value.created === "number" &&
    typeof value.updated === "number" &&
    typeof value.skipped === "number" &&
    typeof value.message === "string"
  );
}

function isAuthorization(value: unknown): value is YouTubeAuthorization {
  if (
    !isRecord(value) ||
    value.success !== true ||
    typeof value.authorization_url !== "string" ||
    value.authorization_url.length === 0 ||
    typeof value.message !== "string"
  ) {
    return false;
  }

  try {
    return new URL(value.authorization_url).protocol === "https:";
  } catch {
    return false;
  }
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

function parseEnvelope<T>(
  payload: unknown,
  isData: (value: unknown) => value is T,
): T {
  if (
    !isRecord(payload) ||
    payload.success !== true ||
    !isData(payload.data)
  ) {
    throw new Error("The server returned an invalid response.");
  }

  return payload.data;
}

async function fetchWorkspaces(
  apiFetch: ApiFetch,
): Promise<Workspace[]> {
  const response = await apiFetch("/workspaces");
  const payload = await readResponse(response);

  if (!Array.isArray(payload) || !payload.every(isWorkspace)) {
    throw new Error("The server returned an invalid workspace list.");
  }

  return payload;
}

export function listWorkspaces(
  apiFetch: ApiFetch,
  userId: string,
): Promise<Workspace[]> {
  const currentRequest = workspaceRequests.get(userId);

  if (currentRequest) {
    return currentRequest;
  }

  const request = fetchWorkspaces(apiFetch).finally(() => {
    if (workspaceRequests.get(userId) === request) {
      workspaceRequests.delete(userId);
    }
  });

  workspaceRequests.set(userId, request);
  return request;
}

async function fetchChannels(
  apiFetch: ApiFetch,
  workspaceId: string,
): Promise<YouTubeChannel[]> {
  const response = await apiFetch("/youtube/oauth/channels", {
    headers: { "X-Workspace-ID": workspaceId },
  });
  const payload = await readResponse(response);
  const channels = parseEnvelope(
    payload,
    (value): value is YouTubeChannel[] =>
      Array.isArray(value) && value.every(isChannel),
  );

  return channels;
}

export function listChannels(
  apiFetch: ApiFetch,
  userId: string,
  workspaceId: string,
): Promise<YouTubeChannel[]> {
  const requestKey = `${userId}:${workspaceId}`;
  const currentRequest = channelRequests.get(requestKey);

  if (currentRequest) {
    return currentRequest;
  }

  const request = fetchChannels(apiFetch, workspaceId).finally(() => {
    if (channelRequests.get(requestKey) === request) {
      channelRequests.delete(requestKey);
    }
  });

  channelRequests.set(requestKey, request);
  return request;
}

export async function connectYouTube(
  apiFetch: ApiFetch,
  workspaceId: string,
): Promise<YouTubeAuthorization> {
  const response = await apiFetch("/youtube/oauth/connect", {
    headers: { "X-Workspace-ID": workspaceId },
  });
  const payload = await readResponse(response);

  if (!isAuthorization(payload)) {
    throw new Error("The server returned an invalid authorization URL.");
  }

  return {
    authorization_url: payload.authorization_url,
    message: payload.message,
  };
}

export async function syncChannel(
  apiFetch: ApiFetch,
  workspaceId: string,
  channelId: string,
): Promise<ChannelSyncResult> {
  const response = await apiFetch(
    `/youtube/oauth/channels/${encodeURIComponent(channelId)}/sync`,
    {
      method: "POST",
      headers: { "X-Workspace-ID": workspaceId },
    },
  );
  const payload = await readResponse(response);

  return parseEnvelope(payload, isChannelSyncResult);
}

export async function syncChannelVideos(
  apiFetch: ApiFetch,
  workspaceId: string,
  channelId: string,
): Promise<VideoSyncResult> {
  const response = await apiFetch(
    `/youtube/oauth/channels/${encodeURIComponent(channelId)}/videos/sync`,
    {
      method: "POST",
      headers: { "X-Workspace-ID": workspaceId },
    },
  );
  const payload = await readResponse(response);

  return parseEnvelope(payload, isVideoSyncResult);
}
