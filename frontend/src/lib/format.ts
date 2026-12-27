export function money(value: string | number | null | undefined, currency = "PHP") {
  if (value === null || value === undefined) return "–";
  return new Intl.NumberFormat("en-PH", { style: "currency", currency }).format(Number(value));
}
export const date = (value: string | null | undefined) =>
  value ? new Intl.DateTimeFormat("en-PH", { dateStyle: "medium" }).format(new Date(value)) : "–";
export const dateTime = (value: string | null | undefined) =>
  value ? new Intl.DateTimeFormat("en-PH", { dateStyle: "medium", timeStyle: "short" }).format(new Date(value)) : "–";
export const label = (key: string) => {
  const text = key.replaceAll("_", " ");
  return text.charAt(0).toUpperCase() + text.slice(1);
};
/** Only follow redirects to pages of this site. */
export function safeNext(next: string | null | undefined, fallback: string) {
  if (!next || !next.startsWith("/")) return fallback;
  const base = "http://site.invalid";
  try {
    const url = new URL(next, base);
    return url.origin === base ? url.pathname + url.search + url.hash : fallback;
  } catch {
    return fallback;
  }
}
