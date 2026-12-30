import type { ApiFetch } from "@/lib/channels-api";

export type OverviewStats = {
  connected_channels: number;
  total_videos: number;
  total_comments: number;
  unreplied_comments: number;
  published_replies: number;
  pending_approvals: number;
  abstained_replies: number;
  knowledge_sources: number;
};

export type OverviewAutomation = {
  enabled: boolean;
  poll_seconds: number;
  confidence_threshold: number;
};

export type RecentCommentItem = {
  id: string;
  author_name: string;
  text: string;
  video_title: string;
  published_at: string | null;
  reply_status: string | null;
};

export type RecentReplyItem = {
  id: string;
  comment_id: string;
  author_name: string;
  video_title: string;
  text: string;
  status: string;
  error_message: string | null;
  published_at: string | null;
  updated_at: string | null;
};

export type WorkspaceOverview = {
  workspace_name: string;
  stats: OverviewStats;
  automation: OverviewAutomation;
  recent_comments: RecentCommentItem[];
  recent_replies: RecentReplyItem[];
};

export type PollResult = {
  videos_synced: number;
  new_comments: number;
  auto_published: number;
  queued_for_approval: number;
  abstained: number;
  failed: number;
  confidence_threshold: number;
};

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null;
}

export async function getWorkspaceOverview(
  apiFetch: ApiFetch,
  workspaceId: string,
): Promise<WorkspaceOverview> {
  const response = await apiFetch("/workspaces/overview", {
    headers: { "X-Workspace-ID": workspaceId },
  });
  const payload: unknown = await response.json().catch(() => null);
  if (!response.ok) {
    const message =
      isRecord(payload) && typeof payload.detail === "string"
        ? payload.detail
        : "Unable to load workspace overview.";
    throw new Error(message);
  }
  if (!isRecord(payload) || payload.success !== true || !isRecord(payload.data)) {
    throw new Error("The server returned an invalid overview response.");
  }
  return payload.data as WorkspaceOverview;
}

export type AutomationStatus = {
  enabled: boolean;
  poll_seconds: number;
  confidence_threshold: number;
  max_comments_per_video: number;
  pending_approvals: number;
  published_replies: number;
  abstained_replies: number;
};

export type PendingReplyItem = {
  id: string;
  comment_id: string;
  video_id: string;
  generated_text: string;
  approved_text: string | null;
  status: string;
  youtube_reply_id: string | null;
  error_message: string | null;
  created_at: string | null;
  updated_at: string | null;
  published_at: string | null;
  comment?: {
    id: string;
    youtube_comment_id: string;
    author_name: string;
    text: string;
  };
};

export type PendingRepliesData = {
  items: PendingReplyItem[];
  page: number;
  page_size: number;
  total: number;
  total_pages: number;
};

export type WorkspaceAISettings = {
  auto_reply_enabled: boolean;
  poll_seconds: number;
  confidence_threshold: number;
  max_comments_per_video: number;
  semantic_cache_enabled: boolean;
  semantic_cache_threshold: number;
  semantic_cache_ttl_seconds: number;
  reply_style: "friendly" | "professional" | "casual" | "technical" | "concise";
};

export async function getWorkspaceAISettings(
  apiFetch: ApiFetch,
  workspaceId: string,
): Promise<WorkspaceAISettings> {
  const response = await apiFetch("/automations/settings", {
    headers: { "X-Workspace-ID": workspaceId },
  });
  const payload: unknown = await response.json().catch(() => null);
  if (!response.ok) {
    const message =
      isRecord(payload) && typeof payload.detail === "string"
        ? payload.detail
        : "Unable to load AI settings.";
    throw new Error(message);
  }
  if (!isRecord(payload) || payload.success !== true || !isRecord(payload.data)) {
    throw new Error("The server returned invalid AI settings.");
  }
  return payload.data as WorkspaceAISettings;
}

export async function updateWorkspaceAISettings(
  apiFetch: ApiFetch,
  workspaceId: string,
  updates: Partial<WorkspaceAISettings>,
): Promise<WorkspaceAISettings> {
  const response = await apiFetch("/automations/settings", {
    method: "PATCH",
    headers: {
      "Content-Type": "application/json",
      "X-Workspace-ID": workspaceId,
    },
    body: JSON.stringify(updates),
  });
  const payload: unknown = await response.json().catch(() => null);
  if (!response.ok) {
    const message =
      isRecord(payload) && typeof payload.detail === "string"
        ? payload.detail
        : "Unable to save AI settings.";
    throw new Error(message);
  }
  if (!isRecord(payload) || payload.success !== true || !isRecord(payload.data)) {
    throw new Error("The server returned invalid AI settings.");
  }
  return payload.data as WorkspaceAISettings;
}

export async function getAutomationStatus(
  apiFetch: ApiFetch,
  workspaceId: string,
): Promise<AutomationStatus> {
  const response = await apiFetch("/automations/status", {
    headers: { "X-Workspace-ID": workspaceId },
  });
  const payload: unknown = await response.json().catch(() => null);
  if (!response.ok) {
    const message =
      isRecord(payload) && typeof payload.detail === "string"
        ? payload.detail
        : "Unable to load automation status.";
    throw new Error(message);
  }
  if (!isRecord(payload) || payload.success !== true || !isRecord(payload.data)) {
    throw new Error("The server returned an invalid automation status.");
  }
  return payload.data as AutomationStatus;
}

export async function listPendingReplies(
  apiFetch: ApiFetch,
  workspaceId: string,
  page = 1,
  pageSize = 20,
): Promise<PendingRepliesData> {
  const response = await apiFetch(
    `/comments/pending-replies?page=${page}&page_size=${pageSize}`,
    {
      headers: { "X-Workspace-ID": workspaceId },
    },
  );
  const payload: unknown = await response.json().catch(() => null);
  if (!response.ok) {
    const message =
      isRecord(payload) && typeof payload.detail === "string"
        ? payload.detail
        : "Unable to load pending approvals.";
    throw new Error(message);
  }
  if (!isRecord(payload) || payload.success !== true || !isRecord(payload.data)) {
    throw new Error("The server returned an invalid pending replies list.");
  }
  return payload.data as PendingRepliesData;
}

export async function triggerAutomationPoll(
  apiFetch: ApiFetch,
  workspaceId: string,
  confidenceThreshold?: number,
): Promise<PollResult> {
  const query =
    confidenceThreshold !== undefined
      ? `?confidence_threshold=${encodeURIComponent(String(confidenceThreshold))}`
      : "";
  const response = await apiFetch(`/automations/poll-now${query}`, {
    method: "POST",
    headers: { "X-Workspace-ID": workspaceId },
  });
  const payload: unknown = await response.json().catch(() => null);
  if (!response.ok) {
    const message =
      isRecord(payload) && typeof payload.detail === "string"
        ? payload.detail
        : "Unable to run sync & auto-reply.";
    throw new Error(message);
  }
  if (!isRecord(payload) || payload.success !== true || !isRecord(payload.data)) {
    throw new Error("The server returned an invalid poll response.");
  }
  return payload.data as PollResult;
}
