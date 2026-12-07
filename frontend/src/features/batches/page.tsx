import { CopilotLink } from "../copilot/context";
import { useEffect, useRef, useState } from "react";
import { ApiError } from "../../services/api";
import { canSubmitAnalysis, session, type Workspace } from "../account/store";
import type { Models } from "../account/session";
import { ExportDownload } from "../reports/downloads";
import { label, validateFile } from "../studio/domain";
import { checksum, putFile } from "../studio/transfer";
import { SamplePicker, type PreparedSample } from "../studio/sample-picker";
import "../../styles/workspace.css";
import "../analytics/analytics.css";
import "./batches.css";

type Upload = Models["UploadView"];
type Target = Models["UploadTarget"];
type Batch = Models["BatchView"];
type Page = Models["BatchPage"];
type Options = Models["AnalysisOptions"];
type Input = {
  file?: File;
  sample?: PreparedSample;
  validation?: string;
  status: string;
  error?: string;
  target?: Target;
  transferred?: boolean;
  verified?: boolean;
  uncertain?: boolean;
};
type Intent = { key: string; uploadIds: string[]; options: Options };

function message(error: unknown) {
  if (error instanceof ApiError) return error.detail.message;
  if (error instanceof Error && !(error instanceof TypeError)) return error.message;
  return "The service is temporarily unavailable.";
}

function post(body: unknown, signal: AbortSignal, key?: string): RequestInit {
  const headers = new Headers({ "Content-Type": "application/json" });
  if (key) headers.set("Idempotency-Key", key);
  return { method: "POST", headers, body: JSON.stringify(body), signal };
}

function wait(signal: AbortSignal) {
  return new Promise<void>((resolve, reject) => {
    signal.throwIfAborted();
    const abort = () => { clearTimeout(timer); reject(signal.reason); };
    const timer = setTimeout(() => { signal.removeEventListener("abort", abort); resolve(); }, 2000);
    signal.addEventListener("abort", abort, { once: true });
  });
}

async function verifyUpload(id: string, wid: string, signal: AbortSignal): Promise<Upload> {
  const path = "uploads/" + id;
  let upload = await session.authorized<Upload>(path, { signal });
  if (upload.workspace_id !== wid) throw new Error("The upload is outside this workspace.");
  if (upload.status === "pending") {
    upload = await session.authorized<Upload>(path + "/complete", { method: "POST", signal });
  }
  for (let check = 0; check < 60 && upload.status === "verifying"; check++) {
    await wait(signal);
    upload = await session.authorized<Upload>(path, { signal });
  }
  return upload;
}

