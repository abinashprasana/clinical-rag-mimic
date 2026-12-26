const { test, expect } = require("@playwright/test");
const { AxeBuilder } = require("@axe-core/playwright");

const calm = (page) => page.emulateMedia({ reducedMotion: "reduce" });
const overflow = (page) => page.evaluate(() => document.documentElement.scrollWidth - innerWidth);

test("works without JavaScript: every section, answer and choice", async ({ browser }) => {
  const context = await browser.newContext({ javaScriptEnabled: false });
  const page = await context.newPage();
  await page.goto("/");
  await expect(page.locator("main > section")).toHaveCount(8);
  await expect(page.locator('[data-folder="1"] mark')).toHaveText("1. Furosemide 60 mg PO daily");
  await page.locator('[name="hero"][value="3"]').check({ force: true });
  await expect(page.locator('[data-folder="3"]')).toBeVisible();
  await expect(page.locator('[data-folder="1"]')).toBeHidden();
  await page.locator('[name="claim1"][value="3"]').check({ force: true });
  await expect(page.locator(".claim").first().getByText("Gets through.")).toBeVisible();
  await context.close();
});

test("picking a question opens that folder and says the answer once", async ({ page }) => {
  await page.goto("/");
  await page.locator('[name="hero"][value="2"]').check({ force: true });
  await expect(page.locator("#hero-status")).toHaveText("The 52 year old works as a landscaper.", { timeout: 8000 });
  await expect(page.locator('[data-folder="2"] mark')).toHaveText("Works as a landscaper.");
});

test("changing your mind mid-flight leaves only the last folder", async ({ page }) => {
  await page.goto("/");
  await page.locator('[name="hero"][value="2"]').check({ force: true });
  await page.waitForTimeout(400);
  await page.locator('[name="hero"][value="3"]').check({ force: true });
  await expect(page.locator("#hero-status")).toContainText("I cannot find this information", { timeout: 8000 });
  await expect(page.locator(".folder:visible")).toHaveCount(1);
});

test("reduced motion shows the finished page and runs no animation", async ({ page }) => {
  await calm(page);
  await page.goto("/");
  await expect(page.locator("html")).not.toHaveClass(/motion/);
  expect(await page.evaluate(() => document.getAnimations().filter((a) => !(a instanceof CSSTransition)).length)).toBe(0);
  await expect(page.locator(".stop")).toHaveCount(5);
  await expect(page.locator(".scene__dusk")).toHaveCSS("opacity", "1");
});

test("the question travels as you scroll and stops at each card", async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 800 });
  await page.goto("/");
  const centred = (share) => page.evaluate((share) => {
    const follow = document.querySelector(".follow");
    scrollTo(0, follow.offsetTop + share * (follow.offsetHeight - innerHeight));
    return [...document.querySelectorAll(".stop")].findIndex((stop) => Math.abs(stop.getBoundingClientRect().left + stop.offsetWidth / 2 - innerWidth / 2) < 4);
  }, share);
  for (const [share, stop] of [[0, 0], [.25, 1], [.5, 2], [.75, 3], [1, 4]]) await expect.poll(() => centred(share)).toBe(stop);
  // The cards hang still again, exactly level.
  await expect.poll(() => page.locator(".follow").evaluate((e) => e.style.getPropertyValue("--swing"))).toBe("0.000deg");
});

test("a mouse wheel notch glides instead of jumping", async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 800 });
  await page.goto("/");
  await page.evaluate(() => { const f = document.querySelector(".follow"); scrollTo(0, f.offsetTop + .06 * (f.offsetHeight - innerHeight)); });
  await page.waitForTimeout(900);
  const path = await page.evaluate(async () => {
    const follow = document.querySelector(".follow"), seen = [];
    scrollBy(0, 300);
    for (let i = 0; i < 60; i++) { await new Promise(requestAnimationFrame); seen.push(parseFloat(follow.style.getPropertyValue("--w"))); }
    return seen;
  });
  const total = Math.abs(path.at(-1) - path[0]);
  expect(total).toBeGreaterThan(50);
  // On its way it is seen at several places, however fast frames are drawn.
  const between = new Set(path.filter((w) => Math.abs(w - path[0]) > total * .03 && Math.abs(w - path.at(-1)) > total * .03));
  expect(between.size).toBeGreaterThanOrEqual(3);
});

