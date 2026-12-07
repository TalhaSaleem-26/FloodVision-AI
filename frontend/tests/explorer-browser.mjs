import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import { existsSync, mkdirSync } from "node:fs";
import { readFile, writeFile } from "node:fs/promises";
import { chromium } from "playwright";
import AxeBuilder from "@axe-core/playwright";

const origin = "http://127.0.0.1:4176";
assert.equal(new URL(process.env.FLOODVISION_LOCAL_API_PROXY).hostname, "127.0.0.1");
const hash = process.env.RASTER_TEST_RESULT.replace("/studio/", "/explorer/");
const server = spawn(process.execPath, ["node_modules/vite/bin/vite.js", "preview", "--host", "127.0.0.1", "--port", "4176", "--strictPort"]);
let browser;
try {
  for (let i = 0; !await fetch(origin + "/api/v1/info").then((response) => response.ok).catch(() => false); i++) {
    if (i >= 80 || server.exitCode !== null) throw Error("Local API unavailable");
    await new Promise((resolve) => setTimeout(resolve, 250));
  }
  const executablePath = process.env.BROWSER_EXECUTABLE ?? ["C:/Program Files/Google/Chrome/Application/chrome.exe"].find(existsSync);
  browser = await chromium.launch({ executablePath, args: ["--use-angle=swiftshader", "--enable-unsafe-swiftshader"] });
  async function login(page, email) {
    await page.goto(origin + "/#/login");
    await page.getByLabel("Email").fill(email);
    await page.getByLabel("Password", { exact: true }).fill(process.env.RASTER_TEST_PASSWORD);
    await page.getByRole("button", { name: "Sign in", exact: true }).click();
    await page.waitForURL((url) => url.hash.startsWith("#/app"));
  }
  async function open(fallback = false) {
    const context = await browser.newContext({ viewport: { width: 1440, height: 900 }, colorScheme: "dark" });
    if (fallback) await context.addInitScript(() => {
      const getContext = HTMLCanvasElement.prototype.getContext;
      HTMLCanvasElement.prototype.getContext = function (kind, ...args) {
        return kind.startsWith("webgl") ? null : getContext.call(this, kind, ...args);
      };
    });
    const page = await context.newPage();
    await login(page, process.env.RASTER_TEST_EMAIL);
    return { context, page };
  }
  const { page, context } = await open();
  page.on("requestfailed", (request) => {
    if (request.url().includes(".geojson")) console.log("vector_transport_failure=" + request.failure()?.errorText);
  });
  page.on("response", (response) => {
    if (response.url().includes(".geojson")) console.log("vector_http_status=" + response.status());
  });
  const start = Date.now();
  const raster = page.waitForResponse((response) => response.url().includes("/vv/tiles/") && response.ok());
  await page.goto(origin + "/" + hash);
  await raster;
  console.log(`explorer_first_raster_ms=${Date.now() - start}`);
  await page.getByRole("button", { name: "Fit extent" }).click();
  await page.getByRole("checkbox", { name: "Sentinel-1 VV" }).uncheck();
  await page.getByRole("checkbox", { name: "Sentinel-1 VV" }).check();
  await page.getByRole("slider", { name: "Surface-water mask opacity" }).fill("0.4");
  await page.getByRole("button", { name: "Move Surface-water mask lower" }).click();
  await page.getByLabel("Water regions").selectOption("original");
  await page.getByRole("combobox", { name: /^Region/ }).selectOption("1", { timeout: 12000 }).catch(async (error) => {
    console.log("vector_panel=" + await page.locator(".gis-layers").innerText());
    throw error;
  });
  await page.getByText(/Region 1 · canonical area/).waitFor();
  await page.getByRole("textbox", { name: "Longitude, latitude" }).fill("0.04055, 0.04045");
  await page.getByRole("button", { name: "Sample coordinate" }).click();
  await page.getByRole("region", { name: "Numeric pixel samples" }).getByText(/Predicted surface water|Other valid pixel/).waitFor();
  await page.locator('[aria-label="Numeric pixel samples"][aria-busy="false"]').waitFor();
  await page.getByLabel("Map tool").selectOption("distance");
  for (const coord of ["0, 0", "1, 0"]) {
    await page.getByRole("textbox", { name: "Longitude, latitude" }).fill(coord);
    await page.getByRole("button", { name: "Add coordinate" }).click();
  }
  await page.getByText(/111\.319 km/).waitFor();
  await page.getByRole("button", { name: "Clear drawing" }).click();
  await page.getByLabel("Map tool").selectOption("inspect");
  await page.getByRole("textbox", { name: "Longitude, latitude" }).fill("0.04055, 0.04045");
  await page.getByRole("button", { name: "Sample coordinate" }).click();
  await page.getByRole("region", { name: "Numeric pixel samples" }).getByText(/Predicted surface water|Other valid pixel/).waitFor();
  const compared = page.waitForResponse((response) => response.url().includes("/water_probability/tiles/") && response.ok());
  await page.getByLabel("Swipe layer").selectOption("water_probability");
  await page.getByLabel("Divider").fill("45");
  await compared;
  const sizes = [320,375,390,430,640,768,1024,1280,1440,1920,2560].map((width) => [width, 900]);
  sizes.push([667,375], [844,390], [1024,600]);
  const folder = process.env.EXPLORER_SCREENSHOTS ?? "docs/screenshots/phase-45-6g/pixel-inspector";
  mkdirSync(folder, { recursive: true });
  const screenshots = { 390: "mobile", 768: "tablet", 1440: "desktop" };
  for (const [width, height] of sizes) {
    await page.setViewportSize({ width, height });
    await page.evaluate(() => new Promise((resolve) => requestAnimationFrame(() => requestAnimationFrame(resolve))));
    assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), `Overflow at ${width}`);
    if (screenshots[width]) {
      await new Promise((resolve) => setTimeout(resolve, 900));
      await page.locator(".gis").screenshot({ path: `${folder}/${screenshots[width]}.png` });
    }
  }
  const scan = await new AxeBuilder({ page }).include(".gis").withTags(["wcag2a", "wcag2aa", "wcag21aa"]).analyze();
  assert.deepEqual(scan.violations.map(({ id }) => id), []);
  const control = process.env.EXPLORER_OUTAGE_CONTROL;
  if (control) {
    async function service(command) {
      await writeFile(control, command);
      for (let attempt = 0; attempt < 100; attempt++) {
        if (await readFile(control, "utf8") === "done") return;
        await new Promise((resolve) => setTimeout(resolve, 150));
      }
      throw Error("Disposable service action did not finish: " + command);
    }
    for (const name of ["api", "renderer", "storage"]) {
      await service(name + "-down");
      try {
        await page.getByRole("textbox", { name: "Longitude, latitude" }).fill("0.037, 0.039");
        await page.getByRole("button", { name: "Sample coordinate" }).click();
        await page.getByText("Pixel sampling temporarily unavailable.", { exact: false }).waitFor({ timeout: 25000 });
      } finally {
        await service(name + "-up");
      }
      if (name === "api") {
        for (let attempt = 0; ; attempt++) {
          if (await fetch(origin + "/api/v1/info").then((response) => response.ok).catch(() => false)) break;
          if (attempt === 60) throw Error("Restarted API did not become ready");
          await new Promise((resolve) => setTimeout(resolve, 250));
        }
      }
      for (let attempt = 0; attempt < 4; attempt++) {
        await page.getByRole("button", { name: "Retry samples" }).click();
        const result = page.getByRole("region", { name: "Numeric pixel samples" });
        await result.locator("dd").first().getByText("Sampling…", { exact: true }).waitFor({ state: "hidden" });
        if (!(await page.getByRole("button", { name: "Retry samples" }).isVisible())) {
          await result.getByText(/Predicted surface water|Other valid pixel/).waitFor();
          break;
        }
        if (attempt === 3) throw Error("Sampling did not recover from " + name);
      }
      await page.getByRole("button", { name: "Fit extent" }).click();
      console.log("Actual Explorer outage and recovery passed: " + name);
      await page.getByRole("textbox", { name: "Longitude, latitude" }).fill("0.04055, 0.04045");
      await page.getByRole("button", { name: "Sample coordinate" }).click();
      await page.locator('[aria-label="Numeric pixel samples"][aria-busy="false"]').waitFor();
    }
  }
  if (process.env.EXPLORER_TEST_OWNER_AUTH) {
    const alternate = await fetch(origin + "/api/v1/workspaces", {
      method: "POST", headers: { Authorization: process.env.EXPLORER_TEST_OWNER_AUTH, "Content-Type": "application/json" },
      body: JSON.stringify({ name: "Explorer isolation fixture" }),
    });
    assert.equal(alternate.status, 201);
    const { id: workspace } = await alternate.json();
    let populated;
    const responseHeld = new Promise((resolve) => { populated = resolve; });
    let release;
    const hold = new Promise((resolve) => { release = resolve; });
    await page.route("**/raster-layers/vv/sample?*", async (route) => {
      const response = await route.fetch();
      const data = await response.json();
      populated(data);
      await hold;
      await route.fulfill({ response }).catch(() => {});
    }, { times: 1 });
    await page.getByRole("textbox", { name: "Longitude, latitude" }).fill("0.03055, 0.04045");
    await page.getByRole("button", { name: "Sample coordinate" }).click();
    const payload = await Promise.race([responseHeld, new Promise((_, reject) => setTimeout(reject, 12000, Error("Expected a populated held sample")) )]);
    assert.equal(payload.state, "valid");
    try {
      await page.evaluate((next) => { location.hash = next; }, `#/app/${workspace}/explorer`);
      await page.getByText("Select a workspace analysis to inspect", { exact: false }).waitFor();
      await page.locator(".gis-map canvas").waitFor({ state: "detached" });
    } finally { release(); }
    assert.equal(await page.getByRole("region", { name: "Numeric pixel samples" }).count(), 0);
    console.log("Populated sample discarded after switching to another authorized workspace.");
    async function verifyDelayed(pattern, trigger, populated) {
      await page.goto(origin + "/" + hash);
      await page.getByRole("button", { name: "Fit extent" }).waitFor();
      let resolveBody;
      let rejectBody;
      let releaseBody;
      const received = new Promise((resolve, reject) => { resolveBody = resolve; rejectBody = reject; });
      const holdBody = new Promise((resolve) => { releaseBody = resolve; });
      await page.route(pattern, async (route) => {
        try {
          const response = await route.fetch();
          assert(response.ok());
          await populated(response);
          resolveBody();
          await holdBody;
          await route.fulfill({ response }).catch(() => {});
        } catch (error) { rejectBody(error); }
      }, { times: 1 });
      let timer;
      try {
        await trigger();
        await Promise.race([received, new Promise((_, reject) => {
          timer = setTimeout(() => reject(Error("Populated delayed resource did not arrive")), 25000);
        })]);
        await page.evaluate((next) => { location.hash = next; }, `#/app/${workspace}/explorer`);
        await page.getByText("Select a workspace analysis to inspect", { exact: false }).waitFor();
      } finally {
        clearTimeout(timer);
        releaseBody();
      }
      assert.equal(await page.locator(".gis-map canvas").count(), 0);
      assert.equal(await page.getByRole("combobox", { name: /^Region/ }).count(), 0);
    }
    await verifyDelayed(/\/raster-layers$/, async () => {}, async (response) => {
      assert((await response.json()).some((layer) => layer.state === "ready"));
    });
    await verifyDelayed(/\/vv\/tiles\/.*\.png$/, async () => {
      await page.getByRole("button", { name: "Zoom in" }).click();
    }, async (response) => {
      const bytes = await response.body();
      assert.equal(bytes.subarray(1, 4).toString(), "PNG");
    });
    await verifyDelayed(/\.geojson\?/, async () => {
      await page.getByLabel("Water regions").selectOption("original");
    }, async (response) => {
      assert((await response.json()).features.length > 0);
    });
    console.log("Populated manifest, tile and vector responses discarded after workspace switching.");
  }
  await page.getByRole("button", { name: "Sign out", exact: true }).click();
  await page.locator(".gis-map canvas").waitFor({ state: "detached" });
  if (process.env.EXPLORER_TEST_VIEWER_EMAIL) {
    await login(page, process.env.EXPLORER_TEST_VIEWER_EMAIL);
    const viewerTile = page.waitForResponse((response) => response.url().includes("/vv/tiles/") && response.ok());
    await page.goto(origin + "/" + hash);
    await viewerTile;
    assert.equal(await page.getByRole("button", { name: "Prepare layer" }).count(), 0);
    const workspace = hash.split("/")[2];
    const revoke = await fetch(`${origin}/api/v1/workspaces/${workspace}/members/${process.env.EXPLORER_TEST_VIEWER_ID}`, {
      method: "DELETE", headers: { Authorization: process.env.EXPLORER_TEST_OWNER_AUTH },
    });
    assert.equal(revoke.status, 204);
    await page.locator(".gis-map canvas").waitFor({ state: "detached", timeout: 16000 });
    console.log("Same-browser account switching and populated viewer revocation passed.");
  }
  await context.close();
  const fallback = await open(true);
  await fallback.page.goto(origin + "/" + hash);
  await fallback.page.getByRole("img", { name: "Authorized raster tile from the selected analysis" }).waitFor();
  await fallback.context.close();
  console.log("Explorer verified in 14 viewport configurations with actual tiles, private vectors, measurement and WebGL fallback.");
} finally {
  await browser?.close();
  server.kill();
}
