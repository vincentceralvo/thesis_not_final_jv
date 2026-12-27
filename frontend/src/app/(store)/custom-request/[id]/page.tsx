import type { Metadata } from "next";
import { Suspense } from "react";
import { CustomRequestPage } from "@/components/orders/custom";

export const metadata: Metadata = { title: "Custom request" };
export default function Page() {
  return <Suspense><CustomRequestPage /></Suspense>;
}
