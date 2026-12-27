"use client";
import Link from "next/link";
import { ChevronLeft, ChevronRight, LoaderCircle, X } from "lucide-react";
import { useEffect, useId, useRef, type ComponentProps, type ReactNode } from "react";
import type { Meta } from "@/lib/api";

export const cx = (...parts: (string | false | null | undefined)[]) => parts.filter(Boolean).join(" ");

const BUTTON = {
  primary: "bg-mocha text-white hover:bg-mocha-dark",
  secondary: "border border-mocha/50 text-ink hover:bg-beige",
  quiet: "text-ink-soft hover:bg-beige hover:text-ink",
  danger: "border border-bad/40 text-bad hover:bg-bad/10",
};
type ButtonLook = { variant?: keyof typeof BUTTON; size?: "sm" | "md" | "lg" };
export const buttonClass = ({ variant = "primary", size = "md" }: ButtonLook = {}, extra?: string) =>
  cx("inline-flex items-center justify-center gap-2 rounded-full font-semibold transition-colors disabled:cursor-not-allowed disabled:opacity-55",
    size === "sm" ? "min-h-9 px-4 text-sm" : size === "lg" ? "min-h-13 px-8 text-base" : "min-h-11 px-6 text-[0.95rem]", BUTTON[variant], extra);

export function Button({ variant, size, busy, className, children, disabled, type = "button", ...rest }: ComponentProps<"button"> & ButtonLook & { busy?: boolean }) {
  return (
    <button type={type} disabled={disabled || busy} aria-busy={busy} className={buttonClass({ variant, size }, className)} {...rest}>
      {busy && <LoaderCircle className="size-4 animate-spin" aria-hidden />}
      {children}
    </button>
  );
}
export function ButtonLink({ variant, size, className, ...rest }: ComponentProps<typeof Link> & ButtonLook) {
  return <Link className={buttonClass({ variant, size }, className as string)} {...rest} />;
}

export const inputClass =
  "w-full min-h-11 rounded-xl border border-taupe bg-paper px-3.5 py-2.5 text-[0.95rem] text-ink placeholder:text-ink-soft/70 focus:border-mocha focus:outline-2 focus:outline-mocha/40 aria-invalid:border-bad disabled:opacity-60";

export function Field({ label, error, hint, children, className }: {
  label: string; error?: string; hint?: string; className?: string;
  children: (props: { id: string; "aria-invalid"?: true; "aria-describedby"?: string }) => ReactNode;
}) {
  const id = useId();
  const note = error ?? hint;
  return (
    <div className={className}>
      <label htmlFor={id} className="mb-1.5 block text-sm font-semibold">{label}</label>
      {children({ id, "aria-invalid": error ? true : undefined, "aria-describedby": note ? `${id}-note` : undefined })}
      {note && <p id={`${id}-note`} className={cx("mt-1.5 text-sm", error ? "text-bad" : "text-ink-soft")}>{note}</p>}
    </div>
  );
}
type FieldProps = { label: string; error?: string; hint?: string; wrap?: string };
export const TextField = ({ label, error, hint, wrap, className, ...rest }: ComponentProps<"input"> & FieldProps) => (
  <Field label={label} error={error} hint={hint} className={wrap}>{(p) => <input className={cx(inputClass, className)} {...rest} {...p} />}</Field>
);
export const TextArea = ({ label, error, hint, wrap, className, ...rest }: ComponentProps<"textarea"> & FieldProps) => (
  <Field label={label} error={error} hint={hint} className={wrap}>{(p) => <textarea rows={4} className={cx(inputClass, className)} {...rest} {...p} />}</Field>
);
export const SelectField = ({ label, error, hint, wrap, className, ...rest }: ComponentProps<"select"> & FieldProps) => (
  <Field label={label} error={error} hint={hint} className={wrap}>{(p) => <select className={cx(inputClass, className)} {...rest} {...p} />}</Field>
);
export const Check = ({ label, className, ...rest }: Omit<ComponentProps<"input">, "type"> & { label: ReactNode }) => (
  <label className={cx("flex cursor-pointer items-start gap-3 text-[0.95rem]", className)}>
    <input type="checkbox" className="mt-0.5 size-5 shrink-0 accent-mocha-dark" {...rest} />
    <span>{label}</span>
  </label>
);

export const Card = ({ className, ...rest }: ComponentProps<"section">) => (
  <section className={cx("rounded-(--radius-card) border border-line bg-beige/60 p-5 sm:p-6", className)} {...rest} />
);

const TONES = { neutral: "bg-taupe/60 text-ink", good: "bg-good/12 text-good", warn: "bg-sand/35 text-warn", bad: "bg-bad/10 text-bad" };
export type Tone = keyof typeof TONES;
export const Badge = ({ tone = "neutral", children }: { tone?: Tone; children: ReactNode }) => (
  <span className={cx("inline-flex items-center whitespace-nowrap rounded-full px-2.5 py-0.5 text-xs font-semibold", TONES[tone])}>{children}</span>
);

export const Notice = ({ tone = "neutral", children }: { tone?: Tone; children: ReactNode }) => (
  <div role={tone === "bad" ? "alert" : "status"} className={cx("rounded-xl px-4 py-3 text-sm leading-relaxed", TONES[tone])}>{children}</div>
);

