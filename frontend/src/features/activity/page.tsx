import { useEffect, useState } from "react";
import { ApiError } from "../../services/api";
import type { Models } from "../account/session";
import { session, type Workspace } from "../account/store";
import Intelligence from "./intelligence";
import "../../styles/workspace.css";
import "./activity.css";

type Snapshot = Models["ActivitySnapshot"];
type Entry = Models["ActivityEntry"];

export default function Activity({ workspace }: { workspace: Workspace }) {
  const [snapshot, setSnapshot] = useState<Snapshot>();
  const [status, setStatus] = useState("Connecting");
  useEffect(() => {
    const control = new AbortController();
    const { signal } = control;
    const path = `workspaces/${workspace.id}/activity`;
    let retry: ReturnType<typeof setTimeout>;
    let lastId = "";
    const apply = (data: Snapshot) => {
      if (!signal.aborted && data.workspace_id === workspace.id) setSnapshot(data);
    };
    async function connect() {
      try {
        const headers = { Accept: "text/event-stream", ...(lastId ? { "Last-Event-ID": lastId } : {}) };
        const response = await session.authorized<Response>(path + "/stream", { headers, signal });
        if (signal.aborted || !response.body) return;
        const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
        setStatus("Live");
        let buffer = "";
        try {
          while (!signal.aborted) {
            const chunk = await reader.read();
            if (chunk.done) break;
            buffer += chunk.value;
            if (buffer.length > 262144) throw new Error("Activity message exceeded its size limit.");
            let separator: number;
            while ((separator = buffer.indexOf("\n\n")) >= 0) {
              const frame = buffer.slice(0, separator).split("\n");
              buffer = buffer.slice(separator + 2);
              const event = frame.find((line) => line.startsWith("event: "))?.slice(7);
              if (event === "revoked") {
                if (!signal.aborted) { setSnapshot(undefined); setStatus("Workspace access ended"); }
                return;
              }
              if (event === "unavailable" || event === "reauthenticate") throw new Error("Activity stream unavailable.");
              const id = frame.find((line) => line.startsWith("id: "))?.slice(4);
              const data = frame.find((line) => line.startsWith("data: "))?.slice(6);
              if (event === "workspace" && id && id !== lastId && data) { apply(JSON.parse(data)); lastId = id; }
            }
          }
        } finally { void reader.cancel().catch(() => {}); }
        if (!signal.aborted) retry = setTimeout(connect, 1000);
      } catch (error) {
        if (signal.aborted) return;
        if (error instanceof ApiError && [401, 403, 404].includes(error.status)) {
          setSnapshot(undefined);
          setStatus("Workspace access ended");
          return;
        }
        setStatus("Polling");
        try {
          apply(await session.authorized<Snapshot>(path, { signal }));
        } catch (failure) {
          if (signal.aborted) return;
          if (failure instanceof ApiError && [401, 403, 404].includes(failure.status)) {
            setSnapshot(undefined);
            setStatus("Workspace access ended");
            return;
          }
          setStatus("Activity unavailable");
        }
        retry = setTimeout(connect, 8000);
      }
    }
    void connect();
    return () => { control.abort(); clearTimeout(retry); };
  }, [workspace.id]);

  function entries(items: Entry[]) {
    return items.length ? <ul className="activity-list">{items.map((item) => {
      const path = item.kind === "batch" ? `batches/${item.id}` :
        item.analysis_id ? `${item.kind === "report" ? "reports" : "studio"}/${item.analysis_id}` : undefined;
      return <li key={item.id}>
        {path ? <a href={`#/app/${workspace.id}/${path}`}>{item.kind.replaceAll("_", " ")}</a> : <span>{item.kind}</span>}
        <strong>{item.state.replace(/[._]/g, " ")}</strong>
        {item.timestamp && <time dateTime={item.timestamp}>{new Date(item.timestamp).toLocaleString()}</time>}
      </li>;
    })}</ul> : <p>No recent entries.</p>;
  }
  return <section className="gis activity-page">
    <header className="gis-header"><div><p>{workspace.name}</p><h1>Real-time intelligence</h1></div>
      <p role="status">{status}</p></header>
    {snapshot && <div className="activity-console">
      <div className="activity-feed">
      <section className="gis-panel"><h2>Current activity</h2>{entries(snapshot.recent)}</section>
      <section className="gis-panel"><h2>Recent application events</h2>{entries(snapshot.history)}</section>
      </div>
      <div className="activity-monitoring"><Intelligence workspace={workspace} revision={JSON.stringify(snapshot.recent.slice(-24))} /></div>
    </div>}
  </section>;
}
