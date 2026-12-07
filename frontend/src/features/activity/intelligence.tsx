import { CopilotLink } from "../copilot/context";
import { useEffect, useRef, useState, type FormEvent } from "react";
import type { Models } from "../account/session";
import { canSubmitAnalysis, session, type Workspace } from "../account/store";
import { errorLabel } from "../reports/downloads";

type Bounds = [number, number, number, number];
const position = ["West longitude", "South latitude", "East longitude", "North latitude"];
const labels: Record<string, string> = { temperature_2m_max: "Maximum temperature", precipitation_sum: "Precipitation",
  river_discharge: "River discharge" };
const display = (value: string) => new Date(value).toLocaleString();
const provenance = (series: Models["Context"]["series"][number]) =>
  series.kind === "simulated" ? "Synthetic fixture"
    : series.metric === "river_discharge" ? "Modeled river discharge" : "Weather forecast";
const post = (data: unknown, signal: AbortSignal, method = "POST") => ({
  method, signal, headers: { "Content-Type": "application/json" }, body: JSON.stringify(data),
});

function ContextView({ data }: { data: Models["Context"] }) {
  const [west, south, east, north] = data.area.bounds;
  return <div className="intelligence-context">
    <p>Weather {data.weather} · River {data.river} · Catalog {data.catalog}</p>
    <p>Retrieved {display(data.retrieved_at)}. Weather and river model output is contextual research data.</p>
    {data.series.map((series) => <div key={series.metric} className="intelligence-series">
      <h3>{labels[series.metric] ?? series.metric}</h3>
      <p>{series.source} · {provenance(series)} · {series.point.join(", ")}° · {series.limitation}</p>
      <dl>{series.readings.map((reading) => <div key={reading.valid_at}>
        <dt><time dateTime={reading.valid_at}>{reading.valid_at.slice(0, 10)} UTC</time></dt>
        <dd>{reading.value.toLocaleString()} {series.unit}</dd></div>)}</dl>
    </div>)}
    <h3>Satellite acquisitions</h3>
    <p>{data.mode === "fixture" ? "Synthetic catalog fixture" : "Copernicus Data Space STAC · discovery metadata"}</p>
    <p>Bounds [{data.area.bounds.join(", ")}] in longitude and latitude. Catalog coverage is shown as bounding boxes.</p>
    {data.scenes.length > 0 && <div className="intelligence-footprints" aria-hidden="true">
      {data.scenes.map((scene) => {
        const [left, bottom, right, top] = scene.bounds;
        const x = (Math.max(west, left) - west) / (east - west) * 100;
        const y = (north - Math.min(north, top)) / (north - south) * 100;
        const width = (Math.min(right, east) - Math.max(west, left)) / (east - west) * 100;
        const height = (Math.min(north, top) - Math.max(south, bottom)) / (north - south) * 100;
        return width > 0 && height > 0 && <span key={scene.id} style={{ left: x + "%", top: y + "%",
          width: width + "%", height: height + "%" }} />;
      })}
    </div>}
    {data.scenes.length ? <ul className="activity-list">{data.scenes.map((scene) => <li key={scene.id}>
      <strong>{scene.platform} · {scene.product}</strong><time dateTime={scene.acquired_at}>{display(scene.acquired_at)}</time>
      <span>{scene.polarizations.join(", ") || "Polarization unavailable"} · [{scene.bounds.join(", ")}]</span>
      <span>{scene.dual_polarization ? "VV/VH metadata present" : "VV/VH metadata incomplete"} · Model compatibility unverified</span>
    </li>)}</ul> : <p>No acquisitions are available for this result.</p>}
    {data.catalog_limited && <p>The catalog returned a bounded first page. Narrow the search for a more specific result.</p>}
  </div>;
}

