"use client";
import { useMe } from "@/lib/hooks";
import { ButtonLink } from "../ui";

export function Landing() {
  const { data: me } = useMe();
  return (
    <div className="grid min-h-[60vh] items-center gap-10 py-10 lg:grid-cols-[1.2fr_1fr]">
      <div>
        <h1 className="text-5xl leading-[1.05] text-balance sm:text-7xl">Clothes that suit you, before you wear them</h1>
        <p className="mt-6 max-w-xl text-lg text-ink-soft">
          Browse ready-made pieces or have one made for you. See a preview on your own photo, and find the colors that flatter your skin tone.
        </p>
        <div className="mt-8 flex flex-wrap gap-3">
          <ButtonLink size="lg" href={me ? "/dashboard" : "/register"}>{me ? "Go to your dashboard" : "Create an account"}</ButtonLink>
        </div>
      </div>
      <div aria-hidden className="grid h-80 grid-cols-5 overflow-hidden rounded-(--radius-card) lg:h-112">
        <div className="bg-taupe" /><div className="bg-beige" /><div className="bg-mocha" /><div className="bg-ivory" /><div className="bg-sand" />
      </div>
    </div>
  );
}
