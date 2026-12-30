"use client";

import Image from "next/image";
import { useSearchParams } from "next/navigation";
import {
  AlertCircle,
  CheckCircle2,
  Plus,
  Radio,
  RefreshCw,
  Video,
} from "lucide-react";
import { useCallback, useEffect, useState } from "react";

import { useAuth } from "@/components/auth/auth-provider";
import {
  connectYouTube,
  listChannels,
  listWorkspaces,
  syncChannel,
  syncChannelVideos,
  type YouTubeChannel,
} from "@/lib/channels-api";
import type { Workspace } from "@/lib/workspaces-api";

type Feedback = {
  kind: "success" | "error";
  message: string;
};

type ChannelOperation = "channel" | "videos";
type ChannelFeedback = Record<string, Feedback | undefined>;
type ChannelOperations = Record<string, ChannelOperation | undefined>;

function getErrorMessage(error: unknown): string {
  return error instanceof Error
    ? error.message
    : "Something went wrong. Please try again.";
}

function formatConnectedDate(value: string | null): string | null {
  if (!value) return null;
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return null;
  return new Intl.DateTimeFormat(undefined, { dateStyle: "medium" }).format(
    date,
  );
}

export function ChannelsPageSkeleton() {
  return (
    <div className="space-y-4" aria-busy="true" aria-label="Loading channels">
      <div className="h-12 animate-pulse rounded-xl border border-zinc-200 bg-white dark:border-zinc-800/80 dark:bg-zinc-900/60" />
      <div className="grid gap-4 xl:grid-cols-2">
        <div className="h-48 animate-pulse rounded-2xl border border-zinc-200 bg-white dark:border-zinc-800/80 dark:bg-zinc-900/60" />
        <div className="h-48 animate-pulse rounded-2xl border border-zinc-200 bg-white dark:border-zinc-800/80 dark:bg-zinc-900/60" />
      </div>
    </div>
  );
}

