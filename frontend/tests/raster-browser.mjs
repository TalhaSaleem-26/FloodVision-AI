import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import { existsSync, mkdirSync } from "node:fs";
import { chromium } from "playwright";
import AxeBuilder from "@axe-core/playwright";

const origin = "http://127.0.0.1:4176";
const api = new URL(process.env.FLOODVISION_LOCAL_API_PROXY);
const result = process.env.RASTER_TEST_RESULT;
assert.equal(api.hostname, "127.0.0.1");
assert.match(result, /^#\/app\/[a-f0-9-]{36}\/studio\/[a-f0-9-]{36}$/);
const server = spawn(process.execPath, ["node_modules/vite/bin/vite.js", "preview", "--host", "127.0.0.1", "--port", "4176", "--strictPort"]);
let browser;
try {
  for (let retry = 0; !await fetch(origin + "/api/v1/info").then((response) => response.ok).catch(() => false); retry++) {
    if (retry >= 80 || server.exitCode !== null) throw Error("Local API proxy unavailable");
    await new Promise((resolve) => setTimeout(resolve, 250));
  }
  const executablePath = process.env.BROWSER_EXECUTABLE ?? ["C:/Program Files/Google/Chrome/Application/chrome.exe"].find(existsSync);
  browser = await chromium.launch({ executablePath });
  const context = await browser.newContext({ viewport: { width: 1440, height: 900 }, colorScheme: "dark" });
  const page = await context.newPage();
  await page.goto(origin + "/#/login");
  await page.getByLabel("Email").fill(process.env.RASTER_TEST_EMAIL);
  await page.getByLabel("Password", { exact: true }).fill(process.env.RASTER_TEST_PASSWORD);
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await page.waitForURL((url) => url.hash.startsWith("#/app"));
  await page.goto(origin + "/" + result);
  const preview = page.locator(".raster-preview");
  async function showLayer(name) {
    await preview.getByRole("button", { name, exact: true }).click();
    await preview.getByRole("img", { name: name + " georeferenced preview" }).waitFor();
    await page.waitForFunction(() => {
      const images = [...document.querySelectorAll(".raster-tiles img")];
      return images.length > 0 && images.every((image) => image.complete && image.naturalWidth === 256);
    });
  }
  const directory = "docs/screenshots/phase-45-6f";
  mkdirSync(directory, { recursive: true });
  for (const [name, width, height, colorScheme] of [["desktop", 1440, 900, "dark"], ["mobile", 390, 844, "light"]]) {
    await page.emulateMedia({ colorScheme });
    await page.setViewportSize({ width, height });
    await showLayer(name === "desktop" ? "SAR VV" : "Surface-water mask");
    assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
    const accessibility = await new AxeBuilder({ page }).include(".raster-preview").withTags(["wcag2a", "wcag2aa", "wcag21aa"]).analyze();
    assert.deepEqual(accessibility.violations.map(({ id }) => id), []);
    await preview.screenshot({ path: `${directory}/${name}.png` });
  }
  console.log("Authenticated Studio rendered actual COG tiles on desktop and mobile, with two scoped axe scans.");
} finally {
  await browser?.close();
  server.kill();
}
