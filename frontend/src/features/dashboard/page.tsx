import { CopilotLink } from "../copilot/context";
import { useEffect, useRef, useState } from "react";
import { Modal, Status } from "../../components/components";
import { workspaceApi, type Workspace } from "../account/store";
import { moveWidget, readLayout, widgets, writeLayout, type Widget } from "./layout";
import "./dashboard.css";
import { estimatedArea, geographicBounds } from "./geography";
import { GeographicLocator } from "../../components/geographic-locator";

const labels = { pending_dispatch: "Pending dispatch", queued: "Queued", running: "Running", succeeded: "Succeeded", failed: "Failed" } as const;
const statuses = Object.keys(labels) as (keyof typeof labels)[];
const names: Record<Widget, string> = { processing: "Processing overview", recent: "Recent analyses", activity: "Submission activity", science: "Scientific context" };
const formatter = new Intl.NumberFormat(undefined, { maximumFractionDigits: 2 });
const browserStorage = {
  getItem: (key: string) => window.localStorage.getItem(key),
  setItem: (key: string, value: string) => window.localStorage.setItem(key, value),
};
function coverage(summary: Record<string, unknown> | null) {
  const stats = summary?.statistics;
  const value = stats && typeof stats === "object" && "water_coverage" in stats ? stats.water_coverage : null;
  return typeof value === "number" && Number.isFinite(value) && value >= 0 && value <= 100
    ? formatter.format(value) + "%" : "Unavailable";
}
function areaLabel(summary: Record<string, unknown> | null) {
  const value = estimatedArea(summary);
  return value === null ? "Unavailable" : formatter.format(value) + " km²";
}
function locationBounds(summary: Record<string, unknown> | null) {
  const geo = summary?.geospatial_metadata;
  if (!geo || typeof geo !== "object" || !("crs" in geo) || typeof geo.crs !== "string" || !geo.crs.trim() || !("bounds" in geo)) return null;
  const bounds = geo.bounds;
  if (!bounds || typeof bounds !== "object") return null;
  const values = ["left", "bottom", "right", "top"].map((key) => Reflect.get(bounds, key));
  if (!values.every((value) => typeof value === "number" && Number.isFinite(value)) ||
      values[0] >= values[2] || values[1] >= values[3]) return null;
  return { crs: geo.crs, values: values as [number, number, number, number] };
}
function range(days: number) {
  const end = new Date();
  end.setUTCHours(0, 0, 0, 0);
  end.setUTCDate(end.getUTCDate() + 1);
  const start = new Date(end);
  start.setUTCDate(start.getUTCDate() - days);
  return { start: start.toISOString(), end: end.toISOString() };
}

