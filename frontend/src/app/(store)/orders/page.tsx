import type { Metadata } from "next";
import { Suspense } from "react";
import { Orders } from "@/components/orders/orders";

export const metadata: Metadata = { title: "My orders" };
export default function Page() {
  return <Suspense><Orders /></Suspense>;
}
