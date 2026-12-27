import type { Metadata } from "next";
import { Suspense } from "react";
import { Inventory } from "@/components/admin/inventory";

export const metadata: Metadata = { title: "Inventory" };
export default function Page() {
  return <Suspense><Inventory /></Suspense>;
}
