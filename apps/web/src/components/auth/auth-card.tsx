import Link from "next/link";
import { ArrowLeft, Play } from "lucide-react";

import { API_BASE_URL } from "@/lib/api-client";

type AuthCardProps = {
  mode: "login" | "signup";
};

export function AuthCard({ mode }: AuthCardProps) {
  const isSignup = mode === "signup";

  return (
    <section className="w-full max-w-md rounded-2xl border border-zinc-200 bg-white p-7 shadow-xs transition-colors duration-150 sm:p-9 dark:border-zinc-800/80 dark:bg-zinc-900/60">
      <Link
        href="/"
        className="inline-flex items-center gap-1.5 text-xs font-medium text-zinc-500 transition-colors hover:text-zinc-950 dark:text-zinc-400 dark:hover:text-white"
      >
        <ArrowLeft size={14} />
        Back to home
      </Link>

      <div className="mt-8">
        <Link href="/" className="inline-flex items-center gap-2.5">
          <span className="flex h-6 w-8 items-center justify-center rounded-md bg-[#FF0033] text-white">
            <Play size={11} fill="currentColor" strokeWidth={0} />
          </span>
          <span className="text-lg font-bold tracking-tight text-zinc-950 dark:text-white">
            CommentFlow
          </span>
        </Link>

        <h1 className="mt-7 text-2xl font-semibold tracking-tight text-zinc-950 dark:text-white">
          {isSignup ? "Create your workspace" : "Welcome back"}
        </h1>

        <p className="mt-2 text-sm leading-relaxed text-zinc-500 dark:text-zinc-400">
          {isSignup
            ? "Continue with Google to start managing YouTube comments with AI."
            : "Sign in with Google to access your CommentFlow workspace."}
        </p>
      </div>

      <a
        href={`${API_BASE_URL}/auth/google/login`}
        className="mt-7 flex h-11 w-full items-center justify-center gap-2.5 rounded-full bg-zinc-950 px-5 text-sm font-semibold text-white transition-colors hover:bg-zinc-800 dark:bg-white dark:text-zinc-950 dark:hover:bg-zinc-200"
      >
        <svg viewBox="0 0 48 48" className="h-4 w-4 shrink-0" aria-hidden="true">
          <path
            fill="#EA4335"
            d="M24 9.5c3.54 0 6.71 1.22 9.21 3.6l6.85-6.85C35.9 2.38 30.47 0 24 0 14.62 0 6.51 5.38 2.56 13.22l7.98 6.19C12.43 13.72 17.74 9.5 24 9.5Z"
          />
          <path
            fill="#4285F4"
            d="M46.98 24.55c0-1.57-.15-3.09-.38-4.55H24v9.02h12.94c-.58 2.96-2.26 5.48-4.76 7.18l7.73 6C44.42 37.92 46.98 31.73 46.98 24.55Z"
          />
          <path
            fill="#FBBC05"
            d="M10.53 28.59A14.4 14.4 0 0 1 9.75 24c0-1.59.27-3.13.75-4.59l-7.98-6.19A23.9 23.9 0 0 0 0 24c0 3.87.93 7.53 2.56 10.78l7.97-6.19Z"
          />
          <path
            fill="#34A853"
            d="M24 48c6.48 0 11.93-2.13 15.91-5.8l-7.73-6c-2.14 1.45-4.88 2.3-8.18 2.3-6.26 0-11.57-4.22-13.47-9.91l-7.98 6.19C6.51 43.62 14.62 48 24 48Z"
          />
        </svg>
        Continue with Google
      </a>

      <div className="mt-6 border-t border-zinc-100 pt-5 dark:border-zinc-800/80">
        <p className="text-center text-xs text-zinc-500 dark:text-zinc-400">
          {isSignup ? "Already have an account?" : "New to CommentFlow?"}{" "}
          <Link
            href={isSignup ? "/login" : "/signup"}
            className="font-medium text-zinc-950 underline underline-offset-4 transition-colors hover:text-zinc-700 dark:text-white dark:hover:text-zinc-300"
          >
            {isSignup ? "Sign in" : "Create an account"}
          </Link>
        </p>
      </div>

      <p className="mt-5 text-center text-[11px] text-zinc-400 dark:text-zinc-500">
        Secured with Google OAuth 2.0
      </p>
    </section>
  );
}
