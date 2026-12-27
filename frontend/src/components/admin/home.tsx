"use client";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useState, type ReactNode } from "react";
import { api } from "@/lib/api";
import { date, label, money } from "@/lib/format";
import { useStore } from "@/lib/hooks";
import { METHODS } from "@/lib/status";
import type { DashboardData } from "@/lib/types";
import { Status } from "../shared";
import { Card, cx, inputClass, Load, PageHeader, Table, TextField } from "../ui";
import { BarList, StateBar, TrendChart } from "./charts";
import { PRESETS, presetRange } from "./dates";

const Tile = ({ name, value, note, href }: { name: string; value: ReactNode; note?: ReactNode; href?: string }) => {
  const body = <><p className="text-sm text-ink-soft">{name}</p><p className="mt-1 text-2xl font-semibold">{value}</p>{note && <p className="mt-1 text-sm text-ink-soft">{note}</p>}</>;
  const look = "block h-full rounded-(--radius-card) border border-line bg-beige/60 p-5";
  return <li>{href ? <Link href={href} className={cx(look, "transition-colors hover:bg-beige")}>{body}</Link> : <div className={look}>{body}</div>}</li>;
};
const Panel = ({ title, children, more, className }: { title: string; children: ReactNode; more?: string; className?: string }) => (
  <Card className={cx("bg-paper!", className)}>
    <div className="mb-5 flex items-baseline justify-between gap-4"><h2 className="text-2xl">{title}</h2>{more && <Link href={more} className="text-sm underline underline-offset-4">See all</Link>}</div>
    {children}
  </Card>
);
const count = (n: number) => n.toLocaleString("en-PH");

