import { CopilotLink } from "../copilot/context";
import { useEffect, useState } from "react";
import { session, type Workspace } from "../account/store";
import type { Models } from "../account/session";
import { estimatedArea } from "../dashboard/geography";
import { ExportDownload } from "../reports/downloads";
import { scalar } from "../studio/domain";
import "../../styles/workspace.css";
import "./analytics.css";

const states = ["succeeded", "queued", "running", "failed", "pending_dispatch"] as const;
const labels = { succeeded: "Completed", queued: "Queued", running: "Running", failed: "Failed", pending_dispatch: "Awaiting dispatch" };
const number = new Intl.NumberFormat(undefined, { maximumFractionDigits: 3 });
const numeric = (value: unknown) => typeof value === "number" && Number.isFinite(value) ? value : null;
const show = (value: number | null) => value === null ? "Unavailable" : number.format(value);
const today = new Date().toISOString().slice(0, 10);
const month = new Date(Date.parse(today) - 29 * 86400000).toISOString().slice(0, 10);
type Analysis = Models["AnalysisListItem"];

const distributionLabels: Record<string, string> = {
  processing_seconds: "Processing (s)", queue_seconds: "Queue (s)", inference_ms: "Model inference (ms)",
  pipeline_ms: "Worker pipeline (ms)", water_coverage: "Predicted water coverage (%)",
  water_area_km2: "Mapped water area (km²)", valid_pixels: "Valid pixels",
  invalid_pixels: "Invalid pixels", water_regions: "Predicted water regions",
};

const metrics = [
  { label: "Predicted water coverage (%)", get: (item: Analysis) => numeric(scalar(item.result_summary, "statistics", "water_coverage")) },
  { label: "Estimated mapped water area (km²)", get: (item: Analysis) => estimatedArea(item.result_summary) },
  { label: "Valid pixels", get: (item: Analysis) => numeric(scalar(item.result_summary, "statistics", "valid_pixels")) },
  { label: "Invalid pixels", get: (item: Analysis) => numeric(scalar(item.result_summary, "statistics", "invalid_pixels")) },
  { label: "Pipeline (ms)", get: (item: Analysis) => numeric(scalar(item.result_summary, "worker_timing", "pipeline_ms")) },
  { label: "Inference (ms)", get: (item: Analysis) => numeric(scalar(item.result_summary, "timing", "inference_ms")) },
];

