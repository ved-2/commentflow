"use client";

import Link from "next/link";
import { ArrowRight, Play } from "lucide-react";
import { useEffect } from "react";

import { useAuth } from "@/components/auth/auth-provider";
import { ThemeToggle } from "@/components/theme/theme-provider";

export function LandingNavbar() {
  const { isAuthenticated, restoreSession } = useAuth();

  useEffect(() => {
    if (!isAuthenticated) {
      void restoreSession();
    }
  }, [isAuthenticated, restoreSession]);

  return (
    <header className="sticky top-0 z-40 border-b border-zinc-200/80 bg-white/85 backdrop-blur-md transition-colors duration-150 dark:border-zinc-800/70 dark:bg-[#0c0c0e]/85">
      <nav className="mx-auto flex h-16 max-w-7xl items-center justify-between px-4 sm:px-6 lg:px-8">
        <Link href="/" className="flex items-center gap-2.5">
          <span className="flex h-7 w-9 items-center justify-center rounded-lg bg-[#FF0033] text-white">
            <Play size={13} fill="currentColor" strokeWidth={0} />
          </span>
          <span className="text-base font-bold tracking-tight text-zinc-950 dark:text-white">
            CommentFlow
          </span>
        </Link>

        <div className="hidden items-center gap-7 md:flex">
          <a
            href="#features"
            className="text-sm text-zinc-600 transition-colors hover:text-zinc-950 dark:text-zinc-400 dark:hover:text-white"
          >
            Features
          </a>
          <a
            href="#how-it-works"
            className="text-sm text-zinc-600 transition-colors hover:text-zinc-950 dark:text-zinc-400 dark:hover:text-white"
          >
            How it works
          </a>
          <a
            href="#examples"
            className="text-sm text-zinc-600 transition-colors hover:text-zinc-950 dark:text-zinc-400 dark:hover:text-white"
          >
            Examples
          </a>
          <a
            href="#faq"
            className="text-sm text-zinc-600 transition-colors hover:text-zinc-950 dark:text-zinc-400 dark:hover:text-white"
          >
            FAQ
          </a>
        </div>

        <div className="flex items-center gap-2.5">
          <ThemeToggle />

          {isAuthenticated ? (
            <Link
              href="/dashboard"
              className="inline-flex h-9 items-center gap-1.5 rounded-full bg-zinc-950 px-4 text-sm font-semibold text-white transition-colors hover:bg-zinc-800 dark:bg-white dark:text-zinc-950 dark:hover:bg-zinc-200"
            >
              <span>Open dashboard</span>
              <ArrowRight className="h-4 w-4" />
            </Link>
          ) : (
            <>
              <Link
                href="/login"
                className="rounded-full px-3.5 py-2 text-sm font-medium text-zinc-600 transition-colors hover:text-zinc-950 dark:text-zinc-300 dark:hover:text-white"
              >
                Sign in
              </Link>
              <Link
                href="/signup"
                className="inline-flex h-9 items-center gap-1.5 rounded-full bg-zinc-950 px-4 text-sm font-semibold text-white transition-colors hover:bg-zinc-800 dark:bg-white dark:text-zinc-950 dark:hover:bg-zinc-200"
              >
                <span>Get started</span>
                <ArrowRight className="h-4 w-4" />
              </Link>
            </>
          )}
        </div>
      </nav>
    </header>
  );
}
