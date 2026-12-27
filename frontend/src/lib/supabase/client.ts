import { createBrowserClient } from "@supabase/ssr";
import { SUPABASE_KEY, SUPABASE_URL } from "../env";

/** Browser client. Used for sign-in only: all business data goes through the Django API. */
export const supabase = () =>
  // The callback page reads links itself, because invitations and sign-ups use different link formats.
  createBrowserClient(SUPABASE_URL, SUPABASE_KEY, { auth: { detectSessionInUrl: false } });
