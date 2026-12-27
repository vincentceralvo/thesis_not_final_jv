import Link from "next/link";

export default function AuthLayout({ children }: { children: React.ReactNode }) {
  return (
    <div className="grid min-h-dvh lg:grid-cols-[1fr_1.1fr]">
      <aside className="hidden flex-col justify-between bg-taupe p-12 lg:flex">
        <Link href="/" className="font-serif text-2xl font-semibold">Taupe Atelier</Link>
        <p className="display max-w-md text-5xl leading-tight">Ready-made or made for you, seen on you first.</p>
        <div aria-hidden className="flex h-3 w-48 overflow-hidden rounded-full">
          <span className="flex-1 bg-ivory" /><span className="flex-1 bg-beige" /><span className="flex-1 bg-sand" /><span className="flex-1 bg-mocha" />
        </div>
      </aside>
      <main className="flex items-center justify-center px-4 py-12 sm:px-8">
        <div className="w-full max-w-md">
          <Link href="/" className="mb-10 block font-serif text-2xl font-semibold lg:hidden">Taupe Atelier</Link>
          {children}
        </div>
      </main>
    </div>
  );
}
