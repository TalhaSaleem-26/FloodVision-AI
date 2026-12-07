import { CopilotLink } from "../copilot/context";
import { useCallback, useEffect, useRef, useState } from "react";
import type { Map } from "maplibre-gl";
import type { Feature, Geometry } from "geojson";
import { ApiError } from "../../services/api";
import { canSubmitAnalysis, session, type Workspace } from "../account/store";
import type { Models } from "../account/session";
import { geographicBounds } from "../dashboard/geography";
import { empty, loadRegions, names, validPoint, type Layer, type LayerId, type Point, type Regions } from "./data";
import { authorizeTiles, createMap, initOverlays, source, syncRasters } from "./map";
import { measure, simplePolygon } from "./measurement";
import { GeographicLocator } from "../../components/geographic-locator";
import "../../styles/workspace.css";
import "./explorer.css";
import { PixelInspector } from "./pixel-inspector";

type Tool = "inspect" | "point" | "rectangle" | "polygon" | "distance";
const ids = Object.keys(names) as LayerId[];
const denied = (error: unknown) => error instanceof ApiError && [401, 403, 404].includes(error.status);
const format = (point: Point) => point.map((value) => value.toFixed(6)).join(", ");
const initialView = { center: [0, 15] as Point, zoom: 1.4 };

function fallbackTile(bounds: NonNullable<Layer["bounds"]>) {
  const [west, south, east, north] = bounds;
  const y = (lat: number) => (1 - Math.asinh(Math.tan(Math.max(-85.05, Math.min(85.05, lat)) * Math.PI / 180)) / Math.PI) / 2;
  const span = Math.max((east - west) / 360, y(south) - y(north));
  const z = Math.max(0, Math.min(20, Math.floor(Math.log2(1 / span))));
  const n = 2 ** z;
  return `${z}/${Math.min(n - 1, Math.floor((west + east + 360) / 720 * n))}/${Math.min(n - 1, Math.floor(y((north + south) / 2) * n))}.png`;
}

