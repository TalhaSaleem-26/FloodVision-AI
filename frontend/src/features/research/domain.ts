import archive from "./evidence.v1.json";

export type EvidenceRow = Record<string, string | number | boolean | null>;
type Source = { path: string; sha256: string };
type Table = Source & { fields: string[]; rows: EvidenceRow[] };

export const evidence = archive;
export const tables: Record<keyof typeof archive.tables, Table> = archive.tables;
export const curves: Record<string, Table> = archive.curves;

export function print(value: EvidenceRow[string] | undefined, digits = 2) {
  return typeof value === "number" ? value.toLocaleString(undefined, { maximumFractionDigits: digits }) : "Unavailable";
}

export function percent(value: EvidenceRow[string]) {
  return typeof value === "number" ? (value * 100).toFixed(2) + "%" : "Unavailable";
}

export function publishedMetric(row: EvidenceRow | undefined, key: string) {
  return row?.[key] ?? null;
}
