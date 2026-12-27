"use client";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useState, type FormEvent } from "react";
import { api, ApiError, apiPage } from "@/lib/api";
import { date, dateTime, label, money } from "@/lib/format";
import { useStore } from "@/lib/hooks";
import { METHODS } from "@/lib/status";
import type { CustomRequest, Customer, Order, Transaction } from "@/lib/types";
import { useToast } from "../providers";
import { Facts, SearchBox, Status } from "../shared";
import { Badge, Button, Card, Dialog, Load, Notice, PageHeader, SelectField, TextField } from "../ui";
import { FilterBar, ListTable, useCan, useList } from "./common";

const localNow = () => { const d = new Date(); d.setMinutes(d.getMinutes() - d.getTimezoneOffset()); return d.toISOString().slice(0, 16); };

export function RecordPayment({ order, onDone }: { order: Pick<Order, "id" | "order_number" | "balance" | "paid" | "status">; onDone: () => void }) {
  const { currency } = useStore();
  const toast = useToast();
  const [key] = useState(() => crypto.randomUUID()); // one form, one record, even if the button is pressed twice
  const [kind, setKind] = useState(order.status === "cancelled" ? "refund" : "payment");
  const save = useMutation({ mutationFn: (body: object) => api("admin/transactions", { method: "POST", body }), onSuccess: () => { toast(kind === "refund" ? "Refund recorded" : "Payment recorded"); onDone(); } });
  const error = save.error instanceof ApiError ? save.error : null;
  const submit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const v = Object.fromEntries(new FormData(event.currentTarget)) as Record<string, string>;
    save.mutate({ order_id: order.id, transaction_type: kind, amount: v.amount, payment_method: v.payment_method, reference: v.reference, paid_at: v.paid_at ? new Date(v.paid_at).toISOString() : undefined, idempotency_key: key });
  };
  return (
    <form noValidate onSubmit={submit} className="space-y-5">
      {error && !error.field("amount") && !error.field("paid_at") && <Notice tone="bad">{error.message}</Notice>}
      <p className="text-sm">{order.order_number}. Balance {money(order.balance, currency)}, paid {money(order.paid, currency)}.</p>
      <SelectField label="Type" value={kind} onChange={(e) => setKind(e.target.value)}><option value="payment">Payment</option><option value="refund">Refund</option></SelectField>
      <TextField key={kind} label="Amount" name="amount" type="number" min={0} step="0.01" defaultValue={kind === "payment" ? order.balance : order.paid} error={error?.field("amount")} />
      <SelectField label="Method" name="payment_method">{Object.entries(METHODS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</SelectField>
      <TextField label="Date and time" name="paid_at" type="datetime-local" defaultValue={localNow()} error={error?.field("paid_at")} />
      <TextField label="Receipt or reference (optional)" name="reference" maxLength={120} />
      <Button type="submit" busy={save.isPending}>Record {kind}</Button>
    </form>
  );
}

export function Transactions() {
  const { currency } = useStore();
  const can = useCan()("transactions.manage");
  const queries = useQueryClient();
  const list = useList<Transaction>("transactions", "admin/transactions");
  const [open, setOpen] = useState<Transaction | null>(null);
  const [adding, setAdding] = useState(false);
  const refresh = () => Promise.all([queries.invalidateQueries({ queryKey: ["transactions"] }), queries.invalidateQueries({ queryKey: ["admin-orders"] })]);
  return (
    <>
      <PageHeader title="Transactions" actions={can && <Button onClick={() => setAdding(true)}>Record transaction</Button>}>Payments and refunds taken in the store.</PageHeader>
      <FilterBar list={list} search="Search by record, order, customer or reference" dates selects={{ type: { label: "Type", options: ["payment", "refund"] }, method: { label: "Method", options: Object.entries(METHODS) } }} />
      <ListTable list={list} name="Transactions" empty="No transactions yet" head={["Record", "Order", "Customer", "Method", "Paid on", "Amount", ""]} row={(t) => (
        <>
          <td className="font-semibold">{t.transaction_number}</td><td><Link className="underline underline-offset-4" href={`/admin/orders/${t.order_id}`}>{t.order_number}</Link></td><td>{t.customer_name}</td><td>{METHODS[t.payment_method as keyof typeof METHODS]}</td><td>{date(t.paid_at)}</td>
          <td className="font-semibold">{t.transaction_type === "refund" && "Refund −"}{money(t.amount, currency)} {t.adjustments.length > 0 && <Badge tone="warn">{Number(t.amount) === 0 ? "Voided" : "Adjusted"}</Badge>}</td>
          <td className="text-right"><Button size="sm" variant="quiet" aria-label={`Details of ${t.transaction_number}`} onClick={() => setOpen(t)}>Details</Button></td>
        </>
      )} />
      <Dialog title={open?.transaction_number ?? ""} open={open !== null} onClose={() => setOpen(null)}>{open && <TransactionDetails row={open} can={can} onDone={() => { setOpen(null); refresh(); }} />}</Dialog>
      <Dialog title="Record a transaction" open={adding} onClose={() => setAdding(false)}><PickOrder onDone={() => { setAdding(false); refresh(); }} /></Dialog>
    </>
  );
}

function PickOrder({ onDone }: { onDone: () => void }) {
  const { currency } = useStore();
  const [search, setSearch] = useState("");
  const [order, setOrder] = useState<Order | null>(null);
  const query = useQuery({ queryKey: ["admin-orders", "pick", search], queryFn: () => apiPage<Order>("admin/orders", { params: { search, page_size: 6 } }) });
  if (order) return <><Button size="sm" variant="quiet" className="-ml-4 mb-3" onClick={() => setOrder(null)}>Choose another order</Button><RecordPayment order={order} onDone={onDone} /></>;
  return (
    <>
      <SearchBox label="Find the order by number or customer" value={search} onChange={setSearch} className="mb-4" />
      <Load query={query}>{({ data }) => data.length === 0 ? <p className="text-ink-soft">No orders match.</p> : <ul className="space-y-2">{data.map((o) => <li key={o.id}><button type="button" disabled={o.status === "pending"} onClick={() => setOrder(o)} className="flex w-full items-center justify-between gap-3 rounded-xl border border-line p-3 text-left hover:bg-beige disabled:opacity-60"><span><span className="block font-semibold">{o.order_number}</span><span className="text-sm text-ink-soft">{o.customer?.name}{o.status === "pending" && ", confirm the order first"}</span></span><span className="text-sm">{money(o.balance, currency)} due</span></button></li>)}</ul>}</Load>
    </>
  );
}

function TransactionDetails({ row, can, onDone }: { row: Transaction; can: boolean; onDone: () => void }) {
  const { currency } = useStore();
  const toast = useToast();
  const adjust = useMutation({ mutationFn: (body: object) => api(`admin/transactions/${row.id}/adjust`, { method: "POST", body }), onSuccess: () => { toast("Correction recorded"); onDone(); } });
  const error = adjust.error instanceof ApiError ? adjust.error : null;
  return (
    <>
      <Facts rows={[["Type", label(row.transaction_type)], ["Amount", money(row.amount, currency)], ["First recorded as", money(row.original_amount, currency)], ["Method", METHODS[row.payment_method as keyof typeof METHODS]], ["Paid on", dateTime(row.paid_at)], ["Reference", row.reference || "–"], ["Recorded by", row.recorded_by], ["Order", row.order_number]]} />
      {row.adjustments.length > 0 && <div className="mt-6"><h3 className="mb-2 font-semibold">Corrections</h3><ul className="space-y-3 text-sm">{row.adjustments.map((a) => <li key={a.id}>{money(a.previous_amount, currency)} to {money(a.new_amount, currency)}: {a.reason}<span className="block text-ink-soft">{a.adjusted_by}, {dateTime(a.created_at)}</span></li>)}</ul></div>}
      {can && (
        <form noValidate className="mt-7 space-y-4 border-t border-line pt-6" onSubmit={(e) => { e.preventDefault(); adjust.mutate(Object.fromEntries(new FormData(e.currentTarget))); }}>
          <h3 className="font-semibold">Correct the amount</h3>
          {error && !error.field("new_amount") && !error.field("reason") && <Notice tone="bad">{error.message}</Notice>}
          <TextField label="Right amount" name="new_amount" type="number" min={0} step="0.01" hint="Enter 0 to void this record. The first amount stays on file." error={error?.field("new_amount")} /><TextField label="Reason" name="reason" maxLength={500} error={error?.field("reason")} />
          <Button type="submit" variant="secondary" busy={adjust.isPending}>Record correction</Button>
        </form>
      )}
    </>
  );
}

// ---------- customers ----------
export function Customers() {
  const { currency } = useStore();
  const list = useList<Customer>("customers", "admin/customers");
  return (
    <>
      <PageHeader title="Customers" />
      <FilterBar list={list} search="Search by name, email or phone" />
      <ListTable list={list} name="Customers" empty="No customers yet" head={["Customer", "Phone", "Orders", "Total spent", "Last order", "Joined"]} row={(c) => (
        <><td><Link className="font-semibold underline underline-offset-4" href={`/admin/customers/${c.id}`}>{c.full_name || c.email}</Link><span className="block text-ink-soft">{c.email}</span></td><td>{c.phone || "–"}</td><td>{c.order_count}</td><td>{money(c.total_spent, currency)}</td><td>{date(c.last_order_at)}</td><td>{date(c.created_at)}</td></>
      )} />
    </>
  );
}

export function CustomerPage() {
  const { id } = useParams<{ id: string }>();
  const { currency } = useStore();
  const can = useCan();
  const query = useQuery({ queryKey: ["customers", id], queryFn: () => api<Customer>(`admin/customers/${id}`) });
  const orders = useList<Order>("admin-orders", "admin/orders", { customer: id });
  const requests = useList<CustomRequest>("admin-requests", "admin/custom-requests", { customer: id });
  return (
    <Load query={query}>{(c) => (
      <>
        <PageHeader title={c.full_name || c.email} crumbs={[{ label: "Customers", href: "/admin/customers" }]} />
        <Card className="mb-10"><Facts className="sm:grid-cols-3" rows={[["Email", c.email], ["Phone", c.phone || "–"], ["Address", c.address || "–"], ["Orders", c.order_count], ["Total spent", money(c.total_spent, currency)], ["Joined", date(c.created_at)]]} /></Card>
        <h2 className="mb-4 text-3xl">Orders</h2>
        <ListTable list={orders} name="Orders" empty="No orders yet" head={["Order", "Date", "Total", "Payment", "Status"]} row={(o) => <><td><Link className="font-semibold underline underline-offset-4" href={`/admin/orders/${o.id}`}>{o.order_number}</Link></td><td>{date(o.created_at)}</td><td>{money(o.total, currency)}</td><td><Status value={o.payment_status} /></td><td><Status value={o.status} /></td></>} />
        <h2 className="mb-4 mt-10 text-3xl">Custom requests</h2>
        <ListTable list={requests} name="Custom requests" empty="No custom requests" head={["Request", "Date", "Quote", "Status"]} row={(r) => <><td><Link className="font-semibold underline underline-offset-4" href={`/admin/custom-requests/${r.id}`}>{r.title}</Link></td><td>{date(r.created_at)}</td><td>{money(r.quoted_total, currency)}</td><td><Status value={r.status} /></td></>} />
        {can("transactions.view") && <CustomerTransactions id={id} />}
      </>
    )}</Load>
  );
}
function CustomerTransactions({ id }: { id: string }) {
  const { currency } = useStore();
  const list = useList<Transaction>("transactions", "admin/transactions", { customer: id });
  return <><h2 className="mb-4 mt-10 text-3xl">Purchase history</h2><ListTable list={list} name="Purchases" empty="No payments yet" head={["Record", "Order", "Paid on", "Method", "Amount"]} row={(t) => <><td>{t.transaction_number}</td><td>{t.order_number}</td><td>{date(t.paid_at)}</td><td>{METHODS[t.payment_method as keyof typeof METHODS]}</td><td className="font-semibold">{t.transaction_type === "refund" && "Refund −"}{money(t.amount, currency)}</td></>} /></>;
}
