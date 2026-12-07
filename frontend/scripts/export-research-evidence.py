"""Build a versioned, numeric extract from the local research archive."""
import argparse
import csv
import io
import json
from hashlib import sha256
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUTPUT = ROOT / "frontend/src/features/research/evidence.v1.json"
RESULTS = "research/experiment-results/"
RUNS = {
    "EXP001": "baseline_cnn_bce_v1_20261125_065244_109882",
    "EXP002": "baseline_cnn_weighted_bce_v1_20261125_070334_693753",
    "EXP003": "baseline_cnn_bce_dice_v1_20261125_071948_389185",
    "EXP004": "baseline_cnn_weighted_bce_dice_v1_20261125_073227_968214",
    "EXP005": "unet_bce_dice_v1_20261125_083437_565485",
    "EXP006": "resnet_unet_bce_dice_v1_20261125_112924_959908",
    "EXP007": "mobilenetv3_unet_bce_dice_v1_20261125_122242_613733",
}
TABLES = {
    "architecture": ("architecture_comparison.csv",
                     "experiment_id architecture parameters pretrained best_epoch completed_epochs val_iou val_dice val_precision val_recall"),
    "ablation": ("baseline_loss_ablation.csv",
                 "experiment loss_function best_epoch completed_epochs val_iou val_dice val_precision val_recall"),
    "independent": ("independent_test_comparison.csv",
                    "experiment_id architecture checkpoint_epoch test_iou test_dice test_precision test_recall val_test_iou_gap_pp"),
    "regions": ("regional_test_comparison.csv", "experiment_id region samples iou dice precision recall"),
    "splits": ("split_class_distribution.csv",
               "split samples water_pixels non_water_pixels invalid_pixels water_percentage invalid_percentage"),
    "test_classes": ("test_regional_class_distribution.csv",
                     "region samples water_pixels non_water_pixels invalid_pixels water_percent invalid_percent"),
    "forward": ("inference_benchmark.csv",
                "experiment_id device batch_size warmup_iterations measured_iterations mean_latency_ms p95_latency_ms peak_gpu_memory_mib"),
    "pipeline": ("pipeline/pipeline_mode_comparison.csv", "mode storage processing_ms"),
    "water_free": ("water_free_architecture_comparison.csv",
                   "architecture samples global_fpr_percent clean_predictions total_false_positives"),
    "coverage": ("water_coverage_sensitivity.csv", "architecture coverage_category samples mean_iou global_iou"),
}


def source(path):
    content = (ROOT / path).read_bytes().replace(b"\r\n", b"\n")
    return {"path": path, "sha256": sha256(content).hexdigest()}, content.decode("utf-8-sig")


def parse(value):
    if value == "":
        return None
    if value in {"True", "False"}:
        return value == "True"
    try:
        return int(value)
    except ValueError:
        try:
            return float(value)
        except ValueError:
            return value


def table(path, fields):
    record, content = source(path)
    columns = fields.split()
    reader = csv.DictReader(io.StringIO(content))
    if not set(columns).issubset(reader.fieldnames or []):
        raise ValueError(f"Required columns are missing from {path}")
    return {**record, "fields": columns, "rows": [{field: parse(row[field]) for field in columns} for row in reader]}


def evidence():
    tables = {name: table(RESULTS + filename, fields) for name, (filename, fields) in TABLES.items()}
    curves = {
        experiment: table(f"ml/experiments/{run}/metrics.csv", "epoch train_iou val_iou train_dice val_dice train_loss val_loss")
        for experiment, run in RUNS.items()
    }
    geography, split = source("ml/configs/split.yaml")
    regions = {}
    current = None
    for line in split.splitlines():
        value = line.strip()
        if value.endswith("_regions:"):
            current = value.removesuffix("_regions:")
            regions[current] = []
        elif current and value.startswith("- "):
            regions[current].append(value[2:])
    card, card_text = source("ml/artifacts/production/MODEL_CARD.md")
    references = [
        source(path)[0] for path in [
            "research/METHODOLOGY.md", "docs/models.md", "ml/configs/dataset.yaml",
            "ml/configs/preprocessing.yaml", "research/paper/EVIDENCE_MAP.md",
        ]
    ]
    return {
        "version": "1.0.0", "tables": tables, "curves": curves, "geography": {**geography, "regions": regions},
        "model_card": {**card, "text": card_text.strip()}, "references": references,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    output = json.dumps(evidence(), ensure_ascii=False, allow_nan=False, indent=2) + "\n"
    if args.check:
        if not OUTPUT.exists() or OUTPUT.read_text(encoding="utf-8") != output:
            raise SystemExit("Research evidence extract differs from the archived sources")
        print("Research evidence matches archived sources")
    else:
        OUTPUT.parent.mkdir(parents=True, exist_ok=True)
        OUTPUT.write_text(output, encoding="utf-8", newline="\n")
