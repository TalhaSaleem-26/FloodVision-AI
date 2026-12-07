import { lazy, Suspense, useEffect, useRef, useState, useSyncExternalStore, type FormEvent } from "react";
import { Provider } from "react-redux";
import { ApiError } from "../../services/api";
import { Modal } from "../../components/components";
import { useTheme, themes } from "../../app/theme";
import { canManage, roles, session, store, workspaceApi as api, type Role, type Workspace } from "./store";
import { navigate, safeReturn, uuidPattern, workspaceRoute } from "./navigation";
import "./account.css";

const Dashboard = lazy(() => import("../dashboard/page"));
const Studio = lazy(() => import("../studio/page"));
const Explorer = lazy(() => import("../explorer/page"));
const Analytics = lazy(() => import("../analytics/page"));
const Batches = lazy(() => import("../batches/page"));
const Research = lazy(() => import("../research/page"));
const Reports = lazy(() => import("../reports/page"));
const Activity = lazy(() => import("../activity/page"));
const Temporal = lazy(() => import("../temporal/page"));
const Copilot = lazy(() => import("../copilot/page"));

function ErrorNote({ error }: { error: unknown }) {
  if (!error) return null;
  const detail = error instanceof ApiError ? error.detail : error;
  const message = typeof detail === "object" && detail && "message" in detail && typeof detail.message === "string"
    ? detail.message : "The request could not be completed. Try again.";
  const id = typeof detail === "object" && detail && "request_id" in detail && typeof detail.request_id === "string" ? detail.request_id : "";
  return <p className="account-error" role="alert">{message}{id && <small> Request ID {id}</small>}</p>;
}
function Credentials({ registration, next }: { registration: boolean; next: string }) {
  const [reveal, setReveal] = useState(false);
  const [error, setError] = useState<unknown>();
  const [busy, setBusy] = useState(false);
  const [mismatch, setMismatch] = useState(false);
  const pending = useRef(false);
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (pending.current) return;
    const form = event.currentTarget;
    const data = new FormData(form);
    const email = String(data.get("email")).trim();
    const password = String(data.get("password"));
    setMismatch(false);
    setError(undefined);
    if (registration && password !== data.get("confirm")) {
      setMismatch(true);
      form.querySelector<HTMLInputElement>("#account-confirm")?.focus();
      return;
    }
    pending.current = true;
    setBusy(true);
    try {
      if (registration) await session.register({ email, password, display_name: String(data.get("name")).trim() });
      await session.signIn({ email, password });
      if (session.snapshot().phase === "authenticated") navigate(next, true);
    } catch (failure) { setError(failure); }
    finally { pending.current = false; setBusy(false); }
  }
  return <div className="credentials-layout">
    <div className="account-illustration"><img src="/earth-hero-small.webp" alt="" width="400" height="400" /><p>Satellite radar research and geospatial analysis</p></div>
    <section className="account-card">
      <h1>{registration ? "Create an account" : "Sign in"}</h1>
      <p>{registration ? "Create an account to set up or join a workspace." : "Access your authorized research workspaces."}</p>
      <ErrorNote error={error} />
      <form onSubmit={submit}>
        {registration && <label>Display name<input name="name" autoComplete="name" required maxLength={100} pattern=".*\S.*" /></label>}
        <label>Email<input name="email" type="email" autoComplete="username" required maxLength={254} /></label>
        <label htmlFor="account-password">Password</label>
        <div className="password-field"><input id="account-password" name="password" type={reveal ? "text" : "password"}
          required minLength={registration ? 15 : 1} maxLength={128} autoComplete={registration ? "new-password" : "current-password"}
          aria-describedby={registration ? "password-policy" : undefined} /><button type="button" onClick={() => setReveal(!reveal)}>{reveal ? "Hide password" : "Show password"}</button></div>
        {registration && <><p id="password-policy">Use 15 to 128 characters.</p><label>Confirm password
          <input id="account-confirm" name="confirm" type="password" required autoComplete="new-password"
            aria-invalid={mismatch || undefined} aria-describedby={mismatch ? "confirm-error" : undefined} /></label>
          {mismatch && <p id="confirm-error" role="alert">Passwords must match.</p>}</>}
        <button className="account-primary" disabled={busy}>{registration ? "Create account" : "Sign in"}</button>
        {busy && <span role="status">Contacting the account service…</span>}
      </form>
      <a href={registration ? "#/login" : "#/register"}>{registration ? "Already have an account? Sign in" : "Create an account"}</a>
    </section>
  </div>;
}

