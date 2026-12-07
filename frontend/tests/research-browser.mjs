import assert from "node:assert/strict";
import { mkdirSync } from "node:fs";
import { readFile } from "node:fs/promises";
import AxeBuilder from "@axe-core/playwright";

export async function verifyResearch(page, workspace) {
  const evidenceRequests = [];
  page.on("response", (response) => {
    if (/\/assets\/[^/]+\.js$/.test(new URL(response.url()).pathname)) {
      evidenceRequests.push(response.text().then((text) => text.includes("architecture_comparison.csv")).catch(() => false));
    }
  });
  await page.goto(workspace + "/analytics");
  await page.getByRole("heading", { name: "Analysis analytics" }).waitFor();
  assert(!(await Promise.all(evidenceRequests)).includes(true));
  await page.evaluate((hash) => { location.hash = hash; }, new URL(workspace + "/research").hash);
  await page.getByRole("heading", { name: "Research Intelligence Center" }).waitFor();
  const leaders = page.getByRole("region", { name: "Experiment leaderboard" });
  assert((await Promise.all(evidenceRequests)).includes(true));
  assert.equal(await leaders.getByRole("row").count(), 8);
  await leaders.getByText("83.46%", { exact: true }).waitFor();
  await page.getByLabel("Experiment group").selectOption("baseline");
  assert.equal(await leaders.getByRole("row").count(), 5);
  await page.getByLabel("Sort by").selectOption("val_recall");
  assert.match(await leaders.getByRole("row").nth(1).innerText(), /EXP002/);
  await page.getByLabel("Experiment group").selectOption("all");
  await page.getByLabel("Sort by").selectOption("val_iou");
  await page.getByLabel("Experiment", { exact: true }).selectOption("EXP001");
  await page.getByText("No independent test run was archived for this loss-ablation checkpoint.").waitFor();
  await page.getByLabel("Experiment", { exact: true }).selectOption("EXP007");
  const regions = page.getByRole("region", { name: "Regional test metrics" });
  await regions.getByText("27.28%", { exact: true }).waitFor();
  await regions.getByText("69.76%", { exact: true }).waitFor();
  await page.getByLabel("Inspect epoch").focus();
  await page.keyboard.press("Home");
  await page.getByText(/^Epoch 1 · Training/).waitFor();
  await page.getByLabel("Curve metric").selectOption("dice");
  await page.getByLabel("Benchmark device").selectOption("cuda:0");
  await page.getByRole("region", { name: "Model forward benchmarks" }).getByText("9.35", { exact: true }).waitFor();
  const download = page.waitForEvent("download");
  await page.getByRole("button", { name: "Download model card" }).click();
  const card = await download;
  assert.equal(card.suggestedFilename(), "FloodVision-AI-model-card.md");
  assert.match(await readFile(await card.path(), "utf8"), /Independent Test IoU/);
  await page.getByText("Original records and field mapping", { exact: true }).click();
  await page.getByText("research/experiment-results/independent_test_comparison.csv", { exact: true }).waitFor();
  await page.getByText("Original records and field mapping", { exact: true }).click();

  const folder = "docs/screenshots/phase-45-6i";
  mkdirSync(folder, { recursive: true });
  for (const [width, height, layout] of [[1440, 900, "desktop"], [768, 1000, "tablet"], [390, 844, "mobile"]]) {
    await page.setViewportSize({ width, height });
    await page.evaluate(() => new Promise((resolve) => requestAnimationFrame(() => requestAnimationFrame(resolve))));
    assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), "Research overflow on " + layout);
    await page.locator(".research-center").screenshot({ path: `${folder}/research-${layout}.png` });
  }
  const scan = await new AxeBuilder({ page }).include(".research-center").withTags(["wcag2a", "wcag2aa", "wcag21aa"]).analyze();
  assert.deepEqual(scan.violations.map(({ id }) => id), []);
  console.log("Research provenance, experiments, keyboard chart, missing values, benchmark device, download and responsive checks passed.");
}
