// Read each variable by its full name: Next.js replaces them at build time.
export const SUPABASE_URL = process.env.NEXT_PUBLIC_SUPABASE_URL ?? "";
export const SUPABASE_KEY = process.env.NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY ?? "";
export const API_URL = (process.env.NEXT_PUBLIC_API_URL ?? "").replace(/\/$/, "");
/** Same value as the API's BUSINESS_TIME_ZONE: dates mean the store's days on every device. */
export const TIME_ZONE = process.env.NEXT_PUBLIC_BUSINESS_TIME_ZONE || "Asia/Manila";
