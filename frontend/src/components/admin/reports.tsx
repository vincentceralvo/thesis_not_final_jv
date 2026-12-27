"use client";
import { keepPreviousData, useMutation, useQuery } from "@tanstack/react-query";
import { FileSpreadsheet, FileText } from "lucide-react";
import { useRouter, useSearchParams } from "next/navigation";
import { useState } from "react";
import { api, apiDownload, apiPage } from "@/lib/api";
import { date, dateTime, label, money } from "@/lib/format";
import { useStore } from "@/lib/hooks";
import type { Kind, ReportData, ReportInfo } from "@/lib/types";
import { useToast } from "../providers";
import { SearchBox, Status } from "../shared";
import { Button, Card, cx, Empty, inputClass, Load, PageHeader, Pager, Table, TextField } from "../ui";
import { BarList, TrendChart } from "./charts";
import { PRESETS, presetRange } from "./dates";

const NUMERIC: Kind[] = ["money", "number", "percent"];
function text(value: string | number | null, kind: Kind, currency: string) {
  if (value === null || value === "") return "–";
  switch (kind) {
    case "money": return money(value, currency);
    case "number": return Number(value).toLocaleString("en-PH");
    case "percent": return `${value}%`;
    case "date": return date(String(value));
    case "datetime": return dateTime(String(value));
    case "status": return label(String(value));
    default: return String(value);
  }
}

export function Reports() {
  const router = useRouter();
  const key = useSearchParams().get("report") ?? "sales";
  const list = useQuery({ queryKey: ["reports"], queryFn: () => api<ReportInfo[]>("admin/reports"), staleTime: Infinity });
  return (
    <>
      <PageHeader title="Reports and analytics" />
      <Load query={list}>{(reports) => {
        const report = reports.find((r) => r.key === key) ?? reports[0];
        return (
          <>
            <nav aria-label="Reports" className="mb-8 flex flex-wrap gap-2">
              {reports.map((r) => <button key={r.key} type="button" aria-pressed={r.key === report.key} onClick={() => router.replace(`/admin/reports?report=${r.key}`, { scroll: false })} className={cx("min-h-10 rounded-full border px-4 text-sm transition-colors", r.key === report.key ? "border-mocha bg-mocha font-semibold text-white" : "border-taupe hover:bg-beige")}>{r.title}</button>)}
            </nav>
            <ReportView key={report.key} report={report} />
          </>
        );
      }}</Load>
    </>
  );
}

