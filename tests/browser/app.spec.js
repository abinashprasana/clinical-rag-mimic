const { test, expect } = require("@playwright/test");
const AxeBuilder = require("@axe-core/playwright").default;
const { createHash } = require("node:crypto");

const appBaseUrl = process.env.PLAYWRIGHT_BASE_URL || "http://127.0.0.1:5055";
const brandAssetPaths = [
  "/static/brand/evidence-aperture-color.svg",
  "/static/brand/evidence-aperture-mono-light.svg",
  "/static/brand/evidence-aperture-mono-dark.svg",
  "/static/brand/evidence-aperture-on-dark.svg",
  "/static/brand/evidence-aperture-on-light.svg",
  "/static/brand/evidence-aperture-scale-sheet.svg",
];
const legacyBrandAssetPaths = [
  "/static/brand/evidence-trace-color.svg",
  "/static/brand/evidence-trace-mono-dark.svg",
  "/static/brand/evidence-trace-monochrome.svg",
  "/static/brand/evidence-trace-on-dark.svg",
  "/static/brand/evidence-trace-on-light.svg",
  "/static/brand/evidence-trace-scale-sheet.svg",
];
const brandScaleSizes = [16, 20, 24, 32, 64, 128];
const brandPartSelectors = [
  ".brand-mark__rear-frame",
  ".brand-mark__review-frame",
  ".brand-mark__window",
  ".brand-mark__passage",
];

const visualViewports = [
  { name: "320x568", width: 320, height: 568 },
  { name: "390x844", width: 390, height: 844 },
  { name: "768x1024", width: 768, height: 1024 },
  { name: "1280x720", width: 1280, height: 720 },
  { name: "1440x900", width: 1440, height: 900 },
];

const caseStudySections = [
  { id: "case-story", key: "story", heading: "From a retrieval pipeline to something closer to an agent" },
  { id: "case-architecture", key: "architecture", heading: "From question to reviewable response" },
  { id: "case-evidence", key: "evidence", heading: "What's actually running, and what it measures" },
  { id: "case-boundaries", key: "boundaries", heading: "What it checks, and what it doesn't decide" },
];

// Updated on purpose for the declutter pass: shorter hero and story, the
// five step pipeline, one dataset line, the stat strip moved to System
// Overview, the smoke test folded into the results note, refreshed limits.
// Data rows carry data-ui-copy and are checked by the golden set tests below.
const editorialCopyDigests = {
  local: "80b173b1d7cdefb967ad953771a310b947f3c004632c72c6fc9c7287d8d52fe8",
  public: "495446f41c6506e8c5ae3ba2f0c4522fd6f8a9210ad9957430bbae3d9b1ccd74",
};

const strictCsp = [
  "default-src 'self'",
  "base-uri 'self'",
  "object-src 'none'",
  "frame-ancestors 'none'",
  "form-action 'self'",
  "connect-src 'self'",
  "img-src 'self'",
  "font-src 'self'",
  "script-src 'self'",
  "style-src 'self'",
].join("; ");

async function installMotionProbe(page) {
  await page.addInitScript(() => {
    const nativeRequestAnimationFrame = window.requestAnimationFrame.bind(window);
    const nativeCancelAnimationFrame = window.cancelAnimationFrame.bind(window);
    const pendingFrames = new Set();

    window.__motionProbe = {
      canceled: 0,
      executed: 0,
      pending: 0,
      scheduled: 0,
    };

    window.requestAnimationFrame = (callback) => {
      window.__motionProbe.scheduled += 1;
      let frameId;
      frameId = nativeRequestAnimationFrame((time) => {
        if (pendingFrames.delete(frameId)) window.__motionProbe.pending -= 1;
        window.__motionProbe.executed += 1;
        callback(time);
      });
      pendingFrames.add(frameId);
      window.__motionProbe.pending += 1;
      return frameId;
    };

    window.cancelAnimationFrame = (frameId) => {
      if (pendingFrames.delete(frameId)) {
        window.__motionProbe.pending -= 1;
        window.__motionProbe.canceled += 1;
      }
      nativeCancelAnimationFrame(frameId);
    };

    window.__layoutShiftTotal = 0;
    if (typeof PerformanceObserver === "function") {
      try {
        const observer = new PerformanceObserver((list) => {
          for (const entry of list.getEntries()) {
            if (!entry.hadRecentInput) window.__layoutShiftTotal += entry.value;
          }
        });
        observer.observe({ type: "layout-shift", buffered: true });
      } catch (_error) {
        // Older engines can omit the layout-shift entry type.
      }
    }
  });
}

async function canvasSignature(canvas) {
  return canvas.evaluate((element) => element.toDataURL("image/png"));
}

async function depthOffsets(canvas) {
  return canvas.evaluate((element) => ({
    x: Number(element.dataset.depthX),
    y: Number(element.dataset.depthY),
  }));
}

function expectDepthWithinCap(offsets) {
  expect(Number.isFinite(offsets.x)).toBe(true);
  expect(Number.isFinite(offsets.y)).toBe(true);
  expect(Math.abs(offsets.x)).toBeLessThanOrEqual(3);
  expect(Math.abs(offsets.y)).toBeLessThanOrEqual(3);
}

async function gotoLanding(page, mode = "local", options = {}) {
  const response = await page.goto(`/room?mode=${mode}`, options);
  expect(response).not.toBeNull();
  await expect(page.locator("#landing")).toBeVisible();
  await expect(page.locator("#app-shell")).toBeHidden();
  await expect(page.locator("#app-shell")).toHaveAttribute("hidden", "");
  return response;
}

async function editorialCopy(page) {
  const text = await page.locator("#landing").evaluate((landing) => {
    const clone = landing.cloneNode(true);
    clone.querySelectorAll([
      "script",
      "style",
      "svg",
      "canvas",
      "[aria-hidden=true]",
      "[data-ui-copy]",
      "#case-chapters",
      "#case-progress",
    ].join(",")).forEach((element) => element.remove());
    return clone.textContent.split(/\s+/).filter(Boolean).join(" ");
  });
  return {
    digest: createHash("sha256").update(text).digest("hex"),
    text,
  };
}

async function progressVisualSignature(progressBar) {
  return progressBar.evaluate((element) => {
    const style = getComputedStyle(element);
    const rect = element.getBoundingClientRect();
    return JSON.stringify({
      clipPath: style.clipPath,
      inlineTransform: element.style.transform,
      inlineWidth: element.style.width,
      transform: style.transform,
      width: Math.round(rect.width * 100) / 100,
    });
  });
}

