"use client";
import { useQuery } from "@tanstack/react-query";
import { useParams } from "next/navigation";
import { useState } from "react";
import { api } from "@/lib/api";
import { bag } from "@/lib/bag";
import { money } from "@/lib/format";
import { useStore } from "@/lib/hooks";
import type { CatalogDetail } from "@/lib/types";
import { useToast } from "../providers";
import { Photo, Swatch } from "../shared";
import { Badge, Button, ButtonLink, cx, Load, PageHeader } from "../ui";

export function ProductPage() {
  const { slug } = useParams<{ slug: string }>();
  const query = useQuery({ queryKey: ["product", slug], queryFn: () => api<CatalogDetail>(`catalog/products/${slug}`) });
  return <Load query={query}>{(p) => <Details key={p.id} product={p} />}</Load>;
}

function Details({ product: p }: { product: CatalogDetail }) {
  const { currency } = useStore();
  const toast = useToast();
  const [colorId, setColor] = useState(p.variants.find((v) => v.in_stock)?.color.id ?? p.colors[0]?.id ?? "");
  const [sizeId, setSize] = useState("");
  const [quantity, setQuantity] = useState(1);
  const [missing, setMissing] = useState(false);
  const color = p.colors.find((c) => c.id === colorId);
  const images = [...p.images].sort((a, b) => Number(b.color_id === colorId) - Number(a.color_id === colorId));
  const [shown, setShown] = useState<string | null>(null);
  const main = images.find((i) => i.id === shown) ?? images[0];
  const sizes = p.variants.filter((v) => v.color.id === colorId);
  const variant = sizes.find((v) => v.size.id === sizeId);
  const made = p.product_type === "made_to_order";
  const add = () => {
    if (!variant) return setMissing(true);
    bag.add({ variant_id: variant.id, slug: p.slug, name: p.name, color: variant.color.name, hex: variant.color.hex, size: variant.size.name, price: p.price, image: main?.url ?? null, quantity: Math.min(quantity, variant.max_quantity), max: variant.max_quantity, made });
    toast(`${p.name} added to your bag`);
  };
  return (
    <div className="grid gap-10 lg:grid-cols-2 lg:gap-16">
      <div>
        <Photo image={main} alt={main?.alt_text || p.name} className="aspect-[3/4] rounded-(--radius-card)" />
        {images.length > 1 && (
          <div className="mt-3 flex gap-3 overflow-x-auto p-1">
            {images.map((i, n) => <button key={i.id} type="button" aria-label={`Show photo ${n + 1}`} aria-pressed={i.id === main?.id} onClick={() => setShown(i.id)} className={cx("shrink-0 rounded-lg", i.id === main?.id && "ring-2 ring-mocha ring-offset-2 ring-offset-ivory")}><Photo image={i} alt="" className="h-24 w-18 rounded-lg" /></button>)}
          </div>
        )}
      </div>
      <div className="lg:py-4">
        <PageHeader title={p.name} crumbs={[{ label: "Shop", href: "/catalog" }, { label: p.category.name, href: `/catalog?category=${p.category.slug}` }]} />
        <div className="-mt-4 flex flex-wrap items-center gap-3"><p className="text-2xl">{money(p.price, currency)}</p><Badge>{made ? "Made to order" : "Ready-made"}</Badge>{!p.in_stock && <Badge tone="bad">Out of stock</Badge>}</div>
        {made && p.production_days && <p className="mt-2 text-sm text-ink-soft">Usually ready about {p.production_days} days after we confirm your order.</p>}
        {p.description && <p className="mt-6 max-w-prose whitespace-pre-line leading-relaxed">{p.description}</p>}
        <fieldset className="mt-8">
          <legend className="mb-3 font-semibold">Color: <span className="font-normal">{color?.name}</span></legend>
          <div className="flex flex-wrap gap-3">{p.colors.map((c) => (
            <button key={c.id} type="button" aria-label={c.name} aria-pressed={c.id === colorId} onClick={() => { setColor(c.id); setSize(""); setShown(null); }} className={cx("rounded-full p-1", c.id === colorId && "ring-2 ring-mocha")}><Swatch color={c} size="size-9" /></button>
          ))}</div>
        </fieldset>
        <fieldset className="mt-6">
          <legend className="mb-3 font-semibold">Size</legend>
          <div className="flex flex-wrap gap-2">{sizes.map((v) => (
            <button key={v.id} type="button" disabled={!v.in_stock} aria-pressed={v.size.id === sizeId} aria-label={v.in_stock ? v.size.name : `${v.size.name}, out of stock`} onClick={() => { setSize(v.size.id); setMissing(false); setQuantity(1); }}
              className={cx("min-h-11 min-w-13 rounded-xl border px-4 disabled:cursor-not-allowed disabled:text-ink-soft/60 disabled:line-through", v.size.id === sizeId ? "border-mocha bg-mocha text-white" : "border-taupe hover:bg-beige")}>{v.size.name}</button>
          ))}</div>
          {missing && <p role="alert" className="mt-2 text-sm text-bad">Choose a size first.</p>}
          {variant && !made && variant.max_quantity <= 5 && <p className="mt-2 text-sm text-warn">Only {variant.max_quantity} left in this size.</p>}
        </fieldset>
        <div className="mt-8 flex flex-wrap items-center gap-4">
          <Quantity value={quantity} max={variant?.max_quantity ?? 1} onChange={setQuantity} name={p.name} />
          <Button size="lg" disabled={!p.in_stock} onClick={add}>Add to bag</Button>
          {p.tryon_type && p.images.some((i) => i.is_garment) && <ButtonLink size="lg" variant="secondary" href={`/try-on?product=${p.slug}&color=${colorId}`}>Try it on</ButtonLink>}
        </div>
        <div className="mt-10 border-t border-line pt-6 text-sm">
          <p className="text-ink-soft">Need a different cut, fabric or size?</p>
          <ButtonLink href={`/custom-request?product=${p.id}&name=${encodeURIComponent(p.name)}`} variant="quiet" size="sm" className="-ml-4 mt-1 underline underline-offset-4">Ask for a custom version</ButtonLink>
        </div>
      </div>
    </div>
  );
}

export function Quantity({ value, max, onChange, name }: { value: number; max: number; onChange: (n: number) => void; name: string }) {
  const button = "grid size-11 place-items-center rounded-full text-lg hover:bg-beige disabled:opacity-40";
  return (
    <div role="group" aria-label={`Quantity of ${name}`} className="flex items-center rounded-full border border-taupe">
      <button type="button" className={button} aria-label="One less" disabled={value <= 1} onClick={() => onChange(value - 1)}>−</button>
      <output className="w-8 text-center tabular-nums">{value}</output>
      <button type="button" className={button} aria-label="One more" disabled={value >= max} onClick={() => onChange(value + 1)}>+</button>
    </div>
  );
}
