import assert from "node:assert/strict";
import { execFileSync, spawn } from "node:child_process";
import { existsSync, mkdirSync } from "node:fs";
import { readFile } from "node:fs/promises";
import AxeBuilder from "@axe-core/playwright";
import { chromium } from "playwright";
import { verifyResearch } from "./research-browser.mjs";

const origin = "http://127.0.0.1:4176";
assert.equal(new URL(process.env.FLOODVISION_LOCAL_API_PROXY).hostname, "127.0.0.1");
const workspace = origin + "/#/app/" + process.env.BATCH_TEST_WORKSPACE;
const server = spawn(process.execPath, ["node_modules/vite/bin/vite.js", "preview", "--host", "127.0.0.1", "--port", "4176", "--strictPort",
  ...(process.env.BATCH_TEST_DIST ? ["--outDir", process.env.BATCH_TEST_DIST] : [])]);
let browser;
try {
  for (let attempt = 0; !await fetch(origin + "/api/v1/info").then((result) => result.ok).catch(() => false); attempt++) {
    if (attempt >= 80 || server.exitCode !== null) throw Error("Local API unavailable");
    await new Promise((resolve) => setTimeout(resolve, 250));
  }
  const executablePath = process.env.BROWSER_EXECUTABLE ?? ["C:/Program Files/Google/Chrome/Application/chrome.exe"].find(existsSync);
  browser = await chromium.launch({ executablePath });
  const context = await browser.newContext({ viewport: { width: 1440, height: 900 }, colorScheme: "dark", reducedMotion: "reduce" });
  const page = await context.newPage();
  const authTraffic = [];
  const authRoute = request => new URL(request.url()).pathname.match(/\/api\/v1\/auth\/(token|refresh|me)$/)?.[1];
  page.on("response", response => {
    const route = authRoute(response.request());
    if (route) authTraffic.push({ route, status: response.status() });
  });
  page.on("requestfailed", request => {
    const route = authRoute(request);
    if (route) authTraffic.push({ route, origin: new URL(request.url()).origin, error: request.failure()?.errorText });
  });
  await page.goto(origin + "/#/login");
  await page.getByLabel("Email").fill(process.env.BATCH_TEST_EMAIL);
  await page.getByLabel("Password", { exact: true }).fill(process.env.BATCH_TEST_PASSWORD);
  const tokenReply = page.waitForResponse(response => new URL(response.url()).pathname === "/api/v1/auth/token"
    && response.request().method() === "POST");
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  const token = await tokenReply.catch(async () => {
    const formsValid = await page.locator("form").first().evaluate(form => form.checkValidity()).catch(() => false);
    const error = await page.getByRole("alert").first().isVisible();
    throw Error("No isolated sign-in response. " + JSON.stringify({authTraffic, formsValid, error}));
  });
  assert.equal(token.status(), 200, "Isolated browser sign-in");
  await page.waitForURL((url) => url.hash.startsWith("#/app"));
  if (process.env.PHASE456I_BROWSER === "1") await verifyResearch(page, workspace);
  else await verifyAnalyticsAndBatch(page);
} finally {
  await browser?.close();
  server.kill();
}

