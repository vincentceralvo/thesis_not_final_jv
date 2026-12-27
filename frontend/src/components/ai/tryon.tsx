"use client";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Bookmark, BookmarkCheck, Download, Trash2 } from "lucide-react";
import Link from "next/link";
import { useParams, useRouter, useSearchParams } from "next/navigation";
import { useState } from "react";
import { api, ApiError, apiDownload, apiPage } from "@/lib/api";
import { date, dateTime } from "@/lib/format";
import { useStore } from "@/lib/hooks";
import type { CatalogDetail, CatalogProduct, TryOn, TryOnLimits } from "@/lib/types";
import { ProductCard } from "../catalog/card";
import { useToast } from "../providers";
import { Photo, Progress, SearchBox, Status, Swatch } from "../shared";
import { Button, buttonClass, ButtonLink, cx, Dialog, Empty, Load, Notice, PageHeader, Pager, Skeleton } from "../ui";
import { ConsentGate, Guide, PhotoInput, type Shot } from "./photo";

const TIPS = {
  upper: "Show your upper body from the head to the hips.",
  lower: "Show your lower body from the waist to the feet.",
  overall: "Show your whole body, from the head to the feet.",
};
const STAGES: Record<string, string> = {
  queued: "Waiting for a free place", loading: "Starting the try-on model", preparing: "Preparing your photo", finding_clothing: "Finding your clothing in the photo",
  generating: "Creating your preview", checking: "Checking the result", completed: "Done", failed: "Stopped",
};
const DISCLAIMER = "This is an AI-generated preview. It does not show real measurements, fit, fabric behavior or exact color.";

export function TryOnPage() {
  const params = useSearchParams();
  const slug = params.get("product");
  const { tryon_retention_days: days } = useStore();
  const limits = useQuery({ queryKey: ["tryon-limits"], queryFn: () => api<TryOnLimits>("tryon/status") });
  return (
    <>
      <PageHeader title="Virtual try-on" actions={<ButtonLink variant="secondary" href="/try-on/history">My try-ons</ButtonLink>}>
        {limits.data?.available ? `See a garment on your own photo. You have ${limits.data.remaining} of ${limits.data.daily_limit} try-ons left today.` : "See a garment on your own photo."}
      </PageHeader>
      <ConsentGate purpose="virtual_tryon" title="Before you upload a photo" points={[
        "Your photo and the garment photo are sent to our try-on service, which runs the CatVTON model, to create one preview image.",
        "Your photos and previews are private. Our staff can't see them.",
        `Try-ons you don't save are deleted after ${days} days. You can delete any of them at once.`,
      ]}>
        {limits.data && !limits.data.available && <div className="mb-8"><Notice tone="warn">The try-on service is not running at the moment, so new previews can&apos;t be made. Please check back later.</Notice></div>}
        {slug ? <Setup key={slug} slug={slug} color={params.get("color")} limits={limits.data} /> : <PickProduct />}
      </ConsentGate>
    </>
  );
}

function PickProduct() {
  const [search, setSearch] = useState("");
  const [page, setPage] = useState(1);
  const params = { tryon: "true", search, page, page_size: 12 };
  const query = useQuery({ queryKey: ["catalog", params], queryFn: () => apiPage<CatalogProduct>("catalog/products", { params }) });
  return (
    <section>
      <div className="mb-6 flex flex-wrap items-center justify-between gap-4"><h2 className="text-3xl">Choose something to try on</h2><SearchBox label="Search clothing" value={search} onChange={(v) => { setSearch(v); setPage(1); }} className="w-full sm:w-72" /></div>
      <Load query={query}>{({ data, meta }) => data.length === 0 ? <Empty title="Nothing found">{search ? "Try another word." : "No clothing supports try-on yet."}</Empty> : (
        <>
          <ul className="grid grid-cols-2 gap-x-4 gap-y-8 sm:gap-x-6 md:grid-cols-3 xl:grid-cols-4">{data.map((p) => (
            <li key={p.id}><ProductCard product={p} /><ButtonLink size="sm" variant="secondary" className="mt-3" href={`/try-on?product=${p.slug}`} aria-label={`Try on ${p.name}`}>Try on</ButtonLink></li>
          ))}</ul>
          <Pager meta={meta} onPage={setPage} />
        </>
      )}</Load>
    </section>
  );
}

