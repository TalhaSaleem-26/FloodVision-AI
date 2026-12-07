import assert from "node:assert/strict";
import { execFileSync, spawn } from "node:child_process";
import { createHash, randomUUID } from "node:crypto";
import { readFileSync } from "node:fs";
import { chromium } from "playwright";

const origin = "http://127.0.0.1:4176";
assert.equal(process.env.FLOODVISION_LOCAL_API_PROXY, "http://127.0.0.1:8816");
const fixture = readFileSync("node_modules/.studio-3857.tif");
const storage = "floodvision-phase456c-test-storage-1";
const worker = "studio-e-f0fd616a-inference";
const control = (name, command) => execFileSync("docker", [command, name], {stdio:"ignore"});
const apiControl = (command) => execFileSync("powershell.exe", ["-NoProfile","-File",process.env.STUDIO_API_CONTROL,command], {stdio:"ignore"});
const server = spawn(process.execPath, ["node_modules/vite/bin/vite.js","preview","--host","127.0.0.1","--port","4176","--strictPort"], {stdio:"ignore"});
let browser, paused, storageDown, apiDown;
const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
async function ready(path) {
  for (let i = 0; i < 60; i++) {
    if (await fetch(origin + path).then((r) => r.ok).catch(() => false)) return;
    await sleep(250);
  }
  throw Error("Disposable service did not become ready");
}
try {
  await ready("/api/v1/info");
  browser = await chromium.launch({executablePath:process.env.BROWSER_EXECUTABLE ?? "C:/Program Files/Google/Chrome/Application/chrome.exe"});
  const owner = await browser.newPage(), editor = await browser.newPage();
  await owner.addInitScript(() => {
    window.studioTerminations = 0;
    const terminate = Worker.prototype.terminate;
    Worker.prototype.terminate = function () {
      window.studioTerminations++;
      return terminate.call(this);
    };
    const send = XMLHttpRequest.prototype.send;
    XMLHttpRequest.prototype.send = function (...args) {
      this.timeout = Math.min(this.timeout || 2500, 2500);
      return send.apply(this, args);
    };
  });
  async function register(page) {
    const email = randomUUID() + "@example.com", password = randomUUID();
    await page.goto(origin + "/#/register");
    await page.getByLabel("Display name").fill("Studio closure fixture");
    await page.getByLabel("Email").fill(email);
    await page.getByLabel("Password",{exact:true}).fill(password);
    await page.getByLabel("Confirm password").fill(password);
    const capture = page.waitForResponse((r) => r.url().endsWith("/auth/token") && r.ok());
    await page.getByRole("button",{name:"Create account"}).click();
    const token = (await (await capture).json()).access_token;
    return {email,password,token};
  }
  const a = await register(owner), b = await register(editor);
  const call = (identity, path, method = "GET", data, key) => owner.request.fetch(origin + "/api/v1/" + path, {
    method, data, headers:{Authorization:"Bearer " + identity.token,...(key && {"Idempotency-Key":key})}
  });
  const create = async (identity) => (await call(identity,"workspaces","POST",{name:"Disposable Studio " + randomUUID().slice(0,8)})).json();
  const workspace = await create(a), other = await create(a);
  const member = await (await call(b,"auth/me")).json();
  const roster = "workspaces/" + workspace.id + "/members";
  const membership = roster + "/" + member.id;
  const studio = (w) => "#/app/" + w.id + "/studio";
  const open = (page, hash) => page.evaluate((target) => { location.hash = target; },hash);
  const file = {name:"closure-sar.tif",mimeType:"image/tiff",buffer:fixture};
  const select = (page) => page.locator('input[type="file"]').setInputFiles(file);
  const upload = (page) => page.getByRole("button",{name:"Verify and upload"}).click();
  const signOut = async (page) => {
    const response = page.waitForResponse((r) => r.url().endsWith("/auth/logout"));
    await page.getByRole("button",{name:"Sign out"}).click();
    assert.equal((await response).status(),204);
    await page.getByRole("heading",{name:"Sign in",exact:true}).waitFor();
  };
  async function login(page, identity) {
    await page.getByLabel("Email").fill(identity.email);
    await page.getByLabel("Password",{exact:true}).fill(identity.password);
    const result = page.waitForResponse((r) => r.url().endsWith("/auth/token") && r.ok());
    await page.getByRole("button",{name:"Sign in",exact:true}).click();
    identity.token = (await (await result).json()).access_token;
  }

  await open(owner,studio(workspace));
  await owner.getByRole("heading",{name:"Analysis Studio",exact:true}).waitFor();
  apiControl("stop"); apiDown = true;
  await owner.getByRole("button",{name:"Refresh history"}).click();
  await owner.getByRole("alert").waitFor();
  apiControl("start"); apiDown = false;
  await ready("/api/v1/info");
  await owner.getByRole("button",{name:"Refresh history"}).click();
  await owner.getByText("No analyses match this workspace and filter.").waitFor();
  console.log("Actual API stop and recovery passed.");

  const held = Promise.withResolvers(), release = Promise.withResolvers();
  await owner.route("**/api/v1/analyses?*",async (route) => {
    const response = await route.fetch();
    assert.equal(response.status(),200);
    held.resolve(); await release.promise;
    await route.fulfill({response}).catch(() => undefined);
  },{times:1});
  await owner.getByRole("button",{name:"Refresh history"}).click();
  await held.promise; await open(owner,studio(other));
  await owner.getByText(other.name + " · owner",{exact:true}).waitFor();
  release.resolve();
  await owner.getByText("No analyses match this workspace and filter.").waitFor();
  assert.equal(await owner.getByText(workspace.name + " · owner",{exact:true}).count(),0);
  await open(owner,studio(workspace));
  await select(owner);
  await owner.route("**/floodvision-studio-test/**",async (route) => {
    control(storage,"pause"); storageDown = true;
    await route.continue();
  },{times:1});
  await upload(owner);
  await owner.getByRole("alert").filter({hasText:"Storage transfer did not complete"}).waitFor();
  control(storage,"unpause"); storageDown = false;
  await sleep(2000);
  await owner.getByRole("button",{name:"Retry same upload"}).click();
  await owner.getByText("Verified immutable input",{exact:true}).waitFor({timeout:45000});
  console.log("Actual object-storage stop, restart and same-upload retry passed.");

  assert.equal((await call(a,roster,"POST",{user_id:member.id,role:"editor"})).status(),201);
  await open(editor,studio(workspace));
  await editor.getByLabel(/Select a GeoTIFF/).waitFor();
  assert.equal((await call(a,membership,"PATCH",{role:"viewer"})).status(),200);
  await editor.evaluate(() => window.dispatchEvent(new Event("focus")));
  await editor.getByText(/Viewers can inspect/).waitFor();
  const sample = {filename:file.name,size:fixture.length,content_type:file.mimeType,sha256:createHash("sha256").update(fixture).digest("hex")};
  assert.equal((await call(b,"workspaces/"+workspace.id+"/uploads","POST",sample)).status(),403);
  control(worker,"pause"); paused = true;
  await owner.getByLabel("Estimated mapped water area").uncheck();
  await owner.getByRole("button",{name:"Submit analysis"}).click();
  await owner.locator(".studio-status").filter({hasText:/^queued/}).waitFor({timeout:25000});
  const detail = new URL(owner.url()).hash;
  const job = detail.split("/").at(-1);
  const history = async () => (await (await call(a,"analyses?workspace_id="+workspace.id)).json()).items;
  assert.equal((await history()).length,1);
  assert.equal((await call(b,"analyses","POST",{workspace_id:workspace.id,upload_id:(await history())[0].upload_id},"viewer-denial")).status(),403);
  await open(editor,detail);
  await editor.locator(".studio-status").filter({hasText:/^queued/}).waitFor();
  const pollPath = "/api/v1/analyses/" + job;
  async function noPoll(page) {
    let count = 0;
    const observe = (r) => { if (new URL(r.url()).pathname === pollPath) count++; };
    page.on("request",observe);
    await sleep(5700);
    page.off("request",observe);
    assert.equal(count,0);
  }
  assert.equal((await call(a,membership,"DELETE")).status(),204);
  await editor.getByRole("alert").waitFor();
  assert.equal(await editor.locator(".studio-status,.studio-results,.studio-artifacts").count(),0);
  await noPoll(editor);
  await signOut(owner);
  await noPoll(owner);
  assert.equal((await call(a,"analyses/"+job)).status(),401);
  control(worker,"unpause"); paused = false;
  await login(owner,a);
  await open(owner,detail);
  await owner.getByRole("heading",{name:"Surface-water results"}).waitFor({timeout:90000});
  assert.equal((await history()).length,1);
  assert.equal((await history())[0].id,job);
  console.log("Role downgrade, viewer mutation denial, revocation and logout polling termination, and single consistent analysis passed.");

  await open(owner,studio(other));
  await owner.getByRole("heading",{name:"Analysis Studio",exact:true}).waitFor();
  const hashRequested = Promise.withResolvers();
  const waitWorker = Promise.withResolvers();
  await owner.route("**/hash.worker-*.js",async (route) => {
    hashRequested.resolve();
    await waitWorker.promise;
    await route.continue().catch(() => undefined);
  },{times:1});
  await select(owner); await upload(owner);
  await hashRequested.promise;
  const terminations = await owner.evaluate(() => window.studioTerminations);
  await owner.getByRole("status").filter({hasText:"Calculating SHA-256"}).waitFor();
  await signOut(owner); waitWorker.resolve();
  await owner.waitForFunction((before) => window.studioTerminations > before, terminations);
  await login(owner,a); await open(owner,studio(other));
  await owner.getByRole("heading",{name:"Analysis Studio",exact:true}).waitFor();
  const transfer = Promise.withResolvers(), allowTransfer = Promise.withResolvers();
  await owner.route("**/floodvision-studio-test/**",async (route) => {
    transfer.resolve(); await allowTransfer.promise;
    await route.continue().catch(() => undefined);
  },{times:1});
  await select(owner); await upload(owner); await transfer.promise;
  await owner.getByRole("progressbar",{name:"File upload progress"}).waitFor();
  const failed = owner.waitForEvent("requestfailed",{predicate:(r) => r.method()==="PUT"});
  await signOut(owner); allowTransfer.resolve(); await failed;
  assert.equal(await owner.locator(".studio-file").count(),0);
  console.log("Logout terminated the checksum worker and aborted the active upload.");
} finally {
  if (paused) control(worker,"unpause");
  if (storageDown) control(storage,"unpause");
  if (apiDown) apiControl("start");
  await browser?.close();
  server.kill();
}
