const { test, expect } = require("@playwright/test");
const { AxeBuilder } = require("@axe-core/playwright");

const HEART = "29000002", HIP = "29000003";
const DOSE = "What dose of furosemide did they go home on?";

async function enter(page, address = `/room?folder=${HEART}`) {
  await page.goto(address);
  await expect(page.locator("#question-label")).not.toHaveText("Your question");
}
async function ask(page, question) {
  const before = await page.locator(".reply").count();
  await page.locator("#question").fill(question);
  await page.keyboard.press("Enter");
  await expect(page.locator(".reply")).toHaveCount(before + 1);
  await expect(page.locator("#send")).toBeVisible();
  return page.locator(".reply").nth(before);
}

test("an answer brings up its exact line in the note", async ({ page }) => {
  await enter(page);
  const reply = await ask(page, DOSE);
  await expect(reply.locator(".said")).toHaveText("The patient was discharged on furosemide 60 mg PO daily.");
  await expect(page.locator("#note mark")).toHaveText("1. Furosemide 60 mg PO daily");
  await expect(page.locator("#note mark")).toBeInViewport();
  await expect(page.locator(".part:has(mark) h3")).toHaveText("Discharge Medications");
  await expect(page.locator("#status")).toHaveText("The patient was discharged on furosemide 60 mg PO daily.");
  await expect(page.locator("#question")).toBeFocused();
});

test("older answers bring back their own folder and lines", async ({ page }) => {
  await enter(page);
  const first = await ask(page, DOSE);
  await page.locator(`.pick:has([value="${HIP}"])`).click();
  await ask(page, "What allergies do they have?");
  await expect(page.locator("#note-title")).toHaveText("81 year old, hip fracture");
  await first.locator(".said").click();
  await expect(page.locator("#note-title")).toHaveText("74 year old, heart failure");
  await expect(page.locator("#note mark")).toHaveText("1. Furosemide 60 mg PO daily");
  await expect(first).toHaveClass(/is-shown/);
  await expect(page.locator(".reply.is-shown")).toHaveCount(1);
});

test("a question about someone else asks first, then answers from the folder you choose", async ({ page }) => {
  await enter(page);
  const reply = await ask(page, "What allergies does the 81 year old with the hip fracture have?");
  await expect(reply).toContainText("That sounds like a different patient");
  await expect(reply.locator(".choice")).toHaveText(["81Hip fracture", "74Heart failure"]);
  await reply.locator(".choice").first().click();
  await expect(page.locator(".reply").last()).toContainText("documented allergy to sulfa drugs");
  await expect(page.locator("#note-title")).toHaveText("81 year old, hip fracture");
});

test("staying with the open folder is respected, without asking twice", async ({ page }) => {
  await enter(page);
  const reply = await ask(page, "What furosemide dose does the 81 year old with the hip fracture take?");
  await reply.locator(".choice", { hasText: "Heart failure" }).click();
  await expect(page.locator(".reply")).toHaveCount(2);
  await expect(page.locator(".reply").last()).toContainText("furosemide 60 mg");
});

test("a vague question without a folder offers every folder", async ({ page }) => {
  await enter(page, "/room?folder=");
  await expect(page.locator("#empty")).toBeVisible();
  const reply = await ask(page, "What medications did the patient go home on?");
  await expect(reply.locator(".choice")).toHaveCount(10);
});

test("each other outcome says plainly what it is", async ({ page }) => {
  await enter(page);
  await ask(page, DOSE);
  await expect(await ask(page, "What was the troponin?")).toContainText("That isn't in this folder.");
  await expect(page.locator("#note mark")).toHaveCount(0);
  const unconfirmed = await ask(page, "What was the potassium?");
  await expect(unconfirmed).toContainText("I couldn't confirm a written answer.");
  await expect(unconfirmed).not.toContainText("9.9");
  await expect(page.locator(".part.is-passage")).toHaveCount(1);
  await expect(await ask(page, "What is the discharge diagnosis?")).toContainText("The writing service is busy");
  const label = await ask(page, "What is the usual dose of metformin?");
  await expect(label).toContainText("It isn't from any patient's note.");
  await expect(label).not.toContainText("[see Section 2]");
  await expect(label.locator("a")).toHaveAttribute("href", "https://labels.fda.gov/?search=metformin");
  await expect(page.locator(".part.is-passage")).toHaveCount(0);
});

