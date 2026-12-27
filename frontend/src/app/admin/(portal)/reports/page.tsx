import type { Metadata } from "next";
import { Suspense } from "react";
import { Reports } from "@/components/admin/reports";

export const metadata: Metadata = { title: "Reports and analytics" };
export default function Page() {
  return <Suspense><Reports /></Suspense>;
}
