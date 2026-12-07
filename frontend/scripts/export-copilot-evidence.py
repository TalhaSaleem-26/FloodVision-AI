import argparse
import json
from pathlib import Path

root = Path(__file__).resolve().parents[2]
source = root / "frontend/src/features/research/evidence.v1.json"
target = root / "backend/app/services/copilot_research.v1.json"
evidence = json.loads(source.read_text(encoding="utf-8"))
tables = evidence["tables"]
fields = {
    "architecture": ("experiment_id", "architecture", "val_iou", "val_dice"),
    "independent": ("experiment_id", "architecture", "test_iou", "test_dice"),
    "regions": ("experiment_id", "region", "iou", "dice", "samples"),
    "forward": ("experiment_id", "device", "batch_size", "mean_latency_ms", "p95_latency_ms"),
    "splits": ("split", "samples", "water_percentage", "invalid_percentage"),
    "ablation": ("experiment", "loss_function", "val_iou", "val_dice"),
    "coverage": ("architecture", "coverage_category", "samples", "mean_iou", "global_iou"),
    "water_free": ("architecture", "samples", "global_fpr_percent", "clean_predictions"),
    "pipeline": ("mode", "storage", "processing_ms"),
}
projection = {
    name: {"filename": Path(tables[name]["path"]).name, "sha256": tables[name]["sha256"],
           "rows": [{field: row.get(field) for field in columns} for row in tables[name]["rows"]]}
    for name, columns in fields.items()
}
projection["provenance"] = {
    "methodology": evidence["references"][0]["sha256"],
    "geography": evidence["geography"]["sha256"],
    "regions": evidence["geography"]["regions"],
    "model_card": evidence["model_card"]["sha256"],
}
output = json.dumps(projection, indent=2, ensure_ascii=False) + "\n"
parser = argparse.ArgumentParser()
parser.add_argument("--check", action="store_true")
if parser.parse_args().check:
    if target.read_text(encoding="utf-8") != output:
        raise SystemExit("Copilot evidence differs from the published evidence export.")
else:
    target.write_text(output, encoding="utf-8")
