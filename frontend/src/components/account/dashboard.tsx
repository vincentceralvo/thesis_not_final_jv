"use client";
import { useMe } from "@/lib/hooks";
import { ButtonLink, Card, Load, PageHeader } from "../ui";

export function Dashboard() {
  const query = useMe();
  return (
    <Load query={query}>{(me) => me && (
      <>
        <PageHeader title={me.full_name ? `Welcome, ${me.full_name.split(" ")[0]}` : "Welcome"} />
        <Card className="max-w-xl">
          <h2 className="text-2xl">Your details</h2>
          <p className="mt-2 text-ink-soft">{me.phone ? "Your contact details are saved." : "Add a phone number so we can reach you about orders."}</p>
          <ButtonLink href="/profile" variant="secondary" className="mt-5">Open profile</ButtonLink>
        </Card>
      </>
    )}</Load>
  );
}
