import { CopilotLink } from "../copilot/context";
import { lazy, Suspense, useState } from "react";
import { curves, evidence, percent, print, publishedMetric, tables, type EvidenceRow } from "./domain";
import "./research.css";

const Curves = lazy(() => import("./curves"));
const names = Object.fromEntries(tables.architecture.rows.map((row) => [String(row.experiment_id), String(row.architecture)]));
const experiments: Array<EvidenceRow & { id: string; architecture: string; loss_function: string }> = [
  ...tables.ablation.rows.map((row) => ({
    ...row, id: String(row.experiment), architecture: "Baseline CNN", loss_function: String(row.loss_function),
  })),
  ...tables.architecture.rows.filter((row) => row.experiment_id !== "EXP003").map((row) => ({
    ...row, id: String(row.experiment_id), architecture: String(row.architecture), loss_function: "BCE + Dice",
  })),
];
const architectures: Record<string, string[]> = {
  EXP003: ["Pooled convolutional encoder", "Convolutional bottleneck", "Transposed-convolution decoder", "One logit per pixel"],
  EXP005: ["Convolutional encoder", "Pooled bottleneck", "Decoder with matching-scale concatenations", "One logit per pixel"],
  EXP006: ["Adapted ResNet18 stem", "Residual feature stages", "Decoder with residual and stem skips", "One logit per pixel"],
  EXP007: ["Adapted MobileNetV3-Small stages", "Channel-reducing bottleneck", "Depthwise-separable decoder with skips", "One logit per pixel"],
};
const steps = [
  ["Geographical holdout", "Assign whole regions to training, validation and independent testing."],
  ["Fit preprocessing", "Fit percentile clipping and per-band z-scores on training data. Mask invalid pixels for loss and scoring."],
  ["Select checkpoints", "Compare four loss configurations for the baseline, then compare architectures using BCE plus Dice. Select by validation IoU."],
  ["Evaluate transfer", "Score the validation-selected checkpoints on Pakistan and Spain. Compare pooled and per-tile results."],
  ["Measure efficiency", "Profile model-forward execution by device. Archive pipeline timings separately for the Mekong validation scene."],
];

function Table({ label, columns, rows }: { label: string; columns: string[]; rows: Array<Array<string | number>> }) {
  return <div className="research-table" role="region" aria-label={label} tabIndex={0}>
    <table><thead><tr>{columns.map((item) => <th key={item} scope="col">{item}</th>)}</tr></thead>
      <tbody>{rows.map(([name, ...values], index) => <tr key={index}><th scope="row">{name}</th>
        {values.map((value, column) => <td key={column}>{value}</td>)}</tr>)}</tbody>
    </table>
  </div>;
}

function ModelCard() {
  function download() {
    const url = URL.createObjectURL(new Blob([evidence.model_card.text + "\n"], { type: "text/markdown;charset=utf-8" }));
    const link = document.createElement("a");
    link.href = url;
    link.download = "FloodVision-AI-model-card.md";
    link.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }
  return <button type="button" onClick={download}>Download model card</button>;
}

