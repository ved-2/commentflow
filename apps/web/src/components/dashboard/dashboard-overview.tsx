"use client";

import Link from "next/link";
import {
  AlertCircle,
  ArrowUpRight,
  CheckCircle2,
  RefreshCw,
} from "lucide-react";
import { useCallback, useEffect, useState } from "react";

import { useAuth } from "@/components/auth/auth-provider";
import { listWorkspaces } from "@/lib/channels-api";
import {
  getWorkspaceOverview,
  triggerAutomationPoll,
  type WorkspaceOverview,
} from "@/lib/dashboard-api";
import type { Workspace } from "@/lib/workspaces-api";

function formatNumber(value: number): string {
  return new Intl.NumberFormat().format(value);
}

function formatDate(value: string | null): string {
  if (!value) return "—";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "—";
  return new Intl.DateTimeFormat(undefined, {
    month: "short",
    day: "numeric",
    hour: "numeric",
    minute: "2-digit",
  }).format(date);
}

function statusPill(status: string | null): {
  label: string;
  className: string;
} {
  if (status === "published") {
    return {
      label: "Replied",
      className:
        "bg-emerald-50 text-emerald-700 border-emerald-200 dark:bg-emerald-500/15 dark:text-emerald-400 dark:border-emerald-500/30",
    };
  }
  if (status === "approved") {
    return {
      label: "Approved",
      className:
        "bg-sky-50 text-sky-700 border-sky-200 dark:bg-sky-500/15 dark:text-sky-400 dark:border-sky-500/30",
    };
  }
  if (status === "draft") {
    return {
      label: "Review",
      className:
        "bg-amber-50 text-amber-700 border-amber-200 dark:bg-amber-500/15 dark:text-amber-300 dark:border-amber-500/30",
    };
  }
  if (status === "abstained" || status === "failed") {
    return {
      label: status === "abstained" ? "Abstained" : "Failed",
      className:
        "bg-red-50 text-red-700 border-red-200 dark:bg-red-500/15 dark:text-red-400 dark:border-red-500/30",
    };
  }
  return {
    label: "Unreplied",
    className:
      "bg-zinc-100 text-zinc-600 border-zinc-200 dark:bg-zinc-800 dark:text-zinc-400 dark:border-zinc-700",
  };
}

