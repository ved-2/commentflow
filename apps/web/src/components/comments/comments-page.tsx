"use client";

import {
  AlertCircle,
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  FileText,
  MessageSquare,
  RefreshCw,
  Search,
  Sparkles,
  Trash2,
  Upload,
  Video,
  X,
} from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";

import { useAuth } from "@/components/auth/auth-provider";
import {
  deleteVideoKnowledgeSource,
  generateReplyDraft,
  generateThreadReplyDraft,
  listComments,
  listCommentThreadReplies,
  listVideoKnowledgeSources,
  publishReply,
  publishThreadReply,
  syncComments,
  updateReply,
  uploadVideoDocument,
  type CommentItem,
  type CommentListData,
  type ReplyDraft,
  type ThreadReplyDraftData,
  type VideoKnowledgeSource,
  type YouTubeThreadReply,
} from "@/lib/comments-api";
import type { ApiFetch } from "@/lib/channels-api";
import { listWorkspaces } from "@/lib/channels-api";
import { listVideos, type YouTubeVideo } from "@/lib/videos-api";
import type { Workspace } from "@/lib/workspaces-api";

type Feedback = {
  kind: "success" | "error";
  message: string;
};

function getErrorMessage(error: unknown): string {
  return error instanceof Error
    ? error.message
    : "Something went wrong. Please try again.";
}

function formatDate(value: string | null): string {
  if (!value) return "Date unavailable";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "Date unavailable";
  return new Intl.DateTimeFormat(undefined, {
    dateStyle: "medium",
    timeStyle: "short",
  }).format(date);
}

function getInitials(name: string): string {
  const words = name.trim().split(/\s+/).filter(Boolean);
  if (words.length === 0) return "?";
  return words
    .slice(0, 2)
    .map((word) => word[0]?.toUpperCase() ?? "")
    .join("");
}

function statusLabel(status: string): string {
  return status.replace(/[_-]+/g, " ");
}

function CommentSkeleton() {
  return (
    <div className="space-y-4" aria-busy="true" aria-label="Loading comments">
      {Array.from({ length: 4 }, (_, index) => (
        <div
          key={index}
          className="h-40 animate-pulse rounded-2xl border border-zinc-200 bg-white dark:border-zinc-800/80 dark:bg-zinc-900/60"
        />
      ))}
    </div>
  );
}

