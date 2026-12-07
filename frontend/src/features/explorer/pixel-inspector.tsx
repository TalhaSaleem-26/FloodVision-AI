import { useEffect, useState } from "react";
import { ApiError } from "../../services/api";
import { session } from "../account/store";
import type { Models } from "../account/session";
import { names, type LayerId, type Point } from "./data";

type Sample = Models["PixelSample"];
const ids = Object.keys(names) as LayerId[];
const states = { nodata: "Nodata", outside_coverage: "Outside coverage", unavailable: "Unavailable" };

export function PixelInspector({ id, point, onDenied }: { id: string; point: Point; onDenied: () => void }) {
  const [samples, setSamples] = useState<Partial<Record<LayerId, Sample>>>({});
  const [errors, setErrors] = useState<LayerId[]>([]);
  const [retry, setRetry] = useState(0);
  const [longitude, latitude] = point;
  useEffect(() => {
    const controller = new AbortController();
    setSamples({});
    setErrors([]);
    const query = new URLSearchParams({ longitude: String(longitude), latitude: String(latitude) });
    async function sample() {
      for (const layer of ids) {
        if (controller.signal.aborted) return;
        try {
          const request = () => session.authorized<Sample>(`analyses/${id}/raster-layers/${layer}/sample?${query}`,
            { signal: controller.signal, cache: "no-store" });
          const data = await request().catch(async (problem: unknown) => {
            if (!(problem instanceof ApiError) || problem.status !== 429) throw problem;
            await new Promise((resolve) => setTimeout(resolve, 1000));
            controller.signal.throwIfAborted();
            return request();
          });
          if (!controller.signal.aborted) setSamples((previous) => ({ ...previous, [layer]: data }));
        } catch (problem) {
          if (controller.signal.aborted) return;
          if (problem instanceof ApiError && [401, 403, 404].includes(problem.status)) {
            onDenied();
            return;
          }
          setErrors((previous) => [...previous, layer]);
        }
      }
    }
    void sample();
    return () => controller.abort();
  }, [id, longitude, latitude, retry, onDenied]);
  return <section aria-label="Numeric pixel samples" aria-busy={Object.keys(samples).length + errors.length < ids.length}>
    <dl className="gis-pixel-values">{ids.map((layer) => {
      const sample = samples[layer];
      const value = sample?.value;
      return <div key={layer}><dt>{names[layer]}</dt><dd>
        {!sample ? (errors.includes(layer) ? "Unavailable" : "Sampling…") : sample.state !== "valid" ? states[sample.state]
          : value == null ? "Unavailable" : layer === "water_mask" ? (value === 1 ? "1 · Predicted surface water" : "0 · Other valid pixel")
            : `${Number(value.toPrecision(7))}${sample.units ? " " + sample.units : ""}`}
        {sample?.row != null && <small> · row {sample.row}, column {sample.column}</small>}
      </dd></div>;
    })}</dl>
    {errors.length > 0 && <p role="alert">Some pixel samples are temporarily unavailable. <button onClick={() => setRetry(retry + 1)}>Retry samples</button></p>}
    <p>Samples use the source pixel under the selected coordinate. Probability is uncalibrated model output.</p>
  </section>;
}
