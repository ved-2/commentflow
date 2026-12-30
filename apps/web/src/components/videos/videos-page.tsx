"use client";

import Image from "next/image";
import Link from "next/link";
import {
  AlertCircle,
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  ExternalLink,
  MessageSquare,
  RefreshCw,
  Search,
  Video,
  X,
} from "lucide-react";
import {
  useCallback,
  useEffect,
  useRef,
  useState,
  type FormEvent,
} from "react";

import { useAuth } from "@/components/auth/auth-provider";
import {
  listChannels,
  listWorkspaces,
  syncChannelVideos,
  type YouTubeChannel,
} from "@/lib/channels-api";
import type { Workspace } from "@/lib/workspaces-api";
import { listVideos, type VideoListData } from "@/lib/videos-api";

const PAGE_SIZE = 20;

type Feedback = {
  kind: "success" | "error";
  message: string;
};

function getErrorMessage(error: unknown): string {
  return error instanceof Error
    ? error.message
    : "Something went wrong. Please try again.";
}

function formatDate(value: string | null): string | null {
  if (!value) return null;
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return null;
  return new Intl.DateTimeFormat(undefined, { dateStyle: "medium" }).format(
    date,
  );
}

function formatDuration(value: number | null): string | null {
  if (value === null || value < 0) return null;
  const seconds = Math.floor(value);
  const hours = Math.floor(seconds / 3600);
  const minutes = Math.floor((seconds % 3600) / 60);
  const remainingSeconds = seconds % 60;

  if (hours > 0) {
    return `${hours}:${String(minutes).padStart(2, "0")}:${String(remainingSeconds).padStart(2, "0")}`;
  }
  return `${minutes}:${String(remainingSeconds).padStart(2, "0")}`;
}

function VideosLoadingSkeleton() {
  return (
    <div
      className="grid gap-4 sm:grid-cols-2 2xl:grid-cols-3"
      aria-busy="true"
      aria-label="Loading videos"
    >
      {Array.from({ length: 6 }, (_, index) => (
        <div
          key={index}
          className="overflow-hidden rounded-2xl border border-zinc-200 bg-white dark:border-zinc-800/80 dark:bg-zinc-900/60"
        >
          <div className="aspect-video animate-pulse bg-zinc-100 dark:bg-zinc-800/80" />
          <div className="space-y-3 p-4">
            <div className="h-4 w-4/5 animate-pulse rounded bg-zinc-100 dark:bg-zinc-800/80" />
            <div className="h-3.5 w-2/5 animate-pulse rounded bg-zinc-100 dark:bg-zinc-800/80" />
            <div className="h-3 w-3/5 animate-pulse rounded bg-zinc-100 dark:bg-zinc-800/80" />
          </div>
        </div>
      ))}
    </div>
  );
}

