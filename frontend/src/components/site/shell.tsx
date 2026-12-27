"use client";
import { Menu, ShoppingBag, UserRound, X } from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useState, type ReactNode } from "react";
import { useBag } from "@/lib/bag";
import { signOut, useMe, useStore } from "@/lib/hooks";
import { ButtonLink, cx } from "../ui";
import { ACCOUNT_LINKS, MAIN_LINKS } from "./links";

function NavLink({ href, children, onClick, className }: { href: string; children: ReactNode; onClick?: () => void; className?: string }) {
  const path = usePathname();
  const active = path === href || path.startsWith(`${href}/`);
  return (
    <Link href={href} onClick={onClick} aria-current={active ? "page" : undefined}
      className={cx("rounded-full px-3.5 py-2 text-[0.95rem] transition-colors", active ? "bg-mocha text-white" : "text-ink hover:bg-beige", className)}>
      {children}
    </Link>
  );
}

export function SiteHeader() {
  const { data: me } = useMe();
  const store = useStore();
  const [open, setOpen] = useState(false);
  const count = useBag().reduce((sum, i) => sum + i.quantity, 0);
  const close = () => setOpen(false);
  return (
    <header className="sticky top-0 z-40 border-b border-line bg-ivory/95 backdrop-blur">
      <div className="mx-auto flex h-18 max-w-7xl items-center justify-between gap-4 px-4 sm:px-6">
        <Link href="/" className="font-serif text-2xl font-semibold tracking-tight">{store.store_name}</Link>
        <nav aria-label="Main" className="hidden items-center gap-1 lg:flex">
          {MAIN_LINKS.map((l) => <NavLink key={l.href} href={l.href}>{l.label}</NavLink>)}
        </nav>
        <div className="flex items-center gap-2">
          {me === null && (
            <div className="hidden items-center gap-2 sm:flex">
              <ButtonLink href="/login" variant="quiet" size="sm">Sign in</ButtonLink>
              <ButtonLink href="/register" size="sm">Create account</ButtonLink>
            </div>
          )}
          {me && (
            <Link href={me.role.is_staff ? "/admin" : "/dashboard"} className="hidden items-center gap-2 rounded-full border border-taupe px-3 py-1.5 text-sm hover:bg-beige sm:flex">
              <UserRound className="size-4" aria-hidden />
              <span className="max-w-32 truncate">{me.role.is_staff ? "Admin portal" : me.full_name.split(" ")[0] || "My account"}</span>
            </Link>
          )}
          {!me?.role.is_staff && (
            <Link href="/bag" aria-label={`Bag, ${count} ${count === 1 ? "item" : "items"}`} className="relative rounded-full p-2.5 hover:bg-beige">
              <ShoppingBag className="size-5" aria-hidden />
              {count > 0 && <span aria-hidden className="absolute right-0 top-0 grid h-5 min-w-5 place-items-center rounded-full bg-mocha px-1 text-xs font-semibold text-white">{count}</span>}
            </Link>
          )}
          <button type="button" aria-label={open ? "Close menu" : "Open menu"} aria-expanded={open} aria-controls="site-menu"
            className={cx("rounded-full p-2.5 hover:bg-beige", me ? "" : "lg:hidden")} onClick={() => setOpen(!open)}>
            {open ? <X className="size-5" aria-hidden /> : <Menu className="size-5" aria-hidden />}
          </button>
        </div>
      </div>
      {open && (
        <nav id="site-menu" aria-label="Menu" className="absolute inset-x-0 border-b border-line bg-ivory shadow-soft">
          <div className="mx-auto grid max-w-7xl gap-1 px-4 py-4 sm:grid-cols-2 sm:px-6 lg:grid-cols-4">
            {MAIN_LINKS.map((l) => <NavLink key={l.href} href={l.href} onClick={close} className="lg:hidden">{l.label}</NavLink>)}
            {me && !me.role.is_staff && ACCOUNT_LINKS.map((l) => <NavLink key={l.href} href={l.href} onClick={close}>{l.label}</NavLink>)}
            {me?.role.is_staff && <NavLink href="/admin" onClick={close}>Admin portal</NavLink>}
            {me ? <button type="button" onClick={() => signOut()} className="rounded-full px-3.5 py-2 text-left hover:bg-beige">Sign out</button>
              : <><NavLink href="/login" onClick={close}>Sign in</NavLink><NavLink href="/register" onClick={close}>Create account</NavLink></>}
          </div>
        </nav>
      )}
    </header>
  );
}

export function SiteFooter() {
  const store = useStore();
  return (
    <footer className="mt-20 border-t border-line bg-beige/60">
      <div className="mx-auto flex max-w-7xl flex-col gap-4 px-4 py-10 text-sm text-ink-soft sm:flex-row sm:items-end sm:justify-between sm:px-6">
        <div>
          <p className="font-serif text-xl text-ink">{store.store_name}</p>
          {store.contact_email && <a className="mt-1 inline-block underline underline-offset-4" href={`mailto:${store.contact_email}`}>{store.contact_email}</a>}
        </div>
        <Link href="/privacy" className="underline underline-offset-4">How we use your photos and data</Link>
      </div>
    </footer>
  );
}
