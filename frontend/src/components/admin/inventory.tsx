"use client";
import { useSearchParams } from "next/navigation";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { api, ApiError } from "@/lib/api";
import { dateTime, label } from "@/lib/format";
import type { Movement, Stock } from "@/lib/types";
import { useToast } from "../providers";
import { Swatch } from "../shared";
import { Badge, Button, ButtonLink, Dialog, Notice, PageHeader, SelectField, TextField } from "../ui";
import { FilterBar, ListTable, useCan, useList } from "./common";

export function Inventory() {
  const can = useCan()("inventory.manage");
  const list = useList<Stock>("stock", "admin/inventory", { level: useSearchParams().get("level") ?? "" });
  const [editing, setEditing] = useState<Stock | null>(null);
  return (
    <>
      <PageHeader title="Inventory" actions={<ButtonLink href="/admin/inventory-movements" variant="secondary">Movement history</ButtonLink>}>Stock of ready-made pieces. Confirming an order takes stock, and cancelling it puts the stock back.</PageHeader>
      <FilterBar list={list} search="Search by product, color or SKU" selects={{ level: { label: "Stock level", options: [["low", "Low stock"], ["out", "Out of stock"]] } }} />
      <ListTable list={list} name="Stock" empty="No ready-made products yet" head={["Product", "Color", "Size", "In stock", "Low at", ""]} row={(s) => (
        <>
          <td><span className="block font-semibold">{s.product_name}</span><span className="text-ink-soft">{s.sku}</span></td>
          <td><span className="flex items-center gap-2"><Swatch color={s.color} />{s.color.name}</span></td><td>{s.size}</td>
          <td><span className="flex items-center gap-2 text-base font-semibold tabular-nums">{s.quantity}{s.quantity === 0 ? <Badge tone="bad">Out</Badge> : s.is_low && <Badge tone="warn">Low</Badge>}</span></td>
          <td>{s.low_stock_threshold}</td><td className="text-right">{can && <Button size="sm" variant="secondary" aria-label={`Update stock of ${s.product_name}, ${s.color.name}, ${s.size}`} onClick={() => setEditing(s)}>Update stock</Button>}</td>
        </>
      )} />
      <Dialog title="Update stock" open={editing !== null} onClose={() => setEditing(null)}>{editing && <StockForm stock={editing} onDone={() => setEditing(null)} />}</Dialog>
    </>
  );
}

const HINT = { stock_in: "How many pieces arrived.", stock_out: "How many pieces left, for example damaged or used as samples.", adjustment: "The number you counted on the shelf." };
function StockForm({ stock, onDone }: { stock: Stock; onDone: () => void }) {
  const toast = useToast();
  const queries = useQueryClient();
  const [kind, setKind] = useState<keyof typeof HINT>("stock_in");
  const refresh = () => { queries.invalidateQueries({ queryKey: ["stock"] }); queries.invalidateQueries({ queryKey: ["movements"] }); onDone(); };
  const save = useMutation({ mutationFn: (body: object) => api<Movement>("admin/inventory-movements", { method: "POST", body }), onSuccess: (m) => { toast(`Stock is now ${m.quantity_after}`); refresh(); } });
  const threshold = useMutation({ mutationFn: (value: number) => api(`admin/inventory/${stock.id}`, { method: "PATCH", body: { low_stock_threshold: value } }), onSuccess: () => { toast("Alert level saved"); refresh(); }, onError: (e) => toast(e.message, "bad") });
  const error = save.error instanceof ApiError ? save.error : null;
  const submit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const v = Object.fromEntries(new FormData(event.currentTarget)) as Record<string, string>;
    save.mutate({ variant_id: stock.variant_id, movement_type: kind, quantity: v.quantity, reason: v.reason });
  };
  return (
    <>
      <p className="mb-5">{stock.product_name}, {stock.color.name}, {stock.size}. <strong>{stock.quantity} in stock.</strong></p>
      <form noValidate onSubmit={submit} className="space-y-5">
        {error && !error.field("quantity") && !error.field("reason") && <Notice tone="bad">{error.message}</Notice>}
        <SelectField label="What happened?" value={kind} onChange={(e) => setKind(e.target.value as typeof kind)}><option value="stock_in">Stock in</option><option value="stock_out">Stock out</option><option value="adjustment">Counted stock</option></SelectField>
        <TextField label="Quantity" name="quantity" type="number" min={0} hint={HINT[kind]} error={error?.field("quantity")} />
        <TextField label="Reason" name="reason" maxLength={300} error={error?.field("reason")} />
        <Button type="submit" busy={save.isPending}>Record</Button>
      </form>
      <form className="mt-8 flex items-end gap-3 border-t border-line pt-6" onSubmit={(e) => { e.preventDefault(); threshold.mutate(Number(new FormData(e.currentTarget).get("threshold"))); }}>
        <TextField wrap="flex-1" label="Warn when stock reaches" name="threshold" type="number" min={0} defaultValue={stock.low_stock_threshold} /><Button type="submit" variant="secondary" busy={threshold.isPending}>Save level</Button>
      </form>
    </>
  );
}

export function Movements() {
  const list = useList<Movement>("movements", "admin/inventory-movements");
  return (
    <>
      <PageHeader title="Movement history" crumbs={[{ label: "Inventory", href: "/admin/inventory" }]}>Every stock change, who made it and why. Records can&apos;t be edited.</PageHeader>
      <FilterBar list={list} search="Search by product, SKU, order or reason" dates selects={{ type: { label: "Type", options: ["stock_in", "stock_out", "adjustment", "order_confirmed", "order_cancelled"] } }} />
      <ListTable list={list} name="Stock movements" head={["When", "Product", "Type", "Change", "After", "Reason", "Staff"]} row={(m) => (
        <>
          <td className="whitespace-nowrap">{dateTime(m.created_at)}</td><td><span className="block font-semibold">{m.product_name}</span><span className="text-ink-soft">{m.variant_label}</span></td>
          <td>{label(m.movement_type)}</td><td className={`font-semibold tabular-nums ${m.quantity_change > 0 ? "text-good" : "text-bad"}`}>{m.quantity_change > 0 ? "+" : "−"}{Math.abs(m.quantity_change)}</td>
          <td className="tabular-nums">{m.quantity_after}</td><td className="max-w-64 whitespace-normal">{m.reason}</td><td>{m.staff_name}</td>
        </>
      )} />
    </>
  );
}