export function AdminHome() {
  const { currency } = useStore();
  const [preset, setPreset] = useState("30");
  const [range, setRange] = useState(() => presetRange("30"));
  const valid = Boolean(range.date_from && range.date_to && range.date_from <= range.date_to);
  const query = useQuery({ queryKey: ["dashboard", range], queryFn: () => api<DashboardData>("admin/dashboard", { params: range }), placeholderData: keepPreviousData, enabled: valid });
  const choose = (value: string) => { setPreset(value); if (value !== "custom") setRange(presetRange(value)); };
  return (
    <>
      <PageHeader title="Dashboard" />
      <Load query={query}>{(d) => {
        const s = d.orders?.by_status;
        const ranged = d.sales || d.orders || d.customers;
        return (
          <div className={cx("space-y-10 transition-opacity", query.isPlaceholderData && "opacity-60")}>
            <ul className="grid grid-cols-2 gap-4 lg:grid-cols-4">
              {d.orders && s && <><Tile name="Total orders" value={count(d.orders.total)} href="/admin/orders" /><Tile name="Pending" value={count(s.pending)} href="/admin/orders?status=pending" /><Tile name="In production" value={count(s.in_production)} href="/admin/orders?status=in_production" /><Tile name="Completed" value={count(s.completed)} href="/admin/orders?status=completed" /></>}
              {d.production && !d.orders && <><Tile name={d.production.mine ? "Jobs assigned to me" : "Open jobs"} value={count(d.production.open)} href="/admin/production" /><Tile name="Late" value={count(d.production.late)} note="Past the due date" /></>}
              {d.customers && <Tile name="Customers" value={count(d.customers.total)} href="/admin/customers" />}
              {d.products && <Tile name="Products" value={count(d.products.total)} note={`${count(d.products.active)} in the shop`} href="/admin/products" />}
              {d.inventory && <><Tile name="Low or out of stock" value={count(d.inventory.low + d.inventory.out)} note="Variants to restock" href="/admin/inventory?level=low" /><Tile name="Inventory value" value={money(d.inventory.value, currency)} note={d.inventory.no_cost ? `${d.inventory.no_cost} variants have no cost price` : "At cost price"} /></>}
            </ul>

            {ranged && (
              <div className="flex flex-wrap items-end gap-3 border-t border-line pt-8">
                <div><label htmlFor="range" className="mb-1.5 block text-sm font-semibold">Period</label>
                  <select id="range" className={cx(inputClass, "w-auto!")} value={preset} onChange={(e) => choose(e.target.value)}>{PRESETS.map(([v, t]) => <option key={v} value={v}>{t}</option>)}<option value="custom">Choose dates</option></select></div>
                {preset === "custom" && <><TextField label="From" type="date" value={range.date_from} max={range.date_to} onChange={(e) => setRange({ ...range, date_from: e.target.value })} /><TextField label="To" type="date" value={range.date_to} min={range.date_from} onChange={(e) => setRange({ ...range, date_to: e.target.value })} /></>}
                {!valid && <p role="alert" className="pb-3 text-sm text-bad">Choose a first and a last day, in that order.</p>}
              </div>
            )}
            {query.error && <p role="alert" className="text-sm text-bad">{query.error.message}</p>}

            <div className="grid gap-6 xl:grid-cols-3">
              {d.sales && (
                <Panel title="Recorded sales" className="xl:col-span-2">
                  <div className="mb-6 flex flex-wrap items-baseline gap-x-6 gap-y-1">
                    <p className="text-4xl font-semibold">{money(d.sales.net, currency)}</p>
                    <p className="text-sm text-ink-soft">{d.sales.change === null ? "No sales in the period before" : `${d.sales.change >= 0 ? "Up" : "Down"} ${Math.abs(d.sales.change)}% from the period before`}. {money(d.sales.all_time, currency)} in total so far.</p>
                  </div>
                  <TrendChart name="Recorded sales" first={label(d.sales.group)} show={(v) => money(v, currency)} points={d.sales.trend.map((t) => ({ label: date(t.period), value: Number(t.net) }))} />
                </Panel>
              )}
              {d.best_sellers && (
                <Panel title="Best sellers" more="/admin/reports?report=best-sellers">{d.best_sellers.length === 0 ? <p className="text-ink-soft">No confirmed orders in this period.</p>
                  : <BarList name="Units sold" show={(v) => `${count(v)} sold`} points={d.best_sellers.map((b) => ({ label: b.name, value: b.units }))} />}</Panel>
              )}
            </div>
            <div className="grid gap-6 md:grid-cols-2">
              {d.orders && <Panel title="Orders placed" more="/admin/reports?report=order-status"><p className="-mt-3 mb-5 text-sm text-ink-soft">{count(d.orders.placed)} in this period, by where they are now</p><BarList name="Orders by status" show={count} points={Object.entries(d.orders.placed_by_status).map(([k, v]) => ({ label: label(k), value: v }))} /></Panel>}
              {d.products && <Panel title="Products by category">{d.products.categories.length === 0 ? <p className="text-ink-soft">No active products yet.</p> : <BarList name="Products by category" show={count} points={d.products.categories.map((c) => ({ label: c.name, value: c.count }))} />}</Panel>}
              {d.inventory && <Panel title="Inventory status" more="/admin/inventory"><p className="-mt-3 mb-5 text-sm text-ink-soft">{count(d.inventory.units)} units in {count(d.inventory.variants)} variants</p><StateBar name="Variants by stock level" parts={[{ label: "In stock", value: d.inventory.variants - d.inventory.low - d.inventory.out, color: "bg-good" }, { label: "Low", value: d.inventory.low, color: "bg-sand" }, { label: "Out of stock", value: d.inventory.out, color: "bg-bad" }]} /></Panel>}
              {d.production && <Panel title={d.production.mine ? "My production jobs" : "Production"} more="/admin/production"><p className="-mt-3 mb-5 text-sm text-ink-soft">{count(d.production.open)} open, {count(d.production.late)} late</p><BarList name="Open jobs by status" show={count} points={Object.entries(d.production.by_status).map(([k, v]) => ({ label: label(k), value: v }))} /></Panel>}
            </div>

            {d.orders && (
              <section><div className="mb-4 flex items-baseline justify-between"><h2 className="text-2xl">Recent orders</h2><Link href="/admin/orders" className="text-sm underline underline-offset-4">See all</Link></div>
                <Table label="Recent orders" head={["Order", "Customer", "Placed on", "Status", "Total"]}>{d.orders.recent.map((o) => <tr key={o.id}><td><Link className="font-semibold underline underline-offset-4" href={`/admin/orders/${o.id}`}>{o.order_number}</Link></td><td>{o.customer?.name}</td><td>{date(o.created_at)}</td><td><Status value={o.status} /></td><td className="tabular-nums">{money(o.total, currency)}</td></tr>)}</Table></section>
            )}
            {d.sales && (
              <section><div className="mb-4 flex items-baseline justify-between"><h2 className="text-2xl">Recent transactions</h2><Link href="/admin/transactions" className="text-sm underline underline-offset-4">See all</Link></div>
                <Table label="Recent transactions" head={["Record", "Order", "Customer", "Method", "Paid on", "Amount"]}>{d.sales.recent.map((t) => <tr key={t.id}><td className="font-semibold">{t.transaction_number}</td><td>{t.order_number}</td><td>{t.customer_name}</td><td>{METHODS[t.payment_method as keyof typeof METHODS]}</td><td>{date(t.paid_at)}</td><td className="tabular-nums">{t.transaction_type === "refund" && "Refund −"}{money(t.amount, currency)}</td></tr>)}</Table></section>
            )}
          </div>
        );
      }}</Load>
    </>
  );
}
