import { CopilotLink } from "../copilot/context";
import { lazy, Suspense, useEffect, useRef, useState } from "react";
import { ApiError } from "../../services/api";
import { canSubmitAnalysis, session, type Workspace } from "../account/store";
import type { Models } from "../account/session";
import { activeStates, label, metric, scalar, statuses, validateFile } from "./domain";
import { checksum, putFile } from "./transfer";
import { SamplePicker, type PreparedSample } from "./sample-picker";
import { geographicBounds } from "../dashboard/geography";
import "./studio.css";

type Upload = Models["UploadView"];
type Target = Models["UploadTarget"];
type Job = Models["AnalysisView"];
type Artifacts = Models["ArtifactView"][];
const RasterPreview = lazy(() => import("./raster-preview"));
const json = (body: unknown, headers = {}) => ({ method: "POST", headers: { "Content-Type": "application/json", ...headers }, body: JSON.stringify(body) });
const errorText = (error: unknown) => error instanceof ApiError
  ? error.detail.message + (error.detail.request_id ? " Request ID " + error.detail.request_id : "")
  : error instanceof Error && !(error instanceof TypeError) ? error.message : "The service is temporarily unavailable.";

function Extent({ summary }: { summary: Job["result_summary"] }) {
  const crs = scalar(summary, "geospatial_metadata", "crs");
  const raw = scalar(summary, "geospatial_metadata", "bounds");
  const coordinates = raw && typeof raw === "object"
    ? ["left", "bottom", "right", "top"].map((key) => (raw as Record<string, unknown>)[key])
    : [];
  const source = coordinates.length === 4 && coordinates.every((value) => typeof value === "number" && Number.isFinite(value))
    ? coordinates as [number, number, number, number] : null;
  const extent = source && typeof crs === "string" ? geographicBounds(crs, source) : null;
  const values = (extent ?? source)?.map((value) => value.toLocaleString(undefined, { maximumFractionDigits: 6 }));
  const aspect = extent ? (extent[2] - extent[0]) / (extent[3] - extent[1]) : 1;
  const width = Math.min(260, 100 * aspect);
  const height = Math.min(100, 260 / aspect);
  return <section className="studio-panel studio-extent"><h2>Geographic extent</h2>
    {extent ? <figure><svg viewBox="0 0 300 140" role="img" aria-label="Selected analysis extent. Coordinate values follow the diagram.">
      <path d="M0 35h300 M0 70h300 M0 105h300 M60 0v140 M120 0v140 M180 0v140 M240 0v140" />
      <rect x={(300 - width) / 2} y={(140 - height) / 2} width={width} height={height} />
    </svg><figcaption>Selected analysis · fitted longitude and latitude envelope</figcaption></figure>
      : <p>{source && typeof crs === "string" ? "A geographic preview is unavailable for these source coordinates." : "No usable extent was returned by the worker."}</p>}
    {values && typeof crs === "string" && <dl className="studio-facts">
      {["West", "South", "East", "North"].map((label, index) => <div key={label}><dt>{label}</dt><dd>{values[index]}</dd></div>)}
    </dl>}
    {typeof crs === "string" && <p>{extent ? "Display CRS EPSG:4326 · " : ""}Source CRS {crs}</p>}
  </section>;
}

function useRecord<T extends { status: string }>(path: string | undefined, valid: (record: T) => boolean) {
  const [record, setRecord] = useState<T>();
  const [failure, setFailure] = useState("");
  const [revision, retry] = useState(0);
  useEffect(() => {
    if (!path) return;
    const controller = new AbortController();
    let timer: ReturnType<typeof setTimeout>;
    let delay = 2500;
    async function poll() {
      if (controller.signal.aborted) return;
      if (document.hidden) { timer = setTimeout(poll, 2500); return; }
      try {
        const data = await session.authorized<T>(path!, { signal: controller.signal });
        if (controller.signal.aborted) return;
        if (!valid(data)) { setFailure("This record is outside the selected workspace."); return; }
        setRecord(data); setFailure(""); delay = 2500;
        if (!activeStates.includes(data.status)) return;
      } catch (error) {
        if (controller.signal.aborted) return;
        setFailure(errorText(error));
        if (error instanceof ApiError && [401, 403, 404].includes(error.status)) { setRecord(undefined); return; }
        delay = Math.min(delay * 2, 30000);
      }
      timer = setTimeout(poll, delay);
    }
    void poll();
    return () => { controller.abort(); clearTimeout(timer); };
  }, [path, revision, valid]);
  return { record, failure, retry: () => retry((value) => value + 1) };
}