async function verifyAnalyticsAndBatch(page) {
  async function capture(module) {
    const folder = process.env.BATCH_TEST_SCREENSHOTS ?? "docs/screenshots/phase-45-6h";
    mkdirSync(folder, { recursive: true });
    const widths = [[1440, 900, "desktop"], [768, 1000, "tablet"], [390, 844, "mobile"]];
    for (const [width, height, layout] of widths) {
      await page.setViewportSize({ width, height });
      await page.evaluate(() => new Promise((resolve) => requestAnimationFrame(() => requestAnimationFrame(resolve))));
      assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), "Overflow on " + layout);
      await page.locator(".gis").screenshot({ path: `${folder}/${module}-${layout}.png` });
    }
    const scan = await new AxeBuilder({ page }).include(".gis").withTags(["wcag2a", "wcag2aa", "wcag21aa"]).analyze();
    assert.deepEqual(scan.violations.map(({ id }) => id), []);
    await page.setViewportSize({ width: 1440, height: 900 });
  }

  await page.goto(workspace + "/analytics");
  await page.getByRole("heading", { name: "Measurement distributions" }).waitFor();
  await page.getByRole("region", { name: "Measurement distributions" }).getByText("Predicted water coverage (%)").waitFor();
  await page.getByLabel("Status").selectOption("failed");
  await page.getByText("No measurements available for these filters.").waitFor();
  await page.getByLabel("Status").selectOption("succeeded");
  await page.getByLabel("Model version").selectOption("synthetic-test");
  await page.getByRole("checkbox", { name: "Compare summary-fixture.tif" }).check();
  await page.getByRole("heading", { name: "Analysis comparison" }).waitFor();
  await capture("analytics");

  await page.goto(workspace + "/batches");
  const files = page.getByLabel("GeoTIFF files");
  const buffer = Buffer.concat([Buffer.from([73, 73, 42, 0]), Buffer.from("synthetic upload verification fixture")]);
  const fixture = process.env.BATCH_TEST_VALID_RASTER;
  let interrupted = false;
  await page.route("**/staging/**", async (route) => {
    if (!interrupted && route.request().method() === "PUT") {
      interrupted = true;
      await route.abort();
    } else await route.continue();
  });
  await files.setInputFiles([
    { name: "first.tif", mimeType: "image/tiff", buffer: fixture ? await readFile(fixture) : buffer },
    { name: "second.tif", mimeType: "image/tiff", buffer },
    { name: "invalid.txt", mimeType: "text/plain", buffer },
  ]);
  await page.getByText("Invalid file", { exact: true }).waitFor();
  await page.getByRole("button", { name: "Upload and verify" }).click();
  await page.getByText("1 of 3 files verified", { exact: true }).waitFor({ timeout: 30000 });
  assert(interrupted);
  await page.getByRole("button", { name: "Retry unfinished uploads" }).click();
  await page.getByText("2 of 3 files verified", { exact: true }).waitFor({ timeout: 30000 });
  await capture("batch-upload");
  const storage = process.env.BATCH_TEST_STORAGE;
  if (storage) {
    assert.equal(storage, "floodvision-phase456h-analytics-test-storage-1");
    execFileSync("docker", ["pause", storage], { timeout: 10000 });
  }
  try {
    await page.getByRole("button", { name: "Submit 2 verified files" }).click();
    await page.getByRole("link", { name: "first.tif" }).waitFor();
    await page.getByRole("link", { name: "second.tif" }).waitFor();
    if (storage) await new Promise((resolve) => setTimeout(resolve, 3500));
  } finally {
    if (storage) execFileSync("docker", ["unpause", storage], { timeout: 10000 });
  }
  if (fixture) {
    await page.getByRole("heading", { name: "partially failed" }).waitFor({ timeout: 60000 });
    const outcomes = page.getByRole("list", { name: "Individual analyses" }).getByRole("listitem");
    assert.match(await outcomes.nth(0).innerText(), /succeeded/);
    assert.match(await outcomes.nth(1).innerText(), /invalid raster/);
    await capture("batch-result");
  }
  await page.getByRole("link", { name: "Back to batch history" }).click();
  await page.getByText((fixture ? "2" : "0") + " of 2 finished", { exact: true }).waitFor();
  for (const [module, path, empty] of [
    ["analytics", "analysis-summary", "No analyses match the current filters."],
    ["batches", "batches", "No batches on this page."],
  ]) {
    let release;
    let loaded;
    const hold = new Promise((resolve) => { release = resolve; });
    const populated = new Promise((resolve) => { loaded = resolve; });
    const prefix = `/api/v1/workspaces/${process.env.BATCH_TEST_WORKSPACE}/${path}`;
    const match = (url) => url.pathname === prefix;
    await page.route(match, async (route) => {
      const response = await route.fetch();
      const body = await response.json();
      loaded(response.ok() && (module === "analytics" ? body.total > 0 : body.items.length > 0));
      await hold;
      await route.fulfill({ response }).catch(() => {});
    });
    await page.evaluate((value) => { location.hash = value; }, "#/app");
    await page.getByRole("heading", { name: "Your workspaces", exact: true }).waitFor();
    await page.evaluate((value) => { location.hash = value; }, new URL(workspace + "/" + module).hash);
    assert(await populated);
    try {
      await page.evaluate((value) => { location.hash = value; }, `#/app/${process.env.BATCH_TEST_ALTERNATE}/${module}`);
      await page.getByText(empty, { exact: true }).waitFor();
    } finally {
      release();
      await page.unroute(match);
    }
    await page.getByText(empty, { exact: true }).waitFor();
    assert.equal(await page.getByText("summary-fixture.tif", { exact: true }).count(), 0);
  }
  console.log("Analytics filters, comparison, batch validation, upload recovery, batch history and workspace isolation passed.");
}