test("suggested questions fit the folder and go once asked", async ({ page }) => {
  await enter(page);
  await expect(page.locator("#suggest button")).toHaveCount(3);
  await page.getByRole("button", { name: "How much weight did they lose?" }).click();
  await expect(page.locator("#note mark")).toContainText("weight decreased by 4 kg");
  await expect(page.locator("#suggest button")).toHaveCount(2);
});

test("only one question at a time, and Stop works", async ({ page }) => {
  await enter(page);
  let sent = 0;
  page.on("request", (request) => { if (request.url().endsWith("/ask")) sent += 1; });
  await page.locator("#question").fill("Answer slowly about furosemide");
  await page.keyboard.press("Enter");
  await page.locator("#question").fill("Another question");
  await page.keyboard.press("Enter");
  await expect(page.locator(".wait")).toBeVisible();
  await expect(page.locator("#question")).toHaveValue("Another question");
  await page.getByRole("button", { name: "Stop" }).click();
  await expect(page.locator(".reply")).toContainText("Stopped.");
  await expect(page.locator("#send")).toBeVisible();
  expect(sent).toBe(1);
});

test("errors explain themselves and the question can be sent again", async ({ page }) => {
  await enter(page);
  await expect(await ask(page, "Cause a server error")).toContainText("Something went wrong on this side.");
  await page.route("**/ask", (route) => route.abort());
  await expect(await ask(page, DOSE)).toContainText("The connection dropped.");
  await page.unroute("**/ask");
  await page.locator(".again").last().click();
  await expect(page.locator(".reply").last()).toContainText("furosemide 60 mg");
  await page.route("**/ask", (route) => route.fulfill({ status: 429, headers: { "Retry-After": "170" }, json: { error: {} } }));
  await expect(await ask(page, "One more")).toContainText("Try again in 3 minutes.");
  await page.unroute("**/ask");
  await page.route("**/ask", (route) => route.fulfill({ status: 429, json: { error: { code: "429", message: "Too Many Requests" } } }));
  await expect(await ask(page, "And another")).toContainText("Try again in 10 minutes.");
});

test("folders have addresses, and Back returns to the last one", async ({ page }) => {
  await enter(page);
  await page.locator(`.pick:has([value="${HIP}"])`).click();
  await expect(page).toHaveURL(new RegExp(`folder=${HIP}$`));
  await page.goBack();
  await expect(page.locator("#note-title")).toHaveText("74 year old, heart failure");
  await enter(page, "/room?folder=999");
  await expect(page.locator("#note-title")).toHaveText("No folder open");
});

test("real notes are opened by number, never listed and never in the address", async ({ page }) => {
  await page.route("**/notes", (route) => route.fulfill({ json: { folders: [], by_id_only: true } }));
  await page.route("**/notes/20000001", (route) => route.fulfill({ json: { note_id: "20000001", suggested: [], sections: [{ chunk_idx: 5, section: "Allergies", offset: 12, text: "NKDA <b>x</b>" }] } }));
  await page.route("**/notes/20000009", (route) => route.fulfill({ status: 404, json: {} }));
  await page.goto("/room");
  await expect(page.locator(".pick")).toHaveCount(0);
  await page.locator("#admission").fill("20000009");
  await page.keyboard.press("Enter");
  await expect(page.locator("#find-status")).toHaveText("There is no folder with that number.");
  await page.locator("#admission").fill("20000001");
  await page.keyboard.press("Enter");
  await expect(page.locator("#note-title")).toHaveText("Admission 20000001");
  await expect(page.locator("#note")).toContainText("NKDA <b>x</b>");   // text, not markup
  expect(page.url()).not.toContain("20000001");
  let sent;
  await page.route("**/ask", (route) => { sent = route.request().postDataJSON(); return route.fulfill({ json: { kind: "missing", answer: "", note_id: "20000001" } }); });
  await ask(page, "Any allergies?");
  expect(sent.note_id).toBe("20000001");
});

