"use client";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Bookmark, BookmarkCheck, Trash2 } from "lucide-react";
import { useRouter, useSearchParams } from "next/navigation";
import { useState, type FormEvent } from "react";
import { api, ApiError, apiPage } from "@/lib/api";
import { date, label } from "@/lib/format";
import type { Analysis, MatchedProduct, Palette, RecommendedColor, Undertone } from "@/lib/types";
import { GridSkeleton, ProductGrid } from "../catalog/card";
import { useToast } from "../providers";
import { Swatch } from "../shared";
import { Button, buttonClass, ButtonLink, Card, cx, Dialog, Empty, Load, Notice, PageHeader, Pager, TextField } from "../ui";
import { ConsentGate, Guide, PhotoInput, type Shot } from "./photo";

const ABOUT: Record<Undertone, string> = {
  warm: "Your skin leans toward yellow and golden tones.",
  cool: "Your skin leans toward pink and rosy tones.",
  neutral: "Your skin sits between warm and cool.",
};
const certainty = (value: number) => (value >= 0.75 ? "High" : value >= 0.5 ? "Medium" : "Low");

export function SkinTonePage() {
  const router = useRouter();
  const queries = useQueryClient();
  const [shot, setShot] = useState<Shot | null>(null);
  const analyze = useMutation({
    mutationFn: () => {
      const body = new FormData();
      body.set("photo", shot!.file);
      return api<Analysis>("skin-tone", { method: "POST", body });
    },
    onSuccess: async (row) => { await queries.invalidateQueries({ queryKey: ["analyses"] }); router.push(`/recommendations?analysis=${row.id}`); },
  });
  const error = analyze.error instanceof ApiError ? analyze.error : null;
  return (
    <>
      <PageHeader title="Find your colors" actions={<ButtonLink variant="secondary" href="/recommendations">My results</ButtonLink>}>We measure the skin color in a photo of your face and suggest clothing colors that suit it.</PageHeader>
      <ConsentGate purpose="skin_tone_analysis" title="Before you use a photo of your face" points={[
        "Your photo is used once, to measure the color of your cheeks and forehead. It is not stored.",
        "We keep the measured color, your undertone and the suggested colors in your account. Our staff can't see them.",
        "This is styling advice. It is not used to identify you, and it is not a medical assessment.",
      ]}>
        <div className="grid items-start gap-8 md:grid-cols-[minmax(0,26rem)_1fr]">
          <PhotoInput value={shot} onChange={(s) => { setShot(s); analyze.reset(); }} label="Add a photo of your face" facing="user" error={error?.field("photo")} />
          <div className="max-w-md space-y-5">
            <Guide title="For an accurate result" items={["Stand facing a window in daylight, without flash or colored lamps.", "Look straight at the camera, close enough to fill most of the picture.", "Take off your glasses, and move your hair away from your face.", "Wear little or no makeup.", "Turn off beauty filters."]} />
            {error && !error.field("photo") && <Notice tone="bad">{error.message}</Notice>}
            <Button size="lg" disabled={!shot} busy={analyze.isPending} onClick={() => analyze.mutate()}>{analyze.isPending ? "Measuring" : "Find my colors"}</Button>
          </div>
        </div>
      </ConsentGate>
    </>
  );
}

export function Recommendations() {
  const router = useRouter();
  const id = useSearchParams().get("analysis");
  const list = useQuery({ queryKey: ["analyses"], queryFn: () => apiPage<Analysis>("skin-tone", { params: { page_size: 50 } }) });
  return (
    <>
      <PageHeader title="Your color recommendations" actions={<ButtonLink href="/skin-tone">New analysis</ButtonLink>} />
      <Load query={list}>{({ data }) => {
        const row = data.find((a) => a.id === id) ?? data[0];
        if (!row) return <Empty title="No analysis yet" action={<ButtonLink href="/skin-tone">Find my colors</ButtonLink>}>Take a photo in daylight, and your colors will show here.</Empty>;
        return (
          <>
            {data.length > 1 && (
              <nav aria-label="Your analyses" className="mb-8 flex gap-2 overflow-x-auto p-1">
                {data.map((a) => (
                  <button key={a.id} type="button" aria-pressed={a.id === row.id} onClick={() => router.replace(`/recommendations?analysis=${a.id}`, { scroll: false })}
                    className={cx("flex min-h-11 shrink-0 items-center gap-2 rounded-full border px-4 text-sm", a.id === row.id ? "border-mocha bg-beige font-semibold" : "border-taupe hover:bg-beige")}>
                    <Swatch color={{ name: "", hex: a.skin_hex }} size="size-4" />{date(a.created_at)}{a.is_saved && <BookmarkCheck className="size-4 text-mocha" aria-label="Saved" />}
                  </button>
                ))}
              </nav>
            )}
            <Result key={row.id} row={row} />
          </>
        );
      }}</Load>
      <Palettes />
    </>
  );
}

