"use client";
import { ImageOff, Search } from "lucide-react";
import { useEffect, useRef, useState, type ReactNode } from "react";
import { label } from "@/lib/format";
import { tone } from "@/lib/status";
import type { Color, OrderDetail, OrderItem, ProductImage } from "@/lib/types";
import { dateTime, money } from "@/lib/format";
import { useStore } from "@/lib/hooks";
import { Badge, cx, inputClass } from "./ui";

export const Status = ({ value }: { value: string }) => <Badge tone={tone(value)}>{label(value)}</Badge>;

/** Search box that waits for a pause in typing before it reports a value. */
export function SearchBox({ value, onChange, label: name, className }: { value: string; onChange: (value: string) => void; label: string; className?: string }) {
  const [text, setText] = useState(value);
  const report = useRef(onChange);
  useEffect(() => { report.current = onChange; });
  useEffect(() => {
    if (text === value) return;
    const timer = setTimeout(() => report.current(text), 300);
    return () => clearTimeout(timer);
  }, [text, value]);
  return (
    <div className={cx("relative", className)}>
      <Search className="pointer-events-none absolute left-3.5 top-1/2 size-4 -translate-y-1/2 text-ink-soft" aria-hidden />
      <input type="search" aria-label={name} placeholder={name} className={cx(inputClass, "pl-10")} value={text} onChange={(e) => setText(e.target.value)} />
    </div>
  );
}

export function Photo({ image, src, alt, className }: { image?: ProductImage | null; src?: string | null; alt: string; className?: string }) {
  const url = src ?? image?.url;
  return (
    <div className={cx("overflow-hidden bg-taupe/50", className)}>
      {/* eslint-disable-next-line @next/next/no-img-element -- images come from Supabase Storage, some through short-lived signed URLs */}
      {url ? <img src={url} alt={alt} loading="lazy" className="size-full object-cover" /> : <div className="grid size-full place-items-center text-ink-soft"><ImageOff className="size-6" aria-hidden /></div>}
    </div>
  );
}

/** `decorative` when the color name is written beside it, so screen readers don't say it twice. */
export const Swatch = ({ color, size = "size-5", decorative }: { color: Pick<Color, "name" | "hex">; size?: string; decorative?: boolean }) => (
  <span title={decorative ? undefined : color.name} className={cx("inline-block shrink-0 rounded-full border border-ink/20", size)} style={{ backgroundColor: color.hex }} />
);

export const Facts = ({ rows, className }: { rows: [string, ReactNode][]; className?: string }) => (
  <dl className={cx("grid gap-x-6 gap-y-4 text-sm sm:grid-cols-2", className)}>
    {rows.map(([name, value]) => <div key={name}><dt className="text-ink-soft">{name}</dt><dd className="mt-0.5 break-words font-semibold">{value}</dd></div>)}
  </dl>
);

export function ItemList({ items }: { items: OrderItem[] }) {
  const { currency } = useStore();
  return (
    <ul className="divide-y divide-line">
      {items.map((i) => (
        <li key={i.id} className="flex gap-4 py-4 first:pt-0 last:pb-0">
          <Photo image={i.image} alt="" className="h-24 w-18 shrink-0 rounded-lg" />
          <div className="min-w-0 flex-1">
            <p className="font-semibold">{i.product_name}</p>
            <p className="mt-0.5 flex flex-wrap items-center gap-x-2 text-sm text-ink-soft">
              {i.color_hex && <Swatch color={{ name: i.color_name, hex: i.color_hex }} size="size-3.5" decorative />}{[i.color_name, i.size_name].filter(Boolean).join(", ")}
            </p>
            <p className="mt-1 text-sm">{i.quantity} × {money(i.unit_price, currency)}</p>
          </div>
          <p className="font-semibold">{money(i.line_total, currency)}</p>
        </li>
      ))}
    </ul>
  );
}

export function Progress({ value, label: name }: { value: number; label: string }) {
  return (
    <div className="flex items-center gap-3">
      <div role="progressbar" aria-label={name} aria-valuenow={value} aria-valuemin={0} aria-valuemax={100} className="h-2 min-w-20 flex-1 overflow-hidden rounded-full bg-taupe/60">
        <div className="h-full rounded-full bg-mocha transition-[width]" style={{ width: `${value}%` }} />
      </div>
      <span className="w-10 text-right text-sm tabular-nums">{value}%</span>
    </div>
  );
}

export function History({ rows }: { rows: OrderDetail["history"] }) {
  return (
    <ol className="space-y-5 border-l border-taupe pl-5">
      {rows.map((h, i) => (
        <li key={h.id} className="relative">
          <span aria-hidden className={cx("absolute -left-[1.62rem] top-1.5 size-3 rounded-full border-2 border-ivory", i === rows.length - 1 ? "bg-mocha" : "bg-taupe")} />
          <p className="font-semibold">{label(h.to_status)}</p>
          <p className="text-sm text-ink-soft"><time dateTime={h.created_at}>{dateTime(h.created_at)}</time>{h.changed_by && `, ${h.changed_by}`}</p>
          {h.note && <p className="mt-1 text-sm">{h.note}</p>}
        </li>
      ))}
    </ol>
  );
}