test("starting over clears the talk and begins a new thread", async ({ page }) => {
  await enter(page);
  const threads = [];
  page.on("request", (request) => { if (request.url().endsWith("/ask")) threads.push(request.postDataJSON().thread_id); });
  await ask(page, DOSE);
  await page.getByRole("button", { name: "Start over" }).click();
  await expect(page.locator(".turn")).toHaveCount(0);
  await expect(page.locator("#note mark")).toHaveCount(0);
  await ask(page, DOSE);
  expect(threads[0]).not.toBe(threads[1]);
});

test("a long answer stays inside its column", async ({ page }) => {
  await enter(page);
  await ask(page, `A long one ${"x".repeat(600)}`);
  expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth)).toBeLessThanOrEqual(0);
  expect(await page.locator("#talk").evaluate((e) => e.scrollWidth - e.clientWidth)).toBeLessThanOrEqual(0);
});

test("everything works from the keyboard", async ({ page }) => {
  await enter(page);
  await page.locator('[name="folder"]:checked').focus();
  await page.keyboard.press("ArrowDown");
  await expect(page.locator("#note-title")).toHaveText("81 year old, hip fracture");
  await page.keyboard.press("ArrowUp");
  await expect(page.locator("#note-title")).toHaveText("74 year old, heart failure");
  const reply = await ask(page, DOSE);
  await reply.locator(".said").focus();
  await page.keyboard.press("Enter");
  await expect(page.locator("#note mark")).toBeInViewport();
  await page.locator("#question").fill("one");
  await page.keyboard.press("Shift+Enter");
  await page.keyboard.type("two");
  await expect(page.locator("#question")).toHaveValue("one\ntwo");
});

test("on a phone, a sentence leads to its line and the tabs lead back", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 780 });
  await enter(page);
  const reply = await ask(page, DOSE);
  await expect(page.locator("#pane-note")).toBeHidden();
  await reply.locator(".said").click();
  await expect(page.locator("#note mark")).toBeInViewport();
  await page.locator(".views").getByRole("button", { name: "Folders" }).click();
  await page.locator(`.pick:has([value="${HIP}"])`).click();
  await expect(page.locator("#note-title")).toBeVisible();
  await expect(page.locator("#note-title")).toHaveText("81 year old, hip fracture");
});

test("asks nothing of other sites and breaks no security policy", async ({ page }) => {
  const problems = [];
  // Safari doesn't know one word of the viewport tag, says so, and ignores it.
  page.on("console", (message) => message.type() === "error" && !message.text().includes("interactive-widget") && problems.push(message.text()));
  page.on("pageerror", (error) => problems.push(error.message));
  page.on("request", (request) => new URL(request.url()).hostname !== "127.0.0.1" && problems.push(request.url()));
  await enter(page);
  await ask(page, DOSE);
  await ask(page, "What was the potassium?");
  expect(problems).toEqual([]);
});

test("reduced motion runs no animation, forced colours keep the choice visible", async ({ page }) => {
  await page.emulateMedia({ reducedMotion: "reduce", forcedColors: "active" });
  await enter(page);
  await ask(page, DOSE);
  expect(await page.evaluate(() => document.getAnimations().filter((a) => !(a instanceof CSSTransition)).length)).toBe(0);
  const colour = (selector) => page.locator(selector).first().evaluate((e) => getComputedStyle(e).backgroundColor);
  expect(await colour(".pick input:checked + span")).not.toBe(await colour(".pick input:not(:checked) + span"));
});

for (const light of ["light", "dark"]) for (const [width, height] of [[320, 640], [390, 844], [768, 1024], [1024, 700], [1280, 720], [1440, 900], [1920, 1080]]) {
  test(`${width}px ${light}: accessible, no sideways scroll, question box in reach`, async ({ page }) => {
    await page.emulateMedia({ reducedMotion: "reduce", colorScheme: light });
    await page.setViewportSize({ width, height });
    await enter(page);
    await ask(page, DOSE);
    expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth)).toBeLessThanOrEqual(0);
    await expect(page.locator("#question")).toBeInViewport({ ratio: 1 });
    // Nothing on the desk covers a title, a control or an answer.
    const covered = await page.evaluate(() => [...document.querySelectorAll("#note-title, #send, #question, .reply__text, .tool, .jump a[aria-current]")].filter((e) => {
      const box = e.getBoundingClientRect();
      if (!box.width || box.bottom > innerHeight || box.top < 0) return false;
      return [.1, .5, .9].some((x) => { const top = document.elementFromPoint(box.left + box.width * x, box.top + box.height / 2); return top && !e.contains(top) && !top.contains(e); });
    }).map((e) => e.id || e.className));
    expect(covered).toEqual([]);
    expect((await new AxeBuilder({ page }).analyze()).violations).toEqual([]);
  });
}

