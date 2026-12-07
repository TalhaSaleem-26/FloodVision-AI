import { lazy, Suspense, useCallback, useEffect, useRef, useState } from "react";
import { Loading, Modal, RouteBoundary } from "../../components/components";
import { themes, useTheme } from "../../app/theme";
import { capabilities, intervals, regions, research, workflow } from "./content";
import "./site.css";

const Earth = lazy(() => import("./earth"));
const Demo = lazy(() => import("./demo"));
const sections = [["Capabilities", "/#capabilities"], ["Interactive demo", "/#demo"], ["Workflow", "/methodology#workflow"]] as const;
const pages = {
  "/": ["Geospatial intelligence beyond the surface", "Explore FloodVision-AI, a research prototype for surface-water segmentation and geospatial analysis."],
  "/research": ["Research benchmarks", "Compare FloodVision-AI models on validation and independently held-out geographic test data."],
  "/methodology": ["Methodology and architecture", "Follow the SAR processing workflow, geospatial analytics and local system architecture."],
  "/about": ["About FloodVision-AI", "Project scope, scientific limitations and documentation for FloodVision-AI."],
} as const;

function PublicNav() {
  const { theme, setTheme } = useTheme();
  const [panel, setPanel] = useState<"product" | "mobile" | null>(null);
  const product = useRef<HTMLButtonElement>(null);
  const mobile = useRef<HTMLButtonElement>(null);
  const close = (restore = true) => {
    if (restore) (panel === "product" ? product : mobile).current?.focus();
    setPanel(null);
  };
  const primary = <><a href="/research" onClick={() => close(false)}>Research</a>
    <a href="/methodology" onClick={() => close(false)}>Methodology</a>
    <a href="/about#documentation" onClick={() => close(false)}>Documentation</a></>;
  const appearance = <label className="public-theme"><span>Theme</span><select value={theme}
    onChange={(event) => {
      const value = themes.find((candidate) => candidate === event.target.value);
      if (value) setTheme(value);
    }}><option value="system">System</option><option value="light">Light</option><option value="dark">Dark</option></select></label>;
  useEffect(() => {
    const desktop = matchMedia("(min-width: 64rem)");
    const reset = () => setPanel(null);
    desktop.addEventListener("change", reset);
    return () => desktop.removeEventListener("change", reset);
  }, []);

  return <header className="public-header"><div className="public-wrap public-nav">
    <a href="/" className="public-brand"><span aria-hidden="true">◈</span>FloodVision<span>‑AI</span></a>
    <nav className="public-desktop" aria-label="Public navigation">
      <button ref={product} aria-haspopup="dialog" aria-expanded={panel === "product"} onClick={() => setPanel("product")}>Product <span aria-hidden="true">⌄</span></button>
      {primary}
    </nav>
    <div className="public-actions">{appearance}<a className="public-button public-button--outline" href="/#/login">Sign in</a><a className="public-button" href="/#/register">Create account</a></div>
    <button ref={mobile} className="public-menu" aria-haspopup="dialog" aria-expanded={panel === "mobile"} onClick={() => setPanel("mobile")}>Menu</button>
    {panel && <Modal id="public-menu-title" heading={panel === "product" ? "Explore the product" : "Navigation"} className="public-modal" close={() => {
      const opener = panel === "product" ? product : mobile;
      close(false); requestAnimationFrame(() => opener.current?.focus());
    }}>
      <nav aria-label={panel === "product" ? "Product capabilities" : "Mobile navigation"} className="public-dialog-links">
        {sections.map(([label, url]) => <a href={url} key={label} onClick={() => close()}>{label}</a>)}
        {panel === "mobile" && <>{primary}{appearance}<a className="public-button" href="/#/login" onClick={() => close(false)}>Sign in</a><a href="/#/register" onClick={() => close(false)}>Create account</a></>}
      </nav>
    </Modal>}
  </div></header>;
}

