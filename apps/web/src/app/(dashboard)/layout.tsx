import type { ReactNode } from "react";
import { DashboardAuthGuard } from "@/components/auth/dashboard-auth-guard";
import { AppShell } from "@/components/layout/app-shell";

export default function DashboardLayout({
  children,
}: {
  children: ReactNode;
}) {
  return (
    <DashboardAuthGuard>
      <AppShell>{children}</AppShell>
    </DashboardAuthGuard>
  );
}
