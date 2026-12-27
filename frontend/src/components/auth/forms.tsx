"use client";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState, type FormEvent } from "react";
import { api } from "@/lib/api";
import { safeNext } from "@/lib/format";
import { signOut } from "@/lib/hooks";
import { supabase } from "@/lib/supabase/client";
import type { Me } from "@/lib/types";
import { authMessage, checkEmail, checkPassword, collect, type Errors } from "@/lib/validation";
import { Button, Check, Notice, TextField } from "../ui";

const values = (event: FormEvent<HTMLFormElement>) => {
  event.preventDefault();
  return Object.fromEntries(new FormData(event.currentTarget)) as Record<string, string>;
};
const callback = (next: string) => `${window.location.origin}/auth/callback?next=${encodeURIComponent(next)}`;
const linkClass = "font-semibold underline underline-offset-4";

function useForm() {
  const [errors, setErrors] = useState<Errors>({});
  const [failure, setFailure] = useState("");
  const [busy, setBusy] = useState(false);
  /** Run `action` if the checks pass, and show whatever it throws or returns as an error. */
  async function run(checks: Record<string, string | undefined | false>, action: () => Promise<string | void>) {
    const found = collect(checks);
    setErrors(found);
    setFailure("");
    if (Object.keys(found).length) return;
    setBusy(true);
    try {
      const message = await action();
      if (message) setFailure(message);
    } catch (error) {
      setFailure(error instanceof Error ? error.message : "Something went wrong. Please try again.");
    } finally {
      setBusy(false);
    }
  }
  return { errors, failure, busy, run };
}

export function LoginForm({ portal }: { portal: "client" | "admin" }) {
  const { errors, failure, busy, run } = useForm();
  const [unconfirmed, setUnconfirmed] = useState("");
  const [resent, setResent] = useState("");
  const params = useSearchParams();
  const router = useRouter();
  const queries = useQueryClient();
  const submit = (event: FormEvent<HTMLFormElement>) => {
    const { email, password } = values(event);
    setUnconfirmed("");
    return run({ email: checkEmail(email), password: !password && "Enter your password." }, async () => {
      const { error } = await supabase().auth.signInWithPassword({ email: email.trim(), password });
      if (error) {
        if (error.code === "email_not_confirmed") setUnconfirmed(email.trim());
        return authMessage(error);
      }
      try {
        const me = await api<Me>("me");
        if (portal === "admin" && !me.role.is_staff) {
          await supabase().auth.signOut({ scope: "local" });
          return "This account does not have staff access. Use the customer sign-in page.";
        }
        queries.setQueryData(["me"], me);
        const next = safeNext(params.get("next"), me.role.is_staff ? "/admin" : "/dashboard");
        router.replace(next.startsWith("/admin") && !me.role.is_staff ? "/dashboard" : next);
      } catch (error) {
        await supabase().auth.signOut({ scope: "local" });
        throw error;
      }
    });
  };
  const resend = async () => {
    const { error } = await supabase().auth.resend({ type: "signup", email: unconfirmed, options: { emailRedirectTo: callback("/dashboard") } });
    setResent(error ? authMessage(error) : "We sent a new confirmation link.");
  };
  return (
    <>
      <h1 className="text-4xl">{portal === "admin" ? "Staff sign-in" : "Welcome back"}</h1>
      <p className="mt-2 text-ink-soft">{portal === "admin" ? "For authorized staff only." : "Sign in to see your orders, try-ons and colors."}</p>
      <form noValidate onSubmit={submit} className="mt-8 space-y-5">
        {failure && <Notice tone="bad">{failure}{unconfirmed && <> <button type="button" onClick={resend} className={linkClass}>Send a new link</button></>}</Notice>}
        {resent && <Notice>{resent}</Notice>}
        <TextField label="Email" name="email" type="email" autoComplete="email" error={errors.email} />
        <TextField label="Password" name="password" type="password" autoComplete="current-password" error={errors.password} />
        <Button type="submit" busy={busy} className="w-full">Sign in</Button>
      </form>
      <div className="mt-6 flex flex-wrap justify-between gap-3 text-sm">
        <Link href="/forgot-password" className={linkClass}>Forgot your password?</Link>
        {portal === "client" && <Link href="/register" className={linkClass}>Create an account</Link>}
      </div>
    </>
  );
}

