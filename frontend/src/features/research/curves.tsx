import { useEffect, useRef, useState } from "react";
import { print, type EvidenceRow } from "./domain";

export default function Curves({ rows, initialEpoch }: { rows: EvidenceRow[]; initialEpoch: number }) {
  const [metric, setMetric] = useState("iou");
  const [epoch, setEpoch] = useState(initialEpoch);
  const canvas = useRef<HTMLCanvasElement>(null);
  const train = "train_" + metric;
  const validation = "val_" + metric;
  const focus = rows[epoch - 1];
  useEffect(() => {
    const element = canvas.current;
    if (!element) return;
    const context = element.getContext("2d");
    if (!context) return;
    function draw() {
      if (!element || !context) return;
      const width = element.clientWidth;
      const height = element.clientHeight;
      const dpr = window.devicePixelRatio || 1;
      element.width = width * dpr;
      element.height = height * dpr;
      context.scale(dpr, dpr);
      const css = getComputedStyle(element);
      const ink = css.color;
      const grid = css.getPropertyValue("--research-line").trim();
      const values = rows.flatMap((row) => [row[train], row[validation]]).filter((value): value is number => typeof value === "number");
      const peak = Math.max(metric === "loss" ? 0.1 : 1, ...values);
      const left = 42, bottom = height - 25, top = 15, right = width - 14;
      const x = (index: number) => left + index / Math.max(1, rows.length - 1) * (right - left);
      const y = (value: number) => bottom - value / peak * (bottom - top);
      context.font = "11px system-ui";
      for (let index = 0; index <= 4; index++) {
        const value = peak * index / 4;
        context.fillStyle = ink;
        context.fillText(print(value, 2), 2, y(value) + 4);
        context.strokeStyle = grid;
        context.globalAlpha = .45;
        context.beginPath();
        context.moveTo(left, y(value));
        context.lineTo(right, y(value));
        context.stroke();
        context.globalAlpha = 1;
      }
      context.fillText("1", left, height - 5);
      context.textAlign = "right";
      context.fillText("Epoch " + rows.length, right, height - 5);
      context.strokeStyle = ink;
      context.setLineDash([3, 4]);
      context.beginPath();
      context.moveTo(x(epoch - 1), top);
      context.lineTo(x(epoch - 1), bottom);
      context.stroke();
      context.lineWidth = 2;
      for (const [key, color, dash] of [
        [train, css.getPropertyValue("--research-train").trim(), [5, 4]],
        [validation, css.getPropertyValue("--research-validation").trim(), []],
      ] as const) {
        context.strokeStyle = color;
        context.setLineDash([...dash]);
        context.beginPath();
        let active = false;
        rows.forEach((row, index) => {
          const value = row[key];
          if (typeof value !== "number") { active = false; return; }
          if (active) context.lineTo(x(index), y(value));
          else context.moveTo(x(index), y(value));
          active = true;
        });
        context.stroke();
      }
    }
    draw();
    const observer = new ResizeObserver(draw);
    observer.observe(element);
    const theme = new MutationObserver(draw);
    theme.observe(document.documentElement, { attributes: true });
    return () => { observer.disconnect(); theme.disconnect(); };
  }, [rows, train, validation, metric, epoch]);

  return <div className="research-curve">
    <label>Curve metric<select value={metric} onChange={(event) => setMetric(event.target.value)}>
      <option value="iou">IoU</option><option value="dice">Dice</option><option value="loss">Loss</option>
    </select></label>
    <canvas ref={canvas} aria-hidden="true" />
    <div className="research-curve-legend">
      <span>Training (dashed)</span><span>Validation (solid)</span>
    </div>
    <label>Inspect epoch <input type="range" min={1} max={rows.length} value={epoch} onChange={(event) => setEpoch(Number(event.target.value))} /></label>
    <output>Epoch {epoch} · Training {print(focus?.[train], 4)} · Validation {print(focus?.[validation], 4)}</output>
    <details><summary>Per-epoch data</summary>
      <table><thead><tr><th scope="col">Epoch</th><th scope="col">Training</th><th scope="col">Validation</th></tr></thead>
        <tbody>{rows.map((row) => <tr key={String(row.epoch)}><th scope="row">{row.epoch}</th>
          <td>{print(row[train], 4)}</td><td>{print(row[validation], 4)}</td></tr>)}</tbody>
      </table>
    </details>
  </div>;
}