function WorkspaceForm({ current, saved }: { current?: Workspace; saved: (id: string) => void }) {
  const [create, creating] = api.useCreateMutation();
  const [update, updating] = api.useUpdateMutation();
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const fields = new FormData(event.currentTarget);
    const name = String(fields.get("name")).trim();
    const description = String(fields.get("description")).trim() || null;
    if (!name || creating.isLoading || updating.isLoading) return;
    void (current ? update({ id: current.id, body: { name, description } }) : create({ name, description }))
      .unwrap().then(({ id }) => saved(id), () => undefined);
  }
  return <form onSubmit={submit}>
    <ErrorNote error={creating.error ?? updating.error} />
    <label>Workspace name<input name="name" defaultValue={current?.name} required maxLength={100} pattern=".*\S.*" /></label>
    <label>Description<textarea name="description" defaultValue={current?.description ?? ""} maxLength={1000} rows={3} /></label>
    <button className="account-primary" disabled={creating.isLoading || updating.isLoading}>{current ? "Save workspace" : "Create workspace"}</button>
  </form>;
}
function List({ active, open }: { active?: string; open: (id: string) => void }) {
  const [offset, setOffset] = useState(0);
  const list = api.useListQuery(offset);
  return <div>
    {list.isFetching && <p role="status">Loading workspaces…</p>}
    <ErrorNote error={list.error} />
    {list.isError && <button onClick={() => void list.refetch()}>Retry workspace list</button>}
    {list.currentData?.items.length === 0 && <p>No workspaces are available on this page.</p>}
    <ul className="workspace-list">{list.currentData?.items.map((workspace) => <li key={workspace.id}>
      <button onClick={() => open(workspace.id)} aria-current={active === workspace.id ? "true" : undefined}>{workspace.name} <span>{workspace.current_member_role}</span></button>
    </li>)}</ul>
    {offset > 0 && <button onClick={() => setOffset(offset - 25)}>Previous page</button>}
    {list.currentData?.next_offset != null && <button onClick={() => setOffset(list.currentData!.next_offset!)}>Next page</button>}
  </div>;
}

function Roles({ initial = "viewer" }: { initial?: Role }) {
  return <label>Role<select name="role" aria-label="Role" defaultValue={initial}>{roles.map((role) => <option key={role}>{role}</option>)}</select></label>;
}
function Members({ id, self, denied }: { id: string; self: string; denied: () => void }) {
  const [offset, setOffset] = useState(0);
  const roster = api.useMembersQuery({ id, offset });
  const [add, adding] = api.useAddMutation();
  const [change, changing] = api.useChangeMutation();
  const [target, setTarget] = useState<{ user: string; role?: Role }>();
  const opener = useRef<HTMLElement | null>(null);
  const error = roster.error ?? adding.error ?? changing.error;
  const status = error && "status" in error ? error.status : undefined;
  useEffect(() => { if (status === 403 || status === 404) denied(); }, [status, denied]);
  function close() { setTarget(undefined); requestAnimationFrame(() => opener.current?.focus()); }
  return <section className="account-card">
    <h2>Members</h2>
    <p>Add an existing account by its user ID. Members can find their own ID in Account settings.</p>
    <ErrorNote error={roster.error ?? adding.error ?? (target ? undefined : changing.error)} />
    <form onSubmit={(event) => {
      event.preventDefault();
      const form = event.currentTarget;
      const fields = new FormData(form);
      if (!adding.isLoading) void add({ id, body: { user_id: String(fields.get("user")), role: fields.get("role") as Role } })
        .unwrap().then(() => form.reset(), () => undefined);
    }}>
      <label>User ID<input name="user" required pattern={uuidPattern} placeholder="Account UUID" /></label>
      <Roles /><button className="account-primary" disabled={adding.isLoading}>Add member</button>
    </form>
    {roster.isFetching && <p role="status">Loading members…</p>}
    {!roster.isError && <ul className="member-list">{roster.currentData?.items.map((member) => <li key={member.user_id}>
      <div><strong>{member.user_id === self && "You · "}{member.role}</strong><div>{member.user_id}</div><small>Added <time dateTime={member.created_at}>{new Date(member.created_at).toLocaleDateString()}</time></small></div>
      <form onSubmit={(event) => {
        event.preventDefault();
        const role = new FormData(event.currentTarget).get("role") as Role;
        opener.current = document.activeElement as HTMLElement;
        changing.reset();
        setTarget({ user: member.user_id, role });
      }}><Roles key={member.role} initial={member.role} /><button>Change role</button>
        <button type="button" onClick={(event) => { opener.current = event.currentTarget; changing.reset(); setTarget({ user: member.user_id }); }}>Remove member</button></form>
    </li>)}</ul>}
    {offset > 0 && <button onClick={() => setOffset(offset - 25)}>Previous members</button>}
    {roster.currentData?.next_offset != null && <button onClick={() => setOffset(roster.currentData!.next_offset!)}>Next members</button>}
    {target && <Modal id="member-change" heading={target.role ? "Confirm role change" : "Confirm member removal"} close={close}>
      <p>{target.role ? `Change the account to ${target.role}?` : "Remove this account’s workspace access?"}</p>
      <ErrorNote error={changing.error} />
      <button disabled={changing.isLoading} onClick={() => void change({ id, ...target }).unwrap().then(close, () => undefined)}>Confirm</button>
      <button onClick={close}>Cancel</button>
    </Modal>}
  </section>;
}

