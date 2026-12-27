import { expect, test } from "@playwright/test";
import { emailLink, manage, newCustomer, newEmail, PASSWORD, register, signIn } from "./helpers";

test("register, confirm email, edit profile, sign out, sign in", async ({ page }) => {
  const email = newEmail();
  await register(page, email);
  await signIn(page, email);
  await expect(page.getByText("Confirm your email first")).toBeVisible();
  await page.goto(await emailLink(email, /confirm/i));
  await expect(page.getByRole("heading", { name: "Welcome, Ana" })).toBeVisible();

  await page.goto("/profile");
  await page.getByLabel("Phone").fill("+63 917 123 4567");
  await page.getByRole("button", { name: "Save changes" }).click();
  await expect(page.getByText("Profile saved")).toBeVisible();
  await page.reload();
  await expect(page.getByLabel("Phone")).toHaveValue("+63 917 123 4567");

  await page.getByRole("button", { name: "Open menu" }).click();
  await page.getByRole("button", { name: "Sign out" }).click();
  await expect(page).toHaveURL("/");
  await page.goto("/profile");
  await expect(page).toHaveURL(/\/login\?next=%2Fprofile/);
  await signIn(page, email, "/login?next=%2Fprofile");
  await expect(page).toHaveURL("/profile");
});

test("form checks run before anything is sent", async ({ page }) => {
  await page.goto("/register");
  await page.getByLabel("Email").fill("nope");
  await page.getByLabel("Password", { exact: true }).fill("short");
  await page.getByRole("button", { name: "Create account" }).click();
  for (const text of ["Enter your name.", "Enter a valid email address.", "Use at least 8 characters.", "The passwords don't match.", "Please read and accept this to continue."])
    await expect(page.getByText(text, { exact: true })).toBeVisible();
});

test("wrong password is refused", async ({ page }) => {
  await signIn(page, "nobody@example.com");
  await expect(page.getByText("That email and password don't match")).toBeVisible();
});

test("reset a forgotten password", async ({ page }) => {
  const email = await newCustomer(page);
  await page.context().clearCookies();
  await page.goto("/forgot-password");
  await page.getByLabel("Email").fill(email);
  await page.getByRole("button", { name: "Send reset link" }).click();
  await expect(page.getByText("reset link is on its way")).toBeVisible();
  await page.goto(await emailLink(email, /reset/i));
  await page.getByLabel("New password", { exact: true }).fill("Different456");
  await page.getByLabel("Confirm new password").fill("Different456");
  await page.getByRole("button", { name: "Save password" }).click();
  await expect(page.getByRole("heading", { name: /Welcome/ })).toBeVisible();
  await page.context().clearCookies();
  await signIn(page, email, "/login", "Different456");
  await expect(page.getByRole("heading", { name: /Welcome/ })).toBeVisible();
});

test("customers cannot enter the admin portal", async ({ page }) => {
  await page.goto("/admin/staff");
  await expect(page).toHaveURL(/\/admin\/login/);
  const email = await newCustomer(page);
  await page.goto("/admin/staff");
  await expect(page.getByText("You don't have access to this page")).toBeVisible();
  await page.context().clearCookies();
  await signIn(page, email, "/admin/login");
  await expect(page.getByText("does not have staff access")).toBeVisible();
});

test("administrator invites a manager, who sets a password and gets only manager pages", async ({ page, browser }) => {
  const admin = await newCustomer(page, "Admin Person");
  manage("make_admin", admin);
  await page.context().clearCookies();
  await signIn(page, admin, "/admin/login");
  await expect(page).toHaveURL("/admin");
  await page.getByRole("navigation", { name: "Admin" }).getByRole("link", { name: "Staff and roles" }).click();
  await page.getByRole("button", { name: "Invite staff" }).click();
  const staff = newEmail("staff");
  const dialog = page.getByRole("dialog");
  await dialog.getByLabel("Full name").fill("Mara Santos");
  await dialog.getByLabel("Email").fill(staff);
  await dialog.getByLabel("Role").selectOption({ label: "Manager" });
  await dialog.getByRole("button", { name: "Send invitation" }).click();
  await expect(page.getByText("Invitation sent")).toBeVisible();

  const other = await (await browser.newContext({ baseURL: "http://localhost:3000" })).newPage();
  await other.goto(await emailLink(staff, /invited/i));
  await other.getByLabel("New password", { exact: true }).fill(PASSWORD);
  await other.getByLabel("Confirm new password").fill(PASSWORD);
  await other.getByRole("button", { name: "Save password" }).click();
  await expect(other).toHaveURL("/admin");
  await other.context().clearCookies();
  await signIn(other, staff, "/admin/login");
  await expect(other).toHaveURL("/admin");
  await expect(other.getByRole("navigation", { name: "Admin" }).getByRole("link", { name: "Staff and roles" })).toHaveCount(0);
  await other.goto("/admin/staff");
  await expect(other.getByText("You don't have access to this page")).toBeVisible();

  await page.goto("/admin/audit-logs");
  await page.getByLabel("Search").fill(admin);
  await expect(page.getByRole("cell", { name: "user.invite" })).toBeVisible();
});

test("photo consent can be given and withdrawn", async ({ page }) => {
  await newCustomer(page);
  await page.goto("/settings");
  await page.getByRole("button", { name: "Give consent for Virtual try-on" }).click();
  await expect(page.getByRole("button", { name: "Withdraw consent for Virtual try-on" })).toBeVisible();
  await page.getByRole("button", { name: "Withdraw consent for Virtual try-on" }).click();
  await expect(page.getByRole("button", { name: "Give consent for Virtual try-on" })).toBeVisible();
});

for (const width of [360, 768]) {
  test(`no sideways scrolling at ${width}px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 800 });
    for (const path of ["/", "/login", "/register", "/privacy", "/admin/login"]) {
      await page.goto(path);
      expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth), path).toBe(true);
    }
  });
}