function ThreadReplyCard({
  item,
  commentId,
  apiFetch,
  workspaceId,
  onPublished,
}: {
  item: YouTubeThreadReply;
  commentId: string;
  apiFetch: ApiFetch;
  workspaceId: string;
  onPublished: () => void;
}) {
  const [draft, setDraft] = useState<ThreadReplyDraftData | null>(null);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [published, setPublished] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleGenerate = async () => {
    setBusy(true);
    setError(null);
    setPublished(false);
    try {
      const next = await generateThreadReplyDraft(
        apiFetch,
        workspaceId,
        commentId,
        item.text,
        item.author_name,
      );
      setDraft(next);
      setText(next.generated_text);
    } catch (nextError: unknown) {
      setError(getErrorMessage(nextError));
    } finally {
      setBusy(false);
    }
  };

  const handlePublish = async () => {
    if (!text.trim()) return;
    setBusy(true);
    setError(null);
    try {
      await publishThreadReply(apiFetch, workspaceId, commentId, text.trim());
      setPublished(true);
      onPublished();
    } catch (nextError: unknown) {
      setError(getErrorMessage(nextError));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div
      className={`rounded-xl border p-3.5 ${
        item.is_channel_owner
          ? "border-emerald-200 bg-emerald-50/50 dark:border-emerald-500/20 dark:bg-emerald-500/5"
          : "border-zinc-200 bg-zinc-50/70 dark:border-zinc-800/80 dark:bg-zinc-950/40"
      }`}
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <span className="text-xs font-semibold text-zinc-950 dark:text-white">
            {item.author_name}
          </span>
          {item.is_channel_owner && (
            <span className="rounded-full border border-emerald-200 bg-emerald-50 px-2 py-0.5 text-[10px] font-medium text-emerald-700 dark:border-emerald-500/30 dark:bg-emerald-500/15 dark:text-emerald-400">
              Creator
            </span>
          )}
        </div>
        <span className="text-[11px] text-zinc-400 dark:text-zinc-500">
          {formatDate(item.published_at)}
        </span>
      </div>

      <p className="mt-1.5 whitespace-pre-wrap break-words text-sm leading-relaxed text-zinc-700 dark:text-zinc-300">
        {item.text}
      </p>

      {item.like_count > 0 && (
        <p className="mt-1.5 text-[11px] text-zinc-400 dark:text-zinc-500">
          {item.like_count} {item.like_count === 1 ? "like" : "likes"}
        </p>
      )}

      {!item.is_channel_owner && (
        <div className="mt-3 border-t border-zinc-200/80 pt-2.5 dark:border-zinc-800/80">
          {published ? (
            <p className="inline-flex items-center gap-1.5 text-xs font-medium text-emerald-700 dark:text-emerald-400">
              <CheckCircle2 size={13} />
              Reply published to this thread.
            </p>
          ) : !draft ? (
            <button
              type="button"
              disabled={busy}
              onClick={() => void handleGenerate()}
              className="inline-flex h-8 cursor-pointer items-center gap-1.5 rounded-full border border-zinc-200 bg-white px-3 text-xs font-medium text-zinc-700 transition-colors hover:bg-zinc-100 disabled:opacity-50 dark:border-zinc-700 dark:bg-zinc-900 dark:text-zinc-200 dark:hover:bg-zinc-800"
            >
              <Sparkles size={12} />
              {busy ? "Generating…" : "Generate draft"}
            </button>
          ) : draft.is_abstained ? (
            <div className="space-y-2">
              <p className="text-xs text-red-700 dark:text-red-400">
                {draft.abstention_reason ||
                  "No reply generated because the knowledge evidence was insufficient."}
              </p>
              <button
                type="button"
                disabled={busy}
                onClick={() => void handleGenerate()}
                className="inline-flex h-8 cursor-pointer items-center gap-1.5 rounded-full border border-zinc-200 bg-white px-3 text-xs font-medium text-zinc-700 hover:bg-zinc-100 disabled:opacity-50 dark:border-zinc-700 dark:bg-zinc-900 dark:text-zinc-200 dark:hover:bg-zinc-800"
              >
                {busy ? "Retrying…" : "Retry draft"}
              </button>
            </div>
          ) : (
            <div className="space-y-2.5">
              <label className="block text-[11px] font-medium text-zinc-500 dark:text-zinc-400">
                Reply to {item.author_name}
              </label>
              <textarea
                value={text}
                onChange={(event) => setText(event.target.value)}
                disabled={busy}
                rows={2}
                className="w-full rounded-xl border border-zinc-200 bg-white p-2.5 text-xs leading-relaxed text-zinc-900 outline-none focus:border-zinc-400 disabled:opacity-50 dark:border-zinc-700 dark:bg-zinc-900 dark:text-white dark:focus:border-zinc-500"
              />
              <div className="flex flex-wrap gap-2">
                <button
                  type="button"
                  disabled={busy || !text.trim()}
                  onClick={() => void handlePublish()}
                  className="inline-flex h-8 cursor-pointer items-center rounded-full bg-zinc-950 px-3.5 text-xs font-semibold text-white transition-colors hover:bg-zinc-800 disabled:opacity-50 dark:bg-white dark:text-zinc-950 dark:hover:bg-zinc-200"
                >
                  {busy ? "Publishing…" : "Publish reply"}
                </button>
                <button
                  type="button"
                  disabled={busy}
                  onClick={() => void handleGenerate()}
                  className="inline-flex h-8 cursor-pointer items-center rounded-full border border-zinc-200 bg-white px-3 text-xs font-medium text-zinc-700 hover:bg-zinc-100 disabled:opacity-50 dark:border-zinc-700 dark:bg-zinc-900 dark:text-zinc-200 dark:hover:bg-zinc-800"
                >
                  Regenerate
                </button>
              </div>
            </div>
          )}
          {error && (
            <p className="mt-1.5 text-xs text-red-700 dark:text-red-400">
              {error}
            </p>
          )}
        </div>
      )}
    </div>
  );
}

function CommentCard({
  comment,
  videoTitle,
  apiFetch,
  workspaceId,
}: {
  comment: CommentItem;
  videoTitle: string;
  apiFetch: ApiFetch;
  workspaceId: string;
}) {
  const [reply, setReply] = useState<ReplyDraft | null>(comment.reply ?? null);
  const [text, setText] = useState(
    comment.reply?.approved_text ?? comment.reply?.generated_text ?? "",
  );
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [threadOpen, setThreadOpen] = useState(false);
  const [threadReplies, setThreadReplies] = useState<
    YouTubeThreadReply[] | null
  >(null);
  const [threadLoading, setThreadLoading] = useState(false);
  const [threadError, setThreadError] = useState<string | null>(null);

  const loadThreadReplies = async () => {
    setThreadLoading(true);
    setThreadError(null);
    try {
      const data = await listCommentThreadReplies(
        apiFetch,
        workspaceId,
        comment.id,
      );
      setThreadReplies(data.items);
    } catch (nextError: unknown) {
      setThreadError(getErrorMessage(nextError));
    } finally {
      setThreadLoading(false);
    }
  };

  const toggleThread = () => {
    const nextOpen = !threadOpen;
    setThreadOpen(nextOpen);
    if (nextOpen && threadReplies === null && !threadLoading) {
      void loadThreadReplies();
    }
  };

  const badge = (() => {
    if (reply?.status === "published") {
      return {
        label: "Replied",
        className:
          "border-emerald-200 bg-emerald-50 text-emerald-700 dark:border-emerald-500/30 dark:bg-emerald-500/15 dark:text-emerald-400",
      };
    }
    if (reply?.status === "approved") {
      return {
        label: "Approved",
        className:
          "border-sky-200 bg-sky-50 text-sky-700 dark:border-sky-500/30 dark:bg-sky-500/15 dark:text-sky-400",
      };
    }
    if (reply?.status === "draft") {
      return {
        label: "Draft ready",
        className:
          "border-amber-200 bg-amber-50 text-amber-700 dark:border-amber-500/30 dark:bg-amber-500/15 dark:text-amber-400",
      };
    }
    if (reply?.status === "abstained") {
      return {
        label: "Needs review",
        className:
          "border-red-200 bg-red-50 text-red-700 dark:border-red-500/30 dark:bg-red-500/15 dark:text-red-400",
      };
    }
    if (reply?.status === "failed") {
      return {
        label: "Failed",
        className:
          "border-red-200 bg-red-50 text-red-700 dark:border-red-500/30 dark:bg-red-500/15 dark:text-red-400",
      };
    }
    return {
      label: statusLabel(comment.processing_status),
      className:
        "border-zinc-200 bg-zinc-100 text-zinc-600 dark:border-zinc-700 dark:bg-zinc-800 dark:text-zinc-300",
    };
  })();

  const run = async (action: () => Promise<ReplyDraft>) => {
    setBusy(true);
    setError(null);
    try {
      const next = await action();
      setReply(next);
      setText(next.approved_text ?? next.generated_text);
      if (next.status === "published" && threadOpen) {
        void loadThreadReplies();
      }
    } catch (nextError: unknown) {
      setError(getErrorMessage(nextError));
    } finally {
      setBusy(false);
    }
  };

  return (
    <article className="rounded-2xl border border-zinc-200 bg-white p-5 transition-colors hover:border-zinc-300 dark:border-zinc-800/80 dark:bg-zinc-900/60 dark:hover:border-zinc-700">
      <div className="flex items-start gap-3.5">
        <div
          className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-zinc-100 text-xs font-semibold text-zinc-700 dark:bg-zinc-800 dark:text-zinc-200"
          aria-hidden="true"
        >
          {getInitials(comment.author_name)}
        </div>

        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-start justify-between gap-2">
            <div className="min-w-0">
              <p className="truncate text-sm font-semibold text-zinc-950 dark:text-white">
                {comment.author_name}
              </p>
              <p className="mt-0.5 flex items-center gap-1.5 text-xs text-zinc-500 dark:text-zinc-400">
                <Video size={12} aria-hidden="true" className="shrink-0" />
                <span className="truncate">{videoTitle}</span>
              </p>
            </div>
            <span
              className={`inline-flex w-fit shrink-0 items-center rounded-full border px-2.5 py-0.5 text-[11px] font-medium capitalize ${badge.className}`}
            >
              {badge.label}
            </span>
          </div>

          <p className="mt-3.5 whitespace-pre-wrap break-words text-sm leading-relaxed text-zinc-800 dark:text-zinc-200">
            {comment.text}
          </p>

          {/* Reply area */}
          <div className="mt-4 border-t border-zinc-100 pt-4 dark:border-zinc-800/80">
            {!reply ? (
              <button
                type="button"
                disabled={busy}
                onClick={() =>
                  void run(() =>
                    generateReplyDraft(apiFetch, workspaceId, comment.id),
                  )
                }
                className="inline-flex h-9 cursor-pointer items-center gap-1.5 rounded-full bg-zinc-950 px-4 text-xs font-semibold text-white transition-colors hover:bg-zinc-800 disabled:opacity-50 dark:bg-white dark:text-zinc-950 dark:hover:bg-zinc-200"
              >
                <Sparkles size={13} />
                {busy ? "Generating…" : "Generate reply draft"}
              </button>
            ) : reply.status === "published" ? (
              <div className="rounded-xl border border-emerald-200 bg-emerald-50/60 p-3.5 dark:border-emerald-500/20 dark:bg-emerald-500/5">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="inline-flex items-center gap-1.5 text-[11px] font-semibold text-emerald-700 dark:text-emerald-400">
                    <CheckCircle2 size={13} />
                    Published reply
                  </span>
                  {reply.published_at && (
                    <span className="text-[11px] text-emerald-700/80 dark:text-emerald-400/80">
                      {formatDate(reply.published_at)}
                    </span>
                  )}
                </div>
                <p className="mt-2 whitespace-pre-wrap break-words text-sm leading-relaxed text-zinc-800 dark:text-zinc-200">
                  {reply.approved_text ?? reply.generated_text}
                </p>
              </div>
            ) : reply.status === "abstained" || reply.status === "failed" ? (
              <div className="space-y-2.5">
                <p className="text-xs leading-relaxed text-red-700 dark:text-red-400">
                  {reply.error_message ||
                    "No reply generated because the knowledge evidence was insufficient."}
                </p>
                <button
                  type="button"
                  disabled={busy}
                  onClick={() =>
                    void run(() =>
                      generateReplyDraft(apiFetch, workspaceId, comment.id),
                    )
                  }
                  className="inline-flex h-8 cursor-pointer items-center gap-1.5 rounded-full border border-zinc-200 bg-white px-3.5 text-xs font-medium text-zinc-700 transition-colors hover:bg-zinc-50 disabled:opacity-50 dark:border-zinc-700 dark:bg-zinc-900 dark:text-zinc-200 dark:hover:bg-zinc-800"
                >
                  <RefreshCw size={12} className={busy ? "animate-spin" : ""} />
                  {busy ? "Retrying…" : "Retry draft"}
                </button>
              </div>
            ) : (
              <div className="space-y-2.5">
                {reply.error_message && (
                  <p className="rounded-lg border border-amber-200 bg-amber-50/70 px-3 py-2 text-xs leading-relaxed text-amber-800 dark:border-amber-500/30 dark:bg-amber-500/10 dark:text-amber-300">
                    {reply.error_message}
                  </p>
                )}
                <label className="block text-xs font-medium text-zinc-500 dark:text-zinc-400">
                  Review and edit reply
                </label>
                <textarea
                  value={text}
                  onChange={(event) => setText(event.target.value)}
                  disabled={busy}
                  rows={3}
                  className="w-full rounded-xl border border-zinc-200 bg-zinc-50/50 p-3 text-sm leading-relaxed text-zinc-900 outline-none focus:border-zinc-400 focus:bg-white disabled:opacity-50 dark:border-zinc-700 dark:bg-zinc-950/60 dark:text-white dark:focus:border-zinc-500 dark:focus:bg-zinc-900"
                />
                <div className="flex flex-wrap gap-2">
                  <button
                    type="button"
                    disabled={busy || !text.trim()}
                    onClick={() =>
                      void run(() =>
                        updateReply(
                          apiFetch,
                          workspaceId,
                          comment.id,
                          text.trim(),
                        ),
                      )
                    }
                    className="inline-flex h-8 cursor-pointer items-center rounded-full border border-zinc-200 bg-white px-3.5 text-xs font-medium text-zinc-700 transition-colors hover:bg-zinc-50 disabled:opacity-50 dark:border-zinc-700 dark:bg-zinc-900 dark:text-zinc-200 dark:hover:bg-zinc-800"
                  >
                    Save approval
                  </button>
                  <button
                    type="button"
                    disabled={busy || reply.status !== "approved"}
                    onClick={() =>
                      void run(() =>
                        publishReply(apiFetch, workspaceId, comment.id),
                      )
                    }
                    className="inline-flex h-8 cursor-pointer items-center rounded-full bg-zinc-950 px-4 text-xs font-semibold text-white transition-colors hover:bg-zinc-800 disabled:cursor-not-allowed disabled:opacity-40 dark:bg-white dark:text-zinc-950 dark:hover:bg-zinc-200"
                  >
                    {busy ? "Publishing…" : "Approve & publish"}
                  </button>
                </div>
              </div>
            )}

            {error && (
              <p className="mt-2 text-xs text-red-700 dark:text-red-400">
                {error}
              </p>
            )}
          </div>

          {/* YouTube thread replies */}
          <div className="mt-4">
            <div className="flex flex-wrap items-center gap-3">
              <button
                type="button"
                onClick={toggleThread}
                className="inline-flex cursor-pointer items-center gap-1.5 text-xs font-medium text-zinc-600 transition-colors hover:text-zinc-950 dark:text-zinc-400 dark:hover:text-white"
              >
                <MessageSquare size={13} aria-hidden="true" />
                {threadOpen
                  ? "Hide YouTube replies"
                  : threadReplies !== null
                    ? `View YouTube replies (${threadReplies.length})`
                    : "View YouTube replies"}
              </button>
              {threadOpen && (
                <button
                  type="button"
                  disabled={threadLoading}
                  onClick={() => void loadThreadReplies()}
                  className="inline-flex cursor-pointer items-center gap-1 text-xs text-zinc-400 transition-colors hover:text-zinc-700 disabled:opacity-50 dark:text-zinc-500 dark:hover:text-zinc-300"
                >
                  <RefreshCw
                    size={12}
                    className={threadLoading ? "animate-spin" : ""}
                    aria-hidden="true"
                  />
                  Refresh
                </button>
              )}
            </div>

            {threadOpen && (
              <div className="mt-3 space-y-2.5 border-l border-zinc-200 pl-4 dark:border-zinc-800">
                {threadLoading && (
                  <p className="text-xs text-zinc-400 dark:text-zinc-500">
                    Loading replies from YouTube…
                  </p>
                )}
                {threadError && (
                  <p className="text-xs text-red-700 dark:text-red-400">
                    {threadError}
                  </p>
                )}
                {!threadLoading &&
                  !threadError &&
                  threadReplies &&
                  threadReplies.length === 0 && (
                    <p className="text-xs text-zinc-500 dark:text-zinc-400">
                      No replies on YouTube yet.
                    </p>
                  )}
                {!threadLoading &&
                  threadReplies &&
                  threadReplies.map((item) => (
                    <ThreadReplyCard
                      key={item.id}
                      item={item}
                      commentId={comment.id}
                      apiFetch={apiFetch}
                      workspaceId={workspaceId}
                      onPublished={() => void loadThreadReplies()}
                    />
                  ))}
              </div>
            )}
          </div>

          {/* Metadata footer */}
          <div className="mt-4 flex flex-wrap items-center gap-x-4 gap-y-1 border-t border-zinc-100 pt-3 text-[11px] text-zinc-400 dark:border-zinc-800/80 dark:text-zinc-500">
            <span>{formatDate(comment.published_at)}</span>
            <span className="max-w-full truncate font-mono">
              {comment.youtube_comment_id}
            </span>
          </div>
        </div>
      </div>
    </article>
  );
}

export function CommentsPageSkeleton() {
  return (
    <div
      className="space-y-4"
      aria-busy="true"
      aria-label="Loading comments page"
    >
      <div className="h-12 animate-pulse rounded-xl border border-zinc-200 bg-white dark:border-zinc-800/80 dark:bg-zinc-900/60" />
      <CommentSkeleton />
    </div>
  );
}

export function CommentsPage() {
  const { apiFetch, user } = useAuth();
  const [workspaces, setWorkspaces] = useState<Workspace[]>([]);
  const [workspaceId, setWorkspaceId] = useState("");
  const [workspaceLoading, setWorkspaceLoading] = useState(true);
  const [workspaceError, setWorkspaceError] = useState<string | null>(null);
  const [workspaceRetry, setWorkspaceRetry] = useState(0);
  const [videos, setVideos] = useState<YouTubeVideo[]>([]);
  const [videosLoading, setVideosLoading] = useState(false);
  const [videosError, setVideosError] = useState<string | null>(null);
  const [videosRetry, setVideosRetry] = useState(0);
  const [selectedVideoId, setSelectedVideoId] = useState("");
  const [comments, setComments] = useState<CommentListData | null>(null);
  const [commentsLoading, setCommentsLoading] = useState(false);
  const [commentsError, setCommentsError] = useState<string | null>(null);
  const [page, setPage] = useState(1);
  const [searchInput, setSearchInput] = useState("");
  const [search, setSearch] = useState("");
  const [syncing, setSyncing] = useState(false);
  const [syncFeedback, setSyncFeedback] = useState<Feedback | null>(null);
  const [refreshKey, setRefreshKey] = useState(0);
  const [sources, setSources] = useState<VideoKnowledgeSource[]>([]);
  const [sourcesLoading, setSourcesLoading] = useState(false);
  const [uploadingDoc, setUploadingDoc] = useState(false);
  const [docFeedback, setDocFeedback] = useState<Feedback | null>(null);
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const videoRequestRef = useRef(0);
  const commentRequestRef = useRef(0);

  useEffect(() => {
    if (!user) return;
    let isCurrent = true;

    void listWorkspaces(apiFetch, user.id)
      .then((nextWorkspaces) => {
        if (!isCurrent) return;
        setWorkspaces(nextWorkspaces);
        setVideosLoading(nextWorkspaces.length > 0);
        setVideosError(null);
        setWorkspaceId((currentId) =>
          nextWorkspaces.some((w) => w.id === currentId)
            ? currentId
            : nextWorkspaces[0]?.id ?? "",
        );
        setWorkspaceError(null);
      })
      .catch((error: unknown) => {
        if (isCurrent) setWorkspaceError(getErrorMessage(error));
      })
      .finally(() => {
        if (isCurrent) setWorkspaceLoading(false);
      });

    return () => {
      isCurrent = false;
    };
  }, [apiFetch, user, workspaceRetry]);

  useEffect(() => {
    if (!workspaceId || !user) return;

    const requestId = videoRequestRef.current + 1;
    videoRequestRef.current = requestId;

    void (async () => {
      const firstPage = await listVideos(apiFetch, user.id, workspaceId, {
        page: 1,
        pageSize: 100,
        channelId: "",
        search: "",
      });
      const allVideos = [...firstPage.items];
      for (let nextPage = 2; nextPage <= firstPage.total_pages; nextPage += 1) {
        const next = await listVideos(apiFetch, user.id, workspaceId, {
          page: nextPage,
          pageSize: 100,
          channelId: "",
          search: "",
        });
        allVideos.push(...next.items);
      }
      return allVideos;
    })()
      .then((nextVideos) => {
        if (videoRequestRef.current !== requestId) return;
        setVideos(nextVideos);
        setCommentsError(null);
        setCommentsLoading(nextVideos.length > 0);
        setSelectedVideoId((currentId) =>
          nextVideos.some((v) => v.id === currentId)
            ? currentId
            : nextVideos[0]?.id ?? "",
        );
      })
      .catch((error: unknown) => {
        if (videoRequestRef.current === requestId) {
          setVideosError(getErrorMessage(error));
        }
      })
      .finally(() => {
        if (videoRequestRef.current === requestId) setVideosLoading(false);
      });
  }, [apiFetch, user, videosRetry, workspaceId]);

  useEffect(() => {
    if (!workspaceId || !selectedVideoId) return;

    const requestId = commentRequestRef.current + 1;
    commentRequestRef.current = requestId;

    void listComments(apiFetch, workspaceId, selectedVideoId, {
      page,
      pageSize: 20,
      search,
    })
      .then((nextComments) => {
        if (commentRequestRef.current === requestId) setComments(nextComments);
      })
      .catch((error: unknown) => {
        if (commentRequestRef.current === requestId) {
          setCommentsError(getErrorMessage(error));
        }
      })
      .finally(() => {
        if (commentRequestRef.current === requestId) setCommentsLoading(false);
      });
  }, [apiFetch, page, refreshKey, search, selectedVideoId, workspaceId]);

  useEffect(() => {
    if (!workspaceId || !selectedVideoId) {
      setSources([]);
      return;
    }
    let isCurrent = true;
    setSourcesLoading(true);
    setDocFeedback(null);
    void listVideoKnowledgeSources(apiFetch, workspaceId, selectedVideoId)
      .then((items) => {
        if (isCurrent) setSources(items);
      })
      .catch(() => {
        if (isCurrent) setSources([]);
      })
      .finally(() => {
        if (isCurrent) setSourcesLoading(false);
      });
    return () => {
      isCurrent = false;
    };
  }, [apiFetch, selectedVideoId, workspaceId]);

  const handleDocumentUpload = async (
    event: React.ChangeEvent<HTMLInputElement>,
  ) => {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file || !workspaceId || !selectedVideoId) return;

    setUploadingDoc(true);
    setDocFeedback(null);
    try {
      const result = await uploadVideoDocument(
        apiFetch,
        workspaceId,
        selectedVideoId,
        file,
      );
      setDocFeedback({
        kind: "success",
        message: `Uploaded ${result.name} (${result.chunk_count} ${
          result.chunk_count === 1 ? "chunk" : "chunks"
        } indexed). Replies will use both transcript and document.`,
      });
      const updated = await listVideoKnowledgeSources(
        apiFetch,
        workspaceId,
        selectedVideoId,
      );
      setSources(updated);
    } catch (error: unknown) {
      setDocFeedback({ kind: "error", message: getErrorMessage(error) });
    } finally {
      setUploadingDoc(false);
    }
  };

  const handleDeleteSource = async (sourceId: string) => {
    if (!workspaceId || !selectedVideoId) return;
    setDocFeedback(null);
    try {
      await deleteVideoKnowledgeSource(
        apiFetch,
        workspaceId,
        selectedVideoId,
        sourceId,
      );
      setSources((current) => current.filter((item) => item.id !== sourceId));
    } catch (error: unknown) {
      setDocFeedback({ kind: "error", message: getErrorMessage(error) });
    }
  };

  const selectedVideo = useMemo(
    () => videos.find((video) => video.id === selectedVideoId),
    [selectedVideoId, videos],
  );

  const handleWorkspaceChange = (nextWorkspaceId: string) => {
    setVideosLoading(true);
    setCommentsLoading(false);
    setWorkspaceId(nextWorkspaceId);
    setVideos([]);
    setSelectedVideoId("");
    setPage(1);
    setSearch("");
    setSearchInput("");
    setComments(null);
    setSyncFeedback(null);
  };

  const handleVideoChange = (nextVideoId: string) => {
    setCommentsLoading(Boolean(nextVideoId));
    setSelectedVideoId(nextVideoId);
    setPage(1);
    setSearch("");
    setSearchInput("");
    setComments(null);
    setCommentsError(null);
    setSyncFeedback(null);
  };

  const handleSearch = (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setCommentsLoading(Boolean(selectedVideoId));
    setSearch(searchInput.trim());
    setPage(1);
    setCommentsError(null);
  };

  const clearSearch = () => {
    setCommentsLoading(Boolean(selectedVideoId));
    setSearchInput("");
    setSearch("");
    setPage(1);
    setCommentsError(null);
  };

  const handleSync = async () => {
    if (!workspaceId || !selectedVideoId || syncing) return;
    setSyncing(true);
    setSyncFeedback(null);
    try {
      const result = await syncComments(apiFetch, workspaceId, selectedVideoId);
      setSyncFeedback({
        kind: "success",
        message: `${result.created} new ${
          result.created === 1 ? "comment" : "comments"
        } synced; ${result.skipped} skipped.`,
      });
      setPage(1);
      setCommentsLoading(true);
      setRefreshKey((current) => current + 1);
    } catch (error: unknown) {
      setSyncFeedback({ kind: "error", message: getErrorMessage(error) });
    } finally {
      setSyncing(false);
    }
  };

  const retryVideos = () => {
    setVideosLoading(true);
    setVideosError(null);
    setVideosRetry((current) => current + 1);
  };

  const retryComments = () => {
    setCommentsLoading(Boolean(selectedVideoId));
    setCommentsError(null);
    setRefreshKey((current) => current + 1);
  };

  const hasWorkspace = Boolean(workspaceId);
  const hasSearch = Boolean(search);

  return (
    <div className="space-y-6">
      {/* Slim top toolbar */}
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <p className="text-sm text-zinc-500 dark:text-zinc-400">
          {commentsLoading
            ? "Loading comments…"
            : comments
              ? `${comments.total} ${comments.total === 1 ? "comment" : "comments"}${hasSearch ? " matching search" : ""}`
              : "Review and reply to audience comments"}
        </p>

        <div className="flex flex-wrap items-center gap-2">
          {!workspaceLoading && workspaces.length > 1 && (
            <select
              value={workspaceId}
              onChange={(event) => handleWorkspaceChange(event.target.value)}
              disabled={syncing}
              className="h-9 rounded-full border border-zinc-200 bg-white px-3 text-xs font-medium text-zinc-900 dark:border-zinc-800 dark:bg-zinc-900 dark:text-white"
            >
              {workspaces.map((workspace) => (
                <option key={workspace.id} value={workspace.id}>
                  {workspace.name}
                </option>
              ))}
            </select>
          )}

          {hasWorkspace && (
            <>
              <select
                value={selectedVideoId}
                onChange={(event) => handleVideoChange(event.target.value)}
                disabled={videosLoading || syncing || videos.length === 0}
                aria-label="Select video"
                className="h-9 max-w-60 truncate rounded-full border border-zinc-200 bg-white px-3 text-xs font-medium text-zinc-900 outline-none focus:border-zinc-400 disabled:opacity-50 dark:border-zinc-800 dark:bg-zinc-900 dark:text-white dark:focus:border-zinc-600"
              >
                {videos.length === 0 ? (
                  <option value="">No synced videos</option>
                ) : (
                  videos.map((video) => (
                    <option key={video.id} value={video.id}>
                      {video.title}
                    </option>
                  ))
                )}
              </select>

              <form
                onSubmit={handleSearch}
                className="relative flex items-center"
              >
                <Search
                  size={13}
                  className="pointer-events-none absolute left-3 text-zinc-400"
                />
                <input
                  id="comment-search"
                  type="search"
                  value={searchInput}
                  onChange={(event) => setSearchInput(event.target.value)}
                  placeholder="Search comments…"
                  maxLength={200}
                  disabled={!selectedVideoId || syncing}
                  className="h-9 w-44 rounded-full border border-zinc-200 bg-white pl-8 pr-3 text-xs text-zinc-900 outline-none placeholder:text-zinc-400 focus:border-zinc-400 disabled:opacity-50 sm:w-52 dark:border-zinc-800 dark:bg-zinc-900 dark:text-white dark:placeholder:text-zinc-500 dark:focus:border-zinc-600"
                />
              </form>

              {(hasSearch || searchInput) && (
                <button
                  type="button"
                  onClick={clearSearch}
                  disabled={syncing}
                  className="inline-flex h-9 cursor-pointer items-center gap-1 rounded-full border border-zinc-200 bg-white px-3 text-xs font-medium text-zinc-600 transition-colors hover:bg-zinc-50 disabled:opacity-50 dark:border-zinc-800 dark:bg-zinc-900 dark:text-zinc-300 dark:hover:bg-zinc-800"
                >
                  <X size={12} />
                  Clear
                </button>
              )}

              <button
                type="button"
                onClick={() => void handleSync()}
                disabled={!selectedVideoId || syncing || videosLoading}
                className="inline-flex h-9 cursor-pointer items-center gap-1.5 rounded-full bg-zinc-950 px-4 text-xs font-semibold text-white transition-colors hover:bg-zinc-800 disabled:cursor-not-allowed disabled:opacity-50 dark:bg-white dark:text-zinc-950 dark:hover:bg-zinc-200"
              >
                <RefreshCw
                  size={13}
                  className={syncing ? "animate-spin" : ""}
                />
                {syncing ? "Syncing…" : "Sync comments"}
              </button>
            </>
          )}
        </div>
      </div>

      {workspaceError && (
        <div
          className="flex items-center justify-between gap-3 rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700 dark:border-red-500/30 dark:bg-red-500/10 dark:text-red-400"
          role="alert"
        >
          <p className="flex items-center gap-2">
            <AlertCircle size={16} className="shrink-0" />
            {workspaceError}
          </p>
          <button
            type="button"
            onClick={() => setWorkspaceRetry((current) => current + 1)}
            className="rounded-full border border-red-300 px-3 py-1 text-xs font-medium dark:border-red-500/40"
          >
            Retry
          </button>
        </div>
      )}

      {!workspaceLoading && !workspaceError && !hasWorkspace && (
        <section className="rounded-2xl border border-zinc-200 bg-white p-8 text-center dark:border-zinc-800/80 dark:bg-zinc-900/60">
          <h3 className="text-base font-semibold text-zinc-950 dark:text-white">
            No workspace available
          </h3>
          <p className="mx-auto mt-1.5 max-w-md text-sm text-zinc-500 dark:text-zinc-400">
            Ask a workspace owner to invite you to continue.
          </p>
        </section>
      )}

      {hasWorkspace && (
        <>
          {videosError && (
            <div
              className="flex items-center justify-between gap-3 rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700 dark:border-red-500/30 dark:bg-red-500/10 dark:text-red-400"
              role="alert"
            >
              <p className="flex items-center gap-2">
                <AlertCircle size={16} className="shrink-0" />
                {videosError}
              </p>
              <button
                type="button"
                onClick={retryVideos}
                className="rounded-full border border-red-300 px-3 py-1 text-xs font-medium dark:border-red-500/40"
              >
                Retry
              </button>
            </div>
          )}

          {syncFeedback && (
            <div
              className={`flex items-center gap-2 rounded-xl border px-4 py-3 text-sm ${
                syncFeedback.kind === "success"
                  ? "border-emerald-200 bg-emerald-50 text-emerald-700 dark:border-emerald-500/30 dark:bg-emerald-500/10 dark:text-emerald-400"
                  : "border-red-200 bg-red-50 text-red-700 dark:border-red-500/30 dark:bg-red-500/10 dark:text-red-400"
              }`}
              role={syncFeedback.kind === "success" ? "status" : "alert"}
            >
              {syncFeedback.kind === "success" ? (
                <CheckCircle2 size={16} className="shrink-0" />
              ) : (
                <AlertCircle size={16} className="shrink-0" />
              )}
              <p>{syncFeedback.message}</p>
            </div>
          )}

          {videosLoading && (
            <div
              className="h-14 animate-pulse rounded-2xl border border-zinc-200 bg-white dark:border-zinc-800/80 dark:bg-zinc-900/60"
              aria-label="Loading videos"
            />
          )}

          {!videosLoading && !videosError && videos.length === 0 && (
            <section className="flex flex-col items-center rounded-2xl border border-dashed border-zinc-300 bg-white px-6 py-14 text-center dark:border-zinc-800 dark:bg-zinc-900/40">
              <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-zinc-100 text-zinc-700 dark:bg-zinc-800 dark:text-zinc-300">
                <Video size={20} />
              </div>
              <h3 className="mt-4 text-base font-semibold text-zinc-950 dark:text-white">
                No synchronized videos yet
              </h3>
              <p className="mt-1.5 max-w-md text-sm text-zinc-500 dark:text-zinc-400">
                Sync videos from the Channels page before reviewing comments.
              </p>
            </section>
          )}

          {/* Compact knowledge sources bar */}
          {selectedVideo && (
            <section className="rounded-2xl border border-zinc-200 bg-white px-5 py-4 dark:border-zinc-800/80 dark:bg-zinc-900/60">
              <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
                <div className="min-w-0">
                  <p className="text-xs font-semibold text-zinc-950 dark:text-white">
                    Knowledge sources
                  </p>
                  <p className="mt-0.5 text-xs text-zinc-500 dark:text-zinc-400">
                    Replies use the video transcript plus any uploaded PDF, TXT,
                    or MD file.
                  </p>
                </div>

                <div className="shrink-0">
                  <input
                    ref={fileInputRef}
                    type="file"
                    accept=".pdf,.txt,.md,application/pdf,text/plain,text/markdown"
                    onChange={(event) => void handleDocumentUpload(event)}
                    className="hidden"
                  />
                  <button
                    type="button"
                    disabled={uploadingDoc}
                    onClick={() => fileInputRef.current?.click()}
                    className="inline-flex h-8 cursor-pointer items-center gap-1.5 rounded-full border border-zinc-200 bg-white px-3.5 text-xs font-medium text-zinc-700 transition-colors hover:bg-zinc-50 disabled:opacity-50 dark:border-zinc-700 dark:bg-zinc-900 dark:text-zinc-200 dark:hover:bg-zinc-800"
                  >
                    <Upload size={13} aria-hidden="true" />
                    {uploadingDoc ? "Uploading…" : "Upload PDF / TXT"}
                  </button>
                </div>
              </div>

              <div className="mt-3 flex flex-wrap gap-2">
                {sourcesLoading ? (
                  <span className="text-xs text-zinc-400 dark:text-zinc-500">
                    Loading sources…
                  </span>
                ) : sources.length === 0 ? (
                  <span className="text-xs text-zinc-400 dark:text-zinc-500">
                    No sources indexed yet. The transcript is fetched
                    automatically when generating a draft.
                  </span>
                ) : (
                  sources.map((source) => (
                    <span
                      key={source.id}
                      className={`inline-flex items-center gap-1.5 rounded-full border px-3 py-1 text-xs ${
                        source.status === "ready"
                          ? "border-emerald-200 bg-emerald-50 text-emerald-700 dark:border-emerald-500/30 dark:bg-emerald-500/10 dark:text-emerald-400"
                          : "border-red-200 bg-red-50 text-red-700 dark:border-red-500/30 dark:bg-red-500/10 dark:text-red-400"
                      }`}
                    >
                      <FileText size={12} aria-hidden="true" />
                      <span className="max-w-[220px] truncate font-medium">
                        {source.source_type === "transcript"
                          ? "Transcript"
                          : source.original_filename || source.name}
                      </span>
                      <span className="text-[11px] opacity-75">
                        · {source.chunk_count}{" "}
                        {source.chunk_count === 1 ? "chunk" : "chunks"}
                      </span>
                      {source.source_type !== "transcript" && (
                        <button
                          type="button"
                          onClick={() => void handleDeleteSource(source.id)}
                          aria-label={`Remove ${source.name}`}
                          className="ml-0.5 cursor-pointer opacity-70 transition-opacity hover:opacity-100"
                        >
                          <Trash2 size={12} />
                        </button>
                      )}
                    </span>
                  ))
                )}
              </div>

              {docFeedback && (
                <p
                  className={`mt-2.5 text-xs ${
                    docFeedback.kind === "success"
                      ? "text-emerald-700 dark:text-emerald-400"
                      : "text-red-700 dark:text-red-400"
                  }`}
                >
                  {docFeedback.message}
                </p>
              )}
            </section>
          )}

          {commentsError && (
            <div
              className="flex items-center justify-between gap-3 rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700 dark:border-red-500/30 dark:bg-red-500/10 dark:text-red-400"
              role="alert"
            >
              <p className="flex items-center gap-2">
                <AlertCircle size={16} className="shrink-0" />
                {commentsError}
              </p>
              <button
                type="button"
                onClick={retryComments}
                className="rounded-full border border-red-300 px-3 py-1 text-xs font-medium dark:border-red-500/40"
              >
                Retry
              </button>
            </div>
          )}

          {commentsLoading && <CommentSkeleton />}

          {!commentsLoading &&
            !commentsError &&
            comments &&
            comments.items.length > 0 && (
              <>
                <div className="space-y-4">
                  {comments.items.map((comment) => (
                    <CommentCard
                      key={comment.id}
                      comment={comment}
                      videoTitle={selectedVideo?.title ?? "Selected video"}
                      apiFetch={apiFetch}
                      workspaceId={workspaceId}
                    />
                  ))}
                </div>

                {comments.total_pages > 1 && (
                  <div className="flex items-center justify-between border-t border-zinc-200 pt-4 dark:border-zinc-800/80">
                    <p className="text-xs text-zinc-500 dark:text-zinc-400">
                      Page {comments.page} of {comments.total_pages}
                    </p>
                    <div className="flex items-center gap-2">
                      <button
                        type="button"
                        onClick={() => {
                          setCommentsLoading(true);
                          setPage((current) => current - 1);
                        }}
                        disabled={page <= 1 || commentsLoading || syncing}
                        aria-label="Previous comments page"
                        className="inline-flex h-8 w-8 cursor-pointer items-center justify-center rounded-full border border-zinc-200 bg-white text-zinc-700 transition-colors hover:bg-zinc-50 disabled:cursor-not-allowed disabled:opacity-40 dark:border-zinc-800 dark:bg-zinc-900 dark:text-zinc-300 dark:hover:bg-zinc-800"
                      >
                        <ChevronLeft size={15} />
                      </button>
                      <button
                        type="button"
                        onClick={() => {
                          setCommentsLoading(true);
                          setPage((current) => current + 1);
                        }}
                        disabled={
                          page >= comments.total_pages ||
                          commentsLoading ||
                          syncing
                        }
                        aria-label="Next comments page"
                        className="inline-flex h-8 w-8 cursor-pointer items-center justify-center rounded-full border border-zinc-200 bg-white text-zinc-700 transition-colors hover:bg-zinc-50 disabled:cursor-not-allowed disabled:opacity-40 dark:border-zinc-800 dark:bg-zinc-900 dark:text-zinc-300 dark:hover:bg-zinc-800"
                      >
                        <ChevronRight size={15} />
                      </button>
                    </div>
                  </div>
                )}
              </>
            )}

          {!commentsLoading &&
            !commentsError &&
            comments &&
            comments.total === 0 && (
              <section className="flex flex-col items-center rounded-2xl border border-dashed border-zinc-300 bg-white px-6 py-14 text-center dark:border-zinc-800 dark:bg-zinc-900/40">
                <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-zinc-100 text-zinc-700 dark:bg-zinc-800 dark:text-zinc-300">
                  <MessageSquare size={20} />
                </div>
                <h3 className="mt-4 text-base font-semibold text-zinc-950 dark:text-white">
                  {hasSearch
                    ? "No comments match your search"
                    : "No comments yet"}
                </h3>
                <p className="mt-1.5 max-w-md text-sm text-zinc-500 dark:text-zinc-400">
                  {hasSearch
                    ? "Try another author or phrase, or clear the search to see all comments."
                    : "Use Sync comments to pull in the latest top-level comments for this video."}
                </p>
                {hasSearch && (
                  <button
                    type="button"
                    onClick={clearSearch}
                    className="mt-5 inline-flex h-9 cursor-pointer items-center rounded-full bg-zinc-950 px-4 text-xs font-semibold text-white transition-colors hover:bg-zinc-800 dark:bg-white dark:text-zinc-950 dark:hover:bg-zinc-200"
                  >
                    Clear search
                  </button>
                )}
              </section>
            )}
        </>
      )}
    </div>
  );
}
