import Link from "next/link";

export default function NotFound() {
  return (
    <main className="grid min-h-dvh place-items-center px-4 text-center">
      <div><h1 className="text-5xl">Page not found</h1><p className="mt-3 text-ink-soft">The address may have changed.</p><Link href="/" className="mt-6 inline-block font-semibold underline underline-offset-4">Go to the store</Link></div>
    </main>
  );
}
