import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import { existsSync, mkdirSync } from "node:fs";
import AxeBuilder from "@axe-core/playwright";
import { chromium, firefox, webkit } from "playwright";

const origin = "http://127.0.0.1:4176";
const api = origin + "/api/v1";
assert.equal(new URL(process.env.FLOODVISION_LOCAL_API_PROXY).hostname, "127.0.0.1");
const wid = process.env.PLATFORM_WORKSPACE;
const other = process.env.PLATFORM_OTHER_WORKSPACE;
const analysis = process.env.PLATFORM_ANALYSIS;
const batch = process.env.PLATFORM_BATCH;
const base = "#/app/" + wid;
const server = spawn(process.execPath, ["node_modules/vite/bin/vite.js", "preview", "--host", "127.0.0.1", "--port", "4176", "--strictPort"]);
const sizes = [[320, 844], [375, 844], [390, 844], [430, 844], [640, 1024], [768, 1024],
  [1024, 900], [1280, 900], [1440, 900], [1920, 900], [2560, 900], [667, 375], [844, 390], [1024, 600]];
const benchmark = process.env.PHASE456L_PLATFORM_BENCHMARK === "1";
const intelligence = process.env.PHASE457_ACTIVITY === "1";
const temporal = process.env.PHASE458_TEMPORAL === "1";
const copilot = process.env.PHASE459_COPILOT === "1";
const folder = copilot ? "docs/screenshots/phase-45-9/platform" :
  temporal ? "docs/screenshots/phase-45-8/platform" : intelligence ? "docs/screenshots/phase-45-7/platform" :
  benchmark ? "docs/screenshots/phase-45-6l/platform" : "docs/screenshots/phase-45-6k";
