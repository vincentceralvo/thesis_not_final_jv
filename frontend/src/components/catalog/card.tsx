"use client";
import Link from "next/link";
import { money } from "@/lib/format";
import { useStore } from "@/lib/hooks";
import type { CatalogProduct } from "@/lib/types";
import type { ReactNode } from "react";
import { Photo, Swatch } from "../shared";
import { Skeleton } from "../ui";

export function ProductCard({ product: p, note }: { product: CatalogProduct; note?: ReactNode }) {
  const { currency } = useStore();
  return (
    <Link href={`/catalog/${p.slug}`} className="group block">
      <Photo image={p.image} alt={p.name} className="aspect-[3/4] rounded-(--radius-card) [&_img]:transition-transform [&_img]:duration-500 group-hover:[&_img]:scale-[1.03]" />
      <div className="mt-3 flex items-start justify-between gap-3">
        <div className="min-w-0">
          <h3 className="font-semibold text-pretty group-hover:underline group-hover:underline-offset-4">{p.name}</h3>
          <p className="text-sm text-ink-soft">{p.product_type === "made_to_order" ? "Made to order" : p.category.name}</p>
        </div>
        <p className="whitespace-nowrap">{money(p.price, currency)}</p>
      </div>
      <div className="mt-2 flex gap-1.5">{p.colors.slice(0, 6).map((c) => <Swatch key={c.id} color={c} size="size-4" />)}{p.colors.length > 6 && <span className="text-xs text-ink-soft">+{p.colors.length - 6}</span>}</div>
      {note && <p className="mt-1.5 text-sm text-ink-soft">{note}</p>}
    </Link>
  );
}
export const ProductGrid = <P extends CatalogProduct>({ products, note }: { products: P[]; note?: (product: P) => ReactNode }) => (
  <ul className="grid grid-cols-2 gap-x-4 gap-y-10 sm:gap-x-6 md:grid-cols-3 xl:grid-cols-4">{products.map((p) => <li key={p.id}><ProductCard product={p} note={note?.(p)} /></li>)}</ul>
);
export const GridSkeleton = ({ count = 4 }: { count?: number }) => (
  <div className="grid grid-cols-2 gap-6 md:grid-cols-3 xl:grid-cols-4">{Array.from({ length: count }, (_, i) => <Skeleton key={i} className="aspect-[3/4]" />)}</div>
);
