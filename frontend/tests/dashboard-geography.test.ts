import { expect, test } from "vitest";
import { estimatedArea, geographicBounds } from "../src/features/dashboard/geography";

test("converts Web Mercator to longitude and latitude", () => {
  const result = geographicBounds("EPSG:3857", [0, 0, 1113194.9079327357, 1118889.9748579594]);
  expect(result?.[2]).toBeCloseTo(10);
  expect(result?.[3]).toBeCloseTo(10);
});
test("preserves WGS84 bounds and rejects unknown or invalid boxes", () => {
  expect(geographicBounds("EPSG:4326", [1, 2, 3, 4])).toEqual([1, 2, 3, 4]);
  expect(geographicBounds("EPSG:32643", [1, 2, 3, 4])).toBeNull();
  expect(geographicBounds("EPSG:4326", [1, 2, 181, 4])).toBeNull();
});
test("distinguishes zero estimated water area from unavailable area", () => {
  expect(estimatedArea({ area_analytics: { water_area_km2: 0 } })).toBe(0);
  expect(estimatedArea({ area_analytics: { water_area_km2: -1 } })).toBeNull();
  expect(estimatedArea(null)).toBeNull();
});
