import type { Metadata } from "next";
import { Suspense } from "react";
import { Settings } from "@/components/account/profile";

export const metadata: Metadata = { title: "Account settings" };
export default function Page() {
  return <Suspense><Settings /></Suspense>;
}
