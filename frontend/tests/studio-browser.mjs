import assert from "node:assert/strict";
import { spawn, execFileSync } from "node:child_process";
import { createHash, randomUUID } from "node:crypto";
import { existsSync, mkdirSync, readFileSync } from "node:fs";
import { chromium } from "playwright";
import AxeBuilder from "@axe-core/playwright";

const live = process.env.FLOODVISION_STUDIO_ORIGIN;
const origin = live ?? "http://127.0.0.1:4176";
const fixture = process.env.FLOODVISION_STUDIO_FIXTURE;
const catalogMode = process.env.FLOODVISION_STUDIO_SAMPLES === "1";
const sourceName = catalogMode ? "synthetic-channel-before-v1.tif" : "synthetic-sar.tif";
if (!fixture || new URL(live ?? process.env.FLOODVISION_LOCAL_API_PROXY).hostname !== "127.0.0.1") throw Error("Use a loopback API and synthetic input");
if (live && Object.keys(process.env).some((key) => key.startsWith("FLOODVISION_STUDIO_") &&
    !["FLOODVISION_STUDIO_ORIGIN", "FLOODVISION_STUDIO_FIXTURE", "FLOODVISION_STUDIO_SCREENSHOTS",
      "FLOODVISION_STUDIO_CRS_CASE", "FLOODVISION_STUDIO_GIS", "FLOODVISION_STUDIO_EXPORTS",
      "FLOODVISION_STUDIO_MIXED_BATCH", "FLOODVISION_STUDIO_TEMPORAL",
      "FLOODVISION_STUDIO_TEMPORAL_AFTER", "FLOODVISION_STUDIO_SAMPLES"].includes(key))) {
  throw Error("Use the isolated API for optional Studio fault scenarios");
}
const folder = process.env.FLOODVISION_STUDIO_SCREENSHOTS ?? "docs/screenshots/phase-45-6e";
mkdirSync(folder, { recursive: true });
const server = live ? undefined : spawn(process.execPath, ["node_modules/vite/bin/vite.js", "preview", "--host", "127.0.0.1", "--port", "4176", "--strictPort"], { stdio: "ignore" });
let browser;
let pausedWorker;
try {
  for (let attempt = 0; !(await fetch(live ? origin : origin + "/api/v1/info").then((r) => r.ok).catch(() => false)); attempt++) {
    if (attempt === 100 || (server && server.exitCode !== null)) throw Error("Loopback preview unavailable");
    await new Promise((resolve) => setTimeout(resolve, 100));
  }
  const executablePath = process.env.BROWSER_EXECUTABLE ?? ["C:/Program Files/Google/Chrome/Application/chrome.exe"].find(existsSync);
  browser = await chromium.launch({ executablePath });
  const context = await browser.newContext({ viewport: { width: 1440, height: 900 }, colorScheme: "light", acceptDownloads: true });
  const page = await context.newPage();
  const screenshot = (name) => page.screenshot({ path: folder + "/" + name + ".png", fullPage: true });
  async function scan() {
    const result = await new AxeBuilder({ page }).withTags(["wcag2a","wcag2aa","wcag21aa"]).analyze();
    assert.deepEqual(result.violations.map(({id}) => id), []);
  }
  await page.goto(origin + "/#/register");
  await page.getByLabel("Display name").fill("Studio verification");
  await page.getByLabel("Email").fill(randomUUID() + "@example.com");
  const password = randomUUID();
  await page.getByLabel("Password", { exact: true }).fill(password);
  await page.getByLabel("Confirm password").fill(password);
  await page.getByRole("button", { name: "Create account" }).click();
  await page.getByLabel("Workspace name").fill("Synthetic SAR verification");
  await page.getByRole("button", { name: "Create workspace" }).click();
  await page.locator("main").getByRole("link", { name: "Analysis Studio" }).click();
  await page.getByRole("heading", { name: "Analysis Studio", exact: true }).waitFor();
  if (process.env.FLOODVISION_STUDIO_PROJECTED === "1") {
    await page.route("**/api/v1/analyses?*", (route) => route.abort(), { times: 1 });
    await page.getByRole("button", { name: "Refresh history" }).click();
    await page.getByRole("alert").filter({ hasText: "temporarily unavailable" }).waitFor();
    await page.getByRole("button", { name: "Refresh history" }).click();
    await page.getByText("No analyses match this workspace and filter.").waitFor();
  }
  await scan();
  await screenshot("studio");
  await page.locator('input[type="file"]').setInputFiles({ name:"invalid.png", mimeType:"image/png", buffer:Buffer.from("fixture") });
  await page.getByRole("alert").waitFor();
  await screenshot("invalid-file");
  const size = [320,375,390,430,640,768,1024,1280,1440,1920,2560].map((w) => [w,900]);
  size.push([667,375],[844,390],[1024,600]);
  const responsive = async (prefix) => {
    for (const [width,height] of size) {
      await page.setViewportSize({ width,height });
      assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), "Overflow at " + width);
      if ([390,768,1440,2560].includes(width)) await screenshot(prefix + "-" + width);
    }
    await page.setViewportSize({ width:1440,height:900 });
  };
  if (catalogMode) {
    const picker = page.getByLabel("Sample scene");
    await picker.selectOption("channel-before");
    const prepare = () => page.waitForResponse(r => r.request().method() === "POST" && r.url().endsWith("/channel-before/prepare"));
    async function useSample() {
      const pending = prepare();
      await page.getByRole("button", {name:"Use sample", exact:true}).click();
      const res = await pending;
      assert.equal(res.status(), 202);
      return (await res.json()).id;
    }
    const first = await useSample();
    await page.getByText("Verified immutable input", {exact:true}).waitFor({timeout:45000});
    assert.equal(await useSample(), first, "Replay must reuse the same upload");
    await screenshot("sample-library");
  } else await page.locator('input[type="file"]').setInputFiles({ name:sourceName, mimeType:"image/tiff", buffer:readFileSync(fixture) });
  await responsive("selection");
  if (process.env.FLOODVISION_STUDIO_VERIFY_EXPIRY === "1") {
    await page.route("**/workspaces/*/uploads", async (route) => {
      const response = await route.fetch();
      assert.equal(response.status(), 201);
      await new Promise((resolve) => setTimeout(resolve, 12000));
      await route.fulfill({response});
    }, {times:1});
    const expiredPut = page.waitForResponse((response) => response.request().method() === "PUT"
      && new URL(response.url()).pathname.startsWith("/floodvision-studio-test/"));
    await page.getByRole("button", { name:"Verify and upload" }).click();
    assert.equal((await expiredPut).status(), 403);
    await page.getByRole("alert").filter({hasText:"Storage transfer did not complete"}).waitFor();
    await page.locator('input[type="file"]').setInputFiles({name:"synthetic-sar.tif", mimeType:"image/tiff", buffer:readFileSync(fixture)});
  }
  if (process.env.FLOODVISION_STUDIO_PROJECTED === "1") {
    await page.route("**/hash.worker-*.js", async (route) => {
      await page.getByRole("status").filter({ hasText: "Calculating SHA-256" }).waitFor();
      await screenshot("checksum");
      await route.continue();
    });
    let interrupt = true;
    await page.route("**/floodvision-studio-test/**", async (route) => {
      if (route.request().method() === "PUT" && interrupt) {
        interrupt = false;
        await page.getByRole("progressbar", {name:"File upload progress"}).waitFor();
        await screenshot("upload-transfer");
        await route.abort();
      } else await route.continue();
    });
    await page.getByRole("button", { name:"Verify and upload" }).click();
    await page.getByRole("alert").filter({hasText:"Storage transfer did not complete"}).waitFor();
    await screenshot("transfer-recovery");
  }
  const start = Date.now();
  const stateCaptures = new Set();
  if (process.env.FLOODVISION_STUDIO_PROJECTED === "1") {
    await page.route(/\/api\/v1\/uploads\/[0-9a-f-]+$/, async (route) => {
      await page.getByText("Checking server verification", { exact:true }).waitFor({timeout:3000}).then(
        () => screenshot("verification-check"), () => undefined,
      );
      await route.continue();
    }, {times:1});
  }
  if (!catalogMode) await page.getByRole("button", { name:/Verify and upload|Retry same upload/ }).click();
  await page.getByText("Verified immutable input", { exact:true }).waitFor({timeout:45000});
  await screenshot("verified");
  if (process.env.FLOODVISION_STUDIO_PROJECTED === "1") {
    await page.getByLabel("Estimated mapped water area").uncheck();
  } else {
    await page.getByLabel("Water regions as GeoJSON").check();
  }
  const crsCase = process.env.FLOODVISION_STUDIO_CRS_CASE;
  if (crsCase === "raster-only") {
    await page.getByLabel("Estimated mapped water area").uncheck();
    await page.getByLabel("Water regions as GeoJSON").uncheck();
  }
  if (process.env.FLOODVISION_STUDIO_PROJECTED === "1") {
    await page.route(/\/api\/v1\/analyses\/[0-9a-f-]+$/, async (route) => {
      const response = await route.fetch();
      const result = response.ok() ? await response.json() : null;
      await route.fulfill({response});
      if (["queued", "running"].includes(result?.status) && !stateCaptures.has(result.status)) {
        stateCaptures.add(result.status);
        await page.locator(".studio-status").filter({ hasText: new RegExp("^" + result.status) }).waitFor({timeout:2000});
        await screenshot(result.status);
      }
    });
    const worker = process.env.FLOODVISION_STUDIO_QUEUE_CAPTURE;
    if (worker) {
      assert.equal(worker, "studio-e-f0fd616a-inference");
      execFileSync("docker", ["pause", worker], { stdio: "ignore" });
      pausedWorker = worker;
    }
    const submissions = [];
    await page.route("**/api/v1/analyses", async (route) => {
      if (route.request().method() !== "POST") return route.continue();
      const response = await route.fetch();
      assert.equal(response.status(), 202);
      submissions.push({ key: route.request().headers()["idempotency-key"], id: (await response.json()).id });
      if (submissions.length === 1) await route.abort();
      else await route.fulfill({ response });
    });
    await page.getByRole("button", { name:"Submit analysis" }).click();
    await page.getByRole("button", { name:"Retry same submission" }).click();
    await page.getByRole("heading", { name:"Analysis record" }).waitFor();
    assert.equal(submissions.length, 2);
    assert.ok(submissions[0].key);
    assert.deepEqual(submissions[0], submissions[1]);
    if (pausedWorker) {
      await page.locator(".studio-status").filter({ hasText: /^queued(?:\s|$)/ }).waitFor({timeout:25000});
      await screenshot("queued");
      execFileSync("docker", ["unpause", pausedWorker], { stdio: "ignore" });
      pausedWorker = undefined;
    }
  } else await page.getByRole("button", { name:"Submit analysis" }).click();
  await page.getByRole("heading", { name:"Analysis record" }).waitFor();
  const analysisUrl = page.url();
  await screenshot("processing");
  try {
    const results = page.getByRole("heading", { name:"Surface-water results" });
    const failed = page.locator(".studio-status").filter({ hasText: /^failed\b/i });
    await results.or(failed).waitFor({timeout:120000});
    if (crsCase === "reject-area") {
      assert(await failed.isVisible(), "Expected projected area request to fail");
      await page.getByRole("alert").filter({ hasText: /Mapped area requires.*EPSG:4326/ }).waitFor({ timeout: 5000 });
      await screenshot("area-incompatible");
      console.log("Live worker rejected the projected mapped-area request");
      process.exitCode = 0;
    } else {
    assert(await results.isVisible(), "Analysis reached terminal failure");
    }
  } catch (error) {
    console.error("Last processing status:", await page.locator(".studio-status").first().textContent({ timeout: 2000 }).catch(() => "unavailable"));
    await screenshot("processing-timeout");
    throw error;
  }
  if (crsCase !== "reject-area") {
  await page.getByRole("img", { name: /Selected analysis extent/ }).waitFor();
  if (process.env.FLOODVISION_STUDIO_PROJECTED === "1") {
    const extent = page.locator(".studio-extent");
    await extent.getByText("Display CRS EPSG:4326 · Source CRS EPSG:3857").waitFor();
    assert.equal(await extent.locator("dd").allTextContents().then((values) => values.join(",")), "0,0,0.048868,0.048868");
  }
  await screenshot("geographic-preview");
  await page.getByRole("button", { name:"Download", exact:true }).first().waitFor();
  await scan();
  await responsive("results");
  const rows = page.locator(".studio-artifacts li");
  const artifactCount = await rows.count();
  const canonical = new Map();
  let artifactPath;
  let expiryGrant;
  for (const row of await rows.all()) {
    const digest = await row.locator("code").textContent();
    const grant = page.waitForResponse((response) => /\/artifacts\/[^/]+\/download$/.test(new URL(response.url()).pathname));
    await row.getByRole("button", {name:"Download"}).click();
    const issued = await grant;
    artifactPath = new URL(issued.url()).pathname;
    const metadata = await issued.json();
    expiryGrant = metadata;
    const response = await context.request.get(metadata.url, { failOnStatusCode:false }).catch(() => undefined);
    assert(response?.ok(), "Private artifact request failed");
    const bytes = await response.body();
    assert.equal(createHash("sha256").update(bytes).digest("hex"), digest);
    const filename = await row.locator("strong").innerText();
    if (/\.tiff?$/i.test(filename)) canonical.set(filename, bytes.toString("base64"));
  }
  const results = await page.locator(".studio-results").innerText();
  if (process.env.FLOODVISION_STUDIO_VERIFY_EXPIRY === "1") {
    assert(expiryGrant && expiryGrant.expires_in <= 15);
    await new Promise((resolve) => setTimeout(resolve, (expiryGrant.expires_in + 2) * 1000));
    const expired = await context.request.get(expiryGrant.url, { failOnStatusCode: false }).catch(() => undefined);
    assert.equal(expired?.status(), 403, "The provider should reject the expired download");
    const fresh = page.waitForResponse((response) => new URL(response.url()).pathname === artifactPath);
    await rows.last().getByRole("button", { name: "Download" }).click();
    const renewal = await (await fresh).json();
    const downloaded = await context.request.get(renewal.url, { failOnStatusCode: false }).catch(() => undefined);
    assert(downloaded?.ok(), "A newly authorized download should succeed");
    console.log("Provider expiry and fresh download grant passed.");
  }
  if (process.env.FLOODVISION_STUDIO_PROJECTED === "1") {
    const detail = new URL(page.url()).hash;
    const analysis = detail.split("/").at(-1);
    const workspace = detail.split("/")[2];
    const held = Promise.withResolvers();
    const release = Promise.withResolvers();
    const delivered = Promise.withResolvers();
    await page.route("**/api/v1/analyses/" + analysis, async (route) => {
      try {
        const response = await route.fetch();
        assert.equal(response.status(), 200);
        held.resolve();
        await release.promise;
        await route.fulfill({response}).catch(() => undefined);
      } finally { delivered.resolve(); }
    }, {times:1});
    await page.getByRole("link", { name:"Return to analysis history" }).click();
    await page.getByRole("link", { name:"Open analysis", exact:true }).click();
    await held.promise;
    const oldAccountRequest = page.waitForResponse((response) => response.url().endsWith("/auth/logout"));
    await page.getByRole("button", {name:"Sign out"}).click();
    assert.equal((await oldAccountRequest).status(), 204);
    await page.getByRole("link", {name:"Register",exact:true}).click();
    const email = randomUUID() + "@example.com";
    await page.getByLabel("Display name").fill("Studio isolation test");
    await page.getByLabel("Email").fill(email);
    await page.getByLabel("Password", {exact:true}).fill(password);
    await page.getByLabel("Confirm password").fill(password);
    const tokenResponse = page.waitForResponse((response) => response.url().endsWith("/auth/token"));
    await page.getByRole("button", {name:"Create account"}).click();
    const {access_token} = await (await tokenResponse).json();
    release.resolve();
    await delivered.promise;
    const auth = {headers:{Authorization:"Bearer " + access_token}};
    assert.equal((await page.request.get(origin + "/api/v1/analyses/" + analysis + "/artifacts", auth)).status(), 404);
    assert.equal((await page.request.get(origin + artifactPath, auth)).status(), 404);
    assert.equal((await page.request.get(origin + "/api/v1/workspaces/" + workspace, auth)).status(), 404);
    await page.evaluate((hash) => { location.hash = hash; }, detail);
    await page.getByRole("heading", {name:"Workspace unavailable"}).waitFor();
    assert.equal(await page.locator(".studio-results, .studio-artifacts").count(), 0);
    console.log("Same-browser account isolation and cross-workspace artifact listing denial passed.");
  } else {
  await page.getByRole("link", { name:"Return to analysis history" }).click();
  await page.getByRole("link", { name:"Open analysis", exact:true }).waitFor();
  await page.getByText(sourceName, { exact:true }).waitFor();
  await screenshot("history");
  await page.locator("main").getByRole("link", { name:"Intelligence overview" }).click();
  await page.getByRole("heading", { name:"Intelligence Overview" }).waitFor();
  await page.getByRole("heading", { name:"Succeeded", exact:true }).waitFor();
  }
  console.log(JSON.stringify({ elapsed_ms:Date.now()-start, artifactCount, results, viewportConfigurations:size.length, axeScans:2 }));
  if (process.env.FLOODVISION_STUDIO_GIS === "1") {
    const deliveredTiles = new Map();
    const samples = new Map();
    page.on("response", (response) => {
      const layer = response.url().match(/\/(vv|vh|water_mask|water_probability)\/tiles\//)?.[1];
      if (layer && response.ok()) deliveredTiles.set(layer, response);
      if (layer && !response.ok()) {
        const tile = new URL(response.url()).pathname.split("/tiles/").at(-1);
        void response.headerValue("x-request-id").then((id) => console.log("GIS tile", layer, tile, response.status(), id));
      }
      if (response.url().includes("/sample?")) {
        const key = response.url().match(/raster-layers\/([^/]+)\/sample/)?.[1];
        if (key && response.ok()) samples.set(key, response);
      }
    });
    await page.goto(analysisUrl);
    await page.getByRole("link", { name: "Open in GIS Explorer" }).click();
    await page.getByRole("heading", { name: "GIS Explorer" }).waitFor();
    await page.getByRole("button", { name: "Fit extent" }).click();
    for (const [name, key] of [["Sentinel-1 VV", "vv"], ["Sentinel-1 VH", "vh"],
      ["Surface-water mask", "water_mask"], ["Water probability", "water_probability"]]) {
      const layer = page.locator(".gis-layer").filter({ has: page.getByRole("checkbox", { name, exact: true }) });
      const prepare = layer.getByRole("button", { name: /Prepare layer|Retry layer/ });
      const slider = layer.getByRole("slider");
      await prepare.or(slider).first().waitFor({ timeout: 60000 });
      if (await prepare.isVisible()) await prepare.click();
      await slider.waitFor({ timeout: 60000 });
      await layer.getByRole("checkbox", { name, exact: true }).check();
      await page.getByLabel("Swipe layer").selectOption(key);
      const response = deliveredTiles.get(key) ?? await page.waitForResponse(
        (candidate) => candidate.ok() && candidate.url().includes(`/${key}/tiles/`),
        { timeout: 20000 },
      ).catch((error) => { throw new Error("No successful tile response for " + key, { cause: error }); });
      assert.match(response.headers()["content-type"] ?? "", /^image\//);
      assert((await response.body()).length > 0, "Empty tile for " + key);
      const warm = await context.request.get(response.url(), { headers: { Authorization: await response.request().headerValue("authorization") } });
      assert.equal(warm.status(), 200, "Repeated authorized tile " + key);
      assert((await warm.body()).equals(await response.body()), "Repeated tile bytes " + key);
    }
    await page.getByRole("button", { name: "Fit extent" }).click();
    await page.getByLabel("Water regions").selectOption("original");
    const region = page.getByRole("combobox", { name: /^Region/ });
    try {
      await region.selectOption({ index: 1 }, { timeout: 15000 });
    } catch (error) {
      console.error("GIS layer panel:", await page.locator(".gis-layers").innerText());
      await screenshot("gis-vector-failure");
      throw error;
    }
    const coordinate = catalogMode ? [0.015, 0.017] : [67.025, 24.975];
    await page.getByLabel("Longitude, latitude").fill(coordinate.join(", "));
    await page.getByRole("button", { name: "Sample coordinate" }).click();
    await page.getByRole("region", { name: "Numeric pixel samples" }).getByText(/Predicted surface water|Other valid pixel/).waitFor();
    await page.locator('[aria-label="Numeric pixel samples"][aria-busy="false"]').waitFor();
    const observed = Object.fromEntries(await Promise.all([...samples].map(async ([key, response]) => [key, await response.json()])));
    const python = "../ml/.venv/Scripts/python.exe";
    const comparison = execFileSync(python, ["tests/compare-canonical-pixels.py", fixture], {
      input: JSON.stringify({ canonical: Object.fromEntries(canonical), observed, coordinate }),
      encoding: "utf8",
    });
    console.log(comparison.trim());
    await screenshot("gis-populated");
    await page.getByLabel("Map tool").selectOption("distance");
    for (const coordinate of ["0, 0", "1, 0"]) {
      await page.getByLabel("Longitude, latitude").fill(coordinate);
      await page.getByRole("button", { name: "Add coordinate" }).click();
    }
    await page.getByText(/111\.319 km/).waitFor();
    await screenshot("gis-distance");
    console.log("Verified four image tile responses, vector selection, pixel inspection and distance measurement");
  }
  if (process.env.FLOODVISION_STUDIO_EXPORTS === "1") {
    const batchUrl = analysisUrl.replace(/\/studio\/[^/]+$/, "/batches");
    await page.goto(batchUrl);
    const raster = readFileSync(fixture);
    const mixed = process.env.FLOODVISION_STUDIO_MIXED_BATCH === "1";
    if (catalogMode) {
      for (const sample of ["channel-before", "floodplain-after"]) {
        await page.getByLabel("Sample scene").selectOption(sample);
        await page.getByRole("button", {name:"Use sample", exact:true}).click();
        await page.getByRole("list", {name:"Selected files"}).getByText("synthetic-" + sample + "-v1.tif").waitFor();
      }
    } else await page.locator('input[type="file"]').setInputFiles(["a", "b"].map((suffix) => ({
      name: `synthetic-batch-${suffix}.tif`, mimeType: "image/tiff",
      buffer: suffix !== "b" ? raster : mixed ? readFileSync("node_modules/.studio-3857.tif")
        : process.env.FLOODVISION_STUDIO_TEMPORAL_AFTER ? readFileSync(process.env.FLOODVISION_STUDIO_TEMPORAL_AFTER) : raster,
    })));
    const verifyBatch = page.getByRole("button", { name: "Upload and verify" });
    if (!catalogMode || await verifyBatch.isVisible()) await verifyBatch.click();
    await page.getByRole("button", { name: "Submit 2 verified files" }).click({ timeout: 90000 });
    await page.getByText(new RegExp(`2 of 2 analyses finished.*${mixed ? 1 : 0} failed`)).waitFor({ timeout: 120000 });
    if (mixed) {
      const failedChild = page.getByRole("listitem").filter({ hasText: "synthetic-batch-b.tif" });
      assert.match(await failedChild.innerText(), /area incompatible/i);
      const successfulChild = page.getByRole("listitem").filter({ hasText: "synthetic-batch-a.tif" });
      assert.match(await successfulChild.innerText(), /succeeded/i);
      const mixedBatchUrl = page.url();
      const originalLinks = await page.locator(".batch-records a").evaluateAll((links) => links.map((link) => link.getAttribute("href")));
      await page.goto(batchUrl);
      await page.locator('input[type="file"]').setInputFiles({
        name: "synthetic-batch-b-corrected.tif", mimeType: "image/tiff", buffer: raster,
      });
      await page.getByRole("button", { name: "Upload and verify" }).click();
      await page.getByRole("button", { name: "Submit 1 verified files" }).click({ timeout: 90000 });
      await page.getByText(/1 of 1 analyses finished.*0 failed/).waitFor({ timeout: 120000 });
      await screenshot("batch-corrected-input");
      await page.goto(mixedBatchUrl);
      await page.getByText(/2 of 2 analyses finished.*1 failed/).waitFor();
      assert.deepEqual(await page.locator(".batch-records a").evaluateAll((links) => links.map((link) => link.getAttribute("href"))), originalLinks);
      console.log("Verified corrected input completed in a separate one-file batch and original child links were preserved");
    }
    await screenshot(mixed ? "batch-mixed-outcome" : "batch-completed");
    console.log(mixed ? "Verified mixed batch terminal statuses and per-file error" : "Verified two-file batch completion");
    const completedBatchUrl = page.url();
    const workspaceUrl = analysisUrl.replace(/\/studio\/[^/]+$/, "");
    await page.goto(workspaceUrl + "/copilot");
    await page.getByText("Select a record", { exact: true }).click();
    await page.getByLabel("Search loaded records").fill(sourceName);
    await page.getByRole("button").filter({hasText:sourceName}).first().click();
    await page.getByLabel("Record type").selectOption("batch_id");
    await page.getByLabel("Search loaded records").fill("2 files");
    await page.getByRole("button", { name: /Batch.*2 files/ }).first().click();
    await page.getByLabel("Conversation title").fill("Phase 46 analysis and batch evidence");
    await page.getByRole("button", { name: "Create conversation" }).click();
    await page.getByLabel("Scientific question").fill("Summarize the selected analysis and batch.");
    await page.getByRole("button", { name: "Ask Copilot" }).click();
    await page.locator(".copilot-evidence article").first().waitFor();
    await screenshot("copilot-analysis-batch");
    await page.goto(completedBatchUrl);
    await page.getByText(/2 of 2 analyses finished/).waitFor();
    if (process.env.FLOODVISION_STUDIO_TEMPORAL === "1") {
      const pair = await page.locator(".batch-records a[href*='/studio/']").evaluateAll(
        (links) => links.map((link) => link.getAttribute("href").split("/").at(-1)),
      );
      assert.equal(pair.length, 2);
      await page.goto(analysisUrl.replace(/\/studio\/[^/]+$/, "/temporal"));
      for (const [index, name] of ["before", "after"].entries()) {
        const panel = page.locator(`[data-acquisition="${name}"]`);
        await panel.getByRole("combobox").selectOption(pair[index]);
        await panel.getByLabel("Acquisition date and time (UTC)").fill(`2025-01-0${index + 1}T12:00`);
        await panel.getByLabel("Acquisition reference").fill(`Synthetic aligned fixture ${name}`);
      }
      await page.getByLabel(/I verified matching VV\/VH/).check();
      await page.getByLabel("Include explicitly synthetic exposure references").check();
      await page.getByRole("button", { name: "Compare acquisitions" }).click();
      await page.getByRole("heading", { name: "Synthetic exposure estimates" }).waitFor();
      const summary = page.waitForEvent("download");
      await page.getByRole("button", { name: "Export summary JSON" }).click();
      const data = JSON.parse(readFileSync(await (await summary).path(), "utf8"));
      assert(data.counts && data.exposure);
      if (process.env.FLOODVISION_STUDIO_TEMPORAL_AFTER) {
        for (const key of ["newly_predicted_water", "receding_predicted_water",
          "persistent_predicted_water", "persistent_non_water"]) assert(data.counts[key] > 0, key);
        console.log("Distinct aligned change counts", JSON.stringify(data.counts));
      }
      await screenshot("temporal-exposure");
      console.log("Verified aligned temporal comparison, synthetic exposure and JSON export");
    }
    await page.goto(analysisUrl.replace("/studio/", "/reports/"));
    await page.getByRole("button", { name: "Generate PDF" }).click();
    const pdf = page.waitForEvent("download", { timeout: 90000 });
    await page.getByRole("button", { name: "Download PDF" }).click({ timeout: 90000 });
    const download = await pdf;
    assert.equal(readFileSync(await download.path()).subarray(0, 5).toString(), "%PDF-");
    await download.saveAs(folder + "/synthetic-analysis-report.pdf");
    await screenshot("report-completed");
    console.log("Verified generated PDF download signature");
    if (catalogMode) {
      await page.getByRole("button", {name:"Preview PDF"}).click();
      await page.getByRole("img", {name:"Rendered PDF page 1"}).waitFor();
      await screenshot("report-preview");
      for (const theme of ["light", "dark"]) {
        await page.emulateMedia({colorScheme:theme});
        for (const module of ["dashboard", "analytics"]) {
          await page.goto(workspaceUrl + "/" + module);
          await page.getByRole("link", {name:sourceName, exact:true}).first().waitFor();
          for (const width of [320,390,768,1024,1440,1920,2560]) {
            await page.setViewportSize({width,height:900});
            const overflow = await page.evaluate(() => document.documentElement.scrollWidth > innerWidth ? {
              width: document.documentElement.scrollWidth,
              sections: [...document.querySelectorAll("main section")].filter(item => item.getBoundingClientRect().right > innerWidth)
                .map(item => item.querySelector("h1,h2")?.textContent),
            } : null);
            assert.equal(overflow, null, module + " overflow at " + width + " " + JSON.stringify(overflow));
            if (width === 1440 || width === 390 || width === 320) await screenshot(module + "-" + theme + "-" + width);
          }
        }
      }
      console.log("Populated dashboard and analytics passed seven widths in both system color schemes");
    }
  }
  }
} finally {
  if (pausedWorker) execFileSync("docker", ["unpause", pausedWorker], { stdio: "ignore" });
  await browser?.close();
  server?.kill();
}
