from functools import lru_cache
from json import loads
from pathlib import Path

from app.services.copilot import Evidence, Fact

TABLES = {
    "architecture": ("Model architecture · validation split", ("val_iou", "val_dice")),
    "independent": ("Independent geographic test split", ("test_iou", "test_dice")),
    "regions": ("Independent geographic test by region", ("iou", "dice", "samples")),
    "forward": ("Model forward pass · recorded hardware and batch", ("mean_latency_ms", "p95_latency_ms")),
    "splits": ("Dataset split composition", ("samples", "water_percentage", "invalid_percentage")),
    "ablation": ("Loss-function ablation · validation split", ("val_iou", "val_dice")),
    "coverage": ("Independent test by water coverage · macro and micro IoU", ("samples", "mean_iou", "global_iou")),
    "water_free": ("Water-free test cases · pooled false-positive rate", ("samples", "global_fpr_percent", "clean_predictions")),
    "pipeline": ("Mekong end-to-end pipeline benchmark", ("processing_ms",)),
}


@lru_cache(maxsize=1)
def archive():
    return loads(Path(__file__).with_name("copilot_research.v1.json").read_text(encoding="utf-8"))


def research(experiment, base):
    results = []
    architecture = next((row["architecture"] for row in archive()["architecture"]["rows"]
                         if row["experiment_id"] == experiment), None)
    for key, (title, names) in TABLES.items():
        table = archive()[key]
        rows = [row for row in table["rows"] if (
            row.get("experiment_id") == experiment or row.get("experiment") == experiment
            or architecture and key in {"coverage", "water_free"} and row.get("architecture") == architecture
            or architecture and key in {"pipeline", "splits"}
        )][:10]
        if not rows:
            continue
        values = []
        for row in rows:
            label = (row.get("region") or row.get("coverage_category") or row.get("loss_function") or row.get("split")
                     or row.get("mode") or row.get("device") or row.get("architecture") or experiment)
            if row.get("batch_size"):
                label += f" · batch {row['batch_size']}"
            if row.get("storage"):
                label += f" · {row['storage']}"
            values.extend(Fact(label=f"{label} · {metric.replace('_', ' ')}", value=row[metric],
                               unit="ms" if metric.endswith("_ms") else "%" if metric.endswith(("_percent", "_percentage")) else None)
                          for metric in names if isinstance(row.get(metric), (int, float)))
        results.append(Evidence(title=title, source=f"{experiment if key not in {'pipeline', 'splits'} else 'Shared research archive'} · {table['filename']} · SHA-256 {table['sha256']}",
                                facts=values, link=base + "research",
                                limitation="Each value applies to the recorded split, region or benchmark configuration."))
    return results


def methodology(question, base):
    text = question.casefold()
    data = archive()["provenance"]
    if any(word in text for word in ("probability", "uncertainty", "confidence", "model card", "limitations")):
        return Evidence(title="Production model card", source=f"MODEL_CARD.md · SHA-256 {data['model_card']}",
                        link=base + "research",
                        facts=[Fact(label="Intended use", value="Research-oriented Sentinel-1 VV/VH surface-water segmentation"),
                               Fact(label="Evaluation limit", value="Limited geographic test coverage and a single experimental seed")],
                        limitation="Independent verification is required before decision-making.")
    if any(word in text for word in ("methodology", "training", "preprocessing", "reproduc", "geographic split")):
        return Evidence(title="Research methodology and geographic separation",
                        source=f"METHODOLOGY.md · SHA-256 {data['methodology']} · split.yaml · SHA-256 {data['geography']}",
                        link=base + "research",
                        facts=[Fact(label=key, value=", ".join(value)) for key, value in data["regions"].items()] +
                        [Fact(label="Preprocessing", value="Fit normalization and class weights on the training partition. Exclude invalid pixels."),
                         Fact(label="Checkpoint selection", value="Use validation IoU before independent evaluation."),
                         Fact(label="Reproducibility", value="Use the archived split, run configuration and training-derived statistics.")])
    return None
