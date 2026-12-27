"use client";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useState, type FormEvent } from "react";
import { api } from "@/lib/api";
import { date, dateTime, label } from "@/lib/format";
import { TYPE_LABEL } from "@/lib/status";
import type { Job, JobDetail } from "@/lib/types";
import { useToast } from "../providers";
import { Facts, Photo, Progress, Status } from "../shared";
import { Badge, Button, Card, Check, Field, Load, Notice, PageHeader, SelectField, TextArea, TextField } from "../ui";
import { FilterBar, ListTable, useCan, useList } from "./common";

type StaffRow = { id: string; name: string; role: string };
const useStaff = (enabled: boolean) => useQuery({ queryKey: ["production-staff"], queryFn: () => api<StaffRow[]>("admin/production/staff"), enabled });

export function Production() {
  const manage = useCan()("production.manage");
  const staff = useStaff(manage);
  const list = useList<Job>("jobs", "admin/production/jobs", { status: "open" });
  return (
    <>
      <PageHeader title="Production">{manage ? "Made-to-order and custom work, earliest due date first." : "Jobs assigned to you, earliest due date first."}</PageHeader>
      <FilterBar list={list} search="Search by order or item" selects={{
        status: { label: "Status", options: [["open", "Open"], ["overdue", "Overdue"], "queued", "in_progress", "on_hold", "quality_check", "done", "cancelled"] },
        ...(manage && { staff: { label: "Assigned to", options: (staff.data ?? []).map((s) => [s.id, s.name] as const) } }),
      }} />
      <ListTable list={list} name="Production jobs" empty="No production jobs" head={["Order", "Items", "Assigned to", "Due", "Progress", "Status"]} row={(j) => (
        <>
          <td><Link className="font-semibold underline underline-offset-4" href={`/admin/production/${j.id}`}>{j.order_number}</Link><span className="block text-ink-soft">{TYPE_LABEL[j.order_type]}</span></td>
          <td className="max-w-60 whitespace-normal">{j.items.map((i) => `${i.name} × ${i.quantity}`).join(", ")}</td><td>{j.assignees.map((a) => a.name).join(", ") || <span className="text-warn">Nobody yet</span>}</td>
          <td className="whitespace-nowrap">{date(j.due_date)} {j.is_overdue && <Badge tone="bad">Overdue</Badge>}</td><td className="min-w-40"><Progress value={j.progress} label={`Progress of ${j.order_number}`} /></td><td><Status value={j.status} /></td>
        </>
      )} />
    </>
  );
}

export function ProductionJob() {
  const { id } = useParams<{ id: string }>();
  const query = useQuery({ queryKey: ["jobs", id], queryFn: () => api<JobDetail>(`admin/production/jobs/${id}`) });
  return <Load query={query}>{(job) => <JobView key={`${job.status}-${job.progress}`} job={job} />}</Load>;
}

