import { describe, expect, it } from "vitest";
import { measure, simplePolygon } from "../src/features/explorer/measurement";
import { safeReturn } from "../src/features/account/navigation";

describe("Explorer geodesy and routing", () => {
  it("matches WGS 84 inverse distance at the equator", () => {
    expect(measure([[0, 0], [1, 0]], false)).toBeCloseTo(111319.490793, 4);
  });
  it("computes unsigned WGS 84 polygon area", () => {
    expect(measure([[0, 0], [1, 0], [1, 1], [0, 1]], true)).toBeCloseTo(12308778361.47, 1);
  });
  it("rejects self-crossing, degenerate and antimeridian AOIs", () => {
    expect(simplePolygon([[0, 0], [1, 1], [1, 0], [0, 1]])).toBe(false);
    expect(simplePolygon([[0, 0], [1, 0], [2, 0]])).toBe(false);
    expect(simplePolygon([[179, 0], [-179, 0], [179, 1]])).toBe(false);
    expect(simplePolygon([[0, 0], [1, 0], [1, 1]])).toBe(true);
  });
  it("retains only a valid internal Explorer deep link", () => {
    const id = "00000000-0000-0000-0000-000000000001";
    expect(safeReturn(`#/app/${id}/explorer/${id}`)).toBe(`#/app/${id}/explorer/${id}`);
    expect(safeReturn(`#/app/${id}/explorer/another-workspace`)).toBe("#/app");
  });
});
