import type { Metadata } from "next";
import { Suspense } from "react";
import { AdminOrder } from "@/components/admin/orders";

export const metadata: Metadata = { title: "Order" };
export default function Page() {
  return <Suspense><AdminOrder /></Suspense>;
}
