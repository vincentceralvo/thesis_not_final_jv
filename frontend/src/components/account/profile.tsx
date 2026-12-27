"use client";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { UserRound } from "lucide-react";
import { useRef, type FormEvent } from "react";
import { api, ApiError } from "@/lib/api";
import { date } from "@/lib/format";
import { useMe } from "@/lib/hooks";
import type { Consent, Me } from "@/lib/types";
import { NewPasswordForm } from "../auth/forms";
import { useToast } from "../providers";
import { Button, Card, Load, PageHeader, TextArea, TextField } from "../ui";

export function Profile() {
  const query = useMe();
  const queries = useQueryClient();
  const toast = useToast();
  const file = useRef<HTMLInputElement>(null);
  const done = (text: string) => (me: Me) => { queries.setQueryData(["me"], me); toast(text); };
  const save = useMutation({ mutationFn: (body: object) => api<Me>("me", { method: "PATCH", body }), onSuccess: done("Profile saved") });
  const photo = useMutation({
    mutationFn: (image: File | null) => {
      if (!image) return api<Me>("me/avatar", { method: "DELETE" });
      const body = new FormData();
      body.set("image", image);
      return api<Me>("me/avatar", { method: "POST", body });
    },
    onSuccess: done("Photo updated"), onError: (e) => toast(e.message, "bad"),
  });
  const error = save.error instanceof ApiError ? save.error : null;
  const submit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    save.mutate(Object.fromEntries(new FormData(event.currentTarget)));
  };
  return (
    <>
      <PageHeader title="Your profile">We use these details when we prepare your orders.</PageHeader>
      <Load query={query}>{(me) => me && (
        <div className="grid items-start gap-6 lg:grid-cols-[18rem_1fr]">
          <Card className="text-center">
            <div className="mx-auto grid size-32 place-items-center overflow-hidden rounded-full bg-taupe">
              {/* eslint-disable-next-line @next/next/no-img-element -- signed URLs expire, so they must not be cached by the image optimizer */}
              {me.avatar_url ? <img src={me.avatar_url} alt="Your profile" className="size-full object-cover" /> : <UserRound className="size-12 text-ink-soft" aria-hidden />}
            </div>
            <input ref={file} type="file" accept="image/jpeg,image/png,image/webp" className="sr-only" aria-label="Profile photo"
              onChange={(e) => { const f = e.target.files?.[0]; if (f) photo.mutate(f); e.target.value = ""; }} />
            <div className="mt-5 flex flex-col gap-2">
              <Button variant="secondary" size="sm" busy={photo.isPending} onClick={() => file.current?.click()}>{me.avatar_url ? "Change photo" : "Add photo"}</Button>
              {me.avatar_url && <Button variant="quiet" size="sm" disabled={photo.isPending} onClick={() => photo.mutate(null)}>Remove photo</Button>}
            </div>
            <p className="mt-4 text-sm text-ink-soft">Member since {date(me.created_at)}</p>
          </Card>
          <Card>
            <form noValidate onSubmit={submit} className="grid gap-5 sm:grid-cols-2">
              <TextField label="Full name" name="full_name" autoComplete="name" defaultValue={me.full_name} maxLength={120} error={error?.field("full_name")} />
              <TextField label="Phone" name="phone" type="tel" autoComplete="tel" defaultValue={me.phone} maxLength={30} error={error?.field("phone")} />
              <TextField label="Email" value={me.email} disabled readOnly wrap="sm:col-span-2" />
              {me.address !== undefined && <TextArea label="Address" name="address" autoComplete="street-address" defaultValue={me.address} maxLength={500} wrap="sm:col-span-2" error={error?.field("address")} />}
              <div className="sm:col-span-2"><Button type="submit" busy={save.isPending}>Save changes</Button></div>
            </form>
          </Card>
        </div>
      )}</Load>
    </>
  );
}

const PURPOSES = {
  virtual_tryon: ["Virtual try-on", "Process my photo to create try-on previews."],
  skin_tone_analysis: ["Skin-tone analysis", "Measure my photo to estimate my undertone."],
} as const;

export function Settings() {
  const { data: me } = useMe();
  const toast = useToast();
  const queries = useQueryClient();
  const consents = useQuery({ queryKey: ["consents"], queryFn: () => api<Consent[]>("me/consents"), enabled: me?.role.is_staff === false });
  const change = useMutation({
    mutationFn: ({ purpose, on }: { purpose: string; on: boolean }) =>
      on ? api("me/consents", { method: "POST", body: { purpose } }) : api(`me/consents/${purpose}`, { method: "DELETE" }),
    onSuccess: () => { toast("Consent updated"); return queries.invalidateQueries({ queryKey: ["consents"] }); },
    onError: (e) => toast(e.message, "bad"),
  });
  return (
    <>
      <PageHeader title="Account settings" />
      <div className="grid items-start gap-6 lg:grid-cols-2">
        <Card>
          <h2 className="mb-1 text-2xl">Password</h2>
          <p className="mb-5 text-sm text-ink-soft">Changing it signs you out on your other devices.</p>
          {me && <NewPasswordForm askCurrent={me.email} onDone={() => toast("Password changed")} />}
        </Card>
        <Card>
          <h2 className="mb-1 text-2xl">Photo consent</h2>
          <p className="mb-5 text-sm text-ink-soft">We process a photo only while your consent is active.</p>
          <Load query={consents}>{(rows) => (
            <ul className="divide-y divide-line">
              {Object.entries(PURPOSES).map(([purpose, [title, text]]) => {
                const active = rows.find((r) => r.purpose === purpose);
                return (
                  <li key={purpose} className="flex items-center justify-between gap-4 py-4 first:pt-0 last:pb-0">
                    <div><p className="font-semibold">{title}</p><p className="text-sm text-ink-soft">{active ? `Given on ${date(active.granted_at)}` : text}</p></div>
                    <Button size="sm" variant="secondary" aria-label={`${active ? "Withdraw" : "Give"} consent for ${title}`} disabled={change.isPending} onClick={() => change.mutate({ purpose, on: !active })}>{active ? "Withdraw" : "Give consent"}</Button>
                  </li>
                );
              })}
            </ul>
          )}</Load>
        </Card>
      </div>
    </>
  );
}