function ReportView({ report }: { report: ReportInfo }) {
  const { currency } = useStore();
  const toast = useToast();
  const start = report.key === "production" ? "90" : "30";
  const [preset, setPreset] = useState(start);
  const [filters, setFilters] = useState<Record<string, string>>(() => (report.dates ? presetRange(start) : {}));
  const [page, setPage] = useState(1);
  const set = (change: Record<string, string>) => { setFilters((f) => ({ ...f, ...change })); setPage(1); };
  const choose = (value: string) => { setPreset(value); if (value === "all") set({ date_from: "", date_to: "", all: "true" }); else if (value !== "custom") set({ ...presetRange(value), all: "" }); };
  const query = useQuery({ queryKey: ["report", report.key, filters, page], queryFn: () => apiPage<never>(`admin/reports/${report.key}`, { params: { ...filters, page } }) as unknown as Promise<{ data: ReportData; meta: { page: number; page_size: number; total: number; pages: number } }>, placeholderData: keepPreviousData });
  const save = useMutation({ mutationFn: (format: "csv" | "pdf") => apiDownload(`admin/reports/${report.key}/export.${format}`, { params: filters }), onError: (e) => toast(e.message, "bad") });
  return (
    <section aria-labelledby="report">
      <div className="mb-6 flex flex-wrap items-end justify-between gap-4">
        <div><h2 id="report" className="text-3xl">{report.title}</h2><p className="mt-1 text-ink-soft">{report.description}</p></div>
        <div className="flex gap-2">
          <Button size="sm" variant="secondary" busy={save.isPending && save.variables === "pdf"} disabled={save.isPending} onClick={() => save.mutate("pdf")}><FileText className="size-4" aria-hidden />Export PDF</Button>
          <Button size="sm" variant="secondary" busy={save.isPending && save.variables === "csv"} disabled={save.isPending} onClick={() => save.mutate("csv")}><FileSpreadsheet className="size-4" aria-hidden />Export CSV</Button>
        </div>
      </div>
      <div className="mb-6 flex flex-wrap items-end gap-3">
        {report.dates && <select aria-label="Period" className={cx(inputClass, "w-auto!")} value={preset} onChange={(e) => choose(e.target.value)}>{PRESETS.map(([v, t]) => <option key={v} value={v}>{t}</option>)}<option value="all">All dates</option><option value="custom">Choose dates</option></select>}
        {report.dates && preset === "custom" && <><TextField label="From" type="date" value={filters.date_from ?? ""} onChange={(e) => set({ date_from: e.target.value, all: "" })} /><TextField label="To" type="date" value={filters.date_to ?? ""} onChange={(e) => set({ date_to: e.target.value, all: "" })} /></>}
        {report.choices.map((c) => (
          <select key={c.name} aria-label={c.label} className={cx(inputClass, "w-auto!")} value={filters[c.name] ?? c.default} onChange={(e) => set({ [c.name]: e.target.value })}>
            {!c.default && <option value="">{c.label}: all</option>}
            {c.options.map((o) => <option key={o} value={o}>{c.default ? `${c.label} ${o}` : label(o)}</option>)}
          </select>
        ))}
        {report.search && <SearchBox className="min-w-56 flex-1" label={report.search} value={filters.search ?? ""} onChange={(search) => set({ search })} />}
      </div>
      <Load query={query}>{({ data, meta }) => (
        <div className={cx("space-y-8 transition-opacity", query.isPlaceholderData && "opacity-60")}>
          <dl className="grid grid-cols-2 gap-4 lg:grid-cols-5">{data.summary.map((s) => <div key={s.label} className="rounded-(--radius-card) border border-line bg-beige/60 p-4"><dt className="text-sm text-ink-soft">{s.label}</dt><dd className="mt-1 text-xl font-semibold">{text(s.value, s.kind, currency)}</dd></div>)}</dl>
          {data.chart && data.chart.rows.some((r) => Number(r.value) !== 0) && (
            <Card className="bg-paper!">
              <h3 className="mb-5 font-serif text-2xl">{data.chart.title}</h3>
              {data.chart.form === "line"
                ? <TrendChart name={data.chart.title} first="Period starting" show={(v) => text(v, data.chart!.kind, currency)} points={data.chart.rows.map((r) => ({ label: date(r.label), value: Number(r.value) }))} />
                : <div className="max-w-3xl"><BarList name={data.chart.title} show={(v) => text(v, data.chart!.kind, currency)} points={data.chart.rows.map((r) => ({ label: report.key === "best-sellers" || report.key === "purchases" ? r.label : label(r.label), value: Number(r.value) }))} /></div>}
            </Card>
          )}
          {data.rows.length === 0 ? <Empty title="No records match these filters" /> : (
            <div>
              <Table label={report.title} head={report.columns.map((c) => <span key={c.key} className={cx("block", NUMERIC.includes(c.kind) && "text-right")}>{c.label}</span>)}>
                {data.rows.map((row, i) => <tr key={i}>{report.columns.map((c) => <td key={c.key} className={cx(NUMERIC.includes(c.kind) && "text-right tabular-nums", c.key === "items" && "max-w-72 truncate")} title={c.key === "items" ? String(row[c.key]) : undefined}>{c.kind === "status" && c.key !== "type" && c.key !== "method" ? <Status value={String(row[c.key])} /> : text(row[c.key], c.kind, currency)}</td>)}</tr>)}
              </Table>
              <Pager meta={meta} onPage={setPage} />
            </div>
          )}
          {data.note && <p className="text-sm text-ink-soft">{data.note}</p>}
        </div>
      )}</Load>
    </section>
  );
}
