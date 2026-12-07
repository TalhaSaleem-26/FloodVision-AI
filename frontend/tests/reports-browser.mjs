import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import { existsSync, mkdirSync } from "node:fs";
import { readFile } from "node:fs/promises";
import AxeBuilder from "@axe-core/playwright";
import { chromium } from "playwright";

const origin = "http://127.0.0.1:4176";
assert.equal(new URL(process.env.FLOODVISION_LOCAL_API_PROXY).hostname, "127.0.0.1");
const server = spawn(process.execPath, ["node_modules/vite/bin/vite.js", "preview", "--host", "127.0.0.1", "--port", "4176", "--strictPort"]);
let browser;
try {
  for (let attempt = 0; !await fetch(origin + "/api/v1/info").then((response) => response.ok).catch(() => false); attempt++) {
    if (attempt >= 80 || server.exitCode !== null) throw Error("The local PDF test site did not start");
    await new Promise((resolve) => setTimeout(resolve, 250));
  }
  const executablePath = process.env.BROWSER_EXECUTABLE ?? ["C:/Program Files/Google/Chrome/Application/chrome.exe"].find(existsSync);
  browser = await chromium.launch({ executablePath });
  const context = await browser.newContext({ viewport: { width: 1440, height: 900 }, colorScheme: "dark", reducedMotion: "reduce" });
  const page = await context.newPage();
  await page.goto(origin + "/#/login");
  await page.getByLabel("Email").fill(process.env.REPORT_TEST_EMAIL);
  await page.getByLabel("Password", { exact: true }).fill(process.env.REPORT_TEST_PASSWORD);
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await page.waitForURL((url) => url.hash.startsWith("#/app"));
  await page.goto(origin + "/" + process.env.REPORT_TEST_FRESH);
  await page.getByRole("button", { name: "Generate PDF", exact: true }).click();
  await page.getByText("Report ready", { exact: true }).waitFor();
  await page.goto(origin + "/" + process.env.REPORT_TEST_ROUTE);
  await page.getByRole("heading", { name: "Scientific PDF", exact: true }).waitFor();
  await page.getByRole("button", { name: "Preview PDF", exact: true }).click();
  let preview = page.getByRole("region", { name: "Scientific PDF preview" });
  await preview.getByRole("img", { name: "Rendered PDF page 1" }).waitFor();
  await preview.getByRole("button", { name: "Next page" }).click();
  await preview.getByRole("img", { name: "Rendered PDF page 2" }).waitFor();
  await preview.getByText("Read page text", { exact: true }).click();
  await preview.getByText(/Processing and integrity/).waitFor();

  async function download(label) {
    const result = page.waitForEvent("download");
    await page.getByRole("button", { name: label, exact: true }).click();
    return readFile(await (await result).path());
  }

  assert.equal((await download("Download PDF")).subarray(0, 5).toString(), "%PDF-");
  const exported = JSON.parse((await download("Download analysis summary JSON")).toString());
  assert.equal(exported.result_summary.model.threshold, .5);
  assert.equal((await download("Download mask snapshot PNG")).subarray(1, 4).toString(), "PNG");
  const route = process.env.REPORT_TEST_ROUTE.replace(/\/reports\/[0-9a-f-]+$/, "/analytics");
  await page.goto(origin + "/" + route);
  const csv = (await download("Download analytics CSV")).toString();
  assert.match(csv, /water_coverage_pct/);
  assert.match(csv, /'\+synthetic-sar\.tif/);

  await page.goto(origin + "/" + process.env.REPORT_TEST_ROUTE);
  await page.getByRole("button", { name: "Preview PDF", exact: true }).click();
  preview = page.getByRole("region", { name: "Scientific PDF preview" });
  await preview.getByRole("img", { name: "Rendered PDF page 1" }).waitFor();
  const folder = "docs/screenshots/phase-45-6j";
  mkdirSync(folder, { recursive: true });
  for (const [width, height, layout] of [[1440, 900, "desktop"], [768, 1000, "tablet"], [390, 844, "mobile"]]) {
    await page.setViewportSize({ width, height });
    await page.getByRole("button", { name: "Close preview", exact: true }).click();
    await page.getByRole("button", { name: "Preview PDF", exact: true }).click();
    await preview.getByRole("img", { name: "Rendered PDF page 1" }).waitFor();
    await page.evaluate(() => new Promise((resolve) => requestAnimationFrame(() => requestAnimationFrame(resolve))));
    assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), "Report overflow on " + layout);
    await page.locator(".reports-page").screenshot({ path: `${folder}/reports-${layout}.png` });
  }
  const scan = await new AxeBuilder({ page }).include(".reports-page").withTags(["wcag2a", "wcag2aa", "wcag21aa"]).analyze();
  assert.deepEqual(scan.violations.map(({ id }) => id), []);
  console.log("Authenticated report generation, preview, PDF, JSON, PNG, CSV and responsive checks passed.");
} finally {
  await browser?.close();
  server.kill();
}