export function VideosPage() {
  const { apiFetch, user } = useAuth();
  const [workspaces, setWorkspaces] = useState<Workspace[]>([]);
  const [workspaceId, setWorkspaceId] = useState("");
  const [workspaceLoading, setWorkspaceLoading] = useState(true);
  const [workspaceError, setWorkspaceError] = useState<string | null>(null);
  const [workspaceRetry, setWorkspaceRetry] = useState(0);
  const [channels, setChannels] = useState<YouTubeChannel[]>([]);
  const [channelsLoading, setChannelsLoading] = useState(true);
  const [channelsError, setChannelsError] = useState<string | null>(null);
  const [channelsRetry, setChannelsRetry] = useState(0);
  const [videoList, setVideoList] = useState<VideoListData | null>(null);
  const [videosLoading, setVideosLoading] = useState(true);
  const [videosError, setVideosError] = useState<string | null>(null);
  const [videosRetry, setVideosRetry] = useState(0);
  const [searchInput, setSearchInput] = useState("");
  const [search, setSearch] = useState("");
  const [channelFilter, setChannelFilter] = useState("");
  const [page, setPage] = useState(1);
  const [syncingChannelId, setSyncingChannelId] = useState<string | null>(null);
  const [syncFeedback, setSyncFeedback] = useState<Feedback | null>(null);
  const syncInProgress = useRef(false);

  const fetchVideos = useCallback(() => {
    if (!user || !workspaceId) return Promise.resolve(null);
    return listVideos(apiFetch, user.id, workspaceId, {
      page,
      pageSize: PAGE_SIZE,
      channelId: channelFilter,
      search,
    });
  }, [apiFetch, channelFilter, page, search, user, workspaceId]);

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
        if (nextWorkspaces.length === 0) {
          setChannelsLoading(false);
          setVideosLoading(false);
        }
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
    void listChannels(apiFetch, user.id, workspaceId)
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
  }, [apiFetch, channelsRetry, user, workspaceId]);

  useEffect(() => {
    if (!workspaceId || !user) return;
    let isCurrent = true;
    void fetchVideos()
      .then((nextVideoList) => {
        if (isCurrent && nextVideoList) {
          setVideoList(nextVideoList);
          setVideosError(null);
        }
      })
      .catch((error: unknown) => {
        if (isCurrent) setVideosError(getErrorMessage(error));
      })
      .finally(() => {
        if (isCurrent) setVideosLoading(false);
      });
    return () => {
      isCurrent = false;
    };
  }, [fetchVideos, user, workspaceId, videosRetry]);

  const refreshVideos = useCallback(async () => {
    setVideosLoading(true);
    try {
      const nextVideoList = await fetchVideos();
      if (nextVideoList) setVideoList(nextVideoList);
      setVideosError(null);
    } catch (error) {
      setVideosError(getErrorMessage(error));
    } finally {
      setVideosLoading(false);
    }
  }, [fetchVideos]);

  const handleSyncVideos = async () => {
    if (!workspaceId || !user || !channelFilter || syncInProgress.current) {
      return;
    }

    syncInProgress.current = true;
    setSyncingChannelId(channelFilter);
    setSyncFeedback(null);

    try {
      const result = await syncChannelVideos(
        apiFetch,
        workspaceId,
        channelFilter,
      );
      setSyncFeedback({
        kind: "success",
        message: `${result.total_fetched} fetched, ${result.created} new, ${result.updated} updated, ${result.skipped} skipped.`,
      });
      await refreshVideos();
    } catch (error) {
      setSyncFeedback({ kind: "error", message: getErrorMessage(error) });
    } finally {
      syncInProgress.current = false;
      setSyncingChannelId(null);
    }
  };

  const selectedChannel = channels.find((c) => c.id === channelFilter);
  const filtersApplied = Boolean(search || channelFilter);
  const controlsDisabled = Boolean(syncingChannelId);

  const handleSearch = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const nextSearch = searchInput.trim();
    if (nextSearch === search && page === 1) return;
    setSearch(nextSearch);
    setPage(1);
    setVideosError(null);
    setVideosLoading(true);
  };

  const clearFilters = () => {
    setSearchInput("");
    if (!filtersApplied) return;
    setSearch("");
    setChannelFilter("");
    setPage(1);
    setVideosError(null);
    setVideosLoading(true);
  };

  return (
    <div className="space-y-6">
      {/* Slim top toolbar */}
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <p className="text-sm text-zinc-500 dark:text-zinc-400">
          {videosLoading
            ? "Loading videos…"
            : videoList
              ? `${videoList.total} ${videoList.total === 1 ? "video" : "videos"}${filtersApplied ? " matching filters" : ""}`
              : "Synchronized YouTube videos"}
        </p>

        <div className="flex flex-wrap items-center gap-2">
          {!workspaceLoading && workspaces.length > 1 && (
            <select
              value={workspaceId}
              onChange={(event) => {
                setWorkspaceId(event.target.value);
                setChannelFilter("");
                setSearch("");
                setSearchInput("");
                setPage(1);
                setChannelsLoading(true);
                setVideosLoading(true);
                setChannelsError(null);
                setVideosError(null);
                setSyncFeedback(null);
              }}
              disabled={controlsDisabled}
              className="h-9 rounded-full border border-zinc-200 bg-white px-3 text-xs font-medium text-zinc-900 dark:border-zinc-800 dark:bg-zinc-900 dark:text-white"
            >
              {workspaces.map((workspace) => (
                <option key={workspace.id} value={workspace.id}>
                  {workspace.name}
                </option>
              ))}
            </select>
          )}

          {workspaceId && (
            <>
              <form
                onSubmit={handleSearch}
                className="relative flex items-center"
              >
                <Search
                  size={13}
                  className="pointer-events-none absolute left-3 text-zinc-400"
                />
                <input
                  id="video-search"
                  type="search"
                  value={searchInput}
                  onChange={(event) => setSearchInput(event.target.value)}
                  placeholder="Search videos…"
                  maxLength={200}
                  disabled={controlsDisabled}
                  className="h-9 w-44 rounded-full border border-zinc-200 bg-white pl-8 pr-3 text-xs text-zinc-900 outline-none placeholder:text-zinc-400 focus:border-zinc-400 disabled:opacity-50 sm:w-52 dark:border-zinc-800 dark:bg-zinc-900 dark:text-white dark:placeholder:text-zinc-500 dark:focus:border-zinc-600"
                />
              </form>

              <select
                value={channelFilter}
                onChange={(event) => {
                  setChannelFilter(event.target.value);
                  setPage(1);
                  setVideosError(null);
                  setVideosLoading(true);
                }}
                disabled={channelsLoading || controlsDisabled}
                aria-label="Filter by channel"
                className="h-9 max-w-44 rounded-full border border-zinc-200 bg-white px-3 text-xs font-medium text-zinc-700 outline-none focus:border-zinc-400 disabled:opacity-50 dark:border-zinc-800 dark:bg-zinc-900 dark:text-zinc-200 dark:focus:border-zinc-600"
              >
                <option value="">All channels</option>
                {channels.map((channel) => (
                  <option key={channel.id} value={channel.id}>
                    {channel.title}
                  </option>
                ))}
              </select>

              {(filtersApplied || searchInput) && (
                <button
                  type="button"
                  onClick={clearFilters}
                  disabled={controlsDisabled}
                  className="inline-flex h-9 cursor-pointer items-center gap-1 rounded-full border border-zinc-200 bg-white px-3 text-xs font-medium text-zinc-600 transition-colors hover:bg-zinc-50 disabled:opacity-50 dark:border-zinc-800 dark:bg-zinc-900 dark:text-zinc-300 dark:hover:bg-zinc-800"
                >
                  <X size={12} />
                  Clear
                </button>
              )}

              <button
                type="button"
                onClick={() => void handleSyncVideos()}
                disabled={
                  !selectedChannel ||
                  channelsLoading ||
                  videosLoading ||
                  controlsDisabled
                }
                title={
                  selectedChannel
                    ? `Sync videos from ${selectedChannel.title}`
                    : "Select a channel to sync its videos"
                }
                className="inline-flex h-9 cursor-pointer items-center gap-1.5 rounded-full bg-zinc-950 px-4 text-xs font-semibold text-white transition-colors hover:bg-zinc-800 disabled:cursor-not-allowed disabled:opacity-50 dark:bg-white dark:text-zinc-950 dark:hover:bg-zinc-200"
              >
                <RefreshCw
                  size={13}
                  className={syncingChannelId ? "animate-spin" : ""}
                />
                {syncingChannelId ? "Syncing…" : "Sync videos"}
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
        <section className="rounded-2xl border border-zinc-200 bg-white p-8 text-center dark:border-zinc-800/80 dark:bg-zinc-900/60">
          <h3 className="text-base font-semibold text-zinc-950 dark:text-white">
            No workspace available
          </h3>
          <p className="mx-auto mt-1.5 max-w-md text-sm text-zinc-500 dark:text-zinc-400">
            Ask a workspace owner to invite you before browsing videos.
          </p>
        </section>
      )}

      {workspaceId && (
        <>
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
                  setChannelsRetry((a) => a + 1);
                }}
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
              <p>
                {selectedChannel ? `${selectedChannel.title}: ` : ""}
                {syncFeedback.message}
              </p>
            </div>
          )}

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
                onClick={() => {
                  setVideosLoading(true);
                  setVideosRetry((a) => a + 1);
                }}
                className="rounded-full border border-red-300 px-3 py-1 text-xs font-medium dark:border-red-500/40"
              >
                Retry
              </button>
            </div>
          )}

          {videosLoading && <VideosLoadingSkeleton />}

          {!videosLoading &&
            !videosError &&
            videoList &&
            videoList.items.length > 0 && (
              <>
                <div className="grid gap-4 sm:grid-cols-2 2xl:grid-cols-3">
                  {videoList.items.map((video) => {
                    const publishedDate = formatDate(video.published_at);
                    const duration = formatDuration(video.duration_seconds);

                    return (
                      <article
                        key={video.id}
                        className="flex flex-col overflow-hidden rounded-2xl border border-zinc-200 bg-white transition-colors hover:border-zinc-300 dark:border-zinc-800/80 dark:bg-zinc-900/60 dark:hover:border-zinc-700"
                      >
                        <a
                          href={`https://www.youtube.com/watch?v=${encodeURIComponent(video.youtube_video_id)}`}
                          target="_blank"
                          rel="noopener noreferrer"
                          aria-label={`Open ${video.title} on YouTube`}
                          className="group relative block aspect-video overflow-hidden bg-zinc-100 dark:bg-zinc-800"
                        >
                          {video.thumbnail_url ? (
                            <Image
                              src={video.thumbnail_url}
                              alt=""
                              fill
                              unoptimized
                              sizes="(min-width: 1536px) 33vw, (min-width: 640px) 50vw, 100vw"
                              className="object-cover transition-transform duration-300 group-hover:scale-[1.02]"
                            />
                          ) : (
                            <span className="flex h-full items-center justify-center text-zinc-400 dark:text-zinc-500">
                              <Video size={28} strokeWidth={1.5} />
                            </span>
                          )}
                          <span className="absolute inset-0 flex items-center justify-center bg-black/0 text-white transition-colors group-hover:bg-black/35">
                            <ExternalLink
                              size={18}
                              className="opacity-0 transition-opacity group-hover:opacity-100"
                            />
                          </span>
                          {duration && (
                            <span className="absolute bottom-2 right-2 rounded-md bg-black/80 px-1.5 py-0.5 text-[11px] font-medium tabular-nums text-white backdrop-blur-xs">
                              {duration}
                            </span>
                          )}
                        </a>

                        <div className="flex flex-1 flex-col gap-3 p-4">
                          <div>
                            <h3 className="line-clamp-2 text-sm font-semibold leading-5 text-zinc-950 dark:text-white">
                              {video.title}
                            </h3>
                            <p className="mt-1 truncate text-xs text-zinc-500 dark:text-zinc-400">
                              {video.channel_title}
                            </p>

                            {video.description && (
                              <p className="mt-2 line-clamp-2 text-xs leading-relaxed text-zinc-500 dark:text-zinc-400">
                                {video.description}
                              </p>
                            )}
                          </div>

                          <div className="mt-auto flex items-center justify-between gap-3 border-t border-zinc-100 pt-3 text-xs text-zinc-500 dark:border-zinc-800/80 dark:text-zinc-400">
                            <span className="truncate">
                              {publishedDate ?? "—"}
                            </span>
                            <span className="inline-flex shrink-0 items-center gap-1 tabular-nums text-zinc-600 dark:text-zinc-300">
                              <MessageSquare size={12} />
                              {video.comment_count}{" "}
                              {video.comment_count === 1
                                ? "comment"
                                : "comments"}
                            </span>
                          </div>
                        </div>
                      </article>
                    );
                  })}
                </div>

                {videoList.total_pages > 1 && (
                  <div className="flex items-center justify-between border-t border-zinc-200 pt-4 dark:border-zinc-800/80">
                    <p className="text-xs text-zinc-500 dark:text-zinc-400">
                      Page {videoList.page} of {videoList.total_pages}
                    </p>
                    <div className="flex items-center gap-2">
                      <button
                        type="button"
                        onClick={() => {
                          setPage((current) => current - 1);
                          setVideosLoading(true);
                        }}
                        disabled={page <= 1 || controlsDisabled}
                        aria-label="Previous page"
                        className="inline-flex h-8 w-8 cursor-pointer items-center justify-center rounded-full border border-zinc-200 bg-white text-zinc-700 transition-colors hover:bg-zinc-50 disabled:cursor-not-allowed disabled:opacity-40 dark:border-zinc-800 dark:bg-zinc-900 dark:text-zinc-300 dark:hover:bg-zinc-800"
                      >
                        <ChevronLeft size={15} />
                      </button>
                      <button
                        type="button"
                        onClick={() => {
                          setPage((current) => current + 1);
                          setVideosLoading(true);
                        }}
                        disabled={
                          page >= videoList.total_pages || controlsDisabled
                        }
                        aria-label="Next page"
                        className="inline-flex h-8 w-8 cursor-pointer items-center justify-center rounded-full border border-zinc-200 bg-white text-zinc-700 transition-colors hover:bg-zinc-50 disabled:cursor-not-allowed disabled:opacity-40 dark:border-zinc-800 dark:bg-zinc-900 dark:text-zinc-300 dark:hover:bg-zinc-800"
                      >
                        <ChevronRight size={15} />
                      </button>
                    </div>
                  </div>
                )}
              </>
            )}

          {!videosLoading &&
            !videosError &&
            videoList?.total === 0 &&
            (filtersApplied ? (
              <section className="flex flex-col items-center rounded-2xl border border-dashed border-zinc-300 bg-white px-6 py-14 text-center dark:border-zinc-800 dark:bg-zinc-900/40">
                <h3 className="text-base font-semibold text-zinc-950 dark:text-white">
                  No videos match these filters
                </h3>
                <p className="mt-1.5 text-sm text-zinc-500 dark:text-zinc-400">
                  Try a different title or channel, or clear your filters.
                </p>
                <button
                  type="button"
                  onClick={clearFilters}
                  className="mt-5 inline-flex h-9 cursor-pointer items-center rounded-full bg-zinc-950 px-4 text-xs font-semibold text-white transition-colors hover:bg-zinc-800 dark:bg-white dark:text-zinc-950 dark:hover:bg-zinc-200"
                >
                  Clear filters
                </button>
              </section>
            ) : channels.length === 0 ? (
              <section className="flex flex-col items-center rounded-2xl border border-dashed border-zinc-300 bg-white px-6 py-14 text-center dark:border-zinc-800 dark:bg-zinc-900/40">
                <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-zinc-100 text-zinc-700 dark:bg-zinc-800 dark:text-zinc-300">
                  <Video size={20} />
                </div>
                <h3 className="mt-4 text-base font-semibold text-zinc-950 dark:text-white">
                  No connected YouTube channels
                </h3>
                <p className="mt-1.5 max-w-md text-sm text-zinc-500 dark:text-zinc-400">
                  Connect a channel before importing its videos.
                </p>
                <Link
                  href="/channels"
                  className="mt-5 inline-flex h-9 items-center gap-1.5 rounded-full bg-zinc-950 px-4 text-xs font-semibold text-white transition-colors hover:bg-zinc-800 dark:bg-white dark:text-zinc-950 dark:hover:bg-zinc-200"
                >
                  Manage channels
                  <ChevronRight size={14} />
                </Link>
              </section>
            ) : (
              <section className="flex flex-col items-center rounded-2xl border border-dashed border-zinc-300 bg-white px-6 py-14 text-center dark:border-zinc-800 dark:bg-zinc-900/40">
                <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-zinc-100 text-zinc-700 dark:bg-zinc-800 dark:text-zinc-300">
                  <Video size={20} />
                </div>
                <h3 className="mt-4 text-base font-semibold text-zinc-950 dark:text-white">
                  No synchronized videos yet
                </h3>
                <p className="mt-1.5 max-w-md text-sm text-zinc-500 dark:text-zinc-400">
                  Select a connected channel above and click Sync videos to
                  populate this library.
                </p>
              </section>
            ))}

          {!videosLoading &&
            !videosError &&
            videoList &&
            videoList.total > 0 &&
            videoList.items.length === 0 && (
              <section className="flex flex-col items-center rounded-2xl border border-dashed border-zinc-300 bg-white px-6 py-14 text-center dark:border-zinc-800 dark:bg-zinc-900/40">
                <h3 className="text-base font-semibold text-zinc-950 dark:text-white">
                  No videos on this page
                </h3>
                <p className="mt-1.5 text-sm text-zinc-500 dark:text-zinc-400">
                  The requested page is outside the current result set.
                </p>
                <button
                  type="button"
                  onClick={() => {
                    setPage(1);
                    setVideosLoading(true);
                  }}
                  className="mt-5 inline-flex h-9 cursor-pointer items-center rounded-full bg-zinc-950 px-4 text-xs font-semibold text-white transition-colors hover:bg-zinc-800 dark:bg-white dark:text-zinc-950 dark:hover:bg-zinc-200"
                >
                  Return to first page
                </button>
              </section>
            )}
        </>
      )}
    </div>
  );
}