export default function Dashboard({ workspace, account, denied }: { workspace: Workspace; account: string; denied: () => void }) {
  const [dates, setDates] = useState(() => range(30));
  const [status, setStatus] = useState("");
  const [offset, setOffset] = useState(0);
  const [layout, setLayout] = useState(() => readLayout(browserStorage, account, workspace.id));
  const [customize, setCustomize] = useState(false);
  const [commands, setCommands] = useState(false);
  const [search, setSearch] = useState("");
  const commandButton = useRef<HTMLButtonElement>(null);
  const customizeButton = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    function shortcut(event: KeyboardEvent) {
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "k" && !document.querySelector("dialog[open]")) {
        event.preventDefault();
        setCommands(true);
      }
    }
    window.addEventListener("keydown", shortcut);
    return () => window.removeEventListener("keydown", shortcut);
  }, []);
  const [rangeError, setRangeError] = useState("");
  const [visible, setVisible] = useState(() => !document.hidden);
  useEffect(() => {
    const update = () => setVisible(!document.hidden);
    document.addEventListener("visibilitychange", update);
    return () => document.removeEventListener("visibilitychange", update);
  }, []);
  const summary = workspaceApi.useSummaryQuery({ id: workspace.id, ...dates });
  const data = summary.isError ? undefined : summary.currentData;
  const daily = data?.days.map((day) => ({ date: day.date, total: statuses.reduce((sum, key) => sum + day.counts[key], 0) })) ?? [];
  const peak = Math.max(1, ...daily.map(({ total }) => total));
  const active = data ? data.counts.pending_dispatch + data.counts.queued + data.counts.running : 0;
  const analyses = workspaceApi.useAnalysesQuery({ id: workspace.id, ...dates, status, offset });
  const recent = workspaceApi.useAnalysesQuery({ id: workspace.id, ...dates, status: "", offset: 0 });
  const records = recent.isError ? [] : recent.currentData?.items ?? [];
  const [selected, setSelected] = useState<string>();
  const locations = records.flatMap((record) => {
    const source = locationBounds(record.result_summary);
    const bounds = source && geographicBounds(source.crs, source.values);
    return bounds ? [{ id: record.id, name: record.source_filename ?? "Analysis record", bounds }] : [];
  });
  const west = Math.min(...locations.map(({ bounds }) => bounds[0]));
  const south = Math.min(...locations.map(({ bounds }) => bounds[1]));
  const east = Math.max(...locations.map(({ bounds }) => bounds[2]));
  const north = Math.max(...locations.map(({ bounds }) => bounds[3]));
  const problem = summary.error ?? analyses.error;
  const deniedStatus = problem && "status" in problem && (problem.status === 404 || problem.status === 403);
  useEffect(() => { if (deniedStatus) denied(); }, [deniedStatus, denied]);
  const { refetch: refreshSummary } = summary;
  const { refetch: refreshAnalyses } = analyses;
  const { refetch: refreshRecent } = recent;
  useEffect(() => {
    if (!visible || !active || problem) return;
    const timer = window.setInterval(() => {
      if (document.hidden) return;
      void refreshSummary();
      void refreshAnalyses();
      if (status || offset) void refreshRecent();
    }, 30000);
    return () => window.clearInterval(timer);
  }, [visible, active, problem, refreshSummary, refreshAnalyses, refreshRecent, status, offset]);
  function save(next: Widget[]) { setLayout(next); writeLayout(browserStorage, account, workspace.id, next); }
  function refresh() { void summary.refetch(); void analyses.refetch(); void recent.refetch(); }
  return <section className="dashboard">
    <header><p>{workspace.name} · {workspace.current_member_role}</p><h1>Intelligence Overview</h1>
      <nav className="dashboard-launch" aria-label="Analysis tools">
        <a href={`#/app/${workspace.id}/studio`}>Analysis Studio</a>
        <a href={`#/app/${workspace.id}/studio`}>Try sample imagery</a>
        <a href={`#/app/${workspace.id}/explorer`}>GIS Explorer</a>
        <a href={`#/app/${workspace.id}/analytics`}>Workspace analytics</a>
      </nav>
    </header>
    <section className="dashboard-scope" aria-label="Dashboard controls">
      <div className="dashboard-controls">
        <CopilotLink workspace={workspace.id} context={{ overview: true }} label="Explain workspace activity" />
        {[7, 30, 90].map((days) => <button key={days} onClick={() => { setDates(range(days)); setOffset(0); setRangeError(""); }}>{days} days</button>)}
        <button onClick={() => { setDates(range(30)); setOffset(0); setStatus(""); setRangeError(""); }}>Reset filters</button>
        <button onClick={refresh}>Refresh dashboard</button>
        <button ref={customizeButton} onClick={() => setCustomize(true)}>Customize widgets</button>
        <button ref={commandButton} onClick={() => setCommands(true)} aria-haspopup="dialog" aria-keyshortcuts="Control+K Meta+K">Quick navigation</button>
      </div>
      <form onSubmit={(event) => {
        event.preventDefault();
        const fields = new FormData(event.currentTarget);
        const start = new Date(String(fields.get("start")) + "T00:00:00Z");
        const end = new Date(String(fields.get("end")) + "T00:00:00Z");
        const span = end.getTime() - start.getTime();
        if (!(span > 0 && span <= 366 * 86400000)) { setRangeError("Choose a positive UTC range of at most 366 days."); return; }
        setRangeError(""); setOffset(0); setDates({ start: start.toISOString(), end: end.toISOString() });
      }}>
        <div className="dashboard-controls">
          <label>UTC start date<input name="start" type="date" required /></label>
          <label>UTC end date (exclusive)<input name="end" type="date" required /></label>
          <button>Apply dates</button>
        </div>
        {rangeError && <p role="alert">{rangeError}</p>}
      </form>
    </section>
    {deniedStatus ? <p role="alert">Workspace access is unavailable.</p> : <>
      {summary.isFetching && !data && <p role="status">Loading dashboard metrics…</p>}
      {problem && <p role="alert">Some dashboard data is unavailable. Use Refresh dashboard to retry.</p>}
      {data && <><p>UTC scope {data.start.slice(0, 10)} through {data.end.slice(0, 10)} (exclusive). Retrieved {new Date(summary.fulfilledTimeStamp ?? data.generated_at).toLocaleTimeString()}.</p>
        <div className="dashboard-kpis"><article><h2>Total analyses</h2><strong>{formatter.format(data.total)}</strong></article>
          {statuses.map((key) => <article key={key}><h2>{labels[key]}</h2><strong>{formatter.format(data.counts[key])}</strong></article>)}</div>
        {data.total === 0 ? <p>No analyses were submitted in this date range.</p> :
          <div aria-label="Current status distribution" className="dashboard-distribution">
            {statuses.map((key) => <div key={key}><span>{labels[key]}</span><meter aria-label={labels[key]} min={0} max={data.total} value={data.counts[key]} /><span>{data.counts[key]}</span></div>)}
          </div>}
      </>}
      <div className="dashboard-widgets">
        {layout.map((widget) => <article key={widget} data-widget={widget}><h2>{names[widget]}</h2>
          {widget === "processing" && <><p>Active analyses in scope: {data ? formatter.format(active) : "Unavailable"}</p>
            <p>Mean recorded start-to-completion duration: {data?.processing_duration ? formatter.format(data.processing_duration.mean_seconds) + " s" : "Unavailable"}</p>
            {data?.processing_duration && <p>{data.processing_duration.samples} valid terminal records. Range {formatter.format(data.processing_duration.min_seconds)}–{formatter.format(data.processing_duration.max_seconds)} s.</p>}
            <h3>Active jobs among the 25 latest submissions</h3>
            {recent.isError ? <p>Recent jobs unavailable.</p> : recent.isFetching ? <p role="status">Checking recent jobs…</p> :
              <ul>{records.filter((item) => ["pending_dispatch", "queued", "running"].includes(item.status)).map((item) =>
                <li key={item.id}>{item.id} · {labels[item.status as keyof typeof labels]}{item.stage && ` · ${item.stage}`}</li>)}</ul>}
            <h3>Recent failures among those submissions</h3>
            <ul>{records.filter((item) => item.status === "failed").map((item) => <li key={item.id}>{item.id} · {item.error_message ?? "Failure details unavailable."}</li>)}</ul>
          </>}
          {widget === "activity" && (data ? <><div className="submission-chart" aria-hidden="true">
            {daily.map(({ date, total }) => <span key={date} style={{ blockSize: `${total / peak * 100}%` }} />)}
          </div><div className="dashboard-table" tabIndex={0} role="region" aria-label="Daily submissions"><table><thead><tr><th scope="col">UTC date</th><th scope="col">Submissions</th></tr></thead><tbody>
            {daily.map(({ date, total }) => <tr key={date}><th scope="row">{date}</th><td>{formatter.format(total)}</td></tr>)}
          </tbody></table></div>
            <h3>Recent analysis activity</h3>
            <ul>{records.flatMap((item) => [{ id: item.id, type: "Submitted", at: item.created_at },
              ...(item.completed_at ? [{ id: item.id, type: item.status === "failed" ? "Failed" : "Completed", at: item.completed_at }] : [])])
              .sort((a, b) => Date.parse(b.at) - Date.parse(a.at)).slice(0, 10)
              .map((event) => <li key={event.id + event.type}>{event.type} · {event.id} · {new Date(event.at).toISOString()}</li>)}</ul>
          </> : <p>Daily counts unavailable.</p>)}
          {widget === "recent" && <>
            <label>Status filter for recent analyses <select value={status} onChange={(event) => { setStatus(event.target.value); setOffset(0); }}>
              <option value="">All statuses</option>{statuses.map((key) => <option key={key} value={key}>{labels[key]}</option>)}
            </select></label>
            {analyses.isFetching && <p role="status">Loading recent analyses…</p>}
            {!analyses.isError && analyses.currentData && <>
              {analyses.currentData.items.length === 0 ? <p>No matching analyses.</p> : <div className="dashboard-table" tabIndex={0} role="region" aria-label="Recent analyses"><table><thead><tr>
                <th scope="col">Source imagery</th><th scope="col">Status</th><th scope="col">Submitted (UTC)</th><th scope="col">Model</th><th scope="col">Predicted water coverage</th><th scope="col">Estimated mapped water area</th>
              </tr></thead><tbody>{analyses.currentData.items.map((item) => <tr key={item.id}>
                <th scope="row"><a href={`#/app/${workspace.id}/studio/${item.id}`}>{item.source_filename ?? "Analysis record"}</a>{item.status === "succeeded" && <> · <a href={`#/app/${workspace.id}/explorer/${item.id}`}>GIS Explorer</a> · <a href={`#/app/${workspace.id}/reports/${item.id}`}>Report</a></>}</th><td><Status>{labels[item.status as keyof typeof labels] ?? item.status}</Status></td>
                <td>{new Date(item.created_at).toISOString().replace("T", " ").slice(0, 19)}</td><td>{item.model_version}</td>
                <td>{coverage(item.result_summary)}</td>
                <td>{areaLabel(item.result_summary)}</td>
              </tr>)}</tbody></table></div>}
              {offset > 0 && <button onClick={() => setOffset(offset - 25)}>Previous analyses</button>}
              {analyses.currentData.next_offset != null && <button onClick={() => setOffset(analyses.currentData!.next_offset!)}>Next analyses</button>}
            </>}
          </>}
          {widget === "science" && <>
            <p>FloodVision-AI estimates surface water, including permanent water. Confirming new inundation requires additional evidence. Submission activity describes processing demand.</p>
            <h3>Reported bounds for recent submissions</h3>
            {locations.length > 0 && <>
              <label>Highlight analysis<select value={selected ?? ""} onChange={(event) => setSelected(event.target.value || undefined)}>
                <option value="">All analyses</option>{locations.map(({ id, name }) => <option key={id} value={id}>{name}</option>)}
              </select></label>
              <GeographicLocator bounds={locations.find(item => item.id === selected)?.bounds ?? [west, south, east, north]} />
              <svg viewBox="0 0 300 150" className="dashboard-footprints" role="img" aria-label="Fitted longitude and latitude extent diagram. Source bounds are listed below.">
                {locations.map(({ id, bounds: [left, bottom, right, top] }) => <rect key={id}
                  x={10 + (left - west) / (east - west) * 280} y={10 + (north - top) / (north - south) * 130}
                  width={(right - left) / (east - west) * 280} height={(top - bottom) / (north - south) * 130}
                  className={id === selected ? "selected" : undefined} />)}
              </svg>
            </>}
            {locations.length === 0 && <p>No supported geographic bounds are available for the fitted view.</p>}
            <p>Bounds use each source raster’s coordinate reference system.</p>
            <ul>{records.flatMap((record) => {
              const bounds = locationBounds(record.result_summary);
              return bounds ? [<li key={record.id}>{record.id} · {bounds.crs} · West, south, east, north: {bounds.values.map((value) => formatter.format(value)).join(", ")}</li>] : [];
            })}</ul>
            {!records.some((record) => locationBounds(record.result_summary)) && <p>No usable bounds were returned for the latest submissions.</p>}
          </>}
        </article>)}
      </div>
    </>}
    {commands && <Modal id="dashboard-commands" heading="Quick navigation" close={() => {
      setCommands(false); setSearch(""); requestAnimationFrame(() => commandButton.current?.focus());
    }}>
      <label>Filter destinations<input value={search} onChange={(event) => setSearch(event.target.value)} /></label>
      <ul>{[["Choose workspace", "#/app"], ["Workspace details", `#/app/${workspace.id}`], ["Account settings", "#/app/settings"], ["Open Analysis Studio", `#/app/${workspace.id}/studio`],
        ...(workspace.current_member_role === "owner" ? [["Manage members", `#/app/${workspace.id}/members`]] : [])]
        .filter(([name]) => name.toLowerCase().includes(search.trim().toLowerCase()))
        .map(([name, href]) => <li key={href}><a href={href}>{name}</a></li>)}</ul>
    </Modal>}
    {customize && <Modal id="dashboard-layout" heading="Customize widgets" close={() => {
      setCustomize(false); requestAnimationFrame(() => customizeButton.current?.focus());
    }}>
      {widgets.map((widget) => <div className="dashboard-controls" key={widget}>
        <label><input type="checkbox" checked={layout.includes(widget)} onChange={() => save(layout.includes(widget) ? layout.filter((item) => item !== widget) : [...layout, widget])} /> {names[widget]}</label>
        <button disabled={layout.indexOf(widget) < 1} onClick={() => save(moveWidget(layout, widget, -1))} aria-label={"Move " + names[widget] + " up"}>Move up</button>
        <button disabled={!layout.includes(widget) || layout.at(-1) === widget} onClick={() => save(moveWidget(layout, widget, 1))} aria-label={"Move " + names[widget] + " down"}>Move down</button>
      </div>)}
      <button onClick={() => save([...widgets])}>Restore default layout</button>
    </Modal>}
  </section>;
}
