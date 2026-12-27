import type { Metadata } from "next";
import { Suspense } from "react";
import { AdminRequest } from "@/components/admin/orders";

export const metadata: Metadata = { title: "Custom request" };
export default function Page() {
  return <Suspense><AdminRequest /></Suspense>;
}