export function RegisterForm() {
  const { errors, failure, busy, run } = useForm();
  const [sentTo, setSentTo] = useState("");
  const router = useRouter();
  const submit = (event: FormEvent<HTMLFormElement>) => {
    const v = values(event);
    return run({
      full_name: !v.full_name.trim() && "Enter your name.", email: checkEmail(v.email), password: checkPassword(v.password),
      confirm: v.confirm !== v.password && "The passwords don't match.", terms: !v.terms && "Please read and accept this to continue.",
    }, async () => {
      const { data, error } = await supabase().auth.signUp({
        email: v.email.trim(), password: v.password,
        options: { data: { full_name: v.full_name.trim() }, emailRedirectTo: callback("/dashboard") },
      });
      if (error) return authMessage(error);
      if (data.session) router.replace("/dashboard"); // only when email confirmation is turned off in Supabase
      else setSentTo(v.email.trim());
    });
  };
  if (sentTo)
    return (
      <>
        <h1 className="text-4xl">Check your email</h1>
        <p className="mt-3 leading-relaxed text-ink-soft">We sent a confirmation link to <strong className="text-ink">{sentTo}</strong>. Open it to finish creating your account. If you already have an account with this email, <Link href="/login" className={linkClass}>sign in</Link> instead.</p>
      </>
    );
  return (
    <>
      <h1 className="text-4xl">Create your account</h1>
      <p className="mt-2 text-ink-soft">Already have one? <Link href="/login" className={linkClass}>Sign in</Link></p>
      <form noValidate onSubmit={submit} className="mt-8 space-y-5">
        {failure && <Notice tone="bad">{failure}</Notice>}
        <TextField label="Full name" name="full_name" autoComplete="name" maxLength={120} error={errors.full_name} />
        <TextField label="Email" name="email" type="email" autoComplete="email" error={errors.email} />
        <TextField label="Password" name="password" type="password" autoComplete="new-password" error={errors.password} hint="At least 8 characters, with a letter and a number." />
        <TextField label="Confirm password" name="confirm" type="password" autoComplete="new-password" error={errors.confirm} />
        <div>
          <Check name="terms" label={<>I have read <Link href="/privacy" className={linkClass} target="_blank">how my data is used</Link>.</>} />
          {errors.terms && <p role="alert" className="mt-1.5 text-sm text-bad">{errors.terms}</p>}
        </div>
        <Button type="submit" busy={busy} className="w-full">Create account</Button>
      </form>
    </>
  );
}

export function ForgotPasswordForm() {
  const { errors, failure, busy, run } = useForm();
  const [sent, setSent] = useState(false);
  const submit = (event: FormEvent<HTMLFormElement>) => {
    const { email } = values(event);
    return run({ email: checkEmail(email) }, async () => {
      const { error } = await supabase().auth.resetPasswordForEmail(email.trim(), { redirectTo: callback("/reset-password") });
      if (error) return authMessage(error);
      setSent(true);
    });
  };
  return (
    <>
      <h1 className="text-4xl">Reset your password</h1>
      {sent ? <p className="mt-3 text-ink-soft">If an account uses that email, a reset link is on its way. Open it on this device.</p> : (
        <form noValidate onSubmit={submit} className="mt-8 space-y-5">
          {failure && <Notice tone="bad">{failure}</Notice>}
          <TextField label="Email" name="email" type="email" autoComplete="email" error={errors.email} />
          <Button type="submit" busy={busy} className="w-full">Send reset link</Button>
        </form>
      )}
      <Link href="/login" className={`mt-6 inline-block text-sm ${linkClass}`}>Back to sign in</Link>
    </>
  );
}

