export const widgets = ["processing", "recent", "activity", "science"] as const;
export type Widget = typeof widgets[number];

export function restoreLayout(value: unknown): Widget[] {
  if (typeof value !== "object" || value === null || !("version" in value) ||
      value.version !== 1 || !("visible" in value) || !Array.isArray(value.visible)) {
    return [...widgets];
  }
  const visible: unknown[] = value.visible;
  return [...new Set(visible.filter((widget): widget is Widget => widgets.some((known) => known === widget)))];
}

export function moveWidget(layout: readonly Widget[], widget: Widget, direction: -1 | 1): Widget[] {
  const result = [...layout];
  const index = result.indexOf(widget);
  const next = index + direction;
  if (index >= 0 && next >= 0 && next < result.length) {
    [result[index], result[next]] = [result[next], result[index]];
  }
  return result;
}

function key(account: string, workspace: string) {
  return "floodvision.dashboard." + JSON.stringify([account, workspace]);
}

export function readLayout(storage: Pick<Storage, "getItem">, account: string, workspace: string): Widget[] {
  try { return restoreLayout(JSON.parse(storage.getItem(key(account, workspace)) ?? "null")); }
  catch { return [...widgets]; }
}

export function writeLayout(storage: Pick<Storage, "setItem">, account: string, workspace: string, visible: Widget[]) {
  try { storage.setItem(key(account, workspace), JSON.stringify({ version: 1, visible })); }
  catch { /* The current layout can still be used in memory. */ }
}
