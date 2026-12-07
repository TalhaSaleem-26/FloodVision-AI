import { useEffect, useRef, useState } from "react";
import { ApiError } from "../../services/api";
import type { Models } from "../account/session";
import { session } from "../account/store";
import "./sample-picker.css";

export type PreparedSample = { sample: Models["Sample"]; upload: Models["UploadView"] };

export function SamplePicker({ workspace, disabled, onPrepared, onBusy }: {
  workspace: string; disabled: boolean; onPrepared: (result: PreparedSample) => void;
  onBusy: (value: boolean) => void;
}) {
  const [entries, setEntries] = useState<Models["Sample"][]>([]);
  const [selected, setSelected] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [revision, retry] = useState(0);
  const action = useRef<AbortController | null>(null);
  useEffect(() => () => action.current?.abort(), []);
  useEffect(() => {
    const controller = new AbortController();
    session.authorized<Models["Sample"][]>("samples", { signal: controller.signal })
      .then((data) => { if (!controller.signal.aborted) { setEntries(data); setSelected(data[0]?.id ?? ""); setError(""); } })
      .catch(() => { if (!controller.signal.aborted) setError("Sample catalog unavailable."); });
    return () => controller.abort();
  }, [workspace, revision]);
  const sample = entries.find((entry) => entry.id === selected);

  async function choose() {
    if (!sample || action.current || disabled) return;
    const controller = new AbortController();
    action.current = controller;
    setError(""); setBusy(true); onBusy(true);
    try {
      const upload = await session.authorized<Models["UploadView"]>(
        `workspaces/${workspace}/samples/${sample.id}/prepare`, { method: "POST", signal: controller.signal });
      if (upload.workspace_id !== workspace || upload.filename !== sample.filename)
        throw new Error("The prepared source did not match this selection.");
      if (!controller.signal.aborted) onPrepared({ sample, upload });
    } catch (reason) {
      if (!controller.signal.aborted) setError(reason instanceof ApiError ? reason.detail.message : "Could not prepare the sample. Select it again to retry.");
    } finally {
      action.current = null;
      if (!controller.signal.aborted) { setBusy(false); onBusy(false); }
    }
  }

  return <section className="sample-library" aria-label="Sample imagery library">
    <h3>Choose sample imagery</h3>
    <p>Original synthetic SAR inputs on an arbitrary geographic grid. Run the model to obtain predictions.</p>
    {sample && <><div className="sample-strip" role="group" aria-label="Browse synthetic scenes">{entries.map(entry =>
      <button type="button" key={entry.id} aria-pressed={entry.id === selected} disabled={disabled || busy} onClick={() => setSelected(entry.id)}>
        <img src={entry.preview} alt="" width="100" height="100" /><span>{entry.name}</span></button>)}</div>
      <label>Sample scene<select value={selected} disabled={disabled || busy} onChange={e => setSelected(e.target.value)}>
      {entries.map(item => <option key={item.id} value={item.id}>{item.name}{item.epoch && ` · ${item.epoch}`}</option>)}
    </select></label><div className="sample-preview"><img alt="Grayscale VV backscatter from the selected synthetic input" src={sample.preview} width="100" height="100" />
      <div><strong>{sample.name}</strong><p>{sample.description}</p>
        <small>{sample.width} × {sample.height} · {sample.bands.join(" / ")} · {sample.crs}</small></div></div>
      <details><summary>Source and integrity</summary><p>{sample.provenance}. {sample.usage}. {sample.size.toLocaleString()} bytes.
        Bounds (W, S, E, N) {sample.bounds.join(", ")}.</p><code>{sample.sha256}</code></details>
      <button type="button" disabled={disabled || busy} onClick={() => void choose()}>{busy ? "Preparing sample…" : "Use sample"}</button>
    </>}
    {!sample && !error && <p role="status">Loading sample catalog…</p>}
    {error && <p role="alert">{error} {!sample && <button onClick={() => retry(revision + 1)}>Retry catalog</button>}</p>}
  </section>;
}
