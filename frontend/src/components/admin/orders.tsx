"use client";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useParams, useSearchParams } from "next/navigation";
import { useState, type FormEvent } from "react";
import { api, ApiError } from "@/lib/api";
import { date, dateTime, label, money } from "@/lib/format";
import { useStore } from "@/lib/hooks";
import { TYPE_LABEL } from "@/lib/status";
import type { CustomRequest, Order, OrderDetail, OrderStatus } from "@/lib/types";
import { RequestDetails } from "../orders/custom";
import { useToast } from "../providers";
import { Facts, History, ItemList, Progress, Status } from "../shared";
import { Button, ButtonLink, Card, Dialog, Load, Notice, PageHeader, TextArea, TextField } from "../ui";
import { FilterBar, ListTable, useCan, useList } from "./common";
import { RecordPayment } from "./transactions";

const STATUSES = ["pending", "confirmed", "in_production", "quality_checking", "ready_for_pickup", "completed", "cancelled"] as const;
const ACTION: Record<OrderStatus, string> = { pending: "Reopen", confirmed: "Confirm order", in_production: "Start production", quality_checking: "Send to quality check", ready_for_pickup: "Mark ready for pickup", completed: "Mark completed", cancelled: "Cancel order" };

export function AdminOrders() {
  const { currency } = useStore();
  const list = useList<Order>("admin-orders", "admin/orders", { status: useSearchParams().get("status") ?? "" });
  return (
    <>
      <PageHeader title="Orders" />
      <FilterBar list={list} search="Search by order number or customer" dates selects={{ status: { label: "Status", options: STATUSES }, payment_status: { label: "Payment", options: ["unpaid", "partially_paid", "paid", "refunded"] }, type: { label: "Type", options: Object.entries(TYPE_LABEL) } }} />
      <ListTable list={list} name="Orders" empty="No orders yet" head={["Order", "Customer", "Type", "Items", "Total", "Payment", "Status"]} row={(o) => (
        <>
          <td><Link href={`/admin/orders/${o.id}`} className="font-semibold underline underline-offset-4">{o.order_number}</Link><span className="block text-ink-soft">{dateTime(o.created_at)}</span></td>
          <td>{o.customer?.name}</td><td>{TYPE_LABEL[o.order_type]}</td><td>{o.items.reduce((n, i) => n + i.quantity, 0)}</td><td>{money(o.total, currency)}</td><td><Status value={o.payment_status} /></td><td><Status value={o.status} /></td>
        </>
      )} />
    </>
  );
}

