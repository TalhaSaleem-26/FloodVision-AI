import { useEffect, useRef, useState } from "react";
import { getDocument, GlobalWorkerOptions, type PDFDocumentProxy, type RenderTask } from "pdfjs-dist";
import worker from "pdfjs-dist/build/pdf.worker.min.mjs?url";

GlobalWorkerOptions.workerSrc = worker;

export default function PdfPreview({ contents }: { contents: Blob }) {
  const frame = useRef<HTMLDivElement>(null);
  const canvas = useRef<HTMLCanvasElement>(null);
  const [pdf, setPdf] = useState<PDFDocumentProxy>();
  const [number, setNumber] = useState(1);
  const [text, setText] = useState("");
  const [ready, setReady] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    let cancelled = false;
    let loading: ReturnType<typeof getDocument> | undefined;
    async function open() {
      try {
        const data = new Uint8Array(await contents.arrayBuffer());
        if (cancelled) return;
        loading = getDocument({ data, useSystemFonts: true, disableAutoFetch: true, useWasm: false });
        const proxy = await loading.promise;
        if (!cancelled) setPdf(proxy);
      } catch {
        if (!cancelled) setError("The preview could not open. You can download the PDF.");
      }
    }
    void open();
    return () => { cancelled = true; void loading?.destroy().catch(() => {}); };
  }, [contents]);

  useEffect(() => {
    if (!pdf || !frame.current || !canvas.current) return;
    const region = frame.current;
    const output = canvas.current;
    let disposed = false;
    let active: RenderTask | undefined;
    let width = 0;
    let watch: ResizeObserver | undefined;
    setReady(false);
    setText("");

    async function layout() {
      try {
        const page = await pdf!.getPage(number);
        if (disposed) return;
        void page.getTextContent().then((content) => {
          if (!disposed) setText(content.items.map((item) => "str" in item ? item.str + (item.hasEOL ? "\n" : " ") : "").join(""));
        }).catch(() => {});
        function repaint() {
          const nextWidth = Math.min(region.clientWidth, 900);
          if (disposed || nextWidth <= 0 || width === nextWidth) return;
          width = nextWidth;
          active?.cancel();
          const draft = document.createElement("canvas");
          const dpr = Math.min(window.devicePixelRatio || 1, 2);
          const viewport = page.getViewport({ scale: width / page.getViewport({ scale: 1 }).width * dpr });
          draft.width = Math.ceil(viewport.width);
          draft.height = Math.ceil(viewport.height);
          const operation = page.render({ canvas: draft, viewport });
          active = operation;
          void operation.promise.then(() => {
            if (disposed || active !== operation) return;
            output.width = draft.width;
            output.height = draft.height;
            output.getContext("2d")?.drawImage(draft, 0, 0);
            setReady(true);
          }).catch(() => {
            if (!disposed && active === operation) setError("This page could not render. You can download the PDF.");
          });
        }
        watch = new ResizeObserver(repaint);
        watch.observe(region);
        repaint();
      } catch {
        if (!disposed) setError("This page could not render. You can download the PDF.");
      }
    }
    void layout();
    return () => { disposed = true; watch?.disconnect(); active?.cancel(); };
  }, [pdf, number]);

  return <section className="report-preview" aria-label="Scientific PDF preview">
    {error && <p role="alert">{error}</p>}
    {!error && !ready && <p role="status">Rendering PDF preview…</p>}
    {pdf && <div className="report-preview-toolbar">
      <button onClick={() => setNumber(number - 1)} disabled={number === 1}>Previous page</button>
      <span role="status">Page {number} of {pdf.numPages}</span>
      <button onClick={() => setNumber(number + 1)} disabled={number === pdf.numPages}>Next page</button>
    </div>}
    <div className="report-preview-page" ref={frame}>
      <canvas ref={canvas} role="img" aria-label={`Rendered PDF page ${number}`} hidden={!ready} />
    </div>
    {text && <details><summary>Read page text</summary><pre>{text}</pre></details>}
  </section>;
}