function Output({ job, workspace }: { job: Job; workspace: Workspace }) {
  const [artifacts, setArtifacts] = useState<Artifacts>();
  const [failure, setFailure] = useState("");
  const [revision, retry] = useState(0);
  const [download, setDownload] = useState<string>();
  const action = useRef<AbortController | null>(null);
  useEffect(() => () => action.current?.abort(), []);
  useEffect(() => {
    if (job.status !== "succeeded") return;
    const controller = new AbortController();
    void session.authorized<Artifacts>("analyses/" + job.id + "/artifacts", { signal: controller.signal })
      .then((data) => { if (!controller.signal.aborted) { setArtifacts(data); setFailure(""); } })
      .catch((error) => { if (!controller.signal.aborted) { setArtifacts(undefined); setFailure(errorText(error)); } });
    return () => controller.abort();
  }, [job.id, job.status, revision]);
  async function retrieve(artifact: Models["ArtifactView"]) {
    if (action.current) return;
    const controller = new AbortController(); action.current = controller;
    setDownload(artifact.id); setFailure("");
    try {
      const grant = await session.authorized<Models["ArtifactDownload"]>(`analyses/${job.id}/artifacts/${artifact.id}/download`, { signal: controller.signal });
      if (controller.signal.aborted) return;
      const target = new URL(grant.url);
      if (target.protocol !== "https:" && !(target.protocol === "http:" && ["127.0.0.1", "localhost", "[::1]"].includes(target.hostname))) throw new Error("The artifact requires an HTTPS storage endpoint.");
      const link = document.createElement("a");
      link.href = target.href; link.target = "_blank"; link.rel = "noopener noreferrer";
      link.click();
    } catch (error) { if (!controller.signal.aborted) setFailure(errorText(error)); }
    finally { action.current = null; if (!controller.signal.aborted) setDownload(undefined); }
  }
  const stats = job.result_summary;
  const started = job.started_at ? Date.parse(job.started_at) : NaN;
  const ended = job.completed_at ? Date.parse(job.completed_at) : NaN;
  return <>
    {job.status === "succeeded" && <nav className="studio-result-actions" aria-label="Use this analysis">
      <a href={`#/app/${workspace.id}/explorer/${job.id}`}>Open in GIS Explorer</a>
      <a href={`#/app/${workspace.id}/reports/${job.id}`}>Open reports and exports</a>
    </nav>}
    <section className="studio-panel"><h2>Processing record</h2><p className="studio-status" role="status">{label(job.status)}{job.stage && " · " + label(job.stage)}</p>
      {activeStates.includes(job.status) && <progress aria-label="Analysis processing" />}
      {job.error_message && <p role="alert">{job.error_message}</p>}
      <dl className="studio-facts"><div><dt>Submitted</dt><dd>{new Date(job.created_at).toLocaleString()}</dd></div>
        <div><dt>Completed</dt><dd>{job.completed_at ? new Date(job.completed_at).toLocaleString() : "Unavailable"}</dd></div>
        <div><dt>Model version</dt><dd>{job.model_version}</dd></div>
        <div><dt>Scientific validation</dt><dd>{job.scientific_validation ? label(job.scientific_validation) : "Unavailable"}</dd></div>
        <div><dt>Start to completion</dt><dd>{metric((ended - started) / 1000, " s")}</dd></div></dl>
    </section>
    {job.status === "succeeded" && <><section className="studio-panel"><h2>Surface-water results</h2>
      <dl className="studio-facts studio-results"><div><dt>Predicted water coverage</dt><dd>{metric(scalar(stats,"statistics","water_coverage"), "%")}</dd></div>
        <div><dt>Estimated mapped water area</dt><dd>{metric(scalar(stats,"area_analytics","water_area_km2"), " km²")}</dd></div>
        <div><dt>Valid pixels</dt><dd>{metric(scalar(stats,"statistics","valid_pixels"), "")}</dd></div>
        <div><dt>Pipeline elapsed</dt><dd>{metric(scalar(stats,"worker_timing","pipeline_ms"), " ms")}</dd></div></dl>
      <h3>Raster and model context</h3>
      <dl className="studio-facts"><div><dt>Coordinate reference system</dt><dd>{String(scalar(stats,"geospatial_metadata","crs") ?? "Unavailable")}</dd></div>
        <div><dt>Raster dimensions</dt><dd>{metric(scalar(stats,"geospatial_metadata","width"), "")} × {metric(scalar(stats,"geospatial_metadata","height"), "")}</dd></div>
        <div><dt>Canonical threshold</dt><dd>0.5</dd></div>
        <div><dt>Water pixels</dt><dd>{metric(scalar(stats,"statistics","water_pixels"), "")}</dd></div></dl>
      <p>Raster and vector downloads are available below when requested. This view summarizes the result metadata.</p>
      <p>Coverage can include permanent water. Identifying newly inundated areas requires temporal or independent evidence.</p>
      {Array.isArray(stats?.warnings) && stats.warnings.filter((value): value is string => typeof value === "string").map((value) => <p key={value}>{value}</p>)}
    </section><Extent summary={stats} />
    <Suspense fallback={<section className="studio-panel" role="status">Loading raster preview…</section>}>
      <RasterPreview key={job.id} id={job.id} canGenerate={canSubmitAnalysis(workspace.current_member_role)} />
    </Suspense><section className="studio-panel"><h2>Published artifacts</h2>
      {failure && <p role="alert">{failure} <button onClick={() => retry(revision + 1)}>Refresh list</button></p>}
      {!artifacts && !failure && <p role="status">Loading artifact metadata…</p>}
      {artifacts?.length === 0 && <p>No artifacts are available.</p>}
      <ul className="studio-artifacts">{artifacts?.map((item) => <li key={item.id}><div><strong>{item.filename}</strong>
        <p>{item.media_type} · {metric(item.size_bytes," bytes")} · Model {item.model_version}</p><code>{item.sha256}</code></div>
        <button disabled={Boolean(download)} onClick={() => void retrieve(item)}>{download === item.id ? "Preparing…" : "Download"}</button></li>)}</ul>
    </section></>}
    <a href={`#/app/${workspace.id}/studio`}>Return to analysis history</a>
  </>;
}

