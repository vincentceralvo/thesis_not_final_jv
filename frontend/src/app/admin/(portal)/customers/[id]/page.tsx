import type { Metadata } from "next";
import { Suspense } from "react";
import { CustomerPage } from "@/components/admin/transactions";

export const metadata: Metadata = { title: "Customer" };
export default function Page() {
  return <Suspense><CustomerPage /></Suspense>;
}