test("the medication sheet comes out under the chosen folder", async ({ page }) => {
  await calm(page);
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto("/");
  const lean = async (value) => {
    await page.locator(`[name="folder"][value="${value}"]`).check({ force: true });
    const box = await page.locator(`[data-out="${value}"]`).boundingBox();
    return box.x + box.width / 2 - 720;
  };
  expect(await lean(29000001)).toBeLessThan(-150);
  expect(await lean(29000010)).toBeGreaterThan(150);
});

test("dusk falls before the lamp and the invitation appear", async ({ page }) => {
  await page.goto("/");
  const to = (share) => page.evaluate((share) => { const e = document.querySelector(".close"); scrollTo(0, e.offsetTop + share * (e.offsetHeight - innerHeight)); }, share);
  await to(.45);
  await expect(page.locator(".scene__lamp")).toHaveCSS("opacity", "0");
  await to(1);
  await expect(page.locator(".scene__lamp")).toHaveCSS("opacity", "1");
  await expect(page.locator(".close h2")).toHaveCSS("opacity", "1");
});

test("results switch between versions and any card can be read by keyboard", async ({ page }) => {
  await calm(page);
  await page.goto("/");
  await expect(page.locator(".score--now")).toContainText("38");
  await page.locator('[name="version"][value="before"]').check({ force: true });
  await expect(page.locator(".score--before")).toBeVisible();
  await expect(page.locator(".score--now")).toBeHidden();
  await page.locator('[name="card"]:checked').focus();
  const first = await page.locator("#reader-q").textContent();
  await page.keyboard.press("ArrowRight");
  await expect(page.locator("#reader-q")).not.toHaveText(first);
});

test("links lead to the workspace with the question box ready", async ({ page }) => {
  await calm(page);
  await page.goto("/");
  await page.locator(".bar .button").click();
  await expect(page).toHaveURL(/\/room$/);
  await expect(page.locator("#question")).toBeVisible();
});

test("asks nothing of other sites and breaks no security policy", async ({ page }) => {
  const problems = [];
  page.on("console", (message) => message.type() === "error" && problems.push(message.text()));
  page.on("pageerror", (error) => problems.push(error.message));
  page.on("request", (request) => new URL(request.url()).hostname !== "127.0.0.1" && problems.push(request.url()));
  await page.goto("/");
  await page.evaluate(async () => {
    for (let y = 0; y < document.body.scrollHeight; y += innerHeight) { scrollTo(0, y); await new Promise((r) => setTimeout(r, 60)); }
  });
  expect(problems).toEqual([]);
});

for (const [width, height] of [[320, 640], [390, 844], [768, 1024], [1024, 768], [1280, 720], [1440, 900]]) {
  test(`${width}px: accessible, nothing cut off, no sideways scroll`, async ({ page }) => {
    await calm(page);
    await page.setViewportSize({ width, height });
    await page.goto("/");
    expect(await overflow(page)).toBeLessThanOrEqual(0);
    const cut = await page.evaluate(() => [...document.querySelectorAll(".folder .sheet, .answer, .tab__card > span, .stop__card, .button")]
      .filter((e) => e.offsetParent && (e.scrollHeight > e.clientHeight + 2 || e.scrollWidth > e.clientWidth + 2)).map((e) => e.textContent.trim().slice(0, 40)));
    expect(cut).toEqual([]);
    expect((await new AxeBuilder({ page }).analyze()).violations).toEqual([]);
  });
}

