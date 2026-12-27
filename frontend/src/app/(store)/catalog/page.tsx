import type { Metadata } from "next";
import { Suspense } from "react";
import { Catalog } from "@/components/catalog/catalog";

export const metadata: Metadata = { title: "Shop" };
export default function Page() {
  return <Suspense><Catalog /></Suspense>;
}
