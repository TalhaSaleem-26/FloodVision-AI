"""Build documentation figures from saved evidence, without running notebooks."""
import base64
import csv
import json
import re
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "docs/assets"
RESULTS = ROOT / "research/experiment-results"
NOTEBOOKS = ROOT / "ml/notebooks"
BLUE, ORANGE, GREEN = "#17669C", "#C54E18", "#007B68"

NOTEBOOK_PANELS = (
    ("01_data_exploration", 5, "dataset/sar-labels"),
    ("02_preprocessing_analysis", 12, "preprocessing/normalization"),
    ("03_dataset_validation", 3, "preprocessing/augmentation"),
    ("11_production_inference_validation", 21, "inference/reference-prediction"),
    ("12_tiled_inference_validation", 2, "inference/window-coverage"),
    ("12_tiled_inference_validation", 4, "inference/hann-weights"),
    ("13_geospatial_analytics_validation", 30, "geospatial/mask-and-polygons"),
    ("13_geospatial_analytics_validation", 39, "geospatial/geometry-comparison"),
)

plt.rcParams.update({
    "font.family": "DejaVu Sans",
    "font.size": 11,
    "axes.spines.top": False,
    "axes.spines.right": False,
    "axes.titleweight": "bold",
    "svg.fonttype": "none",
})


def read_csv(path):
    with path.open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def save_chart(fig, name):
    path = ASSETS / name
    path.parent.mkdir(parents=True, exist_ok=True)
    svg_path = path.with_suffix(".svg")
    fig.savefig(svg_path, metadata={"Date": None})
    # Matplotlib pads lines in SVG path data. Keep the newline as the separator.
    svg_path.write_bytes(re.sub(rb"[ \t]+(?=\r?$)", b"", svg_path.read_bytes(), flags=re.MULTILINE))
    fig.savefig(path.with_suffix(".png"), dpi=300)
    plt.close(fig)


def copy_notebook_panels():
    for notebook, index, name in NOTEBOOK_PANELS:
        contents = json.loads((NOTEBOOKS / f"{notebook}.ipynb").read_text(encoding="utf-8"))
        images = [output["data"]["image/png"] for output in contents["cells"][index]["outputs"]
                  if "image/png" in output.get("data", {})]
        (image,) = images
        path = (ASSETS / name).with_suffix(".png")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(base64.b64decode("".join(image), validate=True))


def split_chart():
    directory = ROOT / "ml/data/splits/geographical"
    labels = ["Training", "Validation", "Independent test"]
    counts = [len(read_csv(directory / f"{split}.csv")) for split in ("train", "val", "test")]
    fig, ax = plt.subplots(figsize=(7.8, 3.6), layout="constrained")
    bars = ax.barh(labels, counts, color=[BLUE, GREEN, ORANGE])
    ax.bar_label(bars, padding=6)
    ax.invert_yaxis()
    ax.set(xlabel="Number of SAR tiles", xlim=(0, max(counts) * 1.13),
           title="Geographical split sizes")
    save_chart(fig, "dataset/geographical-splits")


def class_chart():
    rows = read_csv(RESULTS / "split_class_distribution.csv")
    labels = [{"train": "Training", "val": "Validation"}[row["split"]] for row in rows]
    water = [float(row["water_percentage"]) for row in rows]
    dry = [float(row["non_water_percentage"]) for row in rows]
    fig, ax = plt.subplots(figsize=(7.8, 3.6), layout="constrained")
    wet_bars = ax.barh(labels, water, color=BLUE, label="Water")
    dry_bars = ax.barh(labels, dry, left=water, color="#DCE6ED", label="Non-water")
    ax.bar_label(wet_bars, fmt="%.1f%%", label_type="center", color="white")
    ax.bar_label(dry_bars, fmt="%.1f%%", label_type="center", color="#193145")
    ax.invert_yaxis()
    ax.set(xlabel="Share of valid labeled pixels (%)", xlim=(0, 100),
           title="Water prevalence in training and validation")
    ax.legend(loc="lower center", bbox_to_anchor=(0.5, -0.4), ncol=2, frameon=False)
    save_chart(fig, "dataset/valid-class-distribution")


def coverage_chart():
    directory = RESULTS / "testing"
    totals = [json.loads((directory / f"phase43-{run}.json").read_text(encoding="utf-8"))["totals"]
              for run in ("baseline", "final")]
    fig, ax = plt.subplots(figsize=(7.8, 4.1), layout="constrained")
    for i, (key, label, color) in enumerate((
        ("percent_statements_covered", "Statements", BLUE),
        ("percent_branches_covered", "Branches", ORANGE),
    )):
        bars = ax.bar([i * 0.34 - 0.17, 1 + i * 0.34 - 0.17],
                      [row[key] for row in totals], width=0.29, label=label, color=color)
        ax.bar_label(bars, fmt="%.2f%%", padding=4)
    ax.set(xticks=[0, 1], xticklabels=["Original suite", "Phase 43 final"], ylim=(0, 100),
           ylabel="Coverage (%)", title="Automated test coverage progression")
    ax.legend(loc="upper left", frameon=False)
    save_chart(fig, "testing/coverage-progression")


def pipeline_chart():
    rows = read_csv(RESULTS / "pipeline/pipeline_mode_comparison.csv")
    labels = [row["mode"] for row in rows]
    seconds = [float(row["processing_ms"]) / 1000 for row in rows]
    colors = [ORANGE if row["storage"] == "disk" else BLUE for row in rows]
    fig, ax = plt.subplots(figsize=(7.8, 4), layout="constrained")
    bars = ax.barh(labels, seconds, color=colors)
    ax.bar_label(bars, fmt="%.2f s", padding=6)
    ax.invert_yaxis()
    ax.set(xlabel="Recorded pipeline processing time (s)", xlim=(0, max(seconds) * 1.17),
           title="Mekong reference scene by pipeline mode")
    save_chart(fig, "benchmarks/mekong-pipeline-modes")


def holdout_chart():
    rows = read_csv(RESULTS / "independent_test_comparison.csv")
    labels = [row["architecture"].replace("MobileNetV3 U-Net", "MobileNetV3-Small U-Net")
              for row in rows]
    positions = range(len(rows))
    fig, ax = plt.subplots(figsize=(8.6, 4.2), layout="constrained")
    for key, label, color, offset in (
        ("val_iou", "Validation", BLUE, -0.17),
        ("test_iou", "Independent test", ORANGE, 0.17),
    ):
        bars = ax.barh([i + offset for i in positions],
                       [100 * float(row[key]) for row in rows], height=0.3,
                       color=color, label=label)
        ax.bar_label(bars, fmt="%.2f%%", padding=5)
    ax.set(yticks=list(positions), yticklabels=labels, xlabel="Water IoU (%)",
           xlim=(0, 100), title="Validation and independent test IoU")
    ax.invert_yaxis()
    ax.legend(loc="lower center", bbox_to_anchor=(0.5, -0.28), ncol=2, frameon=False)
    save_chart(fig, "evaluation/validation-vs-independent")


if __name__ == "__main__":
    copy_notebook_panels()
    split_chart()
    class_chart()
    coverage_chart()
    pipeline_chart()
    holdout_chart()