async function gotoApp(page, options) {
  // The landing page (added in front of the demo) requires clicking through
  // before the existing app-shell/tabs/chat UI is reachable -- every test
  // below exercises that existing UI, so navigate through the landing CTA
  // here once rather than repeating it in every test.
  await page.goto("/room", options);
  await page.click("[data-enter-app]");
  await page.locator("#app-shell").waitFor({ state: "visible" });
  // Let the shell's own entrance animation (see app.js enterApp, 240ms)
  // settle before any test measures layout shift, so the landing-to-app
  // transition itself (a real, expected shift) isn't confused with a
  // regression in unrelated animations the test actually cares about.
  await page.waitForTimeout(280);
  await page.evaluate(() => {
    if (window.__layoutShiftTotal !== undefined) window.__layoutShiftTotal = 0;
  });
}

async function scrollFlowToRatio(page, ratio) {
  await page.locator("#overview-panel .architecture-flow[data-reveal]").evaluate((flow, visibleRatio) => {
    const scroller = flow.closest(".overview-scroll");
    const scrollerRect = scroller.getBoundingClientRect();
    const flowRect = flow.getBoundingClientRect();
    const flowTop = flowRect.top - scrollerRect.top + scroller.scrollTop;
    const visiblePixels = flowRect.height * visibleRatio;
    scroller.scrollTop = Math.max(0, flowTop - scroller.clientHeight + visiblePixels);
  }, ratio);
}

test("case study opens with locked semantics, content, and accessible structure", async ({ page }) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
  await gotoLanding(page);

  const landing = page.locator("#landing");
  expect(await landing.getAttribute("role")).toBeNull();
  expect(await landing.getAttribute("aria-label")).toBeNull();
  await expect(page.locator("main#landing-main")).toHaveCount(1);
  await expect(landing.getByRole("heading", {
    level: 1,
    name: "Evidence-grounded answers, built as an agent",
    exact: true,
  })).toHaveCount(1);

  for (const section of caseStudySections) {
    const sectionLocator = page.locator(`#${section.id}`);
    await expect(sectionLocator).toHaveCount(1);
    await expect(sectionLocator).toHaveAttribute("data-case-section", section.key);
    await expect(sectionLocator.getByRole("heading", {
      level: 2,
      name: section.heading,
      exact: true,
    })).toHaveCount(1);
  }

  await expect(page.locator("[data-depth-scene]")).toHaveCount(1);
  await expect(page.locator('#case-architecture [data-viz="architecture"]')).toHaveCount(1);
  await expect(page.locator('#case-evidence [data-viz="results"]')).toHaveCount(1);
  await expect(page.locator('#case-boundaries [data-viz="boundaries"]')).toHaveCount(1);

  const enterLinks = landing.locator("[data-enter-app]");
  await expect(enterLinks).toHaveCount(2);
  for (const enterLink of await enterLinks.all()) {
    await expect(enterLink).toHaveAttribute("href", "#assistant-panel");
  }
  const sourceLinks = landing.getByRole("link", { name: /^View source on GitHub/ });
  await expect(sourceLinks).toHaveCount(2);
  for (const sourceLink of await sourceLinks.all()) {
    await expect(sourceLink).toHaveAttribute("href", "https://github.com/abinashprasana/clinical-rag-mimic");
    await expect(sourceLink).toHaveAttribute("target", "_blank");
    await expect(sourceLink).toHaveAttribute("rel", /\bnoopener\b/);
    await expect(sourceLink).toHaveAttribute("rel", /\bnoreferrer\b/);
  }

  const results = await new AxeBuilder({ page }).include("#landing").analyze();
  expect(results.violations).toEqual([]);
});

for (const mode of ["local", "public"]) {
  test(`case-study editorial copy stays unchanged in ${mode} mode`, async ({ page }) => {
    await page.emulateMedia({ reducedMotion: "reduce" });
    await gotoLanding(page, mode);

    await expect(page.locator("body")).toHaveAttribute("data-public-demo", String(mode === "public"));
    const copy = await editorialCopy(page);
    expect(
      copy.digest,
      `Editorial copy changed in ${mode} mode. Current normalized copy:\n${copy.text}`,
    ).toBe(editorialCopyDigests[mode]);

    // The stat strip now lives only in System Overview; the landing names the
    // original smoke test once, in the note under the results figure.
    const evidence = page.locator("#case-evidence");
    await expect(evidence.locator(".assurance-strip")).toHaveCount(0);
    const note = evidence.locator(".dataset-results-note");
    await expect(note).toContainText("70% on real notes and 80% on the demo notes");
    if (mode === "public") {
      await expect(note).toContainText("scored 10/10");
      await expect(note).toContainText("local FLAN-T5 pipeline");
    } else {
      await expect(note).not.toContainText("10/10");
    }
  });
}

test("chapter navigation targets every case-study section and advances progress", async ({ page }) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
  await gotoLanding(page);

  const nav = page.locator("#case-chapters");
  const links = nav.locator("a");
  await expect(nav).toHaveCount(1);
  await expect(links).toHaveCount(caseStudySections.length);
  expect(await links.evaluateAll((items) => items.map((item) => item.getAttribute("href")))).toEqual(
    caseStudySections.map((section) => `#${section.id}`),
  );

  const progress = page.locator("#case-progress");
  const progressBar = progress.locator("[data-progress-bar]");
  await expect(progress).toHaveCount(1);
  await expect(progressBar).toHaveCount(1);

  await links.first().click();
  await expect(links.first()).toHaveAttribute("aria-current", "location");
  await expect(page.locator("#case-story")).toBeInViewport({ ratio: 0.05 });
  const earlyProgress = await progressVisualSignature(progressBar);

  for (let index = 1; index < caseStudySections.length; index += 1) {
    const link = links.nth(index);
    await link.click();
    await expect(link).toHaveAttribute("aria-current", "location");
    await expect(nav.locator('a[aria-current="location"]')).toHaveCount(1);
    await expect(page.locator(`#${caseStudySections[index].id}`)).toBeInViewport({ ratio: 0.05 });
  }

  await expect.poll(() => progressVisualSignature(progressBar)).not.toBe(earlyProgress);
});

