import "./geographic-locator.css";

/** The bundled Blue Marble texture uses an equirectangular world grid. */
export function GeographicLocator({ bounds }: { bounds: readonly number[] }) {
  const [west, south, east, north] = bounds;
  const longitude = (east + west) / 2, latitude = (north + south) / 2;
  return <figure className="geographic-locator">
    <div><img src="/earth-surface-640.webp" loading="lazy" alt="" width="640" height="320" />
      <span aria-hidden="true" style={{left: (longitude + 180) / 360 * 100 + "%", top: (90 - latitude) / 180 * 100 + "%"}} /></div>
    <figcaption>Extent center · {Math.abs(latitude).toFixed(3)}° {latitude < 0 ? "S" : "N"}, {Math.abs(longitude).toFixed(3)}° {longitude < 0 ? "W" : "E"}<small>World reference · NASA Blue Marble</small></figcaption>
  </figure>;
}
