export const activeStates = ["pending", "verifying", "pending_dispatch", "queued", "running"];
export const statuses = ["pending_dispatch", "queued", "running", "succeeded", "failed"];
export const label = (status: string) => status.replaceAll("_", " ");
export function validateFile(file: Pick<File, "name" | "size">) {
  if (!/^[^/\\:\x00-\x1f]+\.tiff?$/i.test(file.name) || file.name.trim() !== file.name || file.name.length > 120) return "Choose a .tif or .tiff file with a valid name (120 characters maximum).";
  if (!file.size || file.size > 128 * 1024 * 1024) return "Choose a nonempty GeoTIFF up to 128 MiB. The service may enforce a lower limit.";
}
export function scalar(summary: Record<string, unknown> | null, group: string, field: string) {
  const data = summary?.[group];
  return data && typeof data === "object" ? (data as Record<string, unknown>)[field] : undefined;
}
export function metric(value: unknown, unit: string) {
  return typeof value === "number" && Number.isFinite(value) && value >= 0
    ? new Intl.NumberFormat(undefined, { maximumFractionDigits: 3 }).format(value) + unit : "Unavailable";
}