export default function Analytics({ workspace }: { workspace: Workspace }) {
  const [start, setStart] = useState(month);
  const [end, setEnd] = useState(today);
  const [status, setStatus] = useState("");
  const [version, setVersion] = useState("");
  const [offset, setOffset] = useState(0);
  const [refresh, retry] = useState(0);
  const [result, setResult] = useState<{ summary: Models["Summary"]; page: Models["AnalysisPage"] }>();
  const [failure, setFailure] = useState("");
  const [selection, setSelection] = useState<string[]>([]);
  useEffect(() => {
    setResult(undefined);
    setSelection([]);
    setFailure("");
    const upper = Date.parse(end) + 86400000;
    if (!start || !end || upper <= Date.parse(start) || upper - Date.parse(start) > 366 * 86400000) {
      setFailure("Choose a date range of up to 366 days.");
      return;
    }
    const control = new AbortController();
    const query = new URLSearchParams({ start: start + "T00:00:00Z", end: new Date(upper).toISOString() });
    if (status) query.set("status", status);
    if (version) query.set("model_version", version);
    const list = new URLSearchParams(query);
    list.set("workspace_id", workspace.id);
    list.set("offset", String(offset));
    void Promise.all([
      session.authorized<Models["Summary"]>(`workspaces/${workspace.id}/analysis-summary?${query}`, { signal: control.signal }),
      session.authorized<Models["AnalysisPage"]>("analyses?" + list, { signal: control.signal }),
    ]).then(([summary, page]) => {
      if (!control.signal.aborted) setResult({ summary, page: { ...page, items: page.items.filter((item) => item.workspace_id === workspace.id) } });
    }).catch(() => { if (!control.signal.aborted) setFailure("Workspace analytics are unavailable."); });
    return () => control.abort();
  }, [workspace.id, start, end, status, version, offset, refresh]);

  const displayed = result?.page.items ?? [];
  const days = result?.summary.days ?? [];
  const daily = days.map((day) => ({ date: day.date, count: Object.values(day.counts).reduce((sum, count) => sum + count, 0) }));
  const peak = Math.max(1, ...daily.map((day) => day.count));
  const terminal = result ? result.summary.counts.succeeded + result.summary.counts.failed : 0;
  const selected = displayed.filter((item) => selection.includes(item.id));
  const exportFilters = result ? new URLSearchParams({
    start: result.summary.start, end: result.summary.end,
    ...(status && { status }), ...(version && { model_version: version }),
  }).toString() : "";
  return <section className="gis analytics">
    <header className="gis-header"><div><p>Workspace intelligence / {workspace.name}</p><h1>Analysis analytics</h1></div>
      <CopilotLink workspace={workspace.id} context={{ overview: true }} label="Explain workspace analytics" />
      {result && <ExportDownload key={exportFilters} path={`workspaces/${workspace.id}/exports/analytics.csv?${exportFilters}`}
        filename={`floodvision-analytics-${workspace.id}.csv`} label="Download analytics CSV" format="text/csv" />}
    </header>
    <div className="analytics-filters">
      <label>Start date (UTC)<input type="date" value={start} onChange={(event) => { setStart(event.target.value); setOffset(0); }} /></label>
      <label>End date (UTC)<input type="date" value={end} onChange={(event) => { setEnd(event.target.value); setOffset(0); }} /></label>
      <label>Status<select value={status} onChange={(event) => { setStatus(event.target.value); setOffset(0); }}>
        <option value="">All statuses</option>{states.map((state) => <option value={state} key={state}>{labels[state]}</option>)}
      </select></label>
      <label>Model version<select value={version} onChange={(event) => { setVersion(event.target.value); setOffset(0); }}>
        <option value="">All models</option>{[...new Set([...(result?.summary.model_versions ?? []), ...(version ? [version] : [])])].map((model) => <option key={model}>{model}</option>)}
      </select></label>
    </div>
    {failure ? <p role="alert">{failure} <button onClick={() => retry(refresh + 1)}>Refresh</button></p>
      : !result ? <p role="status">Loading authorized analytics…</p> : <>
      <section className="gis-panel analytics-activity" aria-labelledby="activity-heading"><h2 id="activity-heading">Workspace activity</h2>
        <p>Totals cover the selected dates, status, and model version. Rates use completed and failed analyses.</p>
        <dl className="analytics-kpis">{[["Total analyses", result.summary.total], ...states.map((state) => [labels[state], result.summary.counts[state]]),
          ["Success rate", terminal ? show(result.summary.counts.succeeded / terminal * 100) + "%" : "Unavailable"],
          ["Failure rate", terminal ? show(result.summary.counts.failed / terminal * 100) + "%" : "Unavailable"]].map(([name, value]) =>
          <div key={name}><dt>{name}</dt><dd>{value}</dd></div>)}</dl>
        {daily.length > 0 && <div className="analytics-trend" aria-hidden="true">{daily.map(({ date, count }) =>
          <div key={date} title={date + " · " + count} style={{ minHeight: Math.max(2, count / peak * 90) }} />)}</div>}
        <details><summary>Daily counts table</summary><table><thead><tr><th scope="col">UTC date</th><th scope="col">Analyses</th></tr></thead>
          <tbody>{daily.map(({ date, count }) => <tr key={date}><th scope="row">{date}</th><td>{count}</td></tr>)}</tbody></table></details>
      </section>
      <section className="gis-panel" aria-labelledby="distribution-heading">
        <h2 id="distribution-heading">Measurement distributions</h2>
        <p>Each measurement has its own scale. The bar covers the middle half of observations and the marker indicates the median.</p>
        {Object.keys(result.summary.distributions).length === 0 ? <p>No measurements available for these filters.</p> :
          <div className="distribution-grid">{Object.entries(result.summary.distributions).map(([name, value]) => {
                const position = (sample: number) => value.maximum === value.minimum ? 50 :
                  100 * (sample - value.minimum) / (value.maximum - value.minimum);
                return <article key={name}><h3>{distributionLabels[name] ?? name}</h3><p><strong>{show(value.median)}</strong> median · {value.samples} observations</p>
                  <div className="analytics-boxplot" aria-hidden="true">
                    <span style={{ left: position(value.p25) + "%", width: (position(value.p75) - position(value.p25)) + "%" }} />
                    <i style={{ left: position(value.median) + "%" }} />
                  </div><p>Range {show(value.minimum)} – {show(value.maximum)}</p><p>Middle half {show(value.p25)} – {show(value.p75)}</p></article>;
              })}
          </div>}
      </section>
      <section className="gis-panel">
        <h2>Quality and spatial reference</h2>
        <p>Completed analyses with processing warnings <strong>{show(result.summary.succeeded_with_warnings)}</strong></p>
        <p>Completed analyses by source coordinate reference system.</p>
        {Object.keys(result.summary.geographic_references).length ? <dl className="analytics-kpis">
          {Object.entries(result.summary.geographic_references).map(([crs, count]) =>
            <div key={crs}><dt>{crs}</dt><dd>{show(count)}</dd></div>)}
        </dl> : <p>No source coordinate reference systems available.</p>}
      </section>
      <section className="gis-panel">
        <h2>Geographic distribution</h2>
        <p>Footprint centers in 10° cells. Supported bounds were available for {show(result.summary.geographic_cells.reduce((total, cell) => total + cell.analyses, 0))} of {show(result.summary.counts.succeeded)} completed analyses.</p>
        {result.summary.geographic_cells.length === 0 ? <p>No supported footprints available.</p> : <>
          <div className="analytics-geography" aria-hidden="true">
            {result.summary.geographic_cells.map(({ west, south, analyses }) =>
              <span key={west + "/" + south} title={west + "° longitude, " + south + "° latitude · " + analyses}
                style={{ gridColumn: (west + 180) / 10 + 1, gridRow: (80 - south) / 10 + 1,
                  opacity: Math.min(.95, .3 + Math.log2(analyses + 1) / 8) }} />)}
          </div>
          <details><summary>Geographic counts table</summary>
            <table><thead><tr><th scope="col">West longitude</th><th scope="col">South latitude</th><th scope="col">Analyses</th></tr></thead>
              <tbody>{result.summary.geographic_cells.map(({ west, south, analyses }) =>
                <tr key={west + "/" + south}><td>{west}°</td><td>{south}°</td><td>{analyses}</td></tr>)}</tbody>
            </table>
          </details>
        </>}
      </section>
      <section className="gis-panel"><h2>Scientific measurements</h2>
        <p>Measurements are reported per analysis. Predicted surface water may include permanent water, and mapped areas may overlap.</p>
        {!displayed.length ? <p>No analyses match the current filters.</p> : <div tabIndex={0} role="region" aria-label="Scientific measurements table" className="analytics-table">
          <table><thead><tr><th scope="col">Compare</th><th scope="col">Analysis</th><th scope="col">Model</th>{metrics.map(({ label }) => <th scope="col" key={label}>{label}</th>)}</tr></thead>
            <tbody>{displayed.map((item) => <tr key={item.id}>
              <td><input type="checkbox" aria-label={"Compare " + (item.source_filename ?? item.id)} checked={selection.includes(item.id)}
                disabled={selection.length === 3 && !selection.includes(item.id)} onChange={(event) =>
                  setSelection(event.target.checked ? [...selection, item.id] : selection.filter((id) => id !== item.id))} /></td>
              <th scope="row"><a href={`#/app/${workspace.id}/studio/${item.id}`}>{item.source_filename ?? item.id}</a></th><td>{item.model_version}</td>
              {metrics.map(({ label, get }) => <td key={label}>{show(get(item))}</td>)}
            </tr>)}</tbody></table></div>}
        {offset > 0 && <button onClick={() => setOffset(offset - 25)}>Previous page</button>}
        {result.page.next_offset != null && <button onClick={() => setOffset(result.page.next_offset ?? 0)}>Next page</button>}
      </section>
      {selected.length > 0 && <section className="gis-panel"><h2>Analysis comparison</h2>
        <p>Compare geography, source characteristics, and available outputs before interpreting differences.</p>
        <div className="analytics-table" tabIndex={0} role="region" aria-label="Comparison table"><table><thead><tr><th scope="col">Measure</th>
          {selected.map((item) => <th key={item.id} scope="col">{item.source_filename ?? item.id}</th>)}</tr></thead><tbody>
          <tr><th scope="row">Model version</th>{selected.map((item) => <td key={item.id}>{item.model_version}</td>)}</tr>
          {metrics.map(({ label, get }) => <tr key={label}><th scope="row">{label}</th>{selected.map((item) => <td key={item.id}>{show(get(item))}</td>)}</tr>)}
          </tbody></table></div></section>}
    </>}
  </section>;
}
