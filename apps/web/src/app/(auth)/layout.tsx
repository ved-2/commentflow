import type { ReactNode } from "react";

import { ThemeToggle } from "@/components/theme/theme-provider";

export default function AuthLayout({ children }: { children: ReactNode }) {
  return (
    <main className="relative flex min-h-screen items-center justify-center bg-zinc-50 px-5 py-12 text-zinc-950 transition-colors duration-150 dark:bg-[#0c0c0e] dark:text-white">
      <div className="absolute right-5 top-5">
        <ThemeToggle />
      </div>
      {children}
    </main>
  );
}
