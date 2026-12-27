import type { Metadata } from "next";
import { Suspense } from "react";
import { TryOnPage } from "@/components/ai/tryon";

export const metadata: Metadata = { title: "Virtual try-on" };
export default function Page() {
  return <Suspense><TryOnPage /></Suspense>;
}
