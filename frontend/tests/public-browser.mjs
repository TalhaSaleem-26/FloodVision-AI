import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import { existsSync, mkdirSync } from "node:fs";
import { chromium, firefox, webkit } from "playwright";
import AxeBuilder from "@axe-core/playwright";

const dev = process.argv.includes("--dev");
const port = dev ? "4175" : "4174";
const origin = "http://127.0.0.1:" + port;
const server = spawn(process.execPath, ["node_modules/vite/bin/vite.js", ...(dev ? [] : ["preview"]),
  "--host", "127.0.0.1", "--port", port, "--strictPort"], { stdio: "inherit", windowsHide: true });
const folder = process.env.FLOODVISION_PUBLIC_SCREENSHOTS ?? "docs/screenshots/phase-45-6b";
const sizes = [320, 375, 390, 430, 640, 768, 1024, 1280, 1440, 1920, 2560].map(
  (width) => [width, width <= 430 ? 844 : width <= 768 ? 1024 : 900]);
sizes.push([667, 375], [844, 390], [1024, 600]);
const routes = { "/": /Geospatial intelligence/, "/research": "Research benchmarks",
  "/methodology": "Methodology and architecture", "/about": "About FloodVision-AI" };
const tags = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"];

async function open(page, path) {
  await page.goto(origin + path);
  await page.getByRole("heading", { level: 1, name: routes[path] }).waitFor();
}
async function scan(page, label) {
  const result = await new AxeBuilder({ page }).withTags(tags).analyze();
  assert.deepEqual(result.violations.map(({ id, nodes }) => [id, nodes.map(({ target }) => target)]), [], label);
  console.log("axe passed", label);
}

