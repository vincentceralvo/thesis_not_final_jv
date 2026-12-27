"use client";
import { useStore } from "@/lib/hooks";
import { PageHeader } from "../ui";

export function Privacy() {
  const store = useStore();
  const sections: [string, string][] = [
    ["Your account", "We keep your name, email, phone number, address and order records so we can serve your orders. Your password is handled by Supabase Auth. We never see it."],
    ["Virtual try-on photos", `With your consent, your photo and the garment photo are sent to our CatVTON image service to create a preview. The photo and the result are stored privately, and only you can open them. If you don't save a session, both are deleted after ${store.tryon_retention_days} days. You can delete any session sooner from your try-on history.`],
    ["Skin-tone photos", "With your consent, your photo is measured once to estimate your undertone. The photo is not stored. We keep only the color measurements and recommendations, which you can delete."],
    ["Who can see your photos", "Staff accounts have no access to try-on photos, results or skin-tone analyses. Reference photos you attach to a custom request can be seen by the staff who handle orders."],
    ["Withdrawing consent", "You can withdraw consent at any time in Account settings. New photos will then be refused until you agree again."],
    ["Records we must keep", "Orders and transactions are kept as business records, even if your account is closed."],
  ];
  return (
    <div className="max-w-3xl">
      <PageHeader title="How we use your photos and data" />
      <div className="space-y-8">
        {sections.map(([title, text]) => <section key={title}><h2 className="text-2xl">{title}</h2><p className="mt-2 leading-relaxed text-ink-soft">{text}</p></section>)}
        {store.contact_email && <p>Questions? Write to <a className="underline underline-offset-4" href={`mailto:${store.contact_email}`}>{store.contact_email}</a>.</p>}
      </div>
    </div>
  );
}
