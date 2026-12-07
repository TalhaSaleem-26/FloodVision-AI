import assert from "node:assert/strict";
import { spawn, spawnSync } from "node:child_process";
import { randomUUID } from "node:crypto";
import { mkdirSync, existsSync } from "node:fs";
import { chromium } from "playwright";
import AxeBuilder from "@axe-core/playwright";

const origin = "http://127.0.0.1:4176";
if (new URL(process.env.FLOODVISION_LOCAL_API_PROXY).hostname !== "127.0.0.1") throw Error("Use the disposable loopback API");
const server = spawn(process.execPath, ["node_modules/vite/bin/vite.js", "preview", "--host", "127.0.0.1", "--port", "4176", "--strictPort"], { stdio: "ignore" });
const folder = process.env.FLOODVISION_DASHBOARD_SCREENSHOTS ?? "docs/screenshots/phase-45-6d";
let browser;
try {
  for (let attempt = 0; !(await fetch(origin + "/api/v1/info").then((r) => r.ok).catch(() => false)); attempt++) {
    if (attempt === 60 || server.exitCode !== null) throw Error("Loopback API preview unavailable");
    await new Promise((resolve) => setTimeout(resolve, 100));
  }
  const executablePath = process.env.BROWSER_EXECUTABLE ??
    ["C:/Program Files/Google/Chrome/Application/chrome.exe", "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe"].find(existsSync);
  browser = await chromium.launch({ executablePath });
  const context = await browser.newContext({ viewport: { width: 1440, height: 900 }, colorScheme: "light" });
  const page = await context.newPage();
  await page.clock.install();
  await page.goto(origin + "/#/register");
  await page.getByLabel("Display name").fill("Dashboard verification");
  await page.getByLabel("Email").fill(randomUUID() + "@example.com");
  const password = randomUUID();
  await page.getByLabel("Password", { exact: true }).fill(password);
  await page.getByLabel("Confirm password").fill(password);
  await page.getByRole("button", { name: "Create account" }).click();
  await page.getByLabel("Workspace name").fill("Synthetic verification workspace");
  await page.getByRole("button", { name: "Create workspace" }).click();
  const dashboardLink = page.getByRole("link", { name: "Intelligence dashboard" });
  await dashboardLink.click();
  await page.getByRole("heading", { name: "Intelligence Overview" }).waitFor();
  await page.getByText("No analyses were submitted in this date range.").waitFor();
  mkdirSync(folder, { recursive: true });
  const shot = (name) => page.screenshot({ path: folder + "/" + name + ".png", fullPage: true });
  const scan = async () => {
    const result = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21aa", "wcag22aa"]).analyze();
    assert.deepEqual(result.violations.map(({ id }) => id), []);
  };
  await scan();
  const widths = [320,375,390,430,640,768,1024,1280,1440,1920,2560].map((w) => [w,900]);
  widths.push([667,375],[844,390],[1024,600]);
  for (const [width,height] of widths) {
    await page.setViewportSize({ width,height });
    assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), "Dashboard overflow at " + width);
    const name = { 390: "mobile", 768: "tablet", 1440: "desktop", 2560: "ultrawide" }[width];
    if (name) await shot(name);
  }
  await page.setViewportSize({ width: 1440, height: 900 });
  const failure = "**/analysis-summary?*";
  await page.route(failure, (route) => route.abort());
  await page.getByRole("button", { name: "Refresh dashboard" }).click();
  await page.getByText(/Some dashboard data is unavailable/).waitFor();
  await scan();
  await page.unroute(failure);
  await page.getByRole("button", { name: "Refresh dashboard" }).click();
  await page.getByText("No analyses were submitted in this date range.").waitFor();
  if (process.env.FLOODVISION_DASHBOARD_TEST_SEED === "1") {
    const id = new URL(page.url()).hash.split("/")[2];
    const result = spawnSync("..\\backend\\.venv\\Scripts\\python.exe", ["../backend/tests/seed_dashboard.py", id], { encoding: "utf8" });
    assert.equal(result.status, 0, "Disposable dashboard seeding failed");
    await page.getByRole("button", { name: "Refresh dashboard" }).click();
    await page.getByText("Active analyses in scope: 3", { exact: true }).waitFor();
    await page.getByLabel("Status filter for recent analyses").selectOption("succeeded");
    await page.getByRole("region", { name: "Recent analyses" }).getByText("Succeeded", { exact: true }).waitFor();
    assert.equal(await page.getByRole("region", { name: "Recent analyses" }).getByRole("row").count(), 2);
    await page.getByRole("cell", { name: "0%", exact: true }).waitFor();
    await page.getByRole("cell", { name: "0 km²", exact: true }).waitFor();
    const highlight = page.getByLabel("Highlight analysis");
    await highlight.selectOption({ index: 1 });
    assert.equal(await page.locator(".dashboard-footprints rect.selected").count(), 1);
    for (const [width, height] of widths) {
      await page.setViewportSize({ width, height });
      assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), "Populated dashboard overflow at " + width);
    }
    await page.setViewportSize({ width: 1440, height: 900 });
    await shot("populated");
    await scan();
    let summaryRequests = 0;
    const countSummary = (request) => {
      if (new URL(request.url()).pathname.endsWith("/analysis-summary")) summaryRequests++;
    };
    page.on("request", countSummary);
    await page.clock.runFor(31000);
    assert(summaryRequests > 0, "Active dashboard should poll");
    await page.evaluate(() => {
      Object.defineProperty(document, "hidden", { configurable: true, value: true });
      document.dispatchEvent(new Event("visibilitychange"));
    });
    const whileHidden = summaryRequests;
    await page.clock.runFor(62000);
    assert.equal(summaryRequests, whileHidden, "Dashboard polling must pause in a hidden document");
    await page.evaluate(() => {
      Reflect.deleteProperty(document, "hidden");
      document.dispatchEvent(new Event("visibilitychange"));
    });
    const dashboardHash = new URL(page.url()).hash;
    await page.getByRole("navigation", { name: "Account navigation" }).getByRole("link", { name: "Workspaces", exact: true }).click();
    await page.getByRole("heading", { name: "Your workspaces" }).waitFor();
    const afterExit = summaryRequests;
    await page.clock.runFor(31000);
    assert.equal(summaryRequests, afterExit, "Dashboard polling must stop after navigating away");
    page.off("request", countSummary);
    await page.goto(origin + "/" + dashboardHash);
    await page.getByRole("heading", { name: "Intelligence Overview" }).waitFor();
    await page.getByRole("navigation", { name: "Account navigation" }).getByRole("link", { name: "Workspaces", exact: true }).click();
    await page.getByLabel("Workspace name").fill("Empty comparison workspace");
    await page.getByRole("button", { name: "Create workspace" }).click();
    await page.getByRole("link", { name: "Intelligence dashboard" }).click();
    const emptyHash = new URL(page.url()).hash;
    await page.getByText("No analyses were submitted in this date range.").waitFor();
    await page.goto(origin + "/" + dashboardHash);
    await page.getByText("Active analyses in scope: 3", { exact: true }).waitFor();
    const populatedId = dashboardHash.split("/")[2];
    const held = Promise.withResolvers();
    const release = Promise.withResolvers();
    const pattern = "**/" + populatedId + "/analysis-summary?*";
    await page.route(pattern, async (route) => {
      const response = await route.fetch();
      held.resolve();
      await release.promise;
      await route.fulfill({ response }).catch(() => undefined);
    });
    await page.getByRole("button", { name: "Refresh dashboard" }).click();
    await held.promise;
    await page.evaluate((hash) => { location.hash = hash; }, emptyHash);
    await page.getByText("Empty comparison workspace · owner", { exact: true }).waitFor();
    release.resolve();
    await page.unroute(pattern);
    await page.getByText("No analyses were submitted in this date range.").waitFor();
    assert.equal(await page.getByText("Active analyses in scope: 3", { exact: true }).count(), 0);
    await page.evaluate((hash) => { location.hash = hash; }, dashboardHash);
    await page.getByText("Active analyses in scope: 3", { exact: true }).waitFor();
  }
  await page.getByRole("button", { name: "Customize widgets" }).click();
  await page.getByRole("dialog").waitFor();
  await scan();
  await shot("customize");
  await page.getByRole("checkbox", { name: "Scientific context" }).uncheck();
  await page.keyboard.press("Escape");
  await page.getByRole("dialog").waitFor({ state: "hidden" });
  await page.reload();
  await page.getByRole("heading", { name: "Intelligence Overview" }).waitFor();
  assert.equal(await page.getByRole("heading", { name: "Scientific context" }).count(), 0);
  await page.keyboard.press("Control+k");
  const commands = page.getByRole("dialog", { name: "Quick navigation" });
  await commands.getByLabel("Filter destinations").fill("members");
  assert.equal(await commands.getByRole("link").count(), 1);
  await scan();
  await shot("commands");
  await page.keyboard.press("Escape");
  await commands.waitFor({ state: "hidden" });
  await page.emulateMedia({ colorScheme: "dark" });
  await shot("dark");
  if (process.env.FLOODVISION_DASHBOARD_TEST_SEED === "1") {
    console.log("Seeded dashboard verified zero water metrics, projected extent highlighting, and populated responsive layouts.");
    const dashboard = page.url();
    const workspace = new URL(dashboard).hash.split("/")[2];
    const guestContext = await browser.newContext();
    const guest = await guestContext.newPage();
    await guest.clock.install();
    await guest.goto(origin + "/#/register");
    await guest.getByLabel("Display name").fill("Dashboard access fixture");
    await guest.getByLabel("Email").fill(randomUUID() + "@example.com");
    await guest.getByLabel("Password", { exact: true }).fill(password);
    await guest.getByLabel("Confirm password").fill(password);
    await guest.getByRole("button", { name: "Create account" }).click();
    await guest.getByRole("navigation", { name: "Account navigation" }).getByRole("link", { name: "Account settings" }).click();
    const guestId = await guest.locator("dd").last().textContent();
    await page.goto(origin + "/#/app/" + workspace + "/members");
    await page.getByLabel("User ID").fill(guestId);
    await page.getByLabel("Role", { exact: true }).first().selectOption("editor");
    await page.getByRole("button", { name: "Add member" }).click();
    const row = page.locator(".member-list li").filter({ hasText: guestId });
    await row.waitFor();
    await guest.goto(dashboard);
    await guest.getByText("Synthetic verification workspace · editor", { exact: true }).waitFor();
    await row.getByLabel("Role").selectOption("viewer");
    await row.getByRole("button", { name: "Change role" }).click();
    await page.getByRole("button", { name: "Confirm", exact: true }).click();
    await page.getByRole("dialog").waitFor({ state: "hidden" });
    await guest.evaluate(() => window.dispatchEvent(new Event("focus")));
    await guest.getByText("Synthetic verification workspace · viewer", { exact: true }).waitFor();
    await row.getByRole("button", { name: "Remove member" }).click();
    await page.getByRole("button", { name: "Confirm", exact: true }).click();
    await row.waitFor({ state: "detached" });
    await guest.evaluate(() => window.dispatchEvent(new Event("focus")));
    await guest.getByRole("heading", { name: "Workspace unavailable" }).waitFor();
    assert.equal(await guest.getByRole("heading", { name: "Intelligence Overview" }).count(), 0);
    const summaryPath = (request) => new URL(request.url()).pathname.endsWith("/analysis-summary");
    async function assertPollingStopped(tab) {
      // Let focus-triggered revalidation and the dashboard subscription cleanup settle.
      await tab.waitForLoadState("networkidle");
      await tab.clock.runFor(1000);
      let requests = 0;
      const count = (request) => { if (summaryPath(request)) requests++; };
      tab.on("request", count);
      try {
        await tab.clock.runFor(62000);
        assert.equal(requests, 0);
      } finally {
        tab.off("request", count);
      }
    }
    await assertPollingStopped(guest);
    await page.goto(dashboard);
    await page.getByText("Active analyses in scope: 3", { exact: true }).waitFor();
    const cachedResponses = [];
    const pendingResponses = [];
    const oldSummary = "**/" + workspace + "/analysis-summary?*";
    await page.route(oldSummary, async (route) => {
      const response = await route.fetch();
      const release = Promise.withResolvers();
      const delivered = release.promise.then(() => route.fulfill({ response })).catch(() => undefined);
      cachedResponses.push({ release, delivered });
      pendingResponses.shift()?.();
      await delivered;
    });
    for (const option of ["7 days", "90 days"]) {
      const ready = new Promise((resolve) => pendingResponses.push(resolve));
      await page.getByRole("button", { name: option, exact: true }).click();
      await ready;
    }
    await page.getByRole("button", { name: "Sign out" }).click();
    await page.getByRole("heading", { name: "Sign in", exact: true }).waitFor();
    cachedResponses[0].release.resolve();
    await cachedResponses[0].delivered;
    assert.equal(await page.getByText("Active analyses in scope: 3", { exact: true }).count(), 0);
    await assertPollingStopped(page);
    // Stay on the same document and browser session throughout the account switch.
    await page.getByRole("link", { name: "Register", exact: true }).click();
    await page.getByLabel("Display name").fill("Second dashboard account");
    await page.getByLabel("Email").fill(randomUUID() + "@example.com");
    await page.getByLabel("Password", { exact: true }).fill(password);
    await page.getByLabel("Confirm password").fill(password);
    await page.getByRole("button", { name: "Create account" }).click();
    await page.getByRole("heading", { name: /Your workspaces|Workspace unavailable/ }).waitFor();
    cachedResponses[1].release.resolve();
    await cachedResponses[1].delivered;
    await page.unroute(oldSummary);
    assert.equal(await page.getByText("Synthetic verification workspace").count(), 0);
    await page.evaluate((hash) => { location.hash = hash; }, new URL(dashboard).hash);
    await page.getByRole("heading", { name: "Workspace unavailable" }).waitFor();
    assert.equal(await page.locator(".dashboard-footprints").count(), 0);
    await page.getByRole("link", { name: "Choose an authorized workspace" }).click();
    await page.getByLabel("Workspace name").fill("Second account workspace");
    await page.getByRole("button", { name: "Create workspace" }).click();
    await page.getByRole("link", { name: "Intelligence dashboard" }).click();
    await page.getByText("No analyses were submitted in this date range.").waitFor();
    assert.equal(await page.getByText("Active analyses in scope: 3", { exact: true }).count(), 0);
    await guestContext.close();
    console.log("Verified editor, viewer, and revocation from an open dashboard.");
  }
  console.log("Real API dashboard, recovery, persisted widget visibility, quick navigation and 14 viewport configurations passed.");
} finally {
  await browser?.close();
  server.kill();
}