export default function Research({ workspaceId }: { workspaceId?: string } = {}) {
  const [experiment, setExperiment] = useState("EXP007");
  const [filter, setFilter] = useState("all");
  const [sort, setSort] = useState("val_iou");
  const [device, setDevice] = useState("cpu");
  const selected = experiments.find((row) => row.id === experiment);
  const test = tables.independent.rows.find((row) => row.experiment_id === experiment);
  const regions = tables.regions.rows.filter((row) => row.experiment_id === experiment);
  const modelName = String(selected?.architecture);
  const architecture = architectures[experiment] ?? architectures.EXP003;
  const profile = tables.forward.rows.filter((row) => row.device === device);
  const maxLatency = Math.max(1, ...profile.map((row) => Number(row.mean_latency_ms)));
  const comparison = experiments.filter((row) => filter === "all" ||
    (filter === "baseline" ? row.architecture === "Baseline CNN" : row.loss_function === "BCE + Dice"))
    .sort((a, b) => Number(publishedMetric(b, sort)) - Number(publishedMetric(a, sort)));
  const splitRows = [
    ...tables.splits.rows.map((row) => ({
      group: row.split === "train" ? "Training" : "Validation",
      samples: row.samples, water: row.water_percentage, invalid: row.invalid_percentage,
    })),
    ...tables.test_classes.rows.map((row) => ({
      group: String(row.region) + " test", samples: row.samples, water: row.water_percent, invalid: row.invalid_percent,
    })),
  ];
  const sourceRows = [...Object.values(tables), ...Object.values(curves)];
  return <section className="research-center" aria-labelledby="research-center-heading">
    <header className="research-hero">
      <div><p>Sentinel-1 SAR · Experimental archive</p><h1 id="research-center-heading">Research Intelligence Center</h1>
        <p>How well do compact segmentation models map surface water when they encounter unseen event regions?</p></div>
      <ModelCard />
    </header>

    <nav className="research-index" aria-label="Research sections">
      {[[ "experiment-heading", "Experiments" ], [ "research-independent", "Independent evaluation" ],
        [ "research-geography", "Dataset and geography" ], [ "research-efficiency", "Efficiency" ],
        [ "research-errors", "Failure analysis" ], [ "research-reproduction", "Reproducibility" ]].map(([target, title]) =>
        <button type="button" key={target} onClick={() => {
          const heading = document.getElementById(target);
          heading?.focus({ preventScroll: true });
          heading?.scrollIntoView({ block: "start" });
        }}>{title}</button>)}
    </nav>

    <section className="research-panel" aria-labelledby="experiment-heading">
      <div className="research-section-heading"><div><h2 id="experiment-heading" tabIndex={-1}>Experiment leaderboard</h2>
        <p>Validation scores use each run’s selected checkpoint. Independent test values appear in the evaluation below.</p></div>
        <div className="research-controls">
          <label>Experiment group<select value={filter} onChange={(event) => setFilter(event.target.value)}>
            <option value="all">All experiments</option><option value="baseline">Baseline loss ablation</option>
            <option value="architecture">Architecture comparison</option>
          </select></label>
          <label>Sort by<select value={sort} onChange={(event) => setSort(event.target.value)}>
            <option value="val_iou">Validation IoU</option><option value="val_dice">Validation Dice</option>
            <option value="val_precision">Validation precision</option><option value="val_recall">Validation recall</option>
          </select></label>
        </div>
      </div>
      <Table label="Experiment leaderboard" columns={["Experiment", "Architecture", "Loss", "IoU", "Dice", "Precision", "Recall", "Best epoch"]}
        rows={comparison.map((row) => [row.id, row.architecture, String(row.loss_function), percent(publishedMetric(row, "val_iou")),
          percent(publishedMetric(row, "val_dice")), percent(publishedMetric(row, "val_precision")),
          percent(publishedMetric(row, "val_recall")), print(publishedMetric(row, "best_epoch"), 0)])} />
    </section>

    <section className="research-panel">
      <div className="research-section-heading"><div><h2>Experiment detail</h2><p>Inspect archived learning curves and model structure.</p></div>
        <label><span id="research-experiment-label">Experiment</span><select aria-labelledby="research-experiment-label"
          value={experiment} onChange={(event) => setExperiment(event.target.value)}>
          {[...experiments].sort((a, b) => a.id.localeCompare(b.id)).map((row) => <option key={row.id} value={row.id}>
            {row.id} · {row.architecture}
          </option>)}
        </select></label>
      </div>
      {workspaceId && <CopilotLink workspace={workspaceId} context={{ experiment }} label="Explain this experiment" />}
      <div className="research-columns">
        <div>
          <h3>Training and validation</h3>
          {curves[experiment]?.rows.length ?
            <Suspense fallback={<p role="status">Loading training curves…</p>}><Curves key={experiment} rows={curves[experiment].rows}
              initialEpoch={Number(selected?.best_epoch ?? 1)} /></Suspense> :
            <p>Per-epoch results are unavailable.</p>}
        </div>
        <div>
          <h3>{modelName} computation</h3>
          <ol className="research-architecture" aria-label="Architecture processing stages">
            {["Dual-polarization VV/VH", ...architecture].map((stage) => <li key={stage}>{stage}</li>)}
          </ol>
        </div>
      </div>
    </section>

    <section className="research-panel">
      <h2 id="research-independent" tabIndex={-1}>Independent test evaluation</h2>
      <p>Pakistan and Spain were held out as entire regions. The table pools valid-pixel confusion counts within each scope.</p>
      <Table label="Independent test comparison" columns={["Model", "IoU", "Dice", "Precision", "Recall", "Validation gap (pp)"]}
        rows={tables.independent.rows.map((row) => [String(row.architecture), percent(row.test_iou), percent(row.test_dice),
          percent(row.test_precision), percent(row.test_recall), print(row.val_test_iou_gap_pp)])} />
      <h3>Regional results · {experiment}</h3>
      {test ? <>
        <div className="research-bars" aria-hidden="true">{regions.map((row) => <div key={String(row.region)}>
          <span>{row.region}</span><div className="research-bar"><i style={{ inlineSize: percent(row.iou) }} /></div><strong>{percent(row.iou)}</strong>
        </div>)}</div>
        <Table label="Regional test metrics" columns={["Region", "Chips", "IoU", "Dice", "Precision", "Recall"]}
          rows={regions.map((row) => [String(row.region), print(row.samples, 0), percent(row.iou), percent(row.dice),
            percent(row.precision), percent(row.recall)])} />
      </> : <p>No independent test run was archived for this loss-ablation checkpoint.</p>}
    </section>

    <section className="research-panel">
      <h2 id="research-geography" tabIndex={-1}>Dataset and geographical split</h2>
      <p>Sen1Floods11 v1.1 hand-labeled Sentinel-1 chips. Water share uses labeled valid pixels. Invalid share uses all pixels.</p>
      <div className="research-splits">{Object.entries(evidence.geography.regions).map(([key, values]) => <section key={key}>
        <h3>{{ train: "Training", val: "Validation", test: "Independent test" }[key]}</h3>
        <ul>{values.map((region) => <li key={region}>{region}</li>)}</ul>
      </section>)}</div>
      <div className="research-bars" aria-hidden="true">{splitRows.map((row) => <div key={row.group}>
        <span>{row.group}</span><div className="research-bar"><i style={{ inlineSize: String(row.water) + "%" }} /></div>
        <strong>{print(row.water)}% water</strong>
      </div>)}</div>
      <Table label="Dataset composition" columns={["Partition", "Chips", "Water among valid pixels", "Invalid among all pixels"]}
        rows={splitRows.map((row) => [row.group, print(row.samples, 0), print(row.water) + "%", print(row.invalid) + "%"])} />
    </section>

    <section className="research-panel">
      <div className="research-section-heading"><div><h2 id="research-efficiency" tabIndex={-1}>Accuracy and efficiency</h2>
        <p>Independent test IoU versus archived model-forward latency. Each point represents a model.</p></div>
        <label>Benchmark device<select value={device} onChange={(event) => setDevice(event.target.value)}>
          <option value="cpu">CPU</option><option value="cuda:0">GPU</option>
        </select></label></div>
      <div className="research-scatter" aria-hidden="true">
        <div>{profile.map((row, index) => {
          const metric = tables.independent.rows.find((item) => item.experiment_id === row.experiment_id);
          return <span key={String(row.experiment_id)} title={names[String(row.experiment_id)]}
            style={{ left: Number(row.mean_latency_ms) / maxLatency * 100 + "%", bottom: Number(metric?.test_iou) * 100 + "%" }}>
            {index + 1}
          </span>;
        })}</div>
      </div>
      <p>Horizontal axis 0–{print(maxLatency)} ms · Vertical axis 0–100% IoU</p>
      <Table label="Model forward benchmarks" columns={["Architecture", "Parameters", "Forward mean (ms)", "p95 (ms)", "Peak GPU memory (MiB)", "Batch size", "Warmup", "Measured"]}
        rows={profile.map((row, index) => {
          const model = tables.architecture.rows.find((item) => item.experiment_id === row.experiment_id);
          return [`${index + 1}. ${names[String(row.experiment_id)]}`, print(model?.parameters, 0), print(row.mean_latency_ms),
            print(row.p95_latency_ms), print(row.peak_gpu_memory_mib), print(row.batch_size, 0),
            print(row.warmup_iterations, 0), print(row.measured_iterations, 0)];
        })} />
      <h3>Validation scene pipeline timings</h3>
      <p>The archive timed pipeline modes on a Mekong input. These timings have a separate measurement scope from model-forward benchmarks.</p>
      <Table label="Mekong pipeline modes" columns={["Pipeline mode", "Intermediate storage", "Processing (ms)"]}
        rows={tables.pipeline.rows.map((row) => [String(row.mode), String(row.storage), print(row.processing_ms)])} />
    </section>

    <section className="research-panel">
      <h2 id="research-errors" tabIndex={-1}>Error analysis and limitations</h2>
      <p>Water-free chips reveal false positives. Coverage groups show the mean of defined tile IoUs and the IoU pooled from confusion counts separately.</p>
      <Table label="Water-free test cases" columns={["Model", "Water-free chips", "False-positive pixels", "Pooled false-positive rate", "Clean predictions"]}
        rows={tables.water_free.rows.map((row) => [String(row.architecture), print(row.samples, 0), print(row.total_false_positives, 0),
          print(row.global_fpr_percent) + "%", print(row.clean_predictions, 0)])} />
      <h3>Performance by labeled water coverage · {modelName}</h3>
      {test ? <Table label="Coverage sensitivity" columns={["Water coverage", "Chips", "Mean tile IoU (macro)", "Pooled pixel IoU (micro)"]}
        rows={tables.coverage.rows.filter((row) => row.architecture === modelName).map((row) =>
          [String(row.coverage_category), print(row.samples, 0), percent(row.mean_iou), percent(row.global_iou)])} /> :
        <p>Coverage-stratified results are unavailable for this checkpoint.</p>}
      <ul className="research-limitations">
        <li>The archive uses one experimental seed and two independently held-out regions. The results apply to the tested split.</li>
        <li>Surface-water predictions can include permanent water. New flooding requires temporal or independent evidence.</li>
        <li>CPU memory measurements are unavailable for this comparison. Timing results are tied to the archived workload.</li>
        <li>The ResNet18 pooled IoU archive and per-image recomputation both round to 45.53%. The full-precision discrepancy remains unresolved.</li>
      </ul>
    </section>

    <section className="research-panel">
      <h2 id="research-reproduction" tabIndex={-1}>Methodology and reproducibility</h2>
      <ol className="research-method">{steps.map(([title, description]) => <li key={title}><h3>{title}</h3><p>{description}</p></li>)}</ol>
      <p>Reproduce the results using the checked-in geographical splits, run configurations and checkpoint selection policy. This extract has evidence version {evidence.version}.</p>
      <details><summary>Original records and field mapping</summary><ul className="research-sources">
        {sourceRows.map((source) => <li key={source.path}><code>{source.path}</code><span>{source.fields.join(", ")}</span></li>)}
        {[evidence.geography, evidence.model_card, ...evidence.references].map((source) =>
          <li key={source.path}><code>{source.path}</code></li>)}
      </ul></details>
      <p>The repository manuscript draft is listed in <code>research/paper/MANUSCRIPT_DRAFT.md</code>.</p>
    </section>
  </section>;
}