function BatchForm({ workspace, path, fileLimit }: { workspace: Workspace; path: string; fileLimit: number }) {
  const [rows, setRows] = useState<Input[]>([]);
  const [busy, setBusy] = useState(false);
  const [choosing, setChoosing] = useState(false);
  const [dragging, setDragging] = useState(false);
  const [error, setError] = useState("");
  const [intent, setIntent] = useState<Intent>();
  const action = useRef<AbortController | null>(null);
  useEffect(() => () => action.current?.abort(), []);

  async function prepare() {
    if (action.current || intent) return;
    const controller = new AbortController();
    action.current = controller;
    const { signal } = controller;
    const indexes = rows.flatMap((row, index) => row.validation || row.verified || row.uncertain ? [] : [index]);
    let cursor = 0;
    setBusy(true);
    setError("");
    async function next() {
      while (cursor < indexes.length && !signal.aborted) {
        const index = indexes[cursor++];
        const row = rows[index];
        const update = (change: Partial<Input>) => {
          if (!signal.aborted) setRows((previous) => previous.map((item, i) => i === index ? { ...item, ...change } : item));
        };
        let target = row.target;
        let requestingTarget = false;
        try {
          if (row.sample) {
            const result = await verifyUpload(row.sample.upload.id, workspace.id, signal);
            if (result.status !== "completed") throw new Error("Sample verification " + label(result.status) + ". Select the sample again if it failed.");
            update({ verified: true, status: "Verified", error: undefined }); continue;
          }
          if (!row.file) throw new Error("Select an input file.");
          if (target && !row.transferred && Date.parse(target.upload.expires_at) <= Date.now()) target = undefined;
          if (!target) {
            update({ status: "Calculating checksum", error: undefined, target: undefined });
            const sha256 = await checksum(row.file, signal);
            requestingTarget = true;
            target = await session.authorized<Target>(`workspaces/${workspace.id}/uploads`, post({
              filename: row.file.name, size: row.file.size, content_type: "image/tiff", sha256,
            }, signal));
            if (target.upload.workspace_id !== workspace.id) throw new Error("The upload is outside this workspace.");
            update({ target });
          }
          if (!row.transferred) {
            update({ status: "Uploading", error: undefined });
            await putFile(target.url, target.headers["Content-Type"], row.file, signal, () => {});
            update({ transferred: true });
          }
          update({ status: "Verifying", error: undefined });
          const upload = await verifyUpload(target.upload.id, workspace.id, signal);
          if (upload.status === "completed") update({ status: "Verified", verified: true });
          else if (upload.status === "failed" || upload.status === "expired") {
            update({ status: "Needs attention", target: undefined, transferred: false,
              error: upload.error_code ? label(upload.error_code) : label(upload.status) });
          } else update({ status: "Needs attention", error: "Verification is pending. Check again." });
        } catch (failure) {
          const uncertain = requestingTarget && !target && (!(failure instanceof ApiError) || failure.status >= 500);
          update({ status: "Needs attention", uncertain,
            error: uncertain ? "The upload target was not confirmed. Wait for any reserved slot to expire before selecting this file again." : message(failure) });
        }
      }
    }
    try { await Promise.all([next(), next()]); }
    finally {
      if (action.current === controller) action.current = null;
      if (!signal.aborted) setBusy(false);
    }
  }

  async function submit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (action.current) return;
    const form = new FormData(event.currentTarget);
    const next = intent ?? {
      key: crypto.randomUUID(), uploadIds: rows.filter(row => row.verified).flatMap(row =>
        row.sample ? [row.sample.upload.id] : row.target ? [row.target.upload.id] : []),
      options: { export_rasters: form.has("rasters"), export_vectors: form.has("vectors"), calculate_area: form.has("area") },
    };
    if (!next.uploadIds.length) return;
    setIntent(next);
    setBusy(true);
    setError("");
    const controller = new AbortController();
    action.current = controller;
    const { signal } = controller;
    try {
      const batch = await session.authorized<Batch>(path, post({ upload_ids: next.uploadIds, options: next.options }, signal, next.key));
      if (!signal.aborted && batch.workspace_id === workspace.id) location.hash = `#/app/${workspace.id}/batches/${batch.id}`;
    } catch (failure) {
      if (!signal.aborted) setError(message(failure));
    } finally {
      if (action.current === controller) action.current = null;
      if (!signal.aborted) setBusy(false);
    }
  }

  function selectFiles(files: File[]) {
    if (busy || choosing || intent || action.current) return;
    const samples = rows.filter(row => row.sample);
    if (files.length + samples.length > fileLimit) { setError(`Select up to ${fileLimit} files.`); return; }
    setError("");
    setRows([...samples, ...files.map((file) => {
      const validation = validateFile(file);
      return { file, validation: validation ?? undefined, status: validation ? "Invalid file" : "Ready to upload" };
    })]);
  }
  const verified = rows.filter((row) => row.verified).length;
  return <section className="gis-panel batch-panel">
    <h2>Stage GeoTIFF inputs</h2>
    <SamplePicker workspace={workspace.id} disabled={busy || Boolean(intent) || rows.length >= fileLimit}
      onBusy={setChoosing} onPrepared={sample => {
        const verified = sample.upload.status === "completed";
        setRows(existing => [...existing.filter(row => row.sample?.sample.id !== sample.sample.id),
          { sample, verified, status: verified ? "Verified" : "Awaiting verification" }]);
      }} />
    <label className="batch-drop" data-dragging={dragging} onDragOver={(event) => {
      event.preventDefault();
      if (!busy && !intent) setDragging(true);
    }} onDragLeave={() => setDragging(false)} onDrop={(event) => {
      event.preventDefault();
      setDragging(false);
      selectFiles(Array.from(event.dataTransfer.files));
    }}>
      <strong>GeoTIFF files</strong><span>Choose or drop up to {fileLimit} files here</span>
      <input type="file" multiple accept=".tif,.tiff" disabled={busy || choosing || Boolean(intent)} onChange={(event) => {
        if (event.target.files?.length) selectFiles(Array.from(event.target.files));
        event.target.value = "";
      }} />
    </label>
    {rows.length > 0 && <ul className="batch-records" aria-label="Selected files">
      {rows.map((row, index) => <li key={index}><strong>{row.file?.name ?? row.sample?.upload.filename}</strong>
        <span>{row.status}</span>{(row.validation || row.error) && <small>{row.validation ?? row.error}</small>}
        <button type="button" aria-label={"Remove " + (row.file?.name ?? row.sample?.sample.name)}
          disabled={busy || choosing || Boolean(intent)} onClick={() => setRows(list => list.filter((_, i) => i !== index))}>Remove</button></li>)}
    </ul>}
    {rows.some((row) => !row.validation && !row.verified && !row.uncertain) && <button disabled={busy || choosing || Boolean(intent)} onClick={() => void prepare()}>
      {rows.some((row) => row.error) ? "Retry unfinished uploads" : "Upload and verify"}
    </button>}
    <form onSubmit={(event) => void submit(event)}>
      <fieldset disabled={busy || Boolean(intent)}>
        <legend>Analysis outputs</legend>
        <label><input type="checkbox" name="rasters" defaultChecked /> Raster artifacts</label>
        <label><input type="checkbox" name="vectors" /> Water-region vectors</label>
        <label><input type="checkbox" name="area" defaultChecked /> Mapped water area</label>
        <p>Enable area only when every input is a north-up EPSG:4326 GeoTIFF within supported geographic bounds.</p>
      </fieldset>
      <button className="account-primary" disabled={busy || choosing || verified === 0}>{intent ? "Retry batch submission" : `Submit ${verified} verified files`}</button>
    </form>
    <p role="status">{verified} of {rows.length} files verified{busy ? " · working" : ""}</p>
    {error && <p role="alert">{error}</p>}
  </section>;
}

