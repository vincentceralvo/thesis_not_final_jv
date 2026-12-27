import type { Tone } from "@/components/ui";

const TONE: Record<string, Tone> = {
  pending: "warn", confirmed: "neutral", in_production: "neutral", quality_checking: "neutral", ready_for_pickup: "good", completed: "good", cancelled: "bad",
  unpaid: "bad", partially_paid: "warn", paid: "good", refunded: "neutral",
  submitted: "warn", under_review: "neutral", quoted: "warn", accepted: "good", rejected: "bad",
  queued: "neutral", in_progress: "neutral", on_hold: "warn", quality_check: "neutral", done: "good",
  draft: "neutral", active: "good", archived: "bad", processing: "neutral", failed: "bad", in_stock: "good", low: "warn", out_of_stock: "bad",
};
export const tone = (status: string): Tone => TONE[status] ?? "neutral";
export const TYPE_LABEL: Record<string, string> = { ready_made: "Ready-made", made_to_order: "Made-to-order", custom: "Custom" };
export const METHODS = { cash: "Cash", bank_transfer: "Bank transfer", e_wallet: "E-wallet", card_terminal: "Card terminal", other: "Other" } as const;
