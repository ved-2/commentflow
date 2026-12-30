"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  AlertCircle,
  Bot,
  CheckCircle2,
  ChevronRight,
  LogOut,
  Radio,
  Save,
  User as UserIcon,
} from "lucide-react";
import { useEffect, useState } from "react";

import { useAuth } from "@/components/auth/auth-provider";
import { listWorkspaces } from "@/lib/channels-api";
import {
  getWorkspaceAISettings,
  updateWorkspaceAISettings,
  type WorkspaceAISettings,
} from "@/lib/dashboard-api";
import type { Workspace } from "@/lib/workspaces-api";

function ToggleSwitch({
  checked,
  onChange,
  label,
  description,
  disabled,
}: {
  checked: boolean;
  onChange: (next: boolean) => void;
  label: string;
  description: string;
  disabled?: boolean;
}) {
  return (
    <div className="flex items-start justify-between gap-4 rounded-xl border border-zinc-200 bg-zinc-50/70 p-4 dark:border-zinc-800/80 dark:bg-zinc-950/40">
      <div className="min-w-0">
        <p className="text-sm font-medium text-zinc-950 dark:text-white">
          {label}
        </p>
        <p className="mt-0.5 text-xs leading-relaxed text-zinc-500 dark:text-zinc-400">
          {description}
        </p>
      </div>
      <button
        type="button"
        role="switch"
        aria-checked={checked}
        disabled={disabled}
        onClick={() => onChange(!checked)}
        className={`relative inline-flex h-6 w-11 shrink-0 cursor-pointer items-center rounded-full transition-colors disabled:cursor-not-allowed disabled:opacity-50 ${
          checked
            ? "bg-zinc-950 dark:bg-emerald-500"
            : "bg-zinc-300 dark:bg-zinc-700"
        }`}
      >
        <span
          className={`inline-block h-4 w-4 rounded-full bg-white shadow-xs transition-transform ${
            checked ? "translate-x-6" : "translate-x-1"
          }`}
        />
      </button>
    </div>
  );
}

const REPLY_STYLES: Array<{
  value: WorkspaceAISettings["reply_style"];
  label: string;
}> = [
  { value: "friendly", label: "Friendly" },
  { value: "professional", label: "Professional" },
  { value: "casual", label: "Casual" },
  { value: "technical", label: "Technical" },
  { value: "concise", label: "Short & concise" },
];

