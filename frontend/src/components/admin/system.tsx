"use client";
import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { api, apiPage, ApiError } from "@/lib/api";
import { date, dateTime, label } from "@/lib/format";
import { useMe } from "@/lib/hooks";
import type { AuditRow, RoleDetail, Setting, UserRow } from "@/lib/types";
import { checkEmail, collect, type Errors } from "@/lib/validation";
import { useToast } from "../providers";
import { Badge, Button, Card, Check, Dialog, Empty, inputClass, Load, Notice, PageHeader, Pager, SelectField, Table, TextField } from "../ui";

export function Staff() {
  const { data: me } = useMe();
  const queries = useQueryClient();
  const toast = useToast();
  const [filters, setFilters] = useState({ search: "", role: "", staff: "true", page: 1 });
  const [inviting, setInviting] = useState(false);
  const [editing, setEditing] = useState<RoleDetail | null>(null);
  const roles = useQuery({ queryKey: ["roles"], queryFn: () => api<RoleDetail[]>("admin/roles") });
  const users = useQuery({ queryKey: ["users", filters], queryFn: () => apiPage<UserRow>("admin/users", { params: filters }), placeholderData: keepPreviousData });
  const refresh = () => Promise.all([queries.invalidateQueries({ queryKey: ["users"] }), queries.invalidateQueries({ queryKey: ["roles"] })]);
  const change = useMutation({
    mutationFn: ({ id, ...body }: { id: string; role_id?: string; is_active?: boolean }) => api(`admin/users/${id}`, { method: "PATCH", body }),
    onSuccess: () => { toast("Account updated"); return refresh(); }, onError: (e) => toast(e.message, "bad"),
  });
  return (
    <>
      <PageHeader title="Staff and roles" actions={<Button onClick={() => setInviting(true)}>Invite staff</Button>}>
        Give each person the role that matches their work. To promote a customer account, show all accounts and change its role.
      </PageHeader>
      <div className="mb-4 grid gap-3 sm:grid-cols-[1fr_auto_auto]">
        <input type="search" aria-label="Search accounts" placeholder="Search by name or email" className={inputClass} value={filters.search} onChange={(e) => setFilters({ ...filters, search: e.target.value, page: 1 })} />
        <select aria-label="Account type" className={inputClass} value={filters.staff} onChange={(e) => setFilters({ ...filters, staff: e.target.value, page: 1 })}>
          <option value="true">Staff only</option><option value="">All accounts</option>
        </select>
        <select aria-label="Role" className={inputClass} value={filters.role} onChange={(e) => setFilters({ ...filters, role: e.target.value, page: 1 })}>
          <option value="">Any role</option>{roles.data?.map((r) => <option key={r.id} value={r.key}>{r.name}</option>)}
        </select>
      </div>
      <Load query={users}>{({ data, meta }) => data.length === 0 ? <Empty title="No accounts match">Try a different search or filter.</Empty> : (
        <>
          <Table label="Accounts" head={["Name", "Role", "Joined", "Status", ""]}>
            {data.map((u) => (
              <tr key={u.id}>
                <td><span className="block font-semibold">{u.full_name || "No name"}</span><span className="text-ink-soft">{u.email}</span></td>
                <td>
                  <select aria-label={`Role for ${u.email}`} className={`${inputClass} w-auto!`} value={u.role.id} disabled={u.id === me?.id || change.isPending} onChange={(e) => change.mutate({ id: u.id, role_id: e.target.value })}>
                    {roles.data?.map((r) => <option key={r.id} value={r.id}>{r.name}</option>) ?? <option value={u.role.id}>{u.role.name}</option>}
                  </select>
                </td>
                <td>{date(u.created_at)}</td>
                <td>{u.is_active ? <Badge tone="good">Active</Badge> : <Badge tone="bad">Deactivated</Badge>}</td>
                <td className="text-right">{u.id !== me?.id && <Button size="sm" variant={u.is_active ? "danger" : "secondary"} disabled={change.isPending} onClick={() => change.mutate({ id: u.id, is_active: !u.is_active })}>{u.is_active ? "Deactivate" : "Activate"}</Button>}</td>
              </tr>
            ))}
          </Table>
          <Pager meta={meta} onPage={(page) => setFilters({ ...filters, page })} />
        </>
      )}</Load>

      <h2 className="mb-4 mt-12 text-3xl">Role permissions</h2>
      <Load query={roles}>{(rows) => (
        <div className="grid gap-4 md:grid-cols-2">
          {rows.filter((r) => r.is_staff).map((r) => (
            <Card key={r.id}>
              <div className="flex items-start justify-between gap-3">
                <div><h3 className="font-semibold">{r.name}</h3><p className="text-sm text-ink-soft">{r.description}</p></div>
                {r.key !== "administrator" && <Button size="sm" variant="secondary" aria-label={`Edit ${r.name} permissions`} onClick={() => setEditing(r)}>Edit</Button>}
              </div>
              <p className="mt-4 text-sm">{r.user_count} {r.user_count === 1 ? "person" : "people"}, {r.permissions.length} permissions</p>
            </Card>
          ))}
        </div>
      )}</Load>
      <Dialog title="Invite staff" open={inviting} onClose={() => setInviting(false)}>
        <Invite roles={(roles.data ?? []).filter((r) => r.is_staff)} onDone={() => { setInviting(false); refresh(); }} />
      </Dialog>
      <Dialog title={`${editing?.name ?? ""} permissions`} open={editing !== null} onClose={() => setEditing(null)}>
        {editing && <RolePermissions role={editing} onDone={() => { setEditing(null); refresh(); }} />}
      </Dialog>
    </>
  );
}

