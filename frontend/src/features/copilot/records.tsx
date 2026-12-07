import { useEffect, useState } from "react";
import type { Models } from "../account/session";
import { session } from "../account/store";
import { tables } from "../research/domain";

type Context = Models["CopilotContext"];
type Kind = "analysis_id" | "batch_id" | "watch_zone_id" | "experiment";
type RecordOption = { id: string; label: string };
const kinds: Record<Kind, string> = {
  analysis_id: "Analysis", batch_id: "Batch", watch_zone_id: "Watch zone", experiment: "Research experiment",
};
const date = (value: string) => new Date(value).toLocaleString();
const status = (value: string) => value.replaceAll("_", " ");
const experiments = [
  ...tables.architecture.rows.filter((row) => row.experiment_id !== "EXP003").map((row) => ({
    id: String(row.experiment_id), label: `${row.experiment_id} · ${row.architecture}`,
  })),
  ...tables.ablation.rows.map((row) => ({
    id: String(row.experiment), label: `${row.experiment} · Baseline CNN · ${row.loss_function}`,
  })),
];

async function loadRecords(kind: Kind, workspace: string, offset: number, signal: AbortSignal) {
  const base = `workspaces/${workspace}/`;
  if (kind === "analysis_id") {
    const result = await session.authorized<Models["AnalysisPage"]>(
      "analyses?" + new URLSearchParams({ workspace_id: workspace, offset: String(offset) }), { signal });
    return { next: result.next_offset, records: result.items.filter((item) => item.workspace_id === workspace)
      .map((item) => ({ id: item.id, label: `${item.source_filename ?? "SAR analysis"} · ${date(item.created_at)} · ${status(item.status)}` })) };
  }
  if (kind === "batch_id") {
    const result = await session.authorized<Models["BatchPage"]>(base + "batches?offset=" + offset, { signal });
    return { next: result.next_offset, records: result.items.filter((item) => item.workspace_id === workspace)
      .map((item) => ({ id: item.id, label: `Batch · ${date(item.created_at)} · ${item.total} files · ${status(item.status)}` })) };
  }
  if (kind === "watch_zone_id") {
    const zones = await session.authorized<Models["ZoneView"][]>(base + "watch-zones", { signal });
    return { next: null, records: zones.filter((zone) => zone.workspace_id === workspace)
      .map((zone) => ({ id: zone.id, label: zone.name })) };
  }
  return { next: null, records: experiments };
}

export function ContextRecordPicker({ workspace, context, disabled, select }: {
  workspace: string; context: Context; disabled: boolean;
  select: (kind: Kind, record: RecordOption | null) => void;
}) {
  const [kind, setKind] = useState<Kind>("analysis_id");
  return <div className="copilot-picker">
    <label>Record type<select value={kind} disabled={disabled} onChange={(event) => setKind(event.target.value as Kind)}>
      {Object.entries(kinds).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
    </select></label>
    <RecordSearch key={workspace + kind} {...{ workspace, kind, disabled }} value={context[kind]} select={(record) => select(kind, record)} />
  </div>;
}

function RecordSearch({ workspace, kind, value, disabled, select }: {
  workspace: string; kind: Kind; value?: string | null; disabled: boolean; select: (record: RecordOption | null) => void;
}) {
  const [query, setQuery] = useState("");
  const [records, setRecords] = useState<RecordOption[]>([]);
  const [offset, setOffset] = useState(0);
  const [next, setNext] = useState<number | null>(null);
  const [attempt, retry] = useState(0);
  const [state, setState] = useState<"loading" | "ready" | "error">("loading");
  useEffect(() => {
    const controller = new AbortController();
    void loadRecords(kind, workspace, offset, controller.signal).then((result) => {
      if (controller.signal.aborted) return;
      setRecords((previous) => offset === 0 ? result.records : [...new Map(
        [...previous, ...result.records].map((record) => [record.id, record]),
      ).values()]);
      setNext(result.next);
      setState("ready");
    }).catch(() => {
      if (controller.signal.aborted) return;
      setRecords([]);
      setState("error");
    });
    return () => controller.abort();
  }, [kind, workspace, offset, attempt]);

  const matches = records.filter((record) => record.label.toLocaleLowerCase().includes(query.trim().toLocaleLowerCase()));
  return <>
    <label>Search loaded records<input type="search" value={query} disabled={disabled}
      onChange={(event) => setQuery(event.target.value)} /></label>
    {state === "loading" && <p role="status">Loading records…</p>}
    {state === "error" && <p role="alert">Records are unavailable. <button type="button" disabled={disabled}
      onClick={() => { setOffset(0); setState("loading"); retry((count) => count + 1); }}>Try again</button></p>}
    {state === "ready" && matches.length === 0 && <p role="status">No matching records on the loaded pages.</p>}
    {matches.length > 0 && state === "ready" && <ul className="copilot-list copilot-record-results">
      {matches.map((record) => <li key={record.id}><button type="button" disabled={disabled}
        aria-pressed={value === record.id} onClick={() => select(record)}>{record.label}</button></li>)}
    </ul>}
    {state === "ready" && next !== null && <button type="button" disabled={disabled}
      onClick={() => { setState("loading"); setOffset(next); }}>Load more records</button>}
    {value && <button type="button" disabled={disabled} onClick={() => select(null)}>Remove {kinds[kind].toLowerCase()}</button>}
  </>;
}
