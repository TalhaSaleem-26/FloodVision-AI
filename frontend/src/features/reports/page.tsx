import { CopilotLink } from "../copilot/context";
import { lazy, Suspense, useEffect, useRef, useState } from "react";
import { ApiError } from "../../services/api";
import { canSubmitAnalysis, session, type Workspace } from "../account/store";
import type { Models } from "../account/session";
import { downloadBlob, errorLabel, exportBlob, ExportDownload } from "./downloads";
import "../../styles/workspace.css";
import "./reports.css";

type Report = Models["ReportView"];
type Artifact = Models["ArtifactView"];
const states = { not_generated: "Ready to generate", generating: "Generating", failed: "Generation failed", ready: "Report ready" };
const PdfPreview = lazy(() => import("./pdf-preview"));
const products: Record<string, string> = {
  water_mask: "Canonical mask GeoTIFF",
  water_probability: "Canonical probability GeoTIFF",
  water_regions_original: "Original region GeoJSON",
  water_regions_simplified: "Simplified region GeoJSON",
  manifest: "Canonical artifact manifest",
};

function History({ workspace }: { workspace: Workspace }) {
  const [offset, setOffset] = useState(0);
  const [retry, setRetry] = useState(0);
  const [page, setPage] = useState<Models["AnalysisPage"]>();
  const [error, setError] = useState("");
  useEffect(() => {
    const controller = new AbortController();
    const { signal } = controller;
    setPage(undefined);
    setError("");
    const query = new URLSearchParams({ workspace_id: workspace.id, status: "succeeded", offset: String(offset) });
    void session.authorized<Models["AnalysisPage"]>("analyses?" + query, { signal }).then((data) => {
      if (!signal.aborted) setPage({ ...data, items: data.items.filter((item) => item.workspace_id === workspace.id) });
    }).catch((failure) => { if (!signal.aborted) setError(errorLabel(failure)); });
    return () => controller.abort();
  }, [workspace.id, offset, retry]);
  return <section className="gis-panel report-panel">
    <h2>Completed analyses</h2>
    {error && <p role="alert">{error} <button onClick={() => setRetry((value) => value + 1)}>Try again</button></p>}
    {!error && !page && <p role="status">Loading completed analyses…</p>}
    {page?.items.length === 0 && <p>No completed analyses are available on this page.</p>}
    <ul className="report-records">{page?.items.map((item) => <li key={item.id}>
      <a href={`#/app/${workspace.id}/reports/${item.id}`}>{item.source_filename ?? item.id}</a>
      <span>{item.completed_at ? new Date(item.completed_at).toLocaleString() : "Completion time unavailable"}</span>
    </li>)}</ul>
    {offset > 0 && <button onClick={() => setOffset(Math.max(0, offset - 25))}>Previous page</button>}
    {page?.next_offset != null && <button onClick={() => setOffset(page.next_offset ?? 0)}>Next page</button>}
  </section>;
}

