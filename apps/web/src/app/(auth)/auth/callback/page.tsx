"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";

import { useAuth } from "@/components/auth/auth-provider";

type CallbackStatus = "loading" | "error";

export default function AuthCallbackPage() {
  const router = useRouter();
  const { restoreSession } = useAuth();
  const [status, setStatus] = useState<CallbackStatus>("loading");
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    let isMounted = true;

    void restoreSession(true).then((authenticated) => {
      if (!isMounted) {
        return;
      }

      if (authenticated) {
        router.replace("/dashboard");
      } else {
        setStatus("error");
      }
    });

    return () => {
      isMounted = false;
    };
  }, [attempt, restoreSession, router]);

  return (
    <section
      className="w-full max-w-md border-2 border-[#171717] bg-white p-7 text-center shadow-[7px_7px_0_#171717] sm:p-9"
      aria-live="polite"
      aria-busy={status === "loading"}
    >
      {status === "loading" ? (
        <>
          <div className="mx-auto h-8 w-8 animate-spin rounded-full border-4 border-[#E4E1D8] border-t-[#171717]" />
          <h1 className="mt-6 font-heading text-2xl font-bold">
            Completing secure sign-in
          </h1>
          <p className="mt-2 text-sm leading-6 text-[#66645D]">
            Restoring your CommentFlow session…
          </p>
        </>
      ) : (
        <>
          <h1 className="font-heading text-2xl font-bold">
            Sign-in couldn’t be completed
          </h1>
          <p className="mt-3 text-sm leading-6 text-[#66645D]">
            Your session could not be restored. Try again or return to sign in.
          </p>
          <div className="mt-7 flex flex-col gap-3">
            <button
              type="button"
              onClick={() => {
                setStatus("loading");
                setAttempt((currentAttempt) => currentAttempt + 1);
              }}
              className="border-2 border-[#171717] bg-[#FFD84D] px-5 py-3 text-sm font-bold shadow-[3px_3px_0_#171717]"
            >
              Try again
            </button>
            <Link
              href="/login"
              className="px-5 py-3 text-sm font-semibold underline underline-offset-4"
            >
              Return to sign in
            </Link>
          </div>
        </>
      )}
    </section>
  );
}
