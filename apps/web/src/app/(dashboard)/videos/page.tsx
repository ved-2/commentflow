import { VideosPage } from "@/components/videos/videos-page";

// Protected behind client-side DashboardAuthGuard.
export const instant = false;

export default function VideosRoute() {
  return <VideosPage />;
}