function Result({ row }: { row: Analysis }) {
  const queries = useQueryClient();
  const router = useRouter();
  const toast = useToast();
  const [open, setOpen] = useState<"palette" | "delete" | null>(null);
  const refresh = () => Promise.all([queries.invalidateQueries({ queryKey: ["analyses"] }), queries.invalidateQueries({ queryKey: ["matches", row.id] })]);
  const change = useMutation({
    mutationFn: (body: Partial<Pick<Analysis, "is_saved" | "undertone_override">>) => api<Analysis>(`skin-tone/${row.id}`, { method: "PATCH", body }),
    onSuccess: refresh, onError: (e) => toast(e.message, "bad"),
  });
  const remove = useMutation({
    mutationFn: () => api(`skin-tone/${row.id}`, { method: "DELETE" }),
    onSuccess: async () => { toast("Analysis deleted"); router.replace("/recommendations"); await refresh(); },
  });
  return (
    <>
      <Card className="grid gap-8 lg:grid-cols-[auto_1fr_18rem]">
        <div className="size-28 rounded-full border-4 border-paper shadow-soft sm:size-36" style={{ backgroundColor: row.skin_hex }} role="img" aria-label={`Measured skin color ${row.skin_hex}`} />
        <div>
          <h2 className="text-3xl">{label(row.undertone)} undertone</h2>
          <p className="mt-1">{ABOUT[row.undertone]}</p>
          <p className="mt-3 text-sm text-ink-soft">
            {row.undertone_override ? `You chose this. We measured ${row.estimated_undertone}.` : `Certainty: ${certainty(row.confidence)}.`} Skin depth: {row.depth}. Measured color: <span className="font-mono">{row.skin_hex}</span>
          </p>
          {row.warnings.map((w) => <p key={w} className="mt-3 text-sm text-warn">{w}</p>)}
          <details className="mt-4 text-sm">
            <summary className="cursor-pointer font-semibold">How this was measured</summary>
            <p className="mt-2 max-w-prose text-ink-soft">
              We took the middle color of your cheeks and forehead, after leaving out shine and shadow. Its hue angle is {row.measurements.hue_angle.toFixed(1)}°. Below {row.measurements.limits.cool_below}° we call it cool, above {row.measurements.limits.warm_above}° warm, and neutral in between.
              The depth comes from the typology angle, {row.measurements.ita.toFixed(1)}°. These limits are a working rule for ordinary photos, and the light in your photo affects them.
            </p>
          </details>
        </div>
        <div className="space-y-5">
          <fieldset disabled={change.isPending}>
            <legend className="mb-2 text-sm font-semibold">Not right? Choose your undertone</legend>
            <div className="flex flex-wrap gap-2">{(["warm", "neutral", "cool"] as const).map((u) => (
              <button key={u} type="button" aria-pressed={row.undertone === u} onClick={() => row.undertone !== u && change.mutate({ undertone_override: u === row.estimated_undertone ? null : u })} className={buttonClass({ size: "sm", variant: row.undertone === u ? "primary" : "secondary" })}>{label(u)}</button>
            ))}</div>
          </fieldset>
          <div className="flex flex-wrap gap-2">
            <Button size="sm" variant="secondary" busy={change.isPending} onClick={() => change.mutate({ is_saved: !row.is_saved })}>{row.is_saved ? <BookmarkCheck className="size-4" aria-hidden /> : <Bookmark className="size-4" aria-hidden />}{row.is_saved ? "Saved" : "Save analysis"}</Button>
            <Button size="sm" variant="quiet" onClick={() => setOpen("delete")}><Trash2 className="size-4" aria-hidden />Delete</Button>
          </div>
        </div>
      </Card>
      <section className="mt-14">
        <div className="mb-6 flex flex-wrap items-end justify-between gap-4"><h2 className="text-3xl">Colors that suit you</h2><Button size="sm" variant="secondary" onClick={() => setOpen("palette")}>Save as a palette</Button></div>
        <Colors colors={row.recommended} />
      </section>
      <Matches row={row} />
      <Advice row={row} />
      <section className="mt-14">
        <h2 className="mb-1 text-3xl">Alternatives</h2>
        <p className="mb-6 text-ink-soft">These score a little lower, and still work well as accents or basics.</p>
        <Colors colors={row.alternatives} />
      </section>
      <Dialog title="Save this palette" open={open === "palette"} onClose={() => setOpen(null)}><SavePalette row={row} onDone={() => setOpen(null)} /></Dialog>
      <Dialog title="Delete this analysis?" open={open === "delete"} onClose={() => setOpen(null)}>
        <p>The measurement and its colors are deleted for good. Palettes you saved stay.</p>
        {remove.error && <div className="mt-4"><Notice tone="bad">{remove.error.message}</Notice></div>}
        <div className="mt-6 flex gap-2"><Button variant="danger" busy={remove.isPending} onClick={() => remove.mutate()}>Delete</Button><Button variant="quiet" onClick={() => setOpen(null)}>Keep it</Button></div>
      </Dialog>
    </>
  );
}

