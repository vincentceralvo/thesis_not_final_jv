"use client";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { X } from "lucide-react";
import Link from "next/link";
import { useParams, useRouter, useSearchParams } from "next/navigation";
import { useEffect, useState, type FormEvent } from "react";
import { api, ApiError, apiPage } from "@/lib/api";
import { date, dateTime, money } from "@/lib/format";
import { useStore } from "@/lib/hooks";
import type { CustomRequest } from "@/lib/types";
import { collect, type Errors } from "@/lib/validation";
import { useToast } from "../providers";
import { Facts, Photo, Status } from "../shared";
import { Button, Card, Field, inputClass, Load, Notice, PageHeader, TextArea, TextField } from "../ui";

const MEASURES = ["Chest", "Waist", "Hips", "Shoulder", "Sleeve length", "Inseam", "Height"];

export function CustomRequests() {
  const params = useSearchParams();
  const router = useRouter();
  const queries = useQueryClient();
  const toast = useToast();
  const product = params.get("product");
  const [photos, setPhotos] = useState<{ file: File; url: string }[]>([]);
  const [errors, setErrors] = useState<Errors>({});
  const list = useQuery({ queryKey: ["custom"], queryFn: () => apiPage<CustomRequest>("custom-requests") });
  useEffect(() => () => photos.forEach((p) => URL.revokeObjectURL(p.url)), []); // eslint-disable-line react-hooks/exhaustive-deps
  const send = useMutation({
    mutationFn: async (body: object) => {
      const request = await api<CustomRequest>("custom-requests", { method: "POST", body });
      const failed: string[] = [];
      for (const { file } of photos) {
        const form = new FormData();
        form.set("image", file);
        await api(`custom-requests/${request.id}/images`, { method: "POST", body: form }).catch((e: Error) => failed.push(`${file.name}: ${e.message}`));
      }
      return { request, failed };
    },
    onSuccess: ({ request, failed }) => {
      queries.invalidateQueries({ queryKey: ["custom"] });
      toast(failed.length ? `Request sent, but some photos were not added. ${failed[0]}` : "Request sent", failed.length ? "bad" : "good");
      router.push(`/custom-request/${request.id}`);
    },
  });
  const submit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const v = Object.fromEntries(new FormData(event.currentTarget)) as Record<string, string>;
    const found = collect({
      title: v.title.trim().length < 3 && "Give it a short name.", description: v.description.trim().length < 10 && "Describe it in at least 10 characters.",
      quantity: !(Number(v.quantity) >= 1) && "Enter 1 or more.",
    });
    setErrors(found);
    if (Object.keys(found).length) return;
    const measurements = Object.fromEntries(MEASURES.filter((m) => v[m]).map((m) => [m, v[m]]));
    send.mutate({ title: v.title, description: v.description, color_note: v.color_note, size_note: v.size_note, quantity: Number(v.quantity), budget: v.budget || null, needed_by: v.needed_by || null, product_id: product, measurements });
  };
  const server = send.error instanceof ApiError ? send.error : null;
  return (
    <>
      <PageHeader title="Have something made">Tell us what you have in mind. We reply with a price, and nothing is ordered until you accept it.</PageHeader>
      <div className="grid items-start gap-8 lg:grid-cols-[1.5fr_1fr]">
        <Card>
          <form noValidate onSubmit={submit} className="grid gap-5 sm:grid-cols-2">
            {server && <div className="sm:col-span-2"><Notice tone="bad">{server.message}</Notice></div>}
            {product && <p className="text-sm sm:col-span-2">Based on <strong>{params.get("name")}</strong></p>}
            <TextField wrap="sm:col-span-2" label="What would you like?" name="title" maxLength={160} placeholder="For example, a linen barong for a wedding" error={errors.title ?? server?.field("title")} />
            <TextArea wrap="sm:col-span-2" label="Describe it" name="description" rows={5} maxLength={4000} hint="Fabric, cut, details and the occasion all help." error={errors.description ?? server?.field("description")} />
            <TextField label="Color" name="color_note" maxLength={200} /><TextField label="Size you usually wear" name="size_note" maxLength={200} />
            <TextField label="Quantity" name="quantity" type="number" min={1} max={1000} defaultValue={1} error={errors.quantity ?? server?.field("quantity")} />
            <TextField label="Budget per piece (optional)" name="budget" type="number" min={0} step="0.01" error={server?.field("budget")} />
            <TextField label="Needed by (optional)" name="needed_by" type="date" error={server?.field("needed_by")} />
            <fieldset className="sm:col-span-2">
              <legend className="mb-1 font-semibold">Measurements in centimeters (optional)</legend>
              <p className="mb-4 text-sm text-ink-soft">We can also take these in the store.</p>
              <div className="grid grid-cols-2 gap-4 sm:grid-cols-4">{MEASURES.map((m) => <TextField key={m} label={m} name={m} type="number" min={1} max={400} step="0.1" />)}</div>
              {server?.details.measurements !== undefined && <p role="alert" className="mt-2 text-sm text-bad">Check the measurements. Use numbers from 1 to 400.</p>}
            </fieldset>
            <Field className="sm:col-span-2" label="Reference photos (optional, up to 5)">{(p) => (
              <>
                <input {...p} type="file" multiple accept="image/jpeg,image/png,image/webp" className={inputClass} disabled={photos.length >= 5}
                  onChange={(e) => { setPhotos([...photos, ...Array.from(e.target.files ?? []).map((file) => ({ file, url: URL.createObjectURL(file) }))].slice(0, 5)); e.target.value = ""; }} />
                {photos.length > 0 && <ul className="mt-3 flex flex-wrap gap-3">{photos.map((x) => <li key={x.url} className="relative"><Photo src={x.url} alt={x.file.name} className="h-28 w-21 rounded-lg" /><button type="button" aria-label={`Remove ${x.file.name}`} onClick={() => { URL.revokeObjectURL(x.url); setPhotos(photos.filter((y) => y !== x)); }} className="absolute -right-2 -top-2 rounded-full bg-ink p-1 text-ivory"><X className="size-3.5" aria-hidden /></button></li>)}</ul>}
              </>
            )}</Field>
            <div className="sm:col-span-2"><Button type="submit" size="lg" busy={send.isPending}>Send request</Button></div>
          </form>
        </Card>
        <section>
          <h2 className="mb-4 text-3xl">Your requests</h2>
          <Load query={list}>{({ data }) => data.length === 0 ? <p className="text-ink-soft">Requests you send will be listed here.</p> : (
            <ul className="space-y-3">{data.map((r) => <li key={r.id}><Link href={`/custom-request/${r.id}`} className="flex items-center justify-between gap-3 rounded-(--radius-card) border border-line bg-beige/60 p-4 hover:bg-beige"><span className="min-w-0"><span className="block truncate font-semibold">{r.title}</span><span className="text-sm text-ink-soft">{date(r.created_at)}</span></span><Status value={r.status} /></Link></li>)}</ul>
          )}</Load>
        </section>
      </div>
    </>
  );
}

