import type { Metadata } from "next";
import { Suspense } from "react";
import { Staff } from "@/components/admin/system";

export const metadata: Metadata = { title: "Staff and roles" };
export default function Page() {
  return <Suspense><Staff /></Suspense>;
}
