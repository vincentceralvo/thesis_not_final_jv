import type { Metadata } from "next";
import { Suspense } from "react";
import { Movements } from "@/components/admin/inventory";

export const metadata: Metadata = { title: "Movement history" };
export default function Page() {
  return <Suspense><Movements /></Suspense>;
}
