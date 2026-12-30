"use client";

import Link from "next/link";

import { useAuth } from "@/components/auth/auth-provider";

export function LandingCTA() {
  const { isAuthenticated } = useAuth();

  return (
    <section className="relative w-full border-t border-zinc-200 bg-white px-4 py-20 transition-colors duration-150 dark:border-zinc-900 dark:bg-[#0c0c0e] sm:px-8 sm:py-24 lg:px-12">
      <div className="mx-auto max-w-7xl">
        <div className="grid grid-cols-1 items-center gap-8 rounded-[28px] border border-zinc-200 bg-[#fbfbfa] p-7 text-zinc-950 shadow-xl dark:border-zinc-800/90 dark:bg-[#16161d] dark:text-white dark:shadow-2xl sm:rounded-[36px] sm:p-10 lg:grid-cols-12 lg:gap-12 lg:p-12">
          <div className="flex flex-col justify-between lg:col-span-7">
            <h2 className="text-3xl font-semibold leading-tight tracking-tight text-zinc-950 dark:text-white sm:text-4xl md:text-5xl">
              Your comment section, finally effortless
            </h2>
            <p className="mt-4 max-w-xl text-sm leading-relaxed text-zinc-600 dark:text-zinc-400 sm:text-base md:text-lg">
              Connect your channel today and let transcripts, PDFs, guardrails,
              and confidence-gated auto-replies handle the repetitive work.
            </p>

            <div className="mt-7 flex flex-wrap items-center gap-3 sm:mt-8">
              <Link
                href={isAuthenticated ? "/dashboard" : "/signup"}
                className="cursor-pointer rounded-full bg-zinc-950 px-5 py-2.5 text-xs font-semibold text-white shadow-sm transition-all duration-150 hover:bg-zinc-800 dark:bg-white dark:text-zinc-950 dark:hover:bg-zinc-200 sm:px-6 sm:text-sm"
              >
                {isAuthenticated ? "Open dashboard" : "Get started free"}
              </Link>
              <a
                href="#how-it-works"
                className="cursor-pointer rounded-full border border-zinc-200 bg-white px-4 py-2.5 text-xs font-medium text-zinc-900 shadow-xs transition-all duration-150 hover:bg-zinc-100 dark:border-zinc-700 dark:bg-zinc-900 dark:text-zinc-200 dark:hover:bg-zinc-800 sm:px-5 sm:text-sm"
              >
                See how it works
              </a>
            </div>
          </div>

          <div className="flex flex-col justify-between border-t border-zinc-200 pt-6 dark:border-zinc-800 lg:col-span-5 lg:border-l lg:border-t-0 lg:pl-10 lg:pt-0">
            <p className="text-sm leading-relaxed text-zinc-700 dark:text-zinc-300 sm:text-base">
              &ldquo;We attached our project PDF to one demo video and
              CommentFlow answered feasibility, tech stack, and challenge
              questions accurately while holding sensitive comments for us.&rdquo;
            </p>

            <div className="mt-6 flex items-center gap-3">
              <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full border border-zinc-200 bg-zinc-100 text-sm font-bold text-zinc-900 dark:border-zinc-700 dark:bg-zinc-800 dark:text-white">
                RM
              </div>
              <div className="flex flex-col leading-tight">
                <span className="text-sm font-semibold text-zinc-950 dark:text-white">
                  Rohan Mehta
                </span>
                <span className="mt-0.5 text-xs text-zinc-500 dark:text-zinc-400">
                  Tech Creator · 140K subscribers
                </span>
              </div>
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}