test("200 percent text still fits and can be used", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await enter(page);
  await page.evaluate(() => document.documentElement.style.setProperty("font-size", "200%"));
  expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth)).toBeLessThanOrEqual(0);
  await ask(page, DOSE);
  await page.locator(".said").scrollIntoViewIfNeeded();
  await expect(page.locator(".said")).toBeInViewport();
});

test("without JavaScript the page says what to do", async ({ browser }) => {
  const context = await browser.newContext({ javaScriptEnabled: false });
  const page = await context.newPage();
  await page.goto("/room");
  await expect(page.locator(".noscript")).toContainText("needs JavaScript");
  await expect(page.locator('.noscript a[href="/evidence"]')).toBeVisible();
  await context.close();
});

test("the lamp switches the light, on every page, and is remembered", async ({ page }) => {
  await enter(page);
  const lamp = page.getByRole("button", { name: "Evening light" });
  await expect(lamp).toHaveAttribute("aria-pressed", "false");
  await lamp.click();
  await expect(lamp).toHaveAttribute("aria-pressed", "true");
  await expect(page.locator("html")).toHaveAttribute("data-light", "evening");
  await page.goto("/evidence");
  await expect(page.locator("html")).toHaveAttribute("data-light", "evening");
  await page.getByRole("button", { name: "Evening light" }).click();
  await enter(page);
  await expect(page.locator("html")).not.toHaveAttribute("data-light", "evening");
});

test("until the lamp is used the light follows the device", async ({ page, browserName }) => {
  test.skip(browserName === "firefox", "Playwright can't change this setting in Firefox here; checked by hand with a dark Firefox");
  await page.emulateMedia({ colorScheme: "dark" });
  await enter(page);
  await expect(page.locator("html")).toHaveAttribute("data-light", "evening");
  await page.emulateMedia({ colorScheme: "light" });
  await expect(page.locator("html")).not.toHaveAttribute("data-light", "evening");
});

test("the bell opens the card on how to ask, and Escape closes it", async ({ page }) => {
  await enter(page);
  await page.getByRole("button", { name: "How to ask" }).click();
  await expect(page.locator("#help")).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(page.locator("#help")).toBeHidden();
});

test("the pencil goes to the line it marks", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await enter(page);
  await page.waitForTimeout(1300);
  await page.locator("#question").fill("How much weight did they lose?");
  await page.keyboard.press("Enter");
  await expect.poll(() => page.evaluate(() => {
    const mark = document.querySelector("#note mark"), pencil = document.getElementById("pencil").getBoundingClientRect();
    if (!mark) return "no mark";
    const line = mark.getBoundingClientRect();
    return pencil.left < line.right && pencil.right > line.left && pencil.top < line.bottom && pencil.bottom > line.top - 60 ? "on the line" : "elsewhere";
  }), { intervals: [40] }).toBe("on the line");
});

test("the folder is laid down once a visit, and asking never waits for it", async ({ page }) => {
  await page.goto(`/room?folder=${HEART}`);
  const moving = () => page.evaluate(() => document.getElementById("cover").getAnimations().length);
  await expect.poll(moving, { intervals: [20] }).toBe(1);
  await page.locator("#question").fill(DOSE);
  await page.keyboard.press("Enter");
  await expect(page.locator(".reply")).toContainText("furosemide 60 mg", { timeout: 1500 });
  await enter(page);
  await page.waitForTimeout(60);
  expect(await moving()).toBe(0);
});

