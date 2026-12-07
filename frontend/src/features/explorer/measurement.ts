import { Geodesic } from "geographiclib-geodesic";
import type { Point } from "./data";

export function measure(points: Point[], area: boolean) {
  if (area && points.length >= 3) {
    const polygon = Geodesic.WGS84.Polygon(false);
    for (const [longitude, latitude] of points) polygon.AddPoint(latitude, longitude);
    return Math.abs(polygon.Compute(false, true).area ?? 0);
  }
  return points.slice(1).reduce((sum, [longitude, latitude], index) => {
    const [previousLongitude, previousLatitude] = points[index];
    return sum + (Geodesic.WGS84.Inverse(previousLatitude, previousLongitude, latitude, longitude).s12 ?? 0);
  }, 0);
}

export function simplePolygon(points: Point[]) {
  if (points.length < 3 || points.some((p, i) => Math.abs(p[0] - points[(i + 1) % points.length][0]) >= 180)) return false;
  const angle = ([ax, ay]: Point, [bx, by]: Point, [cx, cy]: Point) => (bx - ax) * (cy - ay) - (by - ay) * (cx - ax);
  const overlaps = (a: Point, b: Point, c: Point, d: Point) =>
    [0, 1].every((axis) => Math.max(Math.min(a[axis], b[axis]), Math.min(c[axis], d[axis])) <=
      Math.min(Math.max(a[axis], b[axis]), Math.max(c[axis], d[axis])));
  return points.every((a, i) => points.every((c, j) => {
    if (j <= i + 1 || (i === 0 && j === points.length - 1)) return true;
    const b = points[i + 1], d = points[(j + 1) % points.length];
    return !overlaps(a, b, c, d) || angle(a, b, c) * angle(a, b, d) > 0 || angle(c, d, a) * angle(c, d, b) > 0;
  })) && measure(points, true) > 0;
}
