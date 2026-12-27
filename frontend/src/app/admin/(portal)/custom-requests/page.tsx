import type { Metadata } from "next";
import { Suspense } from "react";
import { AdminRequests } from "@/components/admin/orders";

export const metadata: Metadata = { title: "Custom requests" };
export default function Page() {
  return <Suspense><AdminRequests /></Suspense>;
}
