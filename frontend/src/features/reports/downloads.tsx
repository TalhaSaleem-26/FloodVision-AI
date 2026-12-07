import { useEffect, useRef, useState } from "react";
import { ApiError } from "../../services/api";
import { session } from "../account/store";

export function errorLabel(error: unknown) {
  return error instanceof ApiError ? error.detail.message : "The export could not be retrieved.";
}

export function downloadBlob(content: Blob, filename: string) {
  const url = URL.createObjectURL(content);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export async function exportBlob(path: string, format: "application/pdf" | "text/csv" | "application/json" | "image/png", signal: AbortSignal) {
  if (format === "application/json") {
    const contents = await session.authorized<unknown>(path, { signal });
    return new Blob([JSON.stringify(contents, null, 2) + "\n"], { type: format });
  }
  return session.authorized<Blob>(path, { headers: { Accept: format }, signal });
}

export function ExportDownload({ path, filename, label, format }: {
  path: string; filename: string; label: string; format: "text/csv" | "application/json" | "image/png";
}) {
  const action = useRef<AbortController | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  useEffect(() => () => action.current?.abort(), []);

  async function retrieve() {
    if (action.current) return;
    const controller = new AbortController();
    action.current = controller;
    setBusy(true);
    setError("");
    try {
      const result = await exportBlob(path, format, controller.signal);
      if (!controller.signal.aborted) downloadBlob(result, filename);
    } catch (failure) {
      if (!controller.signal.aborted) setError(errorLabel(failure));
    } finally {
      action.current = null;
      if (!controller.signal.aborted) setBusy(false);
    }
  }
  return <div><button type="button" disabled={busy} onClick={() => void retrieve()}>{busy ? "Preparing export…" : label}</button>
    {error && <p role="alert">{error}</p>}</div>;
}
