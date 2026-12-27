import { expect, test } from "@playwright/test";
import { newCustomer, staffPage } from "./helpers";

const png = Buffer.from("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==", "base64");

test("ready-made order: bag, submit, confirm, pay, complete", async ({ page, browser }) => {
  await newCustomer(page, "Rina Lopez");
  await page.goto("/catalog?search=cotton+tee");
  await page.getByRole("link", { name: /Everyday Cotton Tee/ }).click();
  await page.getByRole("button", { name: "Add to bag" }).click();
  await expect(page.getByText("Choose a size first.")).toBeVisible();
  await page.getByRole("button", { name: "Charcoal", exact: true }).click();
  await page.getByRole("button", { name: "L", exact: true }).click();
  await page.getByRole("button", { name: "One more" }).click();
  await page.getByRole("button", { name: "Add to bag" }).click();
  await page.getByRole("link", { name: "Bag, 2 items" }).click();
  await page.getByLabel("Note for the store").fill("Please fold, not hang");
  await page.getByRole("button", { name: "Submit order" }).click();
  await expect(page).toHaveURL(/\/orders\/[0-9a-f-]{36}/);
  const number = await page.getByRole("heading", { level: 1 }).innerText();

  const staff = await staffPage(browser, "manager");
  await staff.getByRole("navigation", { name: "Admin" }).getByRole("link", { name: "Orders" }).click();
  await staff.getByRole("searchbox").fill(number);
  await staff.getByRole("link", { name: number }).click();
  await expect(staff.getByText("Please fold, not hang")).toBeVisible();
  const step = async (button: string, confirm = button) => {
    await staff.getByRole("button", { name: button }).click();
    await staff.getByRole("dialog").getByRole("button", { name: confirm }).click();
    await expect(staff.getByRole("dialog")).toBeHidden();
  };
  await step("Confirm order");
  await staff.getByRole("button", { name: "Record payment" }).click();
  await staff.getByRole("dialog").getByLabel("Amount").fill("2000");
  await staff.getByRole("dialog").getByRole("button", { name: "Record payment" }).click();
  await expect(staff.getByText("more than the balance")).toBeVisible();
  await staff.getByRole("dialog").getByLabel("Amount").fill("1180");
  await staff.getByRole("dialog").getByRole("button", { name: "Record payment" }).click();
  await expect(staff.getByRole("dialog")).toBeHidden();
  await step("Mark ready for pickup");
  await step("Mark completed");
  await staff.goto("/admin/inventory-movements");
  await staff.getByRole("searchbox").fill(number);
  await expect(staff.getByRole("row").filter({ hasText: number }).getByRole("cell", { name: "−2" })).toBeVisible();

  await page.reload();
  const tracking = page.locator("section", { has: page.getByRole("heading", { name: "Tracking" }) });
  await expect(tracking.getByRole("listitem")).toHaveCount(4);
  await page.goto("/purchases");
  await expect(page.getByRole("cell", { name: number })).toBeVisible();
});

