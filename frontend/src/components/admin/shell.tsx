"use client";
import { LogOut, Menu, Store, X } from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useState, type ReactNode } from "react";
import { signOut, useMe, useStore } from "@/lib/hooks";
import { ButtonLink, cx, Load, Notice } from "../ui";
import { ADMIN_LINKS } from "./links";

export function AdminShell({ children }: { children: ReactNode }) {
  const query = useMe();
  const store = useStore();
  const path = usePathname();
  const [open, setOpen] = useState(false);
  const current = ADMIN_LINKS.filter((l) => path === l.href || (l.href !== "/admin" && path.startsWith(`${l.href}/`))).at(-1);
  return (
    <div className="min-h-dvh lg:grid lg:grid-cols-[16.5rem_1fr]">
      <a href="#main" className="sr-only focus:not-sr-only focus:p-3">Skip to content</a>
      <header className="sticky top-0 z-40 flex h-16 items-center justify-between border-b border-line bg-ivory px-4 lg:hidden">
        <span className="font-serif text-xl font-semibold">{store.store_name}</span>
        <button type="button" aria-label={open ? "Close menu" : "Open menu"} aria-expanded={open} aria-controls="admin-menu" onClick={() => setOpen(!open)} className="rounded-full p-2.5 hover:bg-beige">
          {open ? <X className="size-5" aria-hidden /> : <Menu className="size-5" aria-hidden />}
        </button>
      </header>
      <aside id="admin-menu" className={cx("border-r border-line bg-beige lg:sticky lg:top-0 lg:flex lg:h-dvh lg:flex-col", open ? "fixed inset-x-0 bottom-0 top-16 z-30 flex flex-col overflow-y-auto" : "hidden")}>
        <div className="hidden px-6 pb-4 pt-7 lg:block">
          <p className="font-serif text-2xl font-semibold leading-tight">{store.store_name}</p>
          <p className="text-sm text-ink-soft">Admin portal</p>
        </div>
        <nav aria-label="Admin" className="flex-1 space-y-0.5 overflow-y-auto p-3">
          {query.data && ADMIN_LINKS.filter((l) => query.data!.permissions.includes(l.perm)).map(({ href, label, icon: Icon }) => (
            <Link key={href} href={href} onClick={() => setOpen(false)} aria-current={current?.href === href ? "page" : undefined}
              className={cx("flex items-center gap-3 rounded-xl px-3.5 py-2.5 text-[0.95rem] transition-colors", current?.href === href ? "bg-mocha font-semibold text-white" : "hover:bg-taupe/50")}>
              <Icon className="size-[1.1rem] shrink-0" aria-hidden />{label}
            </Link>
          ))}
        </nav>
        <div className="border-t border-line p-3 text-sm">
          {query.data && <p className="px-3.5 py-2"><span className="block truncate font-semibold">{query.data.full_name || query.data.email}</span><span className="text-ink-soft">{query.data.role.name}</span></p>}
          <Link href="/catalog" className="flex items-center gap-3 rounded-xl px-3.5 py-2 hover:bg-taupe/50"><Store className="size-4" aria-hidden />View the store</Link>
          <button type="button" onClick={() => signOut("/admin/login")} className="flex w-full items-center gap-3 rounded-xl px-3.5 py-2 hover:bg-taupe/50"><LogOut className="size-4" aria-hidden />Sign out</button>
        </div>
      </aside>
      <main id="main" className="min-w-0 px-4 py-8 sm:px-8 lg:px-10 lg:py-10">
        <Load query={query}>{(me) => {
          if (!me) return <Notice>Your session has ended. <Link className="font-semibold underline" href="/admin/login">Sign in again</Link></Notice>;
          if (!me.role.is_staff || (current && !me.permissions.includes(current.perm)))
            return (
              <div className="py-16 text-center">
                <h1 className="text-4xl">You don&apos;t have access to this page</h1>
                <p className="mt-2 text-ink-soft">{me.role.is_staff ? "Ask an administrator if your role should include it." : "This area is for staff."}</p>
                <ButtonLink className="mt-6" href={me.role.is_staff ? "/admin" : "/dashboard"}>{me.role.is_staff ? "Go to the admin home" : "Go to your dashboard"}</ButtonLink>
              </div>
            );
          return children;
        }}</Load>
      </main>
    </div>
  );
}
