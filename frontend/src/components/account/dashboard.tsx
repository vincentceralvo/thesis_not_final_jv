"use client";
import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect } from "react";
import { apiPage } from "@/lib/api";
import { useMe } from "@/lib/hooks";
import type { CatalogProduct, Order } from "@/lib/types";
import { GridSkeleton, ProductGrid } from "../catalog/card";
import { OrderRow } from "../orders/orders";
import { ButtonLink, Empty, Load, PageHeader } from "../ui";

export function ProductRow({ title, params, more }: { title: string; params: Record<string, string | number>; more?: string }) {
  const query = useQuery({ queryKey: ["catalog", params], queryFn: () => apiPage<CatalogProduct>("catalog/products", { params: { page_size: 4, ...params } }) });
  if (query.data?.data.length === 0) return null;
  return (
    <section className="mt-16">
      <div className="mb-6 flex items-end justify-between gap-4"><h2 className="text-3xl">{title}</h2>{more && <Link href={more} className="text-sm font-semibold underline underline-offset-4">See all</Link>}</div>
      <Load query={query} skeleton={<GridSkeleton />}>{({ data }) => <ProductGrid products={data} />}</Load>
    </section>
  );
}

export function Dashboard() {
  const query = useMe();
  const router = useRouter();
  const customer = query.data?.role.is_staff === false;
  const orders = useQuery({ queryKey: ["orders", "recent"], queryFn: () => apiPage<Order>("orders", { params: { page_size: 3 } }), enabled: customer });
  useEffect(() => { if (query.data?.role.is_staff) router.replace("/admin"); }, [query.data, router]);
  return (
    <Load query={query}>{(me) => me && customer && (
      <>
        <PageHeader title={me.full_name ? `Welcome, ${me.full_name.split(" ")[0]}` : "Welcome"} actions={<ButtonLink href="/catalog">Browse clothing</ButtonLink>} />
        <section>
          <div className="mb-5 flex items-end justify-between"><h2 className="text-3xl">Recent orders</h2><Link href="/orders" className="text-sm font-semibold underline underline-offset-4">All orders</Link></div>
          <Load query={orders}>{({ data }) => data.length === 0 ? <Empty title="No orders yet">Your orders and their progress will show here.</Empty> : <ul className="space-y-3">{data.map((o) => <li key={o.id}><OrderRow order={o} /></li>)}</ul>}</Load>
        </section>
        <ProductRow title="Featured" params={{ featured: "true" }} />
        <ProductRow title="Just added" params={{ sort: "newest" }} more="/catalog" />
      </>
    )}</Load>
  );
}
