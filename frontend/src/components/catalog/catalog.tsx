"use client";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { SlidersHorizontal } from "lucide-react";
import { useSearchParams } from "next/navigation";
import { useState, type FormEvent } from "react";
import { api, apiPage } from "@/lib/api";
import type { CatalogFilters, CatalogProduct } from "@/lib/types";
import { SearchBox, Swatch } from "../shared";
import { Button, cx, Empty, inputClass, Load, PageHeader, Pager, TextField } from "../ui";
import { GridSkeleton, ProductGrid } from "./card";

const KEYS = ["search", "category", "type", "colors", "sizes", "min_price", "max_price", "sort", "page"] as const;

export function Catalog() {
  const params = useSearchParams();
  const [open, setOpen] = useState(false);
  const f = Object.fromEntries(KEYS.map((k) => [k, params.get(k) ?? ""])) as Record<(typeof KEYS)[number], string>;
  // Read the address at click time and change it at once, so quick clicks in a row all count.
  const current = () => new URLSearchParams(window.location.search);
  const go = (next: URLSearchParams) => window.history.replaceState(null, "", `/catalog${next.size ? `?${next}` : ""}`);
  const set = (change: Partial<typeof f>) => {
    const next = current();
    next.delete("page");
    Object.entries(change).forEach(([k, v]) => (v ? next.set(k, v) : next.delete(k)));
    go(next);
    if (change.page) window.scrollTo({ top: 0 });
  };
  const toggle = (key: "colors" | "sizes", id: string) => {
    const ids = (current().get(key) ?? "").split(",").filter(Boolean);
    set({ [key]: (ids.includes(id) ? ids.filter((i) => i !== id) : [...ids, id]).join(",") });
  };
  const clear = () => go(new URLSearchParams());
  const filters = useQuery({ queryKey: ["catalog-filters"], queryFn: () => api<CatalogFilters>("catalog/filters") });
  const products = useQuery({ queryKey: ["catalog", f], queryFn: () => apiPage<CatalogProduct>("catalog/products", { params: f }), placeholderData: keepPreviousData });
  const active = KEYS.some((k) => k !== "sort" && k !== "page" && f[k]);
  const price = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const v = Object.fromEntries(new FormData(event.currentTarget)) as Record<string, string>;
    set({ min_price: v.min_price, max_price: v.max_price });
  };
  const chip = (on: boolean) => cx("flex min-h-9 items-center gap-2 rounded-full border px-3 text-sm transition-colors", on ? "border-mocha bg-mocha text-white" : "border-taupe hover:bg-beige");
  return (
    <>
      <PageHeader title="Shop the collection" />
      <div className="mb-8 flex flex-wrap gap-3">
        <SearchBox key={active ? "s" : "clear"} label="Search clothing" value={f.search} onChange={(search) => set({ search })} className="min-w-52 flex-1" />
        <select aria-label="Sort by" className={cx(inputClass, "w-auto!")} value={f.sort || "newest"} onChange={(e) => set({ sort: e.target.value })}>
          <option value="newest">Newest</option><option value="price_low">Price, low to high</option><option value="price_high">Price, high to low</option><option value="name">Name</option>
        </select>
        <Button variant="secondary" className="lg:hidden" aria-expanded={open} aria-controls="filters" onClick={() => setOpen(!open)}><SlidersHorizontal className="size-4" aria-hidden />Filters</Button>
      </div>
      <div className="items-start gap-10 lg:grid lg:grid-cols-[15rem_1fr]">
        <aside id="filters" aria-label="Filters" className={cx("mb-10 space-y-7 lg:block", !open && "hidden")}>
          {filters.data && (
            <>
              <fieldset><legend className="mb-3 font-semibold">Category</legend>
                <div className="flex flex-wrap gap-2 lg:flex-col lg:items-start">
                  <button type="button" aria-pressed={!f.category} className={chip(!f.category)} onClick={() => set({ category: "" })}>All</button>
                  {filters.data.categories.map((c) => <button key={c.id} type="button" aria-pressed={f.category === c.slug} className={chip(f.category === c.slug)} onClick={() => set({ category: c.slug })}>{c.name}</button>)}
                </div>
              </fieldset>
              <fieldset><legend className="mb-3 font-semibold">Type</legend>
                <div className="flex flex-wrap gap-2">
                  {[["", "All"], ["ready_made", "Ready-made"], ["made_to_order", "Made to order"]].map(([v, t]) => <button key={v} type="button" aria-pressed={f.type === v} className={chip(f.type === v)} onClick={() => set({ type: v })}>{t}</button>)}
                </div>
              </fieldset>
              <fieldset><legend className="mb-3 font-semibold">Color</legend>
                <div className="flex flex-wrap gap-2">{filters.data.colors.map((c) => { const on = f.colors.includes(c.id); return <button key={c.id} type="button" aria-pressed={on} className={chip(on)} onClick={() => toggle("colors", c.id)}><Swatch color={c} size="size-4" decorative />{c.name}</button>; })}</div>
              </fieldset>
              <fieldset><legend className="mb-3 font-semibold">Size</legend>
                <div className="flex flex-wrap gap-2">{filters.data.sizes.map((s) => { const on = f.sizes.includes(s.id); return <button key={s.id} type="button" aria-pressed={on} className={chip(on)} onClick={() => toggle("sizes", s.id)}>{s.name}</button>; })}</div>
              </fieldset>
              <form onSubmit={price} key={`${f.min_price}-${f.max_price}`}>
                <div className="grid grid-cols-2 gap-3">
                  <TextField label="Min price" name="min_price" type="number" min={0} defaultValue={f.min_price} placeholder={filters.data.price.min ?? ""} />
                  <TextField label="Max price" name="max_price" type="number" min={0} defaultValue={f.max_price} placeholder={filters.data.price.max ?? ""} />
                </div>
                <Button type="submit" size="sm" variant="secondary" className="mt-3">Apply price</Button>
              </form>
            </>
          )}
          {active && <Button variant="quiet" size="sm" onClick={clear}>Clear all filters</Button>}
        </aside>
        <div aria-busy={products.isFetching}>
          <Load query={products} skeleton={<GridSkeleton count={8} />}>{({ data, meta }) => data.length === 0 ? (
            <Empty title="Nothing matches yet" action={active && <Button variant="secondary" onClick={clear}>Clear all filters</Button>}>{active ? "Try fewer filters or a different search." : "New pieces will appear here once they are published."}</Empty>
          ) : (
            <>
              <p role="status" className="mb-5 text-sm text-ink-soft">{meta.total} {meta.total === 1 ? "piece" : "pieces"}</p>
              <ProductGrid products={data} />
              <Pager meta={meta} onPage={(page) => set({ page: String(page) })} />
            </>
          )}</Load>
        </div>
      </div>
    </>
  );
}
