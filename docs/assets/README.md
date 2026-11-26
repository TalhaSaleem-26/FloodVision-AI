# Documentation assets

| Category | Evidence location |
| --- | --- |
| Architecture | Inline Mermaid in the [architecture guide](../architecture.md), [model guide](../models.md), [geospatial guide](../geospatial.md) and [backend proposal](../backend-integration.md) |
| Dataset | [Split counts and class distribution](dataset/) and [SAR and label placeholder](../dataset.md) |
| Preprocessing | [Normalization and augmentation placeholders](../preprocessing.md) |
| Training | Original [training figures](../../research/figures/) |
| Evaluation | [Validation versus independent test](evaluation/) and original [evaluation figures](../../research/figures/) |
| Benchmarks | [Pipeline mode chart](benchmarks/) and original [model benchmark](../../research/figures/inference_performance_comparison.png) |
| Qualitative | Original [best, median and worst regional cases](../../research/figures/qualitative/) |
| Failure analysis | Original [water-free failure analysis](../../research/figures/water_free_failure_analysis.png) and [coverage sensitivity](../../research/figures/water_coverage_sensitivity.png) |
| Inference | [Reference panel placeholder](../inference.md), [tiling placeholders](../architecture.md), and archived [large-raster result](../../research/experiment-results/pipeline/large_raster_validation.png) |
| Geospatial | [Polygon extraction and simplification placeholders](../geospatial.md) |
| Testing | [Coverage progression](testing/) |

Generated charts have editable SVG and 300 dpi PNG versions. Eight saved notebook panels are held locally pending redistribution clearance. Their figure IDs, source notebooks and cell numbers are listed in the [figure index](../FIGURE_INDEX.md). The [closure report](../PHASE_44_FINAL_REPORT.md#asset-disposition) lists the local paths.

To rebuild the documentation assets from the repository root, use the established environment with Matplotlib already available. The script reads saved evidence and does not execute notebooks.

```powershell
$env:MPLCONFIGDIR = Join-Path ([IO.Path]::GetTempPath()) ([guid]::NewGuid().ToString())
ml/.venv/Scripts/python.exe -B docs/build_visual_assets.py
```
