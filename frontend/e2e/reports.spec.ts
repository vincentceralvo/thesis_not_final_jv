import { readFileSync } from "node:fs";
import { expect, test } from "@playwright/test";
import { staffPage } from "./helpers";

test("dashboard and reports: figures, period, filters, exports", async ({ browser }) => {
  const page = await staffPage(browser, "manager");
  await expect(page.getByRole("heading", { name: "Recorded sales" })).toBeVisible();
  await expect(page.getByText("Inventory value")).toBeVisible();
  await page.getByRole("button", { name: "Show as table" }).click();
  await expect(page.getByRole("region", { name: "Recorded sales" }).getByRole("row")).toHaveCount(31);
  await page.getByLabel("Period").selectOption("7");
  await expect(page.getByRole("region", { name: "Recorded sales" }).getByRole("row")).toHaveCount(8);
  await page.getByRole("link", { name: "Low or out of stock" }).click();
  await expect(page.getByRole("combobox", { name: "Stock level" })).toHaveValue("low");

  await page.getByRole("navigation", { name: "Admin" }).getByRole("link", { name: "Reports" }).click();
  await expect(page.getByRole("heading", { name: "Sales", exact: true })).toBeVisible();
  await page.getByLabel("Show by").selectOption("month");
  await expect(page.getByText("Best month")).toBeVisible();
  for (const name of ["Best-selling products", "Customer purchase histories", "Inventory", "Low stock", "Order status", "Production progress", "Transactions"]) {
    await page.getByRole("button", { name, exact: true }).click();
    await expect(page.getByRole("heading", { name, exact: true, level: 2 })).toBeVisible();
    await expect(page.getByRole("region", { name, exact: true }).or(page.getByText("No records match these filters"))).toBeVisible();
  }
  await page.getByRole("button", { name: "Inventory", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Inventory", exact: true })).toBeVisible();
  await page.getByRole("searchbox").fill("linen shirt sage");
  await expect(page.getByRole("region", { name: "Inventory" }).getByRole("row")).toHaveCount(6);
  for (const [button, type] of [["Export CSV", "csv"], ["Export PDF", "pdf"]]) {
    const waiting = page.waitForEvent("download");
    await page.getByRole("button", { name: button }).click();
    const file = await waiting;
    expect(file.suggestedFilename()).toMatch(new RegExp(`^inventory-\\d{4}-\\d\\d-\\d\\d\\.${type}$`));
    const content = readFileSync((await file.path())!);
    if (type === "csv") expect(content.toString().trim().split("\n")).toHaveLength(6);
    else expect(content.subarray(0, 4).toString()).toBe("%PDF");
  }
});

test("production staff see only their own jobs on the dashboard", async ({ browser }) => {
  const page = await staffPage(browser, "tailor");
  await expect(page.getByRole("heading", { name: "My production jobs" })).toBeVisible();
  await expect(page.getByText("Recorded sales")).toHaveCount(0);
  await page.goto("/admin/reports");
  await expect(page.getByRole("heading", { name: /don.t have access/ })).toBeVisible();
});
