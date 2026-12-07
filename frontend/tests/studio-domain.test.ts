import { describe, expect, it } from "vitest";
import { metric, scalar, validateFile } from "../src/features/studio/domain";

describe("Studio input and result semantics", () => {
  it("accepts valid GeoTIFF names and the schema size boundary", () => {
    expect(validateFile({ name: "scene.TIFF", size: 128 * 1024 ** 2 })).toBeUndefined();
  });
  it.each(["scene.png", "../scene.tif", " scene.tif", "scene.tif "])("rejects %s", (name) => {
    expect(validateFile({ name, size: 1 })).toBeDefined();
  });
  it.each([0, 128 * 1024 ** 2 + 1])("rejects size %s", (size) => {
    expect(validateFile({ name: "scene.tif", size })).toBeDefined();
  });
  it("keeps true zero distinct from missing or invalid statistics", () => {
    expect(metric(scalar({ statistics: { water_coverage: 0 } }, "statistics", "water_coverage"), "%")).toBe("0%");
    expect(metric(scalar(null, "statistics", "water_coverage"), "%")).toBe("Unavailable");
    expect(metric(Infinity, "%")).toBe("Unavailable");
  });
});
