# System architecture

The ML package owns the dataset, model, training and inference contracts. Notebook outputs and tracked CSVs provide experiment evidence. The CLI wraps the same Python pipeline intended for future application integration.

```mermaid
flowchart TD
    A["GeoTIFF image and target pairs"] --> B["Split-aware dataset"]
    B --> C["Normalize and augment training samples"]
    C --> D["DataLoader and training engine"]
    D --> E["Masked loss and optimizer"]
    E --> F["Validation metrics"]
    F --> G["Checkpoint selection and CSV logs"]
    G --> H["Independent evaluation and bundle packaging"]
```

*Figure A02. Training and validation, with checkpoint selection before independent evaluation.* [Trainer source](../ml/src/floodvision/training/trainer.py)

```mermaid
flowchart TD
    A["Verified bundle"] --> D["Shared predictor"]
    B["Input GeoTIFF"] --> C["Validate and read padded windows"]
    C --> D
    D --> E["Weighted probability accumulation"]
    E --> F["Threshold and restore invalid pixels"]
    F --> G["Geospatial metadata and area"]
    F --> H["Raster exports"]
    F --> I["Vectorize and check geometry fidelity"]
    G --> J["Stage and verify artifacts"]
    H --> J
    I --> J
    J --> K["Publish analysis directory"]
```

*Figure A03. Local tiled inference and conditional geospatial outputs are coordinated by the production pipeline.* [Pipeline source](../ml/src/floodvision/inference/pipeline.py)

[Training orchestration](../ml/src/floodvision/training/trainer.py) manages epoch execution, scheduling and checkpoints. [The library pipeline](../ml/src/floodvision/inference/pipeline.py) owns each analysis and coordinates GIS work. [The tiled engine](../ml/src/floodvision/inference/tiled_predictor.py) streams raster windows, skips invalid tiles and closes accumulator storage on exit. [The artifact manager](../ml/src/floodvision/inference/artifact_manager.py) stages files, validates registered size and checksum, and renames the staging directory into place.

See [inference](inference.md) for defaults and [geospatial analytics](geospatial.md) for interpretation. Service orchestration and web maps are [proposed integration work](backend-integration.md).

## Detailed workflow

### Sliding-window tiled inference

```mermaid
flowchart TD
    A["Validate georeferenced raster"] --> B["Anchor overlapping windows and pad edges"]
    B --> C["Skip empty tiles and normalize valid tiles"]
    C --> D["Model logits and sigmoid probabilities"]
    D --> E["Crop to window and add weighted valid probabilities"]
    E --> F["Normalize accumulated weights and threshold"]
```

*Figure A09. Invalid pixels contribute no weight. Classification follows final probability blending.* [Source](../ml/src/floodvision/inference/tiled_predictor.py)

## Visual evidence

> **Figure I02 placeholder — redistribution clearance pending.** Window coverage. Saved output, cell index 2.

*Figure I02. Saved output, cell index 2. Synthetic window-coverage diagnostic illustrating overlap. This panel does not contain a satellite prediction.* [Source](../ml/notebooks/12_tiled_inference_validation.ipynb)

> **Figure I03 placeholder — redistribution clearance pending.** Hann blending weights. Saved output, cell index 4.

*Figure I03. Saved output, cell index 4. The two-dimensional weighting surface prioritizes tile interiors. Values are dimensionless.* [Source](../ml/notebooks/12_tiled_inference_validation.ipynb)
