"use client";

import { AlertCircle, CheckCircle2, ClipboardCheck, RefreshCw } from "lucide-react";
import { useCallback, useEffect, useState } from "react";

import { useAuth } from "@/components/auth/auth-provider";
import { listWorkspaces, type ApiFetch } from "@/lib/channels-api";
import {
  generateReplyDraft,
  publishReply,
  updateReply,
} from "@/lib/comments-api";
import {
  listPendingReplies,
  type PendingReplyItem,
} from "@/lib/dashboard-api";
import type { Workspace } from "@/lib/workspaces-api";

function formatDate(value: string | null): string {
  if (!value) return "—";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "—";
  return new Intl.DateTimeFormat(undefined, {
    dateStyle: "medium",
    timeStyle: "short",
  }).format(date);
}

function ApprovalCard({
  item,
  apiFetch,
  workspaceId,
  onChanged,
}: {
  item: PendingReplyItem;
  apiFetch: ApiFetch;
  workspaceId: string;
  onChanged: () => void;
}) {
  const [text, setText] = useState(item.approved_text ?? item.generated_text);
  const [status, setStatus] = useState(item.status);
  const [errorMessage, setErrorMessage] = useState(item.error_message);
  const [busy, setBusy] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);

  const handleSave = async () => {
    if (!text.trim()) return;
    setBusy(true);
    setActionError(null);
    try {
      const updated = await updateReply(
        apiFetch,
        workspaceId,
        item.comment_id,
        text.trim(),
      );
      setStatus(updated.status);
      setErrorMessage(updated.error_message);
      setText(updated.approved_text ?? updated.generated_text);
    } catch (err: unknown) {
      setActionError(err instanceof Error ? err.message : "Failed to save.");
    } finally {
      setBusy(false);
    }
  };

  const handlePublish = async () => {
    setBusy(true);
    setActionError(null);
    try {
      await publishReply(apiFetch, workspaceId, item.comment_id);
      setStatus("published");
      onChanged();
    } catch (err: unknown) {
      setActionError(err instanceof Error ? err.message : "Failed to publish.");
    } finally {
      setBusy(false);
    }
  };

  const handleRetryDraft = async () => {
    setBusy(true);
    setActionError(null);
    try {
      const next = await generateReplyDraft(
        apiFetch,
        workspaceId,
        item.comment_id,
      );
      setStatus(next.status);
      setErrorMessage(next.error_message);
      setText(next.approved_text ?? next.generated_text);
    } catch (err: unknown) {
      setActionError(err instanceof Error ? err.message : "Failed to retry.");
    } finally {
      setBusy(false);
    }
  };

  const badgeClass =
    status === "approved"
      ? "bg-[#FFD84D] text-[#171717]"
      : status === "draft"
        ? "bg-[#FFF3BF] text-[#171717]"
        : status === "published"
          ? "bg-[#B9E9D0] text-[#171717]"
          : "bg-[#FFF5F4] text-[#8B1E16]";

  return (
    <article className="border-2 border-[#171717] bg-white p-5 shadow-[4px_4px_0_#171717]">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <p className="font-heading text-base font-bold">
            {item.comment?.author_name ?? "Viewer"}
          </p>
          <p className="mt-1 whitespace-pre-wrap break-words text-sm text-[#33312D]">
            {item.comment?.text ?? "—"}
          </p>
        </div>
        <span
          className={`border-2 border-[#171717] px-2 py-1 font-mono text-[10px] font-semibold uppercase tracking-wider ${badgeClass}`}
        >
          {status}
        </span>
      </div>

      {errorMessage && (
        <p className="mt-3 border-l-2 border-[#B42318] pl-3 text-xs text-[#8B1E16]">
          {errorMessage}
        </p>
      )}

      {status === "published" ? (
        <p className="mt-4 inline-flex items-center gap-1.5 text-sm font-semibold text-[#245A39]">
          <CheckCircle2 size={16} />
          Published to YouTube
        </p>
      ) : status === "abstained" || status === "failed" ? (
        <div className="mt-4 flex flex-wrap gap-2">
          <button
            type="button"
            disabled={busy}
            onClick={() => void handleRetryDraft()}
            className="border-2 border-[#171717] bg-[#FFD84D] px-3 py-2 text-xs font-bold shadow-[3px_3px_0_#171717] disabled:opacity-50"
          >
            {busy ? "Retrying..." : "Retry draft"}
          </button>
        </div>
      ) : (
        <div className="mt-4 space-y-3 border-t-2 border-[#E4E1D8] pt-4">
          <label className="block font-mono text-[9px] font-semibold uppercase tracking-wider text-[#77736A]">
            Edit reply before publishing
          </label>
          <textarea
            value={text}
            onChange={(event) => setText(event.target.value)}
            disabled={busy}
            rows={3}
            className="w-full border-2 border-[#171717] p-3 text-sm leading-6 outline-none focus-visible:ring-2 focus-visible:ring-[#D99A00]"
          />
          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              disabled={busy || !text.trim()}
              onClick={() => void handleSave()}
              className="border-2 border-[#171717] bg-white px-3 py-2 text-xs font-bold disabled:opacity-50"
            >
              Save approval
            </button>
            <button
              type="button"
              disabled={busy || status !== "approved"}
              onClick={() => void handlePublish()}
              className="border-2 border-[#171717] bg-[#B9E9D0] px-3 py-2 text-xs font-bold shadow-[3px_3px_0_#171717] disabled:opacity-50"
            >
              {busy ? "Publishing..." : "Approve and publish"}
            </button>
            <button
              type="button"
              disabled={busy}
              onClick={() => void handleRetryDraft()}
              className="border-2 border-[#171717] bg-white px-3 py-2 text-xs font-bold disabled:opacity-50"
            >
              Regenerate
            </button>
          </div>
        </div>
      )}

      {actionError && (
        <p className="mt-2 text-xs text-[#8B1E16]">{actionError}</p>
      )}

      <p className="mt-4 font-mono text-[10px] uppercase tracking-wider text-[#77736A]">
        Updated {formatDate(item.updated_at ?? item.created_at)}
      </p>
    </article>
  );
}