/** Set a new password. Works from a reset link, an invitation, or Account settings (which asks for the current one). */
export function NewPasswordForm({ askCurrent, onDone }: { askCurrent?: string; onDone: () => void }) {
  const { errors, failure, busy, run } = useForm();
  const submit = (event: FormEvent<HTMLFormElement>) => {
    const v = values(event);
    const form = event.currentTarget;
    return run({
      current: Boolean(askCurrent) && !v.current && "Enter your current password.", password: checkPassword(v.password),
      confirm: v.confirm !== v.password && "The passwords don't match.",
    }, async () => {
      const auth = supabase().auth;
      if (askCurrent) {
        const { error } = await auth.signInWithPassword({ email: askCurrent, password: v.current });
        if (error) return error.code === "invalid_credentials" ? "Your current password is not correct." : authMessage(error);
      }
      const { error } = await auth.updateUser({ password: v.password });
      if (error) return authMessage(error);
      await auth.signOut({ scope: "others" });
      form.reset();
      onDone();
    });
  };
  return (
    <form noValidate onSubmit={submit} className="space-y-5">
      {failure && <Notice tone="bad">{failure}</Notice>}
      {askCurrent && <TextField label="Current password" name="current" type="password" autoComplete="current-password" error={errors.current} />}
      <TextField label="New password" name="password" type="password" autoComplete="new-password" error={errors.password} hint="At least 8 characters, with a letter and a number." />
      <TextField label="Confirm new password" name="confirm" type="password" autoComplete="new-password" error={errors.confirm} />
      <Button type="submit" busy={busy}>Save password</Button>
    </form>
  );
}

export function ResetPassword() {
  const router = useRouter();
  const [state, setState] = useState<"checking" | "ready" | "none">("checking");
  useEffect(() => { supabase().auth.getSession().then(({ data }) => setState(data.session ? "ready" : "none")); }, []);
  return (
    <>
      <h1 className="mb-8 text-4xl">Choose a new password</h1>
      {state === "ready" && <NewPasswordForm onDone={async () => router.replace((await api<Me>("me")).role.is_staff ? "/admin" : "/dashboard")} />}
      {state === "none" && <Notice tone="bad">This link has expired or was already used. <Link href="/forgot-password" className={linkClass}>Request a new one</Link></Notice>}
      {state === "ready" && <button type="button" className={`mt-6 text-sm ${linkClass}`} onClick={() => signOut("/login")}>Cancel</button>}
    </>
  );
}

/** Finish an email link: PKCE code, token hash, or the fragment used by invitations. */
export function AuthCallback() {
  const [failure, setFailure] = useState("");
  const started = useRef(false); // links work once, and React runs effects twice in development
  useEffect(() => {
    if (started.current) return;
    started.current = true;
    (async () => {
      const auth = supabase().auth;
      const params = new URLSearchParams(window.location.search);
      const hash = new URLSearchParams(window.location.hash.slice(1));
      const next = safeNext(params.get("next"), "/dashboard");
      const problem = params.get("error_code") ?? hash.get("error_code");
      const code = params.get("code"), token = params.get("token_hash"), access = hash.get("access_token"), refresh = hash.get("refresh_token");
      window.history.replaceState(null, "", "/auth/callback"); // keep tokens out of browser history
      let error: { code?: string; message: string; status?: number } | null = null;
      if (problem) error = { code: problem, message: "This link did not work.", status: 400 };
      else if (code) error = (await auth.exchangeCodeForSession(code)).error;
      else if (token) error = (await auth.verifyOtp({ token_hash: token, type: (params.get("type") ?? "email") as "email" })).error;
      else if (access && refresh) error = (await auth.setSession({ access_token: access, refresh_token: refresh })).error;
      else error = { message: "This link is incomplete.", status: 400 };
      if (!error) return window.location.replace(next);
      setFailure(code && !problem
        ? "Your email link was accepted, but it was opened in a different browser from the one you started in. If you were confirming your email, sign in now. If you were resetting your password, request the link again from this browser."
        : authMessage(error));
    })();
  }, []);
  return failure ? (
    <><h1 className="mb-6 text-4xl">We couldn&apos;t sign you in</h1><Notice tone="bad">{failure}</Notice><Link href="/login" className={`mt-6 inline-block ${linkClass}`}>Go to sign in</Link></>
  ) : <p role="status" className="text-ink-soft">Finishing sign-in…</p>;
}
