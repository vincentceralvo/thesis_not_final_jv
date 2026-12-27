import type { Metadata } from "next";
import { Suspense } from "react";
import { SystemSettings } from "@/components/admin/system";

export const metadata: Metadata = { title: "System settings" };
export default function Page() {
  return <Suspense><SystemSettings /></Suspense>;
}
