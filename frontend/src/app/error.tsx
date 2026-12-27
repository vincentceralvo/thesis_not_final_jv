"use client";
import { Button } from "@/components/ui";

export default function ErrorPage({ reset }: { error: Error; reset: () => void }) {
  return (
    <main className="grid min-h-dvh place-items-center px-4 text-center">
      <div><h1 className="text-5xl">Something went wrong</h1><p className="mt-3 text-ink-soft">Try again. If it keeps happening, contact the store.</p><Button className="mt-6" onClick={reset}>Try again</Button></div>
    </main>
  );
}
