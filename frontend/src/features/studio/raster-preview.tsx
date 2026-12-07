import { useEffect, useMemo, useState } from "react";
import { session } from "../account/store";
import type { Models } from "../account/session";
import { ApiError } from "../../services/api";
import "./raster-preview.css";

const layers = { vv: "SAR VV", vh: "SAR VH", water_mask: "Surface-water mask", water_probability: "Water probability" };
type LayerId = keyof typeof layers;
type Layer = Models["RasterView"];

function grid(layer?: Layer) {
  if (!layer?.bounds) return undefined;
  const [west, south, east, north] = layer.bounds;
  const x = (lon: number) => (lon + 180) / 360;
  const y = (lat: number) => {
    const phi = Math.max(-85.05112878, Math.min(85.05112878, lat)) * Math.PI / 180;
    return (1 - Math.asinh(Math.tan(phi)) / Math.PI) / 2;
  };
  const [left, top, right, bottom] = [x(west), y(north), x(east), y(south)];
  const span = Math.max(right - left, bottom - top);
  if (!(span > 0)) return undefined;
  const z = Math.max(layer.min_zoom, Math.min(layer.max_zoom, Math.floor(Math.log2(1 / span))));
  const scale = 2 ** z;
  const clip = (value: number) => Math.min(scale - 1, Math.max(0, value));
  const x0 = clip(Math.floor(left * scale)), x1 = clip(Math.ceil(right * scale) - 1);
  const y0 = clip(Math.floor(top * scale)), y1 = clip(Math.ceil(bottom * scale) - 1);
  const coordinates: string[] = [];
  for (let row = y0; row <= y1; row++) {
    for (let column = x0; column <= x1; column++) coordinates.push(`${z}/${column}/${row}.png`);
  }
  return { z, columns: x1 - x0 + 1, coordinates };
}

export default function RasterPreview({ id, canGenerate }: { id: string; canGenerate: boolean }) {
  const [items, setItems] = useState<Layer[]>();
  const [selected, select] = useState<LayerId>("water_mask");
  const [images, setImages] = useState<string[]>();
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [refresh, setRefresh] = useState(0);
  const base = `analyses/${id}/raster-layers`;
  const layer = items?.find((item) => item.layer === selected);
  const layout = useMemo(() => layer?.state === "ready" ? grid(layer) : undefined, [layer]);
  useEffect(() => {
    const operation = new AbortController();
    let timer: ReturnType<typeof setTimeout>;
    async function poll() {
      try {
        const manifest = await session.authorized<Layer[]>(base, { signal: operation.signal, cache: "no-store" });
        if (operation.signal.aborted) return;
        setItems((previous) => JSON.stringify(previous) === JSON.stringify(manifest) ? previous : manifest);
        timer = setTimeout(poll, manifest.some((layer) => layer.state === "pending") ? 2000 : 10000);
      } catch (problem) {
        if (operation.signal.aborted) return;
        setItems(undefined);
        setError("Raster layers are currently unavailable.");
        if (!(problem instanceof ApiError && [401, 403, 404].includes(problem.status))) {
          timer = setTimeout(poll, 10000);
        }
      }
    }
    void poll();
    return () => { operation.abort(); clearTimeout(timer); };
  }, [base, refresh]);
  useEffect(() => {
    setImages(undefined);
    if (!layout) return;
    const operation = new AbortController();
    const owned: string[] = [];
    async function loadTiles() {
      try {
        for (const tile of layout!.coordinates) {
          const image = await session.authorized<Blob>(`${base}/${selected}/tiles/${tile}`, {
            headers: { Accept: "image/png" }, signal: operation.signal, cache: "no-store",
          });
          if (operation.signal.aborted) return;
          owned.push(URL.createObjectURL(image));
        }
        setImages(owned);
      } catch {
        if (!operation.signal.aborted) setError("Raster tiles could not be loaded. Refresh the preview to try again.");
      }
    }
    void loadTiles();
    return () => { operation.abort(); owned.forEach((url) => URL.revokeObjectURL(url)); };
  }, [base, selected, layout, refresh]);
  useEffect(() => {
    if (!busy) return;
    const operation = new AbortController();
    session.authorized<Layer>(`${base}/${selected}`, { method: "POST", signal: operation.signal })
      .then(() => { if (!operation.signal.aborted) setRefresh((value) => value + 1); })
      .catch((problem: unknown) => {
        if (!operation.signal.aborted) setError(problem instanceof ApiError ? problem.detail.message : "Layer preparation could not start.");
      }).finally(() => { if (!operation.signal.aborted) setBusy(false); });
    return () => operation.abort();
  }, [base, selected, busy]);
  return <section className="studio-panel raster-preview">
    <header><p className="raster-eyebrow">Earth observation · Raster delivery</p><h2>Imagery preview</h2></header>
    <div className="raster-tabs" role="group" aria-label="Raster layers">
      {(Object.keys(layers) as LayerId[]).map((key) => <button key={key} type="button"
        aria-pressed={selected === key} disabled={busy}
        onClick={() => { if (selected !== key) { setImages(undefined); setError(""); select(key); } }}>{layers[key]}</button>)}
    </div>
    <figure className="raster-frame">
      {images && layout ? <div className="raster-tiles" style={{ gridTemplateColumns: `repeat(${layout.columns}, minmax(0, 1fr))` }}>
        {images.map((url, index) => <img key={url} src={url} alt={index === 0 ? `${layers[selected]} georeferenced preview` : ""} />)}
      </div> : <p role="status">{busy || layer?.state === "pending" ? "Preparing georeferenced imagery…"
        : layer?.state === "ready" ? (layout ? "Loading aligned raster tiles…" : "This extent is outside the preview grid.")
          : layer?.state === "failed" ? "Layer preparation failed." : layer?.state === "unavailable"
            ? "This analysis has no source for the selected layer." : layer ? "This layer is ready to prepare."
              : error ? "Preview unavailable." : "Checking layer availability…"}</p>}
      {layer && <figcaption><span className={`raster-key raster-key--${selected}`} aria-hidden="true" />{layer.legend}</figcaption>}
    </figure>
    {layer?.bounds && <p className="raster-coordinates">W / S / E / N · {layer.bounds.map((value) => value.toFixed(5) + "°").join(" · ")}</p>}
    {layout && <p className="raster-coordinates">Web Mercator · XYZ zoom {layout.z}</p>}
    {error && <p role="alert">{error} <button onClick={() => { setError(""); setRefresh((value) => value + 1); }}>Refresh preview</button></p>}
    {canGenerate && (layer?.state === "failed" || layer?.state === "not_requested") &&
      <button className="raster-prepare" disabled={busy} onClick={() => setBusy(true)}>{layer.state === "failed" ? "Retry preparation" : "Prepare layer"}</button>}
  </section>;
}
