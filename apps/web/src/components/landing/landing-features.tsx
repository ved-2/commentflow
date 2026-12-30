"use client";

import Link from "next/link";
import { FileCheck } from "lucide-react";

import { useAuth } from "@/components/auth/auth-provider";

export function LandingFeatures() {
  const { isAuthenticated } = useAuth();

  return (
    <section
      id="features"
      className="mx-auto max-w-7xl px-4 py-24 sm:px-6 lg:px-8"
    >
      <div className="mb-14 text-center">
        <div className="mb-4 inline-flex items-center rounded-full border border-zinc-200 bg-zinc-100 px-3.5 py-1 text-xs font-semibold text-zinc-700 shadow-xs dark:border-zinc-800 dark:bg-zinc-900 dark:text-zinc-300">
          <span>Built for Every Creator</span>
        </div>
        <h2 className="text-3xl font-extrabold tracking-tight text-zinc-950 dark:text-white sm:text-4xl">
          Why Creators Trust CommentFlow
        </h2>
        <p className="mx-auto mt-3 max-w-2xl text-sm leading-relaxed text-zinc-600 dark:text-zinc-400 sm:text-base">
          No more spending hours replying to the same questions or letting a
          generic AI chatbot hallucinate answers on your channel.
        </p>
      </div>

      <div className="flex flex-col gap-4 md:grid md:grid-cols-[300px_1fr_300px] md:grid-rows-[220px_220px] md:gap-4">
        {/* 1. Grounded accuracy */}
        <div className="group flex min-h-[190px] flex-col justify-between rounded-2xl border border-zinc-200 bg-zinc-50 p-6 shadow-md backdrop-blur-md transition-all hover:border-zinc-300 dark:border-zinc-800/80 dark:bg-gradient-to-br dark:from-zinc-900/90 dark:via-zinc-900/60 dark:to-zinc-950 dark:shadow-xl dark:hover:border-zinc-700 md:col-start-1 md:row-start-1">
          <p className="bg-gradient-to-r from-zinc-950 via-zinc-700 to-zinc-500 bg-clip-text text-[2.6rem] font-extrabold leading-none text-transparent dark:from-white dark:via-zinc-200 dark:to-zinc-400">
            100%
          </p>
          <div>
            <p className="mb-1 text-xl font-bold text-zinc-950 dark:text-white">
              Grounded in Your Content
            </p>
            <p className="text-xs leading-relaxed text-zinc-600 dark:text-zinc-400 sm:text-[13px]">
              Every factual reply is verified against your actual video
              transcript and attached PDF documents.
            </p>
          </div>
        </div>

        {/* 2. Transcript + PDF */}
        <div className="group flex min-h-[190px] flex-col justify-between rounded-2xl border border-zinc-200 bg-zinc-50 p-6 text-zinc-950 shadow-md backdrop-blur-md transition-all hover:border-zinc-300 dark:border-zinc-800/80 dark:bg-gradient-to-br dark:from-zinc-900 dark:via-[#141418] dark:to-[#0a0a0d] dark:text-white dark:shadow-xl dark:hover:border-zinc-700 md:col-start-1 md:row-start-2">
          <div className="flex h-9 w-9 items-center justify-center rounded-xl border border-zinc-300/80 bg-zinc-200/80 text-zinc-900 shadow-xs dark:border-white/10 dark:bg-white/10 dark:text-white">
            <FileCheck className="h-5 w-5 text-zinc-700 dark:text-zinc-200" />
          </div>
          <div>
            <p className="mb-1 text-xl font-bold text-zinc-950 dark:text-white">
              Transcript + PDF RAG
            </p>
            <p className="text-xs leading-relaxed text-zinc-600 dark:text-zinc-400 sm:text-[13px]">
              Captions index automatically. Upload PDF, TXT, or MD files per
              video for deeper hybrid search.
            </p>
          </div>
        </div>

        {/* 3. Center showcase card */}
        <div className="group relative flex min-h-[350px] flex-col justify-between overflow-hidden rounded-2xl border border-zinc-800/90 bg-gradient-to-b from-[#181822] via-[#121218] to-[#09090c] text-white shadow-2xl transition-all hover:border-zinc-700 md:col-start-2 md:row-span-2 md:row-start-1 md:min-h-0">
          <div
            aria-hidden="true"
            className="pointer-events-none absolute inset-0"
            style={{
              backgroundImage:
                "radial-gradient(circle at 50% 20%, rgba(255, 255, 255, 0.08) 0%, transparent 60%), radial-gradient(circle at 80% 80%, rgba(161, 161, 170, 0.05) 0%, transparent 50%)",
            }}
          />

          <div className="relative z-10 p-6 sm:p-7">
            <span className="text-[2.6rem] font-extrabold leading-none text-white drop-shadow-md">
              24/7
            </span>
            <p className="mt-1 text-xs font-semibold text-zinc-300">
              Auto-sync & confidence-gated replies
            </p>
          </div>

          <div className="relative z-10 p-6 pt-0 sm:p-7">
            <p className="mb-2 text-xl font-bold text-white sm:text-2xl">
              Handle Hundreds of Comments Effortlessly
            </p>
            <div className="flex flex-col items-start justify-between gap-4 sm:flex-row sm:items-end">
              <p className="max-w-[320px] text-xs leading-relaxed text-zinc-300 sm:text-sm">
                Set your confidence threshold and reply style directly in
                Settings. Repeated questions hit Redis semantic cache instantly
                to cut API costs.
              </p>

              <Link
                href={isAuthenticated ? "/dashboard" : "/signup"}
                className="shrink-0 rounded-full bg-white px-5 py-2.5 text-sm font-bold text-zinc-950 shadow-md transition hover:bg-zinc-200"
              >
                {isAuthenticated ? "Open App" : "Start Free"}
              </Link>
            </div>
          </div>
        </div>

        {/* 4. Metallic Shield Card */}
        <div className="group flex min-h-[260px] flex-col items-center justify-center gap-4 rounded-2xl border border-zinc-200 bg-zinc-50 p-6 text-center shadow-md transition-all hover:border-zinc-300 dark:border-zinc-800/90 dark:bg-gradient-to-b dark:from-[#181820] dark:via-[#121217] dark:to-[#0a0a0d] dark:shadow-xl dark:hover:border-zinc-700 md:col-start-3 md:row-span-2 md:row-start-1 md:min-h-0">
          <svg
            width="80"
            height="96"
            viewBox="0 0 80 96"
            fill="none"
            xmlns="http://www.w3.org/2000/svg"
            className="drop-shadow-lg"
          >
            <defs>
              <linearGradient
                id="shield-silver"
                x1="10"
                y1="0"
                x2="70"
                y2="96"
                gradientUnits="userSpaceOnUse"
              >
                <stop offset="0%" stopColor="#f4f4f5" />
                <stop offset="35%" stopColor="#d4d4d8" />
                <stop offset="70%" stopColor="#71717a" />
                <stop offset="100%" stopColor="#27272a" />
              </linearGradient>
              <linearGradient
                id="shield-shine"
                x1="20"
                y1="4"
                x2="50"
                y2="60"
                gradientUnits="userSpaceOnUse"
              >
                <stop offset="0%" stopColor="#ffffff" stopOpacity="0.8" />
                <stop offset="100%" stopColor="#ffffff" stopOpacity="0" />
              </linearGradient>
            </defs>
            <path
              d="M40 8L70 20V46C70 66 57 84 40 90C23 84 10 66 10 46V20L40 8Z"
              fill="#000000"
              opacity="0.25"
              transform="translate(3,4)"
            />
            <path
              d="M40 8L70 20V46C70 66 57 84 40 90C23 84 10 66 10 46V20L40 8Z"
              fill="url(#shield-silver)"
            />
            <path
              d="M40 12L66 22V46C66 63 55 79 40 85C25 79 14 63 14 46V22L40 12Z"
              fill="url(#shield-shine)"
            />
            <path
              d="M32 46L38 52L50 40"
              stroke="#09090b"
              strokeWidth="4.5"
              strokeLinecap="round"
              strokeLinejoin="round"
            />
          </svg>

          <div>
            <p className="mb-2 text-2xl font-extrabold leading-none tracking-tight text-zinc-950 dark:text-white">
              Guardrails & Control
            </p>
            <p className="mx-auto max-w-[200px] text-xs leading-relaxed text-zinc-600 dark:text-zinc-400 sm:text-[13px]">
              Blocks spam and prompt injections automatically. Complaints,
              business inquiries, and low-confidence drafts always wait for your
              approval.
            </p>
          </div>
        </div>
      </div>
    </section>
  );
}
