import { addProtocol, removeProtocol, Map, setWorkerUrl, ScaleControl, type GeoJSONSource } from "maplibre-gl";
import worker from "maplibre-gl/dist/maplibre-gl-worker.mjs?worker&url";
import { session } from "../account/store";
import { ApiError } from "../../services/api";
import { empty, type Layer, type LayerId } from "./data";
import "maplibre-gl/dist/maplibre-gl.css";

setWorkerUrl(worker);

export function createMap(container: HTMLElement, color: string, staticView = false) {
  const map = new Map({ container, style: { version: 8, sources: {}, layers: [
    { id: "neutral", type: "background", paint: { "background-color": color } },
  ] }, center: [0, 15], zoom: 1.4, minZoom: 0, maxZoom: 22, renderWorldCopies: false,
  attributionControl: false, interactive: !staticView, dragRotate: false, pitchWithRotate: false, maxPitch: 0,
  maxTileCacheSize: 24, fadeDuration: 0 });
  if (!staticView) map.addControl(new ScaleControl({ unit: "metric" }), "bottom-left");
  return map;
}

export function authorizeTiles(analysis: string, fail: (layer: LayerId) => void, deny: () => void) {
  const scheme = "fv-" + crypto.randomUUID();
  const lifetime = new AbortController();
  let active = 0;
  const queue: Array<() => void> = [];
  addProtocol(scheme, async ({ url }, caller) => {
    const signal = AbortSignal.any([caller.signal, lifetime.signal]);
    const route = new RegExp("^" + scheme + "://(vv|vh|water_mask|water_probability)/([0-9]+/[0-9]+/[0-9]+)\\.png$").exec(url);
    if (!route) throw Error("Invalid map tile");
    const [, layer, coordinate] = route;
    if (active >= 2) {
      if (queue.length >= 32) throw Error("Map tile queue is full");
      await new Promise<void>((resolve, reject) => {
        function resume() { signal.removeEventListener("abort", stop); resolve(); }
        function stop() { const index = queue.indexOf(resume); if (index >= 0) queue.splice(index, 1); reject(signal.reason); }
        signal.addEventListener("abort", stop, { once: true });
        queue.push(resume);
        if (signal.aborted) stop();
      });
    } else active++;
    try {
      signal.throwIfAborted();
      const request = () => session.authorized<Blob>(`analyses/${analysis}/raster-layers/${layer}/tiles/${coordinate}.png`, {
        headers: { Accept: "image/png" }, signal, cache: "no-store",
      });
      const tile = await request().catch(async (error: unknown) => {
        if (!(error instanceof ApiError) || ![429, 503].includes(error.status)) throw error;
        await new Promise((resolve) => setTimeout(resolve, 350));
        signal.throwIfAborted();
        return request();
      });
      const data = await tile.arrayBuffer();
      signal.throwIfAborted();
      return { data };
    } catch (error) {
      if (!signal.aborted) {
        if (error instanceof ApiError && [401, 403, 404].includes(error.status)) deny();
        else fail(layer as LayerId);
      }
      throw error;
    } finally {
      const next = queue.shift();
      if (next) next();
      else active--;
    }
  });
  return { scheme, release() { lifetime.abort(); removeProtocol(scheme); } };
}

export function syncRasters(map: Map, scheme: string, order: LayerId[], layers: Layer[],
  visible: Partial<Record<LayerId, boolean>>, opacity: Partial<Record<LayerId, number>>) {
  for (const id of order) {
    const layer = layers.find((item) => item.layer === id && item.state === "ready" && item.bounds);
    if (!layer || !visible[id]) {
      if (map.getLayer(id)) map.removeLayer(id);
      if (map.getSource(id)) map.removeSource(id);
      continue;
    }
    if (!map.getSource(id)) map.addSource(id, { type: "raster", tiles: [`${scheme}://${id}/{z}/{x}/{y}.png`],
      tileSize: 256, bounds: layer.bounds!, minzoom: layer.min_zoom, maxzoom: layer.max_zoom });
    if (!map.getLayer(id)) map.addLayer({ id, type: "raster", source: id, paint: { "raster-fade-duration": 0 } });
    map.setPaintProperty(id, "raster-opacity", opacity[id] ?? 1);
    map.setPaintProperty(id, "raster-resampling", id === "water_mask" ? "nearest" : "linear");
    map.moveLayer(id, map.getLayer("regions-fill") ? "regions-fill" : undefined);
  }
}

export function initOverlays(map: Map) {
  map.addSource("regions", { type: "geojson", data: empty, maxzoom: 18 });
  map.addLayer({ id: "regions-fill", type: "fill", source: "regions",
    paint: { "fill-color": ["case", ["boolean", ["feature-state", "selected"], false], "#fff19a", "#35dbdf"], "fill-opacity": .22 } });
  map.addLayer({ id: "regions-outline", type: "line", source: "regions", paint: { "line-color": "#35dbdf", "line-width": 2 } });
  map.addSource("drawing", { type: "geojson", data: empty });
  map.addLayer({ id: "drawing-fill", type: "fill", source: "drawing", paint: { "fill-color": "#ffe093", "fill-opacity": .24 } });
  map.addLayer({ id: "drawing-line", type: "line", source: "drawing", paint: { "line-color": "#ffe093", "line-width": 3 } });
  map.addLayer({ id: "drawing-point", type: "circle", source: "drawing",
    filter: ["==", "$type", "Point"], paint: { "circle-color": "#ffe093", "circle-radius": 5, "circle-stroke-color": "#233440", "circle-stroke-width": 1 } });
}

export const source = (map: Map, name: string) => map.getSource<GeoJSONSource>(name);
