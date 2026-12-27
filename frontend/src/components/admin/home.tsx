"use client";
import Link from "next/link";
import { useMe } from "@/lib/hooks";
import { PageHeader } from "../ui";
import { ADMIN_LINKS } from "./links";

export function AdminHome() {
  const { data: me } = useMe();
  return (
    <>
      <PageHeader title="Dashboard" />
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
        {ADMIN_LINKS.slice(1).filter((l) => me?.permissions.includes(l.perm)).map(({ href, label, icon: Icon }) => (
          <Link key={href} href={href} className="flex items-center gap-4 rounded-(--radius-card) border border-line bg-beige/60 p-6 hover:bg-beige"><Icon className="size-5" aria-hidden />{label}</Link>
        ))}
      </div>
    </>
  );
}
