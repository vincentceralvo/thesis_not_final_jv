import type { Metadata } from "next";
import { Suspense } from "react";
import { Profile } from "@/components/account/profile";

export const metadata: Metadata = { title: "Profile" };
export default function Page() {
  return <Suspense><Profile /></Suspense>;
}