test("case-study resources stay self-hosted under the strict CSP", async ({ page }) => {
  const remoteRequests = [];
  const runtimeErrors = [];
  page.on("request", (request) => {
    const requestUrl = new URL(request.url());
    if (["http:", "https:"].includes(requestUrl.protocol)
        && requestUrl.origin !== new URL(appBaseUrl).origin) {
      remoteRequests.push(request.url());
    }
  });
  page.on("console", (message) => {
    if (message.type() === "error") runtimeErrors.push(message.text());
  });
  page.on("pageerror", (error) => runtimeErrors.push(error.message));

  const response = await gotoLanding(page, "public", { waitUntil: "networkidle" });
  expect(response.headers()["content-security-policy"]).toBe(strictCsp);
  await page.locator("#landing").evaluate((landing) => {
    landing.scrollTop = landing.scrollHeight;
  });
  await page.waitForTimeout(300);

  const resourceOrigins = await page.evaluate(() => performance.getEntriesByType("resource")
    .map((entry) => new URL(entry.name).origin));
  expect(resourceOrigins.every((origin) => origin === new URL(appBaseUrl).origin)).toBe(true);
  expect(remoteRequests).toEqual([]);
  expect(runtimeErrors).toEqual([]);
});

test("reduced motion keeps case-study reveals and depth effects static", async ({ page }) => {
  await installMotionProbe(page);
  await page.emulateMedia({ reducedMotion: "reduce" });
  await gotoLanding(page);
  expect(await page.evaluate(() => matchMedia("(prefers-reduced-motion: reduce)").matches)).toBe(true);

  const revealStates = await page.locator("#landing [data-reveal]").evaluateAll((elements) => elements.map((element) => ({
    opacity: getComputedStyle(element).opacity,
    state: element.dataset.revealState,
  })));
  expect(revealStates.length).toBeGreaterThan(0);
  expect(revealStates.every((item) => item.state === "revealed" && item.opacity === "1")).toBe(true);

  const scene = page.locator("[data-depth-scene]");
  const beforeTransform = await scene.evaluate((element) => getComputedStyle(element).transform);
  const box = await scene.boundingBox();
  await page.mouse.move(box.x + box.width - 2, box.y + 2);
  await page.waitForTimeout(150);
  expect(await scene.evaluate((element) => getComputedStyle(element).transform)).toBe(beforeTransform);

  const runningAnimations = await page.locator("#landing").evaluate((landing) => (
    landing.getAnimations({ subtree: true })
      .filter((animation) => animation.playState === "running")
      .map((animation) => animation.animationName || "anonymous")
  ));
  expect(runningAnimations).toEqual([]);

  const settledProbe = await page.evaluate(() => ({ ...window.__motionProbe }));
  await page.waitForTimeout(350);
  const idleProbe = await page.evaluate(() => ({ ...window.__motionProbe }));
  expect(idleProbe.pending).toBe(0);
  expect(idleProbe.scheduled).toBe(settledProbe.scheduled);
});

async function pipelineState(page) {
  return page.locator("#case-architecture .pipeline-diagram").evaluate((diagram) => ({
    state: diagram.dataset.revealState,
    stages: diagram.querySelectorAll(".pipeline-stage").length,
    nodes: Array.from(diagram.querySelectorAll(".pipeline-node"))
      .map((node) => getComputedStyle(node).backgroundColor),
    connectors: Array.from(diagram.querySelectorAll(".pipeline-stage"))
      .slice(0, -1)
      .map((stage) => getComputedStyle(stage, "::before").transform),
    running: diagram.getAnimations({ subtree: true })
      .filter((animation) => animation.playState === "running").length,
  }));
}

test("landing pipeline shows five steps drawn in full under reduced motion", async ({ page }) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
  await gotoLanding(page);
  const result = await pipelineState(page);
  expect(result.state).toBe("revealed");
  expect(result.stages).toBe(5);
  expect(new Set(result.nodes)).toEqual(new Set(["rgb(98, 199, 208)"]));
  expect(result.connectors).toEqual(Array(4).fill("none"));
  expect(result.running).toBe(0);
});

test("landing pipeline draws once on scroll and then stays still", async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 720 });
  await gotoLanding(page);
  const before = await pipelineState(page);
  expect(before.state).toBe("pending");
  expect(before.connectors).toEqual(Array(4).fill("matrix(0, 0, 0, 1, 0, 0)"));

  await page.locator("#case-architecture .pipeline-diagram").evaluate((diagram) => {
    const landing = document.getElementById("landing");
    landing.scrollTop += diagram.getBoundingClientRect().top - 120;
  });
  await expect.poll(async () => (await pipelineState(page)).state).toBe("revealed");
  // Connectors, nodes and the travelling dot finish within about 3.2s.
  await page.waitForTimeout(3600);
  const after = await pipelineState(page);
  expect(after.running).toBe(0);
  expect(after.connectors).toEqual(Array(4).fill("none"));
  expect(new Set(after.nodes)).toEqual(new Set(["rgb(98, 199, 208)"]));
});

test("case study remains readable and navigable when JavaScript is disabled", async ({ browser }) => {
  const context = await browser.newContext({
    baseURL: appBaseUrl,
    javaScriptEnabled: false,
    viewport: { width: 390, height: 844 },
  });
  const page = await context.newPage();
  try {
    await page.goto("/room?mode=public", { waitUntil: "domcontentloaded" });
    await expect(page.locator("#landing")).toBeVisible();
    await expect(page.locator("#app-shell")).toBeHidden();
    await expect(page.getByRole("heading", {
      level: 1,
      name: "Evidence-grounded answers, built as an agent",
      exact: true,
    })).toBeVisible();
    for (const section of caseStudySections) {
      await expect(page.locator(`#${section.id}`).getByRole("heading", {
        level: 2,
        name: section.heading,
        exact: true,
      })).toBeVisible();
    }

    const architectureLink = page.locator('#case-chapters a[href="#case-architecture"]');
    await architectureLink.click();
    await expect(page).toHaveURL(/#case-architecture$/);
    await expect(page.locator("#case-architecture")).toBeInViewport({ ratio: 0.05 });
  } finally {
    await context.close();
  }
});

test("skip link and CTA enter the app without a reload and preserve focus", async ({ page }) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
  await gotoLanding(page);

  const skipLink = page.getByRole("link", { name: "Skip to main content", exact: true });
  await expect(skipLink).toHaveAttribute("href", "#landing-main");
  await skipLink.focus();
  await page.keyboard.press("Enter");
  await expect(page.locator("#landing-main")).toBeFocused();

  const navigationCount = await page.evaluate(() => performance.getEntriesByType("navigation").length);
  await page.locator("[data-enter-app]").first().click();
  await expect(page.locator("#landing")).toBeHidden();
  await expect(page.locator("#app-shell")).toBeVisible();
  await expect(page.locator("#app-shell")).not.toHaveAttribute("hidden", "");
  await expect(page.getByLabel("Ask a clinical question")).toBeFocused();
  await expect(skipLink).toHaveAttribute("href", "#main-content");
  expect(await page.evaluate(() => performance.getEntriesByType("navigation").length)).toBe(navigationCount);
});

