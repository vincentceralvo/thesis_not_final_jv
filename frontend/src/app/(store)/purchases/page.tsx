import type { Metadata } from "next";
import { Suspense } from "react";
import { Purchases } from "@/components/orders/orders";

export const metadata: Metadata = { title: "Purchase history" };
export default function Page() {
  return <Suspense><Purchases /></Suspense>;
}
