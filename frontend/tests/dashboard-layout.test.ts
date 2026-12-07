import { expect, test } from "vitest";
import { moveWidget, readLayout, restoreLayout, widgets, writeLayout } from "../src/features/dashboard/layout";

test("restores defaults for corrupt or inaccessible storage", () => {
  const blocked = { getItem() { throw new Error("Storage blocked"); }, setItem() { throw new Error("Storage blocked"); } };
  expect(readLayout(blocked, "user", "workspace")).toEqual(widgets);
  expect(readLayout({ getItem: () => "not JSON" }, "user", "workspace")).toEqual(widgets);
  expect(() => writeLayout(blocked, "user", "workspace", ["recent"])).not.toThrow();
});

test("normalizes invalid, duplicated and outdated widget preferences", () => {
  expect(restoreLayout({ version: 2, visible: [] })).toEqual(widgets);
  expect(restoreLayout({ version: 1, visible: ["activity", "invalid", "activity", "recent"] })).toEqual(["activity", "recent"]);
  expect(restoreLayout({ version: 1, visible: [] })).toEqual([]);
});

test("reorders without mutating the current widget layout", () => {
  expect(moveWidget(widgets, "recent", -1)).toEqual(["recent", "processing", "activity", "science"]);
  expect(moveWidget(widgets, "processing", -1)).toEqual(widgets);
});

test("isolates preferences by account and by workspace", () => {
  const values = new Map<string, string>();
  const storage = { setItem: (key: string, value: string) => values.set(key, value), getItem: (key: string) => values.get(key) ?? null };
  writeLayout(storage, "user", "workspace", ["science"]);
  expect(readLayout(storage, "user", "workspace")).toEqual(["science"]);
  expect(readLayout(storage, "another-user", "workspace")).toEqual(widgets);
  expect(readLayout(storage, "user", "another-workspace")).toEqual(widgets);
});