export function DashboardOverview() {
  const { apiFetch, user } = useAuth();
  const [workspaces, setWorkspaces] = useState<Workspace[]>([]);
  const [workspaceId, setWorkspaceId] = useState("");
  const [overview, setOverview] = useState<WorkspaceOverview | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [polling, setPolling] = useState(false);
  const [pollFeedback, setPollFeedback] = useState<string | null>(null);

  useEffect(() => {
    if (!user) return;
    let isCurrent = true;
    void listWorkspaces(apiFetch, user.id)
      .then((items) => {
        if (!isCurrent) return;
        setWorkspaces(items);
        setWorkspaceId((current) =>
          items.some((item) => item.id === current)
            ? current
            : items[0]?.id ?? "",
        );
        if (items.length === 0) setLoading(false);
      })
      .catch((nextError: unknown) => {
        if (isCurrent) {
          setError(
            nextError instanceof Error
              ? nextError.message
              : "Unable to load workspaces.",
          );
          setLoading(false);
        }
      });
    return () => {
      isCurrent = false;
    };
  }, [apiFetch, user]);

  const loadOverview = useCallback(
    async (targetWorkspaceId: string) => {
      if (!targetWorkspaceId) return;
      setLoading(true);
      setError(null);
      try {
        const data = await getWorkspaceOverview(apiFetch, targetWorkspaceId);
        setOverview(data);
      } catch (nextError: unknown) {
        setError(
          nextError instanceof Error
            ? nextError.message
            : "Unable to load workspace overview.",
        );
      } finally {
        setLoading(false);
      }
    },
    [apiFetch],
  );

  useEffect(() => {
    if (workspaceId) {
      void loadOverview(workspaceId);
    }
  }, [loadOverview, workspaceId]);

  const handleRunPoll = async () => {
    if (!workspaceId || polling) return;
    setPolling(true);
    setPollFeedback(null);
    setError(null);
    try {
      const result = await triggerAutomationPoll(apiFetch, workspaceId);
      setPollFeedback(
        `Synced ${result.videos_synced} videos · ${result.new_comments} new · ` +
          `${result.auto_published} auto-published · ${result.queued_for_approval} held for review`,
      );
      await loadOverview(workspaceId);
    } catch (nextError: unknown) {
      setError(
        nextError instanceof Error
          ? nextError.message
          : "Unable to run sync & auto-reply.",
      );
    } finally {
      setPolling(false);
    }
  };

  const stats = overview?.stats;

  return (
    <section className="space-y-6">
      {/* Slim toolbar */}
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <p className="text-sm text-zinc-500 dark:text-zinc-400">
            {overview ? (
              <>
                Polling every{" "}
                <span className="font-medium text-zinc-900 dark:text-zinc-200">
                  {overview.automation.poll_seconds}s
                </span>{" "}
                · Auto-publish threshold{" "}
                <span className="font-medium text-zinc-900 dark:text-zinc-200">
                  {Math.round(overview.automation.confidence_threshold * 100)}%
                </span>{" "}
                ·{" "}
                <Link
                  href="/settings"
                  className="text-zinc-900 underline underline-offset-4 hover:text-zinc-600 dark:text-zinc-200 dark:hover:text-white"
                >
                  Settings
                </Link>
              </>
            ) : (
              "Loading workspace metrics…"
            )}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {workspaces.length > 1 && (
            <select
              value={workspaceId}
              onChange={(event) => setWorkspaceId(event.target.value)}
              className="h-9 rounded-full border border-zinc-200 bg-white px-3 text-xs font-medium text-zinc-900 dark:border-zinc-800 dark:bg-zinc-900 dark:text-white"
            >
              {workspaces.map((ws) => (
                <option key={ws.id} value={ws.id}>
                  {ws.name}
                </option>
              ))}
            </select>
          )}
          <button
            type="button"
            disabled={!workspaceId || loading}
            onClick={() => void loadOverview(workspaceId)}
            className="inline-flex h-9 cursor-pointer items-center gap-1.5 rounded-full border border-zinc-200 bg-white px-3.5 text-xs font-medium text-zinc-700 transition-colors hover:bg-zinc-50 disabled:opacity-50 dark:border-zinc-800 dark:bg-zinc-900 dark:text-zinc-300 dark:hover:bg-zinc-800"
          >
            <RefreshCw size={13} className={loading ? "animate-spin" : ""} />
            Refresh
          </button>
          <button
            type="button"
            disabled={polling || !workspaceId}
            onClick={() => void handleRunPoll()}
            className="inline-flex h-9 cursor-pointer items-center gap-1.5 rounded-full bg-zinc-950 px-4 text-xs font-semibold text-white transition-colors hover:bg-zinc-800 disabled:opacity-50 dark:bg-white dark:text-zinc-950 dark:hover:bg-zinc-200"
          >
            <RefreshCw size={13} className={polling ? "animate-spin" : ""} />
            {polling ? "Syncing…" : "Run sync"}
          </button>
        </div>
      </div>

      {error && (
        <div
          className="flex items-start gap-2 rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700 dark:border-red-500/30 dark:bg-red-500/10 dark:text-red-400"
          role="alert"
        >
          <AlertCircle size={16} className="mt-0.5 shrink-0" />
          <p>{error}</p>
        </div>
      )}

      {pollFeedback && (
        <div className="flex items-center gap-2 rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-xs font-medium text-emerald-700 dark:border-emerald-500/30 dark:bg-emerald-500/10 dark:text-emerald-400">
          <CheckCircle2 size={14} className="shrink-0" />
          <p>{pollFeedback}</p>
        </div>
      )}

      {/* Primary KPI strip */}
      {loading && !overview ? (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {Array.from({ length: 4 }, (_, index) => (
            <div
              key={index}
              className="h-24 animate-pulse rounded-2xl border border-zinc-200 bg-white dark:border-zinc-800/80 dark:bg-zinc-900/60"
            />
          ))}
        </div>
      ) : (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {[
            {
              label: "Comments",
              value: stats ? formatNumber(stats.total_comments) : "—",
              sub: stats ? `${stats.unreplied_comments} unreplied` : "",
              href: "/comments",
            },
            {
              label: "Replies published",
              value: stats ? formatNumber(stats.published_replies) : "—",
              sub: "Live on YouTube",
              href: "/comments",
            },
            {
              label: "Pending review",
              value: stats ? formatNumber(stats.pending_approvals) : "—",
              sub: stats ? `${stats.abstained_replies} abstained` : "",
              href: "/comments",
            },
            {
              label: "Videos synced",
              value: stats ? formatNumber(stats.total_videos) : "—",
              sub: stats
                ? `${stats.connected_channels} channel · ${stats.knowledge_sources} sources`
                : "",
              href: "/videos",
            },
          ].map((item) => (
            <Link
              key={item.label}
              href={item.href}
              className="group rounded-2xl border border-zinc-200 bg-white p-5 transition-colors hover:border-zinc-300 dark:border-zinc-800/80 dark:bg-zinc-900/60 dark:hover:border-zinc-700"
            >
              <div className="flex items-center justify-between">
                <span className="text-xs font-medium text-zinc-500 dark:text-zinc-400">
                  {item.label}
                </span>
                <ArrowUpRight
                  size={14}
                  className="text-zinc-400 opacity-0 transition-opacity group-hover:opacity-100 dark:text-zinc-500"
                />
              </div>
              <p className="mt-3 text-3xl font-semibold tracking-tight text-zinc-950 dark:text-white">
                {item.value}
              </p>
              {item.sub && (
                <p className="mt-1 text-xs text-zinc-500 dark:text-zinc-400">
                  {item.sub}
                </p>
              )}
            </Link>
          ))}
        </div>
      )}

      {/* Activity lists */}
      {overview && (
        <div className="grid gap-6 lg:grid-cols-2">
          <section className="rounded-2xl border border-zinc-200 bg-white p-5 dark:border-zinc-800/80 dark:bg-zinc-900/60">
            <div className="flex items-center justify-between border-b border-zinc-100 pb-3 dark:border-zinc-800/80">
              <h2 className="text-sm font-semibold text-zinc-950 dark:text-white">
                Recent comments
              </h2>
              <Link
                href="/comments"
                className="text-xs font-medium text-zinc-500 hover:text-zinc-950 dark:text-zinc-400 dark:hover:text-white"
              >
                View all
              </Link>
            </div>
            <div className="divide-y divide-zinc-100 dark:divide-zinc-800/60">
              {overview.recent_comments.length === 0 ? (
                <p className="py-8 text-center text-sm text-zinc-500 dark:text-zinc-400">
                  No comments synced yet.
                </p>
              ) : (
                overview.recent_comments.map((comment) => {
                  const pill = statusPill(comment.reply_status);
                  return (
                    <div key={comment.id} className="py-3.5 last:pb-1">
                      <div className="flex items-center justify-between gap-2">
                        <span className="truncate text-xs font-semibold text-zinc-950 dark:text-white">
                          {comment.author_name}
                        </span>
                        <span
                          className={`shrink-0 rounded-full border px-2 py-0.5 text-[10px] font-medium ${pill.className}`}
                        >
                          {pill.label}
                        </span>
                      </div>
                      <p className="mt-1 line-clamp-2 text-sm text-zinc-600 dark:text-zinc-300">
                        {comment.text}
                      </p>
                      <div className="mt-1.5 flex items-center justify-between gap-2 text-[11px] text-zinc-400 dark:text-zinc-500">
                        <span className="max-w-[65%] truncate">
                          {comment.video_title}
                        </span>
                        <span className="shrink-0">
                          {formatDate(comment.published_at)}
                        </span>
                      </div>
                    </div>
                  );
                })
              )}
            </div>
          </section>

          <section className="rounded-2xl border border-zinc-200 bg-white p-5 dark:border-zinc-800/80 dark:bg-zinc-900/60">
            <div className="flex items-center justify-between border-b border-zinc-100 pb-3 dark:border-zinc-800/80">
              <h2 className="text-sm font-semibold text-zinc-950 dark:text-white">
                Recent replies
              </h2>
              <Link
                href="/comments"
                className="text-xs font-medium text-zinc-500 hover:text-zinc-950 dark:text-zinc-400 dark:hover:text-white"
              >
                Open comments
              </Link>
            </div>
            <div className="divide-y divide-zinc-100 dark:divide-zinc-800/60">
              {overview.recent_replies.length === 0 ? (
                <p className="py-8 text-center text-sm text-zinc-500 dark:text-zinc-400">
                  No replies generated yet.
                </p>
              ) : (
                overview.recent_replies.map((reply) => {
                  const pill = statusPill(reply.status);
                  return (
                    <div key={reply.id} className="py-3.5 last:pb-1">
                      <div className="flex items-center justify-between gap-2">
                        <span className="truncate text-xs font-semibold text-zinc-950 dark:text-white">
                          To {reply.author_name}
                        </span>
                        <span
                          className={`shrink-0 rounded-full border px-2 py-0.5 text-[10px] font-medium ${pill.className}`}
                        >
                          {pill.label}
                        </span>
                      </div>
                      <p className="mt-1 line-clamp-2 text-sm text-zinc-600 dark:text-zinc-300">
                        {reply.text || reply.error_message || "—"}
                      </p>
                      <div className="mt-1.5 flex items-center justify-between gap-2 text-[11px] text-zinc-400 dark:text-zinc-500">
                        <span className="max-w-[65%] truncate">
                          {reply.video_title}
                        </span>
                        <span className="shrink-0">
                          {formatDate(reply.published_at ?? reply.updated_at)}
                        </span>
                      </div>
                    </div>
                  );
                })
              )}
            </div>
          </section>
        </div>
      )}
    </section>
  );
}
