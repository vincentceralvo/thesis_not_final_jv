"use client";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useRef, useState } from "react";
import { api, ApiError } from "@/lib/api";
import { bag, useBag } from "@/lib/bag";
import { money } from "@/lib/format";
import { useMe, useStore } from "@/lib/hooks";
import type { OrderDetail } from "@/lib/types";
import { Quantity } from "../catalog/product";
import { Photo } from "../shared";
import { useToast } from "../providers";
import { Button, ButtonLink, Card, Empty, Notice, PageHeader, TextArea } from "../ui";

export function Bag() {
  const items = useBag();
  const { currency } = useStore();
  const { data: me } = useMe();
  const router = useRouter();
  const toast = useToast();
  const queries = useQueryClient();
  const [note, setNote] = useState("");
  const key = useRef<{ bag: string; id: string } | null>(null);
  const place = useMutation({
    mutationFn: () => {
      // Same bag, same key: a retry after a lost connection can't create a second order.
      const lines = items.map(({ variant_id, quantity }) => ({ variant_id, quantity }));
      const text = JSON.stringify([lines, note]);
      if (key.current?.bag !== text) key.current = { bag: text, id: crypto.randomUUID() };
      return api<OrderDetail>("orders", { method: "POST", body: { items: lines, customer_note: note, idempotency_key: key.current.id } });
    },
    onSuccess: (order) => { bag.clear(); queries.invalidateQueries({ queryKey: ["orders"] }); toast("Order submitted"); router.push(`/orders/${order.id}`); },
  });
  const failed = place.error instanceof ApiError ? String(place.error.details.variant_id ?? "") : "";
  const total = items.reduce((sum, i) => sum + Number(i.price) * i.quantity, 0);
  if (!items.length && !place.isSuccess)
    return <><PageHeader title="Your bag" /><Empty title="Your bag is empty" action={<ButtonLink href="/catalog">Browse clothing</ButtonLink>} /></>;
  return (
    <>
      <PageHeader title="Review your order">Check sizes, colors and quantities before you submit.</PageHeader>
      <div className="grid items-start gap-8 lg:grid-cols-[1fr_22rem]">
        <ul className="divide-y divide-line">
          {items.map((i) => (
            <li key={i.variant_id} className="flex gap-4 py-6 first:pt-0">
              <Photo src={i.image} alt="" className="h-36 w-27 shrink-0 rounded-xl" />
              <div className="flex min-w-0 flex-1 flex-col justify-between gap-3">
                <div className="flex justify-between gap-4">
                  <div><Link href={`/catalog/${i.slug}`} className="font-semibold hover:underline">{i.name}</Link><p className="text-sm text-ink-soft">{i.color}, {i.size}{i.made && ", made to order"}</p></div>
                  <p>{money(Number(i.price) * i.quantity, currency)}</p>
                </div>
                {failed === i.variant_id && <p className="text-sm text-bad">{place.error?.message}</p>}
                <div className="flex flex-wrap items-center gap-3"><Quantity name={i.name} value={i.quantity} max={i.max} onChange={(n) => bag.setQuantity(i.variant_id, n)} /><Button variant="quiet" size="sm" aria-label={`Remove ${i.name}`} onClick={() => bag.remove(i.variant_id)}>Remove</Button></div>
              </div>
            </li>
          ))}
        </ul>
        <Card className="lg:sticky lg:top-24">
          <div className="flex items-baseline justify-between"><span className="font-semibold">Total</span><span className="font-serif text-3xl">{money(total, currency)}</span></div>
          <p className="mt-3 text-sm text-ink-soft">You pay the store directly, in person. We review each order and confirm it here.</p>
          <TextArea wrap="mt-5" label="Note for the store (optional)" rows={3} maxLength={1000} value={note} onChange={(e) => setNote(e.target.value)} />
          {me && !me.phone && <p className="mt-4 text-sm text-ink-soft"><Link href="/profile" className="font-semibold text-ink underline underline-offset-4">Add a phone number</Link> so we can reach you.</p>}
          {place.error && <div className="mt-4"><Notice tone="bad">{place.error.message}</Notice></div>}
          <Button size="lg" className="mt-6 w-full" busy={place.isPending} disabled={!items.length} onClick={() => place.mutate()}>Submit order</Button>
        </Card>
      </div>
    </>
  );
}
