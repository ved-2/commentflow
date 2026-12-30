"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import {
  LayoutDashboard,
  LogOut,
  MessageSquare,
  Play,
  Radio,
  Settings,
  Video,
} from "lucide-react";

import { useAuth } from "@/components/auth/auth-provider";
import { listWorkspaces } from "@/lib/channels-api";
import type { Workspace } from "@/lib/workspaces-api";

const navigationItems = [
  { label: "Overview", href: "/dashboard", icon: LayoutDashboard },
  { label: "Channels", href: "/channels", icon: Radio },
  { label: "Videos", href: "/videos", icon: Video },
  { label: "Comments", href: "/comments", icon: MessageSquare },
];

export function AppSidebar() {
  const pathname = usePathname();
  const router = useRouter();
  const { apiFetch, user, logout } = useAuth();
  const [workspace, setWorkspace] = useState<Workspace | null>(null);
  const [isLoggingOut, setIsLoggingOut] = useState(false);
  const [logoutFailed, setLogoutFailed] = useState(false);

  useEffect(() => {
    if (!user) return;
    let isCurrent = true;
    void listWorkspaces(apiFetch, user.id)
      .then((items) => {
        if (isCurrent) setWorkspace(items[0] ?? null);
      })
      .catch(() => {
        if (isCurrent) setWorkspace(null);
      });
    return () => {
      isCurrent = false;
    };
  }, [apiFetch, user]);

  const handleLogout = async () => {
    setIsLoggingOut(true);
    setLogoutFailed(false);
    try {
      await logout();
      router.replace("/login");
    } catch {
      setIsLoggingOut(false);
      setLogoutFailed(true);
    }
  };

  return (
    <aside className="flex h-screen w-60 shrink-0 flex-col border-r border-zinc-200 bg-white transition-colors duration-150 dark:border-zinc-800/80 dark:bg-[#0f0f12]">
      {/* Brand — exact same height as AppHeader */}
      <div className="flex h-16 shrink-0 items-center border-b border-zinc-200 px-5 dark:border-zinc-800/80">
        <Link href="/" className="flex items-center gap-2.5">
          <span className="flex h-6 w-8 items-center justify-center rounded-md bg-[#FF0033] text-white">
            <Play size={11} fill="currentColor" strokeWidth={0} />
          </span>
          <span className="text-[15px] font-bold tracking-tight text-zinc-950 dark:text-white">
            CommentFlow
          </span>
        </Link>
      </div>

      {/* Dynamic workspace */}
      <div className="p-3">
        <Link
          href="/settings"
          className="flex items-center gap-2.5 rounded-xl border border-zinc-200 bg-zinc-50 p-2.5 transition-colors hover:border-zinc-300 dark:border-zinc-800/80 dark:bg-zinc-900/60 dark:hover:border-zinc-700"
        >
          <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-zinc-900 text-xs font-semibold uppercase text-white dark:bg-white dark:text-zinc-950">
            {(workspace?.name ?? user?.full_name ?? "?").charAt(0)}
          </div>
          <div className="min-w-0 flex-1">
            <p className="truncate text-xs font-semibold text-zinc-950 dark:text-white">
              {workspace?.name ?? user?.full_name ?? "Loading…"}
            </p>
            <p className="truncate text-[11px] capitalize text-zinc-500 dark:text-zinc-400">
              {workspace ? `${workspace.role}` : user?.email ?? ""}
            </p>
          </div>
        </Link>
      </div>

      {/* Navigation */}
      <nav className="flex-1 space-y-0.5 overflow-y-auto px-3 py-2">
        {navigationItems.map((item) => {
          const isActive =
            pathname === item.href || pathname.startsWith(`${item.href}/`);
          const Icon = item.icon;

          return (
            <Link
              key={item.href}
              href={item.href}
              aria-current={isActive ? "page" : undefined}
              className={`flex items-center gap-2.5 rounded-lg px-3 py-2 text-sm font-medium transition-colors ${
                isActive
                  ? "bg-zinc-100 text-zinc-950 dark:bg-zinc-800/80 dark:text-white"
                  : "text-zinc-600 hover:bg-zinc-100/70 hover:text-zinc-950 dark:text-zinc-400 dark:hover:bg-zinc-900 dark:hover:text-white"
              }`}
            >
              <Icon size={16} strokeWidth={1.8} />
              <span>{item.label}</span>
            </Link>
          );
        })}
      </nav>

      {/* Bottom section */}
      <div className="space-y-0.5 border-t border-zinc-200 p-3 dark:border-zinc-800/80">
        <Link
          href="/settings"
          className={`flex items-center gap-2.5 rounded-lg px-3 py-2 text-sm font-medium transition-colors ${
            pathname.startsWith("/settings")
              ? "bg-zinc-100 text-zinc-950 dark:bg-zinc-800/80 dark:text-white"
              : "text-zinc-600 hover:bg-zinc-100/70 hover:text-zinc-950 dark:text-zinc-400 dark:hover:bg-zinc-900 dark:hover:text-white"
          }`}
        >
          <Settings size={16} strokeWidth={1.8} />
          Settings
        </Link>

        <button
          type="button"
          onClick={() => void handleLogout()}
          disabled={isLoggingOut}
          className="flex w-full cursor-pointer items-center gap-2.5 rounded-lg px-3 py-2 text-sm font-medium text-zinc-600 transition-colors hover:bg-zinc-100/70 hover:text-zinc-950 disabled:opacity-50 dark:text-zinc-400 dark:hover:bg-zinc-900 dark:hover:text-white"
        >
          <LogOut size={16} strokeWidth={1.8} />
          {isLoggingOut ? "Signing out…" : "Sign out"}
        </button>

        {logoutFailed && (
          <p className="px-3 pt-1 text-xs text-red-600 dark:text-red-400" role="alert">
            Sign out failed. Please try again.
          </p>
        )}
      </div>
    </aside>
  );
}
