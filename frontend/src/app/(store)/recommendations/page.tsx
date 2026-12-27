import type { Metadata } from "next";
import { Suspense } from "react";
import { Recommendations } from "@/components/ai/colors";

export const metadata: Metadata = { title: "Color recommendations" };
export default function Page() {
  return <Suspense><Recommendations /></Suspense>;
}
