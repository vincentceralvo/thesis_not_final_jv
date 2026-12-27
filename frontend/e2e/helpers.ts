import { execFileSync } from "node:child_process";
import { expect, type Browser, type Page } from "@playwright/test";

export const PASSWORD = "Password123";
const MAIL = "http://127.0.0.1:54324/api/v1";
let n = 0;
export const newEmail = (prefix = "e2e") => `${prefix}-${Date.now()}-${process.pid}-${n++}@example.com`;

/** Read the newest email to an address from the local mail catcher and return its link. */
export async function emailLink(to: string, subject: RegExp): Promise<string> {
  for (let i = 0; i < 40; i++) {
    const { messages } = await (await fetch(`${MAIL}/search?query=${encodeURIComponent(`to:"${to}"`)}`)).json();
    const message = messages.find((m: { Subject: string }) => subject.test(m.Subject));
    if (message) {
      const { HTML } = await (await fetch(`${MAIL}/message/${message.ID}`)).json();
      return /href="([^"]+)"/.exec(HTML)![1].replaceAll("&amp;", "&");
    }
    await new Promise((r) => setTimeout(r, 250));
  }
  throw new Error(`No email to ${to}`);
}

export async function register(page: Page, email: string, name = "Ana Cruz") {
  await page.goto("/register");
  await page.getByLabel("Full name").fill(name);
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password", { exact: true }).fill(PASSWORD);
  await page.getByLabel("Confirm password").fill(PASSWORD);
  await page.getByRole("checkbox").check();
  await page.getByRole("button", { name: "Create account" }).click();
  await expect(page.getByRole("heading", { name: "Check your email" })).toBeVisible();
}

export async function newCustomer(page: Page, name = "Ana Cruz") {
  const email = newEmail();
  await register(page, email, name);
  await page.goto(await emailLink(email, /confirm/i));
  await expect(page.getByRole("heading", { name: /Welcome/ })).toBeVisible();
  return email;
}

export async function signIn(page: Page, email: string, path = "/login", password = PASSWORD) {
  await page.goto(path);
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password", { exact: true }).fill(password);
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
}

export const manage = (...args: string[]) => execFileSync("../backend/.venv/bin/python", ["../backend/manage.py", ...args], { encoding: "utf8" });

/** Direct access to the local database, for test set-up only. */
export const sql = (query: string) => execFileSync("docker", ["compose", "-f", "../infra/local/compose.yaml", "exec", "-T", "db", "psql", "-U", "postgres", "-qAt", "-c", query], { encoding: "utf8" }).trim();

export async function staffPage(browser: Browser, who: "admin" | "manager" | "tailor") {
  const page = await (await browser.newContext({ baseURL: "http://localhost:3000" })).newPage();
  await signIn(page, `${who}@example.com`, "/admin/login");
  await expect(page).toHaveURL("/admin");
  return page;
}