function JobView({ job }: { job: JobDetail }) {
  const can = useCan();
  const manage = can("production.manage");
  const staff = useStaff(manage);
  const toast = useToast();
  const queries = useQueryClient();
  const [progress, setProgress] = useState(job.progress);
  const open = ["queued", "in_progress", "on_hold", "quality_check"].includes(job.status);
  const done = (text: string) => () => { toast(text); return Promise.all(["jobs", "admin-orders"].map((k) => queries.invalidateQueries({ queryKey: [k] }))); };
  const plan = useMutation({ mutationFn: (body: object) => api(`admin/production/jobs/${job.id}`, { method: "PATCH", body }), onSuccess: done("Plan saved") });
  const update = useMutation({ mutationFn: (body: object) => api(`admin/production/jobs/${job.id}/updates`, { method: "POST", body }), onSuccess: done("Update recorded") });
  const submit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const f = new FormData(event.currentTarget);
    update.mutate({ status: f.get("status"), progress, note: f.get("note"), visible_to_customer: f.get("visible") === "on" });
  };
  return (
    <>
      <PageHeader title={job.order_number} crumbs={[{ label: "Production", href: "/admin/production" }]} actions={can("orders.view") && <Link className="font-semibold underline underline-offset-4" href={`/admin/orders/${job.order_id}`}>Open order</Link>} />
      <div className="-mt-5 mb-6 flex gap-2"><Status value={job.status} />{job.is_overdue && <Badge tone="bad">Overdue</Badge>}</div>
      <div className="grid items-start gap-6 xl:grid-cols-[1.3fr_1fr]">
        <div className="space-y-6">
          <Card className="space-y-5">
            <Progress value={job.progress} label="Progress" />
            <Facts className="sm:grid-cols-3" rows={[["Due", date(job.due_date)], ["Started", dateTime(job.started_at)], ["Finished", dateTime(job.completed_at)]]} />
            <ul className="divide-y divide-line border-t border-line">{job.items.map((i, n) => <li key={n} className="flex justify-between gap-4 py-3"><span><strong>{i.name}</strong>{[i.color, i.size].some(Boolean) && <span className="text-ink-soft">, {[i.color, i.size].filter(Boolean).join(", ")}</span>}</span><span>× {i.quantity}</span></li>)}</ul>
            {job.customer_note && <p className="text-sm"><span className="text-ink-soft">Customer note: </span>{job.customer_note}</p>}
          </Card>
          {job.request && (
            <Card className="space-y-5">
              <h2 className="text-2xl">Specification</h2><p className="whitespace-pre-line">{job.request.description}</p>
              <Facts rows={[["Color", job.request.color_note || "–"], ["Usual size", job.request.size_note || "–"], ...Object.entries(job.request.measurements).map(([k, v]): [string, string] => [k, `${v} cm`])]} />
              {job.request.images.length > 0 && <ul className="flex flex-wrap gap-3">{job.request.images.map((url, i) => <li key={url}><a href={url} target="_blank" rel="noreferrer"><Photo src={url} alt={`Reference photo ${i + 1}`} className="h-44 w-33 rounded-xl" /></a></li>)}</ul>}
            </Card>
          )}
          <Card>
            <h2 className="mb-5 text-2xl">Updates</h2>
            {job.updates.length === 0 ? <p className="text-ink-soft">No updates yet.</p> : <ul className="space-y-5">{job.updates.map((u) => <li key={u.id}><p className="font-semibold">{label(u.status)}, {u.progress}% {u.visible_to_customer && <Badge>Customer can see</Badge>}</p>{u.note && <p>{u.note}</p>}<p className="text-sm text-ink-soft">{dateTime(u.created_at)}, {u.created_by}</p></li>)}</ul>}
          </Card>
        </div>
        <div className="space-y-6">
          {open && can("production.update") && (
            <Card>
              <h2 className="mb-5 text-2xl">Record progress</h2>
              <form onSubmit={submit} className="space-y-5">
                {update.error && <Notice tone="bad">{update.error.message}</Notice>}
                <SelectField label="Status" name="status" defaultValue={job.status === "queued" ? "in_progress" : job.status}><option value="in_progress">In progress</option><option value="on_hold">On hold</option><option value="quality_check">Quality check</option></SelectField>
                <Field label={`Progress: ${progress}%`}>{(p) => <input {...p} type="range" min={0} max={100} step={5} value={progress} onChange={(e) => setProgress(Number(e.target.value))} className="w-full accent-mocha" />}</Field>
                <TextArea label="Note" name="note" rows={3} maxLength={1000} /><Check name="visible" label="Show this update to the customer" />
                <Button type="submit" busy={update.isPending}>Record update</Button>
              </form>
            </Card>
          )}
          {open && manage && (
            <Card>
              <h2 className="mb-5 text-2xl">Plan</h2>
              <form className="space-y-5" onSubmit={(e) => { e.preventDefault(); const f = new FormData(e.currentTarget); plan.mutate({ due_date: f.get("due_date") || null, staff_ids: f.getAll("staff") }); }}>
                {plan.error && <Notice tone="bad">{plan.error.message}</Notice>}
                <TextField label="Due date" name="due_date" type="date" defaultValue={job.due_date ?? ""} />
                <fieldset><legend className="mb-3 text-sm font-semibold">Assigned to</legend><Load query={staff}>{(rows) => rows.length ? <div className="space-y-3">{rows.map((s) => <Check key={s.id} name="staff" value={s.id} defaultChecked={job.assignees.some((a) => a.id === s.id)} label={<>{s.name} <span className="text-ink-soft">({s.role})</span></>} />)}</div> : <p className="text-sm text-ink-soft">Invite production staff first.</p>}</Load></fieldset>
                <Button type="submit" variant="secondary" busy={plan.isPending}>Save plan</Button>
              </form>
            </Card>
          )}
        </div>
      </div>
    </>
  );
}
