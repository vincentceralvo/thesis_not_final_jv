"use client";
import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Check } from "lucide-react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useState } from "react";
import { api, apiPage } from "@/lib/api";
import { date, dateTime, label, money } from "@/lib/format";
import { useStore } from "@/lib/hooks";
import { METHODS, TYPE_LABEL } from "@/lib/status";
import type { Order, OrderDetail, Purchase } from "@/lib/types";
import { useToast } from "../providers";
import { History, ItemList, Photo, Progress, Status } from "../shared";
import { Button, ButtonLink, Card, cx, Dialog, Empty, inputClass, Load, Notice, PageHeader, Pager, Table, TextArea } from "../ui";

export function OrderRow({ order }: { order: Order }) {
  const { currency } = useStore();
  return (
    <Link href={`/orders/${order.id}`} className="flex items-center gap-4 rounded-(--radius-card) border border-line bg-beige/60 p-4 transition-colors hover:bg-beige sm:p-5">
      <Photo image={order.items[0]?.image} alt="" className="h-20 w-15 shrink-0 rounded-lg" />
      <div className="min-w-0 flex-1">
        <p className="font-semibold">{order.order_number}</p>
        <p className="truncate text-sm text-ink-soft">{order.items.map((i) => `${i.product_name}${i.quantity > 1 ? ` × ${i.quantity}` : ""}`).join(", ")}</p>
        <p className="text-sm text-ink-soft">{date(order.created_at)}</p>
      </div>
      <div className="flex flex-col items-end gap-2"><Status value={order.status} /><span>{money(order.total, currency)}</span></div>
    </Link>
  );
}

const STATUSES = ["pending", "confirmed", "in_production", "quality_checking", "ready_for_pickup", "completed", "cancelled"];
export function Orders() {
  const [filters, setFilters] = useState({ status: "", page: 1 });
  const query = useQuery({ queryKey: ["orders", filters], queryFn: () => apiPage<Order>("orders", { params: filters }), placeholderData: keepPreviousData });
  return (
    <>
      <PageHeader title="My orders" actions={<select aria-label="Status" className={cx(inputClass, "w-auto!")} value={filters.status} onChange={(e) => setFilters({ status: e.target.value, page: 1 })}><option value="">All statuses</option>{STATUSES.map((s) => <option key={s} value={s}>{label(s)}</option>)}</select>} />
      <Load query={query}>{({ data, meta }) => data.length === 0
        ? <Empty title={filters.status ? "No orders with this status" : "No orders yet"} action={!filters.status && <ButtonLink href="/catalog">Browse clothing</ButtonLink>} />
        : <><ul className="space-y-3">{data.map((o) => <li key={o.id}><OrderRow order={o} /></li>)}</ul><Pager meta={meta} onPage={(page) => setFilters({ ...filters, page })} /></>}</Load>
    </>
  );
}

const steps = (o: OrderDetail) => o.order_type === "ready_made" ? ["pending", "confirmed", "ready_for_pickup", "completed"] : ["pending", "confirmed", "in_production", "quality_checking", "ready_for_pickup", "completed"];

