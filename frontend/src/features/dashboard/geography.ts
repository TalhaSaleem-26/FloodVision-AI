type Bounds = [number, number, number, number];

export function geographicBounds(crs: string, bounds: Bounds): Bounds | null {
  if (!bounds.every(Number.isFinite) || bounds[0] >= bounds[2] || bounds[1] >= bounds[3]) return null;
  let result = bounds;
  if (crs === "EPSG:3857") {
    const radians = 180 / Math.PI;
    const lon = (x: number) => x / 6378137 * radians;
    const lat = (y: number) => Math.atan(Math.sinh(y / 6378137)) * radians;
    result = [lon(bounds[0]), lat(bounds[1]), lon(bounds[2]), lat(bounds[3])];
  } else if (crs !== "EPSG:4326") return null;
  return result[0] >= -180 && result[2] <= 180 && result[1] >= -90 && result[3] <= 90 ? result : null;
}

export function estimatedArea(summary: Record<string, unknown> | null) {
  const area = summary?.area_analytics;
  const value = area && typeof area === "object" && "water_area_km2" in area ? area.water_area_km2 : null;
  return typeof value === "number" && Number.isFinite(value) && value >= 0 ? value : null;
}
