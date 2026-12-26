const { test, expect } = require("@playwright/test");
const { AxeBuilder } = require("@axe-core/playwright");

test("results show their ranges and dates, and charts load when opened", async ({ page }) => {
  await page.goto("/evidence");
  await expect(page.locator(".eval-table").first()).toContainText("dense (default)");
  await expect(page.locator(".eval-table").nth(1)).toContainText("Answer correctness");
  await expect(page.getByText(/^Measured on \d{4}-\d\d-\d\d\.$/)).toHaveCount(4);
  await page.locator(".charts summary").click();
  for (const image of await page.locator(".chart img").all()) {
    await image.scrollIntoViewIfNeeded();
    await expect.poll(() => image.evaluate((e) => e.naturalWidth)).toBeGreaterThan(0);
    expect(await image.getAttribute("src")).toContain("/static/demo_");
  }
});

for (const light of ["light", "dark"]) for (const width of [320, 768, 1280]) {
  test(`${width}px ${light}: accessible, wide tables scroll inside their box`, async ({ page }) => {
    await page.emulateMedia({ colorScheme: light, reducedMotion: "reduce" });
    await page.setViewportSize({ width, height: 800 });
    await page.goto("/evidence");
    expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth)).toBeLessThanOrEqual(0);
    expect((await new AxeBuilder({ page }).analyze()).violations).toEqual([]);
  });
}

test("reads without JavaScript", async ({ browser }) => {
  const context = await browser.newContext({ javaScriptEnabled: false });
  const page = await context.newPage();
  await page.goto("/evidence");
  await expect(page.locator("main h2")).toHaveCount(4);
  await context.close();
});
