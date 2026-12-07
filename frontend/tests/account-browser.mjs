import { spawn } from "node:child_process";
import { randomUUID } from "node:crypto";
import { mkdirSync, existsSync } from "node:fs";
import assert from "node:assert/strict";
import { chromium } from "playwright";
import AxeBuilder from "@axe-core/playwright";

const existingOrigin = process.env.FLOODVISION_ACCOUNT_ORIGIN;
const origin = existingOrigin ?? "http://127.0.0.1:4176";
if (new URL(origin).hostname !== "127.0.0.1") throw Error("Select the loopback frontend");
const target = process.env.FLOODVISION_LOCAL_API_PROXY;
if (!existingOrigin && (!target || new URL(target).hostname !== "127.0.0.1")) throw Error("Select the isolated loopback API");
const server = existingOrigin ? undefined : spawn(process.execPath, ["node_modules/vite/bin/vite.js", "preview", "--host", "127.0.0.1", "--port", "4176", "--strictPort"], { stdio:"ignore" });
const folder = process.env.FLOODVISION_ACCOUNT_SCREENSHOTS ?? "docs/screenshots/phase-45-6c";
mkdirSync(folder, { recursive: true });
const secret = randomUUID();
const account = (name) => ({ name, email: randomUUID().slice(0, 8) + "@example.com" });
let browser;
try {
  const probe = existingOrigin ? origin : origin + "/api/v1/info";
  for (let i = 0; !(await fetch(probe).then((r) => r.ok).catch(() => false)); i++) {
    if (i === 70 || (server && server.exitCode !== null)) throw Error("Loopback preview unavailable");
    await new Promise((resolve) => setTimeout(resolve, 100));
  }
  const executablePath = process.env.BROWSER_EXECUTABLE ??
    ["C:/Program Files/Google/Chrome/Application/chrome.exe", "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe"].find(existsSync);
  browser = await chromium.launch({ executablePath });
  const context = await browser.newContext({ viewport: { width: 1440, height: 900 }, colorScheme: "light" });
  const owner = await context.newPage();
  const memberContext = await browser.newContext();
  const member = await memberContext.newPage();
  const outsiderContext = await browser.newContext();
  const outsider = await outsiderContext.newPage();
  const identities = [account("Demo owner"), account("Demo member"), account("Demo visitor")];
  const heading = (page, name) => page.getByRole("heading", { level: 1, name, exact: true }).waitFor();
  const shot = (page, name) => page.screenshot({ path: folder + "/" + name + ".png", fullPage: true });
  async function scan(page, name) {
    const result = await new AxeBuilder({ page }).withTags(["wcag2a","wcag2aa","wcag21a","wcag21aa","wcag22aa"]).analyze();
    assert.deepEqual(result.violations.map(({ id, nodes }) => [id, nodes.map(({ target }) => target)]), [], name);
    console.log("axe passed", name);
  }
  async function register(page, identity, capture = false) {
    await page.goto(origin + "/#/register");
    await heading(page, "Create an account");
    if (capture) { await shot(page, "registration"); await responsive(page, "registration"); }
    await page.getByLabel("Display name").fill(identity.name);
    await page.getByLabel("Email").fill(identity.email);
    await page.getByLabel("Password", { exact: true }).fill(secret);
    await page.getByLabel("Confirm password").fill(secret);
    await page.getByRole("button", { name: "Create account" }).click();
    await heading(page, "Your workspaces");
  }
  async function login(page, identity) {
    await page.goto(origin + "/?signin=1#/login");
    await heading(page, "Sign in");
    await page.getByLabel("Email").fill(identity.email);
    await page.getByLabel("Password", { exact: true }).fill(secret);
    await page.getByRole("button", { name: "Sign in", exact: true }).click();
    await heading(page, "Your workspaces");
  }
  async function create(page, name) {
    await page.getByLabel("Workspace name").fill(name);
    await page.getByRole("button", { name: "Create workspace" }).click();
    await heading(page, name);
    return new URL(page.url()).hash;
  }
  await owner.goto(origin);
  await owner.getByRole("link", { name: "Sign in", exact: true }).click();
  await heading(owner, "Sign in");
  await shot(owner, "desktop-login");
  await scan(owner, "login");
  await owner.keyboard.press("Tab");
  await owner.getByLabel("Email").fill(identities[0].email);
  await owner.getByLabel("Password", { exact: true }).fill(secret);
  await owner.getByRole("button", { name: "Sign in", exact: true }).click();
  await owner.getByRole("alert").waitFor();
  await owner.getByLabel("Password", { exact: true }).fill("");
  await shot(owner, "authentication-error");
  await scan(owner, "invalid credentials");
  const sizes = [320,375,390,430,640,768,1024,1280,1440,1920,2560].map((w) => [w,w <= 430 ? 844 : 900]);
  sizes.push([667,375],[844,390],[1024,600]);
  async function responsive(page, name) {
    for (const [width,height] of sizes) {
      await page.setViewportSize({ width,height });
      assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), name + " overflow at " + width);
      if (name === "login" && width === 390) await shot(page, "mobile-login");
      if ([390, 768, 1440, 2560].includes(width) && process.env.FLOODVISION_ACCOUNT_SCREENSHOTS) await shot(page, name + "-" + width);
    }
    await page.setViewportSize({ width:1440,height:900 });
    console.log(name, sizes.length, "viewports passed");
  }
  await responsive(owner, "login");
  await register(owner, identities[0], true);
  await shot(owner, "onboarding");
  await responsive(owner, "onboarding");
  await scan(owner, "onboarding");
  const first = await create(owner, "River workspace");
  if (process.env.FLOODVISION_ACTIVITY_REVIEW === "1") {
    const stream = () => owner.waitForResponse((reply) => reply.url().endsWith("/activity/stream") && reply.ok());
    const initial = stream();
    await owner.goto(origin + "/" + first + "/activity");
    const liveResponse = await initial;
    await owner.getByRole("heading", { name: "Recent application events" }).waitFor();
    const authorization = await liveResponse.request().headerValue("authorization");
    const cursorOrigin = process.env.FLOODVISION_ACTIVITY_CURSOR_API_ORIGIN;
    if (cursorOrigin) assert.equal(new URL(cursorOrigin).hostname, "127.0.0.1");
    const cursorUrl = cursorOrigin ? new URL(new URL(liveResponse.url()).pathname, cursorOrigin).href : liveResponse.url();
    const cursorCheck = await owner.evaluate(async ({ url, authorization }) => {
      async function firstFrame(cursor) {
        const control = new AbortController();
        try {
          const response = await fetch(url, { signal: AbortSignal.any([control.signal, AbortSignal.timeout(12000)]),
            headers: { Authorization: authorization, ...(cursor ? { "Last-Event-ID": cursor } : {}) } });
          const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
          let buffer = "";
          while (!buffer.includes("\n\n")) {
            const chunk = await reader.read();
            if (chunk.done) throw Error("Stream ended before its first frame");
            buffer += chunk.value;
          }
          return buffer.split("\n\n")[0];
        } finally { control.abort(); }
      }
      const original = await firstFrame();
      const cursor = /^id: (\w+)/.exec(original)?.[1];
      if (!cursor) throw Error("Snapshot did not include a cursor");
      const duplicate = await firstFrame(cursor);
      const zone = await fetch(url.replace("/activity/stream", "/watch-zones"), {
        method: "POST", headers: { Authorization: authorization, "Content-Type": "application/json" },
        body: JSON.stringify({ name: "Phase 46 cursor fixture", bounds: [67, 24, 68, 25],
          interval_hours: 24, enabled: false, notify: false }),
      });
      if (!zone.ok) throw Error("Watch-zone fixture returned " + zone.status);
      const recovered = await firstFrame(cursor);
      return { cursor, duplicate, recovered, zone: (await zone.json()).id,
        withoutAuth: (await fetch(url)).status };
    }, { url: cursorUrl, authorization });
    assert.match(cursorCheck.duplicate, /^: heartbeat/);
    assert.notEqual(/^id: (\w+)/.exec(cursorCheck.recovered)?.[1], cursorCheck.cursor);
    assert(cursorCheck.recovered.includes(cursorCheck.zone), "Recovered snapshot must include the missed watch zone");
    assert.equal(cursorCheck.withoutAuth, 401);
    console.log("Verified snapshot cursor deduplication, missed state recovery and unauthenticated stream denial");
    if (process.env.FLOODVISION_WATCH_REVIEW === "1") {
      const path = cursorUrl.replace("/activity/stream", "/watch-zones/" + cursorCheck.zone);
      const headers = { Authorization: authorization, "Content-Type": "application/json" };
      const toggle = async (enabled) => {
        const reply = await owner.request.patch(path, { headers, data: { enabled } });
        assert(reply.ok(), "Watch zone toggle returned " + reply.status());
      };
      await toggle(true);
      try {
        const { execFileSync } = await import("node:child_process");
        const scheduler = () => execFileSync(".venv/Scripts/python.exe", ["-m", "app.workers.intelligence_runner", "--once"], {
          cwd: "../backend", stdio: "ignore",
          env: { ...process.env, FLOODVISION_INTELLIGENCE_PROVIDER_MODE: "fixture", FLOODVISION_INTELLIGENCE_SCHEDULER_ENABLED: "true" },
        });
        scheduler();
        scheduler();
        const runs = await (await owner.request.get(path + "/runs", { headers })).json();
        assert.equal(runs.length, 1);
        assert.equal(runs[0].state, "succeeded");
        const notices = await owner.request.get(cursorUrl.replace("/activity/stream", "/notifications"), { headers });
        assert.deepEqual(await notices.json(), []);
        await owner.reload();
        const zoneRow = owner.locator(".intelligence-panel li").filter({ hasText: "Phase 46 cursor fixture" });
        await zoneRow.getByRole("button", { name: "View history" }).click();
        await owner.getByText(/· succeeded/).click();
        await owner.getByText("Synthetic catalog fixture", { exact: true }).waitFor();
        await shot(owner, "monitoring-synthetic-history");
        await owner.goto(origin + "/" + first + "/copilot");
        await owner.getByText("Select a record", { exact: true }).click();
        await owner.getByLabel("Record type").selectOption("watch_zone_id");
        await owner.getByLabel("Search loaded records").fill("cursor fixture");
        await owner.getByRole("button", { name: "Phase 46 cursor fixture" }).click();
        await owner.getByLabel("Conversation title").fill("Phase 46 watch evidence");
        await owner.getByRole("button", { name: "Create conversation" }).click();
        await owner.getByLabel("Scientific question").fill("Explain the latest run for this watch zone.");
        await owner.getByRole("button", { name: "Ask Copilot" }).click();
        await owner.locator(".copilot-evidence article").first().waitFor();
        await shot(owner, "copilot-watch-evidence");
        console.log("Verified post-rotation scheduler, duplicate prevention, fixture notification suppression and grounded watch-zone selection");
        await owner.goto(origin + "/" + first + "/activity");
      } finally {
        await toggle(false);
      }
    }
    const disconnect = (route) => route.abort("connectionreset");
    await owner.route("**/activity/stream", disconnect);
    await owner.goto(origin + "/" + first);
    const snapshot = owner.waitForResponse((reply) => reply.url().endsWith("/activity") && reply.ok());
    await owner.goto(origin + "/" + first + "/activity");
    await snapshot;
    await owner.getByRole("status").filter({ hasText: /^Polling$/ }).waitFor();
    const reconnect = stream();
    await owner.unroute("**/activity/stream", disconnect);
    await reconnect;
    await owner.getByRole("status").filter({ hasText: /^Live$/ }).waitFor();
    await shot(owner, "activity-reconnected");
    console.log("Live activity recovered after a connection reset and successful polling fallback");
    if (process.env.FLOODVISION_ACTIVITY_RESTART_REVIEW === "1") {
      const recovered = owner.waitForResponse(async (reply) => reply.url().endsWith("/activity/stream") &&
        reply.ok() && Boolean(await reply.request().headerValue("last-event-id")), { timeout: 60000 });
      console.log("PHASE46_RESTART_READY");
      await recovered;
      await owner.getByRole("status").filter({ hasText: /^Live$/ }).waitFor();
      await shot(owner, "activity-api-restart");
      console.log("Verified browser reconnection with retained cursor after API restart");
    }
    await owner.goto(origin + "/" + first);
  }
  await owner.reload();
  await heading(owner, "River workspace");
  await owner.getByRole("navigation", { name: "Account navigation" }).getByRole("link", { name: "Workspaces", exact: true }).click();
  await heading(owner, "Your workspaces");
  await create(owner, "Coast workspace");
  await owner.getByRole("button", { name: "Switch workspace" }).click();
  const dialog = owner.getByRole("dialog", { name: "Switch workspace" });
  await dialog.getByRole("button", { name: /River workspace/ }).waitFor();
  await scan(owner, "workspace switcher");
  await shot(owner, "switcher");
  await responsive(owner, "switcher");
  await owner.keyboard.press("Escape");
  await owner.waitForFunction(() => document.activeElement?.textContent === "Switch workspace");
  await owner.getByRole("button", { name: "Switch workspace" }).click();
  await dialog.getByRole("button", { name: /River workspace/ }).click();
  await heading(owner, "River workspace");
  await register(member, identities[1]);
  await member.getByRole("navigation", { name: "Account navigation" }).getByRole("link", { name: "Account settings" }).click();
  await heading(member, "Account settings");
  const memberId = await member.locator("dd").last().textContent();
  await member.goto(origin + "/" + first);
  await heading(member, "Workspace unavailable");
  await owner.getByRole("link", { name: "Manage members" }).click();
  await owner.getByLabel("User ID").fill(memberId);
  await owner.getByLabel("Role", { exact: true }).first().selectOption("editor");
  await owner.getByRole("button", { name: "Add member" }).click();
  const row = owner.locator(".member-list li").filter({ hasText: memberId });
  await row.waitFor();
  await shot(owner, "members");
  await responsive(owner, "members");
  await member.reload();
  await heading(member, "River workspace");
  assert(await member.getByText("editor", { exact: true }).isVisible());
  assert.equal(await member.getByRole("link", { name: "Manage members" }).count(), 0);
  await row.getByLabel("Role").selectOption("viewer");
  await row.getByRole("button", { name: "Change role" }).click();
  const confirmation = owner.getByRole("dialog", { name: "Confirm role change" });
  await scan(owner, "member role confirmation");
  await confirmation.getByRole("button", { name: "Confirm", exact: true }).click();
  await confirmation.waitFor({ state:"hidden" });
  await member.evaluate(() => window.dispatchEvent(new Event("focus")));
  await member.getByText("viewer", { exact: true }).waitFor();
  let revokedStream;
  if (process.env.FLOODVISION_ACTIVITY_REVIEW === "1") {
    const opened = member.waitForResponse((reply) => reply.url().endsWith("/activity/stream") && reply.ok());
    await member.goto(origin + "/" + first + "/activity");
    await opened;
    await member.getByRole("heading", { name: "Recent application events" }).waitFor();
    revokedStream = member.getByRole("status").filter({ hasText: /^Workspace access ended$/ }).waitFor({ timeout: 15000 });
  }
  await row.getByRole("button", { name: "Remove member" }).click();
  await owner.getByRole("dialog", { name: "Confirm member removal" }).getByRole("button", { name: "Confirm", exact: true }).click();
  await row.waitFor({ state:"detached" });
  if (revokedStream) {
    await revokedStream;
    assert.equal(await member.getByRole("heading", { name: "Recent application events" }).count(), 0);
    await shot(member, "activity-access-revoked");
    console.log("Verified revocation of an already-open workspace stream");
  }
  await member.evaluate(() => window.dispatchEvent(new Event("focus")));
  await heading(member, "Workspace unavailable");
  await register(outsider, identities[2]);
  await outsider.goto(origin + "/" + first);
  await heading(outsider, "Workspace unavailable");
  await owner.getByRole("navigation", { name: "Account navigation" }).getByRole("link", { name: "Account settings" }).click();
  await heading(owner, "Account settings");
  await shot(owner, "account-settings");
  await responsive(owner, "account-settings");
  await owner.getByLabel("Theme").selectOption("light");
  await shot(owner, "light");
  await owner.getByLabel("Theme").selectOption("dark");
  await shot(owner, "dark");
  await owner.getByLabel("Theme").selectOption("system");
  if (process.env.FLOODVISION_WORKSPACE_REVIEW === "1") {
    const modules = ["workspace-overview", "dashboard", "studio", "explorer", "analytics", "batches", "research",
      "reports", "activity", "temporal", "copilot"];
    for (const theme of ["light", "dark"]) {
      await owner.goto(origin + "/#/app/settings");
      await heading(owner, "Account settings");
      await owner.getByLabel("Theme").selectOption(theme);
      for (const module of modules) {
        await owner.goto(origin + "/" + first + (module === "workspace-overview" ? "" : "/" + module));
        if (module === "workspace-overview") await heading(owner, "River workspace");
        else await owner.locator("main h1").filter({ hasNotText: /River workspace|unavailable/i }).waitFor();
        for (const width of [320, 390, 768, 1024, 1440, 1920, 2560]) {
          await owner.setViewportSize({ width, height: 900 });
          assert(await owner.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1), module + " overflow");
          await shot(owner, module + "-" + theme + "-" + width);
        }
      }
    }
    await owner.getByText("Select a record", { exact: true }).click();
    await owner.getByLabel("Record type").selectOption("experiment");
    await owner.getByLabel("Search loaded records").fill("MobileNet");
    await owner.getByRole("button", { name: /EXP007.*MobileNet/i }).click();
    await owner.getByLabel("Conversation title").fill("Phase 46 verification");
    await owner.getByRole("button", { name: "Create conversation" }).click();
    await owner.getByLabel("Scientific question").fill("What was the independent test IoU for the selected experiment?");
    await owner.getByRole("button", { name: "Ask Copilot" }).click();
    await owner.locator(".copilot-evidence article").first().waitFor();
    console.log("Verified live Copilot experiment search, selection and grounded evidence.");
    await owner.goto(origin + "/#/app/settings");
    await heading(owner, "Account settings");
    await owner.getByLabel("Theme").selectOption("system");
  }
  await owner.emulateMedia({ colorScheme:"dark" });
  const tab = await context.newPage();
  await Promise.all([owner.reload(), tab.goto(origin + "/" + first)]);
  await Promise.all([heading(owner, "Account settings"), heading(tab, "River workspace")]);
  assert(await owner.evaluate(() => Boolean(navigator.locks)));
  const stored = await owner.evaluate(() => [...Object.keys(localStorage), ...Object.keys(sessionStorage)]);
  assert(stored.every((key) => key === "floodvision.theme"));
  const cookies = await context.cookies();
  assert(cookies.some((cookie) => cookie.name === "floodvision_refresh" && cookie.httpOnly && cookie.path === "/api/v1/auth"));
  const revoked = owner.waitForResponse((response) => response.url().endsWith("/auth/logout") && response.status() === 204);
  await owner.getByRole("button", { name:"Sign out" }).click();
  await revoked;
  await Promise.all([heading(owner, "Sign in"), heading(tab, "Sign in")]);
  await login(owner, identities[0]);
  await heading(owner, "Your workspaces");
  console.log("Verified real API registration, login, restoration, workspace switching, role updates, revocation, concurrent tab restoration and logout.");
} finally {
  await browser?.close();
  server?.kill();
}
