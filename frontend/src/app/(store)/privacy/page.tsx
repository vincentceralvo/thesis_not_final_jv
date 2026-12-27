import type { Metadata } from "next";
import { Privacy } from "@/components/site/privacy";

export const metadata: Metadata = { title: "Privacy" };
export default function Page() {
  return <Privacy />;
}