export default function Batches({ workspace, id }: { workspace: Workspace; id?: string }) {
  const path = `workspaces/${workspace.id}/batches`;
  const route = `#/app/${workspace.id}/batches`;
  const [data, setData] = useState<Page>();
  const [batch, setBatch] = useState<Batch>();
  const [error, setError] = useState("");
  const [offset, setOffset] = useState(0);
  const [revision, retry] = useState(0);
  const [retrying, setRetrying] = useState<string>();
  const [retryError, setRetryError] = useState("");
  const load = useRef<AbortController | null>(null);
  const retryAction = useRef<AbortController | null>(null);
  useEffect(() => () => retryAction.current?.abort(), []);
  useEffect(() => {
    const controller = new AbortController();
    load.current = controller;
    const { signal } = controller;
    let timer: ReturnType<typeof setTimeout>;
    setError("");
    async function refresh() {
      if (signal.aborted) return;
      try {
        if (id) {
          const result = await session.authorized<Batch>(path + "/" + id, { signal });
          if (signal.aborted) return;
          if (result.workspace_id !== workspace.id || result.id !== id) throw new Error("This batch is outside the selected workspace.");
          setBatch(result);
          if (result.status === "pending" || result.status === "running") timer = setTimeout(refresh, 3000);
        } else {
          const result = await session.authorized<Page>(path + "?offset=" + offset, { signal });
          if (signal.aborted) return;
          setData({ ...result, items: result.items.filter((item) => item.workspace_id === workspace.id) });
        }
        setError("");
      } catch (failure) {
        if (signal.aborted) return;
        setData(undefined);
        setBatch(undefined);
        setError(message(failure));
      }
    }
    void refresh();
    return () => { controller.abort(); clearTimeout(timer); };
  }, [path, id, workspace.id, offset, revision]);

  async function retryChild(analysisId: string) {
    if (!id || retryAction.current) return;
    const controller = new AbortController();
    retryAction.current = controller;
    load.current?.abort();
    setRetrying(analysisId);
    setRetryError("");
    try {
      await session.authorized<Batch>(`${path}/${id}/analyses/${analysisId}/retry`, { method: "POST", signal: controller.signal });
    } catch (failure) {
      if (!controller.signal.aborted) setRetryError(message(failure));
    } finally {
      if (retryAction.current === controller) retryAction.current = null;
      if (!controller.signal.aborted) {
        setRetrying(undefined);
        retry((value) => value + 1);
      }
    }
  }

  return <section className="gis batch-page">
    <header className="gis-header"><div><p>Workspace intelligence / {workspace.name}</p>
      <h1>{id ? "Batch activity" : "Batch processing"}</h1></div>
      {id && <CopilotLink workspace={workspace.id} context={{ batch_id: id }} label="Explain this batch" />}</header>
    {id ? <a href={route}>Back to batch history</a> :
      data && canSubmitAnalysis(workspace.current_member_role) && <BatchForm workspace={workspace} path={path} fileLimit={data.file_limit} />}
    {error && <p role="alert">{error} <button onClick={() => retry(revision + 1)}>Check again</button></p>}
    {!error && !data && !batch && <p role="status">Loading batch records…</p>}
    {batch && <section className="gis-panel batch-panel">
      <h2>{label(batch.status)}</h2>
      <p role="status">{batch.counts.succeeded + batch.counts.failed} of {batch.total} analyses finished · {batch.counts.failed} failed</p>
      <ExportDownload path={`${path}/${batch.id}/summary.csv`} filename={`floodvision-batch-${batch.id}.csv`}
        label="Download batch CSV" format="text/csv" />
      {retryError && <p role="alert">{retryError}</p>}
      <ul className="batch-records" aria-label="Individual analyses">{batch.children.map((child) =>
        <li key={child.analysis_id}><a href={`#/app/${workspace.id}/studio/${child.analysis_id}`}>{child.filename}</a>
          <span>{label(child.status)}</span>{child.error_code && <small>{label(child.error_code)}</small>}
          {child.can_retry && canSubmitAnalysis(workspace.current_member_role) && <button disabled={Boolean(retrying)}
            aria-label={"Retry dispatch for " + child.filename} onClick={() => void retryChild(child.analysis_id)}>
            {retrying === child.analysis_id ? "Retrying…" : "Retry dispatch"}
          </button>}</li>)}</ul>
    </section>}
    {data && <section className="gis-panel batch-panel">
      <h2>Batch history</h2>
      {data.items.length === 0 ? <p>No batches on this page.</p> : <ul className="batch-records">{data.items.map((item) =>
        <li key={item.id}><a href={route + "/" + item.id}>{new Date(item.created_at).toLocaleString()}</a>
          <span>{label(item.status)}</span><small>{item.counts.succeeded + item.counts.failed} of {item.total} finished</small></li>)}</ul>}
      {offset > 0 && <button onClick={() => setOffset(offset - 25)}>Previous page</button>}
      {data.next_offset != null && <button onClick={() => setOffset(data.next_offset ?? 0)}>Next page</button>}
    </section>}
  </section>;
}