test("case study contains its layout without horizontal page overflow", async ({ page }) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
  for (const viewport of visualViewports) {
    await page.setViewportSize({ width: viewport.width, height: viewport.height });
    await gotoLanding(page);
    const geometry = await page.evaluate(() => {
      const landing = document.querySelector("#landing");
      const landingBox = landing.getBoundingClientRect();
      const sectionsFit = Array.from(document.querySelectorAll("[data-case-section]"))
        .every((section) => {
          const box = section.getBoundingClientRect();
          return box.left >= landingBox.left - 1 && box.right <= landingBox.right + 1;
        });
      return {
        documentOverflow: document.documentElement.scrollWidth - document.documentElement.clientWidth,
        sectionsFit,
      };
    });
    expect(geometry.documentOverflow, `${viewport.name} should not overflow horizontally`).toBeLessThanOrEqual(1);
    expect(geometry.sectionsFit, `${viewport.name} case-study sections should fit the viewport`).toBe(true);
  }

  await page.setViewportSize({ width: 390, height: 844 });
  await gotoLanding(page);
  await page.evaluate(() => {
    document.documentElement.style.fontSize = "200%";
  });
  expect(await page.evaluate(() => (
    document.documentElement.scrollWidth - document.documentElement.clientWidth
  ))).toBeLessThanOrEqual(1);
});