function Detail({ id, workspace }: { id: string; workspace: Workspace }) {
  const validate = useRef((job: Job) => job.workspace_id === workspace.id).current;
  const job = useRecord<Job>("analyses/" + id, validate);
  const [source, setSource] = useState<string>();
  const upload = job.record?.upload_id;
  useEffect(() => {
    if (!upload) return;
    const controller = new AbortController();
    void session.authorized<Upload>("uploads/" + upload, { signal: controller.signal }).then((item) => {
      if (!controller.signal.aborted && item.workspace_id === workspace.id) setSource(item.filename);
    }).catch(() => undefined);
    return () => controller.abort();
  }, [upload, workspace.id]);
  return <><p className="studio-file">{source ?? "Source filename unavailable"} · <code>{id}</code></p>
    {job.failure && <p role="alert">{job.failure} <button onClick={job.retry}>Check again</button></p>}
    {job.record ? <Output job={job.record} workspace={workspace} /> : !job.failure && <p role="status">Loading analysis…</p>}</>;
}

function History({ id }: { id: string }) {
  const [data, setData] = useState<Models["AnalysisPage"]>();
  const [error, setError] = useState("");
  const [status, setStatus] = useState("");
  const [dates, setDates] = useState<{ start: string; end: string }>();
  const [offset, setOffset] = useState(0);
  const [revision, refresh] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    const params = new URLSearchParams({ workspace_id: id, offset: String(offset), ...dates, ...(status && { status }) });
    void session.authorized<Models["AnalysisPage"]>("analyses?" + params, { signal: controller.signal })
      .then((value) => { if (!controller.signal.aborted) { setData(value); setError(""); } })
      .catch((reason) => { if (!controller.signal.aborted) setError(errorText(reason)); });
    return () => controller.abort();
  }, [id, status, offset, revision, dates]);
  return <section className="studio-panel"><header className="studio-section-head"><h2>Analysis history</h2><button onClick={() => { setData(undefined); refresh(revision + 1); }}>Refresh history</button></header>
    <label>Status<select value={status} onChange={(event) => { setData(undefined); setStatus(event.target.value); setOffset(0); }}><option value="">All statuses</option>
      {statuses.map((value) => <option value={value} key={value}>{label(value)}</option>)}</select></label>
    <form className="studio-history-dates" onSubmit={(event) => {
      event.preventDefault();
      const fields = new FormData(event.currentTarget);
      setData(undefined); setError(""); setOffset(0);
      setDates({ start: fields.get("start") + "T00:00:00Z", end: fields.get("end") + "T00:00:00Z" });
    }}>
      <label>From (UTC)<input type="date" name="start" required /></label>
      <label>Until (UTC, exclusive)<input type="date" name="end" required /></label>
      <button>Apply dates</button><button type="reset" onClick={() => { setDates(undefined); setOffset(0); setError(""); }}>Clear dates</button>
    </form>
    {error ? <p role="alert">{error}</p> : !data ? <p role="status">Loading history…</p> : data.items.length === 0 ? <p>No analyses match this workspace and filter.</p> :
      <ul className="studio-artifacts">{data.items.map((item) => <li key={item.id}><div><strong>{item.source_filename ?? "Source filename unavailable"}</strong><p>{label(item.status)} · {new Date(item.created_at).toLocaleString()} · Model {item.model_version}</p></div>
        <a href={`#/app/${id}/studio/${item.id}`}>Open analysis</a>
        {item.status === "succeeded" && <a href={`#/app/${id}/explorer/${item.id}`}>Explore imagery</a>}</li>)}</ul>}
    {offset > 0 && <button onClick={() => { setData(undefined); setOffset(offset - 25); }}>Previous analyses</button>}
    {data?.next_offset != null && <button onClick={() => { setOffset(data.next_offset!); setData(undefined); }}>Next analyses</button>}
  </section>;
}