export function OrderTracking() {
  const { id } = useParams<{ id: string }>();
  const store = useStore();
  const toast = useToast();
  const queries = useQueryClient();
  const [cancelling, setCancelling] = useState(false);
  const [reason, setReason] = useState("");
  const query = useQuery({ queryKey: ["orders", id], queryFn: () => api<OrderDetail>(`orders/${id}`), refetchInterval: 30_000 });
  const cancel = useMutation({
    mutationFn: () => api(`orders/${id}/cancel`, { method: "POST", body: { reason } }),
    onSuccess: () => { setCancelling(false); toast("Order cancelled"); return queries.invalidateQueries({ queryKey: ["orders"] }); },
  });
  return (
    <Load query={query}>{(o) => {
      const line = steps(o);
      const at = o.status === "quality_checking" && !line.includes(o.status) ? 1 : line.indexOf(o.status);
      return (
        <>
          <PageHeader title={o.order_number} crumbs={[{ label: "My orders", href: "/orders" }]} actions={o.can_cancel && <Button variant="danger" onClick={() => setCancelling(true)}>Cancel order</Button>}>
            {TYPE_LABEL[o.order_type]} order placed {dateTime(o.created_at)}
          </PageHeader>
          {o.status === "cancelled" ? <Notice tone="bad">This order was cancelled. {o.cancellation_reason}</Notice> : (
            <Card>
              <ol className="grid gap-4 sm:auto-cols-fr sm:grid-flow-col" aria-label="Order progress">
                {line.map((s, i) => (
                  <li key={s} aria-current={i === at ? "step" : undefined} className="flex items-center gap-3 sm:flex-col sm:text-center">
                    <span className={cx("grid size-9 shrink-0 place-items-center rounded-full text-sm font-semibold", i <= at ? "bg-mocha text-white" : "bg-taupe/60")}>{i < at || o.status === "completed" ? <Check className="size-4" aria-hidden /> : i + 1}</span>
                    <span className={cx("text-sm", i === at ? "font-semibold" : "text-ink-soft")}>{label(s)}</span>
                  </li>
                ))}
              </ol>
              {o.status === "ready_for_pickup" && store.pickup_address && <p className="mt-6 border-t border-line pt-4">Pick it up at <strong>{store.pickup_address}</strong>.</p>}
            </Card>
          )}
          <div className="mt-6 grid items-start gap-6 lg:grid-cols-[1.4fr_1fr]">
            <div className="space-y-6">
              <Card><h2 className="mb-5 text-2xl">Items</h2><ItemList items={o.items} />{o.customer_note && <p className="mt-5 border-t border-line pt-4 text-sm"><span className="text-ink-soft">Your note: </span>{o.customer_note}</p>}</Card>
              {o.production && (
                <Card>
                  <h2 className="mb-4 text-2xl">Production</h2>
                  <Progress value={o.production.progress} label="Production progress" />
                  <p className="mt-3 text-sm text-ink-soft">{o.production.completed_at ? `Finished ${date(o.production.completed_at)}` : o.production.due_date ? `Expected by ${date(o.production.due_date)}` : ""}</p>
                  {o.production.updates.length > 0 && <ul className="mt-5 space-y-4 border-t border-line pt-5">{o.production.updates.map((u) => <li key={u.id}><p>{u.note || label(u.status)}</p><p className="text-sm text-ink-soft">{dateTime(u.created_at)}, {u.progress}%</p></li>)}</ul>}
                </Card>
              )}
            </div>
            <div className="space-y-6">
              <Card><h2 className="mb-5 text-2xl">Tracking</h2><History rows={o.history} /></Card>
              <Card>
                <div className="mb-4 flex items-center justify-between"><h2 className="text-2xl">Payment</h2><Status value={o.payment_status} /></div>
                <dl className="space-y-2 [&>div]:flex [&>div]:justify-between"><div><dt>Total</dt><dd>{money(o.total, store.currency)}</dd></div><div><dt>Paid</dt><dd>{money(o.paid, store.currency)}</dd></div><div className="border-t border-line pt-2 font-semibold"><dt>Balance</dt><dd>{money(o.balance, store.currency)}</dd></div></dl>
                {o.transactions.length > 0 && <ul className="mt-5 space-y-2 border-t border-line pt-4 text-sm">{o.transactions.map((t) => <li key={t.id} className="flex justify-between gap-3"><span>{label(t.transaction_type)}, {date(t.paid_at)}</span><span>{t.transaction_type === "refund" && "−"}{money(t.amount, store.currency)}</span></li>)}</ul>}
              </Card>
            </div>
          </div>
          <Dialog title="Cancel this order?" open={cancelling} onClose={() => setCancelling(false)}>
            <form className="space-y-5" onSubmit={(e) => { e.preventDefault(); cancel.mutate(); }}>
              {cancel.error && <Notice tone="bad">{cancel.error.message}</Notice>}
              <TextArea label="Reason" required maxLength={500} value={reason} onChange={(e) => setReason(e.target.value)} />
              <div className="flex gap-3"><Button type="submit" variant="danger" busy={cancel.isPending} disabled={!reason.trim()}>Cancel order</Button><Button variant="quiet" onClick={() => setCancelling(false)}>Keep order</Button></div>
            </form>
          </Dialog>
        </>
      );
    }}</Load>
  );
}

export function Purchases() {
  const { currency } = useStore();
  const [page, setPage] = useState(1);
  const query = useQuery({ queryKey: ["purchases", page], queryFn: () => apiPage<Purchase>("purchases", { params: { page } }), placeholderData: keepPreviousData });
  return (
    <>
      <PageHeader title="Purchase history">Payments and refunds the store has recorded for you.</PageHeader>
      <Load query={query}>{({ data, meta }) => data.length === 0 ? <Empty title="No payments recorded yet">They appear here after you pay in the store.</Empty> : (
        <>
          <Table label="Purchases" head={["Date", "Record", "Order", "Method", "Amount"]}>
            {data.map((t) => <tr key={t.id}><td>{date(t.paid_at)}</td><td>{t.transaction_number}</td><td><Link className="underline underline-offset-4" href={`/orders/${t.order_id}`}>{t.order_number}</Link></td><td>{METHODS[t.payment_method as keyof typeof METHODS]}</td><td className="font-semibold">{t.transaction_type === "refund" && "Refund −"}{money(t.amount, currency)}</td></tr>)}
          </Table>
          <Pager meta={meta} onPage={setPage} />
        </>
      )}</Load>
    </>
  );
}
