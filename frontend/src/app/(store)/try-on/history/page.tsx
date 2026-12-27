import type { Metadata } from "next";
import { Suspense } from "react";
import { TryOnHistory } from "@/components/ai/tryon";

export const metadata: Metadata = { title: "My try-ons" };
export default function Page() {
  return <Suspense><TryOnHistory /></Suspense>;
}
