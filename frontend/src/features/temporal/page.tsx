import { CopilotLink } from "../copilot/context";
import { useEffect, useRef, useState, type FormEvent } from "react";
import type { Models } from "../account/session";
import { session, type Workspace } from "../account/store";
import { ApiError } from "../../services/api";
import "../../styles/workspace.css";
import "./temporal.css";

const captions: Record<string, [string, string]> = {
  persistent_non_water: ["Persistent non-water", "#223344"],
  newly_predicted_water: ["Newly predicted water", "#39dac8"],
  receding_predicted_water: ["Receding predicted water", "#fba662"],
  persistent_predicted_water: ["Persistent predicted water", "#5991f6"],
  invalid: ["Invalid or non-comparable", "#5f5d6c"],
  comparable_valid: ["Comparable valid area", ""],
  net_predicted_water_change: ["Net predicted water-area change", ""],
};
const names = ["before", "after"] as const;
type Result = Models["TemporalView"];
const number = (value: number) => value.toLocaleString(undefined, { maximumFractionDigits: 3 });
const bitmap = (value: string | undefined) => value ? "data:image/png;base64," + value : undefined;

function download(blob: Blob, name: string) {
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = name;
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

function ComparisonMaps({ result }: { result: Result }) {
  const [mode, setMode] = useState("side");
  const [split, setSplit] = useState(50);
  const [pixels, setPixels] = useState({ column: 1, row: 1 });
  const [layer, setLayer] = useState("cropland");
  const [visible, setVisible] = useState(true);
  const bounds = result.bounds;
  if (!bounds) return null;
  const [west, south, east, north] = bounds;
  const width = result.width ?? 1;
  const height = result.height ?? 1;
  const footprint = result.exposure?.footprint_windows[layer];
  const validPoint = Number.isInteger(pixels.column) && Number.isInteger(pixels.row)
    && pixels.column >= 1 && pixels.column <= width && pixels.row >= 1 && pixels.row <= height;
  const transform = {
    left: ((pixels.column - 0.5) / width * 100) + "%",
    top: ((pixels.row - 0.5) / height * 100) + "%",
  };
  const pictures = (name: "before" | "after" | "change", clip?: string) =>
    <img src={bitmap(result.previews?.[name])} alt={name === "change" ? "Predicted surface-water change classes" : name + " predicted surface water"}
      style={{ clipPath: clip }} />;
  const marker = validPoint && <span className="temporal-marker" style={transform} aria-hidden="true" />;
  return <section className="gis-panel temporal-panel">
    <h2>Comparison maps</h2>
    <div className="temporal-controls">
      <label>Display<select aria-label="Display" value={mode} onChange={(event) => setMode(event.target.value)}>
        <option value="side">Side by side</option><option value="swipe">Swipe</option><option value="change">Change classes</option>
        {result.exposure && <option value="exposure">Synthetic exposure layers</option>}
      </select></label>
      {mode === "swipe" && <label>Before image coverage<input type="range" min="0" max="100" value={split}
        onChange={(event) => setSplit(Number(event.target.value))} /></label>}
      {mode === "exposure" && result.exposure && <>
        <label>Reference layer<select aria-label="Reference layer" value={layer} onChange={(event) => setLayer(event.target.value)}>
          {Object.keys(result.exposure.footprint_windows).map((name) => <option key={name}>{name}</option>)}
        </select></label><label><input type="checkbox" checked={visible} onChange={(event) => setVisible(event.target.checked)} /> Show reference</label>
      </>}
    </div>
    <div className={mode === "side" ? "temporal-pair" : "temporal-single"}>
      {mode === "side" ? names.map((name) => <figure key={name}>
        <div className="temporal-raster">{pictures(name)}{marker}</div>
        <figcaption>{name === "before" ? "Before" : "After"} · {result[name].acquired_at}</figcaption>
      </figure>) : <div className="temporal-raster">
        {mode === "swipe" ? <>{pictures("after")}{pictures("before", `inset(0 ${100 - split}% 0 0)`)}
          <span className="temporal-divider" style={{ left: split + "%" }} aria-hidden="true" /></> : pictures("change")}
        {mode === "exposure" && visible && footprint && <span className="temporal-outline" aria-hidden="true" style={{
          left: (footprint[0] / width * 100) + "%", top: ((footprint[1] + (layer === "road" ? 0.5 : 0)) / height * 100) + "%",
          width: (footprint[2] / width * 100) + "%", height: (layer === "road" ? 0 : footprint[3] / height * 100) + "%",
        }} />}
        {marker}
      </div>}
    </div>
    <ul className="temporal-legend">{(mode === "change" || mode === "exposure"
      ? Object.values(captions).filter(([, color]) => color)
      : [["Other valid pixels", "#223344"], ["Predicted water", "#5991f6"], ["Invalid", "#5f5d6c"]]).map(([label, color]) =>
      <li key={label}><span style={{ background: color }} />{label}</li>)}</ul>
    <p>Common extent {bounds.map((coordinate) => coordinate.toFixed(6)).join(", ")} · WGS84 west, south, east, north</p>
    <div className="temporal-controls">
      <label>Native column<input type="number" min="1" max={width} step="1" value={pixels.column}
        onChange={(event) => setPixels({ ...pixels, column: Number(event.target.value) })} /></label>
      <label>Native row<input type="number" min="1" max={height} step="1" value={pixels.row}
        onChange={(event) => setPixels({ ...pixels, row: Number(event.target.value) })} /></label>
    </div>
    <output>{validPoint ? `Cell center ${(west + (east - west) * (pixels.column - 0.5) / width).toFixed(6)}°, ${(north - (north - south) * (pixels.row - 0.5) / height).toFixed(6)}°` :
      "Choose a cell inside the comparison grid."}</output>
  </section>;
}

export default function Temporal({ workspace }: { workspace: Workspace }) {
  const [records, setRecords] = useState<Models["AnalysisListItem"][]>([]);
  const [offset, setOffset] = useState(0);
  const [next, setNext] = useState<number | null>(null);
  const [result, setResult] = useState<Result>();
  const [query, setQuery] = useState<Models["Comparison"]>();
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const control = useRef<AbortController | null>(null);
  const root = "workspaces/" + workspace.id + "/temporal";

  useEffect(() => () => control.current?.abort(), []);
  useEffect(() => {
    const request = new AbortController();
    const filters = new URLSearchParams({ workspace_id: workspace.id, status: "succeeded", limit: "50", offset: String(offset) });
    void session.authorized<Models["AnalysisPage"]>("analyses?" + filters, { signal: request.signal })
      .then((page) => {
        if (request.signal.aborted) return;
        setRecords((items) => [...new Map([...items, ...page.items].map((item) => [item.id, item])).values()]);
        setNext(page.next_offset);
      }).catch(() => {
        if (!request.signal.aborted) { setError("Completed analyses are unavailable."); setResult(undefined); }
      });
    return () => request.abort();
  }, [workspace.id, offset]);

  async function run(payload: Models["Comparison"], exportTiff = false) {
    if (control.current) return;
    const request = new AbortController();
    control.current = request;
    setBusy(true);
    setError("");
    if (!exportTiff) { setResult(undefined); setQuery(undefined); }
    const init = { method: "POST", signal: request.signal, headers: {
      "Content-Type": "application/json", Accept: exportTiff ? "image/tiff" : "application/json",
    }, body: JSON.stringify(payload) };
    try {
      if (exportTiff) {
        const file = await session.authorized<Blob>(root + "/export.tif", init);
        if (!request.signal.aborted) download(file, "floodvision-water-change-v1.tif");
      } else {
        const data = await session.authorized<Result>(root, init);
        if (!request.signal.aborted) { setResult(data); setQuery(payload); }
      }
    } catch (failure) {
      if (!request.signal.aborted) {
        if (failure instanceof ApiError && [401, 403, 404].includes(failure.status)) setResult(undefined);
        setError(failure instanceof ApiError ? failure.detail.message : "The comparison could not be completed.");
      }
    } finally {
      control.current = null;
      if (!request.signal.aborted) setBusy(false);
    }
  }

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const read = (name: string) => ({
      analysis_id: String(form.get(name)),
      acquired_at: String(form.get(name + "-time")) + ":00Z",
      reference: String(form.get(name + "-ref")).trim(),
    });
    void run({ before: read("before"), after: read("after"), matching_sar_preprocessing: true,
      reference_fixture: form.has("exposure") });
  }

  return <section className="gis temporal">
    <header className="gis-header"><div><p>{workspace.name}</p><h1>Temporal change and exposure</h1></div></header>
    <form className="gis-panel temporal-panel" onSubmit={submit}>
      <h2>Choose acquisition pair</h2>
      <details><summary>Use the aligned synthetic pair</summary><p>In <a href={`#/app/${workspace.id}/batches`}>Batch processing</a>, select River channel and Expanded water channel, verify both and submit the batch. Select their completed analyses below. For the demonstration use 2000-01-01 and 2000-01-02 UTC as simulated times and “Synthetic channel-v1 before” and “Synthetic channel-v1 after” as references. The grid and chronology are illustrative.</p></details>
      <p>Use documented acquisition times in UTC and independent source references. Analyses with unavailable source provenance need documentation before comparison.</p>
      <fieldset disabled={busy}><legend>Completed analyses</legend>
        <div className="temporal-pair">{names.map((name) => <fieldset key={name} data-acquisition={name}><legend>{name === "before" ? "Before" : "After"}</legend>
          <label><span id={name + "-analysis-label"}>Analysis</span>
            <select aria-labelledby={name + "-analysis-label"} name={name} required defaultValue=""><option value="">Select a completed analysis</option>
            {records.map((item) => <option key={item.id} value={item.id}>{item.source_filename ?? "SAR analysis"} · Submitted {new Date(item.created_at).toLocaleString()}</option>)}
          </select></label>
          <label>Acquisition date and time (UTC)<input name={name + "-time"} required type="datetime-local" /></label>
          <label>Acquisition reference<input name={name + "-ref"} required minLength={3} maxLength={160} /></label>
        </fieldset>)}</div>
        {next !== null && <button type="button" onClick={() => { setNext(null); setOffset(next); }}>Load more analyses</button>}
        <label><input type="checkbox" required /> I verified matching VV/VH input conventions and preprocessing for both inputs (including calibration for actual satellite acquisitions).</label>
        <label><input type="checkbox" name="exposure" /> Include explicitly synthetic exposure references</label>
        <button className="account-primary">Compare acquisitions</button>
      </fieldset>
    </form>
    {busy && <p role="status">Processing canonical masks…</p>}
    {error && <p role="alert">{error}</p>}
    {result && query && <>
      <CopilotLink workspace={workspace.id} context={{ temporal: query }} label="Explain selected temporal changes" />
      <ComparisonMaps result={result} />
      <section className="gis-panel temporal-panel">
        <h2>Predicted change statistics</h2>
        <p>Areas use WGS84 ellipsoid cell areas. Newly predicted water can reflect floodwater, seasonal variation, acquisition differences, or model error.</p>
        <dl className="temporal-stats">{Object.entries(result.area_m2 ?? {}).map(([key, value]) =>
          <div key={key}><dt>{captions[key]?.[0] ?? key}</dt><dd>{number(value)} m²</dd>
            {result.counts?.[key] !== undefined && <dd>{number(result.counts[key])} cells</dd>}</div>)}</dl>
        <p>Model {result.model_version} · Threshold {result.threshold ?? 0.5} · {result.revision}</p>
        <ul>{names.map((name) => <li key={name}>{name === "before" ? "Before" : "After"} · {result[name].reference} · User-reported {result[name].acquired_at}</li>)}</ul>
        <div className="temporal-controls"><button disabled={busy} onClick={() => void run(query, true)}>Export change GeoTIFF</button>
          <button disabled={busy} onClick={() => {
            const summary = { ...result, previews: undefined };
            download(new Blob([JSON.stringify(summary, null, 2)], { type: "application/json" }), "floodvision-change-summary.json");
          }}>Export summary JSON</button></div>
      </section>
      {result.exposure && <section className="gis-panel temporal-panel">
        <h2>Synthetic exposure estimates</h2>
        <p>{result.exposure.source} · Reference year {result.exposure.reference_year}. Intersections use newly predicted water and generated reference geometries.</p>
        <dl className="temporal-stats">
          <div><dt>Building footprints intersected</dt><dd>{result.exposure.buildings_intersected} of {result.exposure.buildings_total}</dd></div>
          <div><dt>Road intersection</dt><dd>{number(result.exposure.road_intersected_m)} m</dd></div>
          <div><dt>Cropland intersection</dt><dd>{number(result.exposure.agricultural_intersected_m2)} m²</dd></div>
          <div><dt>Estimated population intersection</dt><dd>{number(result.exposure.estimated_population)} people-equivalent</dd></div>
        </dl>
        <p>The synthetic population source assigns 100 people-equivalent uniformly across one cell covering the common geographic extent. Its effective resolution is that full extent.</p>
        <h3>Administrative intersections</h3>
        <dl className="temporal-stats">{Object.entries(result.exposure.administrative_intersected_m2).map(([name, area]) =>
          <div key={name}><dt>{name}</dt><dd>{number(area)} m² <meter aria-label={name + " share of newly predicted water"}
            min="0" max={Math.max(1, result.area_m2?.newly_predicted_water ?? 0)} value={area} /></dd></div>)}</dl>
      </section>}
    </>}
  </section>;
}