test("a folder that doesn't load leaves the drawer pointing at the open one", async ({ page }) => {
  await enter(page);
  await page.route("**/notes/29000009", (route) => route.abort());
  await page.locator('.pick:has([value="29000009"])').click();
  await expect(page.locator("#no-line")).toContainText("71 year old, irregular heartbeat folder couldn't be opened");
  await expect(page.locator('[name="folder"]:checked')).toHaveValue(HEART);
  await expect(page.locator("#note-title")).toHaveText("74 year old, heart failure");
});

test("a look at the test results doesn't lose the talk, starting over does", async ({ page }) => {
  await enter(page);
  await ask(page, DOSE);
  await page.getByRole("link", { name: "Test results" }).click();
  await page.goBack();
  await expect(page.locator(".turn")).toHaveCount(1);
  await page.locator(".said").click();
  await expect(page.locator("#note mark")).toHaveText("1. Furosemide 60 mg PO daily");
  await page.getByRole("button", { name: "Start over" }).click();
  await page.reload();
  await expect(page.locator("#question-label")).toContainText("heart failure");
  await expect(page.locator(".turn")).toHaveCount(0);
});

test("nothing from a real note is stored in the browser", async ({ page }) => {
  await page.route("**/notes", (route) => route.fulfill({ json: { folders: [], by_id_only: true } }));
  await page.route("**/ask", (route) => route.fulfill({ json: { kind: "missing", answer: "SECRET TEXT", citations: [{ chunk_idx: 1, chunk_text: "SECRET TEXT" }] } }));
  await page.goto("/room");
  await expect(page.locator("#find")).toBeVisible();
  await ask(page, "Anything about admission 20000001?");
  expect(await page.evaluate(() => JSON.stringify([{ ...sessionStorage }, { ...localStorage }]))).not.toContain("SECRET");
});

test("the marked line is brought back after a turn of the screen", async ({ page }) => {
  await enter(page);
  await ask(page, DOSE);
  await page.setViewportSize({ width: 390, height: 780 });
  await page.locator(".views").getByRole("button", { name: "Note" }).click();
  await expect(page.locator("#note mark")).toBeInViewport();
  await page.setViewportSize({ width: 1280, height: 720 });
  await expect(page.locator("#note mark")).toBeInViewport();
});

test("on a small laptop every folder is in sight", async ({ page }) => {
  await page.setViewportSize({ width: 1366, height: 650 });
  await enter(page);
  for (const label of ["Pneumonia", "New diabetes", "Any folder"]) await expect(page.locator(".pick", { hasText: label })).toBeInViewport({ ratio: 1 });
  expect(await page.locator("#folders").evaluate((e) => e.scrollHeight - e.clientHeight)).toBeLessThanOrEqual(0);
});

test("on a phone lying on its side the question box stays beside the note", async ({ page }) => {
  await page.setViewportSize({ width: 844, height: 390 });
  await enter(page);
  await ask(page, DOSE);
  await expect(page.locator("#note mark")).toBeInViewport();
  await expect(page.locator("#question")).toBeInViewport({ ratio: 1 });
});

test("the section strip names the section of the marked line", async ({ page }) => {
  await page.setViewportSize({ width: 1920, height: 1080 });
  await enter(page);
  await ask(page, "What is the discharge diagnosis?");
  await expect(page.locator(".jump a[aria-current]")).toHaveText("Discharge Diagnosis");
});

test("hard words are explained under the answer, which stays as written", async ({ page }) => {
  await enter(page);
  const reply = await ask(page, DOSE);
  await expect(reply.locator(".reply__text")).toContainText("60 mg PO daily");
  await expect(reply.locator(".plain")).toHaveText(/In plain words\s*PO: by mouth/);
  expect((await new AxeBuilder({ page }).include(".reply").analyze()).violations).toEqual([]);
  const words = (text) => page.evaluate((t) => plainWords(t), text);
  expect(await words("Apixaban 5 mg PO BID, PO again")).toEqual([["PO", "by mouth"], ["BID", "twice a day"]]);
  expect(await words("Congestive heart failure and atrial fibrillation")).toHaveLength(2);
  expect(await words("They work as a landscaper. The po box is for post.")).toEqual([]);
  expect(await words("constructor of the hospital")).toEqual([]);
});