export function SettingsPage() {
  const router = useRouter();
  const { apiFetch, user, logout } = useAuth();
  const [workspaces, setWorkspaces] = useState<Workspace[]>([]);
  const [workspaceId, setWorkspaceId] = useState("");
  const [form, setForm] = useState<WorkspaceAISettings | null>(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [savedMessage, setSavedMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [signingOut, setSigningOut] = useState(false);

  useEffect(() => {
    if (!user) return;
    let isCurrent = true;
    void listWorkspaces(apiFetch, user.id)
      .then((items) => {
        if (!isCurrent) return;
        setWorkspaces(items);
        setWorkspaceId(items[0]?.id ?? "");
        if (items.length === 0) setLoading(false);
      })
      .catch((err: unknown) => {
        if (isCurrent) {
          setError(
            err instanceof Error ? err.message : "Unable to load workspace.",
          );
          setLoading(false);
        }
      });
    return () => {
      isCurrent = false;
    };
  }, [apiFetch, user]);

  useEffect(() => {
    if (!workspaceId) return;
    let isCurrent = true;
    setLoading(true);
    setError(null);
    setSavedMessage(null);
    void getWorkspaceAISettings(apiFetch, workspaceId)
      .then((data) => {
        if (isCurrent) setForm(data);
      })
      .catch((err: unknown) => {
        if (isCurrent) {
          setError(
            err instanceof Error ? err.message : "Unable to load settings.",
          );
        }
      })
      .finally(() => {
        if (isCurrent) setLoading(false);
      });
    return () => {
      isCurrent = false;
    };
  }, [apiFetch, workspaceId]);

  const activeWorkspace =
    workspaces.find((item) => item.id === workspaceId) ?? null;

  const handleSave = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!workspaceId || !form || saving) return;
    setSaving(true);
    setError(null);
    setSavedMessage(null);
    try {
      const updated = await updateWorkspaceAISettings(
        apiFetch,
        workspaceId,
        form,
      );
      setForm(updated);
      setSavedMessage("Settings saved and active immediately.");
    } catch (err: unknown) {
      setError(
        err instanceof Error ? err.message : "Unable to save settings.",
      );
    } finally {
      setSaving(false);
    }
  };

  const handleLogout = async () => {
    setSigningOut(true);
    try {
      await logout();
      router.replace("/login");
    } catch {
      setSigningOut(false);
      setError("Sign out failed. Please try again.");
    }
  };

  return (
    <div className="space-y-6">
      {error && (
        <div
          className="flex items-center gap-2 rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700 dark:border-red-500/30 dark:bg-red-500/10 dark:text-red-400"
          role="alert"
        >
          <AlertCircle size={16} className="shrink-0" />
          <p>{error}</p>
        </div>
      )}

      {savedMessage && (
        <div
          className="flex items-center gap-2 rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-700 dark:border-emerald-500/30 dark:bg-emerald-500/10 dark:text-emerald-400"
          role="status"
        >
          <CheckCircle2 size={16} className="shrink-0" />
          <p>{savedMessage}</p>
        </div>
      )}

      {/* Account & Workspace */}
      <div className="grid gap-4 xl:grid-cols-2">
        <section className="flex flex-col rounded-2xl border border-zinc-200 bg-white p-5 dark:border-zinc-800/80 dark:bg-zinc-900/60">
          <div className="flex items-center gap-2 border-b border-zinc-100 pb-3 dark:border-zinc-800/80">
            <UserIcon
              size={15}
              className="text-zinc-500 dark:text-zinc-400"
            />
            <h3 className="text-sm font-semibold text-zinc-950 dark:text-white">
              Account
            </h3>
          </div>

          <dl className="mt-4 space-y-3 text-sm">
            <div>
              <dt className="text-xs text-zinc-500 dark:text-zinc-400">
                Full name
              </dt>
              <dd className="mt-0.5 font-medium text-zinc-950 dark:text-white">
                {user?.full_name || "—"}
              </dd>
            </div>
            <div>
              <dt className="text-xs text-zinc-500 dark:text-zinc-400">Email</dt>
              <dd className="mt-0.5 font-medium text-zinc-950 dark:text-white">
                {user?.email || "—"}
              </dd>
            </div>
          </dl>

          <div className="mt-6">
            <button
              type="button"
              disabled={signingOut}
              onClick={() => void handleLogout()}
              className="inline-flex h-9 cursor-pointer items-center gap-1.5 rounded-full border border-red-200 bg-red-50 px-4 text-xs font-medium text-red-700 transition-colors hover:bg-red-100 disabled:opacity-50 dark:border-red-500/30 dark:bg-red-500/10 dark:text-red-400 dark:hover:bg-red-500/20"
            >
              <LogOut size={13} />
              {signingOut ? "Signing out…" : "Sign out"}
            </button>
          </div>
        </section>

        <section className="flex flex-col rounded-2xl border border-zinc-200 bg-white p-5 dark:border-zinc-800/80 dark:bg-zinc-900/60">
          <div className="flex items-center gap-2 border-b border-zinc-100 pb-3 dark:border-zinc-800/80">
            <Radio size={15} className="text-zinc-500 dark:text-zinc-400" />
            <h3 className="text-sm font-semibold text-zinc-950 dark:text-white">
              Workspace & YouTube
            </h3>
          </div>

          <dl className="mt-4 space-y-3 text-sm">
            <div>
              <dt className="text-xs text-zinc-500 dark:text-zinc-400">
                Workspace name
              </dt>
              <dd className="mt-0.5 font-medium text-zinc-950 dark:text-white">
                {activeWorkspace?.name ?? "—"}
              </dd>
            </div>
            <div>
              <dt className="text-xs text-zinc-500 dark:text-zinc-400">Role</dt>
              <dd className="mt-1">
                <span className="inline-flex items-center rounded-full border border-zinc-200 bg-zinc-100 px-2.5 py-0.5 text-[11px] font-medium capitalize text-zinc-700 dark:border-zinc-700 dark:bg-zinc-800 dark:text-zinc-300">
                  {activeWorkspace?.role ?? "member"}
                </span>
              </dd>
            </div>
          </dl>

          <div className="mt-6">
            <Link
              href="/channels"
              className="inline-flex h-9 items-center gap-1.5 rounded-full border border-zinc-200 bg-white px-4 text-xs font-medium text-zinc-700 transition-colors hover:bg-zinc-50 dark:border-zinc-700 dark:bg-zinc-900 dark:text-zinc-200 dark:hover:bg-zinc-800"
            >
              Manage connected YouTube channels
              <ChevronRight size={13} />
            </Link>
          </div>
        </section>
      </div>

      {/* AI Auto-Reply & Caching */}
      <form
        onSubmit={(event) => void handleSave(event)}
        className="space-y-6 rounded-2xl border border-zinc-200 bg-white p-5 sm:p-6 dark:border-zinc-800/80 dark:bg-zinc-900/60"
      >
        <div className="flex items-center justify-between gap-3 border-b border-zinc-100 pb-3 dark:border-zinc-800/80">
          <div className="flex items-center gap-2">
            <Bot size={16} className="text-zinc-500 dark:text-zinc-400" />
            <h3 className="text-sm font-semibold text-zinc-950 dark:text-white">
              AI Auto-Reply & Caching
            </h3>
          </div>
          {workspaces.length > 1 && (
            <select
              value={workspaceId}
              onChange={(event) => setWorkspaceId(event.target.value)}
              className="h-8 rounded-full border border-zinc-200 bg-white px-3 text-xs font-medium text-zinc-900 dark:border-zinc-800 dark:bg-zinc-900 dark:text-white"
            >
              {workspaces.map((workspace) => (
                <option key={workspace.id} value={workspace.id}>
                  {workspace.name}
                </option>
              ))}
            </select>
          )}
        </div>

        {loading || !form ? (
          <div className="space-y-4" aria-busy="true">
            <div className="grid gap-4 lg:grid-cols-2">
              <div className="h-20 animate-pulse rounded-xl bg-zinc-100 dark:bg-zinc-800/60" />
              <div className="h-20 animate-pulse rounded-xl bg-zinc-100 dark:bg-zinc-800/60" />
            </div>
            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
              <div className="h-20 animate-pulse rounded-xl bg-zinc-100 dark:bg-zinc-800/60" />
              <div className="h-20 animate-pulse rounded-xl bg-zinc-100 dark:bg-zinc-800/60" />
              <div className="h-20 animate-pulse rounded-xl bg-zinc-100 dark:bg-zinc-800/60" />
            </div>
          </div>
        ) : (
          <>
            <div className="grid gap-4 lg:grid-cols-2">
              <ToggleSwitch
                checked={form.auto_reply_enabled}
                onChange={(next) =>
                  setForm({ ...form, auto_reply_enabled: next })
                }
                label="Auto-reply polling"
                description="Automatically sync new YouTube comments and publish replies when confidence exceeds your threshold."
              />
              <ToggleSwitch
                checked={form.semantic_cache_enabled}
                onChange={(next) =>
                  setForm({ ...form, semantic_cache_enabled: next })
                }
                label="Semantic caching"
                description="Reuse verified answers for similar questions on the same video to cut AI costs and respond faster."
              />
            </div>

            <div className="grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
              <label className="flex flex-col gap-1.5">
                <div className="flex items-center justify-between">
                  <span className="text-xs font-medium text-zinc-700 dark:text-zinc-300">
                    Confidence threshold
                  </span>
                  <span className="text-xs font-semibold tabular-nums text-zinc-950 dark:text-white">
                    {Math.round(form.confidence_threshold * 100)}%
                  </span>
                </div>
                <input
                  type="range"
                  min={0.5}
                  max={1}
                  step={0.01}
                  value={form.confidence_threshold}
                  onChange={(event) =>
                    setForm({
                      ...form,
                      confidence_threshold: Number(event.target.value),
                    })
                  }
                  className="mt-1.5 accent-zinc-950 dark:accent-white"
                />
                <span className="text-[11px] text-zinc-500 dark:text-zinc-400">
                  Replies below this score wait for your approval.
                </span>
              </label>

              <label className="flex flex-col gap-1.5">
                <span className="text-xs font-medium text-zinc-700 dark:text-zinc-300">
                  Poll interval (seconds)
                </span>
                <input
                  type="number"
                  min={30}
                  max={3600}
                  value={form.poll_seconds}
                  onChange={(event) =>
                    setForm({
                      ...form,
                      poll_seconds: Number(event.target.value) || 30,
                    })
                  }
                  className="h-9 rounded-xl border border-zinc-200 bg-white px-3 text-sm tabular-nums text-zinc-950 outline-none focus:border-zinc-400 dark:border-zinc-700 dark:bg-zinc-950 dark:text-white dark:focus:border-zinc-500"
                />
                <span className="text-[11px] text-zinc-500 dark:text-zinc-400">
                  Between 30s and 3600s (1 hour).
                </span>
              </label>

              <label className="flex flex-col gap-1.5">
                <span className="text-xs font-medium text-zinc-700 dark:text-zinc-300">
                  Max comments / video per poll
                </span>
                <input
                  type="number"
                  min={1}
                  max={50}
                  value={form.max_comments_per_video}
                  onChange={(event) =>
                    setForm({
                      ...form,
                      max_comments_per_video: Number(event.target.value) || 1,
                    })
                  }
                  className="h-9 rounded-xl border border-zinc-200 bg-white px-3 text-sm tabular-nums text-zinc-950 outline-none focus:border-zinc-400 dark:border-zinc-700 dark:bg-zinc-950 dark:text-white dark:focus:border-zinc-500"
                />
                <span className="text-[11px] text-zinc-500 dark:text-zinc-400">
                  Limits how many new comments are processed per video each
                  cycle.
                </span>
              </label>

              <label className="flex flex-col gap-1.5">
                <div className="flex items-center justify-between">
                  <span className="text-xs font-medium text-zinc-700 dark:text-zinc-300">
                    Cache similarity
                  </span>
                  <span className="text-xs font-semibold tabular-nums text-zinc-950 dark:text-white">
                    {Math.round(form.semantic_cache_threshold * 100)}%
                  </span>
                </div>
                <input
                  type="range"
                  min={0.75}
                  max={0.99}
                  step={0.01}
                  value={form.semantic_cache_threshold}
                  onChange={(event) =>
                    setForm({
                      ...form,
                      semantic_cache_threshold: Number(event.target.value),
                    })
                  }
                  className="mt-1.5 accent-zinc-950 dark:accent-white"
                />
                <span className="text-[11px] text-zinc-500 dark:text-zinc-400">
                  Higher means stricter matching for cached replies.
                </span>
              </label>

              <label className="flex flex-col gap-1.5">
                <span className="text-xs font-medium text-zinc-700 dark:text-zinc-300">
                  Cache retention (hours)
                </span>
                <input
                  type="number"
                  min={1}
                  max={168}
                  value={Math.max(
                    1,
                    Math.round(form.semantic_cache_ttl_seconds / 3600),
                  )}
                  onChange={(event) =>
                    setForm({
                      ...form,
                      semantic_cache_ttl_seconds:
                        Math.min(
                          168,
                          Math.max(1, Number(event.target.value) || 1),
                        ) * 3600,
                    })
                  }
                  className="h-9 rounded-xl border border-zinc-200 bg-white px-3 text-sm tabular-nums text-zinc-950 outline-none focus:border-zinc-400 dark:border-zinc-700 dark:bg-zinc-950 dark:text-white dark:focus:border-zinc-500"
                />
                <span className="text-[11px] text-zinc-500 dark:text-zinc-400">
                  1 hour to 7 days (168 hours).
                </span>
              </label>

              <label className="flex flex-col gap-1.5">
                <span className="text-xs font-medium text-zinc-700 dark:text-zinc-300">
                  Default reply style
                </span>
                <select
                  value={form.reply_style}
                  onChange={(event) =>
                    setForm({
                      ...form,
                      reply_style: event.target
                        .value as WorkspaceAISettings["reply_style"],
                    })
                  }
                  className="h-9 rounded-xl border border-zinc-200 bg-white px-3 text-sm text-zinc-950 outline-none focus:border-zinc-400 dark:border-zinc-700 dark:bg-zinc-950 dark:text-white dark:focus:border-zinc-500"
                >
                  {REPLY_STYLES.map((style) => (
                    <option key={style.value} value={style.value}>
                      {style.label}
                    </option>
                  ))}
                </select>
                <span className="text-[11px] text-zinc-500 dark:text-zinc-400">
                  Tone used for drafted & auto-published replies.
                </span>
              </label>
            </div>

            <div className="flex justify-end border-t border-zinc-100 pt-4 dark:border-zinc-800/80">
              <button
                type="submit"
                disabled={saving}
                className="inline-flex h-9 cursor-pointer items-center gap-1.5 rounded-full bg-zinc-950 px-5 text-xs font-semibold text-white transition-colors hover:bg-zinc-800 disabled:opacity-50 dark:bg-white dark:text-zinc-950 dark:hover:bg-zinc-200"
              >
                <Save size={13} />
                {saving ? "Saving…" : "Save settings"}
              </button>
            </div>
          </>
        )}
      </form>
    </div>
  );
}