function Setup({ slug, color, limits }: { slug: string; color: string | null; limits?: TryOnLimits }) {
  const query = useQuery({ queryKey: ["product", slug], queryFn: () => api<CatalogDetail>(`catalog/products/${slug}`) });
  return (
    <Load query={query} skeleton={<div className="grid gap-8 md:grid-cols-2"><Skeleton className="aspect-[3/4]" /><Skeleton className="aspect-[3/4]" /></div>}>
      {(p) => <SetupForm product={p} color={color} limits={limits} />}
    </Load>
  );
}

function SetupForm({ product: p, color, limits }: { product: CatalogDetail; color: string | null; limits?: TryOnLimits }) {
  const router = useRouter();
  const queries = useQueryClient();
  const [shot, setShot] = useState<Shot | null>(null);
  const garments = p.images.filter((i) => i.is_garment);
  const [garmentId, setGarment] = useState((garments.find((i) => i.color_id === color) ?? garments[0])?.id);
  const garment = garments.find((i) => i.id === garmentId);
  const start = useMutation({
    mutationFn: () => {
      const body = new FormData();
      body.set("product_id", p.id);
      if (garment?.color_id) body.set("color_id", garment.color_id);
      body.set("photo", shot!.file);
      return api<TryOn>("tryon", { method: "POST", body });
    },
    onSuccess: (row) => {
      queries.setQueryData(["tryon", row.id], row);
      void queries.invalidateQueries({ queryKey: ["tryon-limits"] });
      router.push(`/try-on/${row.id}`);
    },
  });
  if (!p.tryon_type || !garment) return <Empty title="This piece can't be tried on yet" action={<ButtonLink href="/try-on">Choose another</ButtonLink>} />;
  const error = start.error instanceof ApiError ? start.error : null;
  return (
    <div className="grid items-start gap-8 md:grid-cols-2 lg:grid-cols-[1fr_1fr_19rem]">
      <section aria-labelledby="garment">
        <h2 id="garment" className="mb-4 text-2xl">1. The garment</h2>
        <Photo image={garment} alt={p.name} className="aspect-[3/4] rounded-(--radius-card)" />
        <div className="mt-3 flex flex-wrap items-center justify-between gap-3">
          <Link href={`/catalog/${p.slug}`} className="font-semibold underline-offset-4 hover:underline">{p.name}</Link>
          <Link href="/try-on" className="text-sm underline underline-offset-4">Choose another</Link>
        </div>
        {garments.length > 1 && (
          <div role="group" aria-label="Garment color" className="mt-3 flex flex-wrap gap-2">{garments.map((g) => {
            const c = p.colors.find((x) => x.id === g.color_id);
            return c && <button key={g.id} type="button" aria-label={c.name} aria-pressed={g.id === garmentId} onClick={() => setGarment(g.id)} className={cx("rounded-full p-1", g.id === garmentId && "ring-2 ring-mocha")}><Swatch color={c} size="size-8" /></button>;
          })}</div>
        )}
      </section>
      <section aria-labelledby="photo">
        <h2 id="photo" className="mb-4 text-2xl">2. Your photo</h2>
        <PhotoInput value={shot} onChange={(s) => { setShot(s); start.reset(); }} label="Add your photo" facing="environment" error={error?.field("photo")} />
      </section>
      <div className="space-y-5 md:col-span-2 lg:col-span-1 lg:pt-12">
        <Guide title="For a good result" items={[TIPS[p.tryon_type], "Stand straight and face the camera, alone in the photo.", "Use even light and a plain background.", "Wear fitted clothes, and keep your arms and hair away from them."]} />
        {error && !error.field("photo") && <Notice tone="bad">{error.message}{error.code === "already_running" && <> <Link href="/try-on/history" className="underline underline-offset-4">See it in your try-ons.</Link></>}</Notice>}
        <Button size="lg" className="w-full" disabled={!shot || !limits?.available || limits.remaining === 0} busy={start.isPending} onClick={() => start.mutate()}>{start.isPending ? "Sending your photo" : "Create preview"}</Button>
        {limits?.remaining === 0 && <p className="text-sm text-warn">You have used all your try-ons for today.</p>}
        <p className="text-sm text-ink-soft">{DISCLAIMER}</p>
      </div>
    </div>
  );
}

