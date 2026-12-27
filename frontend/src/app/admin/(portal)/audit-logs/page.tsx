import type { Metadata } from "next";
import { Suspense } from "react";
import { AuditLogs } from "@/components/admin/system";

export const metadata: Metadata = { title: "Audit logs" };
export default function Page() {
  return <Suspense><AuditLogs /></Suspense>;
}
