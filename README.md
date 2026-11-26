# FloodVision AI

FloodVision AI segments surface water in dual-polarization Sentinel-1 SAR imagery and turns pixel predictions into georeferenced rasters, polygons, and area summaries. It investigates how CNN architectures and loss functions affect water segmentation on geographically held-out events.

The ML package supports CPU and CUDA model inference, overlapping tiles, disk-backed accumulation, and transactional GIS exports. It is a research prototype. Predicted water can include permanent water bodies, and the system is unsuitable for operational emergency warnings.

```mermaid
flowchart LR
    A["Sen1Floods11 and geographical splits"] --> B["Training and validation"]
    B --> C["Verified MobileNetV3 model bundle"]
    D["VV and VH GeoTIFF"] --> E["Validate, tile and normalize"]
    C --> F["PyTorch inference"]
    E --> F
    F --> G["Blend probabilities and classify pixels"]
    G --> H["GeoTIFF, areas and GeoJSON"]
    H --> I["Analysis report and manifest"]
```

*Figure A01. Training produces the verified bundle consumed by the local inference and GIS workflow.* [Pipeline source](ml/src/floodvision/inference/pipeline.py)

## Research results

The project compared four PyTorch CNNs on the Sen1Floods11 hand-labeled subset. The geographical split contains 340 training, 48 validation, and 58 independent test tiles. Evaluation excludes invalid pixels. The independent test set contains Pakistan and Spain events, while model checkpoints were selected on validation results. See the [dataset guide](docs/dataset.md) and [research evaluation](research/EVALUATION.md).

| Architecture | Parameters | Validation IoU | Independent test IoU |
| --- | ---: | ---: | ---: |
| Baseline CNN | 434,209 | 81.12% | 43.68% |
| U-Net | 482,593 | 82.03% | 38.02% |
| ResNet18 U-Net | 14,238,145 | 81.24% | 45.53% |
| MobileNetV3-Small U-Net | 1,034,057 | 83.46% | 51.76% |

MobileNetV3-Small U-Net led this comparison on validation and independent test IoU and had the lowest measured batch-one model latency, **71.99 ms on CPU** and **9.35 ms on GPU**. These measurements cover the model forward pass. A separate Mekong full-pipeline run with in-memory accumulation recorded **3.41 s**. The benchmark environments and scopes differ. On the independent test, the selected model reached **27.28% IoU in Pakistan** and **69.76% in Spain**, showing how much performance can vary by region. [Architecture results](research/experiment-results/architecture_comparison.csv) · [Independent results](research/experiment-results/independent_test_comparison.csv) · [Model latency](research/experiment-results/inference_benchmark.csv) · [Pipeline timings](research/experiment-results/pipeline/pipeline_mode_comparison.csv) · [Regional results](research/experiment-results/regional_test_comparison.csv)

![Independent test performance. Held-out results for the four architectures.](research/figures/independent_test_performance.png)

*Figure E01. Held-out results for the four architectures. The comparison covers Pakistan and Spain in the project split.* [Source](research/experiment-results/independent_test_comparison.csv) · [Original PDF](research/figures/independent_test_performance.pdf)

## Quick start

The package declares Python 3.11–3.12. From the repository root in Windows PowerShell, create a virtual environment and install the editable package. The [developer guide](docs/developer.md) also covers Linux and the original artifact environment.

```powershell
py -3.12 -m venv ml/.venv
Set-Location ml
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
.\.venv\Scripts\python.exe scripts/predict.py --help
```

With an authorized local [production bundle](docs/model-card.md) and a compatible two-band GeoTIFF at `scene.tif`, run this from `ml/`. Use a fresh output directory.

```powershell
.\.venv\Scripts\python.exe scripts/predict.py --input scene.tif --bundle-dir artifacts/production --output-dir outputs/scene-analysis --device cpu --json
```

The CLI verifies the model manifest before loading the weights. The [inference guide](docs/inference.md) explains band order, storage options, and artifacts. The production weight file is managed separately from Git.

## Documentation and project status

| Start here | Contents |
| --- | --- |
| [Documentation index](docs/README.md) | Technical guides, developer setup, and reproducibility |
| [Research methodology](research/METHODOLOGY.md) | Experimental design, loss comparisons, and threats to validity |
| [Evaluation](research/EVALUATION.md) | Validation, independent tests, latency, and failure analysis |
| [Production model](docs/model-card.md) | Version, input and output contract, integrity, and intended use |
| [Backend integration](docs/backend-integration.md) | Existing Python interface and proposed service design |
| [Testing](docs/testing.md) | 235 Phase 43 passes, 88.80% statement coverage, and 70.08% branch coverage |
| [Figure index](docs/FIGURE_INDEX.md) | Figure provenance, original PDFs, and publication limitations |

The ML implementation lives in `ml/src/floodvision/`, with entry points in `ml/scripts/`, configuration in `ml/configs/`, and automated tests in `ml/tests/`. Checked-in tables, figures, and benchmark reports live under [research](research/). The `backend/` and `frontend/` directories are reserved for application work. The proposed roadmap covers queued inference, artifact delivery, map visualization, and wider geographical evaluation.

Code and model licensing decisions remain unresolved. The repository's [LICENSE](LICENSE) file is empty. See [dataset attribution and licensing status](docs/dataset.md#attribution-and-licensing) and [known limitations](docs/limitations.md).