export const Skeleton = ({ className }: { className?: string }) => <div aria-hidden className={cx("animate-pulse rounded-xl bg-taupe/40", className)} />;

export function Empty({ title, children, action }: { title: string; children?: ReactNode; action?: ReactNode }) {
  return (
    <div className="rounded-(--radius-card) border border-dashed border-taupe px-6 py-14 text-center">
      <p className="font-serif text-2xl">{title}</p>
      {children && <p className="mx-auto mt-2 max-w-md text-ink-soft">{children}</p>}
      {action && <div className="mt-6">{action}</div>}
    </div>
  );
}

/** Shows loading, error and ready states for a query in one consistent way. */
export function Load<T>({ query, children, skeleton }: {
  query: { data: T | undefined; error: Error | null; isPending: boolean; refetch: () => unknown };
  children: (data: T) => ReactNode; skeleton?: ReactNode;
}) {
  if (query.data !== undefined) return <>{children(query.data)}</>;
  if (query.error)
    return (
      <div role="alert" className="rounded-(--radius-card) border border-bad/30 px-6 py-10 text-center">
        <p className="font-semibold">This could not be loaded</p>
        <p className="mt-1 text-ink-soft">{query.error.message}</p>
        <Button className="mt-5" variant="secondary" onClick={() => query.refetch()}>Try again</Button>
      </div>
    );
  return <div role="status" aria-label="Loading">{skeleton ?? <div className="space-y-3"><Skeleton className="h-12" /><Skeleton className="h-12" /><Skeleton className="h-12" /></div>}</div>;
}

export function PageHeader({ title, children, crumbs, actions }: {
  title: string; children?: ReactNode; crumbs?: { label: string; href: string }[]; actions?: ReactNode;
}) {
  return (
    <header className="mb-8">
      {crumbs && (
        <nav aria-label="Breadcrumb" className="mb-2 text-sm text-ink-soft">
          <ol className="flex flex-wrap items-center gap-1.5">
            {crumbs.map((c) => <li key={c.href} className="flex items-center gap-1.5"><Link className="underline-offset-4 hover:underline" href={c.href}>{c.label}</Link><ChevronRight className="size-3.5" aria-hidden /></li>)}
            <li aria-current="page" className="text-ink">{title}</li>
          </ol>
        </nav>
      )}
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div className="min-w-0">
          <h1 className="text-4xl leading-tight text-balance sm:text-[2.75rem]">{title}</h1>
          {children && <p className="mt-2 max-w-2xl text-ink-soft">{children}</p>}
        </div>
        {actions && <div className="flex flex-wrap gap-2">{actions}</div>}
      </div>
    </header>
  );
}

export function Table({ head, children, label }: { head: ReactNode[]; children: ReactNode; label: string }) {
  return (
    <div className="overflow-x-auto rounded-(--radius-card) border border-line bg-paper" tabIndex={0} role="region" aria-label={label}>
      <table className="w-full min-w-max text-left text-sm">
        <thead className="bg-beige text-ink-soft"><tr>{head.map((h, i) => <th key={i} scope="col" className="px-4 py-3 font-semibold">{h}</th>)}</tr></thead>
        <tbody className="divide-y divide-line [&_td]:px-4 [&_td]:py-3 [&_td]:align-middle">{children}</tbody>
      </table>
    </div>
  );
}

export function Pager({ meta, onPage }: { meta: Meta; onPage: (page: number) => void }) {
  if (meta.pages <= 1) return null;
  return (
    <nav aria-label="Pages" className="mt-5 flex items-center justify-between gap-3 text-sm">
      <p className="text-ink-soft">Page {meta.page} of {meta.pages} ({meta.total} in total)</p>
      <div className="flex gap-2">
        <Button size="sm" variant="secondary" disabled={meta.page <= 1} onClick={() => onPage(meta.page - 1)}><ChevronLeft className="size-4" aria-hidden />Previous</Button>
        <Button size="sm" variant="secondary" disabled={meta.page >= meta.pages} onClick={() => onPage(meta.page + 1)}>Next<ChevronRight className="size-4" aria-hidden /></Button>
      </div>
    </nav>
  );
}

export function Dialog({ title, open, onClose, children, wide }: { title: string; open: boolean; onClose: () => void; children: ReactNode; wide?: boolean }) {
  const ref = useRef<HTMLDialogElement>(null);
  const id = useId();
  useEffect(() => {
    const dialog = ref.current;
    if (open && !dialog?.open) dialog?.showModal();
    if (!open && dialog?.open) dialog.close();
  }, [open]);
  return (
    <dialog ref={ref} onClose={onClose} aria-labelledby={id}
      className={cx("m-auto max-h-[90dvh] w-[calc(100%-2rem)] overflow-y-auto rounded-2xl border border-line bg-ivory p-0 text-ink shadow-soft backdrop:bg-ink/40", wide ? "max-w-3xl" : "max-w-lg")}>
      {open && (
        <div className="p-6 sm:p-7">
          <div className="mb-5 flex items-start justify-between gap-4">
            <h2 id={id} className="text-3xl leading-tight">{title}</h2>
            <button type="button" aria-label="Close" onClick={onClose} className="-mr-2 -mt-1 rounded-full p-2 hover:bg-beige"><X className="size-5" aria-hidden /></button>
          </div>
          {children}
        </div>
      )}
    </dialog>
  );
}