test("Evidence Aperture has one accessible brand name and deployable SVG assets", async ({ page }) => {
  const runtimeErrors = [];
  page.on("console", (message) => {
    if (message.type() === "error") runtimeErrors.push(message.text());
  });
  page.on("pageerror", (error) => runtimeErrors.push(error.message));
  await installMotionProbe(page);
  await gotoApp(page, { waitUntil: "domcontentloaded" });

  const brandHome = page.getByRole("link", { name: "Clinical Evidence Assistant home", exact: true });
  const mark = page.locator("#brand-mark");
  await expect(brandHome).toHaveCount(1);
  await expect(mark).toHaveCount(1);
  await expect(mark).toHaveAttribute("aria-hidden", "true");
  await expect(mark).toHaveAttribute("viewBox", "0 0 32 32");
  await expect(mark).toHaveAttribute("width", "32");
  await expect(mark).toHaveAttribute("height", "32");
  await expect(brandHome.getByText("Clinical Evidence Assistant", { exact: true })).toHaveCount(1);
  await expect(mark.locator("title, script, style, filter, mask, foreignObject, image")).toHaveCount(0);
  for (const selector of brandPartSelectors) {
    await expect(mark.locator(selector), `${selector} should identify one controlled logo element`).toHaveCount(1);
  }
  expect(await mark.getAttribute("role")).toBeNull();
  expect(await mark.getAttribute("aria-label")).toBeNull();
  expect(await mark.evaluate((element) => new TextEncoder().encode(element.outerHTML).byteLength)).toBeLessThan(1200);

  const beforeBox = await mark.evaluate((element) => {
    const rect = element.getBoundingClientRect();
    return { height: rect.height, width: rect.width, x: rect.x, y: rect.y };
  });
  const initialAnimationsByPart = await mark.evaluate((element, selectors) => selectors.map((selector) => {
    const part = element.querySelector(selector);
    return part.getAnimations().map((animation) => {
      const timing = animation.effect.getComputedTiming();
      return {
        delay: Number(timing.delay) || 0,
        duration: Number(timing.duration) || 0,
        iterations: Number(timing.iterations) || 0,
      };
    });
  }), brandPartSelectors);
  expect(initialAnimationsByPart.every((animations) => animations.length > 0)).toBe(true);
  const initialAnimations = initialAnimationsByPart.flat();
  expect(new Set(initialAnimations.map((animation) => animation.delay)).size).toBeGreaterThan(1);
  for (const animation of initialAnimations) {
    expect(animation.iterations).toBe(1);
    expect(animation.delay + animation.duration).toBeLessThanOrEqual(260);
  }

  await page.waitForTimeout(350);
  const afterBox = await mark.evaluate((element) => {
    const rect = element.getBoundingClientRect();
    return { height: rect.height, width: rect.width, x: rect.x, y: rect.y };
  });
  expect(afterBox.width).toBeCloseTo(beforeBox.width, 1);
  expect(afterBox.height).toBeCloseTo(beforeBox.height, 1);
  expect(afterBox.x).toBeCloseTo(beforeBox.x, 1);
  expect(afterBox.y).toBeCloseTo(beforeBox.y, 1);
  expect(await page.evaluate(() => window.__layoutShiftTotal)).toBeLessThanOrEqual(0.02);

  await page.getByRole("tab", { name: "System Overview" }).click();
  await page.getByRole("tab", { name: "Clinical Assistant" }).click();
  await expect.poll(() => mark.evaluate((element) => (
    element.getAnimations({ subtree: true }).filter((animation) => animation.playState === "running").length
  ))).toBe(0);

  const faviconHref = await page.locator('link[rel~="icon"]').getAttribute("href");
  expect(faviconHref).toBeTruthy();
  expect(new URL(faviconHref, page.url()).pathname).toBe("/static/favicon.svg");
  await expect(page.locator(".empty-aperture")).toHaveAttribute("src", /\/static\/brand\/evidence-aperture-color\.svg$/);
  await expect(page.locator(".empty-aperture")).toHaveAttribute("width", "56");
  await expect(page.locator(".empty-aperture")).toHaveAttribute("height", "56");
  await expect(page.locator(".overview-watermark")).toHaveAttribute("src", /\/static\/brand\/evidence-aperture-on-dark\.svg$/);
  await expect(page.locator(".overview-watermark")).toHaveAttribute("width", "320");
  await expect(page.locator(".overview-watermark")).toHaveAttribute("height", "320");
  const assetPaths = brandAssetPaths;   // the tab icon is the new logo, checked in landing.spec.js
  const assetSources = new Map();
  let familyBytes = 0;
  for (const path of assetPaths) {
    const response = await page.request.get(new URL(path, appBaseUrl).href);
    expect(response.ok(), `${path} should load`).toBe(true);
    expect(response.headers()["content-type"]).toContain("image/svg+xml");
    const source = await response.text();
    assetSources.set(path, source);
    familyBytes += Buffer.byteLength(source, "utf8");
    expect(source).toMatch(/<svg\b/);
    expect(source).not.toMatch(/<(?:script|style|filter|mask|foreignObject|image)\b/i);
    expect(source).not.toMatch(/\sstyle=["']/i);
    expect(source).not.toMatch(/(?:href|xlink:href|src)=["'](?:https?:|\/\/|data:)/i);
  }
  expect(familyBytes).toBeLessThan(12 * 1024);

  const identitySignatures = await page.evaluate(({ primarySource, selectors, sources }) => {
    const geometryAttributes = ["d", "x", "y", "width", "height", "rx", "ry", "cx", "cy", "r", "x1", "y1", "x2", "y2"];
    const normalizeValue = (value) => value.replace(/[\s,]+/g, "");
    const geometry = (element) => ({
      attributes: Object.fromEntries(geometryAttributes
        .filter((attribute) => element.hasAttribute(attribute))
        .map((attribute) => [attribute, normalizeValue(element.getAttribute(attribute))])),
      tag: element.tagName.toLowerCase(),
    });
    const inheritedPresentation = (element, property) => {
      for (let current = element; current?.nodeType === Node.ELEMENT_NODE; current = current.parentElement) {
        if (current.hasAttribute(property)) return current.getAttribute(property);
      }
      return property === "fill" ? "black" : "none";
    };
    const hasPaint = (value) => !["none", "transparent", "rgba(0, 0, 0, 0)"].includes(value.trim().toLowerCase());
    const parsedSvg = (source) => new DOMParser().parseFromString(source, "image/svg+xml").documentElement;
    const shapeElements = (root) => Array.from(root.querySelectorAll("path, rect, circle, line, polyline, polygon"));

    const primaryRoot = parsedSvg(primarySource);
    const primaryElements = shapeElements(primaryRoot);
    const primary = primaryElements.map((element) => ({
      ...geometry(element),
      paint: {
        fill: hasPaint(inheritedPresentation(element, "fill")),
        stroke: hasPaint(inheritedPresentation(element, "stroke")),
      },
    }));
    const inline = selectors.map((selector) => {
      const element = document.querySelector(`#brand-mark ${selector}`);
      const style = getComputedStyle(element);
      return {
        ...geometry(element),
        paint: { fill: hasPaint(style.fill), stroke: hasPaint(style.stroke) },
      };
    });
    const exportedGeometry = Object.fromEntries(sources.map(([path, source]) => [
      path,
      shapeElements(parsedSvg(source)).map(geometry),
    ]));
    return {
      exportedGeometry,
      inline,
      primary,
      primaryGeometry: primaryElements.map(geometry),
    };
  }, {
    primarySource: assetSources.get(brandAssetPaths[0]),
    selectors: brandPartSelectors,
    sources: Array.from(assetSources.entries()),
  });
  expect(identitySignatures.inline).toEqual(identitySignatures.primary);
  const canonicalGeometry = JSON.stringify(identitySignatures.primaryGeometry);
  for (const [path, shapes] of Object.entries(identitySignatures.exportedGeometry)) {
    const containsCanonicalMark = shapes.some((_, index) => (
      JSON.stringify(shapes.slice(index, index + identitySignatures.primaryGeometry.length)) === canonicalGeometry
    ));
    expect(containsCanonicalMark, `${path} should contain the canonical Evidence Aperture geometry`).toBe(true);
  }

  const renderedSizes = await page.evaluate(async ({ sizes, source }) => {
    const results = [];
    for (const size of sizes) {
      const image = document.createElement("img");
      image.alt = "";
      image.src = source;
      image.width = size;
      image.height = size;
      image.style.position = "fixed";
      image.style.inset = "auto auto -9999px -9999px";
      document.body.append(image);
      await image.decode();
      const box = image.getBoundingClientRect();
      results.push({
        complete: image.complete,
        height: box.height,
        naturalHeight: image.naturalHeight,
        naturalWidth: image.naturalWidth,
        width: box.width,
      });
      image.remove();
    }
    return results;
  }, {
    sizes: brandScaleSizes,
    source: new URL(brandAssetPaths[0], appBaseUrl).href,
  });
  expect(renderedSizes).toHaveLength(brandScaleSizes.length);
  renderedSizes.forEach((rendered, index) => {
    expect(rendered.complete).toBe(true);
    expect(rendered.naturalWidth).toBeGreaterThan(0);
    expect(rendered.naturalHeight).toBeGreaterThan(0);
    expect(rendered.width).toBe(brandScaleSizes[index]);
    expect(rendered.height).toBe(brandScaleSizes[index]);
  });
  for (const path of legacyBrandAssetPaths) {
    const response = await page.request.get(new URL(path, appBaseUrl).href);
    expect(response.status(), `${path} should be retired`).toBe(404);
  }
  expect(runtimeErrors).toEqual([]);
});

test("Evidence Aperture remains visible in forced colors", async ({ page }) => {
  await page.emulateMedia({ forcedColors: "active", reducedMotion: "reduce" });
  await gotoApp(page);

  const mark = page.locator("#brand-mark");
  await expect(mark).toBeVisible();
  const partStyles = await mark.evaluate((element, selectors) => selectors.map((selector) => {
    const part = element.querySelector(selector);
    const style = getComputedStyle(part);
    return { opacity: style.opacity, stroke: style.stroke, visibility: style.visibility };
  }), brandPartSelectors);
  for (const style of partStyles) {
    expect(style.visibility).toBe("visible");
    expect(style.opacity).toBe("1");
    expect(style.stroke).not.toBe("none");
    expect(style.stroke).not.toBe("rgba(0, 0, 0, 0)");
  }
});

test("initial workspace is keyboard-operable and axe-clean", async ({ page }) => {
  await gotoApp(page);
  await expect(page.getByRole("heading", { name: "Trace every answer back to its source" })).toBeVisible();

  const assistantTab = page.getByRole("tab", { name: "Clinical Assistant" });
  const overviewTab = page.getByRole("tab", { name: "System Overview" });
  await assistantTab.focus();
  await page.keyboard.press("ArrowRight");
  await expect(overviewTab).toBeFocused();
  await expect(overviewTab).toHaveAttribute("aria-selected", "true");
  await page.keyboard.press("ArrowLeft");
  await expect(assistantTab).toBeFocused();

  const results = await new AxeBuilder({ page }).analyze();
  expect(results.violations).toEqual([]);
});

test("answer exposes one selected passage and returns focus from mobile sheet", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await gotoApp(page);
  await page.getByLabel("Ask a clinical question").fill("What discharge diagnoses are documented?");
  await page.getByRole("button", { name: "Send" }).click();

  await expect(page.getByText("Source-support check passed")).toBeVisible();
  const evidenceTrigger = page.getByRole("button", { name: /Review 5 evidence passages/ });
  await evidenceTrigger.click();
  await expect(page.getByRole("dialog", { name: "Evidence inspector" })).toBeVisible();
  await expect(page.locator(".evidence-passage")).toHaveCount(1);
  await page.getByRole("tab", { name: "Evidence passage 2" }).click();
  await expect(page.getByText("Passage content 2.", { exact: false })).toBeVisible();
  const sheetAxeResults = await new AxeBuilder({ page }).include("#evidence-inspector").analyze();
  expect(sheetAxeResults.violations).toEqual([]);

  await page.getByRole("button", { name: "Close evidence inspector" }).click();
  await expect(evidenceTrigger).toBeFocused();
  await expect(page.locator("#evidence-inspector")).toHaveAttribute("hidden", "");
});

test("loading uses an honest indeterminate state and blocks double submission", async ({ page }) => {
  await page.route("**/ask", async (route) => {
    await new Promise((resolve) => setTimeout(resolve, 1200));
    await route.continue();
  });
  await gotoApp(page);
  await page.getByLabel("Ask a clinical question").fill("What medications were prescribed at discharge?");
  await page.getByRole("button", { name: "Send" }).click();

  await expect(page.getByRole("status")).toContainText("Processing locally");
  await expect(page.locator("#assistant-workspace")).toHaveAttribute("aria-busy", "true");
  await expect(page.getByRole("button", { name: "Send" })).toBeDisabled();
  await expect(page.locator(".user-message")).toHaveCount(1);
  await expect(page.locator("#assistant-workspace")).toHaveAttribute("aria-busy", "false", { timeout: 10000 });
});

test("Evidence Field completes once and uses capped depth only for fine pointers", async ({ page }) => {
  await installMotionProbe(page);
  await gotoApp(page);

  const canvas = page.locator("#evidence-canvas");
  await expect(canvas).toBeVisible();
  expect(await page.evaluate(() => matchMedia("(pointer: fine)").matches)).toBe(true);
  await expect(canvas).toHaveAttribute("data-depth-enabled", "true");
  await expect(canvas).toHaveAttribute("data-animation-state", "static", { timeout: 2500 });

  const settledProbe = await page.evaluate(() => ({ ...window.__motionProbe }));
  await page.waitForTimeout(350);
  const idleProbe = await page.evaluate(() => ({ ...window.__motionProbe }));
  expect(idleProbe.pending).toBe(0);
  expect(idleProbe.scheduled).toBe(settledProbe.scheduled);

  const beforePointer = await canvasSignature(canvas);
  const field = page.locator(".constellation");
  const box = await field.boundingBox();
  await field.hover({ position: { x: box.width - 4, y: 4 } });
  await expect.poll(() => depthOffsets(canvas)).not.toEqual({ x: 0, y: 0 });
  const offsets = await depthOffsets(canvas);
  expectDepthWithinCap(offsets);
  await expect.poll(() => canvasSignature(canvas)).not.toBe(beforePointer);

  await page.waitForTimeout(100);
  const afterPointerProbe = await page.evaluate(() => ({ ...window.__motionProbe }));
  await page.waitForTimeout(350);
  const pointerIdleProbe = await page.evaluate(() => ({ ...window.__motionProbe }));
  expect(pointerIdleProbe.pending).toBe(0);
  expect(pointerIdleProbe.scheduled).toBe(afterPointerProbe.scheduled);
  await expect(canvas).toHaveAttribute("data-animation-state", "static");
});

test("coarse pointers cannot activate Evidence Field depth", async ({ browser }) => {
  const context = await browser.newContext({
    baseURL: appBaseUrl,
    hasTouch: true,
    isMobile: true,
    viewport: { width: 390, height: 844 },
  });
    const page = await context.newPage();
    try {
      await gotoApp(page);
      const canvas = page.locator("#evidence-canvas");
      expect(await page.evaluate(() => matchMedia("(pointer: coarse)").matches)).toBe(true);
      await expect(canvas).toHaveAttribute("data-depth-enabled", "false");
      await canvas.scrollIntoViewIfNeeded();
      await expect(canvas).toHaveAttribute("data-animation-state", "static", { timeout: 2500 });
    expect(await depthOffsets(canvas)).toEqual({ x: 0, y: 0 });
    const beforePointer = await canvasSignature(canvas);
    const box = await canvas.boundingBox();
    await page.mouse.move(box.x + box.width - 2, box.y + 2);
    await page.waitForTimeout(100);
    expect(await depthOffsets(canvas)).toEqual({ x: 0, y: 0 });
    expect(await canvasSignature(canvas)).toBe(beforePointer);
  } finally {
    await context.close();
  }
});

test("reduced motion renders all identity graphics in their final static state", async ({ page }) => {
  await installMotionProbe(page);
  await page.emulateMedia({ reducedMotion: "reduce" });
  await gotoApp(page);
  expect(await page.evaluate(() => matchMedia("(prefers-reduced-motion: reduce)").matches)).toBe(true);

  const mark = page.locator("#brand-mark");
  const canvas = page.locator("#evidence-canvas");
  await expect(canvas).toBeVisible();
  await expect(canvas).toHaveAttribute("data-animation-state", "static");
  await expect(canvas).toHaveAttribute("data-depth-enabled", "false");
  expect(await depthOffsets(canvas)).toEqual({ x: 0, y: 0 });
  expect(await mark.evaluate((element) => element.getAnimations({ subtree: true }).length)).toBe(0);
  const markPartStyles = await mark.evaluate((element, selectors) => selectors.map((selector) => {
    const style = getComputedStyle(element.querySelector(selector));
    return { opacity: style.opacity, transform: style.transform };
  }), brandPartSelectors);
  expect(markPartStyles).toEqual(brandPartSelectors.map(() => ({ opacity: "1", transform: "none" })));

  const beforePointer = await canvasSignature(canvas);
  const box = await canvas.boundingBox();
  await page.mouse.move(box.x + box.width - 2, box.y + 2);
  await page.waitForTimeout(100);
  expect(await canvasSignature(canvas)).toBe(beforePointer);
  expect(await depthOffsets(canvas)).toEqual({ x: 0, y: 0 });

  await page.getByRole("tab", { name: "System Overview" }).click();
  await expect(page.getByRole("heading", { name: "Understand the evidence path and its limits" })).toBeVisible();
  const flow = page.locator("#overview-panel .architecture-flow[data-reveal]");
  await scrollFlowToRatio(page, 0.4);
  await expect(flow).toHaveAttribute("data-reveal-state", "revealed");
  const stageStyles = await flow.locator("li").evaluateAll((stages) => stages.map((stage) => ({
    opacity: getComputedStyle(stage).opacity,
    transform: getComputedStyle(stage).transform,
  })));
  for (const style of stageStyles) {
    expect(style.opacity).toBe("1");
    expect(style.transform).toBe("none");
  }
  expect(await flow.evaluate((element) => element.getAnimations({ subtree: true }).length)).toBe(0);
});

test("architecture trace reveals at 20 percent visibility and does not replay", async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 500 });
  await gotoApp(page);
  await page.getByRole("tab", { name: "System Overview" }).click();

  const flow = page.locator("#overview-panel .architecture-flow[data-reveal]");
  await expect(flow).toHaveAttribute("data-reveal-state", "pending");
  await scrollFlowToRatio(page, 0.1);
  await page.waitForTimeout(120);
  await expect(flow).toHaveAttribute("data-reveal-state", "pending");

  await scrollFlowToRatio(page, 0.35);
  await expect(flow).toHaveAttribute("data-reveal-state", "revealed");
  const timings = await flow.locator("li").evaluateAll((stages) => stages.map((stage) => {
    const transition = getComputedStyle(stage);
    return {
      delay: transition.transitionDelay,
      duration: transition.transitionDuration,
    };
  }));
  expect(timings).toHaveLength(5);
  expect(timings.map((timing) => timing.duration)).toEqual(Array(5).fill("0.22s, 0.22s"));
  expect(timings.map((timing) => timing.delay.split(",")[0].trim())).toEqual(["0s", "0.04s", "0.08s", "0.12s", "0.16s"]);

  await page.waitForTimeout(450);
  const firstAnimations = await flow.evaluate((element) => element.getAnimations({ subtree: true }).map((animation) => ({
    currentTime: animation.currentTime,
    playState: animation.playState,
    startTime: animation.startTime,
  })));
  await page.locator(".overview-scroll").evaluate((scroller) => { scroller.scrollTop = 0; });
  await page.waitForTimeout(120);
  await expect(flow).toHaveAttribute("data-reveal-state", "revealed");
  await scrollFlowToRatio(page, 0.45);
  await page.waitForTimeout(120);
  await expect(flow).toHaveAttribute("data-reveal-state", "revealed");
  const secondAnimations = await flow.evaluate((element) => element.getAnimations({ subtree: true }).map((animation) => ({
    currentTime: animation.currentTime,
    playState: animation.playState,
    startTime: animation.startTime,
  })));
  expect(secondAnimations).toEqual(firstAnimations);
});

