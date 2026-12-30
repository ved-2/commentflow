import { Suspense } from "react";

import {
  CommentsPage,
  CommentsPageSkeleton,
} from "@/components/comments/comments-page";

// Protected behind client-side DashboardAuthGuard, which renders a session
// check placeholder before mounting child segments.
export const instant = false;

export default function CommentsRoute() {
  return (
    <Suspense fallback={<CommentsPageSkeleton />}>
      <CommentsPage />
    </Suspense>
  );
}
