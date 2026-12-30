import { ApprovalsPage } from "@/components/approvals/approvals-page";

// Protected behind client-side DashboardAuthGuard.
export const instant = false;

export default function ApprovalsRoute() {
  return <ApprovalsPage />;
}