export default function Explorer({ workspace, id }: { workspace: Workspace; id?: string }) {
  const [analyses, setAnalyses] = useState<Models["AnalysisListItem"][]>([]);
  const [record, setRecord] = useState<Models["AnalysisView"]>();
  const [layers, setLayers] = useState<Layer[]>([]);
  const [notice, setNotice] = useState("");
  const [lost, setLost] = useState(false);
  const loseAccess = useCallback(() => setLost(true), []);
  const [revision, refresh] = useState(0);
  const [order, setOrder] = useState(ids);
  const [visible, setVisible] = useState<Partial<Record<LayerId, boolean>>>({ vv: true, water_mask: true });
  const [opacity, setOpacity] = useState<Partial<Record<LayerId, number>>>({ water_mask: .56 });
  const [layerError, setLayerError] = useState<Partial<Record<LayerId, boolean>>>({});
  const [busy, setBusy] = useState<LayerId>();
  const [geometry, setGeometry] = useState<"original" | "simplified" | "off">("off");
  const [regions, setRegions] = useState<Regions>();
  const [vectorNotice, setVectorNotice] = useState("");
  const [selected, select] = useState<number>();
  const [point, setPoint] = useState<Point>();
  const [cursor, setCursor] = useState<Point>();
  const [tool, setTool] = useState<Tool>("inspect");
  const [vertices, setVertices] = useState<Point[]>([]);
  const [entry, setEntry] = useState("");
  const [compare, setCompare] = useState<LayerId | "">("");
  const [divider, setDivider] = useState(48);
  const [fallback, setFallback] = useState(false);
  const [fallbackImage, setFallbackImage] = useState("");
  const [ready, setReady] = useState(false);
  const root = useRef<HTMLElement>(null);
  const main = useRef<HTMLDivElement>(null);
  const side = useRef<HTMLDivElement>(null);
  const map = useRef<Map | undefined>(undefined);
  const protocol = useRef<string | undefined>(undefined);
  const action = useRef<AbortController | undefined>(undefined);
  const base = "analyses/" + id;
  const selectable = layers.filter((layer) => layer.state === "ready" && layer.bounds);
  const selectedLayer = selectable.find((layer) => visible[layer.layer]) ?? selectable[0];
  const meta = record?.result_summary?.geospatial_metadata as { crs?: string; bounds?: Record<string, number> } | undefined;
  const bounds = selectedLayer?.bounds ?? (meta?.crs && meta.bounds
    ? geographicBounds(meta.crs, [meta.bounds.left, meta.bounds.bottom, meta.bounds.right, meta.bounds.top]) : null);
  const region = regions?.features.find((feature) => feature.id === selected);
  const rectangle = tool === "rectangle" && vertices.length === 2
    ? [vertices[0], [vertices[1][0], vertices[0][1]], vertices[1], [vertices[0][0], vertices[1][1]]] as Point[] : vertices;
  const area = tool === "polygon" || tool === "rectangle";
  const validArea = area && simplePolygon(rectangle);

  useEffect(() => {
    const controller = new AbortController();
    void session.authorized<Models["AnalysisPage"]>(`analyses?workspace_id=${workspace.id}&limit=25`, { signal: controller.signal })
      .then((page) => { if (!controller.signal.aborted) setAnalyses(page.items.filter((item) => item.workspace_id === workspace.id)); })
      .catch(() => { if (!controller.signal.aborted) setNotice("Analysis list unavailable. Refresh to retry."); });
    return () => controller.abort();
  }, [workspace.id, revision]);

  useEffect(() => {
    if (!id || lost) return;
    const controller = new AbortController();
    let timer: ReturnType<typeof setTimeout>;
    async function poll() {
      try {
        const analysis = await session.authorized<Models["AnalysisView"]>(base, { signal: controller.signal });
        if (controller.signal.aborted) return;
        if (analysis.workspace_id !== workspace.id) { setLost(true); return; }
        const manifest = await session.authorized<Layer[]>(base + "/raster-layers", { signal: controller.signal });
        if (controller.signal.aborted) return;
        setRecord(analysis);
        setLayers((previous) => JSON.stringify(previous) === JSON.stringify(manifest) ? previous : manifest);
        setNotice("");
        timer = setTimeout(poll, manifest.some(({ state }) => state === "pending") ? 2000 : 8000);
      } catch (error) {
        if (controller.signal.aborted) return;
        if (denied(error)) setLost(true);
        else { setNotice("Analysis data is temporarily unavailable."); timer = setTimeout(poll, 8000); }
      }
    }
    void poll();
    return () => { controller.abort(); clearTimeout(timer); };
  }, [id, base, workspace.id, revision, lost]);

  useEffect(() => {
    if (!id || !main.current || lost || fallback) return;
    let instance: Map;
    try { instance = createMap(main.current, "#132735"); }
    catch { setFallback(true); return; }
    map.current = instance;
    const tiles = authorizeTiles(id, (layer) => setLayerError((errors) => ({ ...errors, [layer]: true })), () => setLost(true));
    protocol.current = tiles.scheme;
    instance.on("load", () => { initOverlays(instance); setReady(true); });
    instance.on("webglcontextlost", () => setFallback(true));
    const resize = new ResizeObserver(() => instance.resize());
    resize.observe(main.current);
    return () => {
      resize.disconnect();
      tiles.release();
      instance.remove();
      map.current = undefined;
      protocol.current = undefined;
      setReady(false);
    };
  }, [id, fallback, lost, revision]);

  useEffect(() => {
    if (!ready || !map.current || !side.current || !compare || lost) return;
    const primary = map.current;
    let secondary: Map;
    try { secondary = createMap(side.current, "#132735", true); }
    catch { setCompare(""); return; }
    const follow = () => secondary.jumpTo({ center: primary.getCenter(), zoom: primary.getZoom(), bearing: primary.getBearing() });
    const resize = new ResizeObserver(() => secondary.resize());
    resize.observe(side.current);
    primary.on("move", follow);
    secondary.on("load", () => { follow(); syncRasters(secondary, protocol.current!, [compare], layers, { [compare]: true }, {}); });
    return () => { resize.disconnect(); primary.off("move", follow); secondary.remove(); };
  }, [ready, compare, layers, lost, revision]);

  useEffect(() => {
    if (ready && map.current && protocol.current) syncRasters(map.current, protocol.current, order, layers, visible, opacity);
  }, [ready, order, layers, visible, opacity]);

  const fit = () => { if (bounds) map.current?.fitBounds([[bounds[0], bounds[1]], [bounds[2], bounds[3]]], { padding: 36, maxZoom: 18, duration: 0 }); };
  const initialFit = useRef(false);
  useEffect(() => {
    if (!ready || !bounds || initialFit.current) return;
    initialFit.current = true;
    map.current?.fitBounds([[bounds[0], bounds[1]], [bounds[2], bounds[3]]], { padding: 36, maxZoom: 18, duration: 0 });
  }, [ready, bounds]);

  useEffect(() => {
    if (!id || lost || geometry === "off" || record?.status !== "succeeded") return;
    const controller = new AbortController();
    void (async () => {
      try {
        const artifacts = await session.authorized<Models["ArtifactView"][]>(base + "/artifacts", { signal: controller.signal });
        const artifact = artifacts.find((item) => item.kind === "water_regions_" + geometry);
        if (!artifact) { if (!controller.signal.aborted) setVectorNotice("This vector output is unavailable."); return; }
        const data = await loadRegions(id, artifact, controller.signal);
        await session.authorized<Layer[]>(base + "/raster-layers", { signal: controller.signal });
        if (!controller.signal.aborted) { setRegions(data); setVectorNotice(data.features.length ? "" : "No regions in this output."); }
      } catch (error) {
        if (controller.signal.aborted) return;
        if (denied(error)) setLost(true);
        else setVectorNotice(error instanceof Error ? error.message : "Regions unavailable.");
      }
    })();
    return () => controller.abort();
  }, [id, base, geometry, lost, record?.status, revision]);

  useEffect(() => {
    if (!fallback || !selectedLayer?.bounds || lost) return;
    const controller = new AbortController();
    let url = "";
    const tile = fallbackTile(selectedLayer.bounds);
    void session.authorized<Blob>(`${base}/raster-layers/${selectedLayer.layer}/tiles/${tile}`, {
      signal: controller.signal, headers: { Accept: "image/png" }, cache: "no-store",
    }).then((blob) => {
      if (!controller.signal.aborted) { url = URL.createObjectURL(blob); setFallbackImage(url); }
    }).catch((error) => { if (!controller.signal.aborted) { if (denied(error)) setLost(true); else setNotice("Fallback tile unavailable."); } });
    return () => { controller.abort(); if (url) URL.revokeObjectURL(url); setFallbackImage(""); };
  }, [base, selectedLayer, fallback, lost, revision]);

  useEffect(() => {
    if (ready && map.current) source(map.current, "regions")?.setData(regions ?? empty);
  }, [ready, regions]);
  useEffect(() => {
    const instance = map.current;
    if (!ready || !instance) return;
    if (selected !== undefined) instance.setFeatureState({ source: "regions", id: selected }, { selected: true });
    return () => { if (selected !== undefined && instance.getSource("regions")) instance.removeFeatureState({ source: "regions", id: selected }); };
  }, [ready, selected, regions]);

  function addVertex(value: Point) {
    setPoint(value);
    if (tool === "inspect") return;
    setVertices((points) => {
      if (tool === "point" || (tool === "rectangle" && points.length === 2)) return [value];
      return points.length < 64 && !points.some((p) => p[0] === value[0] && p[1] === value[1]) ? [...points, value] : points;
    });
  }
  const currentTool = useRef({ addVertex, tool });
  currentTool.current = { addVertex, tool };
  useEffect(() => {
    const instance = map.current;
    if (!ready || !instance) return;
    instance.on("mousemove", ({ lngLat }) => setCursor([lngLat.lng, lngLat.lat]));
    instance.on("click", ({ lngLat, point }) => {
      const coord: Point = [lngLat.wrap().lng, lngLat.lat];
      currentTool.current.addVertex(coord);
      if (currentTool.current.tool === "inspect") {
        const feature = instance.queryRenderedFeatures(point, { layers: ["regions-fill"] })[0];
        select(typeof feature?.id === "number" ? feature.id : undefined);
      }
    });
  }, [ready]);
  useEffect(() => {
    if (!ready || !map.current) return;
    const features: Feature<Geometry>[] = vertices.map((coordinates) => ({ type: "Feature", properties: {}, geometry: { type: "Point", coordinates } }));
    if (validArea) features.push({ type: "Feature", properties: {}, geometry: { type: "Polygon", coordinates: [[...rectangle, rectangle[0]]] } });
    else if (vertices.length > 1) features.push({ type: "Feature", properties: {}, geometry: { type: "LineString", coordinates: vertices } });
    source(map.current, "drawing")?.setData({ type: "FeatureCollection", features });
  });
  useEffect(() => () => action.current?.abort(), [id, lost]);

  async function prepare(layer: LayerId) {
    action.current?.abort();
    const controller = new AbortController();
    action.current = controller;
    setBusy(layer);
    try {
      const item = await session.authorized<Layer>(base + "/raster-layers/" + layer, { method: "POST", signal: controller.signal });
      if (!controller.signal.aborted) {
        setLayers((previous) => previous.map((old) => old.layer === layer ? item : old));
        setVisible((previous) => ({ ...previous, [layer]: true }));
      }
    } catch (error) {
      if (!controller.signal.aborted) setNotice(error instanceof ApiError ? error.detail.message : "Preparation unavailable.");
    } finally { if (!controller.signal.aborted) setBusy(undefined); }
  }
  function move(layer: LayerId, offset: number) {
    const next = [...order];
    const index = next.indexOf(layer);
    [next[index], next[index + offset]] = [next[index + offset], next[index]];
    setOrder(next);
  }

  return <section className="gis explorer-page" ref={root}>
    <header className="gis-header"><div><p>Earth observation / {workspace.name}</p><h1>GIS Explorer</h1></div>
      <label>Analysis<select value={id ?? ""} onChange={(event) => { location.hash = `#/app/${workspace.id}/explorer` + (event.target.value ? "/" + event.target.value : ""); }}>
        <option value="">Select an analysis</option>
        {id && !analyses.some((item) => item.id === id) && <option value={id}>Selected analysis</option>}
        {analyses.map((item) => <option value={item.id} key={item.id}>{item.source_filename ?? item.id} · {item.status}</option>)}
      </select></label></header>
    {notice && <p className="explorer-notice" role="alert">{notice} <button onClick={() => { setLayerError({}); refresh(revision + 1); }}>Refresh</button></p>}
    {lost ? <p role="alert">Analysis access is no longer available. Choose another analysis.</p> : !id ? <p className="gis-empty">Select a workspace analysis to inspect its imagery, water regions, and source extent.</p> :
    <div className="gis-workstation">
      <details open className="gis-panel gis-layers"><summary>Layers</summary>
        <p>Neutral basemap · WGS 84 coordinates</p>
        {order.map((layer, index) => {
          const item = layers.find((candidate) => candidate.layer === layer);
          return <section className="gis-layer" key={layer}>
            <label><input type="checkbox" checked={!!visible[layer]} disabled={item?.state !== "ready"} onChange={(event) => setVisible({ ...visible, [layer]: event.target.checked })} /> {names[layer]}</label>
            <small>{layerError[layer] ? "Tile unavailable" : item?.state.replace("_", " ") ?? "Loading layer status"}</small>
            {item?.state === "ready" && <><label>Opacity<input aria-label={names[layer] + " opacity"} type="range" min="0" max="1" step=".05" value={opacity[layer] ?? 1} onChange={(event) => setOpacity({ ...opacity, [layer]: Number(event.target.value) })} /></label>
              <div className="gis-layer-order"><button aria-label={`Move ${names[layer]} lower`} disabled={index === 0} onClick={() => move(layer, -1)}>↓</button>
                <button aria-label={`Move ${names[layer]} higher`} disabled={index === order.length - 1} onClick={() => move(layer, 1)}>↑</button>
                {layerError[layer] && <button onClick={() => { setLayerError({}); refresh(revision + 1); }}>Retry tiles</button>}</div></>}
            {item && canSubmitAnalysis(workspace.current_member_role) && ["failed", "not_requested"].includes(item.state) &&
              <button onClick={() => void prepare(layer)} disabled={!!busy}>{item.state === "failed" ? "Retry layer" : "Prepare layer"}</button>}
          </section>;
        })}
        <label>Water regions<select value={geometry} onChange={(event) => {
          setRegions(undefined); select(undefined); setVectorNotice("Loading regions…");
          const value = event.target.value as typeof geometry;
          setGeometry(value); if (value === "off") setVectorNotice("");
        }}><option value="off">Off</option><option value="original">Original geometry</option><option value="simplified">Simplified geometry</option></select></label>
        {vectorNotice && <p role="status">{vectorNotice}</p>}
      </details>
      <div className="gis-map-area">
        <div className="gis-toolbar" role="group" aria-label="Map controls">
          <button onClick={() => map.current?.zoomIn({ duration: 0 })} disabled={!ready} aria-label="Zoom in">+</button>
          <button onClick={() => map.current?.zoomOut({ duration: 0 })} disabled={!ready} aria-label="Zoom out">−</button>
          <button onClick={fit} disabled={!ready || !bounds}>Fit extent</button>
          <button onClick={() => map.current?.jumpTo(initialView)} disabled={!ready}>Reset view</button>
          <button onClick={() => { if (document.fullscreenElement) void document.exitFullscreen().catch(() => setNotice("Fullscreen unavailable.")); else void root.current?.requestFullscreen().catch(() => setNotice("Fullscreen unavailable.")); }}>Fullscreen</button>
        </div>
        <div className="gis-canvas">
          {!fallback && <div className="gis-map" ref={main} aria-label="Interactive analysis map" />}
          {compare && ready && !fallback && <div ref={side} className="gis-map gis-compare" style={{ clipPath: `inset(0 ${100 - divider}% 0 0)` }} />}
          {compare && ready && !fallback && <div aria-hidden="true" className="gis-divider" style={{ left: divider + "%" }}
            onPointerDown={event => event.currentTarget.setPointerCapture(event.pointerId)}
            onPointerMove={event => {
              if (!event.currentTarget.hasPointerCapture(event.pointerId)) return;
              const canvas = event.currentTarget.parentElement!.getBoundingClientRect();
              setDivider(Math.max(5, Math.min(95, Math.round(100 * (event.clientX - canvas.left) / canvas.width))));
            }} />}
          {fallback && <div className="gis-fallback"><p>WebGL unavailable. Static coverage tile.</p>{fallbackImage && <img src={fallbackImage} alt="Authorized raster tile from the selected analysis" />}</div>}
          {!ready && !fallback && <p className="gis-map-status" role="status">Initializing map…</p>}
          {ready && !selectable.length && <p className="gis-map-status" role="status">No ready raster layers. Inspect layer availability.</p>}
        </div>
        <footer className="gis-map-footer"><span>{cursor ? format(cursor) : "Longitude, latitude"}</span>
          {cursor && <button onClick={() => void navigator.clipboard.writeText(format(cursor)).catch(() => setNotice("Clipboard unavailable."))}>Copy coordinates</button>}
          <label>Swipe layer<select value={compare} disabled={!ready} onChange={(event) => setCompare(event.target.value as typeof compare)}><option value="">Off</option>{selectable.map((item) => <option value={item.layer} key={item.layer}>{names[item.layer]}</option>)}</select></label>
          {compare && <label>Divider<input type="range" min="5" max="95" value={divider} onChange={(event) => setDivider(Number(event.target.value))} /></label>}
        </footer>
      </div>
      <details open className="gis-panel gis-inspection"><summary>Scientific inspection</summary>
        {bounds && <GeographicLocator bounds={bounds} />}
        <dl><dt>Source CRS</dt><dd>{meta?.crs ?? "Unavailable"}</dd><dt>W / S / E / N</dt><dd>{bounds?.map((value) => value.toFixed(5)).join(" · ") ?? "Unavailable"}</dd><dt>Model threshold</dt><dd>0.5</dd></dl>
        {layers.filter((layer) => visible[layer.layer] && layer.state === "ready").map((layer) =>
          <p className="gis-legend" key={layer.layer}><span data-layer={layer.layer} /><strong>{names[layer.layer]}</strong><br />{layer.legend}</p>)}
        <p>{point ? format(point) : "Select a location to inspect."} {point && bounds && (point[0] < bounds[0] || point[0] > bounds[2] || point[1] < bounds[1] || point[1] > bounds[3]) ? "· Outside source extent." : ""}</p>
        {id && <CopilotLink workspace={workspace.id} context={{ analysis_id: id, gis: true,
          ...(region && geometry !== "off" ? { region_id: region.properties.region_id, region_geometry: geometry } : {}),
          ...(point && tool === "inspect" ? { layer: "water_mask", longitude: point[0], latitude: point[1] } : {}) }}
          label={point && tool === "inspect" ? "Interpret selected pixel" : region ? "Explain selected region" : "Explain GIS layers"} />}
        {point && id && tool === "inspect" && <PixelInspector key={format(point)} id={id} point={point} onDenied={loseAccess} />}
        {!!regions?.features.length && <label>Region<select value={selected ?? ""} onChange={(event) => select(event.target.value ? Number(event.target.value) : undefined)}>
          <option value="">Select a region</option>{regions.features.map((feature) => <option key={feature.id} value={feature.id}>Region {feature.id}</option>)}</select></label>}
        {region && <p>Region {region.id} · canonical area {Number.isFinite(region.properties.area_km2) ? `${region.properties.area_km2} km²` : "unavailable"}</p>}
        <h2>Measure an area of interest</h2>
        <label>Map tool<select value={tool} onChange={(event) => { setTool(event.target.value as Tool); setVertices([]); }}>
          <option value="inspect">Inspect</option><option value="point">Point</option><option value="rectangle">Rectangle</option><option value="polygon">Polygon</option><option value="distance">Distance</option></select></label>
        {(tool !== "inspect" || id) && <>
          <label>Longitude, latitude<input value={entry} placeholder="0.02, 0.03" onChange={(event) => setEntry(event.target.value)} /></label>
          <button onClick={() => {
            const parts = entry.split(",");
            const value = parts.map(Number);
            if (parts.every((part) => part.trim()) && validPoint(value)) { addVertex(value); setEntry(""); }
            else setNotice("Enter a valid longitude and latitude.");
          }}>{tool === "inspect" ? "Sample coordinate" : "Add coordinate"}</button>
          {tool !== "inspect" && <>
          <p role="status">{vertices.length} of 64 vertices {validArea ? `· Drawn area ${(measure(rectangle, true) / 1_000_000).toFixed(3)} km²`
            : area && rectangle.length >= 3 ? "· Invalid polygon" : tool === "distance" ? `· ${(measure(vertices, false) / 1000).toFixed(3)} km` : ""}</p>
          <button onClick={() => setVertices([])}>Clear drawing</button>
          <button disabled={!vertices.length} onClick={() => void navigator.clipboard.writeText(JSON.stringify({ crs: "EPSG:4326", coordinates: rectangle })).catch(() => setNotice("Clipboard unavailable."))}>Copy drawing coordinates</button>
          </>}
        </>}
      </details>
    </div>}
  </section>;
}