const Colors = ({ colors }: { colors: RecommendedColor[] }) => (
  <ul className="grid gap-x-6 gap-y-8 sm:grid-cols-2 lg:grid-cols-4">{colors.map((c) => (
    <li key={c.hex}>
      <div className="h-28 rounded-(--radius-card) border border-ink/10" style={{ backgroundColor: c.hex }} />
      <p className="mt-3 flex items-baseline justify-between gap-3"><span className="font-semibold">{c.name}</span><span className="font-mono text-sm text-ink-soft">{c.hex}</span></p>
      <p className="mt-1 text-sm text-ink-soft">{c.explanation}</p>
    </li>
  ))}</ul>
);

function Matches({ row }: { row: Analysis }) {
  const [page, setPage] = useState(1);
  const products = useQuery({ queryKey: ["matches", row.id, "products", page], queryFn: () => apiPage<MatchedProduct>(`skin-tone/${row.id}/products`, { params: { page, page_size: 8 } }) });
  const colors = useQuery({ queryKey: ["matches", row.id, "colors"], queryFn: () => api<{ id: string }[]>(`skin-tone/${row.id}/catalog-colors`) });
  return (
    <section className="mt-14">
      <div className="mb-6 flex flex-wrap items-end justify-between gap-4">
        <h2 className="text-3xl">In your colors now</h2>
        {colors.data && colors.data.length > 0 && <ButtonLink size="sm" variant="secondary" href={`/catalog?colors=${colors.data.map((c) => c.id).join(",")}`}>Filter the shop by my colors</ButtonLink>}
      </div>
      <Load query={products} skeleton={<GridSkeleton />}>{({ data, meta }) => data.length === 0 ? <Empty title="Nothing in these colors right now" action={<ButtonLink href="/catalog">Browse all clothing</ButtonLink>}>New pieces that match will show here.</Empty> : (
        <>
          <ProductGrid products={data} note={(p) => p.matches.map((m) => (m.color === m.recommended ? m.color : `${m.color}, close to ${m.recommended}`)).join(" · ")} />
          <Pager meta={meta} onPage={setPage} />
        </>
      )}</Load>
    </section>
  );
}

function Advice({ row }: { row: Analysis }) {
  const queries = useQueryClient();
  const ask = useMutation({ mutationFn: () => api<Analysis>(`skin-tone/${row.id}/advice`, { method: "POST" }), onSuccess: () => queries.invalidateQueries({ queryKey: ["analyses"] }) });
  return (
    <Card className="mt-14">
      <h2 className="text-2xl">Styling ideas</h2>
      {row.styling_advice ? (
        <><p className="mt-3 max-w-prose whitespace-pre-line leading-relaxed">{row.styling_advice.text}</p><p className="mt-4 text-sm text-ink-soft">Written by AI from your undertone, the colors above and matching products.</p></>
      ) : (
        <>
          <p className="mt-2 max-w-prose text-ink-soft">Get a short note on how to combine these colors. We send OpenAI only your undertone, skin depth, and the color and product names.</p>
          {ask.error && <div className="mt-4"><Notice tone="warn">{ask.error.message}</Notice></div>}
          <Button className="mt-4" variant="secondary" busy={ask.isPending} onClick={() => ask.mutate()}>Write styling ideas</Button>
        </>
      )}
    </Card>
  );
}