function Detail({ workspace, id }: { workspace: Workspace; id: string }) {
  const path = "analyses/" + id;
  const [record, setRecord] = useState<{ analysis: Models["AnalysisView"]; artifacts: Artifact[] }>();
  const [report, setReport] = useState<Report>();
  const [error, setError] = useState("");
  const [working, setWorking] = useState("");
  const [refresh, setRefresh] = useState(0);
  const [preview, setPreview] = useState<Blob>();
  const action = useRef<AbortController | null>(null);
  useEffect(() => () => action.current?.abort(), []);

  useEffect(() => {
    const controller = new AbortController();
    const { signal } = controller;
    let timer: ReturnType<typeof setTimeout>;
    const load = () => session.authorized<Report>(path + "/report", { signal });
    async function poll() {
      try {
        const response = await load();
        if (signal.aborted) return;
        if (response.workspace_id !== workspace.id || response.analysis_id !== id) throw new Error("Unexpected report.");
        setReport(response);
        if (response.state === "generating") timer = setTimeout(poll, 2500);
      } catch (failure) {
        if (!signal.aborted) { setError(errorLabel(failure)); setReport(undefined); setRecord(undefined); setPreview(undefined); }
      }
    }
    async function start() {
      try {
        const [analysis, artifacts] = await Promise.all([
          session.authorized<Models["AnalysisView"]>(path, { signal }),
          session.authorized<Artifact[]>(path + "/artifacts", { signal }),
        ]);
        if (signal.aborted) return;
        if (analysis.workspace_id !== workspace.id || analysis.id !== id) throw new Error("Unexpected analysis.");
        setRecord({ analysis, artifacts });
        await poll();
      } catch (failure) {
        if (!signal.aborted) { setError(errorLabel(failure)); setReport(undefined); setRecord(undefined); setPreview(undefined); }
      }
    }
    void start();
    return () => { controller.abort(); clearTimeout(timer); };
  }, [path, id, workspace.id, refresh]);

  async function run(name: string, task: (signal: AbortSignal) => Promise<void>) {
    if (action.current) return;
    const controller = new AbortController();
    action.current = controller;
    setError("");
    setWorking(name);
    try { await task(controller.signal); }
    catch (failure) {
      if (!controller.signal.aborted) {
        setError(errorLabel(failure));
        if (failure instanceof ApiError && [401, 403, 404].includes(failure.status)) {
          setRecord(undefined); setReport(undefined); setPreview(undefined);
        }
      }
    }
    finally {
      action.current = null;
      if (!controller.signal.aborted) setWorking("");
    }
  }

  function generate() {
    return run("Generating report…", async (signal) => {
      const updated = await session.authorized<Report>(path + "/report", { method: "POST", signal });
      if (signal.aborted) return;
      if (updated.analysis_id !== id || updated.workspace_id !== workspace.id) throw new Error("Unexpected report.");
      setReport(updated);
      if (updated.state === "generating") setRefresh((value) => value + 1);
    });
  }

  function pdf(download: boolean) {
    return run("Retrieving PDF…", async (signal) => {
      const contents = await exportBlob(path + "/report/pdf", "application/pdf", signal);
      if (signal.aborted) return;
      if (download) downloadBlob(contents, `floodvision-${report?.id ?? id}.pdf`);
      else setPreview(contents);
    });
  }

  function artifactDownload(artifact: Artifact) {
    return run("Preparing artifact…", async (signal) => {
      const grant = await session.authorized<Models["ArtifactDownload"]>(path + "/artifacts/" + artifact.id + "/download", { signal });
      if (signal.aborted) return;
      const url = new URL(grant.url);
      if (url.protocol !== "https:" && !(url.protocol === "http:" && ["localhost", "127.0.0.1", "[::1]"].includes(url.hostname))) {
        throw new Error("Invalid storage origin.");
      }
      const link = document.createElement("a");
      link.href = url.href;
      link.target = "_blank";
      link.rel = "noopener noreferrer";
      link.click();
    });
  }

  const writable = canSubmitAnalysis(workspace.current_member_role);
  return <>
    <nav className="report-actions" aria-label="Report navigation">
      <a href={`#/app/${workspace.id}/reports`}>Back to reports</a>
      {record && <a href={`#/app/${workspace.id}/studio/${id}`}>Open analysis</a>}
    </nav>
    {error && <p role="alert">{error} <button onClick={() => { setError(""); setRefresh((value) => value + 1); }}>Refresh status</button></p>}
    {!error && !record && <p role="status">Loading analysis and report…</p>}
    {record && <div className="report-workbench">
      <section className="gis-panel report-panel report-document">
        <h2>Scientific PDF</h2>
        <p className="report-provenance">Model {record.analysis.model_version} · {new Date(record.analysis.created_at).toLocaleString()}</p>
        {report && <p role="status">{working || states[report.state]}</p>}
        {report?.state === "not_generated" && !writable && <p>A workspace editor or owner can generate this report.</p>}
        {report?.state === "failed" && <p>{report.can_retry ? "Generation can be retried." : "The report has reached its generation limit."}</p>}
        <div className="report-actions">
          {writable && record.analysis.status === "succeeded" && report && (report.state === "not_generated" || report.can_retry) &&
            <button className="account-primary" disabled={Boolean(working)} onClick={() => void generate()}>
              {report.can_retry ? "Retry report generation" : "Generate PDF"}
            </button>}
          {report?.state === "ready" && <>
            <button disabled={Boolean(working)} onClick={() => preview ? setPreview(undefined) : void pdf(false)}>
              {preview ? "Close preview" : "Preview PDF"}
            </button>
            <button className="account-primary" disabled={Boolean(working)} onClick={() => void pdf(true)}>Download PDF</button>
          </>}
        </div>
        <details><summary>Report sections</summary><ul>
          <li>Analysis, model and raster provenance</li><li>Available scientific measurements and canonical mask visualization</li>
          <li>Processing timings, quality warnings and artifact integrity</li><li>Scientific limitations</li>
        </ul></details>
        {preview && <Suspense fallback={<p role="status">Loading PDF viewer…</p>}><PdfPreview contents={preview} /></Suspense>}
      </section>
      <section className="gis-panel report-panel">
        <h2>Scientific exports</h2>
        <p>Canonical exports preserve the output files recorded by the analysis worker.</p>
        <ul className="report-records">
          {record.artifacts.filter((item) => products[item.kind]).map((item) => <li key={item.id}>
          <div><strong>{products[item.kind]}</strong><small>{item.filename} · {(item.size_bytes / 1024).toLocaleString(undefined, {maximumFractionDigits:1})} KiB</small>
            <details><summary>File integrity</summary><small>SHA-256</small><code style={{overflowWrap:"anywhere"}}>{item.sha256}</code></details></div>
            <button disabled={Boolean(working)} onClick={() => void artifactDownload(item)}
              aria-label={"Download " + products[item.kind]}>Download</button>
          </li>)}
        </ul>
        {record.artifacts.length === 0 && <p>Canonical artifacts are unavailable for this analysis.</p>}
        <ExportDownload path={path + "/exports/summary.json"} filename={`floodvision-${id}.json`}
          label="Download analysis summary JSON" format="application/json" />
      </section>
      {record.artifacts.some((item) => item.kind === "water_mask" && item.size_bytes <= 24 * 1024 ** 2) && <section className="gis-panel report-panel">
        <h2>Visualization export</h2>
        <p>The PNG is a display image of the canonical mask. The GeoTIFF contains the scientific grid.</p>
        <ExportDownload path={path + "/exports/mask-preview.png"} filename={`floodvision-mask-preview-${id}.png`}
          label="Download mask snapshot PNG" format="image/png" />
      </section>}
    </div>}
  </>;
}

export default function Reports({ workspace, id }: { workspace: Workspace; id?: string }) {
  return <section className="gis reports-page">
    <header className="gis-header"><div><p>Workspace intelligence / {workspace.name}</p>
      <h1>Reports and exports</h1></div>
      <CopilotLink workspace={workspace.id} context={id ? { analysis_id: id, report: true } : {}}
        label={id ? "Explain this report" : "Open scientific Copilot"} /></header>
    {id ? <Detail id={id} workspace={workspace} /> : <History workspace={workspace} />}
  </section>;
}
