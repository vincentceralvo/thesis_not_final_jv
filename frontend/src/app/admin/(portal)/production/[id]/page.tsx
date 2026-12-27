import type { Metadata } from "next";
import { Suspense } from "react";
import { ProductionJob } from "@/components/admin/production";

export const metadata: Metadata = { title: "Production job" };
export default function Page() {
  return <Suspense><ProductionJob /></Suspense>;
}
