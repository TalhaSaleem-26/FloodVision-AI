# Production inference

Use an authorized [model bundle](model-card.md) and a georeferenced two-band SAR GeoTIFF. Bands must be ordered VV then VH. The CLI requires CRS metadata and normally verifies the band descriptions. Use `--allow-unverified-band-order` only if missing or unrecognized descriptions are the sole issue and the band order has been independently confirmed. Known contradictory band descriptions are rejected. Area and vector operations have additional geometry constraints. [Input validator](../ml/src/floodvision/inference/validator.py) · [Geospatial constraints](geospatial.md)

From `ml/` in an activated or otherwise selected project environment:

```text
python scripts/predict.py --input scene.tif --bundle-dir artifacts/production --output-dir outputs/scene-analysis --device cpu --json
python scripts/predict.py --input scene.tif --output-dir outputs/scene-disk --storage disk --work-dir outputs/scratch --memory-budget-mib 128 --no-vectors --json
```

Select an absent output directory for each run. The second command uses the default bundle location and retains raster and area outputs. With `--inference-only`, the CLI keeps the analysis report and manifest and skips raster, vector and area work. `--no-rasters`, `--no-vectors` and `--no-area` control those operations independently. [CLI](../ml/scripts/predict.py)

## Tiling and resource limits

The production model takes 512 × 512 tiles. With the default 128-pixel overlap, the nominal stride is 384 pixels. The last window is anchored at the raster edge and small windows are padded with invalid pixels. The pipeline skips all-invalid windows and blends overlapping valid probabilities with positive-floor Hann weights before classification. Apply the threshold after blending. [Window generation](../ml/src/floodvision/inference/tiling.py) · [Accumulator](../ml/src/floodvision/inference/accumulator.py)

| Option | Default | Behavior |
| --- | --- | --- |
| Device | `auto` | Selects CUDA when available, otherwise CPU |
| Storage | `auto` | Chooses in-memory arrays or disk-backed memmaps |
| Memory budget | 128 MiB | Applies to accumulation buffers. Forced memory rejects estimates above the budget |
| Maximum raster pixels | 100,000,000 | Rejects rasters over the limit |
| Maximum windows | 1,000 | Rejects rasters requiring more tiles |
| Maximum vector pixels | 4,000,000 | Caps input to vectorization |
| Maximum regions | 100,000 | Caps polygon extraction |

The engine estimates accumulation at 13 bytes per raster pixel for two running float32 arrays, a final float32 probability map, and an int8 label mask. The budget does not account for the whole process, model activations, vector processing or concurrent jobs. Provide sufficient scratch disk for disk-backed runs. The memory budget flag expects a positive integer. [Pipeline defaults](../ml/src/floodvision/inference/pipeline_config.py) · [Storage implementation](../ml/src/floodvision/inference/tiled_predictor.py)

## Exit and output contracts

Exit code 0 indicates completion, 1 is a handled inference or value error, 2 is argparse rejection, 3 is an unexpected error, and 130 indicates interruption. With `--json`, successful results go to stdout and handled application errors are JSON on stderr. Argparse and interruption diagnostics can be plain text. With `--debug`, application errors can surface as tracebacks. The output directory contains reports and selected GIS files described in the [artifact guide](geospatial.md#analysis-artifacts). [CLI implementation](../ml/scripts/predict.py)

## Visual evidence

![Mekong pipeline mode timings. Recorded processing time in seconds for each mode on one reference scene.](assets/benchmarks/mekong-pipeline-modes.png)

*Figure B02. Recorded processing time in seconds for each mode on one reference scene. The internal timer excludes final report and manifest publication. These observations do not rank storage modes in general.* [Source](../research/experiment-results/pipeline/pipeline_mode_comparison.csv) · [SVG](assets/benchmarks/mekong-pipeline-modes.svg)

> **Figure I01 placeholder — redistribution clearance pending.** Reference segmentation panels. Saved output, cell index 21.

*Figure I01. Saved output, cell index 21. Raw and normalized VV, ground truth, water probability and predicted mask are shown together for one reference example.* [Source](../ml/notebooks/11_production_inference_validation.ipynb)

![Large raster pipeline validation. Archived VV, probability and mask output from the large-raster validation exercise.](../research/experiment-results/pipeline/large_raster_validation.png)

*Figure I04. Archived VV, probability and mask output from a larger synthetic raster made by repeating the real SAR input. It demonstrates tiled execution and does not measure independent detection accuracy.* [Source](../ml/notebooks/14_unified_pipeline_validation.ipynb)