mkdirSync(folder, { recursive: true });
const ready = (page, name) => page.getByRole("heading", { level: 1, name, exact: true }).waitFor({ timeout: 12000 });
async function navigate(page, hash, title) {
  await page.evaluate((route) => { location.hash = route; }, hash);
  await ready(page, title);
}
async function login(page, email) {
  await page.goto(origin + "/#/login");
  await ready(page, "Sign in");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password", { exact: true }).fill(process.env.REPORT_TEST_PASSWORD);
  const delivery = page.waitForResponse((response) => response.url() === api + "/auth/token" && response.ok());
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await page.waitForURL((url) => url.hash.startsWith("#/app"));
  return "Bearer " + (await (await delivery).json()).access_token;
}
async function scan(page, label) {
  const checks = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21aa", "wcag22aa"]).analyze();
  assert.deepEqual(checks.violations.map((issue) => [issue.id, issue.nodes.map((node) => node.target)]), [], label);
}
function fits(page, label) {
  return page.evaluate(() => document.documentElement.scrollWidth <= innerWidth).then((fits) => assert(fits, label));
}
let browser;
try {
  for (let attempt = 0; !await fetch(api + "/info").then((response) => response.ok).catch(() => false); attempt++) {
    if (attempt >= 80 || server.exitCode !== null) throw Error("The isolated platform API did not start");
    await new Promise((resolve) => setTimeout(resolve, 250));
  }
  const executablePath = process.env.BROWSER_EXECUTABLE ?? ["C:/Program Files/Google/Chrome/Application/chrome.exe"].find(existsSync);
  browser = await chromium.launch({ executablePath });
  const ownerContext = await browser.newContext({ viewport: { width: 1440, height: 900 }, colorScheme: "dark", reducedMotion: "reduce" });
  const owner = await ownerContext.newPage();
  const memberContext = await browser.newContext({ viewport: { width: 1440, height: 900 } });
  const member = await memberContext.newPage();
  const ownerToken = await login(owner, process.env.REPORT_TEST_EMAIL);
  const memberToken = await login(member, process.env.PLATFORM_MEMBER_EMAIL);
  if (copilot) {
    await navigate(owner, base + "/studio/" + analysis, "Analysis record");
    await owner.getByRole("link", { name: "Explain this analysis" }).click();
    await ready(owner, "FloodVision AI Copilot");
    await owner.getByText(analysis, { exact: true }).waitFor();
    await owner.getByLabel("Conversation title").fill("Synthetic analysis review");
    await owner.getByRole("button", { name: "Create conversation" }).click();
    await owner.getByLabel("Scientific question").fill("Explain predicted water in this analysis.");
    await owner.getByRole("button", { name: "Ask Copilot" }).click();
    await owner.getByRole("heading", { name: "Analysis summary" }).waitFor();
    await owner.getByText("Predicted water coverage", { exact: true }).waitFor();
    for (const [width, height] of sizes) {
      await owner.setViewportSize({ width, height });
      await fits(owner, `Copilot overflow at ${width}x${height}`);
      if ([390, 768, 1440].includes(width)) await owner.locator(".copilot").screenshot({
        path: `docs/screenshots/phase-45-9/copilot-${width}.png`,
      });
    }
    await owner.setViewportSize({ width: 1440, height: 900 });
    await scan(owner, "Copilot");
    await owner.getByLabel("Scientific question").fill("<script id='copilot-test'>alert(1)</script>");
    await owner.getByRole("button", { name: "Ask Copilot" }).click();
    await owner.getByText("<script id='copilot-test'>alert(1)</script>", { exact: true }).waitFor();
    assert.equal(await owner.locator("#copilot-test").count(), 0);
    let release;
    let populated;
    const received = new Promise((resolve) => { populated = resolve; });
    const hold = new Promise((resolve) => { release = resolve; });
    const delayedRoute = async (route) => {
      const response = await route.fetch();
      const body = await response.json();
      populated(body);
      await hold;
      await route.fulfill({ response }).catch(() => {});
    };
    await owner.route("**/copilot/conversations/*/turns", delayedRoute);
    try {
      await owner.getByLabel("Scientific question").fill("Inspect delayed source evidence");
      await owner.getByRole("button", { name: "Ask Copilot" }).click();
      assert((await received).evidence.some((card) => card.facts.length > 0));
      await owner.getByRole("button", { name: "Stop waiting" }).click();
      await navigate(owner, "#/app/" + other + "/copilot", "FloodVision AI Copilot");
      release();
      await owner.getByRole("heading", { name: "Start an analysis conversation" }).waitFor();
      assert.equal(await owner.getByText("Inspect delayed source evidence", { exact: true }).count(), 0);
      assert.equal(await owner.getByRole("heading", { name: "Analysis summary" }).count(), 0);
    } finally {
      release();
      await owner.unroute("**/copilot/conversations/*/turns", delayedRoute);
    }
    for (const [route, title, label, context] of [
      ["dashboard", "Intelligence Overview", "Explain workspace activity", "Workspace activity overview"],
      ["analytics", "Analysis analytics", "Explain workspace analytics", "Workspace activity overview"],
      ["reports/" + analysis, "Reports and exports", "Explain this report", "Report metadata"],
      ["explorer/" + analysis, "GIS Explorer", "Explain GIS layers", "GIS layers"],
      ["batches/" + batch, "Batch activity", "Explain this batch", "Batch"],
      ["research", "Research Intelligence Center", "Explain this experiment", "Research experiment"],
    ]) {
      await navigate(owner, base + "/" + route, title);
      await owner.getByRole("link", { name: label }).click();
      await ready(owner, "FloodVision AI Copilot");
      await owner.locator(".copilot aside dt").filter({ hasText: new RegExp("^" + context + "$") }).waitFor();
    }
  }
  if (intelligence) {
    const stream = owner.waitForResponse((response) => response.url().endsWith("/activity/stream") && response.ok());
    await navigate(owner, base + "/activity", "Real-time intelligence");
    await stream;
    await owner.getByRole("heading", { name: "Current activity" }).waitFor();
    await owner.locator(`a[href="${base}/reports/${analysis}"]`).first().waitFor();
    const snapshot = await owner.request.get(api + "/workspaces/" + wid + "/activity", {
      headers: { Authorization: ownerToken },
    });
    assert.equal(snapshot.status(), 200);
    assert((await snapshot.json()).recent.some((entry) => entry.kind === "report" && entry.state === "ready"));
    assert.equal((await member.request.get(api + "/workspaces/" + other + "/activity", {
      headers: { Authorization: memberToken },
    })).status(), 404);
    const discovery = owner.locator(".intelligence-panel").filter({ has: owner.getByRole("heading", {
      name: "Environmental context and satellite discovery",
    }) });
    const resumed = await owner.evaluate(async ({ path, credential }) => {
      async function next(id) {
        const controller = new AbortController();
        try {
          const response = await fetch(path, { headers: { Authorization: credential, ...(id ? { "Last-Event-ID": id } : {}) },
            signal: controller.signal });
          const reader = response.body.getReader();
          return new TextDecoder().decode((await reader.read()).value);
        } finally { controller.abort(); }
      }
      const first = await next();
      return { first, continued: await next(/^id: (\w+)/.exec(first)?.[1]) };
    }, { path: api + "/workspaces/" + wid + "/activity/stream", credential: ownerToken });
    assert.match(resumed.first, /event: workspace/);
    assert.match(resumed.continued, /heartbeat/);
    const disconnect = (route) => route.abort("connectionreset");
    await owner.route("**/activity/stream", disconnect);
    await navigate(owner, base + "/analytics", "Analysis analytics");
    const reconciled = owner.waitForResponse((response) => response.url().endsWith("/activity") && response.ok());
    await navigate(owner, base + "/activity", "Real-time intelligence");
    await reconciled;
    await owner.getByRole("status").filter({ hasText: "Polling" }).waitFor();
    await owner.unroute("**/activity/stream", disconnect);
    await owner.getByRole("status").filter({ hasText: "Live" }).waitFor({ timeout: 15000 });
    await discovery.getByLabel("West longitude").fill("72");
    await discovery.getByLabel("South latitude").fill("32");
    await discovery.getByLabel("East longitude").fill("73");
    await discovery.getByLabel("North latitude").fill("33");
    await discovery.getByLabel("Acquisition start").fill("2025-01-01");
    await discovery.getByLabel("Acquisition end").fill("2025-01-02");
    await discovery.getByRole("button", { name: "Get environmental context" }).click();
    await discovery.getByText("Synthetic Sentinel-1 example · Simulated GRD").waitFor();
    const evidence = "docs/screenshots/phase-45-7";
    mkdirSync(evidence, { recursive: true });
    for (const [width, height, layout] of [[1440, 900, "desktop"], [768, 1024, "tablet"], [390, 844, "mobile"]]) {
      await owner.setViewportSize({ width, height });
      await fits(owner, "Activity overflow on " + layout);
      await owner.locator(".activity-page").screenshot({ path: `${evidence}/activity-${layout}.png` });
    }
    await owner.setViewportSize({ width: 1440, height: 900 });
    await scan(owner, "live activity");
    if (copilot) {
      await owner.getByRole("link", { name: "Interpret watch data" }).click();
      await ready(owner, "FloodVision AI Copilot");
      await owner.locator(".copilot aside dt").filter({ hasText: /^Watch zone$/ }).waitFor();
    }
  }
  if (temporal) {
    await navigate(owner, base + "/temporal", "Temporal change and exposure");
    for (const [name, id, time] of [["Before", analysis, "2025-01-01T12:00"],
      ["After", process.env.PLATFORM_AFTER, "2025-01-02T12:00"]]) {
      const fields = owner.getByRole("group", { name, exact: true });
      await fields.locator(`option[value="${id}"]`).waitFor({ state: "attached" });
      await fields.getByRole("combobox", { name: "Analysis", exact: true }).selectOption(id);
      await fields.getByLabel("Acquisition date and time (UTC)").fill(time);
      await fields.getByLabel("Acquisition reference").fill("Synthetic " + name + " acquisition");
    }
    await owner.getByLabel("I verified matching", { exact: false }).check();
    await owner.getByLabel("Include explicitly synthetic exposure references").check();
    await owner.getByRole("button", { name: "Compare acquisitions" }).click();
    await owner.getByRole("heading", { name: "Synthetic exposure estimates" }).waitFor();
    await owner.waitForFunction(() => [...document.querySelectorAll(".temporal-raster img")].every((image) => image.naturalWidth > 0));
    const maps = owner.locator(".temporal-panel").filter({ has: owner.getByRole("heading", { name: "Comparison maps" }) });
    await maps.screenshot({ path: "docs/screenshots/phase-45-8/temporal-side-by-side.png" });
    await owner.getByLabel("Display", { exact: true }).selectOption("swipe");
    const swipe = owner.getByRole("slider", { name: "Before image coverage" });
    await swipe.press("Home");
    await swipe.press("ArrowRight");
    assert.equal(await swipe.inputValue(), "1");
    await swipe.press("Home");
    await swipe.press("PageUp");
    await maps.screenshot({ path: "docs/screenshots/phase-45-8/temporal-swipe.png" });
    await owner.getByLabel("Display", { exact: true }).selectOption("change");
    await owner.getByLabel("Native column").fill("42");
    await owner.getByText("Cell center", { exact: false }).waitFor();
    await owner.getByLabel("Display", { exact: true }).selectOption("exposure");
    await owner.getByLabel("Reference layer").selectOption("road");
    await owner.getByLabel("Show reference").uncheck();
    assert.equal(await owner.locator(".temporal-outline").count(), 0);
    await owner.getByLabel("Show reference").check();
    const download = owner.waitForEvent("download");
    await owner.getByRole("button", { name: "Export change GeoTIFF" }).click();
    assert.equal((await download).suggestedFilename(), "floodvision-water-change-v1.tif");
    for (const [width, height] of sizes) {
      await owner.setViewportSize({ width, height });
      await fits(owner, `Temporal overflow at ${width}x${height}`);
      if ([390, 768, 1440].includes(width)) await owner.locator(".temporal").screenshot({
        path: `docs/screenshots/phase-45-8/temporal-${width}.png`,
      });
    }
    await owner.setViewportSize({ width: 1440, height: 900 });
    await scan(owner, "temporal exposure");
    if (copilot) {
      await owner.getByRole("link", { name: "Explain selected temporal changes" }).click();
      await ready(owner, "FloodVision AI Copilot");
      await owner.locator(".copilot aside dt").filter({ hasText: /^Temporal comparison$/ }).waitFor();
    }
  }
  const routes = [
    ["workspaces", "#/app", "Your workspaces"], ["settings", "#/app/settings", "Account settings"],
    ["workspace", base, "Synthetic reporting fixtures"], ["dashboard", base + "/dashboard", "Intelligence Overview"],
    ["studio", base + "/studio", "Analysis Studio"], ["analysis", base + "/studio/" + analysis, "Analysis record"],
    ["gis", base + "/explorer/" + analysis, "GIS Explorer"], ["analytics", base + "/analytics", "Analysis analytics"],
    ["batches", base + "/batches", "Batch processing"], ["batch", base + "/batches/" + batch, "Batch activity"],
    ["research", base + "/research", "Research Intelligence Center"], ["reports", base + "/reports", "Reports and exports"],
    ["report", base + "/reports/" + analysis, "Reports and exports"],
  ];
  for (const [key, route, title] of routes) {
    const started = performance.now();
    await navigate(owner, route, title);
    if (key === "report") await owner.getByText("Report ready", { exact: true }).waitFor();
    if (key === "dashboard") await owner.getByRole("heading", { name: "Total analyses", exact: true }).waitFor();
    if (key === "analytics") await owner.getByRole("heading", { name: "Measurement distributions" }).waitFor();
    if (key === "batches") await owner.getByRole("heading", { name: "Batch history" }).waitFor();
    if (benchmark && ["dashboard", "research", "gis", "analytics"].includes(key)) {
      console.log(`protected_${key}_arrival_ms=${(performance.now() - started).toFixed(2)}`);
    }
    for (const [width, height] of sizes) {
      await owner.setViewportSize({ width, height });
      await owner.evaluate(() => new Promise((resolve) => requestAnimationFrame(() => requestAnimationFrame(resolve))));
      await fits(owner, `${key} overflow at ${width}x${height}`);
      if (width === 390 && ["dashboard", "analytics", "batch", "research", "report"].includes(key)) {
        await owner.locator("main").screenshot({ path: `${folder}/${key}-mobile.png` });
      }
    }
    await owner.setViewportSize({ width: 1440, height: 900 });
    if (["dashboard", "analysis", "gis", "analytics", "batches", "research", "report"].includes(key)) await scan(owner, key);
    console.log(key + ": 14 viewport configurations passed");
  }

  await navigate(owner, "#/app/settings", "Account settings");
  for (const theme of ["light", "dark", "system"]) {
    await owner.getByLabel("Theme").selectOption(theme);
    assert.equal(await owner.getByLabel("Theme").inputValue(), theme);
  }
  await owner.setViewportSize({ width: 390, height: 844 });
  await owner.getByRole("button", { name: "Menu", exact: true }).click();
  await owner.getByRole("dialog", { name: "Workspace navigation" }).waitFor();
  await owner.keyboard.press("Escape");
  await owner.waitForFunction(() => document.activeElement?.textContent === "Menu");
  await navigate(owner, base + "/research", "Research Intelligence Center");
  await owner.evaluate(() => { document.documentElement.style.fontSize = "125%"; });
  await fits(owner, "Research overflows with larger root text");
  await owner.evaluate(() => { document.documentElement.style.fontSize = ""; });
  const cdp = await ownerContext.newCDPSession(owner);
  if (benchmark) console.log(`chromium_heap=${JSON.stringify(await cdp.send("Runtime.getHeapUsage"))}`);
  await cdp.send("Emulation.setPageScaleFactor", { pageScaleFactor: 1.25 });
  assert.equal(Math.round(100 * await owner.evaluate(() => visualViewport.scale)), 125);
  await cdp.send("Emulation.setPageScaleFactor", { pageScaleFactor: 1 });
  assert(await owner.evaluate(() => matchMedia("(prefers-reduced-motion: reduce)").matches));
  await owner.setViewportSize({ width: 1440, height: 900 });
  await owner.getByRole("button", { name: "Switch workspace", exact: true }).click();
  const switcher = owner.getByRole("dialog", { name: "Switch workspace" });
  await switcher.getByRole("button", { name: /Empty integration workspace/ }).click();
  await ready(owner, "Empty integration workspace");
  await navigate(owner, "#/app/" + other + "/reports/" + analysis, "Reports and exports");
  await owner.getByRole("alert").waitFor();
  assert.equal(await owner.getByText("Report ready", { exact: true }).count(), 0);

  await navigate(member, base + "/batches", "Batch processing");
  await member.getByLabel("GeoTIFF files").waitFor();
  const memberPath = api + "/workspaces/" + wid + "/members/" + process.env.PLATFORM_MEMBER_ID;
  const mutate = { Authorization: ownerToken };
  assert.equal((await owner.request.patch(memberPath, { headers: mutate, data: { role: "viewer" } })).status(), 200);
  await member.evaluate(() => window.dispatchEvent(new Event("focus")));
  await member.getByLabel("GeoTIFF files").waitFor({ state: "detached" });
  const memberHeaders = { Authorization: memberToken, "Idempotency-Key": "phase456k-viewer-check" };
  assert.equal((await member.request.post(api + "/workspaces/" + wid + "/batches", {
    headers: memberHeaders, data: { upload_ids: [process.env.PLATFORM_UPLOAD] },
  })).status(), 403);
  await navigate(member, base + "/reports/" + analysis, "Reports and exports");
  await member.getByText("Report ready", { exact: true }).waitFor();
  assert.equal((await member.request.post(api + "/analyses/" + analysis + "/report", { headers: memberHeaders })).status(), 403);
  let release;
  let resolvePdf;
  const held = new Promise((resolve) => { release = resolve; });
  const captured = new Promise((resolve) => { resolvePdf = resolve; });
  await member.route("**/report/pdf", async (route) => {
    const response = await route.fetch();
    resolvePdf(response.ok() && (await response.body()).subarray(0, 5).toString() === "%PDF-");
    await held;
    await route.fulfill({ response }).catch(() => {});
  });
  await member.getByRole("button", { name: "Preview PDF" }).click();
  assert(await captured);
  try {
    const controller = new AbortController();
    try {
      const reader = intelligence ? (await fetch(api + "/workspaces/" + wid + "/activity/stream", {
        headers: { Authorization: memberToken }, signal: AbortSignal.any([controller.signal, AbortSignal.timeout(12000)]),
      })).body.getReader() : null;
      const decoder = new TextDecoder();
      if (reader) assert.match(decoder.decode((await reader.read()).value), /event: workspace/);
      assert.equal((await owner.request.delete(memberPath, { headers: mutate })).status(), 204);
      if (reader) {
        let tail = "";
        for (let chunk = await reader.read(); !chunk.done; chunk = await reader.read()) {
          tail += decoder.decode(chunk.value);
        }
        assert.match(tail, /event: revoked/);
        assert.doesNotMatch(tail, /event: workspace/);
      }
    } finally { controller.abort(); }
    await member.evaluate(() => window.dispatchEvent(new Event("focus")));
    await ready(member, "Workspace unavailable");
  } finally {
    release();
    await member.unroute("**/report/pdf");
  }
  assert.equal(await member.getByRole("region", { name: "Scientific PDF preview" }).count(), 0);
  for (const path of [`/analyses/${analysis}/report/pdf`, `/analyses/${analysis}/artifacts`, `/workspaces/${wid}/batches/${batch}`]) {
    assert.equal((await member.request.get(api + path, { headers: memberHeaders })).status(), 404);
  }
  const refresh = member.waitForResponse((response) => response.url() === api + "/auth/refresh" && response.ok());
  await member.reload();
  await refresh;
  await ready(member, "Workspace unavailable");
  const logout = member.waitForResponse((response) => response.url() === api + "/auth/logout" && response.status() === 204);
  await member.getByRole("button", { name: "Sign out", exact: true }).click();
  await logout;
  await ready(member, "Sign in");
  assert.equal((await member.request.get(api + "/auth/me", { headers: memberHeaders })).status(), 401);
  await login(member, process.env.PLATFORM_OUTSIDER_EMAIL);
  await navigate(member, base + "/reports/" + analysis, "Workspace unavailable");
  const keys = await member.evaluate(() => [...Object.keys(localStorage), ...Object.keys(sessionStorage)]);
  assert(keys.every((key) => key === "floodvision.theme"));
  console.log("Workspace switch, role downgrade, viewer limits, report cancellation, membership revocation, refreshed session, logout and account switching passed.");
  for (const engine of [firefox, webkit]) {
    if (!existsSync(engine.executablePath())) console.log(engine.name() + " unavailable in the installed Playwright environment");
  }
} finally {
  await browser?.close();
  server.kill();
}