test("identity and overview refinements make no remote requests", async ({ page }) => {
  const remoteRequests = [];
  page.on("request", (request) => {
    const url = new URL(request.url());
    if (["http:", "https:"].includes(url.protocol) && url.origin !== new URL(appBaseUrl).origin) {
      remoteRequests.push(request.url());
    }
  });

  await gotoApp(page);
  await expect(page.locator("#evidence-canvas")).toHaveAttribute("data-animation-state", "static", { timeout: 2500 });
  await page.getByRole("tab", { name: "System Overview" }).click();
  await scrollFlowToRatio(page, 0.45);
  await expect(page.locator("#overview-panel .architecture-flow[data-reveal]")).toHaveAttribute("data-reveal-state", "revealed");
  await page.getByRole("tab", { name: "Clinical Assistant" }).click();
  await page.getByLabel("Ask a clinical question").fill("What discharge diagnoses are documented?");
  await page.getByRole("button", { name: "Send" }).click();
  await expect(page.locator(".response-answer")).toBeVisible();
  await expect(page.getByText("Source-support check passed")).toBeVisible();
  expect(remoteRequests).toEqual([]);
});

test("long local processing produces one stable announcement", async ({ page }) => {
  await page.clock.install();
  let releaseRequest;
  await page.route("**/ask", async (route) => {
    await new Promise((resolve) => {
      releaseRequest = resolve;
    });
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        answer: "Grounded answer.",
        route: "retrieve",
        tool_used: "Retrieved 1 evidence passage",
        citations: [],
        reflection: { supported: true, unsupported_claims: [] },
        needs_clarification: false,
        fda_result: null,
      }),
    });
  });

  await gotoApp(page);
  await page.getByLabel("Ask a clinical question").fill("What is documented at discharge?");
  await page.getByRole("button", { name: "Send" }).click();
  await expect(page.getByRole("status")).toContainText("Processing locally");
  await expect.poll(() => Boolean(releaseRequest)).toBe(true);

  await page.clock.fastForward(21000);
  const announcer = page.locator("#global-announcer");
  await expect(announcer).toHaveText("Still processing locally. CPU generation can take longer.");
  await page.clock.fastForward(60000);
  await expect(announcer).toHaveText("Still processing locally. CPU generation can take longer.");

  releaseRequest();
  await expect(page.locator("#assistant-workspace")).toHaveAttribute("aria-busy", "false");
});

