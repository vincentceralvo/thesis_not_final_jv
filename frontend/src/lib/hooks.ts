"use client";
import { useQuery } from "@tanstack/react-query";
import { api, ApiError } from "./api";
import { supabase } from "./supabase/client";
import { bag } from "./bag";
import type { Me, Store } from "./types";

/** The signed-in person, or null when signed out. */
export function useMe() {
  return useQuery({
    queryKey: ["me"],
    queryFn: async () => {
      const { data } = await supabase().auth.getSession();
      if (!data.session) return null;
      try {
        return await api<Me>("me");
      } catch (error) {
        if (error instanceof ApiError && error.status === 401) {
          await supabase().auth.signOut({ scope: "local" });
          return null;
        }
        throw error;
      }
    },
    staleTime: 60_000,
  });
}

export function useStore() {
  const { data } = useQuery({ queryKey: ["store"], queryFn: () => api<Store>("store"), staleTime: 600_000 });
  return data ?? { store_name: "Taupe Atelier", currency: "PHP", pickup_address: "", contact_email: "", privacy_policy_version: "", tryon_retention_days: 30 };
}

export async function signOut(to = "/") {
  await supabase().auth.signOut({ scope: "local" });
  bag.clear();
  window.location.assign(to); // full reload, so no private data stays in memory
}
