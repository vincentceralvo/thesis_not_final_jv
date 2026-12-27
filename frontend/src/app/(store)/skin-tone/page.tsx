import type { Metadata } from "next";
import { Suspense } from "react";
import { SkinTonePage } from "@/components/ai/colors";

export const metadata: Metadata = { title: "Skin-tone analysis" };
export default function Page() {
  return <Suspense><SkinTonePage /></Suspense>;
}