export function ApprovalsPage() {
  const { apiFetch, user } = useAuth();
  const [workspaces, setWorkspaces] = useState<Workspace[]>([]);
  const [workspaceId, setWorkspaceId] = useState("");
  const [items, setItems] = useState<PendingReplyItem[]>([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!user) return;
    let isCurrent = true;
    void listWorkspaces(apiFetch, user.id)
      .then((ws) => {
        if (!isCurrent) return;
        setWorkspaces(ws);
        setWorkspaceId((curr) =>
          ws.some((w) => w.id === curr) ? curr : ws[0]?.id ?? "",
        );
        if (ws.length === 0) setLoading(false);
      })
      .catch((err: unknown) => {
        if (isCurrent) {
          setError(err instanceof Error ? err.message : "Unable to load workspaces.");
          setLoading(false);
        }
      });
    return () => {
      isCurrent = false;
    };
  }, [apiFetch, user]);

  const loadQueue = useCallback(
    async (targetWorkspaceId: string) => {
      if (!targetWorkspaceId) return;
      setLoading(true);
      setError(null);
      try {
        const data = await listPendingReplies(apiFetch, targetWorkspaceId, 1, 50);
        setItems(data.items);
        setTotal(data.total);
      } catch (err: unknown) {
        setError(err instanceof Error ? err.message : "Unable to load approvals.");
      } finally {
        setLoading(false);
      }
    },
    [apiFetch],
  );

  useEffect(() => {
    if (workspaceId) void loadQueue(workspaceId);
  }, [loadQueue, workspaceId]);

  return (
    <section className="space-y-7">
      <div className="flex flex-col gap-4 border-2 border-[#171717] bg-white p-5 shadow-[4px_4px_0_#171717] sm:flex-row sm:items-end sm:justify-between sm:p-7">
        <div>
          <p className="font-mono text-[10px] font-semibold uppercase tracking-[0.16em] text-[#77736A]">
            Human-in-the-loop queue
          </p>
          <h2 className="mt-2 font-heading text-2xl font-bold sm:text-3xl">
            Approvals
          </h2>
          <p className="mt-2 max-w-xl text-sm leading-6 text-[#66645D]">
            Review low-confidence drafts, complaints, business inquiries,
            guardrail-flagged replies, and abstentions across all videos.
          </p>
          <p className="mt-3 font-mono text-[10px] font-semibold uppercase tracking-wider text-[#77736A]">
            {total} {total === 1 ? "item" : "items"} in queue
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-3">
          {workspaces.length > 1 && (
            <select
              value={workspaceId}
              onChange={(event) => setWorkspaceId(event.target.value)}
              className="h-10 border-2 border-[#171717] bg-white px-3 text-sm font-semibold shadow-[3px_3px_0_#171717]"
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
            onClick={() => void loadQueue(workspaceId)}
            className="inline-flex h-10 items-center gap-2 border-2 border-[#171717] bg-white px-3.5 text-xs font-bold shadow-[3px_3px_0_#171717] disabled:opacity-50"
          >
            <RefreshCw size={14} className={loading ? "animate-spin" : ""} />
            Refresh
          </button>
        </div>
      </div>

      {error && (
        <div
          className="flex items-start gap-2 border-2 border-[#B42318] bg-[#FFF5F4] p-4 text-sm text-[#8B1E16]"
          role="alert"
        >
          <AlertCircle size={18} className="mt-0.5 shrink-0" />
          <p>{error}</p>
        </div>
      )}

      {loading ? (
        <div className="space-y-4">
          {Array.from({ length: 3 }, (_, idx) => (
            <div
              key={idx}
              className="h-36 animate-pulse border-2 border-[#171717] bg-white shadow-[4px_4px_0_#171717]"
            />
          ))}
        </div>
      ) : items.length === 0 ? (
        <section className="border-2 border-dashed border-[#8C887E] bg-white px-6 py-12 text-center">
          <div className="mx-auto flex h-12 w-12 items-center justify-center border-2 border-[#171717] bg-[#B9E9D0] shadow-[3px_3px_0_#171717]">
            <ClipboardCheck size={22} />
          </div>
          <h3 className="mt-4 font-heading text-xl font-bold">
            Approval queue is clear
          </h3>
          <p className="mx-auto mt-2 max-w-md text-sm text-[#66645D]">
            All drafted replies are either published or no comments need review
            right now.
          </p>
        </section>
      ) : (
        <div className="space-y-4">
          {items.map((item) => (
            <ApprovalCard
              key={item.id}
              item={item}
              apiFetch={apiFetch}
              workspaceId={workspaceId}
              onChanged={() => void loadQueue(workspaceId)}
            />
          ))}
        </div>
      )}
    </section>
  );
}
