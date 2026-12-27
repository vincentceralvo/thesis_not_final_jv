import type { Metadata } from "next";
import { Suspense } from "react";
import { TryOnResult } from "@/components/ai/tryon";

export const metadata: Metadata = { title: "Try-on" };
export default function Page() {
  return <Suspense><TryOnResult /></Suspense>;
}
