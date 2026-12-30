import { Suspense } from "react";

import {
  ChannelsPage,
  ChannelsPageSkeleton,
} from "@/components/channels/channels-page";

// Protected behind client-side DashboardAuthGuard.
export const instant = false;

export default function ChannelsRoute() {
  return (
    <Suspense fallback={<ChannelsPageSkeleton />}>
      <ChannelsPage />
    </Suspense>
  );
}
