import type { Metadata } from "next";
import { Suspense } from "react";
import { ProductPage } from "@/components/catalog/product";

export const metadata: Metadata = { title: "Product" };
export default function Page() {
  return <Suspense><ProductPage /></Suspense>;
}