function Hero() {
  const [explore, setExplore] = useState(false);
  const [failed, setFailed] = useState(false);
  const unavailable = useCallback(() => { setFailed(true); }, []);
  const staticView = !explore || failed;
  return <section className="public-hero"><div className="public-wrap hero-grid">
    <div className="hero-copy">
      <p className="public-kicker"><span /> Earth observation · Research prototype</p>
      <h1>See water <em>differently.</em><span className="hero-topic">Geospatial intelligence from satellite radar</span></h1>
      <p>Map surface water from dual-band radar. Inspect the prediction pixel by pixel, compare acquisitions and trace each measurement to its source.</p>
      <div className="hero-actions"><a className="public-button" href="/#/app/samples">Try sample analysis</a><a className="public-button public-button--outline" href="/research">Explore research</a></div>
      <a className="hero-demo-link" href="#demo">Explore the demo</a>
    </div>
    <figure className="earth-figure">
      <div className="earth-stage">
        <img src="/earth-hero.webp" srcSet="/earth-hero-small.webp 400w, /earth-hero.webp 720w"
          sizes="(max-width: 639px) calc(100vw - 32px), (max-width: 1200px) 45vw, 560px"
          width="720" height="720" alt="Illustrative view of Earth from orbit, with a blue atmospheric rim" fetchPriority="high" />
        {!staticView && <RouteBoundary><Suspense fallback={<span role="status" className="earth-loading">Loading interactive globe…</span>}><Earth unavailable={unavailable} /></Suspense></RouteBoundary>}
      </div>
      <figcaption><span>{staticView ? "Earth illustration · No live tracking" : "Blue Marble imagery · NASA Goddard"}</span>
        {staticView && !failed && <button onClick={() => setExplore(true)}>Rotate in 3D</button>}
        {failed && <span role="status">Static view · WebGL unavailable</span>}
      </figcaption>
    </figure>
  </div></section>;
}

function Capabilities() {
  return <section className="public-section public-wrap" id="capabilities">
    <p className="public-kicker">Product capabilities</p><h2>From radar pixels to mapped water.</h2>
    <div className="capability-grid">{capabilities.map(([name, description, module, href]) => <article key={name} className="public-card">
      <h3>{name}</h3><p>{description}</p><a href={href}>{module}<span aria-hidden="true"> ↗</span></a>
    </article>)}</div>
  </section>;
}

function Demonstration() {
  const host = useRef<HTMLElement>(null);
  const [ready, setReady] = useState(false);
  useEffect(() => {
    const observer = new IntersectionObserver(([entry]) => {
      if (entry.isIntersecting) { setReady(true); observer.disconnect(); }
    }, { rootMargin: "320px" });
    if (host.current) observer.observe(host.current);
    return () => observer.disconnect();
  }, []);
  return <section className="public-section public-wrap" id="demo" ref={host}>
    <p className="public-kicker">Interactive demonstration</p><h2>See how the water layer changes the scene.</h2>
    <p className="section-intro">The radar-style input, water mask and probability layer are synthetic. Move the split and adjust opacity to compare them. This demonstration makes no inference requests.</p>
    <RouteBoundary><Suspense fallback={<div className="demo-reserve"><Loading /></div>}>
      {ready ? <Demo /> : <div className="demo-reserve" />}
    </Suspense></RouteBoundary>
  </section>;
}

function Transparency() {
  return <section className="public-section public-wrap" id="limitations">
    <div className="science-note"><p className="public-kicker">Scientific transparency</p><h2>Surface water and flood extent answer different questions.</h2>
      <dl><div><dt>Predicted surface water</dt><dd>The model estimates which pixels contain water, including permanent rivers and lakes.</dd></div>
        <div><dt>Newly flooded areas</dt><dd>Identifying new inundation requires a pre-event baseline or other temporal and contextual evidence.</dd></div>
        <div><dt>Confirmed flood extent</dt><dd>Confirmation requires independent observations or validated ground truth. Conditions in new regions may differ from the training and validation data.</dd></div></dl>
      <p>This research prototype does not provide operational flood forecasting, confirmed damage assessments or official emergency warnings.</p>
    </div>
  </section>;
}