export function AdminOrder() {
  const { id } = useParams<{ id: string }>();
  const { currency } = useStore();
  const can = useCan();
  const toast = useToast();
  const queries = useQueryClient();
  const [step, setStep] = useState<OrderStatus | null>(null);
  const [paying, setPaying] = useState(false);
  const query = useQuery({ queryKey: ["admin-orders", id], queryFn: () => api<OrderDetail>(`admin/orders/${id}`) });
  const refresh = () => Promise.all(["admin-orders", "stock", "jobs", "transactions"].map((k) => queries.invalidateQueries({ queryKey: [k] })));
  const change = useMutation({
    mutationFn: (note: string) => api(`admin/orders/${id}/status`, { method: "POST", body: { status: step, note } }),
    onSuccess: () => { toast(`Order is now ${label(step!).toLowerCase()}`); setStep(null); return refresh(); },
  });
  return (
    <Load query={query}>{(o) => (
      <>
        <PageHeader title={o.order_number} crumbs={[{ label: "Orders", href: "/admin/orders" }]} actions={can("orders.manage") && o.next_statuses?.map((s, i) => (
          <Button key={s} variant={s === "cancelled" ? "danger" : i === 0 ? "primary" : "secondary"} onClick={() => { change.reset(); setStep(s); }}>{s === "cancelled" && o.status === "pending" ? "Reject order" : ACTION[s]}</Button>
        ))}>{TYPE_LABEL[o.order_type]} order placed {dateTime(o.created_at)}</PageHeader>
        <div className="-mt-4 mb-6 flex gap-2"><Status value={o.status} /><Status value={o.payment_status} /></div>
        {o.cancellation_reason && <div className="mb-6"><Notice tone="bad">Cancelled: {o.cancellation_reason}</Notice></div>}
        <div className="grid items-start gap-6 xl:grid-cols-[1.4fr_1fr]">
          <div className="space-y-6">
            <Card>
              <h2 className="mb-5 text-2xl">Items</h2><ItemList items={o.items} />
              {o.customer_note && <p className="mt-5 border-t border-line pt-4"><span className="text-ink-soft">Customer note: </span>{o.customer_note}</p>}
              {o.custom_request_id && <Link className="mt-4 inline-block font-semibold underline underline-offset-4" href={`/admin/custom-requests/${o.custom_request_id}`}>Open the custom request</Link>}
            </Card>
            {o.production && (
              <Card>
                <div className="mb-4 flex items-center justify-between"><h2 className="text-2xl">Production</h2><Status value={o.production.status} /></div>
                <Progress value={o.production.progress} label="Production progress" />
                <p className="mt-3 text-sm text-ink-soft">Due {date(o.production.due_date)}</p>
                {o.production_job_id && can("production.view") && <ButtonLink className="mt-4" size="sm" variant="secondary" href={`/admin/production/${o.production_job_id}`}>Open job and assign staff</ButtonLink>}
              </Card>
            )}
            <Card>
              <div className="mb-4 flex items-center justify-between"><h2 className="text-2xl">Payment</h2>{can("transactions.manage") && !["pending", "cancelled"].includes(o.status) && <Button size="sm" variant="secondary" onClick={() => setPaying(true)}>Record payment</Button>}</div>
              <Facts className="sm:grid-cols-3" rows={[["Total", money(o.total, currency)], ["Paid", money(o.paid, currency)], ["Balance", money(o.balance, currency)]]} />
              {o.transactions.length > 0 && <ul className="mt-5 divide-y divide-line border-t border-line text-sm">{o.transactions.map((t) => <li key={t.id} className="flex justify-between gap-3 py-2.5"><span>{t.transaction_number}, {label(t.transaction_type).toLowerCase()}, {date(t.paid_at)}</span><span>{t.transaction_type === "refund" && "−"}{money(t.amount, currency)}</span></li>)}</ul>}
              {o.status === "cancelled" && Number(o.paid) > 0 && can("transactions.manage") && <div className="mt-4"><Notice tone="warn">This cancelled order still holds {money(o.paid, currency)}. <button type="button" className="font-semibold underline" onClick={() => setPaying(true)}>Record a refund</button></Notice></div>}
            </Card>
          </div>
          <div className="space-y-6">
            <Card><h2 className="mb-4 text-2xl">Customer</h2><Facts className="sm:grid-cols-1" rows={[["Name", can("customers.view") ? <Link key="c" className="underline underline-offset-4" href={`/admin/customers/${o.customer?.id}`}>{o.customer?.name}</Link> : o.customer?.name], ["Email", o.customer?.email], ["Phone", o.customer?.phone || "Not given"]]} /></Card>
            <Card><h2 className="mb-5 text-2xl">Status history</h2><History rows={o.history} /></Card>
          </div>
        </div>
        <Dialog title={step ? ACTION[step] : ""} open={step !== null} onClose={() => setStep(null)}>
          <form className="space-y-5" onSubmit={(e) => { e.preventDefault(); change.mutate(String(new FormData(e.currentTarget).get("note"))); }}>
            {change.error && <Notice tone="bad">{change.error.message}</Notice>}
            {step === "confirmed" && <p className="text-sm text-ink-soft">{o.order_type === "ready_made" ? "This takes the pieces out of stock." : "This takes any ready-made pieces out of stock and opens a production job."}</p>}
            {step === "completed" && Number(o.balance) > 0 && <Notice tone="warn">{money(o.balance, currency)} is still unpaid.</Notice>}
            <TextArea label={step === "cancelled" ? "Reason" : "Note (optional)"} name="note" maxLength={500} required={step === "cancelled"} hint="The customer can read this." />
            <Button type="submit" variant={step === "cancelled" ? "danger" : "primary"} busy={change.isPending}>{step && ACTION[step]}</Button>
          </form>
        </Dialog>
        <Dialog title="Record a payment or refund" open={paying} onClose={() => setPaying(false)}><RecordPayment order={o} onDone={() => { setPaying(false); refresh(); }} /></Dialog>
      </>
    )}</Load>
  );
}

