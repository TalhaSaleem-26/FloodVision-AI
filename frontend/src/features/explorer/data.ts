import { session } from "../account/store";
import type { Models } from "../account/session";
import type { FeatureCollection, MultiPolygon, Polygon } from "geojson";

export const names = { vv: "Sentinel-1 VV", vh: "Sentinel-1 VH", water_mask: "Surface-water mask", water_probability: "Water probability" };
export type Layer = Models["RasterView"];
export type LayerId = Layer["layer"];
export type Regions = FeatureCollection<Polygon | MultiPolygon, { region_id: number; area_km2?: number }>;
export type Point = [number, number];
export const empty: FeatureCollection = { type: "FeatureCollection", features: [] };

export async function loadRegions(id: string, artifact: Models["ArtifactView"], signal: AbortSignal): Promise<Regions> {
  const limit = 8 * 1024 * 1024;
  if (artifact.size_bytes > limit) throw Error("This vector exceeds the Explorer’s 8 MiB display limit.");
  const grant = await session.authorized<Models["ArtifactDownload"]>(`analyses/${id}/artifacts/${artifact.id}/download`, { signal });
  const url = new URL(grant.url);
  if (url.username || url.password || (url.protocol !== "https:" &&
    !(url.protocol === "http:" && ["localhost", "127.0.0.1", "[::1]"].includes(url.hostname)))) throw Error("Private storage endpoint unavailable.");
  const result = await fetch(url, { signal, credentials: "omit", redirect: "error", cache: "no-store", referrerPolicy: "no-referrer" });
  const reader = result.body?.getReader();
  if (!result.ok || !reader) throw Error("Vector download unavailable.");
  const data = new Uint8Array(artifact.size_bytes);
  let written = 0;
  try {
    for (;;) {
      const { value, done } = await reader.read();
      if (done) break;
      if (written + value.length > data.length) throw Error("Vector download exceeded its declared size.");
      data.set(value, written);
      written += value.length;
    }
  } finally {
    if (written !== data.length) await reader.cancel().catch(() => {});
    reader.releaseLock();
  }
  if (written !== data.length) throw Error("Incomplete vector download.");
  const digest = new Uint8Array(await crypto.subtle.digest("SHA-256", data));
  if (Array.from(digest, (byte) => byte.toString(16).padStart(2, "0")).join("") !== artifact.sha256)
    throw Error("Vector integrity check failed.");
  const vectors = JSON.parse(new TextDecoder().decode(data)) as Regions;
  if (vectors.type !== "FeatureCollection" || !Array.isArray(vectors.features) || vectors.features.length > 4000)
    throw Error("Vector collection is unsupported or exceeds 4,000 regions.");
  const seen = new Set<number>();
  let vertices = 0;
  for (const feature of vectors.features) {
    const geometry = feature?.geometry;
    if (!["Polygon", "MultiPolygon"].includes(geometry?.type) || !Number.isSafeInteger(feature.properties?.region_id)
      || seen.has(feature.properties.region_id)) throw Error("Invalid region geometry or identifier.");
    const polygons = geometry.type === "Polygon" ? [geometry.coordinates] : geometry.coordinates;
    for (const polygon of polygons) for (const ring of polygon) {
      vertices += ring.length;
      if (vertices > 250_000 || ring.length < 4 || !ring.every(validPoint)) throw Error("Unsupported vector coordinates or vertex count.");
    }
    seen.add(feature.properties.region_id);
    feature.id = feature.properties.region_id;
  }
  return vectors;
}

export function validPoint(p: unknown): p is Point {
  return Array.isArray(p) && p.length === 2 && p.every(Number.isFinite) && Math.abs(p[0]) <= 180 && Math.abs(p[1]) <= 90;
}
