"use client";

import { useEffect, useState, type ReactNode } from "react";
import { useRouter } from "next/navigation";

import { useAuth } from "@/components/auth/auth-provider";

type GuardStatus = "checking" | "authorized" | "redirecting";

export function DashboardAuthGuard({
  children,
}: {
  children: ReactNode;
}) {
  const router = useRouter();
  const { isAuthenticated, restoreSession } = useAuth();
  const [status, setStatus] = useState<GuardStatus>("checking");

  useEffect(() => {
    let isMounted = true;

    void restoreSession().then((authenticated) => {
      if (!isMounted) {
        return;
      }

      if (authenticated) {
        setStatus("authorized");
      } else {
        setStatus("redirecting");
        router.replace("/login");
      }
    });

    return () => {
      isMounted = false;
    };
  }, [restoreSession, router]);

  useEffect(() => {
    if (status === "authorized" && !isAuthenticated) {
      router.replace("/login");
    }
  }, [isAuthenticated, router, status]);

  if (status !== "authorized" || !isAuthenticated) {
    return (
      <main
        className="flex min-h-screen items-center justify-center bg-[#FFFDF5] px-5"
        role="status"
      >
        <p className="font-mono text-xs font-semibold uppercase tracking-wider text-[#77736A]">
          Checking your session…
        </p>
      </main>
    );
  }

  return children;
}