export function AdminRequests() {
  const { currency } = useStore();
  const list = useList<CustomRequest>("admin-requests", "admin/custom-requests");
  return (
    <>
      <PageHeader title="Custom requests">Reply with a price. The request becomes an order when the customer accepts.</PageHeader>
      <FilterBar list={list} search="Search by title or customer" dates selects={{ status: { label: "Status", options: ["submitted", "under_review", "quoted", "accepted", "rejected", "cancelled"] } }} />
      <ListTable list={list} name="Custom requests" empty="No custom requests yet" head={["Request", "Customer", "Quantity", "Needed by", "Quote", "Status"]} row={(r) => (
        <><td><Link href={`/admin/custom-requests/${r.id}`} className="font-semibold underline underline-offset-4">{r.title}</Link><span className="block text-ink-soft">{dateTime(r.created_at)}</span></td><td>{r.customer?.name}</td><td>{r.quantity}</td><td>{date(r.needed_by)}</td><td>{money(r.quoted_total, currency)}</td><td><Status value={r.status} /></td></>
      )} />
    </>
  );
}

export function AdminRequest() {
  const { id } = useParams<{ id: string }>();
  const { currency } = useStore();
  const can = useCan()("orders.manage");
  const toast = useToast();
  const queries = useQueryClient();
  const query = useQuery({ queryKey: ["admin-requests", id], queryFn: () => api<CustomRequest>(`admin/custom-requests/${id}`) });
  const review = useMutation({
    mutationFn: (body: object) => api<CustomRequest>(`admin/custom-requests/${id}/review`, { method: "POST", body }),
    onSuccess: (r) => { queries.invalidateQueries({ queryKey: ["admin-requests"] }); toast(r.status === "quoted" ? "Quote sent" : r.status === "rejected" ? "Request rejected" : "Marked as under review"); },
  });
  const error = review.error instanceof ApiError ? review.error : null;
  const submit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const action = ((event.nativeEvent as SubmitEvent).submitter as HTMLButtonElement).value;
    const v = Object.fromEntries(new FormData(event.currentTarget)) as Record<string, string>;
    review.mutate({ action, staff_response: v.staff_response, ...(v.quoted_price && { quoted_price: v.quoted_price }) });
  };
  return (
    <Load query={query}>{(r) => (
      <>
        <PageHeader title={r.title} crumbs={[{ label: "Custom requests", href: "/admin/custom-requests" }]}>From {r.customer?.name}, {dateTime(r.created_at)}</PageHeader>
        <div className="grid items-start gap-6 xl:grid-cols-[1.4fr_1fr]">
          <RequestDetails request={r} />
          <Card>
            <div className="mb-5 flex items-center justify-between"><h2 className="text-2xl">Reply</h2><Status value={r.status} /></div>
            <p className="mb-5 text-sm">{r.customer?.email}{r.customer?.phone && `, ${r.customer.phone}`}</p>
            {can && ["submitted", "under_review", "quoted"].includes(r.status) ? (
              <form noValidate onSubmit={submit} className="space-y-5">
                {error && !error.field("quoted_price") && !error.field("staff_response") && <Notice tone="bad">{error.message}</Notice>}
                <TextField label="Price per piece" name="quoted_price" type="number" min={0} step="0.01" defaultValue={r.quoted_price ?? ""} error={error?.field("quoted_price")} />
                <TextArea label="Message to the customer" name="staff_response" maxLength={2000} defaultValue={r.staff_response} error={error?.field("staff_response")} />
                <div className="flex flex-wrap gap-2"><Button type="submit" value="quoted" disabled={review.isPending}>{r.status === "quoted" ? "Update quote" : "Send quote"}</Button>{r.status === "submitted" && <Button type="submit" value="under_review" variant="secondary" disabled={review.isPending}>Start review</Button>}<Button type="submit" value="rejected" variant="danger" disabled={review.isPending}>Reject</Button></div>
              </form>
            ) : <div className="space-y-3">{r.quoted_price && <p className="font-serif text-3xl">{money(r.quoted_total, currency)}</p>}<p className="whitespace-pre-line">{r.staff_response}</p>{r.order_id && <Link className="font-semibold underline underline-offset-4" href={`/admin/orders/${r.order_id}`}>Open order {r.order_number}</Link>}</div>}
          </Card>
        </div>
      </>
    )}</Load>
  );
}