const running = (row?: TryOn) => row?.status === "queued" || row?.status === "processing";

export function TryOnResult() {
  const { id } = useParams<{ id: string }>();
  const query = useQuery({
    queryKey: ["tryon", id], queryFn: () => api<TryOn>(`tryon/${id}`),
    refetchInterval: (q) => (running(q.state.data) ? 3000 : false),
    staleTime: 300_000, // the signed photo links last ten minutes
  });
  return (
    <>
      <PageHeader title={query.data ? query.data.product_name : "Try-on"} crumbs={[{ label: "Try on", href: "/try-on" }, { label: "My try-ons", href: "/try-on/history" }]} />
      <Load query={query}>{(row) => running(row) ? <Waiting row={row} /> : row.status === "failed" ? <Failed row={row} /> : <Finished row={row} />}</Load>
    </>
  );
}

const Pair = ({ row }: { row: TryOn }) => (
  <div className="grid grid-cols-2 gap-4">
    <figure><Photo src={row.person_url} alt="Your photo" className="aspect-[3/4] rounded-(--radius-card)" /><figcaption className="mt-2 text-sm text-ink-soft">Your photo</figcaption></figure>
    <figure><Photo src={row.garment_url} alt={row.product_name} className="aspect-[3/4] rounded-(--radius-card)" /><figcaption className="mt-2 text-sm text-ink-soft">The garment</figcaption></figure>
  </div>
);

function Waiting({ row }: { row: TryOn }) {
  return (
    <div className="grid items-center gap-10 lg:grid-cols-2">
      <Pair row={row} />
      <div>
        <h2 className="text-3xl" aria-live="polite">{STAGES[row.stage] ?? "Working on it"}</h2>
        <div className="mt-5"><Progress value={row.progress} label="Try-on progress" /></div>
        <p className="mt-5 max-w-md text-ink-soft">This often takes a minute or two, and longer when the service has just started. You can leave this page. The result will be in My try-ons.</p>
        <DeleteButton row={row} label="Cancel and delete" />
      </div>
    </div>
  );
}

const PHOTO_ERRORS = ["no_person", "no_clothing_region", "image_too_small", "bad_shape", "unsafe_output"];

function Failed({ row }: { row: TryOn }) {
  const queries = useQueryClient();
  const retry = useMutation({ mutationFn: () => api<TryOn>(`tryon/${row.id}/retry`, { method: "POST" }), onSuccess: (r) => queries.setQueryData(["tryon", row.id], r) });
  const photo = PHOTO_ERRORS.includes(row.error?.code ?? "");
  return (
    <div className="grid items-center gap-10 lg:grid-cols-2">
      <Pair row={row} />
      <div>
        <h2 className="text-3xl">No preview was made</h2>
        <p className="mt-3 max-w-md">{row.error?.message}</p>
        {retry.error && <div className="mt-4"><Notice tone="bad">{retry.error.message}</Notice></div>}
        <div className="mt-6 flex flex-wrap gap-2">
          {!photo && <Button busy={retry.isPending} onClick={() => retry.mutate()}>Try again</Button>}
          <ButtonLink variant={photo ? "primary" : "secondary"} href={row.product ? `/try-on?product=${row.product.slug}` : "/try-on"}>Use another photo</ButtonLink>
        </div>
        <DeleteButton row={row} label="Delete this try-on" />
      </div>
    </div>
  );
}

/** Slide between the customer's own photo and the generated one. */
function Compare({ before, after }: { before: string; after: string }) {
  const [at, setAt] = useState(50);
  return (
    <div className="relative aspect-[3/4] touch-pan-y overflow-hidden rounded-(--radius-card) bg-taupe/50">
      {/* eslint-disable @next/next/no-img-element -- short-lived signed URLs */}
      <img src={after} alt="Generated preview" className="absolute inset-0 size-full object-cover" />
      <img src={before} alt="Your original photo" className="absolute inset-0 size-full object-cover" style={{ clipPath: `inset(0 ${100 - at}% 0 0)` }} />
      {/* eslint-enable @next/next/no-img-element */}
      <span aria-hidden className="absolute inset-y-0 w-0.5 bg-paper shadow" style={{ left: `${at}%` }}><span className="absolute left-1/2 top-1/2 grid size-10 -translate-1/2 place-items-center rounded-full bg-paper text-sm shadow-soft">↔</span></span>
      <span aria-hidden className="absolute left-3 top-3 rounded-full bg-ink/60 px-2.5 py-0.5 text-xs text-white">Before</span>
      <span aria-hidden className="absolute right-3 top-3 rounded-full bg-ink/60 px-2.5 py-0.5 text-xs text-white">After</span>
      <input type="range" min={0} max={100} value={at} onChange={(e) => setAt(Number(e.target.value))} aria-label="Compare before and after" className="absolute inset-0 size-full cursor-ew-resize opacity-0" />
    </div>
  );
}

