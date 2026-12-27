import type { Metadata } from "next";
import { Suspense } from "react";
import { AdminOrders } from "@/components/admin/orders";

export const metadata: Metadata = { title: "Orders" };
export default function Page() {
  return <Suspense><AdminOrders /></Suspense>;
}