export function ChannelsPage() {
  const { apiFetch, user } = useAuth();
  const searchParams = useSearchParams();
  const [workspaces, setWorkspaces] = useState<Workspace[]>([]);
  const [workspaceId, setWorkspaceId] = useState("");
  const [workspaceLoading, setWorkspaceLoading] = useState(true);
  const [workspaceError, setWorkspaceError] = useState<string | null>(null);
  const [workspaceRetry, setWorkspaceRetry] = useState(0);
  const [channels, setChannels] = useState<YouTubeChannel[]>([]);
  const [channelsLoading, setChannelsLoading] = useState(true);
  const [channelsError, setChannelsError] = useState<string | null>(null);
  const [channelRetry, setChannelRetry] = useState(0);
  const [isConnecting, setIsConnecting] = useState(false);
  const [connectFeedback, setConnectFeedback] = useState<Feedback | null>(null);
  const [channelOperations, setChannelOperations] =
    useState<ChannelOperations>({});
  const [channelFeedback, setChannelFeedback] = useState<ChannelFeedback>({});

  const fetchChannels = useCallback(() => {
    if (!user || !workspaceId) return Promise.resolve([]);
    return listChannels(apiFetch, user.id, workspaceId);
  }, [apiFetch, user, workspaceId]);

  useEffect(() => {
    if (!user) return;
    let isCurrent = true;
    void listWorkspaces(apiFetch, user.id)
      .then((nextWorkspaces) => {
        if (!isCurrent) return;
        setWorkspaces(nextWorkspaces);
        setWorkspaceId((currentId) =>
          nextWorkspaces.some((w) => w.id === currentId)
            ? currentId
            : nextWorkspaces[0]?.id ?? "",
        );
        if (nextWorkspaces.length === 0) setChannelsLoading(false);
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
    let isCurrent = true;
    void fetchChannels()
      .then((nextChannels) => {
        if (isCurrent) {
          setChannels(nextChannels);
          setChannelsError(null);
        }
      })
      .catch((error: unknown) => {
        if (isCurrent) setChannelsError(getErrorMessage(error));
      })
      .finally(() => {
        if (isCurrent) setChannelsLoading(false);
      });
    return () => {
      isCurrent = false;
    };
  }, [fetchChannels, user, workspaceId, channelRetry]);

  const refreshChannels = useCallback(async () => {
    setChannelsLoading(true);
    try {
      const nextChannels = await fetchChannels();
      setChannels(nextChannels);
      setChannelsError(null);
    } catch (error) {
      setChannelsError(getErrorMessage(error));
    } finally {
      setChannelsLoading(false);
    }
  }, [fetchChannels]);

  const handleConnect = async () => {
    if (!workspaceId) return;
    setIsConnecting(true);
    setConnectFeedback(null);
    try {
      const authorization = await connectYouTube(apiFetch, workspaceId);
      window.location.assign(authorization.authorization_url);
    } catch (error) {
      setConnectFeedback({ kind: "error", message: getErrorMessage(error) });
      setIsConnecting(false);
    }
  };

  const handleChannelSync = async (
    channel: YouTubeChannel,
    operation: ChannelOperation,
  ) => {
    if (!workspaceId || channelOperations[channel.id]) return;

    setChannelOperations((current) => ({
      ...current,
      [channel.id]: operation,
    }));
    setChannelFeedback((current) => ({
      ...current,
      [channel.id]: undefined,
    }));

    try {
      if (operation === "channel") {
        const result = await syncChannel(apiFetch, workspaceId, channel.id);
        setChannelFeedback((current) => ({
          ...current,
          [channel.id]: {
            kind: "success",
            message: `Channel “${result.title}” synchronized.`,
          },
        }));
      } else {
        const result = await syncChannelVideos(
          apiFetch,
          workspaceId,
          channel.id,
        );
        setChannelFeedback((current) => ({
          ...current,
          [channel.id]: {
            kind: "success",
            message: `Videos synced: ${result.created} new, ${result.updated} updated, ${result.skipped} skipped.`,
          },
        }));
      }
      await refreshChannels();
    } catch (error) {
      setChannelFeedback((current) => ({
        ...current,
        [channel.id]: { kind: "error", message: getErrorMessage(error) },
      }));
    } finally {
      setChannelOperations((current) => ({
        ...current,
        [channel.id]: undefined,
      }));
    }
  };

  const youtubeStatus = searchParams.get("youtube");
  const oauthFeedback: Feedback | null =
    youtubeStatus === "connected"
      ? { kind: "success", message: "YouTube channel connected successfully." }
      : youtubeStatus === "error"
        ? {
            kind: "error",
            message:
              "YouTube could not be connected. Check Google authorization and try again.",
          }
        : null;

  const selectedWorkspace = workspaces.find((w) => w.id === workspaceId);
  const hasActiveChannelOperation = Object.values(channelOperations).some(
    Boolean,
  );
  const canConnect = Boolean(selectedWorkspace) && !isConnecting;

  return (
    <div className="space-y-6">
      {/* Slim toolbar */}
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <p className="text-sm text-zinc-500 dark:text-zinc-400">
          {channelsLoading
            ? "Loading connected channels…"
            : `${channels.length} ${channels.length === 1 ? "channel" : "channels"} connected`}
        </p>

        <div className="flex flex-wrap items-center gap-2">
          {!workspaceLoading && workspaces.length > 1 && (
            <select
              value={workspaceId}
              onChange={(event) => {
                setWorkspaceId(event.target.value);
                setChannelsLoading(true);
                setChannelsError(null);
                setConnectFeedback(null);
              }}
              disabled={isConnecting || hasActiveChannelOperation}
              className="h-9 rounded-full border border-zinc-200 bg-white px-3 text-xs font-medium text-zinc-900 dark:border-zinc-800 dark:bg-zinc-900 dark:text-white"
            >
              {workspaces.map((workspace) => (
                <option key={workspace.id} value={workspace.id}>
                  {workspace.name}
                </option>
              ))}
            </select>
          )}

          {workspaceId && channels.length > 0 && (
            <button
              type="button"
              onClick={() => void refreshChannels()}
              disabled={channelsLoading}
              className="inline-flex h-9 cursor-pointer items-center gap-1.5 rounded-full border border-zinc-200 bg-white px-3.5 text-xs font-medium text-zinc-700 transition-colors hover:bg-zinc-50 disabled:opacity-50 dark:border-zinc-800 dark:bg-zinc-900 dark:text-zinc-300 dark:hover:bg-zinc-800"
            >
              <RefreshCw
                size={13}
                className={channelsLoading ? "animate-spin" : ""}
              />
              Refresh
            </button>
          )}

          <button
            type="button"
            onClick={() => void handleConnect()}
            disabled={!canConnect}
            className="inline-flex h-9 cursor-pointer items-center gap-1.5 rounded-full bg-zinc-950 px-4 text-xs font-semibold text-white transition-colors hover:bg-zinc-800 disabled:cursor-not-allowed disabled:opacity-50 dark:bg-white dark:text-zinc-950 dark:hover:bg-zinc-200"
          >
            {isConnecting ? (
              <RefreshCw size={13} className="animate-spin" />
            ) : (
              <Plus size={14} />
            )}
            {isConnecting ? "Connecting…" : "Connect YouTube"}
          </button>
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
            onClick={() => {
              setWorkspaceLoading(true);
              setWorkspaceRetry((a) => a + 1);
            }}
            className="rounded-full border border-red-300 px-3 py-1 text-xs font-medium dark:border-red-500/40"
          >
            Retry
          </button>
        </div>
      )}

      {!workspaceLoading && !workspaceError && workspaces.length === 0 && (
        <div className="rounded-2xl border border-zinc-200 bg-white p-8 text-center dark:border-zinc-800/80 dark:bg-zinc-900/60">
          <h3 className="text-base font-semibold text-zinc-950 dark:text-white">
            No workspace available
          </h3>
          <p className="mx-auto mt-1.5 max-w-md text-sm text-zinc-500 dark:text-zinc-400">
            Ask a workspace owner to invite you before connecting a YouTube
            channel.
          </p>
        </div>
      )}

      {oauthFeedback && (
        <div
          className={`flex items-center gap-2 rounded-xl border px-4 py-3 text-sm ${
            oauthFeedback.kind === "success"
              ? "border-emerald-200 bg-emerald-50 text-emerald-700 dark:border-emerald-500/30 dark:bg-emerald-500/10 dark:text-emerald-400"
              : "border-red-200 bg-red-50 text-red-700 dark:border-red-500/30 dark:bg-red-500/10 dark:text-red-400"
          }`}
          role={oauthFeedback.kind === "error" ? "alert" : "status"}
        >
          {oauthFeedback.kind === "success" ? (
            <CheckCircle2 size={16} className="shrink-0" />
          ) : (
            <AlertCircle size={16} className="shrink-0" />
          )}
          {oauthFeedback.message}
        </div>
      )}

      {connectFeedback && (
        <div
          className="flex items-center gap-2 rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700 dark:border-red-500/30 dark:bg-red-500/10 dark:text-red-400"
          role="alert"
        >
          <AlertCircle size={16} className="shrink-0" />
          {connectFeedback.message}
        </div>
      )}

      {channelsError && (
        <div
          className="flex items-center justify-between gap-3 rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700 dark:border-red-500/30 dark:bg-red-500/10 dark:text-red-400"
          role="alert"
        >
          <p className="flex items-center gap-2">
            <AlertCircle size={16} className="shrink-0" />
            {channelsError}
          </p>
          <button
            type="button"
            onClick={() => {
              setChannelsLoading(true);
              setChannelRetry((a) => a + 1);
            }}
            className="rounded-full border border-red-300 px-3 py-1 text-xs font-medium dark:border-red-500/40"
          >
            Retry
          </button>
        </div>
      )}

      {workspaceId && channelsLoading && <ChannelsPageSkeleton />}

      {workspaceId &&
        !channelsLoading &&
        !channelsError &&
        channels.length === 0 && (
          <section className="flex flex-col items-center rounded-2xl border border-dashed border-zinc-300 bg-white px-6 py-16 text-center dark:border-zinc-800 dark:bg-zinc-900/40">
            <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-zinc-100 text-zinc-700 dark:bg-zinc-800 dark:text-zinc-300">
              <Radio size={20} />
            </div>
            <h3 className="mt-4 text-base font-semibold text-zinc-950 dark:text-white">
              No channels connected yet
            </h3>
            <p className="mt-1.5 max-w-md text-sm text-zinc-500 dark:text-zinc-400">
              Connect your YouTube account with Google OAuth to sync videos and
              comments.
            </p>
            <button
              type="button"
              onClick={() => void handleConnect()}
              disabled={!canConnect}
              className="mt-6 inline-flex h-10 cursor-pointer items-center gap-1.5 rounded-full bg-zinc-950 px-5 text-sm font-semibold text-white transition-colors hover:bg-zinc-800 disabled:opacity-50 dark:bg-white dark:text-zinc-950 dark:hover:bg-zinc-200"
            >
              <Plus size={15} />
              Connect YouTube
            </button>
          </section>
        )}

      {workspaceId &&
        !channelsLoading &&
        !channelsError &&
        channels.length > 0 && (
          <div className="grid gap-4 xl:grid-cols-2">
            {channels.map((channel) => {
              const operation = channelOperations[channel.id];
              const feedback = channelFeedback[channel.id];
              const connectedDate = formatConnectedDate(channel.connected_at);

              return (
                <article
                  key={channel.id}
                  className="overflow-hidden rounded-2xl border border-zinc-200 bg-white transition-colors hover:border-zinc-300 dark:border-zinc-800/80 dark:bg-zinc-900/60 dark:hover:border-zinc-700"
                >
                  <div className="flex items-start gap-4 p-5">
                    {channel.thumbnail_url ? (
                      <Image
                        src={channel.thumbnail_url}
                        alt=""
                        width={48}
                        height={48}
                        unoptimized
                        className="h-12 w-12 shrink-0 rounded-full border border-zinc-200 object-cover dark:border-zinc-700"
                      />
                    ) : (
                      <div className="flex h-12 w-12 shrink-0 items-center justify-center rounded-full bg-zinc-100 text-zinc-500 dark:bg-zinc-800 dark:text-zinc-400">
                        <Video size={20} />
                      </div>
                    )}

                    <div className="min-w-0 flex-1">
                      <div className="flex flex-wrap items-start justify-between gap-2">
                        <div className="min-w-0">
                          <h3 className="truncate text-base font-semibold text-zinc-950 dark:text-white">
                            {channel.title}
                          </h3>
                          {channel.custom_url && (
                            <p className="truncate text-xs text-zinc-500 dark:text-zinc-400">
                              {channel.custom_url}
                            </p>
                          )}
                        </div>
                        <span className="inline-flex shrink-0 items-center gap-1.5 rounded-full border border-emerald-200 bg-emerald-50 px-2.5 py-0.5 text-[11px] font-medium text-emerald-700 dark:border-emerald-500/30 dark:bg-emerald-500/15 dark:text-emerald-400">
                          <span className="h-1.5 w-1.5 rounded-full bg-emerald-500" />
                          Connected
                        </span>
                      </div>

                      <div className="mt-4 flex flex-wrap gap-x-6 gap-y-2 border-t border-zinc-100 pt-3 text-xs dark:border-zinc-800/80">
                        <div>
                          <span className="text-zinc-400 dark:text-zinc-500">
                            ID:{" "}
                          </span>
                          <span className="font-mono text-zinc-600 dark:text-zinc-300">
                            {channel.youtube_channel_id}
                          </span>
                        </div>
                        {connectedDate && (
                          <div>
                            <span className="text-zinc-400 dark:text-zinc-500">
                              Connected:{" "}
                            </span>
                            <span className="text-zinc-600 dark:text-zinc-300">
                              {connectedDate}
                            </span>
                          </div>
                        )}
                      </div>
                    </div>
                  </div>

                  <div className="flex flex-wrap gap-2 border-t border-zinc-100 bg-zinc-50/70 px-5 py-3 dark:border-zinc-800/80 dark:bg-zinc-950/40">
                    <button
                      type="button"
                      onClick={() =>
                        void handleChannelSync(channel, "channel")
                      }
                      disabled={Boolean(operation)}
                      className="inline-flex h-8 flex-1 cursor-pointer items-center justify-center gap-1.5 rounded-full border border-zinc-200 bg-white px-3 text-xs font-medium text-zinc-700 transition-colors hover:bg-zinc-100 disabled:opacity-50 dark:border-zinc-700 dark:bg-zinc-900 dark:text-zinc-200 dark:hover:bg-zinc-800"
                    >
                      <RefreshCw
                        size={12}
                        className={operation === "channel" ? "animate-spin" : ""}
                      />
                      {operation === "channel"
                        ? "Syncing channel…"
                        : "Sync channel"}
                    </button>
                    <button
                      type="button"
                      onClick={() =>
                        void handleChannelSync(channel, "videos")
                      }
                      disabled={Boolean(operation)}
                      className="inline-flex h-8 flex-1 cursor-pointer items-center justify-center gap-1.5 rounded-full bg-zinc-950 px-3 text-xs font-semibold text-white transition-colors hover:bg-zinc-800 disabled:opacity-50 dark:bg-white dark:text-zinc-950 dark:hover:bg-zinc-200"
                    >
                      <Video size={13} />
                      {operation === "videos"
                        ? "Syncing videos…"
                        : "Sync videos"}
                    </button>
                  </div>

                  {feedback && (
                    <p
                      className={`flex items-center gap-2 border-t border-zinc-100 px-5 py-2.5 text-xs dark:border-zinc-800/80 ${
                        feedback.kind === "success"
                          ? "text-emerald-700 dark:text-emerald-400"
                          : "text-red-700 dark:text-red-400"
                      }`}
                      role={feedback.kind === "error" ? "alert" : "status"}
                    >
                      {feedback.kind === "success" ? (
                        <CheckCircle2 size={14} className="shrink-0" />
                      ) : (
                        <AlertCircle size={14} className="shrink-0" />
                      )}
                      {feedback.message}
                    </p>
                  )}
                </article>
              );
            })}
          </div>
        )}
    </div>
  );
}
