import { expect, test } from "@playwright/test";
import { newCustomer, staffPage } from "./helpers";

test("the whole journey: colors, try-on, order, production, pickup, payment, reports", async ({ page, browser }) => {
  test.setTimeout(120_000);
  const name = `Journey ${Date.now()}`;
  await newCustomer(page, name);
  await page.getByRole("link", { name: /Find your colors/ }).click();
  await page.getByRole("checkbox").check();
  await page.getByRole("button", { name: "Agree and continue" }).click();
  await page.getByLabel("Add a photo of your face").setInputFiles("../backend/tests/fixtures/face.jpg");
  await page.getByRole("button", { name: "Find my colors" }).click();
  await page.getByRole("button", { name: "Cool", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Cool undertone" })).toBeVisible();
  await page.getByRole("link", { name: /Tailored Blazer/ }).click();

  await page.getByRole("button", { name: "Navy", exact: true }).click();
  await page.getByRole("link", { name: "Try it on" }).click();
  await page.getByRole("checkbox").check();
  await page.getByRole("button", { name: "Agree and continue" }).click();
  await page.getByLabel("Add your photo").setInputFiles("../backend/tests/fixtures/person.jpg");
  await page.getByRole("button", { name: "Create preview" }).click();
  await expect(page.getByRole("img", { name: /Generated preview/ })).toBeVisible({ timeout: 40_000 });
  await page.getByRole("link", { name: "View garment" }).click();

  await page.getByRole("button", { name: "Navy", exact: true }).click();
  await page.getByRole("button", { name: "M", exact: true }).click();
  await page.getByRole("button", { name: "Add to bag" }).click();
  await page.getByRole("link", { name: "Bag, 1 item" }).click();
  await page.getByRole("button", { name: "Submit order" }).click();
  await expect(page).toHaveURL(/\/orders\/[0-9a-f-]{36}/);
  const order = page.url();
  const number = await page.getByRole("heading", { level: 1 }).innerText();

  const manager = await staffPage(browser, "manager");
  const openOrder = async () => { await manager.goto("/admin/orders"); await manager.getByRole("searchbox").fill(number); await manager.getByRole("link", { name: number }).click(); };
  const step = async (button: string) => {
    await manager.getByRole("button", { name: button }).click();
    await manager.getByRole("dialog").getByRole("button", { name: button }).click();
    await expect(manager.getByRole("dialog")).toBeHidden();
  };
  await openOrder();
  await step("Confirm order");
  await manager.getByRole("link", { name: "Open job and assign staff" }).click();
  await manager.getByRole("checkbox", { name: /Teo Reyes/ }).check();
  await manager.getByRole("button", { name: "Save plan" }).click();
  await expect(manager.getByText("Plan saved")).toBeVisible();

  const tailor = await staffPage(browser, "tailor");
  await tailor.goto("/admin/production");
  await tailor.getByRole("searchbox").fill(number);
  await tailor.getByRole("link", { name: number }).click();
  for (const [status, progress] of [["in_progress", "50"], ["quality_check", "90"]]) {
    await tailor.getByLabel("Status").selectOption(status);
    const slider = tailor.getByLabel(/^Progress:/);
    if (await slider.isEnabled()) await slider.fill(progress);
    await tailor.getByRole("button", { name: "Record update" }).click();
    await expect(tailor.getByRole("progressbar", { name: "Progress" })).toHaveAttribute("aria-valuenow", progress);
  }
  await page.goto(order);
  await expect(page.getByText("Quality checking").first()).toBeVisible();

  await openOrder();
  await step("Mark ready for pickup");
  await manager.getByRole("button", { name: "Record payment" }).click();
  await manager.getByRole("dialog").getByRole("button", { name: "Record payment" }).click();
  await expect(manager.getByRole("dialog")).toBeHidden();
  await step("Mark completed");

  await page.reload();
  await expect(page.getByText("Completed").first()).toBeVisible();
  await expect(page.getByText("Paid", { exact: true }).first()).toBeVisible();

  await manager.goto("/admin/reports?report=purchases");
  await manager.getByRole("searchbox").fill(name);
  const row = manager.getByRole("region", { name: "Customer purchase histories" }).getByRole("row").filter({ hasText: number });
  await expect(row).toContainText("1 × Tailored Blazer");
  await expect(row).toContainText("₱4,800.00");
});
