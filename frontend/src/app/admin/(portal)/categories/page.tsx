import type { Metadata } from "next";
import { Suspense } from "react";
import { CategoryManagement } from "@/components/admin/products";

export const metadata: Metadata = { title: "Categories" };
export default function Page() {
  return <Suspense><CategoryManagement /></Suspense>;
}
