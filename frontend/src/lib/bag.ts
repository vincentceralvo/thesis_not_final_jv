"use client";
import { useSyncExternalStore } from "react";

/** The bag lives in this browser until the order is submitted. Prices shown here are re-read by the server. */
export type BagItem = {
  variant_id: string; slug: string; name: string; color: string; hex: string; size: string; price: string; image: string | null;
  quantity: number; max: number; made: boolean;
};
const KEY = "bag";
const EMPTY: BagItem[] = [];
let cache: { raw: string | null; items: BagItem[] } = { raw: null, items: EMPTY };

function read(): BagItem[] {
  const raw = localStorage.getItem(KEY);
  if (raw !== cache.raw) {
    let items = EMPTY;
    try { const parsed = JSON.parse(raw ?? "[]"); if (Array.isArray(parsed)) items = parsed; } catch { /* unreadable: start empty */ }
    cache = { raw, items };
  }
  return cache.items;
}
function write(items: BagItem[]) {
  localStorage.setItem(KEY, JSON.stringify(items));
  window.dispatchEvent(new Event("bag"));
}
function subscribe(notify: () => void) {
  window.addEventListener("bag", notify);
  window.addEventListener("storage", notify);
  return () => { window.removeEventListener("bag", notify); window.removeEventListener("storage", notify); };
}

export const useBag = () => useSyncExternalStore(subscribe, read, () => EMPTY);
export const bag = {
  add(item: BagItem) {
    const items = read();
    const same = items.find((i) => i.variant_id === item.variant_id);
    write(same
      ? items.map((i) => (i === same ? { ...item, quantity: Math.min(i.quantity + item.quantity, item.max) } : i))
      : [...items, item]);
  },
  setQuantity: (id: string, quantity: number) =>
    write(read().map((i) => (i.variant_id === id ? { ...i, quantity: Math.max(1, Math.min(quantity, i.max)) } : i))),
  remove: (id: string) => write(read().filter((i) => i.variant_id !== id)),
  clear: () => write([]),
};
