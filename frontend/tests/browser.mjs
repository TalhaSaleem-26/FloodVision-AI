import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import { existsSync, mkdirSync } from "node:fs";
import { chromium } from "playwright";
import AxeBuilder from "@axe-core/playwright";

const origin = "http://127.0.0.1:4173";
const screenshotFolder = process.env.FLOODVISION_DEMO_SCREENSHOTS ?? "docs/screenshots";
const executablePath = process.env.BROWSER_EXECUTABLE ??
  ["C:/Program Files/Google/Chrome/Application/chrome.exe",
    "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe"].find(existsSync);
const server = spawn(process.execPath,
  ["node_modules/vite/bin/vite.js", "preview", "--host", "127.0.0.1", "--port", "4173", "--strictPort"],
  { stdio: "inherit", windowsHide: true });
let browser;
try {
  for (let attempt = 0; ; attempt++) {
    if (server.exitCode !== null || attempt === 50) throw Error("Preview failed to start");
    if (await fetch(origin).then((response) => response.ok).catch(() => false)) break;
    await new Promise((resolve) => setTimeout(resolve, 100));
  }
  browser = await chromium.launch({ executablePath });
  console.log("Chromium", browser.version());
  const context = await browser.newContext({ colorScheme: "light" });
  const page = await context.newPage();
  const screens = new Map([[390, "mobile"], [768, "tablet"], [1440, "desktop"]]);
  mkdirSync(screenshotFolder, { recursive: true });
  const sizes = [320,375,390,430,640,768,1024,1280,1440,1920,2560].map(
    (width) => [width, width <= 430 ? 844 : width <= 768 ? 1024 : 900]);
  sizes.push([667,375], [844,390], [1024,600]);
  for (const [width, height] of sizes) {
    await page.setViewportSize({ width, height });
    for (const [route, heading] of Object.entries({overview:"Workspace overview", research:"Research overview", settings:"Preferences", about:"Surface water from satellite radar"})) {
      await page.goto(origin + "/#/" + route);
      await page.getByRole("main").getByRole("heading", { level: 1, name: heading, exact: true }).waitFor({timeout:3000});
      assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), route + " overflow " + width);
      if (route === "overview") {
        await page.locator("img").evaluate((image) => image.decode());
        const primary = await page.getByRole("link", { name: "Explore research" }).boundingBox();
        assert(primary && primary.height >= 44);
        if (screens.has(width)) await page.screenshot({ path: screenshotFolder + "/" + screens.get(width) + ".png", fullPage:true });
      }
    }
    console.log(width + "x" + height + " all four routes");
  }
  await page.setViewportSize({ width:390, height:844 });
  await page.goto(origin + "/?keyboard=1#/overview");
  await page.getByRole("heading", { name: "Workspace overview" }).waitFor();
  await page.keyboard.press("Tab");
  assert(await page.getByRole("link", {name:"Skip to content"}).evaluate((el) => el === document.activeElement));
  await page.keyboard.press("Enter");
  assert(await page.locator("main").evaluate((el) => el === document.activeElement));
  const menu = page.getByRole("button", {name:"Open navigation"});
  const box = await menu.boundingBox();
  assert(box && box.width >= 44 && box.height >= 44);
  await menu.click();
  const drawer = page.getByRole("dialog", {name:"Navigation"});
  await drawer.waitFor();
  await page.keyboard.press("Tab");
  assert(await drawer.evaluate((el) => el.contains(document.activeElement)));
  await page.keyboard.press("Escape");
  await drawer.waitFor({state:"hidden"});
  await page.waitForFunction(() => document.activeElement?.getAttribute("aria-label") === "Open navigation");
  await page.keyboard.press("Control+k");
  const commands = page.getByRole("dialog", {name:"Quick navigation"});
  await commands.getByRole("link", {name:"Preferences"}).click();
  await commands.waitFor({state:"hidden"});
  await page.waitForFunction(() => document.activeElement?.id === "main");
  await page.getByLabel("Color theme").selectOption("dark");
  await page.reload();
  assert.equal(await page.getByLabel("Color theme").inputValue(), "dark");
  const axe = () => new AxeBuilder({page}).withTags(["wcag2a","wcag2aa","wcag21a","wcag21aa","wcag22aa"]).analyze();
  for (const theme of ["dark", "light"]) {
    await page.goto(origin + "/#/settings");
    await page.getByLabel("Color theme").selectOption(theme);
    await page.goto(origin + "/#/overview");
    await page.getByRole("heading", {name:"Workspace overview"}).waitFor();
    assert.deepEqual((await axe()).violations.map(({id,nodes}) => [id, nodes.map(({target})=>target)]), []);
  }
  await menu.click();
  assert.deepEqual((await axe()).violations.map(({id})=>id), []);
  await page.keyboard.press("Escape");
  await page.goto(origin + "/#/settings");
  await page.getByLabel("Color theme").selectOption("system");
  await page.emulateMedia({colorScheme:"dark", reducedMotion:"reduce"});
  assert.equal(await page.evaluate(() => getComputedStyle(document.documentElement).getPropertyValue("--motion").trim()), "0ms");
  assert.match(await page.evaluate(() => getComputedStyle(document.documentElement).colorScheme), /dark/);
  await page.setViewportSize({width:1440,height:900});
  await page.getByRole("button",{name:"Collapse sidebar"}).click();
  await page.getByRole("button",{name:"Expand sidebar"}).click();
  await page.goto(origin + "/#/missing");
  await page.getByRole("link",{name:"Return to overview"}).waitFor();
  const failure = await browser.newPage();
  await failure.route("**/assets/research-*.js", async (route) => {
    await new Promise((resolve) => setTimeout(resolve, 1500));
    await route.abort();
  });
  await failure.goto(origin + "/#/research");
  await failure.getByRole("status").getByText(/Loading page/).waitFor();
  await failure.getByRole("alert").getByText("This page could not load").waitFor();
  console.log("Passed navigation, focus, dialogs, themes, motion, loading/error and three axe scans.");
} finally {
  await browser?.close();
  server.kill();
}


