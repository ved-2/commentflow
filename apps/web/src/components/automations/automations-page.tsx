"use client";

import { AlertCircle, Bot, RefreshCw, ShieldCheck } from "lucide-react";
import { useCallback, useEffect, useState } from "react";

import { useAuth } from "@/components/auth/auth-provider";
import { listWorkspaces } from "@/lib/channels-api";
import {
  getAutomationStatus,
  triggerAutomationPoll,
  type AutomationStatus,
  type PollResult,
} from "@/lib/dashboard-api";
import type { Workspace } from "@/lib/workspaces-api";

export function AutomationsPage() {
  const { apiFetch, user } = useAuth();
  const [workspaces, setWorkspaces] = useState<Workspace[]>([]);
  const [workspaceId, setWorkspaceId] = useState("");
  const [status, setStatus] = useState<AutomationStatus | null>(null);
  const [thresholdInput, setThresholdInput] = useState("0.85");
  const [loading, setLoading] = useState(true);
  const [polling, setPolling] = useState(false);
  const [lastPoll, setLastPoll] = useState<PollResult | null>(null);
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

  const loadStatus = useCallback(
    async (targetWorkspaceId: string) => {
      if (!targetWorkspaceId) return;
      setLoading(true);
      setError(null);
      try {
        const data = await getAutomationStatus(apiFetch, targetWorkspaceId);
        setStatus(data);
        setThresholdInput(data.confidence_threshold.toFixed(2));
      } catch (err: unknown) {
        setError(err instanceof Error ? err.message : "Unable to load status.");
      } finally {
        setLoading(false);
      }
    },
    [apiFetch],
  );

  useEffect(() => {
    if (workspaceId) void loadStatus(workspaceId);
  }, [loadStatus, workspaceId]);

  const handlePollNow = async () => {
    if (!workspaceId || polling) return;
    const parsed = Number(thresholdInput);
    const threshold =
      Number.isFinite(parsed) && parsed >= 0 && parsed <= 1
        ? parsed
        : undefined;
    setPolling(true);
    setError(null);
    try {
      const result = await triggerAutomationPoll(apiFetch, workspaceId, threshold);
      setLastPoll(result);
      await loadStatus(workspaceId);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Poll cycle failed.");
    } finally {
      setPolling(false);
    }
  };

  return (
    <section className="space-y-7">
      <div className="flex flex-col gap-4 border-2 border-[#171717] bg-white p-5 shadow-[4px_4px_0_#171717] sm:flex-row sm:items-end sm:justify-between sm:p-7">
        <div>
          <p className="font-mono text-[10px] font-semibold uppercase tracking-[0.16em] text-[#77736A]">
            AI Orchestrator & Routing
          </p>
          <h2 className="mt-2 font-heading text-2xl font-bold sm:text-3xl">
            Automations
          </h2>
          <p className="mt-2 max-w-xl text-sm leading-6 text-[#66645D]">
            Control background comment polling, confidence-gated auto-publishing,
            and review the guardrails protecting your channel.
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
            onClick={() => void loadStatus(workspaceId)}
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

      {status && (
        <>
          <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
            <div className="border-2 border-[#171717] bg-white p-5 shadow-[4px_4px_0_#171717]">
              <p className="text-xs font-medium text-[#66645D]">Auto-reply status</p>
              <p
                className={`mt-3 font-heading text-2xl font-bold ${
                  status.enabled ? "text-[#245A39]" : "text-[#66645D]"
                }`}
              >
                {status.enabled ? "Active" : "Disabled"}
              </p>
              <p className="mt-1 font-mono text-[10px] uppercase tracking-wider text-[#77736A]">
                Every {status.poll_seconds}s
              </p>
            </div>
            <div className="border-2 border-[#171717] bg-[#FFFBEB] p-5 shadow-[4px_4px_0_#171717]">
              <p className="text-xs font-medium text-[#66645D]">Pending approvals</p>
              <p className="mt-3 font-heading text-3xl font-bold">
                {status.pending_approvals}
              </p>
            </div>
            <div className="border-2 border-[#171717] bg-[#F1F8F2] p-5 shadow-[4px_4px_0_#171717]">
              <p className="text-xs font-medium text-[#66645D]">Published replies</p>
              <p className="mt-3 font-heading text-3xl font-bold">
                {status.published_replies}
              </p>
            </div>
            <div className="border-2 border-[#171717] bg-white p-5 shadow-[4px_4px_0_#171717]">
              <p className="text-xs font-medium text-[#66645D]">Abstained / Flagged</p>
              <p className="mt-3 font-heading text-3xl font-bold">
                {status.abstained_replies}
              </p>
            </div>
          </div>

          <section className="border-2 border-[#171717] bg-white p-5 shadow-[4px_4px_0_#171717]">
            <div className="flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
              <div className="space-y-1">
                <p className="inline-flex items-center gap-2 font-heading text-lg font-bold">
                  <Bot size={18} />
                  Manual sync & auto-reply trigger
                </p>
                <p className="text-xs text-[#66645D]">
                  Pulls new comments from active videos and auto-publishes only
                  when confidence meets or exceeds the threshold below.
                </p>
              </div>
              <div className="flex flex-wrap items-end gap-3">
                <label className="flex flex-col gap-1">
                  <span className="font-mono text-[9px] font-semibold uppercase tracking-wider text-[#77736A]">
                    Confidence threshold (0–1)
                  </span>
                  <input
                    type="number"
                    min="0"
                    max="1"
                    step="0.05"
                    value={thresholdInput}
                    onChange={(event) => setThresholdInput(event.target.value)}
                    className="h-10 w-28 border-2 border-[#171717] px-3 text-sm font-semibold"
                  />
                </label>
                <button
                  type="button"
                  disabled={polling}
                  onClick={() => void handlePollNow()}
                  className="inline-flex h-10 items-center gap-2 border-2 border-[#171717] bg-[#FFD84D] px-4 text-xs font-bold shadow-[3px_3px_0_#171717] disabled:opacity-50"
                >
                  <RefreshCw size={14} className={polling ? "animate-spin" : ""} />
                  {polling ? "Running..." : "Run poll now"}
                </button>
              </div>
            </div>

            {lastPoll && (
              <div className="mt-4 border-2 border-[#39845B] bg-[#F1F8F2] p-3 text-xs font-semibold text-[#245A39]">
                Synced {lastPoll.videos_synced} videos · {lastPoll.new_comments}{" "}
                new · {lastPoll.auto_published} auto-published ·{" "}
                {lastPoll.queued_for_approval} held for approval ·{" "}
                {lastPoll.abstained} abstained · {lastPoll.failed} failed
                (threshold {lastPoll.confidence_threshold.toFixed(2)})
              </div>
            )}
          </section>

          <section className="border-2 border-[#171717] bg-[#FFFDF5] p-5 shadow-[4px_4px_0_#171717]">
            <p className="inline-flex items-center gap-2 font-heading text-lg font-bold">
              <ShieldCheck size={18} />
              Active routing & guardrail rules
            </p>
            <div className="mt-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
              {[
                {
                  title: "Prompt injection & spam",
                  detail: "Blocked deterministically before calling any LLM. Never auto-replied.",
                },
                {
                  title: "Greetings",
                  detail: "Instant rule-based welcome reply with zero LLM latency.",
                },
                {
                  title: "Appreciation / Feedback / Suggestions",
                  detail: "Lightweight conversational creator reply without strict citation gating.",
                },
                {
                  title: "Complaints / Disagreements / Business",
                  detail: "Drafted respectfully and always held for human approval.",
                },
                {
                  title: "Questions & Technical Questions",
                  detail: "Full hybrid RAG over video transcript + uploaded PDFs/TXTs.",
                },
                {
                  title: "Output Guardrails",
                  detail: "Blocks API keys/secrets; holds PII, internal leaks, and promises for review.",
                },
              ].map((rule) => (
                <div
                  key={rule.title}
                  className="border-2 border-[#171717] bg-white p-3.5"
                >
                  <p className="text-xs font-bold text-[#171717]">{rule.title}</p>
                  <p className="mt-1 text-xs leading-5 text-[#66645D]">
                    {rule.detail}
                  </p>
                </div>
              ))}
            </div>
          </section>
        </>
      )}
    </section>
  );
}