test("custom request: ask, quote, accept, produce", async ({ page, browser }) => {
  await newCustomer(page, "Carlo Diaz");
  await page.goto("/custom-request");
  await page.getByRole("button", { name: "Send request" }).click();
  await expect(page.getByText("Give it a short name.")).toBeVisible();
  const title = `Barong ${Date.now()}`;
  await page.getByLabel("What would you like?").fill(title);
  await page.getByLabel("Describe it").fill("Long sleeves with light embroidery on the front");
  await page.getByLabel("Chest").fill("98");
  await page.getByLabel(/Reference photos/).setInputFiles({ name: "tiny.png", mimeType: "image/png", buffer: png });
  await page.getByRole("button", { name: "Send request" }).click();
  await expect(page.getByText(/some photos were not added.*too small/)).toBeVisible();

  const staff = await staffPage(browser, "manager");
  await staff.goto("/admin/custom-requests");
  await staff.getByRole("link", { name: title }).click();
  await staff.getByLabel("Price per piece").fill("3500");
  await staff.getByLabel("Message to the customer").fill("Ready in two weeks");
  await staff.getByRole("button", { name: "Send quote" }).click();
  await expect(staff.getByText("Quote sent")).toBeVisible();

  await page.reload();
  await expect(page.getByText("Ready in two weeks")).toBeVisible();
  await page.getByRole("button", { name: "Accept and order" }).click();
  await expect(page).toHaveURL(/\/orders\//);
  const number = await page.getByRole("heading", { level: 1 }).innerText();

  await staff.goto("/admin/orders");
  await staff.getByRole("link", { name: number }).click();
  await staff.getByRole("button", { name: "Confirm order" }).click();
  await staff.getByRole("dialog").getByRole("button", { name: "Confirm order" }).click();
  await staff.getByRole("link", { name: "Open job and assign staff" }).click();
  await staff.getByRole("checkbox", { name: /Teo Reyes/ }).check();
  await staff.getByRole("button", { name: "Save plan" }).click();
  await expect(staff.getByText("Plan saved")).toBeVisible();

  const tailor = await staffPage(browser, "tailor");
  await expect(tailor.getByRole("navigation", { name: "Admin" }).getByRole("link", { name: "Customers" })).toHaveCount(0);
  await tailor.goto("/admin/production");
  await tailor.getByRole("link", { name: number }).click();
  await expect(tailor.getByText("98 cm")).toBeVisible();
  await tailor.getByLabel(/^Progress:/).fill("40");
  await tailor.getByLabel("Note").fill("Fabric is cut");
  await tailor.getByLabel("Show this update to the customer").check();
  await tailor.getByRole("button", { name: "Record update" }).click();
  await expect(tailor.getByText("Update recorded")).toBeVisible();

  await page.reload();
  await expect(page.getByRole("progressbar")).toHaveAttribute("aria-valuenow", "40");
  await expect(page.getByText("Fabric is cut").first()).toBeVisible();
});

test("add a product and publish it", async ({ page, browser }) => {
  const staff = await staffPage(browser, "manager");
  const name = `Test Jacket ${Date.now()}`;
  await staff.goto("/admin/products/new");
  await staff.getByLabel("Name").fill(name);
  await staff.getByLabel("Category").selectOption({ label: "Tops" });
  await staff.getByLabel("Price").fill("999");
  await staff.getByRole("button", { name: "Create draft" }).click();
  await expect(staff.getByRole("heading", { name })).toBeVisible();
  await staff.getByRole("button", { name: "Publish" }).click();
  await expect(staff.getByText("Add a size and color and an image before publishing.")).toBeVisible();
  await staff.getByRole("button", { name: "Add", exact: true }).click();
  const dialog = staff.getByRole("dialog");
  await dialog.getByRole("checkbox", { name: "Navy" }).check();
  await dialog.getByRole("checkbox", { name: "M", exact: true }).check();
  await dialog.getByRole("button", { name: "Add" }).click();
  await staff.getByLabel("Product photos").setInputFiles("e2e/fixtures/garment.jpg");
  await expect(staff.getByText("Main photo")).toBeVisible();
  await staff.getByRole("button", { name: "Publish" }).click();
  await expect(staff.getByRole("button", { name: "Unpublish" })).toBeVisible();

  await page.goto(`/catalog?search=${encodeURIComponent(name)}`);
  await expect(page.getByText("Nothing matches yet")).toBeVisible(); // no stock yet
  await staff.goto("/admin/inventory");
  await staff.getByRole("searchbox").fill(name);
  await staff.getByRole("button", { name: `Update stock of ${name}, Navy, M` }).click();
  await staff.getByLabel("Quantity").fill("4");
  await staff.getByLabel("Reason").fill("First delivery");
  await staff.getByRole("button", { name: "Record", exact: true }).click();
  await expect(staff.getByText("Stock is now 4")).toBeVisible();
  await page.reload();
  await expect(page.getByRole("link", { name: new RegExp(name) })).toBeVisible();
  await staff.goto("/admin/products");
  await staff.getByRole("searchbox").fill(name);
  await staff.getByRole("link", { name: new RegExp(name) }).click();
  await staff.getByRole("button", { name: "Archive" }).click();
  await expect(staff.getByText("Archived", { exact: true }).first()).toBeVisible();
});

test("catalog filters work together and survive a reload", async ({ page }) => {
  await page.goto("/catalog");
  await page.getByRole("button", { name: "Bottoms" }).click();
  await page.getByRole("button", { name: "Camel" }).click();
  await expect(page.getByRole("status").filter({ hasText: "1 piece" })).toBeVisible();
  await page.reload();
  await expect(page.getByRole("link", { name: /Wide-Leg Trousers/ })).toBeVisible();
  await page.getByRole("button", { name: "Clear all filters" }).click();
  await expect(page).toHaveURL("/catalog");
});

test("no sideways scrolling on phones", async ({ page, browser }) => {
  await newCustomer(page);
  const staff = await staffPage(browser, "admin");
  for (const [p, paths] of [[page, ["/dashboard", "/catalog", "/catalog/wrap-midi-dress", "/bag", "/custom-request", "/orders", "/purchases", "/profile", "/settings"]], [staff, ["/admin", "/admin/products", "/admin/products/new", "/admin/categories", "/admin/inventory", "/admin/orders", "/admin/production", "/admin/customers", "/admin/transactions", "/admin/staff", "/admin/settings"]]] as const) {
    await p.setViewportSize({ width: 360, height: 780 });
    for (const path of paths) {
      await p.goto(path);
      await expect(p.getByRole("heading", { level: 1 })).toBeVisible();
      expect(await p.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth), path).toBe(true);
    }
  }
});