export default function Intelligence({ workspace, revision }: { workspace: Workspace; revision: string }) {
  const base = "workspaces/" + workspace.id;
  const [caps, setCaps] = useState<Models["Capabilities"]>();
  const [zones, setZones] = useState<Models["ZoneView"][]>([]);
  const [notices, setNotices] = useState<Models["NotificationView"][]>([]);
  const [context, setContext] = useState<Models["Context"]>();
  const [history, setHistory] = useState<{ id: string; runs: Models["RunView"][] }>();
  const [operator, setOperator] = useState<Models["OperationalStatus"]>();
  const [offset, setOffset] = useState(0);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const action = useRef<AbortController | null>(null);
  const [reload, refresh] = useState(0);
  useEffect(() => () => action.current?.abort(), []);
  useEffect(() => {
    const control = new AbortController();
    void Promise.all([
      session.authorized<Models["Capabilities"]>(base + "/intelligence/capabilities", { signal: control.signal }),
      session.authorized<Models["ZoneView"][]>(base + "/watch-zones", { signal: control.signal }),
      session.authorized<Models["NotificationView"][]>(base + "/notifications?offset=" + offset, { signal: control.signal }),
    ]).then(([settings, watches, messages]) => {
      if (!control.signal.aborted) { setCaps(settings); setZones(watches); setNotices(messages); }
    }).catch((failure) => {
      if (!control.signal.aborted) { setCaps(undefined); setContext(undefined); setHistory(undefined);
        setZones([]); setNotices([]); setOperator(undefined); setError(errorLabel(failure)); }
    });
    return () => control.abort();
  }, [base, offset, reload, revision]);

  async function run(operation: (signal: AbortSignal) => Promise<void>) {
    if (action.current) return;
    const control = new AbortController();
    action.current = control;
    setBusy(true); setError("");
    try { await operation(control.signal); }
    catch (failure) { if (!control.signal.aborted) setError(errorLabel(failure)); }
    finally {
      action.current = null;
      if (!control.signal.aborted) setBusy(false);
    }
  }
  function bounds(form: FormData) {
    return position.map((_, index) => Number(form.get("bound" + index))) as Bounds;
  }
  function fields() {
    return <div className="intelligence-fields">{position.map((item, index) =>
      <label key={item}>{item}<input type="number" name={"bound" + index} step="any" required /></label>)}</div>;
  }
  function search(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    void run(async (signal) => {
      const data = await session.authorized<Models["Context"]>(base + "/intelligence/discovery", post({
        bounds: bounds(form), start: form.get("start"), end: form.get("end"),
      }, signal));
      if (!signal.aborted) setContext(data);
    });
  }
  function create(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const element = event.currentTarget;
    void run(async (signal) => {
      await session.authorized(base + "/watch-zones", post({
        bounds: bounds(form), name: form.get("name"), description: form.get("description"),
        interval_hours: Number(form.get("interval")), notify: form.has("notify"), enabled: form.has("enabled"),
      }, signal));
      if (!signal.aborted) { element.reset(); refresh((value) => value + 1); }
    });
  }
  function viewRuns(id: string) {
    void run(async (signal) => {
      const runs = await session.authorized<Models["RunView"][]>(base + "/watch-zones/" + id + "/runs", { signal });
      if (!signal.aborted) setHistory({ id, runs });
    });
  }

  const write = canSubmitAnalysis(workspace.current_member_role);
  return <>
    {error && <p role="alert">{error}</p>}
    <section className="gis-panel intelligence-panel">
      <h2>Environmental context and satellite discovery</h2>
      <dl className="monitor-summary"><div><dt>Provider mode</dt><dd>{caps?.provider_mode.replaceAll("_", " ") ?? "Unavailable"}</dd></div>
        <div><dt>Monitoring scheduler</dt><dd>{caps ? (caps.scheduler_enabled ? "Enabled" : "Disabled") : "Unavailable"}</dd></div></dl>
      <p>Station observations, satellite precipitation observations and external event feeds are currently unavailable.</p>
      {caps && caps.provider_mode !== "disabled" && <form onSubmit={search}>
        <fieldset disabled={busy}><legend>Search area in WGS84</legend>{fields()}
          <div className="intelligence-fields"><label>Acquisition start<input type="date" name="start" required /></label>
            <label>Acquisition end<input type="date" name="end" required /></label></div>
          <button className="account-primary">Get environmental context</button>
        </fieldset>
      </form>}
      {context && <ContextView data={context} />}
    </section>
    <section className="gis-panel intelligence-panel">
      <h2>Watch zones</h2>
      <p>Monitoring scheduler {caps?.scheduler_enabled ? "enabled" : "disabled"}.</p>
      {write && <details><summary>Create a watch zone</summary><form onSubmit={create}>
        <fieldset disabled={busy}><legend>Watch settings</legend>
          <label>Name<input name="name" required maxLength={80} /></label>
          <label>Description<input name="description" maxLength={300} /></label>
          {fields()}
          <label>Interval (hours)<input name="interval" type="number" min="6" max="168" defaultValue="24" required /></label>
          <label className="intelligence-check"><input type="checkbox" name="enabled" /> Enable zone</label>
          <label className="intelligence-check"><input type="checkbox" name="notify" /> Notify workspace members about acquisitions</label>
          <button className="account-primary">Create watch zone</button>
        </fieldset>
      </form></details>}
      <ul className="activity-list">{zones.map((zone) => <li key={zone.id}>
        <strong>{zone.name}</strong><span>{zone.enabled ? "Enabled" : "Disabled"} · Every {zone.interval_hours} h</span>
        <CopilotLink workspace={workspace.id} context={{ watch_zone_id: zone.id }} label="Interpret watch data" />
        {zone.description && <span>{zone.description}</span>}
        <span>Last success {zone.last_success ? display(zone.last_success) : "Unavailable"}</span>
        {zone.enabled && caps?.scheduler_enabled && <span>Next check {display(zone.next_check)}</span>}
        <button disabled={busy} onClick={() => viewRuns(zone.id)}>View history</button>
        {write && <button disabled={busy} onClick={() => void run(async (signal) => {
          await session.authorized(base + "/watch-zones/" + zone.id, post({ enabled: !zone.enabled }, signal, "PATCH"));
          if (!signal.aborted) refresh((value) => value + 1);
        })}>{zone.enabled ? "Disable" : "Enable"}</button>}
      </li>)}</ul>
      {!zones.length && <p>No watch zones are available.</p>}
      {history && <div aria-live="polite">
        <h3>{zones.find((zone) => zone.id === history.id)?.name ?? "Watch zone"} history</h3>
        {history.runs.length ? history.runs.map((item) => <details key={item.id}>
          <summary>{display(item.scheduled_at)} · {item.state}</summary>{item.context && <ContextView data={item.context} />}
        </details>) : <p>No scheduled runs are available.</p>}
      </div>}
    </section>
    <section className="gis-panel intelligence-panel">
      <h2>Notifications</h2>
      {notices.length > 0 && <p>{notices.filter(item => !item.read_at).length} unread of {notices.length} on this page</p>}
      <ul className="activity-list">{notices.map((notice) => <li key={notice.id}>
        <strong>{notice.title}</strong><time dateTime={notice.created_at}>{display(notice.created_at)}</time>
        <button disabled={busy} onClick={() => viewRuns(notice.zone_id)}>View watch history</button>
        {notice.read_at ? <span>Read</span> : <button disabled={busy} onClick={() => void run(async (signal) => {
          await session.authorized(base + "/notifications/" + notice.id + "/read", { method: "POST", signal });
          if (!signal.aborted) refresh((value) => value + 1);
        })}>Mark read</button>}
      </li>)}</ul>
      {!notices.length && <p>No notifications on this page.</p>}
      {offset > 0 && <button onClick={() => setOffset(offset - 25)}>Previous page</button>}
      {notices.length === 25 && <button onClick={() => setOffset(offset + 25)}>Next page</button>}
    </section>
    {caps?.operator_access && <section className="gis-panel intelligence-panel">
      <h2>Operator status</h2><button disabled={busy} onClick={() => void run(async (signal) => {
        const item = await session.authorized<Models["OperationalStatus"]>("intelligence/operator", { signal });
        if (!signal.aborted) setOperator(item);
      })}>Refresh service status</button>
      {operator && <dl><dt>Database</dt><dd>{operator.database}</dd><dt>Worker availability</dt><dd>{operator.worker_availability}</dd>
        <dt>Active worker leases</dt><dd>{operator.active_worker_leases}</dd><dt>Configured model version</dt><dd>{operator.model_version}</dd>
        <dt>Model integrity</dt><dd>{operator.model_integrity}</dd><dt>Resource measurements</dt><dd>{operator.resource_measurements}</dd>
        <dt>Latest pipeline duration</dt><dd>{operator.latest_pipeline_ms == null ? "Unavailable" : operator.latest_pipeline_ms + " ms"}</dd>
        <dt>Recent failure codes</dt><dd>{operator.recent_failures.join(", ") || "None recorded"}</dd>
        {Object.entries(operator.queue).map(([key, count]) => <div key={"queue-" + key}><dt>Outbox {key}</dt><dd>{count}</dd></div>)}
        {Object.entries(operator.job_states).map(([key, count]) => <div key={"job-" + key}><dt>Jobs {key}</dt><dd>{count}</dd></div>)}
      </dl>}
    </section>}
  </>;
}
