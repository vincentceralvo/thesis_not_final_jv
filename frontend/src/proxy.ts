import { createServerClient } from "@supabase/ssr";
import { NextResponse, type NextRequest } from "next/server";
import { SUPABASE_KEY, SUPABASE_URL } from "./lib/env";

const PRIVATE = /^\/(dashboard|try-on|skin-tone|recommendations|bag|custom-request|orders|purchases|profile|settings)(\/|$)/;

/**
 * Refresh the session cookie and send signed-out visitors to the right login page.
 * This is a convenience. Access is enforced by the Django API on every request.
 */
export async function proxy(request: NextRequest) {
  let response = NextResponse.next({ request });
  const client = createServerClient(SUPABASE_URL, SUPABASE_KEY, {
    cookies: {
      getAll: () => request.cookies.getAll(),
      setAll(items, headers) {
        items.forEach(({ name, value }) => request.cookies.set(name, value));
        response = NextResponse.next({ request });
        items.forEach(({ name, value, options }) => response.cookies.set(name, value, options));
        Object.entries(headers ?? {}).forEach(([key, value]) => response.headers.set(key, value));
      },
    },
  });
  const { data } = await client.auth.getClaims();
  const { pathname, search } = request.nextUrl;
  const admin = pathname.startsWith("/admin") && pathname !== "/admin/login";
  if (!data?.claims && (admin || PRIVATE.test(pathname))) {
    const url = request.nextUrl.clone();
    url.pathname = admin ? "/admin/login" : "/login";
    url.search = `?next=${encodeURIComponent(pathname + search)}`;
    const redirect = NextResponse.redirect(url);
    response.cookies.getAll().forEach((cookie) => redirect.cookies.set(cookie));
    return redirect;
  }
  return response;
}

export const config = { matcher: ["/((?!_next/static|_next/image|favicon|.*\\.(?:png|jpg|svg|ico|webp)$).*)"] };
