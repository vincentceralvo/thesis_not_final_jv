import type { Metadata } from "next";
import { Suspense } from "react";
import { Production } from "@/components/admin/production";

export const metadata: Metadata = { title: "Production" };
export default function Page() {
  return <Suspense><Production /></Suspense>;
}