function Finished({ row }: { row: TryOn }) {
  const queries = useQueryClient();
  const router = useRouter();
  const toast = useToast();
  const [view, setView] = useState<"result" | "compare">("result");
  const refresh = () => queries.invalidateQueries({ queryKey: ["tryons"] });
  const save = useMutation({
    mutationFn: () => api<TryOn>(`tryon/${row.id}/save`, { method: "POST", body: { is_saved: !row.is_saved } }),
    onSuccess: (r) => { queries.setQueryData(["tryon", row.id], r); toast(r.is_saved ? "Saved to your try-ons" : "No longer saved"); return refresh(); },
    onError: (e) => toast(e.message, "bad"),
  });
  const download = useMutation({ mutationFn: () => apiDownload(`tryon/${row.id}/download`), onError: (e) => toast(e.message, "bad") });
  const again = useMutation({
    mutationFn: () => {
      const body = new FormData();
      body.set("product_id", row.product!.id);
      body.set("previous_id", row.id);
      return api<TryOn>("tryon", { method: "POST", body });
    },
    onSuccess: (r) => { queries.setQueryData(["tryon", r.id], r); void queries.invalidateQueries({ queryKey: ["tryon-limits"] }); router.push(`/try-on/${r.id}`); },
    onError: (e) => toast(e.message, "bad"),
  });
  return (
    <div className="grid items-start gap-10 lg:grid-cols-[minmax(0,34rem)_1fr]">
      <div>
        {view === "compare" && row.person_url && row.result_url ? <Compare before={row.person_url} after={row.result_url} /> : <Photo src={row.result_url} alt={`Generated preview of you in ${row.product_name}`} className="aspect-[3/4] rounded-(--radius-card)" />}
        <div role="group" aria-label="View" className="mt-4 flex gap-2">
          {(["result", "compare"] as const).map((v) => <button key={v} type="button" aria-pressed={view === v} onClick={() => setView(v)} className={buttonClass({ size: "sm", variant: view === v ? "primary" : "secondary" })}>{v === "result" ? "Result" : "Before and after"}</button>)}
        </div>
      </div>
      <div className="space-y-7">
        <Notice>{DISCLAIMER}</Notice>
        <div className="flex flex-wrap gap-2">
          <Button busy={save.isPending} onClick={() => save.mutate()}>{row.is_saved ? <BookmarkCheck className="size-4" aria-hidden /> : <Bookmark className="size-4" aria-hidden />}{row.is_saved ? "Saved" : "Save"}</Button>
          <Button variant="secondary" busy={download.isPending} onClick={() => download.mutate()}><Download className="size-4" aria-hidden />Download</Button>
          {row.product?.available && <Button variant="secondary" busy={again.isPending} onClick={() => again.mutate()}>Generate another</Button>}
        </div>
        <div className="max-w-md"><Pair row={row} /></div>
        <div className="flex flex-wrap gap-2">
          {row.product?.available && <ButtonLink variant="secondary" href={`/catalog/${row.product.slug}`}>View garment</ButtonLink>}
          <ButtonLink variant="secondary" href="/try-on">Try something else</ButtonLink>
        </div>
        <p className="text-sm text-ink-soft">Made {dateTime(row.completed_at)}{row.inference_ms ? ` in ${Math.round(row.inference_ms / 1000)} seconds` : ""}. {row.is_saved ? "Kept until you delete it." : `Deleted on ${date(row.expires_at)} unless you save it.`}</p>
        <DeleteButton row={row} label="Delete photo and result" />
      </div>
    </div>
  );
}