function WorkspaceDetail({ id, members, dashboard, studio, explorer, analytics, batches, research, reports, activity, temporal, analysis, self }: { id: string; members: boolean; dashboard: boolean; studio: boolean; explorer: boolean; analytics: boolean; batches: boolean; research: boolean; reports: boolean; activity: boolean; temporal: boolean; analysis?: string; self: string }) {
  const detail = api.useDetailQuery(id);
  const workspace = detail.currentData;
  if (detail.isError) return <section className="account-card"><h1>Workspace unavailable</h1><ErrorNote error={detail.error} /><a href="#/app">Choose an authorized workspace</a></section>;
  if (!workspace) return <p role="status">Checking workspace access…</p>;
  if (studio) return <Suspense fallback={<p role="status">Loading Analysis Studio…</p>}><Studio workspace={workspace} id={analysis} /></Suspense>;
  if (explorer) return <Suspense fallback={<p role="status">Loading GIS Explorer…</p>}><Explorer key={analysis ?? "picker"} workspace={workspace} id={analysis} /></Suspense>;
  if (analytics) return <Suspense fallback={<p role="status">Loading analytics…</p>}><Analytics workspace={workspace} /></Suspense>;
  if (batches) return <Suspense fallback={<p role="status">Loading batches…</p>}><Batches key={analysis ?? "history"} workspace={workspace} id={analysis} /></Suspense>;
  if (research) return <Suspense fallback={<p role="status">Loading research evidence…</p>}><Research workspaceId={id} /></Suspense>;
  if (reports) return <Suspense fallback={<p role="status">Loading reports…</p>}><Reports key={analysis ?? "history"} workspace={workspace} id={analysis} /></Suspense>;
  if (activity) return <Suspense fallback={<p role="status">Loading activity…</p>}><Activity workspace={workspace} /></Suspense>;
  if (temporal) return <Suspense fallback={<p role="status">Loading comparisons…</p>}><Temporal workspace={workspace} /></Suspense>;
  if (location.hash === `#/app/${id}/copilot`) return <Suspense fallback={<p role="status">Loading Copilot…</p>}><Copilot workspace={workspace} account={self} /></Suspense>;
  if (dashboard) return <Suspense fallback={<p role="status">Loading dashboard…</p>}><Dashboard workspace={workspace} account={self} denied={detail.refetch} /></Suspense>;
  const owner = canManage(workspace.current_member_role);
  return <><section className="account-card"><h1>{workspace.name}</h1><p>Workspace role <strong>{workspace.current_member_role}</strong></p>
    {workspace.description && <p>{workspace.description}</p>}
    <nav className="workspace-launch" aria-label="Workspace tools">
    <a href={`#/app/${id}/dashboard`}>Intelligence dashboard</a>
    <a href={`#/app/${id}/studio`}>Analysis Studio</a>
    <a href={`#/app/${id}/explorer`}>GIS Explorer</a>
    <a href={`#/app/${id}/analytics`}>Analysis analytics</a>
    <a href={`#/app/${id}/batches`}>Batch processing</a>
    <a href={`#/app/${id}/research`}>Research Intelligence Center</a>
    <a href={`#/app/${id}/reports`}>Reports and exports</a>
    </nav>
    {owner && <nav className="account-nav" aria-label="Workspace settings"><a href={`#/app/${id}`}>Workspace details</a><a href={`#/app/${id}/members`}>Manage members</a></nav>}
    {members && !owner && <p role="status">Member administration requires an owner role.</p>}
    {!members && <aside className="workspace-start"><h2>Run a sample analysis</h2>
      <p>Choose a synthetic river scene in Studio, submit the verified input, then open the result in GIS or Reports.</p>
      <a href={`#/app/${id}/studio`}>Browse sample imagery</a></aside>}
    {!members && owner && <details className="workspace-settings"><summary>Edit workspace settings</summary><WorkspaceForm key={workspace.updated_at} current={workspace} saved={() => undefined} /></details>}
  </section>{members && owner && <Members id={id} self={self} denied={detail.refetch} />}</>;
}
function AccountSettings({ user }: { user: NonNullable<ReturnType<typeof session.snapshot>["user"]> }) {
  return <section className="account-card"><h1>Account settings</h1><dl><dt>Display name</dt><dd>{user.display_name}</dd>
    <dt>Email</dt><dd>{user.email}</dd><dt>User ID</dt><dd>{user.id}</dd></dl><p>Theme preferences apply to this browser.</p><Theme /></section>;
}
function Theme() {
  const { theme, setTheme } = useTheme();
  return <label>Theme<select value={theme} onChange={(event) => {
    const next = themes.find((value) => value === event.target.value);
    if (next) setTheme(next);
  }}>{themes.map((value) => <option key={value}>{value}</option>)}</select></label>;
}
function Account() {
  const [hash, setHash] = useState(location.hash);
  const [switching, setSwitching] = useState(false);
  const [compact, setCompact] = useState(false);
  const [navigation, setNavigation] = useState(false);
  const navigationButton = useRef<HTMLButtonElement>(null);
  const [returnTo, setReturnTo] = useState("#/app");
  const [notice, setNotice] = useState("");
  const switcher = useRef<HTMLButtonElement>(null);
  const main = useRef<HTMLElement>(null);
  const snapshot = useSyncExternalStore(session.subscribe, session.snapshot);
  const isAuthRoute = hash === "#/login" || hash === "#/register";
  const authorized = Boolean(snapshot.user) && (snapshot.phase === "authenticated" || snapshot.phase === "refreshing");
  useEffect(() => { void session.restore(); }, []);
  useEffect(() => {
    const changed = () => { setHash(location.hash); requestAnimationFrame(() => main.current?.focus()); };
    addEventListener("hashchange", changed);
    return () => removeEventListener("hashchange", changed);
  }, []);
  useEffect(() => {
    if (!isAuthRoute && (snapshot.phase === "anonymous" || snapshot.phase === "expired")) {
      setReturnTo(safeReturn(hash));
      if (snapshot.phase === "expired") setNotice("Your session expired. Sign in to continue.");
      navigate("#/login", true);
    }
    if (isAuthRoute && snapshot.phase === "authenticated") navigate(returnTo, true);
  }, [snapshot.phase, isAuthRoute, hash, returnTo]);
  const workspace = workspaceRoute.exec(hash);
  const close = () => { setSwitching(false); requestAnimationFrame(() => switcher.current?.focus()); };
  const open = (id: string) => { setSwitching(false); navigate("#/app/" + id + (hash === "#/app/samples" ? "/studio" : "")); };
  const destinations = [
    ["Workspaces", "#/app", "▦"],
    ...(workspace ? [["Intelligence", `#/app/${workspace[1]}/dashboard`, "◈"]] : []),
    ...(workspace ? [["Analysis Studio", `#/app/${workspace[1]}/studio`, "⊞"]] : []),
    ...(workspace ? [["GIS Explorer", `#/app/${workspace[1]}/explorer`, "⌖"]] : []),
    ...(workspace ? [["Analytics", `#/app/${workspace[1]}/analytics`, "▥"]] : []),
    ...(workspace ? [["Batches", `#/app/${workspace[1]}/batches`, "▤"]] : []),
    ...(workspace ? [["Research", `#/app/${workspace[1]}/research`, "◇"]] : []),
    ...(workspace ? [["Reports", `#/app/${workspace[1]}/reports`, "▧"]] : []),
    ...(workspace ? [["Live activity", `#/app/${workspace[1]}/activity`, "◉"]] : []),
    ...(workspace ? [["Temporal change", `#/app/${workspace[1]}/temporal`, "◫"]] : []),
    ...(workspace ? [["AI Copilot", `#/app/${workspace[1]}/copilot`, "✧"]] : []),
    ["Account settings", "#/app/settings", "⚙"],
  ];
  const links = (close?: () => void) => destinations.map(([label, href, icon]) =>
    <a href={href} key={href} title={label} aria-current={hash === href ? "page" : undefined} onClick={close}>
      <span aria-hidden="true">{icon}</span><span className="rail-label">{label}</span>
    </a>);
  return <div className={`account-site${authorized ? " account-shell" : ""}${compact ? " account-shell--compact" : ""}`}>
    <a className="skip" href="#account-main" onClick={(event) => { event.preventDefault(); main.current?.focus(); }}>Skip to content</a>
    <header><a className="account-brand" href="/"><span className="account-brand-mark" aria-hidden="true">◈</span>FloodVision-AI</a><nav className="account-nav" aria-label="Account navigation">
      {authorized ? <><button className="account-mobile-nav" ref={navigationButton} aria-haspopup="dialog" onClick={() => setNavigation(true)}>Menu</button><a href="#/app">Workspaces</a><button ref={switcher} aria-haspopup="dialog" onClick={() => setSwitching(true)}>Switch workspace</button>
        <a className="account-desktop-action" href="#/app/settings">Account settings</a><button className="account-desktop-action" onClick={() => { setSwitching(false); void session.signOut(); }}>Sign out</button></>
        : <><a href="#/login">Sign in</a><a href="#/register">Register</a><Theme /></>}
    </nav></header>
    {authorized && <aside className="account-rail"><nav aria-label="Workspace destinations">{links()}</nav>
      <button aria-expanded={!compact} aria-label={compact ? "Expand sidebar" : "Collapse sidebar"} onClick={() => setCompact(!compact)}>{compact ? "»" : "Collapse sidebar"}</button>
    </aside>}
    <main ref={main} id="account-main" tabIndex={-1}>
      {(snapshot.notice || notice) && !authorized && snapshot.phase !== "unavailable" && <p role="status">{snapshot.notice || notice}</p>}
      {snapshot.phase === "initializing" && <p role="status">Restoring your session…</p>}
      {snapshot.phase === "unavailable" && <section className="account-card account-outage" aria-label="Account service">
        <p role="alert">{snapshot.notice}</p>
        <button type="button" onClick={() => void session.restore()}>Retry session restoration</button>
      </section>}
      {isAuthRoute && snapshot.phase !== "initializing" && !authorized && <Credentials key={hash} registration={hash === "#/register"} next={returnTo} />}
      {!isAuthRoute && authorized && snapshot.user && (workspace
        ? <WorkspaceDetail key={snapshot.user.id + ":" + workspace[1]} id={workspace[1]} members={workspace[2] === "members"} dashboard={workspace[2] === "dashboard"} studio={workspace[2] === "studio"} explorer={workspace[2] === "explorer"} analytics={workspace[2] === "analytics"} batches={workspace[2] === "batches"} research={workspace[2] === "research"} reports={workspace[2] === "reports"} activity={workspace[2] === "activity"} temporal={workspace[2] === "temporal"} analysis={workspace[3]} self={snapshot.user.id} />
        : hash === "#/app/settings" ? <AccountSettings user={snapshot.user} />
        : <div className="workspace-grid"><section className="account-card"><h1>Your workspaces</h1>
          {hash === "#/app/samples" && <p>Select or create a workspace to choose sample imagery in Analysis Studio.</p>}<List open={open} /></section>
          <section className="account-card"><h2>Create a workspace</h2><WorkspaceForm saved={open} /></section></div>)}
    </main>
    {switching && authorized && <Modal id="workspace-switch" heading="Switch workspace" close={close}><List active={workspace?.[1]} open={open} /></Modal>}
    {navigation && authorized && <Modal id="account-navigation" heading="Workspace navigation" close={() => {
      setNavigation(false); requestAnimationFrame(() => navigationButton.current?.focus());
    }}><nav className="account-drawer" aria-label="Workspace destinations">{links(() => setNavigation(false))}</nav>
      <button type="button" onClick={() => { setNavigation(false); void session.signOut(); }}>Sign out</button>
    </Modal>}
  </div>;
}
export default function AccountPage() {
  return <Provider store={store}><Account /></Provider>;
}