function Benchmarks() {
  return <section className="public-section public-wrap">
    <p className="public-kicker">Archived evaluation · Threshold 0.5</p><h2>Performance across evaluation splits.</h2>
    <p className="section-intro">The selected model achieved <strong>83.46% validation IoU</strong> and <strong>51.76% independent geographic test IoU</strong>. The gap is evidence that performance measured during development did not transfer fully to the held-out geography.</p>
    <div className="benchmark-grid"><figure className="public-card benchmark-chart" aria-hidden="true">
      <figcaption><span>■ Validation</span><span>■ Independent test</span></figcaption>
      {research.map(({model, validation, test}) => <div className="benchmark-row" key={model}><strong>{model}</strong>
        <div className="benchmark-bars"><span style={{width: `${validation}%`}} /><span style={{width: `${test}%`}} /></div>
      </div>)}
      <div className="benchmark-axis"><span>0%</span><span>100% IoU</span></div>
    </figure>
    <div className="benchmark-table" role="region" aria-label="Scrollable research benchmark table" tabIndex={0}>
      <table><caption>Archived model comparison</caption>
        <thead><tr>{["Model", "Parameters", "Validation IoU", "Independent test IoU", "CPU ms", "GPU ms"].map((label) => <th scope="col" key={label}>{label}</th>)}</tr></thead>
        <tbody>{research.map((row) => <tr key={row.model}><th scope="row">{row.model}</th><td>{row.parameters}</td><td>{row.validation.toFixed(2)}%</td><td>{row.test.toFixed(2)}%</td><td>{row.cpu}</td><td>{row.gpu}</td></tr>)}</tbody>
      </table>
    </div></div>
    <p className="section-intro">Latency columns report mean batch-one model-only forward times on the archived CPU and GPU benchmark. Upload, queueing, preprocessing, geospatial analysis and retrieval are outside these measurements.</p>
    <div className="field-notes"><article><h3>Transfer across regions</h3><p>Selected checkpoint, pooled IoU within each independent test region.</p>
      {regions.map(row => <div className="field-result" key={row.region}><strong>{row.region}</strong><span>{row.samples} tiles</span><b>{(row.iou * 100).toFixed(2)}%</b></div>)}</article>
      <article><h3>Paired uncertainty</h3><p>EXP007 improvement in pooled IoU, percentage points. Brackets show the region-stratified 95% bootstrap interval.</p>
        {intervals.map(row => <div className="field-result" key={row.comparison}><strong>{row.comparison.split(" minus ")[1]}</strong><span>+{Number(row.delta_iou_pp).toFixed(2)}</span><b>[{Number(row.percentile_2_5_pp).toFixed(2)}, {Number(row.percentile_97_5_pp).toFixed(2)}]</b></div>)}</article></div>
    <p className="section-intro">The intervals describe fixed checkpoints and two held-out regions. They do not quantify uncertainty across training seeds or new regions. The comprehensive manuscript is undergoing external finalization.</p>
  </section>;
}

function Methodology() {
  const architecture = [
    ["React workspace", "Studio submits authorized jobs. GIS, reports and the live event stream read workspace-scoped results."],
    ["FastAPI API", "Checks identity, permissions, upload metadata and analysis requests."],
    ["PostgreSQL and PostGIS", "Record jobs, workspace ownership, attempt leases and committed artifact metadata."],
    ["Private object storage", "Keeps sealed inputs and verified attempt outputs behind authorized access."],
    ["Transactional outbox", "Records dispatch intent alongside durable state changes."],
    ["Redis", "Transports background work to Celery."],
    ["Celery workers", "Claim attempts, verify the input and call the existing ML pipeline."],
    ["Production ML pipeline", "Executes preprocessing, MobileNetV3-Small U-Net inference and overlap blending."],
    ["Geospatial artifacts", "Requested masks, probabilities, vector geometry and reports have a verified artifact index."],
    ["Raster services", "Preparation workers build display rasters. The private renderer serves bounded map tiles and numeric samples through the API."],
  ] as const;
  return <>
    <section className="public-wrap public-section" id="workflow"><p className="public-kicker">Processing workflow</p><h2>Follow a scene through the local system.</h2>
      <ol className="pipeline-track">{workflow.map(([title, description]) => <li key={title}><h3>{title}</h3><p>{description}</p></li>)}</ol>
    </section>
    <section className="public-wrap public-section" id="architecture"><p className="public-kicker">Engineering architecture</p><h2>The local system and its deployment boundary.</h2>
      <p className="section-intro">The local backend has separate API, durable state, object storage and inference services. Cloud deployment is proposed and no public environment is represented here.</p>
      <dl className="system-layers">{architecture.map(([title, description]) => <div key={title}><dt>{title}</dt><dd>{description}</dd></div>)}</dl>
    </section>
  </>;
}

