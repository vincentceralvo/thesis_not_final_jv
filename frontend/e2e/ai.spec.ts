import { expect, test } from "@playwright/test";
import { newCustomer, signIn } from "./helpers";

const FACE = "../backend/tests/fixtures/face.jpg";
const PERSON = "../backend/tests/fixtures/person.jpg";
test.use({ permissions: ["camera"], launchOptions: { executablePath: process.env.CHROMIUM_PATH, args: ["--use-fake-device-for-media-stream", "--use-fake-ui-for-media-stream"] } });

// The CatVTON service is a stand-in here (inference/tests/stand_in_server.py). Its image says that it is a test.
test("try-on: consent, photo, progress, result, compare, save, download, delete", async ({ page, browser }) => {
  await newCustomer(page, "Tina Ramos");
  await page.goto("/catalog/relaxed-linen-shirt");
  await page.getByRole("button", { name: "Sage", exact: true }).click();
  await page.getByRole("link", { name: "Try it on" }).click();
  await expect(page.getByRole("button", { name: "Agree and continue" })).toBeDisabled();
  await page.getByRole("checkbox").check();
  await page.getByRole("button", { name: "Agree and continue" }).click();
  await expect(page.getByRole("button", { name: "Sage", exact: true })).toHaveAttribute("aria-pressed", "true");
  const create = page.getByRole("button", { name: "Create preview" });
  await expect(create).toBeDisabled();
  const input = page.getByLabel("Add your photo");
  await input.setInputFiles({ name: "notes.txt", mimeType: "text/plain", buffer: Buffer.from("x") });
  await expect(page.getByText("Use a JPEG, PNG or WebP photo.")).toBeVisible();
  await input.setInputFiles(PERSON);
  await expect(page.getByRole("img", { name: "Your photo" })).toBeVisible();
  await page.getByRole("button", { name: "Remove" }).click();
  await expect(create).toBeDisabled();
  await input.setInputFiles(PERSON);
  await create.click();

  await expect(page).toHaveURL(/\/try-on\/[0-9a-f-]{36}/);
  await expect(page.getByRole("progressbar")).toBeVisible();
  await expect(page.getByRole("img", { name: /Generated preview/ })).toBeVisible({ timeout: 20_000 });
  await expect(page.getByText("does not show real measurements")).toBeVisible();
  await page.getByRole("button", { name: "Before and after" }).click();
  await page.getByRole("slider", { name: "Compare before and after" }).fill("20");
  await page.getByRole("button", { name: "Save", exact: true }).click();
  await expect(page.getByText("Kept until you delete it.")).toBeVisible();
  const download = page.waitForEvent("download");
  await page.getByRole("button", { name: "Download" }).click();
  expect((await download).suggestedFilename()).toMatch(/^try-on-.*\.jpg$/);
  const url = page.url();

  await page.getByRole("button", { name: "Generate another" }).click();
  await expect(page).not.toHaveURL(url);
  await expect(page.getByRole("img", { name: /Generated preview/ })).toBeVisible({ timeout: 20_000 });
  await page.goto("/try-on/history");
  await expect(page.getByRole("img", { name: "Preview of Relaxed Linen Shirt" })).toHaveCount(2);

  const other = await (await browser.newContext({ baseURL: "http://localhost:3000" })).newPage();
  await newCustomer(other, "Someone Else");
  await other.goto(url);
  await expect(other.getByText("This could not be loaded")).toBeVisible({ timeout: 15_000 });

  await page.goto(url);
  await page.getByRole("button", { name: "Delete photo and result" }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Delete", exact: true }).click();
  await expect(page.getByRole("img", { name: "Preview of Relaxed Linen Shirt" })).toHaveCount(1);
  await page.getByRole("button", { name: "Delete all my try-on photos" }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Delete all" }).click();
  await expect(page.getByText("No try-ons yet")).toBeVisible();
});

test("camera capture fills the photo", async ({ page }) => {
  await newCustomer(page);
  await page.goto("/skin-tone");
  await page.getByRole("checkbox").check();
  await page.getByRole("button", { name: "Agree and continue" }).click();
  await page.getByRole("button", { name: "Use camera" }).click();
  await page.getByRole("button", { name: "Take photo" }).click();
  await expect(page.getByRole("img", { name: "Your photo" })).toBeVisible();
  await page.getByRole("button", { name: "Find my colors" }).click(); // the fake camera shows no face
  await expect(page.getByText("No face was found")).toBeVisible();
});

test("skin tone: analysis, correction, matching products, palette, dashboard", async ({ page }) => {
  await newCustomer(page, "Carla Diaz");
  await page.goto("/skin-tone");
  await page.getByRole("checkbox").check();
  await page.getByRole("button", { name: "Agree and continue" }).click();
  await page.getByLabel("Add a photo of your face").setInputFiles(FACE);
  await page.getByRole("button", { name: "Find my colors" }).click();
  await expect(page.getByRole("heading", { name: "Warm undertone" })).toBeVisible();
  await expect(page.getByText("#5A3A28")).toBeVisible(); // Chocolate, with its code
  await expect(page.getByRole("heading", { name: "In your colors now" })).toBeVisible();
  await expect(page.getByText(/^(Olive|Camel)/).first()).toBeVisible();
  await page.getByRole("button", { name: "Cool", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Cool undertone" })).toBeVisible();
  await expect(page.getByText("You chose this. We measured warm.")).toBeVisible();
  await page.getByRole("button", { name: "Save analysis" }).click();
  await expect(page.getByRole("button", { name: "Saved", exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Save as a palette" }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Save palette" }).click();
  await expect(page.getByRole("heading", { name: "Saved palettes" })).toBeVisible();
  await page.getByRole("button", { name: "Write styling ideas" }).click();
  await expect(page.getByText("Written styling advice is not set up in this store.")).toBeVisible();
  await page.getByRole("link", { name: "Filter the shop by my colors" }).click();
  await expect(page).toHaveURL(/colors=/);
  await expect(page.getByRole("button", { name: "Navy", exact: true })).toHaveAttribute("aria-pressed", "true");
  await page.goto("/dashboard");
  await expect(page.getByRole("heading", { name: "Your colors" })).toBeVisible();
});

test("staff have no way into customer photos", async ({ page }) => {
  await signIn(page, "manager@example.com", "/admin/login");
  await expect(page).toHaveURL("/admin");
  await page.goto("/try-on/history");
  await expect(page.getByText("This could not be loaded")).toBeVisible({ timeout: 15_000 });
});