test("layout has no horizontal overflow at 200 percent text size", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await gotoApp(page);
  await page.evaluate(() => {
    document.documentElement.style.fontSize = "200%";
  });
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
  expect(overflow).toBeLessThanOrEqual(1);
});

test("clarification, FDA, support-gap, and server-error states remain distinct", async ({ page }) => {
  await gotoApp(page);

  const ask = async (question, selector) => {
    await page.getByLabel("Ask a clinical question").fill(question);
    await page.getByRole("button", { name: "Send" }).click();
    await expect(page.locator(selector)).toBeVisible();
  };

  await ask("Please clarify the admission", ".response-clarification");
  await expect(page.locator(".response-clarification")).toContainText("Clarification needed");

  await page.getByRole("button", { name: "New session" }).click();
  await ask("Show the FDA label for metformin", ".response-fda");
  await expect(page.locator(".response-fda")).toContainText(
    "FDA label excerpts; formatting normalized for readability. Not personalized medical advice.",
  );
  await expect(page.getByRole("link", { name: "Open FDA label" })).toHaveAttribute("href", /labels\.fda\.gov/);

  await page.getByRole("button", { name: "New session" }).click();
  await ask("Give an unsupported answer", ".response-refusal");
  await expect(page.getByText("Potential source-support gap", { exact: true })).toBeVisible();

  await page.getByRole("button", { name: "New session" }).click();
  await ask("Trigger a server error", ".response-error");
  await expect(page.getByRole("alert")).toContainText("We could not complete this request");
  await expect(page.getByRole("alert")).not.toContainText(/Traceback|RuntimeError|Exception:/);
});