let browser;
try {
  for (let attempt = 0; ; attempt++) {
    if (server.exitCode !== null || attempt === 100) throw Error("Local server failed to start");
    if (await fetch(origin).then((response) => response.ok).catch(() => false)) break;
    await new Promise((resolve) => setTimeout(resolve, 100));
  }
  const executablePath = process.env.BROWSER_EXECUTABLE ??
    ["C:/Program Files/Google/Chrome/Application/chrome.exe",
      "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe"].find(existsSync);
  browser = await chromium.launch({ executablePath, args: ["--enable-unsafe-swiftshader"] });
  console.log("Chromium", browser.version(), dev ? "development" : "production");
  const context = await browser.newContext({ viewport: { width: 1440, height: 900 }, colorScheme: "light" });
  const page = await context.newPage();
  await page.addInitScript(() => {
    window.observedLayoutShift = 0;
    if (PerformanceObserver.supportedEntryTypes.includes("layout-shift")) {
      new PerformanceObserver((list) => {
        for (const entry of list.getEntries()) {
          if (!entry.hadRecentInput) window.observedLayoutShift += entry.value;
        }
      }).observe({ type: "layout-shift", buffered: true });
    }
  });
  const pageErrors = [];
  page.on("pageerror", (error) => pageErrors.push(error.message));
  const save = async (name, options) => {
    if (!dev) await page.screenshot({ path: folder + "/" + name + ".png", ...options });
  };
  if (!dev) mkdirSync(folder, { recursive: true });
  const targets = dev ? [[390, 844], [1440, 900]] : sizes;
  for (const [width, height] of targets) {
    await page.setViewportSize({ width, height });
    for (const path of Object.keys(routes)) {
      await open(page, path);
      if (!dev && path !== "/" && [390, 768, 1440, 2560].includes(width)) {
        await save(path.slice(1) + "-" + width, { fullPage: true });
      }
      const overflow = await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth ? [] :
        Array.from(document.querySelectorAll("body *")).filter((el) => el.getBoundingClientRect().right > innerWidth)
          .slice(0, 8).map((el) => [el.tagName, el.className, Math.round(el.getBoundingClientRect().right)]));
      assert.deepEqual(overflow, [], path + " overflow at " + width);
      const main = page.locator("main");
      assert(await main.getByRole("heading", { level: 1 }).isVisible());
      if (path === "/") {
        await page.locator(".earth-stage img").evaluate((image) => image.decode());
        const box = await main.getByRole("link", { name: "Explore the demo" }).boundingBox();
        assert(box && box.height >= 44);
        if (width === 1440) {
          await save("desktop-hero");
          if (!dev) {
            await page.locator("#demo").scrollIntoViewIfNeeded();
            await page.getByRole("slider", { name: /Overlay opacity/ }).waitFor();
          }
          await page.evaluate(() => scrollTo(0, 0));
          await save("desktop-full", { fullPage: true });
          await save("light", { fullPage: true });
        } else if (!dev && [390, 768].includes(width)) {
          await page.locator("#demo").scrollIntoViewIfNeeded();
          await page.getByRole("slider", { name: /Overlay opacity/ }).waitFor();
          await page.evaluate(() => scrollTo(0, 0));
          await save(width === 390 ? "mobile" : "tablet", { fullPage: true });
        }
      }
    }
    console.log(width + "x" + height + " all four public routes");
  }
  if (!dev) {
    const staticContext = await browser.newContext({ javaScriptEnabled: false });
    const staticPage = await staticContext.newPage();
    await open(staticPage, "/methodology");
    assert.equal(await staticPage.locator(".pipeline-track li h3").count(), 10);
    await staticPage.getByText("SAR GeoTIFF input", { exact: true }).click();
    assert(await staticPage.getByText(/two-band VV/).isVisible());
    assert.match(await staticPage.title(), /Methodology and architecture/);
    await staticContext.close();
  }
  await page.setViewportSize({ width: 1440, height: 900 });
  await open(page, "/");
  const product = page.getByRole("button", { name: "Product" });
  await product.focus();
  await page.keyboard.press("Enter");
  const dialog = page.getByRole("dialog", { name: "Explore the product" });
  await dialog.waitFor();
  await page.keyboard.press("Tab");
  assert(await dialog.evaluate((element) => element.contains(document.activeElement)));
  if (!dev) await scan(page, "desktop product dialog");
  await page.keyboard.press("Escape");
  await page.waitForFunction(() => document.activeElement?.textContent?.startsWith("Product"));
  await product.click();
  await dialog.getByRole("link", { name: "Capabilities" }).click();
  await dialog.waitFor({ state: "hidden" });
  assert.equal(new URL(page.url()).hash, "#capabilities");
  const desktopTheme = page.getByLabel("Theme");
  await desktopTheme.selectOption("dark");
  await page.reload();
  await page.waitForFunction(() => document.documentElement.dataset.theme === "dark");
  assert.equal(await desktopTheme.inputValue(), "dark");
  await page.locator("#demo").scrollIntoViewIfNeeded();
  const opacity = page.getByRole("slider", { name: /Overlay opacity/ });
  await opacity.waitFor();
  await page.getByRole("radio", { name: "Probability" }).check();
  await opacity.focus();
  await page.keyboard.press("Home");
  await page.keyboard.press("ArrowRight");
  assert.equal(await opacity.inputValue(), "1");
  const split = page.getByRole("slider", { name: /Comparison split/ });
  const previousClip = await page.locator(".demo-overlay").evaluate((element) => element.style.clipPath);
  await split.focus();
  await page.keyboard.press("End");
  assert.equal(await split.inputValue(), "100");
  assert.notEqual(await page.locator(".demo-overlay").evaluate((element) => element.style.clipPath), previousClip);
  await page.getByRole("radio", { name: "Radar only" }).check();
  assert(await opacity.isDisabled());
  await page.getByRole("radio", { name: "Water mask" }).check();
  await opacity.fill("75");
  await page.getByRole("slider", { name: /Comparison split/ }).fill("62");
  if (!dev) {
    await page.locator("#demo").screenshot({ path: folder + "/demonstration.png" });
    await page.evaluate(() => scrollTo(0, 0));
    await save("dark", { fullPage: true });
    await scan(page, "dark landing with demonstration");
  }
  await desktopTheme.selectOption("system");
  await page.emulateMedia({ colorScheme: "dark", reducedMotion: "reduce" });
  assert.equal(await page.evaluate(() => getComputedStyle(document.querySelector(".hero-actions a")).transitionDuration), "0s");
  await page.getByRole("button", { name: "Rotate in 3D" }).click();
  const rotation = page.getByRole("slider", { name: "Rotate globe" });
  await rotation.waitFor();
  await rotation.focus();
  await page.keyboard.press("ArrowRight");
  assert.equal(await rotation.inputValue(), "23");
  await page.getByRole("button", { name: "Zoom in" }).click();
  assert.equal(await page.locator(".earth-interactive canvas").evaluate((canvas) => canvas.style.transform), "scale(1.15)");
  if (!dev) await save("interactive-earth");
  await page.getByRole("button", { name: "Fit globe" }).click();
  assert(await page.locator(".earth-interactive canvas").evaluate((canvas) => {
    const gl = canvas.getContext("webgl");
    return Boolean(gl?.isProgram(gl.getParameter(gl.CURRENT_PROGRAM))) && canvas.width <= 720;
  }));
  await open(page, "/research");
  assert(await page.getByRole("cell", { name: "51.76%" }).isVisible());
  assert(await page.getByRole("cell", { name: "83.46%" }).isVisible());
  assert(await page.getByText(/model-only forward times/).isVisible());
  if (!dev) await scan(page, "research");
  await page.setViewportSize({ width: 390, height: 844 });
  await open(page, "/");
  const menu = page.getByRole("button", { name: "Menu", exact: true });
  const box = await menu.boundingBox();
  assert(box && box.height >= 44 && box.width >= 44);
  await menu.click();
  const mobile = page.getByRole("dialog", { name: "Navigation", exact: true });
  await mobile.waitFor();
  await mobile.getByLabel("Theme").selectOption("light");
  if (!dev) await scan(page, "mobile drawer");
  await page.keyboard.press("Escape");
  await page.waitForFunction(() => document.activeElement?.textContent === "Menu");
  if (!dev) {
    const unavailable = await context.newPage();
    await unavailable.setViewportSize({ width: 1440, height: 900 });
    await unavailable.addInitScript(() => {
      const original = HTMLCanvasElement.prototype.getContext;
      HTMLCanvasElement.prototype.getContext = function (type, ...options) {
        return type === "webgl" ? null : original.call(this, type, ...options);
      };
    });
    await open(unavailable, "/");
    await unavailable.getByRole("button", { name: "Rotate in 3D" }).click();
    await unavailable.getByText("Static view · WebGL unavailable").waitFor();
    await unavailable.screenshot({ path: folder + "/webgl-fallback.png" });
    await unavailable.close();
    const broken = await context.newPage();
    await broken.route("**/assets/earth-*.js", (route) => route.abort());
    await open(broken, "/");
    await broken.getByRole("button", { name: "Rotate in 3D" }).click();
    await broken.getByRole("alert").getByText("This page could not load").waitFor();
    assert(await broken.locator(".earth-stage img").isVisible());
    await broken.close();
    const timing = await page.evaluate(() => {
      const entries = performance.getEntriesByType("navigation");
      return { loadMs: Math.round(entries[0].loadEventEnd), layoutShiftSum: Number(window.observedLayoutShift.toFixed(3)), imageBytes: performance.getEntriesByType("resource")
        .find((entry) => entry.name.includes("earth-hero"))?.encodedBodySize };
    });
    console.log("Local mobile navigation sample", JSON.stringify(timing));
  }
  assert.deepEqual(pageErrors, []);
  const capabilities = page.locator("#capabilities");
  assert.equal(await capabilities.locator("article").count(), 6);
  assert(await capabilities.getByRole("heading", {name:"Inspect a prediction"}).isVisible());
  assert(await capabilities.getByText(/depend on upstream access/).isVisible());
  assert.equal(await capabilities.getByText(/planned/i).count(), 0);
  if (!dev) {
    await page.setViewportSize({width:1440, height:900});
    await page.getByLabel("Theme").selectOption("light");
    await scan(page, "light landing with demonstration");
    await page.getByLabel("Theme").selectOption("system");
    await page.emulateMedia({ colorScheme: "dark" });
    for (const width of [320,390,768,1024,1440,1920,2560]) {
      await page.setViewportSize({ width, height: 900 });
      for (const path of Object.keys(routes)) {
        await open(page, path);
        assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), path + " dark overflow at " + width);
        if (width === 1440 || width === 390) await save((path.slice(1) || "landing") + "-system-dark-" + width, {fullPage:true});
      }
    }
    await open(page, "/");
  }
  assert(await page.getByText(/official emergency warnings/).isVisible());
  if (!dev) {
    for (const [name, engine] of [["Firefox", firefox], ["WebKit", webkit]]) {
      if (!existsSync(engine.executablePath())) {
        console.log(name, "unavailable: Playwright browser binary missing");
        continue;
      }
      const secondary = await engine.launch();
      try {
        const other = await secondary.newPage({ viewport: { width: 390, height: 844 } });
        for (const path of Object.keys(routes)) {
          await open(other, path);
          assert(await other.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
        }
        console.log(name, secondary.version(), "four-route mobile smoke passed");
      } finally {
        await secondary.close();
      }
    }
  }
  console.log("Public navigation, theme, Earth, synthetic demo, research and scientific copy passed.");
} finally {
  await browser?.close();
  server.kill();
}
