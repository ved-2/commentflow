"use client";

import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import { ChevronRight } from "lucide-react";

import { useAuth } from "@/components/auth/auth-provider";
import { ThemeToggle } from "@/components/theme/theme-provider";
import { listWorkspaces } from "@/lib/channels-api";
import { getAutomationStatus } from "@/lib/dashboard-api";

const pageTitles: Record<string, string> = {
  "/dashboard": "Overview",
  "/channels": "Channels",
  "/videos": "Videos",
  "/comments": "Comments",
  "/settings": "Settings",
};

export function AppHeader() {
  const pathname = usePathname();
  const { apiFetch, user } = useAuth();
  const [workspaceName, setWorkspaceName] = useState("Workspace");
  const [autoReplyEnabled, setAutoReplyEnabled] = useState<boolean | null>(null);

  useEffect(() => {
    if (!user) return;
    let isCurrent = true;
    void listWorkspaces(apiFetch, user.id)
      .then(async (items) => {
        if (!isCurrent) return;
        const first = items[0];
        if (!first) return;
        setWorkspaceName(first.name);
        try {
          const status = await getAutomationStatus(apiFetch, first.id);
          if (isCurrent) setAutoReplyEnabled(status.enabled);
        } catch {
          if (isCurrent) setAutoReplyEnabled(null);
        }
      })
      .catch(() => {
        if (isCurrent) setAutoReplyEnabled(null);
      });
    return () => {
      isCurrent = false;
    };
  }, [apiFetch, user]);

  const title =
    pageTitles[pathname] ??
    Object.entries(pageTitles).find(([path]) =>
      pathname.startsWith(`${path}/`),
    )?.[1] ??
    "CommentFlow";

  return (
    <header className="sticky top-0 z-20 flex h-16 shrink-0 items-center justify-between gap-4 border-b border-zinc-200 bg-white/85 px-5 backdrop-blur-md transition-colors duration-150 dark:border-zinc-800/80 dark:bg-[#0c0c0e]/85 sm:px-8">
      <div className="flex min-w-0 items-center gap-2 text-sm">
        <span className="hidden max-w-[160px] truncate text-zinc-500 dark:text-zinc-400 sm:inline">
          {workspaceName}
        </span>
        <ChevronRight
          size={14}
          className="hidden text-zinc-400 dark:text-zinc-600 sm:inline"
        />
        <h1 className="truncate font-semibold tracking-tight text-zinc-950 dark:text-white">
          {title}
        </h1>
      </div>

      <div className="flex shrink-0 items-center gap-2.5">
        {autoReplyEnabled !== null && (
          <div className="hidden items-center gap-2 rounded-full border border-zinc-200 bg-zinc-50 px-3 py-1.5 text-xs font-medium text-zinc-700 dark:border-zinc-800 dark:bg-zinc-900 dark:text-zinc-300 sm:flex">
            <span
              className={`h-1.5 w-1.5 rounded-full ${
                autoReplyEnabled
                  ? "bg-emerald-500"
                  : "bg-zinc-400 dark:bg-zinc-600"
              }`}
            />
            {autoReplyEnabled ? "Auto-reply on" : "Auto-reply off"}
          </div>
        )}
        <ThemeToggle />
      </div>
    </header>
  );
}
