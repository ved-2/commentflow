"use client";

import Link from "next/link";
import { ArrowRight, ShieldCheck } from "lucide-react";

import { useAuth } from "@/components/auth/auth-provider";
import { useTheme } from "@/components/theme/theme-provider";

export function LandingHero() {
  const { isAuthenticated } = useAuth();
  const { theme } = useTheme();
  const isLight = theme === "light";

  return (
    <section className="relative flex min-h-screen flex-col items-center justify-center overflow-hidden bg-white px-4 pb-20 pt-24 text-center transition-colors duration-150 dark:bg-[#0c0c0e] sm:px-6 sm:pb-24 sm:pt-32 lg:px-8">
      {/* Subtle square grid background */}
      <div
        aria-hidden="true"
        className="pointer-events-none absolute inset-0 z-0 opacity-70"
        style={{
          backgroundImage: isLight
            ? "linear-gradient(to right, rgba(0,0,0,0.05) 1px, transparent 1px), linear-gradient(to bottom, rgba(0,0,0,0.05) 1px, transparent 1px)"
            : "linear-gradient(to right, rgba(255,255,255,0.05) 1px, transparent 1px), linear-gradient(to bottom, rgba(255,255,255,0.05) 1px, transparent 1px)",
          backgroundSize: "40px 40px",
          maskImage:
            "radial-gradient(ellipse at 50% 42%, black 28%, transparent 78%)",
          WebkitMaskImage:
            "radial-gradient(ellipse at 50% 42%, black 28%, transparent 78%)",
        }}
      />

      {/* Atmospheric bottom mountain silhouette */}
      <div
        aria-hidden="true"
        className="pointer-events-none absolute bottom-0 left-0 right-0 z-[1] h-48 opacity-25 sm:h-64"
        style={{
          backgroundImage: isLight
            ? "radial-gradient(ellipse at 50% 100%, rgba(0, 0, 0, 0.04) 0%, transparent 70%), linear-gradient(to top, #ffffff 0%, transparent 100%)"
            : "radial-gradient(ellipse at 50% 100%, rgba(255, 255, 255, 0.05) 0%, transparent 70%), linear-gradient(to top, #0c0c0e 0%, transparent 100%)",
        }}
      >
        <svg
          viewBox="0 0 1440 240"
          fill="none"
          xmlns="http://www.w3.org/2000/svg"
          className="absolute bottom-0 h-full w-full object-cover object-bottom opacity-15 dark:opacity-20"
          preserveAspectRatio="none"
        >
          <path
            d="M0 240L120 190L240 215L360 160L480 185L600 130L720 170L840 120L960 175L1080 140L1200 195L1320 160L1440 240H0Z"
            fill={isLight ? "#d4d4d8" : "#1c1c22"}
          />
          <path
            d="M0 240L160 210L320 230L480 190L640 220L800 180L960 210L1120 195L1280 225L1440 240H0Z"
            fill={isLight ? "#e4e4e7" : "#141418"}
          />
        </svg>
      </div>

      {/* Centered Hero Content */}
      <div className="relative z-10 mx-auto flex w-full max-w-5xl flex-col items-center text-center lg:max-w-6xl">
        <div className="mb-7 inline-flex max-w-full items-center gap-2 rounded-full border border-zinc-200 bg-zinc-100 px-3.5 py-1 text-xs text-zinc-700 shadow-xs backdrop-blur-sm dark:border-zinc-800 dark:bg-zinc-900/90 dark:text-zinc-300 sm:mb-8 sm:text-[13px]">
          <span className="shrink-0 rounded-full bg-zinc-950 px-2 py-0.5 text-[10px] font-semibold text-white dark:bg-white dark:text-zinc-950 sm:text-[11px]">
            New
          </span>
          <span className="truncate">
            Transcript + PDF grounded auto-replies are live
          </span>
        </div>

        <h1 className="max-w-5xl text-center text-4xl font-medium leading-[1.08] tracking-tight text-zinc-950 dark:text-white sm:text-6xl sm:leading-[1.05] md:text-7xl lg:text-[5.25rem]">
          Reply to every comment, <br />
          in your own voice
        </h1>

        <div className="mx-auto mt-5 max-w-3xl px-2 text-center text-sm leading-relaxed text-zinc-600 dark:text-zinc-400 sm:mt-6 sm:text-base md:text-lg lg:max-w-4xl">
          <p className="block">
            Sync YouTube comments, answer technical questions from transcripts
            and uploaded PDFs in seconds.
          </p>
          <p className="block text-zinc-500 dark:text-zinc-400 sm:mt-1">
            Auto-publish high-confidence replies and hold sensitive ones for
            your approval automatically.
          </p>
        </div>

        <div className="mt-8 flex w-full flex-col items-center justify-center gap-5 sm:mt-9 sm:w-auto sm:flex-row sm:gap-7">
          <Link
            href={isAuthenticated ? "/dashboard" : "/signup"}
            className="inline-flex w-full cursor-pointer items-center justify-center gap-2 rounded-full bg-zinc-950 px-6 py-2.5 text-sm font-medium text-white shadow-md transition-all duration-150 hover:bg-zinc-800 dark:bg-white dark:text-zinc-950 dark:hover:bg-zinc-200 sm:w-auto"
          >
            <span>{isAuthenticated ? "Open dashboard" : "Start free"}</span>
            <ArrowRight className="h-4 w-4" />
          </Link>

          <div className="flex items-center gap-2.5 text-left">
            <div className="flex h-5 w-5 shrink-0 items-center justify-center text-emerald-600 dark:text-emerald-400">
              <ShieldCheck className="h-5 w-5" />
            </div>
            <div className="flex flex-col leading-tight">
              <span className="text-sm font-semibold text-zinc-950 dark:text-white">
                Guardrail-safe
              </span>
              <span className="text-xs text-zinc-500 dark:text-zinc-400">
                Confidence-gated publishing
              </span>
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}