test("the opening note still fits where letters are drawn slightly wider", async ({ page }) => {
  await calm(page);
  for (const [width, height] of [[900, 700], [1024, 768], [1100, 800], [1280, 720], [1366, 650]]) {
    await page.setViewportSize({ width, height });
    await page.goto("/");
    for (const value of [1, 2, 3]) {
      await page.locator(`[name="hero"][value="${value}"]`).check({ force: true });
      const over = await page.locator(`[data-folder="${value}"] .sheet`).evaluate((e) => { e.style.letterSpacing = ".25px"; return e.scrollHeight - e.clientHeight; });
      expect(over, `${width}px, folder ${value}`).toBeLessThanOrEqual(2);
    }
  }
});

test("200 percent text still fits", async ({ page }) => {
  await calm(page);
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/");
  await page.evaluate(() => document.documentElement.style.setProperty("font-size", "200%"));
  expect(await overflow(page)).toBeLessThanOrEqual(0);
});

test("choices stay visible in forced colours", async ({ page }) => {
  await page.emulateMedia({ forcedColors: "active", reducedMotion: "reduce" });
  await page.goto("/");
  const colour = (selector) => page.locator(selector).first().evaluate((e) => getComputedStyle(e).backgroundColor);
  expect(await colour('[name="hero"]:checked + span')).not.toBe(await colour('[name="hero"]:not(:checked) + span'));
});

test("the logo opens once, ends on the still mark and matches its file", async ({ page, request }) => {
  await page.goto("/");
  const logo = page.locator(".bar .logo");
  await page.waitForTimeout(1700);
  await expect(logo.locator(".logo__line")).toHaveCSS("transform", "none");
  await expect(logo.locator(".logo__lid")).toHaveCSS("transform", "matrix(0, 0, 0, 1, 0, 0)");
  expect(await logo.evaluate((e) => e.getAnimations({ subtree: true }).filter((a) => a.playState === "running").length)).toBe(0);
  const file = await (await request.get("/static/brand/records-mark.svg")).text();
  for (const d of await logo.locator("path:not(.logo__lid)").evaluateAll((paths) => paths.map((p) => p.getAttribute("d")))) expect(file).toContain(`d="${d}"`);
});

test("logo files are safe, self-contained images", async ({ request }) => {
  for (const name of ["favicon", "brand/records-mark", "brand/records-mark-on-dark", "brand/records-mark-one-colour", "brand/records-logo", "brand/records-logo-on-dark"]) {
    const response = await request.get(`/static/${name}.svg`);
    expect(response.headers()["content-type"]).toContain("image/svg+xml");
    const source = await response.text();
    expect(source).not.toMatch(/<(?:script|style|filter|foreignObject|image)\b|\sstyle=|(?:href|src)=/i);
    expect(source).toContain('aria-label="Clinical Evidence Assistant"');
  }
});

for (const [width, height] of [[1366, 650], [1024, 768], [1280, 720], [2560, 1300]]) {
  test(`${width}x${height}: the opening fits, and the folder covers no words`, async ({ page }) => {
    await calm(page);
    await page.setViewportSize({ width, height });
    await page.goto("/");
    await expect(page.locator(".hero .small")).toBeInViewport({ ratio: 1 });
    const overlap = await page.evaluate(() => {
      const cover = document.querySelector(".folder__inside").getBoundingClientRect();
      return Math.max(...[...document.querySelectorAll(".hero__copy h1 span, .slip span, .lead")].map((e) => { const r = document.createRange(); r.selectNodeContents(e); return r.getBoundingClientRect().right; })) - cover.left;
    });
    expect(overlap).toBeLessThanOrEqual(0);
    expect(await page.evaluate(() => document.querySelector(".scene__world").getBoundingClientRect().top - document.querySelector(".hero").getBoundingClientRect().top)).toBeLessThanOrEqual(0.5);
  });
}
