export type Errors = Record<string, string>;
const EMAIL = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

export const checkEmail = (value: string) => (EMAIL.test(value.trim()) ? undefined : "Enter a valid email address.");
export const checkPassword = (value: string) =>
  value.length < 8 ? "Use at least 8 characters." : !/[a-z]/i.test(value) || !/\d/.test(value) ? "Use at least one letter and one number." : undefined;

/** Keep only the failed checks. An empty result means the form is valid. */
export function collect(checks: Record<string, string | undefined | false>): Errors {
  return Object.fromEntries(Object.entries(checks).filter((entry): entry is [string, string] => Boolean(entry[1])));
}

/** Plain-language versions of Supabase Auth errors. */
export function authMessage(error: { code?: string; message: string; status?: number }): string {
  switch (error.code) {
    case "invalid_credentials": return "That email and password don't match. Try again or reset your password.";
    case "email_not_confirmed": return "Confirm your email first. Check your inbox for the link we sent.";
    case "over_email_send_rate_limit": return "Too many emails were sent. Wait a few minutes and try again.";
    case "over_request_rate_limit": return "Too many attempts. Wait a few minutes and try again.";
    case "weak_password": return "Choose a stronger password.";
    case "same_password": return "Choose a password that differs from your current one.";
    case "otp_expired": return "This link has expired or was already used. Request a new one.";
  }
  return error.status ? error.message : "We can't reach the sign-in service. Check your connection and try again.";
}

/** The quick check before an upload. The API checks the content itself. */
export const photoProblem = (file: Pick<File, "type" | "size">) =>
  !["image/jpeg", "image/png", "image/webp"].includes(file.type) ? "Use a JPEG, PNG or WebP photo."
    : file.size > 10 * 1024 * 1024 ? "This photo is larger than 10 MB. Choose a smaller one." : undefined;
