import { AutomationsPage } from "@/components/automations/automations-page";

// Protected behind client-side DashboardAuthGuard.
export const instant = false;

export default function AutomationsRoute() {
  return <AutomationsPage />;
}
