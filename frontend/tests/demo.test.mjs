import { test } from "node:test";
import assert from "node:assert/strict";
import { noiseAt, sampleWater } from "../src/features/public/demo-math.mjs";

test("the synthetic field follows a river and separates water from distant terrain", () => {
  assert(sampleWater(0.5, 0.35) > 0.5);
  assert(sampleWater(0.5, 0.05) < 0.05);
  assert(sampleWater(0.71, 0.69) >= 0.5);
});

test("synthetic samples are reproducible and bounded", () => {
  const sample = noiseAt(4, 10);
  assert.equal(sample, noiseAt(4, 10));
  assert(sample >= 0 && sample < 1);
  assert.notEqual(sample, noiseAt(4, 11));
});
