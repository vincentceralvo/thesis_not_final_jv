import type { Metadata } from "next";
import { Suspense } from "react";
import { ProductEditor } from "@/components/admin/products";

export const metadata: Metadata = { title: "New product" };
export default function Page() {
  return <Suspense><ProductEditor /></Suspense>;
}
