import { useEffect, useRef, useState, type FormEvent } from "react";
import type { Models } from "../account/session";
import { session, type Workspace } from "../account/store";
import { ApiError } from "../../services/api";
import { clearContext, consumeContext } from "./context";
import { ContextRecordPicker } from "./records";
import "../../styles/workspace.css";
import "./copilot.css";

type Context = Models["CopilotContext"];
type Item = Models["ConversationItem"];
type Detail = Models["ConversationDetail"];
type Question = Models["Question"];

const request = (signal: AbortSignal, method: string, body?: unknown) => ({
  signal, method, ...(body === undefined ? {} : { headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) }),
});
const contextNames: Record<string, string> = {
  analysis_id: "Analysis", batch_id: "Batch", watch_zone_id: "Watch zone", experiment: "Research experiment",
  report: "Report metadata", gis: "GIS layers", layer: "Raster layer", longitude: "Longitude", latitude: "Latitude",
  temporal: "Temporal comparison", overview: "Workspace activity overview", region_id: "Water region",
  region_geometry: "Region geometry revision",
};
const displayValue = (value: Models["Fact"]["value"]) => typeof value === "number"
  ? value.toLocaleString(undefined, { maximumSignificantDigits: 8 }) : String(value);

export default function Copilot({ workspace, account }: { workspace: Workspace; account: string }) {
  const root = `workspaces/${workspace.id}/copilot/`;
  const [context, setContext] = useState<Context>(() => consumeContext(workspace.id, account));
  const [recordLabels, setRecordLabels] = useState<Record<string, string>>({});
  const [items, setItems] = useState<Item[]>([]);
  const [conversation, setConversation] = useState<Detail>();
  const [mode, setMode] = useState("");
  const [offset, setOffset] = useState(0);
  const [revision, refresh] = useState(0);
  const [title, setTitle] = useState("");
  const [text, setText] = useState("");
  const [failed, setFailed] = useState<Question>();
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [renaming, setRenaming] = useState(false);
  const current = useRef<AbortController | null>(null);

  useEffect(() => {
    clearContext();
    return () => current.current?.abort();
  }, []);
  useEffect(() => {
    const control = new AbortController();
    const opts = { signal: control.signal };
    void Promise.all([
      session.authorized<Item[]>(root + "conversations?offset=" + offset, opts),
      session.authorized<Models["ProviderState"]>(root + "provider", opts),
    ]).then(([list, provider]) => {
      if (!control.signal.aborted) { setItems(list); setMode(provider.mode ?? "grounded_local"); }
    }).catch(() => {
      if (!control.signal.aborted) { setItems([]); setConversation(undefined); setError("Copilot is unavailable."); }
    });
    return () => control.abort();
  }, [root, offset, revision]);

  async function run(task: (signal: AbortSignal) => Promise<void>) {
    if (current.current) return;
    const control = new AbortController();
    current.current = control;
    setBusy(true); setError("");
    try { await task(control.signal); }
    catch (failure) {
      if (!control.signal.aborted) {
        if (failure instanceof ApiError && [401, 403, 404].includes(failure.status)) {
          setConversation(undefined); setItems([]); setContext({}); setFailed(undefined);
        }
        setError(failure instanceof ApiError ? failure.detail.message : "The request could not complete.");
      }
    } finally {
      if (current.current === control) {
        current.current = null;
        if (!control.signal.aborted) setBusy(false);
      }
    }
  }

  function choose(item: Item) {
    setRenaming(false);
    setFailed(undefined); setDeleting(false);
    void run(async (signal) => {
      const value = await session.authorized<Detail>(root + "conversations/" + item.id, { signal });
      if (!signal.aborted) { setConversation(value); setTitle(value.title); }
    });
  }
  function ask(question: Question) {
    if (!conversation) return;
    setFailed(question);
    void run(async (signal) => {
      const turn = await session.authorized<Models["Turn"]>(root + "conversations/" + conversation.id + "/turns",
        request(signal, "POST", question));
      if (!signal.aborted) {
        setConversation((previous) => previous && ({ ...previous,
          messages: [...previous.messages.filter((item) => item.id !== turn.id), turn] }));
        setText(""); setFailed(undefined); refresh((value) => value + 1);
      }
    });
  }
  function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const editing = conversation;
    void run(async (signal) => {
      const saved = await session.authorized<Item>(root + "conversations" + (editing ? "/" + editing.id : ""),
        request(signal, editing ? "PATCH" : "POST", { title }));
      if (!signal.aborted) {
        setConversation({ ...saved, messages: editing?.messages ?? [] });
        setTitle(saved.title); setRenaming(false); setOffset(0); refresh((value) => value + 1);
      }
    });
  }

  return <section className="gis copilot">
    <header className="gis-header"><div><p>{workspace.name}</p><h1>FloodVision AI Copilot</h1></div>
      <p>{mode === "grounded_local" ? "Deterministic grounded mode" : mode.replaceAll("_", " ") || "Checking provider"}</p></header>
    {error && <p role="alert">{error}</p>}
    <div className="copilot-workspace">
      <aside className="gis-panel"><h2>Conversations</h2>
        <button type="button" disabled={busy} onClick={() => {
          setConversation(undefined); setTitle(""); setFailed(undefined); setDeleting(false);
        }}>New conversation</button>
        <ul className="copilot-list">{items.map((item) => <li key={item.id}><button type="button" disabled={busy}
          aria-current={conversation?.id === item.id ? "true" : undefined} onClick={() => choose(item)}>{item.title}</button></li>)}</ul>
        {offset > 0 && <button onClick={() => setOffset(offset - 10)}>Previous</button>}
        {items.length === 10 && offset < 20 && <button onClick={() => setOffset(offset + 10)}>Next</button>}
      </aside>
      <section className="gis-panel copilot-main" aria-label="Conversation details">
        <h2>{conversation?.title ?? "Start an analysis conversation"}</h2>
        {(!conversation || renaming) && <form onSubmit={save} className="copilot-title">
          <label>Conversation title<input required maxLength={80} value={title} disabled={busy} onChange={(e) => setTitle(e.target.value)} /></label>
          <button disabled={busy}>{conversation ? "Rename" : "Create conversation"}</button>
          {conversation && <button type="button" onClick={() => { setTitle(conversation.title); setRenaming(false); }}>Cancel rename</button>}
        </form>}
        {conversation && <><div className="copilot-actions">
          {!renaming && <button disabled={busy} onClick={() => setRenaming(true)}>Rename conversation</button>}
          {!deleting ? <button disabled={busy} onClick={() => setDeleting(true)}>Delete conversation</button> : <>
            <button disabled={busy} onClick={() => void run(async (signal) => {
              await session.authorized(root + "conversations/" + conversation.id, request(signal, "DELETE"));
              if (!signal.aborted) {
                setConversation(undefined); setTitle(""); setDeleting(false); setFailed(undefined); refresh((value) => value + 1);
              }
            })}>Confirm deletion</button><button onClick={() => setDeleting(false)}>Cancel</button></>}
        </div>
          {conversation.messages.length === 0 && <p className="copilot-empty">Select workspace evidence and ask a scientific question to start.</p>}
          <ol className="copilot-turns" aria-label="Conversation history">{conversation.messages.map((turn) => <li key={turn.id}>
            <p className="copilot-question">{turn.question}</p><p className="copilot-answer">{turn.answer}</p>
            <div className="copilot-evidence">{turn.evidence.map((source) => <article key={source.source}>
              <h3>{source.title}</h3><p>{source.source}</p>
              {source.facts?.length ? <dl>{source.facts.map((fact, index) => <div key={index}><dt>{fact.label}</dt>
                <dd>{displayValue(fact.value)} {fact.unit}
                  {fact.unit === "%" && typeof fact.value === "number" && fact.value >= 0 && fact.value <= 100 &&
                    <meter aria-label={fact.label} min={0} max={100} value={fact.value} />}
                </dd></div>)}</dl> : null}
              {source.limitation && <p>{source.limitation}</p>}
              {source.link?.startsWith(`#/app/${workspace.id}/`) && <a href={source.link}>Open source</a>}
            </article>)}</div>
          </li>)}</ol>
          <form className="copilot-composer" onSubmit={(event) => {
            event.preventDefault();
            if (text.trim()) ask({ id: crypto.randomUUID(), text: text.trim(), context });
          }}>
            <label>Scientific question<textarea required maxLength={1000} value={text} disabled={busy}
              onChange={(e) => setText(e.target.value)} /></label>
            <button disabled={busy}>Ask Copilot</button>
            {busy && <button type="button" onClick={() => {
              current.current?.abort(); current.current = null; setBusy(false);
            }}>Stop waiting</button>}
            {failed && !busy && <button type="button" onClick={() => ask(failed)}>Retry response</button>}
          </form>
          {busy && <p role="status">Retrieving authorized evidence…</p>}
        </>}
      </section>
      <aside className="gis-panel"><h2>Active context</h2>
        <dl>{Object.entries(context).filter(([, value]) => Boolean(value) || value === 0).map(([key, value]) =>
          <div key={key}><dt>{contextNames[key] ?? key}</dt><dd>{typeof value === "object" ? "Selected acquisition pair"
            : recordLabels[String(value)] ?? (["_id", "region_id"].some((suffix) => key.endsWith(suffix)) ? "Selected record" : String(value))}</dd></div>)}</dl>
        <button onClick={() => setContext({})} disabled={busy}>Clear context</button>
        <details><summary>Select a record</summary>
          <ContextRecordPicker workspace={workspace.id} context={context} disabled={busy} select={(kind, record) => {
            if (record) setRecordLabels((previous) => ({ ...previous, [record.id]: record.label }));
            setContext((previous) => ({ ...previous, [kind]: record?.id ?? null }));
          }} />
        </details>
        <h2>Suggested questions</h2>
        {["Explain the selected evidence.", "How should I interpret model uncertainty?", "Can this evidence establish confirmed flooding?"].map((question) =>
          <button type="button" key={question} disabled={busy || !conversation} onClick={() => setText(question)}>{question}</button>)}
      </aside>
    </div>
  </section>;
}
