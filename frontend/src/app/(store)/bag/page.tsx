import type { Metadata } from "next";
import { Suspense } from "react";
import { Bag } from "@/components/orders/bag";

export const metadata: Metadata = { title: "Review order" };
export default function Page() {
  return <Suspense><Bag /></Suspense>;
}
