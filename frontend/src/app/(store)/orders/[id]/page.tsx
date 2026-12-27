import type { Metadata } from "next";
import { Suspense } from "react";
import { OrderTracking } from "@/components/orders/orders";

export const metadata: Metadata = { title: "Order tracking" };
export default function Page() {
  return <Suspense><OrderTracking /></Suspense>;
}