function Workflow({ workspace }: { workspace: Workspace }) {
  const [file, setFile] = useState<File>();
  const [sample, setSample] = useState<PreparedSample>();
  const [sampleBusy, setSampleBusy] = useState(false);
  const [target, setTarget] = useState<Target>();
  const [uploadId, setUploadId] = useState<string>();
  const [bytes, setBytes] = useState(0);
  const [phase, setPhase] = useState("");
  const [error, setError] = useState("");
  const [dragging, setDragging] = useState(false);
  const [transferred, setTransferred] = useState(false);
  const [uncertainGrant, setUncertainGrant] = useState(false);
  const [intent, setIntent] = useState<{ key: string; options: Models["AnalysisOptions"] }>();
  const action = useRef<AbortController | null>(null);
  const validate = useRef((item: Upload) => item.workspace_id === workspace.id).current;
  const verification = useRecord<Upload>(uploadId ? "uploads/" + uploadId : undefined, validate);
  useEffect(() => () => action.current?.abort(), []);
  const verified = verification.record?.id === uploadId && verification.record?.status === "completed";
  function select(file: File) {
    if (action.current || sampleBusy) return;
    const reason = validateFile(file);
    setError(reason ?? "");
    if (reason) return;
    setFile(file); setSample(undefined); setTarget(undefined); setUploadId(undefined); setBytes(0);
    setIntent(undefined); setTransferred(false); setUncertainGrant(false);
  }
  async function transfer() {
    if (!file || action.current || sampleBusy || uncertainGrant) return;
    const controller = new AbortController(); action.current = controller;
    const { signal } = controller;
    setError("");
    let grant = target;
    let requestedGrant = false;
    try {
      if (!grant) {
        setPhase("Calculating SHA-256");
        const sha256 = await checksum(file, signal);
        signal.throwIfAborted();
        setPhase("Requesting private upload target");
        requestedGrant = true;
        grant = await session.authorized<Target>(`workspaces/${workspace.id}/uploads`,
          { ...json({ filename: file.name, content_type: "image/tiff", size: file.size, sha256 }), signal });
        signal.throwIfAborted();
        setTarget(grant);
      }
      if (!transferred) {
        setPhase("Transferring to private storage"); setBytes(0);
        await putFile(grant.url, grant.headers["Content-Type"], file, signal, setBytes);
        signal.throwIfAborted();
        setTransferred(true);
      }
      setPhase("Requesting server verification");
      await session.authorized<Upload>(`uploads/${grant.upload.id}/complete`, { method: "POST", signal });
      signal.throwIfAborted(); setUploadId(grant.upload.id);
    } catch (reason) {
      if (requestedGrant && !grant && !(reason instanceof ApiError && reason.status < 500)) {
        if (!signal.aborted) setUncertainGrant(true);
      }
      if (!signal.aborted) setError(errorText(reason));
    } finally { action.current = null; setPhase(""); }
  }
  async function submit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!verified || !uploadId || action.current || sampleBusy) return;
    const form = new FormData(event.currentTarget);
    const next = intent ?? { key: crypto.randomUUID(), options: {
      export_rasters: form.has("rasters"), export_vectors: form.has("vectors"), calculate_area: form.has("area"),
    } };
    setIntent(next); setError(""); setPhase("Submitting analysis");
    const controller = new AbortController(); action.current = controller;
    try {
      const job = await session.authorized<Job>("analyses", { ...json({
        workspace_id: workspace.id, upload_id: uploadId, options: next.options,
      }, { "Idempotency-Key": next.key }), signal: controller.signal });
      if (!controller.signal.aborted && job.workspace_id === workspace.id) location.hash = `#/app/${workspace.id}/studio/${job.id}`;
    } catch (reason) { if (!controller.signal.aborted) setError(errorText(reason)); }
    finally { action.current = null; setPhase(""); }
  }
  return <><ol className="studio-sequence" aria-label="Analysis workflow">
    <li aria-current={!file && !sample ? "step" : undefined}><span aria-hidden="true">01</span><strong>Source raster</strong><small>{sample ? sample.sample.name : file ? "GeoTIFF selected" : "Select VV/VH imagery"}</small></li>
    <li aria-current={(file || sample) && !verified ? "step" : undefined}><span aria-hidden="true">02</span><strong>Input verification</strong><small>{verified ? "Immutable input verified" : phase || "Verify checksum and storage"}</small></li>
    <li aria-current={verified ? "step" : undefined}><span aria-hidden="true">03</span><strong>Model execution</strong><small>{verified ? "Configure outputs and submit" : "Available after verification"}</small></li>
  </ol><div className="studio-workbench">
    <section className="studio-panel studio-transfer"><h2>Source raster</h2><p>Select a GeoTIFF with VV followed by VH. Storage verification checks file integrity. The inference worker validates raster structure separately.</p>
      <SamplePicker workspace={workspace.id} disabled={Boolean(phase)} onBusy={setSampleBusy}
        onPrepared={result => { setFile(undefined); setSample(result); setTarget(undefined); setIntent(undefined);
          setError(""); setTransferred(false); setUncertainGrant(false); setUploadId(result.upload.id); }} />
      <h3>Upload your own imagery</h3>
      <label className={`studio-drop${dragging ? " is-dragging" : ""}`} onDragOver={(event) => { event.preventDefault(); if (!phase) setDragging(true); }}
        onDragLeave={() => setDragging(false)} onDrop={(event) => { event.preventDefault(); setDragging(false); if (!phase && event.dataTransfer.files[0]) select(event.dataTransfer.files[0]); }}>
        <span aria-hidden="true" className="studio-crosshair">⊞</span><strong>{file ? "Replace GeoTIFF" : "Select a GeoTIFF or drop it here"}</strong>
        <span>Dual-band SAR · .tif or .tiff · service limits apply</span>
        <input type="file" accept=".tif,.tiff" disabled={Boolean(phase) || sampleBusy} onChange={(event) => {
          if (event.target.files?.[0]) select(event.target.files[0]);
          event.target.value = "";
        }} />
      </label>
      {file && <div className="studio-file"><strong>{file.name}</strong><p>{metric(file.size," bytes")}</p></div>}
      {phase && <p role="status">{phase}</p>}
      {phase === "Transferring to private storage" && file && <><progress aria-label="File upload progress" value={bytes} max={file.size} /><p>{metric(bytes," bytes transferred")}</p></>}
      {phase && phase !== "Requesting private upload target" && phase !== "Submitting analysis" && <button onClick={() => { action.current?.abort(); setError("Transfer or local tracking stopped. Check the same upload before retrying."); }}>Stop current operation</button>}
      {file && !uploadId && <button className="studio-primary" disabled={Boolean(phase) || uncertainGrant} onClick={() => void transfer()}>{target ? "Retry same upload" : "Verify and upload"}</button>}
      {uncertainGrant && <p role="alert">The upload reservation could not be confirmed. Wait for it to expire before requesting a new target.</p>}
      {uploadId && <p className="studio-status" role="status">{verified ? "Verified immutable input" : verification.record?.id === uploadId ? label(verification.record.status) : "Checking server verification"}</p>}
      {verification.record?.id === uploadId && verification.record?.error_code && <p role="alert">Verification failed ({verification.record.error_code}). Select a new file to start a new upload.</p>}
      {verification.failure && <p role="alert">{verification.failure} <button onClick={verification.retry}>Check verification again</button></p>}
      {error && <p role="alert" className="studio-error">{error}</p>}
    </section>
    <section className="studio-panel"><h2>Analysis configuration</h2><p>Choose the products to request from the surface-water pipeline.</p>
      <form onSubmit={submit}><fieldset disabled={Boolean(phase) || Boolean(intent)}><legend>Requested outputs</legend>
        <label><input type="checkbox" name="rasters" defaultChecked /> Water mask and probability GeoTIFFs</label>
        <label><input type="checkbox" name="area" defaultChecked /> Estimated mapped water area</label>
        <p>Area estimation requires a north-up, unrotated EPSG:4326 raster. For EPSG:3857, clear this option to request supported outputs without area estimation.</p>
        <label><input type="checkbox" name="vectors" /> Water regions as GeoJSON</label>
      </fieldset><button className="studio-primary" disabled={!verified || Boolean(phase) || sampleBusy}>{intent ? "Retry same submission" : "Submit analysis"}</button></form>
      <aside className="studio-model"><h3>MobileNetV3-Small U-Net</h3><p>Surface-water segmentation · canonical threshold 0.5</p>
        <p>Requires numeric VV/VH bands, a valid coordinate reference system and affine transform. Structural validation cannot establish calibration or provenance.</p></aside>
    </section>
  </div></>;
}

export default function Studio({ workspace, id }: { workspace: Workspace; id?: string }) {
  return <div className="studio"><header className="studio-heading"><div><p>{workspace.name} · {workspace.current_member_role}</p>
    <h1>{id ? "Analysis record" : "Analysis Studio"}</h1><p>SAR surface-water mapping</p></div>
    <a href={`#/app/${workspace.id}/dashboard`}>Intelligence overview</a>
    <CopilotLink workspace={workspace.id} context={id ? { analysis_id: id } : { overview: true }}
      label={id ? "Explain this analysis" : "Open scientific Copilot"} /></header>
    {id ? <Detail key={id} id={id} workspace={workspace} /> : <>
      {canSubmitAnalysis(workspace.current_member_role) ? <Workflow workspace={workspace} /> :
        <p className="studio-panel">Viewers can inspect analyses and published artifacts. Upload and submission require editor or owner access.</p>}
      <History id={workspace.id} /></>}
  </div>;
}
