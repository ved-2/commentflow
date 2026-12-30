import { SettingsPage } from "@/components/settings/settings-page";

// Protected behind client-side DashboardAuthGuard.
export const instant = false;

export default function SettingsRoute() {
  return <SettingsPage />;
}
