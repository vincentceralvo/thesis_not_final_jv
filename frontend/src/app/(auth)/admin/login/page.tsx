import type { Metadata } from "next";
import { Suspense } from "react";
import { LoginForm } from "@/components/auth/forms";

export const metadata: Metadata = { title: "Staff sign-in" };
export default function Page() {
  return <Suspense><LoginForm portal="admin" /></Suspense>;
}
