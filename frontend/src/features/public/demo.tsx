import { useEffect, useRef, useState } from "react";
import { demoHeight, demoWidth, noiseAt, sampleWater } from "./demo-math.mjs";

function draw(canvas: HTMLCanvasElement, layer: "radar" | "mask" | "probability") {
  const context = canvas.getContext("2d");
  if (!context) return;
  const pixels = context.createImageData(demoWidth, demoHeight);
  for (let y = 0; y < demoHeight; y++) {
    for (let x = 0; x < demoWidth; x++) {
      const fx = x / demoWidth;
      const fy = y / demoHeight;
      const water = sampleWater(fx, fy);
      const field = noiseAt(Math.floor((x + y * .32) / 32), Math.floor(y / 19));
      const ground = (45 + 83 * field + 71 * noiseAt(x, y) + 11 * Math.sin(x * .57 + y * .18)) * (1 - water * .83);
      const index = (y * demoWidth + x) * 4;
      if (layer === "radar") pixels.data.set([ground * .87, ground * .96, ground, 255], index);
      if (layer === "mask") pixels.data.set([64, 242, 205, water >= .5 ? 255 : 0], index);
      if (layer === "probability") pixels.data.set([253 - water * 195, 181 + water * 59, 58 + water * 159, 60 + water * 195], index);
    }
  }
  context.putImageData(pixels, 0, 0);
}

export default function Demo() {
  const [layer, setLayer] = useState<"mask" | "probability" | "radar">("mask");
  const [opacity, setOpacity] = useState(75);
  const [split, setSplit] = useState(62);
  const radar = useRef<HTMLCanvasElement>(null);
  const mask = useRef<HTMLCanvasElement>(null);
  const probability = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    if (radar.current) draw(radar.current, "radar");
    if (mask.current) draw(mask.current, "mask");
    if (probability.current) draw(probability.current, "probability");
  }, []);

  return <div className="demo-layout">
    <figure className="demo-picture">
      <div className="demo-image" role="img" aria-label="Synthetic grayscale radar-like terrain crossed by a winding dark river. The optional overlay highlights the simulated river and nearby pool."
        onPointerDown={event => { if (layer !== "radar") event.currentTarget.setPointerCapture(event.pointerId); }}
        onPointerMove={event => { if (event.currentTarget.hasPointerCapture(event.pointerId)) {
          const box = event.currentTarget.getBoundingClientRect();
          setSplit(Math.max(0, Math.min(100, Math.round(100 * (event.clientX - box.left) / box.width))));
        } }}>
        <canvas ref={radar} width={demoWidth} height={demoHeight} aria-hidden="true" />
        <div className="demo-overlay" style={{ clipPath: `inset(0 ${100 - split}% 0 0)`, opacity: opacity / 100 }}>
          <canvas ref={mask} width={demoWidth} height={demoHeight} hidden={layer !== "mask"} aria-hidden="true" />
          <canvas ref={probability} width={demoWidth} height={demoHeight} hidden={layer !== "probability"} aria-hidden="true" />
        </div>
        {layer !== "radar" && <span className="split-line" style={{ left: `${split}%` }} aria-hidden="true" />}
      </div>
      <figcaption>Synthetic illustration · overlay on the left, radar-style input on the right</figcaption>
    </figure>
    <div className="demo-controls">
      <fieldset><legend>Visible layer</legend>
        <div className="layer-options">
          {([["mask", "Water mask"], ["probability", "Probability"], ["radar", "Radar only"]] as const).map(([value, label]) =>
            <label key={value}><input type="radio" name="demo-layer" checked={layer === value} onChange={() => setLayer(value)} />{label}</label>)}
        </div>
      </fieldset>
      <label htmlFor="demo-opacity">Overlay opacity <span aria-hidden="true">{opacity}%</span><input id="demo-opacity" type="range" min="0" max="100" value={opacity} aria-valuetext={`${opacity}%`} disabled={layer === "radar"} onChange={(event) => setOpacity(Number(event.target.value))} /></label>
      <label htmlFor="demo-split">Comparison split <span aria-hidden="true">{split}%</span><input id="demo-split" type="range" min="0" max="100" value={split} aria-valuetext={`${split}%`} disabled={layer === "radar"} onChange={(event) => setSplit(Number(event.target.value))} /></label>
      <p className="demo-legend">{layer === "mask" ? "Teal: synthetic water likelihood at or above 0.5." :
        layer === "probability" ? "Amber: low synthetic likelihood. Teal: high synthetic likelihood." : "Grayscale: synthetic radar-style intensity."}</p>
      <a href="/#/app/samples">Run a sample in Studio</a>
    </div>
  </div>;
}
