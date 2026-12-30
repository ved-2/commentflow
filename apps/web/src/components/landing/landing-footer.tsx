import Link from "next/link";
import { Play } from "lucide-react";

export function LandingFooter() {
  return (
    <footer className="border-t border-zinc-200 bg-white transition-colors duration-150 dark:border-zinc-900 dark:bg-[#0c0c0e]">
      <div className="mx-auto flex max-w-7xl flex-col items-start justify-between gap-4 px-4 py-8 text-sm text-zinc-500 sm:flex-row sm:items-center sm:px-6 lg:px-8">
        <div className="flex flex-wrap items-center gap-6">
          <Link
            href="/"
            className="flex items-center gap-2 font-semibold text-zinc-950 dark:text-white"
          >
            <span className="flex h-5 w-7 items-center justify-center rounded bg-[#FF0033] text-white">
              <Play size={10} fill="currentColor" strokeWidth={0} />
            </span>
            CommentFlow
          </Link>
          <a
            href="#features"
            className="transition-colors hover:text-zinc-950 dark:hover:text-white"
          >
            Features
          </a>
          <a
            href="#how-it-works"
            className="transition-colors hover:text-zinc-950 dark:hover:text-white"
          >
            How it works
          </a>
          <a
            href="#examples"
            className="transition-colors hover:text-zinc-950 dark:hover:text-white"
          >
            Examples
          </a>
          <a
            href="#faq"
            className="transition-colors hover:text-zinc-950 dark:hover:text-white"
          >
            FAQ
          </a>
        </div>
        <p>© 2026 CommentFlow. All rights reserved.</p>
      </div>
    </footer>
  );
}