function DeleteButton({ row, label }: { row: TryOn; label: string }) {
  const [open, setOpen] = useState(false);
  const queries = useQueryClient();
  const router = useRouter();
  const toast = useToast();
  const remove = useMutation({
    mutationFn: () => api(`tryon/${row.id}`, { method: "DELETE" }),
    onSuccess: async () => { toast("Try-on deleted"); await queries.invalidateQueries({ queryKey: ["tryons"] }); router.push("/try-on/history"); },
  });
  return (
    <>
      <Button variant="quiet" size="sm" className="-ml-4 mt-4" onClick={() => setOpen(true)}><Trash2 className="size-4" aria-hidden />{label}</Button>
      <Dialog title="Delete this try-on?" open={open} onClose={() => setOpen(false)}>
        <p>Your photo and the preview are deleted for good.</p>
        {remove.error && <div className="mt-4"><Notice tone="bad">{remove.error.message}</Notice></div>}
        <div className="mt-6 flex gap-2"><Button variant="danger" busy={remove.isPending} onClick={() => remove.mutate()}>Delete</Button><Button variant="quiet" onClick={() => setOpen(false)}>Keep it</Button></div>
      </Dialog>
    </>
  );
}

export function TryOnHistory() {
  const [page, setPage] = useState(1);
  const [confirm, setConfirm] = useState(false);
  const queries = useQueryClient();
  const toast = useToast();
  const query = useQuery({
    queryKey: ["tryons", page], queryFn: () => apiPage<TryOn>("tryon", { params: { page, page_size: 12 } }),
    refetchInterval: (q) => (q.state.data?.data.some(running) ? 10_000 : false),
  });
  const clear = useMutation({
    mutationFn: () => api("tryon", { method: "DELETE" }),
    onSuccess: () => { setConfirm(false); setPage(1); toast("All try-ons deleted"); return queries.invalidateQueries({ queryKey: ["tryons"] }); },
  });
  return (
    <>
      <PageHeader title="My try-ons" crumbs={[{ label: "Try on", href: "/try-on" }]} actions={<ButtonLink href="/try-on">New try-on</ButtonLink>}>Only you can see these. Try-ons you don&apos;t save are deleted automatically.</PageHeader>
      <Load query={query}>{({ data, meta }) => data.length === 0 ? <Empty title="No try-ons yet" action={<ButtonLink href="/try-on">Try something on</ButtonLink>}>Your previews will show here.</Empty> : (
        <>
          <ul className="grid grid-cols-2 gap-x-4 gap-y-8 sm:gap-x-6 md:grid-cols-3 xl:grid-cols-4">{data.map((row) => (
            <li key={row.id}>
              <Link href={`/try-on/${row.id}`} className="group block">
                <Photo src={row.result_url ?? row.person_url} alt={row.result_url ? `Preview of ${row.product_name}` : "Your photo"} className={cx("aspect-[3/4] rounded-(--radius-card)", !row.result_url && "opacity-60")} />
                <p className="mt-3 font-semibold group-hover:underline group-hover:underline-offset-4">{row.product_name}</p>
                <p className="mt-1 flex flex-wrap items-center gap-2 text-sm text-ink-soft">{date(row.created_at)}{row.status !== "completed" && <Status value={row.status} />}{row.is_saved && <BookmarkCheck className="size-4 text-mocha" aria-label="Saved" />}</p>
              </Link>
            </li>
          ))}</ul>
          <Pager meta={meta} onPage={setPage} />
          <Button variant="quiet" className="mt-10 -ml-4" onClick={() => setConfirm(true)}><Trash2 className="size-4" aria-hidden />Delete all my try-on photos</Button>
        </>
      )}</Load>
      <Dialog title="Delete all try-ons?" open={confirm} onClose={() => setConfirm(false)}>
        <p>All your uploaded photos and previews are deleted for good, including the saved ones.</p>
        {clear.error && <div className="mt-4"><Notice tone="bad">{clear.error.message}</Notice></div>}
        <div className="mt-6 flex gap-2"><Button variant="danger" busy={clear.isPending} onClick={() => clear.mutate()}>Delete all</Button><Button variant="quiet" onClick={() => setConfirm(false)}>Keep them</Button></div>
      </Dialog>
    </>
  );
}
