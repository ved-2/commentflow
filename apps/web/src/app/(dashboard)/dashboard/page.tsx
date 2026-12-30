import { DashboardOverview } from "@/components/dashboard/dashboard-overview";

// Protected behind client-side DashboardAuthGuard.
export const instant = false;

export default function DashboardPage() {
  return <DashboardOverview />;
}