test("network failure and long answers with missing metadata remain contained", async ({ page }) => {
  await page.route("**/ask", (route) => route.abort("failed"));
  await gotoApp(page);
  await page.getByLabel("Ask a clinical question").fill("What is documented?");
  await page.getByRole("button", { name: "Send" }).click();
  await expect(page.getByRole("alert")).toContainText("Unable to reach the local service");

  await page.unroute("**/ask");
  const longAnswer = "The record contains a detailed discharge narrative for clinical review. ".repeat(90);
  await page.route("**/ask", (route) => route.fulfill({
    status: 200,
    contentType: "application/json",
    body: JSON.stringify({ answer: longAnswer }),
  }));
  await page.getByRole("button", { name: "New session" }).click();
  await page.getByLabel("Ask a clinical question").fill("Return a long answer");
  await page.getByRole("button", { name: "Send" }).click();
  await expect(page.locator(".response-answer")).toContainText("detailed discharge narrative");
  await expect(page.locator(".response-meta")).toHaveCount(0);
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
  expect(overflow).toBeLessThanOrEqual(1);
});

test("full loads and repeated resets create isolated client thread IDs", async ({ page }) => {
  const requestBodies = [];
  page.on("request", (request) => {
    if (new URL(request.url()).pathname === "/ask") requestBodies.push(request.postDataJSON());
  });

  const ask = async () => {
    await page.getByLabel("Ask a clinical question").fill("What is documented at discharge?");
    await page.getByRole("button", { name: "Send" }).click();
    await expect(page.locator(".assistant-message")).toHaveCount(1);
  };

  await gotoApp(page);
  await ask();
  await page.getByRole("button", { name: "New session" }).click();
  await expect(page.locator(".message")).toHaveCount(0);
  await ask();
  await page.reload();
  await page.click("[data-enter-app]");
  await page.locator("#app-shell").waitFor({ state: "visible" });
  await ask();

  const threadIds = requestBodies.map((body) => body.thread_id);
  expect(threadIds).toHaveLength(3);
  expect(new Set(threadIds).size).toBe(3);
  for (const threadId of threadIds) {
    expect(threadId).toMatch(/^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/);
  }
});

test("case study shows held-out rows with intervals and the retrieval before and after", async ({ page }) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
  await gotoLanding(page, "public");
  const results = page.locator("#case-evidence .dataset-results");
  await expect(results.locator(".results-group").first()).toHaveText("Held-out questions, fabricated demo notes");
  await expect(results.locator(".result-plot")).toHaveCount(0);
  const golden = results.locator(".dataset-result--golden");
  await expect(golden).toHaveCount(3);
  await expect(golden.nth(0)).toContainText("Finds the right passage (recall@5)");
  await expect(golden.nth(0).locator("strong")).toHaveText("70%");
  await expect(golden.nth(0)).toContainText("Up from 50% before the contextual index.");
  await expect(golden.nth(0)).toContainText("95% interval 55% to 84%");
  await expect(golden.nth(0).locator("svg.result-interval")).toHaveAttribute("aria-hidden", "true");
  await expect(golden.nth(0).locator(".result-interval__range")).toHaveAttribute("x1", "55.0");
  await expect(golden.nth(0).locator(".result-interval__before")).toHaveAttribute("x1", "50.0");
  await expect(golden.nth(1).locator("strong")).toHaveText("60%");
  await expect(golden.nth(2)).toContainText("Refuses when the note is silent");
  await expect(golden.nth(2).locator("strong")).toHaveText("38%");
  await expect(golden.nth(2).locator(".result-interval__before")).toHaveCount(0);
  // The reveal leaves every interval fully drawn under reduced motion.
  expect(await golden.nth(0).locator("svg.result-interval").evaluate((svg) => getComputedStyle(svg).clipPath))
    .not.toContain("100%");
  const axe = await new AxeBuilder({ page }).include("#case-evidence").analyze();
  expect(axe.violations).toEqual([]);
});

test("golden set rows and tables show a pending state without a summary", async ({ page }) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.goto("/room?mode=local&eval=pending");
  const golden = page.locator("#case-evidence .dataset-result--golden");
  await expect(golden).toHaveCount(3);
  for (const row of await golden.all()) {
    await expect(row.locator("strong")).toHaveText("Pending");
    await expect(row.locator(".result-interval__range")).toHaveCount(0);
  }
  await page.click("[data-enter-app]");
  await page.getByRole("tab", { name: "System Overview" }).click();
  await expect(page.locator("#overview-panel .eval-results")).toContainText(
    "Results appear here once the questions are reviewed.",
  );
  await expect(page.locator("#overview-panel .eval-results table")).toHaveCount(2);
});

for (const width of [320, 1280]) {
  test(`overview golden set tables stay contained at ${width}px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 900 });
    await gotoApp(page);
    await page.getByRole("tab", { name: "System Overview" }).click();
    const block = page.locator("#overview-panel .eval-results");
    await expect(block.locator("table")).toHaveCount(4);
    await expect(block).toContainText("Faithfulness check on deliberately broken answers");
    await expect(block).not.toContainText("Waiting for");
    await expect(block.locator("caption").first()).toHaveText("Retrieval, fabricated demo notes, 30 questions");
    await expect(block.locator("tbody th", { hasText: "dense (default)" })).toHaveCount(1);
    await expect(block).toContainText("Poisoned note test");
    const pageOverflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
    expect(pageOverflow).toBeLessThanOrEqual(0);
    for (const wrap of await block.locator(".eval-table-wrap").all()) {
      const box = await wrap.boundingBox();
      expect(box.x + box.width).toBeLessThanOrEqual(width);
    }
    const axe = await new AxeBuilder({ page }).include("#overview-panel .eval-results").analyze();
    expect(axe.violations).toEqual([]);
  });
}

for (const viewport of visualViewports) {
  test(`visual baseline ${viewport.name}`, async ({ page }) => {
    await page.setViewportSize({ width: viewport.width, height: viewport.height });
    await gotoApp(page);
    const evidenceCanvas = page.locator("#evidence-canvas");
    await expect(evidenceCanvas).toHaveAttribute(
      "data-animation-state",
      /^(?:paused|static)$/,
      { timeout: 2500 },
    );
    await expect(page).toHaveScreenshot(`workspace-${viewport.name}.png`, {
      animations: "disabled",
      fullPage: true,
    });
  });
}
