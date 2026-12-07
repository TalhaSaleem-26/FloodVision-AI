"""Build the compact public comparison from the same archive as the Research Center."""
import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
tables = json.loads((ROOT / "frontend/src/features/research/evidence.v1.json").read_bytes())["tables"]
models = []
for row in tables["architecture"]["rows"]:
    experiment = row["experiment_id"]
    test = next(r for r in tables["independent"]["rows"] if r["experiment_id"] == experiment)
    latency = {r["device"]: r["mean_latency_ms"] for r in tables["forward"]["rows"]
               if r["experiment_id"] == experiment and r["batch_size"] == 1}
    models.append(dict(model="MobileNetV3-Small U-Net" if experiment == "EXP007" else row["architecture"],
                       parameters=f"{row['parameters']:,}", validation=row["val_iou"] * 100,
                       test=test["test_iou"] * 100, cpu=f"{latency['cpu']:.2f}", gpu=f"{latency['cuda:0']:.2f}"))
with (ROOT / "exports/phase46/paired-test-bootstrap.csv").open() as source:
    intervals = list(csv.DictReader(source))
regions = [row for row in tables["regions"]["rows"] if row["experiment_id"] == "EXP007"]
target = ROOT / "frontend/src/features/public/benchmarks.json"
target.write_bytes((json.dumps(dict(models=models, regions=regions, intervals=intervals), indent=2) + "\n").encode())
