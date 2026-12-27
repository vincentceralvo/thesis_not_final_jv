import { TIME_ZONE } from "@/lib/env";

export const PRESETS = [["7", "Last 7 days"], ["30", "Last 30 days"], ["90", "Last 90 days"], ["365", "Last 12 months"], ["month", "This month"], ["year", "This year"]] as const;

/** A calendar day as YYYY-MM-DD, in the store's time zone whatever the device is set to. */
export const storeDay = (now: Date, zone = TIME_ZONE) => new Intl.DateTimeFormat("en-CA", { timeZone: zone, year: "numeric", month: "2-digit", day: "2-digit" }).format(now);

/** First and last day of a preset, both included. */
export function presetRange(preset: string, now = new Date()) {
  const date_to = storeDay(now);
  if (preset === "month") return { date_from: `${date_to.slice(0, 7)}-01`, date_to };
  if (preset === "year") return { date_from: `${date_to.slice(0, 4)}-01-01`, date_to };
  const first = new Date(`${date_to}T00:00:00Z`);
  first.setUTCDate(first.getUTCDate() - (Number(preset) - 1));
  return { date_from: first.toISOString().slice(0, 10), date_to };
}