function Invite({ roles, onDone }: { roles: RoleDetail[]; onDone: () => void }) {
  const toast = useToast();
  const [errors, setErrors] = useState<Errors>({});
  const invite = useMutation({ mutationFn: (body: object) => api("admin/users", { method: "POST", body }), onSuccess: () => { toast("Invitation sent"); onDone(); } });
  const submit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const v = Object.fromEntries(new FormData(event.currentTarget)) as Record<string, string>;
    const found = collect({ full_name: !v.full_name.trim() && "Enter a name.", email: checkEmail(v.email), role_id: !v.role_id && "Choose a role." });
    setErrors(found);
    if (!Object.keys(found).length) invite.mutate(v);
  };
  return (
    <form noValidate onSubmit={submit} className="space-y-5">
      {invite.error && <Notice tone="bad">{invite.error.message}</Notice>}
      <TextField label="Full name" name="full_name" error={errors.full_name} />
      <TextField label="Email" name="email" type="email" error={errors.email} hint="They receive a link to set their own password." />
      <SelectField label="Role" name="role_id" defaultValue="" error={errors.role_id}><option value="" disabled>Choose a role</option>{roles.map((r) => <option key={r.id} value={r.id}>{r.name}</option>)}</SelectField>
      <Button type="submit" busy={invite.isPending}>Send invitation</Button>
    </form>
  );
}

function RolePermissions({ role, onDone }: { role: RoleDetail; onDone: () => void }) {
  const toast = useToast();
  const all = useQuery({ queryKey: ["permissions"], queryFn: () => api<{ key: string; description: string }[]>("admin/permissions") });
  const save = useMutation({ mutationFn: (permissions: string[]) => api(`admin/roles/${role.id}`, { method: "PATCH", body: { permissions } }), onSuccess: () => { toast("Permissions saved"); onDone(); } });
  return (
    <Load query={all}>{(rows) => (
      <form onSubmit={(e) => { e.preventDefault(); save.mutate(new FormData(e.currentTarget).getAll("permission") as string[]); }}>
        {save.error && <Notice tone="bad">{save.error.message}</Notice>}
        <div className="space-y-3 pb-6">{rows.map((p) => <Check key={p.key} name="permission" value={p.key} defaultChecked={role.permissions.includes(p.key)} label={p.description} />)}</div>
        <Button type="submit" busy={save.isPending}>Save permissions</Button>
      </form>
    )}</Load>
  );
}