export function CustomRequestPage() {
  const { id } = useParams<{ id: string }>();
  const { currency } = useStore();
  const toast = useToast();
  const router = useRouter();
  const queries = useQueryClient();
  const query = useQuery({ queryKey: ["custom", id], queryFn: () => api<CustomRequest>(`custom-requests/${id}`) });
  const act = useMutation({
    mutationFn: (action: "accept" | "cancel") => api<CustomRequest>(`custom-requests/${id}/${action}`, { method: "POST" }),
    onSuccess: (r) => { queries.invalidateQueries({ queryKey: ["custom"] }); queries.invalidateQueries({ queryKey: ["orders"] }); toast(r.order_id ? "Quote accepted. Your order is in." : "Request cancelled"); if (r.order_id) router.push(`/orders/${r.order_id}`); },
    onError: (e) => toast(e.message, "bad"),
  });
  return (
    <Load query={query}>{(r) => (
      <>
        <PageHeader title={r.title} crumbs={[{ label: "Custom requests", href: "/custom-request" }]} actions={["submitted", "under_review", "quoted"].includes(r.status) && <Button variant="danger" disabled={act.isPending} onClick={() => act.mutate("cancel")}>Cancel request</Button>}>Sent {dateTime(r.created_at)}</PageHeader>
        <div className="grid items-start gap-6 lg:grid-cols-[1.4fr_1fr]">
          <RequestDetails request={r} />
          <Card>
            <div className="mb-4 flex items-center justify-between"><h2 className="text-2xl">Reply</h2><Status value={r.status} /></div>
            {r.quoted_price && <p className="font-serif text-4xl">{money(r.quoted_total, currency)}</p>}
            {r.quoted_price && r.quantity > 1 && <p className="text-sm text-ink-soft">{r.quantity} pieces at {money(r.quoted_price, currency)} each</p>}
            <p className="mt-3 whitespace-pre-line">{r.staff_response || (["submitted", "under_review"].includes(r.status) ? "We are looking at your request and will reply here." : "")}</p>
            {r.status === "quoted" && <Button className="mt-6 w-full" busy={act.isPending} onClick={() => act.mutate("accept")}>Accept and order</Button>}
            {r.order_id && <Link className="mt-4 inline-block font-semibold underline underline-offset-4" href={`/orders/${r.order_id}`}>Track order {r.order_number}</Link>}
          </Card>
        </div>
      </>
    )}</Load>
  );
}

export function RequestDetails({ request: r }: { request: CustomRequest }) {
  const { currency } = useStore();
  const rows: [string, React.ReactNode][] = [["Quantity", r.quantity], ["Color", r.color_note || "–"], ["Usual size", r.size_note || "–"], ["Budget per piece", r.budget ? money(r.budget, currency) : "–"], ["Needed by", date(r.needed_by)]];
  if (r.product_name) rows.unshift(["Based on", r.product_name]);
  return (
    <Card className="space-y-6">
      <p className="whitespace-pre-line leading-relaxed">{r.description}</p>
      <Facts rows={rows} />
      {Object.keys(r.measurements).length > 0 && <div><h3 className="mb-3 font-semibold">Measurements (cm)</h3><Facts className="grid-cols-2 sm:grid-cols-4" rows={Object.entries(r.measurements)} /></div>}
      {r.images.length > 0 && <div><h3 className="mb-3 font-semibold">Reference photos</h3><ul className="flex flex-wrap gap-3">{r.images.map((i, n) => <li key={i.id}><a href={i.url} target="_blank" rel="noreferrer"><Photo src={i.url} alt={`Reference photo ${n + 1}`} className="h-44 w-33 rounded-xl" /></a></li>)}</ul></div>}
    </Card>
  );
}
