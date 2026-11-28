import { expect, test } from "@playwright/test";

test("sample, mask, and a scene preview", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("button", { name: "Done" }).click({ timeout: 3000 }).catch(() => {});
  await page.getByRole("button", { name: "Load sample" }).click();
  const canvas = page.locator("#mask");
  const box = await canvas.boundingBox();
  if (!box) throw new Error("mask canvas has no box");
  await page.mouse.move(box.x + box.width / 2, box.y + box.height / 3);
  await page.mouse.down();
  await page.mouse.move(box.x + box.width / 2 + 40, box.y + box.height / 3 + 30);
  await page.mouse.up();
  await page.locator("#prompt").fill("a sunlit kitchen, photograph, natural light");
  await page.getByRole("button", { name: "Run edit" }).click();
  await expect(page.locator("#result")).toHaveAttribute("src", /\/outputs\//, { timeout: 20000 });
  await expect(page.locator("#command")).toContainText("sd-cli");
});