export function AuditLogs() {
  const [filters, setFilters] = useState({ search: "", date_from: "", date_to: "", page: 1 });
  const [open, setOpen] = useState<AuditRow | null>(null);
  const logs = useQuery({ queryKey: ["audit", filters], queryFn: () => apiPage<AuditRow>("admin/audit-logs", { params: filters }), placeholderData: keepPreviousData });
  return (
    <>
      <PageHeader title="Audit logs">Changes made by staff. Entries can&apos;t be edited or removed.</PageHeader>
      <div className="mb-4 grid items-end gap-3 sm:grid-cols-[1fr_auto_auto]">
        <TextField label="Search" type="search" placeholder="Email or action" value={filters.search} onChange={(e) => setFilters({ ...filters, search: e.target.value, page: 1 })} />
        <TextField label="From" type="date" value={filters.date_from} onChange={(e) => setFilters({ ...filters, date_from: e.target.value, page: 1 })} />
        <TextField label="To" type="date" value={filters.date_to} onChange={(e) => setFilters({ ...filters, date_to: e.target.value, page: 1 })} />
      </div>
      <Load query={logs}>{({ data, meta }) => data.length === 0 ? <Empty title="No entries">Nothing matches these filters.</Empty> : (
        <>
          <Table label="Audit entries" head={["When", "Who", "Action", "Record", ""]}>
            {data.map((r) => (
              <tr key={r.id}>
                <td className="whitespace-nowrap">{dateTime(r.created_at)}</td><td>{r.actor_email || "System"}</td><td>{r.action}</td>
                <td>{label(r.entity_type)}</td>
                <td className="text-right"><Button size="sm" variant="quiet" onClick={() => setOpen(r)}>Details</Button></td>
              </tr>
            ))}
          </Table>
          <Pager meta={meta} onPage={(page) => setFilters({ ...filters, page })} />
        </>
      )}</Load>
      <Dialog title="Audit entry" open={open !== null} onClose={() => setOpen(null)}>
        {open && (
          <dl className="space-y-3 text-sm [&_dt]:text-ink-soft">
            <div><dt>Action</dt><dd className="font-semibold">{open.action}</dd></div>
            <div><dt>Record</dt><dd className="break-all">{open.entity_type} {open.entity_id}</dd></div>
            <div><dt>By</dt><dd>{open.actor_email || "System"}{open.ip_address && ` from ${open.ip_address}`}</dd></div>
            <div><dt>Details</dt><dd><pre className="mt-1 overflow-x-auto rounded-xl bg-beige p-4 text-xs">{JSON.stringify(open.details, null, 2)}</pre></dd></div>
          </dl>
        )}
      </Dialog>
    </>
  );
}

const NUMBERS = ["low_stock_threshold", "tryon_retention_days", "tryon_daily_limit"];
export function SystemSettings() {
  const query = useQuery({ queryKey: ["settings"], queryFn: () => api<Setting[]>("admin/settings") });
  return (
    <>
      <PageHeader title="System settings" />
      <Load query={query}>{(rows) => <Card className="max-w-2xl divide-y divide-line py-0 sm:py-0">{rows.map((s) => <SettingRow key={s.key} setting={s} />)}</Card>}</Load>
    </>
  );
}
function SettingRow({ setting }: { setting: Setting }) {
  const queries = useQueryClient();
  const toast = useToast();
  const [value, setValue] = useState(String(setting.value));
  const number = NUMBERS.includes(setting.key);
  const save = useMutation({
    mutationFn: () => api(`admin/settings/${setting.key}`, { method: "PATCH", body: { value: number ? Number(value) : value } }),
    onSuccess: () => { toast(`${label(setting.key)} saved`); queries.invalidateQueries({ queryKey: ["store"] }); return queries.invalidateQueries({ queryKey: ["settings"] }); },
  });
  return (
    <form noValidate className="flex items-end gap-3 py-5" onSubmit={(e) => { e.preventDefault(); save.mutate(); }}>
      <TextField wrap="flex-1" label={label(setting.key)} hint={setting.description} type={number ? "number" : "text"} value={value} onChange={(e) => setValue(e.target.value)}
        error={save.error ? (save.error instanceof ApiError && save.error.field("value")) || save.error.message : undefined} />
      <Button type="submit" variant="secondary" className="mb-6.5" aria-label={`Save ${label(setting.key)}`} busy={save.isPending} disabled={value === String(setting.value)}>Save</Button>
    </form>
  );
}
