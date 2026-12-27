"use client";
import { useState } from "react";
import { Area, AreaChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { cx, Table } from "../ui";

/** Compact numbers for axis ticks. */
const tick = (n: number) => new Intl.NumberFormat("en-PH", { notation: Math.abs(n) >= 10_000 ? "compact" : "standard", maximumFractionDigits: 1 }).format(n);
export type Point = { label: string; value: number };

/** One measure over time. Every value is also in the table. */
export function TrendChart({ points, name, first, show }: { points: Point[]; name: string; first: string; show: (value: number) => string }) {
  const [table, setTable] = useState(false);
  return (
    <div>
      {table ? <div className="max-h-72 overflow-y-auto"><Table label={name} head={[first, name]}>{points.map((p) => <tr key={p.label}><td>{p.label}</td><td className="tabular-nums">{show(p.value)}</td></tr>)}</Table></div> : (
        <div className="h-72" role="img" aria-label={`Line chart of ${name.toLowerCase()}. Use Show as table for the values.`}>
          <ResponsiveContainer width="100%" height="100%">
            <AreaChart data={points} margin={{ top: 8, right: 8, bottom: 0, left: 0 }}>
              <CartesianGrid vertical={false} stroke="var(--color-line)" />
              <XAxis dataKey="label" tickLine={false} axisLine={{ stroke: "var(--color-taupe)" }} tick={{ fill: "var(--color-ink-soft)", fontSize: 12 }} minTickGap={32} tickMargin={8} />
              <YAxis width={56} tickLine={false} axisLine={false} tick={{ fill: "var(--color-ink-soft)", fontSize: 12 }} tickFormatter={tick} />
              <Tooltip cursor={{ stroke: "var(--color-ink-soft)", strokeWidth: 1 }} isAnimationActive={false}
                content={({ active, payload }) => active && payload?.[0] ? (
                  <div className="rounded-xl border border-line bg-paper px-3 py-2 text-sm shadow-soft"><p className="font-semibold">{show(Number(payload[0].value))}</p><p className="text-ink-soft">{(payload[0].payload as Point).label}</p></div>
                ) : null} />
              <Area type="linear" dataKey="value" stroke="var(--color-mocha)" strokeWidth={2} strokeLinejoin="round" strokeLinecap="round" fill="var(--color-mocha)" fillOpacity={0.1}
                dot={points.length === 1 ? { r: 4, fill: "var(--color-mocha)", strokeWidth: 0 } : false} activeDot={{ r: 5, fill: "var(--color-mocha)", stroke: "var(--color-paper)", strokeWidth: 2 }} isAnimationActive={false} />
            </AreaChart>
          </ResponsiveContainer>
        </div>
      )}
      <button type="button" className="mt-3 text-sm underline underline-offset-4" onClick={() => setTable(!table)}>{table ? "Show as chart" : "Show as table"}</button>
    </div>
  );
}

/** Ranked or listed bars. Each bar carries its name and value as text, so it needs no legend or tooltip. */
export function BarList({ points, show = tick, name }: { points: Point[]; show?: (value: number) => string; name: string }) {
  const most = Math.max(...points.map((p) => p.value), 1);
  return (
    <ul aria-label={name} className="space-y-3.5">
      {points.map((p) => (
        <li key={p.label}>
          <div className="mb-1 flex items-baseline justify-between gap-4 text-sm"><span className="min-w-0 truncate" title={p.label}>{p.label}</span><span className="shrink-0 font-semibold tabular-nums">{show(p.value)}</span></div>
          <div className="h-2.5" aria-hidden>{p.value > 0 && <div className="h-full min-w-1 rounded-r bg-mocha" style={{ width: `${(100 * p.value) / most}%` }} />}</div>
        </li>
      ))}
    </ul>
  );
}

/** One whole split into states, with its legend. */
export function StateBar({ parts, name }: { parts: { label: string; value: number; color: string }[]; name: string }) {
  const total = parts.reduce((sum, p) => sum + p.value, 0);
  return (
    <div>
      <div aria-hidden className="flex h-2.5 gap-0.5 overflow-hidden rounded-full bg-paper">{total > 0 && parts.filter((p) => p.value > 0).map((p) => <div key={p.label} className={cx("min-w-1.5", p.color)} style={{ flexGrow: p.value, flexBasis: 0 }} />)}</div>
      <ul aria-label={name} className="mt-4 space-y-2 text-sm">{parts.map((p) => (
        <li key={p.label} className="flex items-center gap-2.5"><span aria-hidden className={cx("size-2.5 rounded-sm", p.color)} /><span className="flex-1">{p.label}</span><span className="font-semibold tabular-nums">{p.value.toLocaleString("en-PH")}</span></li>
      ))}</ul>
    </div>
  );
}