const repository = "https://github.com/TalhaSaleem-26/FloodVision-AI";
function Documentation() {
  return <section className="public-section public-wrap" id="documentation"><p className="public-kicker">Documentation</p><h2>Inspect the methods and evidence.</h2>
    <div className="field-notes"><article><h3>From research to a working instrument</h3><p>FloodVision began with a transfer question. Could a compact segmentation network recognize water in regions it had never seen during training? The platform connects those archived experiments to an inspectable inference workflow.</p></article>
      <article><h3>Reproduce a platform result</h3><p>Start with a labeled sample or private radar input. Each completed run records its model version, input and output integrity information, and geospatial measurements. The academic manuscript will be linked after external finalization.</p></article></div>
    <div className="documentation-links"><a href="/methodology">Processing and architecture</a><a href="/research">Research benchmarks</a><a href="/about#limitations">Scientific limitations</a><a href={repository}>Project repository</a></div>
  </section>;
}

function PublicFooter() {
  return <footer className="public-footer"><div className="public-wrap footer-grid">
    <div><a href="/" className="public-brand">FloodVision<span>‑AI</span></a><p>SAR surface-water research prototype.</p></div>
    <div><h2>Product</h2><a href="/#capabilities">Capabilities</a><a href="/#demo">Interactive demo</a><a href="/#/overview">Workspace preview</a></div>
    <div><h2>Research</h2><a href="/research">Benchmarks</a><a href="/methodology">Methodology</a><a href="/about#limitations">Scientific limitations</a></div>
    <div><h2>Project</h2><a href="/about">About the project</a><a href="/about#documentation">Documentation</a><a href={repository}>Repository</a></div>
  </div></footer>;
}

export default function PublicSite({ path }: { path: string }) {
  const page = Object.hasOwn(pages, path) ? pages[path as keyof typeof pages] : null;
  useEffect(() => {
    if (location.hash) document.getElementById(location.hash.slice(1))?.scrollIntoView();
  }, [path]);
  useEffect(() => {
    const title = `${page?.[0] ?? "Page unavailable"} · FloodVision-AI`;
    document.title = title;
    document.querySelector('meta[name="description"]')?.setAttribute("content", page?.[1] ?? "Find the FloodVision-AI project and research.");
    document.querySelector('meta[property="og:title"]')?.setAttribute("content", title);
    document.querySelector('meta[property="og:description"]')?.setAttribute("content", page?.[1] ?? "FloodVision-AI research.");
    const origin = import.meta.env.VITE_PUBLIC_ORIGIN;
    if (origin && page && !document.querySelector('link[rel="canonical"]')) {
      let base: URL;
      try { base = new URL(origin); } catch { return; }
      if (base.protocol !== "https:" || base.username || base.password) return;
      const canonical = document.createElement("link");
      canonical.rel = "canonical";
      canonical.href = new URL(path, base.origin).href;
      document.head.append(canonical);
      return () => canonical.remove();
    }
  }, [page, path]);

  return <div className="public-site">
    <a className="skip" href="#public-main">Skip to content</a><PublicNav />
    <main id="public-main" tabIndex={-1}>
      {path === "/" && <><Hero /><section className="product-band" aria-label="Archived model evaluation"><dl className="public-wrap evidence-strip">
        <div><dt>Validation IoU</dt><dd>83.46%</dd></div><div><dt>Independent geographic test IoU</dt><dd>51.76%</dd></div>
        <div><dt>Model-only CPU forward pass</dt><dd>71.99 ms</dd></div>
      </dl></section>
        <Demonstration /><Capabilities />
        <section className="public-section public-wrap" aria-labelledby="workflow-preview">
          <div className="research-callout workflow-preview">
            <div><h2 id="workflow-preview">From acquisition to analysis</h2>
              <p>Follow the steps that turn a radar image into georeferenced analysis artifacts.</p>
              <a href="/methodology#workflow">Explore the methodology</a></div>
            <ol><li>Validate the VV/VH GeoTIFF</li><li>Segment surface water in overlapping tiles</li><li>Verify and publish requested artifacts</li></ol>
          </div>
        </section>
        <section className="public-section public-wrap"><div className="research-callout"><div><p className="public-kicker">Research evidence</p><h2>Evaluate performance across geographies.</h2></div><a className="public-button" href="/research">Compare the models</a></div></section><Transparency /></>}
      {path !== "/" && <><section className="public-compact-hero"><div className="public-wrap"><p className="public-kicker">FloodVision-AI</p><h1>{page?.[0] ?? "Page unavailable"}</h1><p>{page?.[1]}</p>{!page && <a href="/">Return home</a>}</div></section>
        {path === "/research" && <><Benchmarks /><Transparency /></>}
        {path === "/methodology" && <Methodology />}
        {path === "/about" && <><Transparency /><Documentation /></>}
      </>}
    </main>
    <PublicFooter />
  </div>;
}