function SavePalette({ row, onDone }: { row: Analysis; onDone: () => void }) {
  const queries = useQueryClient();
  const toast = useToast();
  const save = useMutation({
    mutationFn: (name: string) => api<Palette>("palettes", { method: "POST", body: { analysis_id: row.id, name } }),
    onSuccess: async () => { toast("Palette saved"); await queries.invalidateQueries({ queryKey: ["palettes"] }); onDone(); },
  });
  const submit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    save.mutate(String(new FormData(event.currentTarget).get("name")).trim());
  };
  const error = save.error instanceof ApiError ? save.error : null;
  return (
    <form onSubmit={submit} noValidate className="space-y-5">
      <TextField label="Palette name" name="name" maxLength={80} defaultValue={`My ${row.undertone} colors`} error={error?.field("name") ?? error?.message} />
      <Button type="submit" busy={save.isPending}>Save palette</Button>
    </form>
  );
}

function Palettes() {
  const queries = useQueryClient();
  const toast = useToast();
  const query = useQuery({ queryKey: ["palettes"], queryFn: () => api<Palette[]>("palettes") });
  const remove = useMutation({
    mutationFn: (id: string) => api(`palettes/${id}`, { method: "DELETE" }),
    onSuccess: () => { toast("Palette deleted"); return queries.invalidateQueries({ queryKey: ["palettes"] }); }, onError: (e) => toast(e.message, "bad"),
  });
  if (!query.data?.length) return null;
  return (
    <section className="mt-14">
      <h2 className="mb-6 text-3xl">Saved palettes</h2>
      <ul className="grid gap-4 md:grid-cols-2">{query.data.map((p) => (
        <li key={p.id}><Card>
          <div className="flex items-start justify-between gap-3">
            <div><p className="font-semibold">{p.name}</p><p className="text-sm text-ink-soft">{label(p.undertone)}, saved {date(p.created_at)}</p></div>
            <Button size="sm" variant="quiet" aria-label={`Delete palette ${p.name}`} onClick={() => remove.mutate(p.id)}><Trash2 className="size-4" aria-hidden /></Button>
          </div>
          <div className="mt-4 flex h-12 overflow-hidden rounded-lg">{p.colors.map((c) => <div key={c.hex} title={`${c.name} ${c.hex}`} className="flex-1" style={{ backgroundColor: c.hex }} />)}</div>
        </Card></li>
      ))}</ul>
    </section>
  );
}

/** Dashboard section: the latest recommended colors and what matches them. */
export function MyColors() {
  const list = useQuery({ queryKey: ["analyses"], queryFn: () => apiPage<Analysis>("skin-tone", { params: { page_size: 50 } }) });
  const row = list.data?.data[0];
  const products = useQuery({ queryKey: ["matches", row?.id, "dashboard"], queryFn: () => apiPage<MatchedProduct>(`skin-tone/${row!.id}/products`, { params: { page_size: 4 } }), enabled: Boolean(row) });
  if (!row) return null;
  return (
    <section className="mt-16">
      <div className="mb-6 flex items-end justify-between gap-4"><h2 className="text-3xl">Your colors</h2><ButtonLink variant="quiet" size="sm" className="underline underline-offset-4" href="/recommendations">See all</ButtonLink></div>
      <ul className="mb-10 grid grid-cols-4 gap-3 sm:grid-cols-8">{row.recommended.map((c) => <li key={c.hex}><div className="aspect-square rounded-xl border border-ink/10" style={{ backgroundColor: c.hex }} /><p className="mt-1.5 text-sm">{c.name}</p></li>)}</ul>
      {products.data && products.data.data.length > 0 && <><h3 className="mb-5 font-serif text-2xl">Recommended for you</h3><ProductGrid products={products.data.data} /></>}
    </section>
  );
}
