"use client";
import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { apiPage } from "@/lib/api";
import { useMe } from "@/lib/hooks";
import type { CatalogProduct } from "@/lib/types";
import { ProductGrid } from "../catalog/card";
import { Photo } from "../shared";
import { ButtonLink, Skeleton } from "../ui";

const FEATURES = [
  { href: "/try-on", title: "Try it on your own photo", text: "Upload a photo or use your camera, pick a piece, and see an AI-generated preview of it on you. Only you can see your photos." },
  { href: "/skin-tone", title: "Find the colors that suit you", text: "A photo of your face in daylight is enough to estimate your undertone, suggest colors and show the clothes that match." },
  { href: "/custom-request", title: "Have it made for you", text: "Describe what you want, send your measurements, and follow your order from the first cut to pickup." },
];

export function Landing() {
  const { data: me } = useMe();
  const { data } = useQuery({ queryKey: ["catalog", "landing"], queryFn: () => apiPage<CatalogProduct>("catalog/products", { params: { featured: "true", page_size: 7 } }) });
  const [hero, side, ...rest] = data?.data ?? [];
  return (
    <>
      <div className="grid items-center gap-12 pb-20 pt-4 lg:grid-cols-[1.1fr_1fr]">
        <div>
          <h1 className="text-5xl leading-[1.05] text-balance sm:text-7xl">Clothes that suit you, before you wear them</h1>
          <p className="mt-6 max-w-xl text-lg text-ink-soft">
            Browse ready-made pieces or have one made for you. See a preview on your own photo, and find the colors that flatter your skin tone.
          </p>
          <div className="mt-8 flex flex-wrap gap-3">
            <ButtonLink size="lg" href="/catalog">Shop the collection</ButtonLink>
            <ButtonLink size="lg" variant="secondary" href={me ? "/dashboard" : "/register"}>{me ? "Go to your dashboard" : "Create an account"}</ButtonLink>
          </div>
        </div>
        {!data ? <Skeleton className="h-96 lg:h-128" /> : hero && (
          <div className="grid grid-cols-[1.5fr_1fr] items-end gap-4">
            <Link href={`/catalog/${hero.slug}`}><Photo image={hero.image} alt={hero.name} className="aspect-[3/4] rounded-(--radius-card)" /></Link>
            {side && <Link href={`/catalog/${side.slug}`}><Photo image={side.image} alt={side.name} className="aspect-[3/4] rounded-(--radius-card)" /></Link>}
          </div>
        )}
      </div>
      <ul className="grid gap-x-10 gap-y-8 border-y border-line py-14 md:grid-cols-3">{FEATURES.map((f) => (
        <li key={f.href}><h2 className="text-3xl leading-tight"><Link href={f.href} className="underline-offset-4 hover:underline">{f.title}</Link></h2><p className="mt-3 text-ink-soft">{f.text}</p></li>
      ))}</ul>
      {rest.length > 0 && <section className="mt-16"><h2 className="mb-6 text-3xl">Featured pieces</h2><ProductGrid products={rest.slice(0, 4)} /></section>}
    </>
  );
}
