"use client";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { useState, type ReactNode } from "react";
import { apiPage, type Page } from "@/lib/api";
import { label } from "@/lib/format";
import { useMe } from "@/lib/hooks";
import { SearchBox } from "../shared";
import { cx, Empty, inputClass, Load, Pager, Table, TextField } from "../ui";

export const useCan = () => {
  const { data } = useMe();
  return (permission: string) => Boolean(data?.permissions.includes(permission));
};

type Filters = Record<string, string | number>;
/** A filtered, paged admin list. Changing any filter returns to page 1. */
export function useList<T>(key: string, path: string, initial: Filters = {}) {
  const [filters, setFilters] = useState<Filters>({ search: "", page: 1, ...initial });
  const query = useQuery({ queryKey: [key, filters], queryFn: () => apiPage<T>(path, { params: filters }), placeholderData: keepPreviousData });
  return { filters, query, set: (change: Filters) => setFilters((f) => ({ ...f, page: 1, ...change })) };
}
type List<T> = ReturnType<typeof useList<T>>;

export function FilterBar<T>({ list, search, selects = {}, dates, children }: {
  list: List<T>; search: string; selects?: Record<string, { label: string; options: readonly (string | readonly [string, string])[] }>; dates?: boolean; children?: ReactNode;
}) {
  return (
    <div className="mb-4 flex flex-wrap items-end gap-3">
      <SearchBox className="min-w-56 flex-1" label={search} value={String(list.filters.search)} onChange={(value) => list.set({ search: value })} />
      {Object.entries(selects).map(([name, s]) => (
        <select key={name} aria-label={s.label} className={cx(inputClass, "w-auto!")} value={String(list.filters[name] ?? "")} onChange={(e) => list.set({ [name]: e.target.value })}>
          <option value="">{s.label}: all</option>
          {s.options.map((o) => { const [value, text] = typeof o === "string" ? [o, label(o)] : o; return <option key={value} value={value}>{text}</option>; })}
        </select>
      ))}
      {dates && <><TextField label="From" type="date" value={String(list.filters.date_from ?? "")} onChange={(e) => list.set({ date_from: e.target.value })} /><TextField label="To" type="date" value={String(list.filters.date_to ?? "")} onChange={(e) => list.set({ date_to: e.target.value })} /></>}
      {children}
    </div>
  );
}

export function ListTable<T extends { id: string }>({ list, name, head, row, empty = "Nothing here yet" }: {
  list: List<T>; name: string; head: ReactNode[]; row: (item: T) => ReactNode; empty?: string;
}) {
  const filtered = Object.entries(list.filters).some(([k, v]) => k !== "page" && v !== "");
  return (
    <Load query={list.query as { data: Page<T> | undefined; error: Error | null; isPending: boolean; refetch: () => unknown }}>{({ data, meta }) => data.length === 0
      ? <Empty title={filtered ? "Nothing matches these filters" : empty} />
      : <><Table label={name} head={head}>{data.map((item) => <tr key={item.id} className="hover:bg-beige/50">{row(item)}</tr>)}</Table><Pager meta={meta} onPage={(page) => list.set({ page })} /></>}
    </Load>
  );
}
