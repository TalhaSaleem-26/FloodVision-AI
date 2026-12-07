import { lazy, Suspense, useEffect, useRef, useState } from "react";
import { Loading, Modal, RouteBoundary, StatePanel } from "../components/components";
import { text } from "../utils/locale";
import { themes, useTheme } from "../app/theme";

const Overview = lazy(() => import("../features/views/overview"));
const Research = lazy(() => import("../features/views/research"));
const About = lazy(() => import("../features/views/about"));

type Route = keyof typeof text.routes;
const routes = Object.keys(text.routes) as Route[];

function currentRoute(): Route | "missing" {
  const path = location.hash.replace(/^#\/?/, "") || "overview";
  return routes.find((route) => route === path) ?? "missing";
}

function Brand() {
  return <a className="brand" href="#/overview">
    <span className="brand-mark" aria-hidden="true"><i></i><i></i><i></i></span>
    <span className="brand-label">FloodVision<span className="brand-ai"> AI</span></span>
  </a>;
}

function Navigation({ route, close }: { route: Route | "missing"; close?: () => void }) {
  return <nav aria-label={text.navigation} className="navigation">
    {routes.map((item) => <a key={item} href={`#/${item}`} aria-current={route === item ? "page" : undefined}
      onClick={close}><span className={`nav-icon nav-icon--${item}`} aria-hidden="true" />
      <span className="nav-label">{text.routes[item]}</span></a>)}
  </nav>;
}

export function App() {
  const [route, setRoute] = useState(currentRoute);
  const [drawer, setDrawer] = useState(false);
  const [commands, setCommands] = useState(false);
  const [collapsed, setCollapsed] = useState(false);
  const { theme, setTheme } = useTheme();
  const main = useRef<HTMLElement>(null);
  const menuButton = useRef<HTMLButtonElement>(null);
  const commandButton = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    function navigate() {
      setRoute(currentRoute());
      setDrawer(false);
      setCommands(false);
      requestAnimationFrame(() => main.current?.focus());
    }
    window.addEventListener("hashchange", navigate);
    function shortcut(event: KeyboardEvent) {
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "k" && !drawer) {
        event.preventDefault();
        setCommands((open) => !open);
      }
    }
    window.addEventListener("keydown", shortcut);
    return () => {
      window.removeEventListener("hashchange", navigate);
      window.removeEventListener("keydown", shortcut);
    };
  }, [drawer]);

  const routeName = route === "missing" ? "Page unavailable" : text.routes[route];
  useEffect(() => { document.title = `${routeName} · FloodVision AI`; }, [routeName]);
  return <div className={`shell${collapsed ? " shell--collapsed" : ""}`}>
    <a className="skip" href="#main" onClick={(event) => {
      event.preventDefault(); main.current?.focus();
    }}>Skip to content</a>
    <aside className="sidebar">
      <Brand />
      <div className="workspace-name"><span className="workspace-mark" aria-hidden="true">R</span>
        <span className="workspace-label">{text.workspace}<small>Local preview</small></span></div>
      <Navigation route={route} />
      <button className="collapse" onClick={() => setCollapsed(!collapsed)} aria-expanded={!collapsed} aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}>
        {collapsed ? "Expand sidebar" : "Collapse sidebar"}
      </button>
    </aside>
    <div className="workspace">
      <header className="topbar">
        <button ref={menuButton} className="icon-button mobile-menu" aria-label="Open navigation"
          aria-expanded={drawer} onClick={() => setDrawer(true)}>☰</button>
        <div className="mobile-brand"><Brand /></div>
        <nav className="breadcrumbs" aria-label="Breadcrumb"><a href="#/overview">Workspace</a>
          <span aria-hidden="true">/</span><span aria-current="page">{routeName}</span></nav>
        <button ref={commandButton} className="command-button" onClick={() => setCommands(true)}
          aria-haspopup="dialog"><span aria-hidden="true">⌕</span> <span className="command-label">Quick navigation</span>
          <kbd className="shortcut">Ctrl K</kbd></button>
      </header>
      <main className="content" id="main" ref={main} tabIndex={-1}>
        <RouteBoundary key={route}><Suspense fallback={<Loading />}>
          {route === "overview" && <Overview />}
          {route === "research" && <Research />}
          {route === "about" && <About />}
          {route === "settings" && <section className="simple-page">
            <h1>Preferences</h1><p>Set the appearance for this browser.</p>
            <div className="surface preference"><label htmlFor="theme">Color theme</label>
              <select id="theme" value={theme} onChange={(event) => {
                const value = themes.find((option) => option === event.target.value);
                if (value) setTheme(value);
              }}><option value="system">System</option><option value="light">Light</option>
                <option value="dark">Dark</option></select>
            </div>
          </section>}
          {route === "missing" && <StatePanel title="Page unavailable">
            <p>This address does not match a workspace page.</p><a href="#/overview">Return to overview</a>
          </StatePanel>}
        </Suspense></RouteBoundary>
      </main>
      <footer>FloodVision AI <span>Research prototype</span></footer>
    </div>
    {drawer && <Modal id="navigation-title" heading="Navigation" className="drawer" close={() => {
      setDrawer(false); requestAnimationFrame(() => menuButton.current?.focus());
    }}><Navigation route={route} close={() => setDrawer(false)} /></Modal>}
    {commands && <Modal id="commands-title" heading="Quick navigation" close={() => {
      setCommands(false); requestAnimationFrame(() => commandButton.current?.focus());
    }}><Navigation route={route} close={() => setCommands(false)} /></Modal>}
  </div>;
}
