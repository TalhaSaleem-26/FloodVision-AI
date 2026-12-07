import { Component, useEffect, useRef, type ReactNode } from "react";

export function Status({ tone = "neutral", children }: {
  tone?: "neutral" | "success" | "warning" | "error"; children: ReactNode;
}) {
  return <span className={`status status--${tone}`}>{children}</span>;
}

export function StatePanel({ title, children, tone = "neutral" }: {
  title: string; children: ReactNode; tone?: "neutral" | "success" | "warning" | "error";
}) {
  return <section className={`state-panel state-panel--${tone}`} role={tone === "error" ? "alert" : undefined}>
    <h2>{title}</h2><div>{children}</div>
  </section>;
}

export function Loading() {
  return <div className="loading" role="status">Loading page…</div>;
}

export class RouteBoundary extends Component<{ children: ReactNode }, { failed: boolean }> {
  state = { failed: false };
  static getDerivedStateFromError() {
    return { failed: true };
  }
  render() {
    if (this.state.failed) return <StatePanel title="This page could not load" tone="error">
      <p>Reload the page to try again.</p>
      <button onClick={() => location.reload()}>Reload page</button>
    </StatePanel>;
    return this.props.children;
  }
}

export function Modal({ heading, id, children, close, className = "" }: {
  heading: string; id: string; children: ReactNode; close: () => void; className?: string;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const node = dialog.current!;
    node.showModal();
    return () => { if (node.open) node.close(); };
  }, []);
  return <dialog ref={dialog} className={className} aria-labelledby={id}
    onCancel={(event) => { event.preventDefault(); close(); }}>
    <div className="dialog-heading"><h2 id={id}>{heading}</h2>
      <button className="icon-button" onClick={close} aria-label="Close dialog">×</button>
    </div>
    {children}
  </dialog>;
}
