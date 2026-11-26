# Phase 44.2 visual documentation report

Branch `docs/phase-44`. This pass extended the existing Phase 44 documentation. It added visual evidence from the archived experiments, saved notebook outputs, coverage reports, and source code.

## Asset audit and disposition

| Evidence | Original location and quality | Documentation use |
| --- | --- | --- |
| Architecture and workflow | Four existing Mermaid diagrams and the implemented model, training, inference and geospatial source | Preserved the original diagrams and added seven source-derived diagrams. The proposed backend services are labeled separately |
| Dataset and preprocessing | Saved outputs in notebooks 01–03. The notebook PNGs are suitable for documentation at their original resolution | Extracted representative SAR and label, normalization, and augmentation panels. Generated split and valid-pixel distribution charts |
| Training and evaluation | High-resolution PNGs and PDF masters in the research figure archive. Raw scores and selection data are in tracked CSVs | Embedded loss comparisons, learning curves, validation metrics, independent results and regional comparisons. Generated a paired validation and independent IoU chart |
| Performance | Archived CPU and GPU model-forward figure and the separate pipeline-mode table | Reused the forward benchmark. Generated a separate pipeline processing chart in seconds |
| Qualitative results and failures | Six regional examples at 4353 × 3460 pixels with PDF masters, plus coverage-sensitivity and water-free plots | Included the same best, median and worst selections from both regions. Preserved probability and error legends |
| Tiled and geospatial validation | Notebooks 11–14 and the tracked large-raster PNG | Extracted reference prediction, tiling diagnostics, raster-to-vector and geometry comparison panels. Linked the original large-raster figure and documented its synthetic construction |
| Testing | Phase 43 original and final coverage JSON files | Generated a baseline-to-final chart using statement and branch coverage fields |

The final [figure index](FIGURE_INDEX.md) records **29 raster figure placements** and **11 Mermaid diagrams**. Of the raster figures, **16** link to unmodified research originals, **8** are byte-identical notebook PNG extractions, and **5** are new charts with editable SVG and 300 dpi PNG formats. The [asset guide](assets/README.md) maps the requested categories to either the structured asset directories, the research archive, or inline Mermaid.

No new confidence intervals, multi-seed results, additional geographical examples, or independent large-raster ground truth were available from the audited artifacts. Figures make no claims about those gaps. The saved tile coverage and blend panels are diagnostics. The large-raster illustration uses repeated SAR input, so it cannot establish large-scene generalization. The smallest extracted image is 674 × 578 pixels. Use the original PDF or a generated vector chart where a paper needs scalable graphics.

## Visual verification

- All embedded PNGs passed Pillow format and integrity checks, and dimensions were inspected. Embedded images have alternative text, unique figure IDs, captions, and source links. Linked original PDFs passed file existence and header checks.
- All five new SVGs parsed as XML. Their value labels matched the corresponding tracked CSV or JSON fields after the documented rounding and millisecond-to-second conversion. Chart PNG metadata confirms approximately 300 dpi.
- Compared the eight extracted PNGs byte for byte with their original saved outputs. Viewed the five generated PNG charts, the archived Pakistan worst-case panel, and the geometry simplification panel with the available image viewer.
- Checked relative links and anchors and the dependency-free Mermaid flowchart structure and node references. Traced the architecture paths against the model, training, tiled inference and GIS source. A Mermaid renderer was unavailable in the existing environment, so GitHub layout and rendered Mermaid diagrams remain unverified.
- Reviewed the added text and selected images for inappropriate local paths and credentials. Figure reuse remains subject to the unresolved dataset and project licensing decisions described in the [dataset guide](dataset.md#attribution-and-licensing).
- No research notebook, experiment, or training run was executed. The 235-test result is the earlier [Phase 44 validation result](PHASE_44_DOCUMENTATION_REPORT.md). This visual-only pass did not rerun the suite.

## Phase 44.2 file inventory

The following lists only this visual pass. The prior Phase 44 work was already present in the working tree.

### Extended Markdown

- `README.md`
- `docs/README.md`
- `docs/architecture.md`
- `docs/backend-integration.md`
- `docs/dataset.md`
- `docs/geospatial.md`
- `docs/inference.md`
- `docs/models.md`
- `docs/preprocessing.md`
- `docs/testing.md`
- `docs/training.md`
- `research/EVALUATION.md`

### New documentation and build script

- `docs/FIGURE_INDEX.md`
- `docs/PHASE_44_VISUAL_REPORT.md`
- `docs/assets/README.md`
- `docs/build_visual_assets.py`

### New figure files

- `docs/assets/benchmarks/mekong-pipeline-modes.png`
- `docs/assets/benchmarks/mekong-pipeline-modes.svg`
- `docs/assets/dataset/geographical-splits.png`
- `docs/assets/dataset/geographical-splits.svg`
- `docs/assets/dataset/sar-labels.png`
- `docs/assets/dataset/valid-class-distribution.png`
- `docs/assets/dataset/valid-class-distribution.svg`
- `docs/assets/evaluation/validation-vs-independent.png`
- `docs/assets/evaluation/validation-vs-independent.svg`
- `docs/assets/geospatial/geometry-comparison.png`
- `docs/assets/geospatial/mask-and-polygons.png`
- `docs/assets/inference/hann-weights.png`
- `docs/assets/inference/reference-prediction.png`
- `docs/assets/inference/window-coverage.png`
- `docs/assets/preprocessing/augmentation.png`
- `docs/assets/preprocessing/normalization.png`
- `docs/assets/testing/coverage-progression.png`
- `docs/assets/testing/coverage-progression.svg`

## Protected-path verification

The protected tracked-path diff was empty for `ml/`, research result and figure directories, application code, dependency configuration, and the root license. This pass used saved outputs, archived evidence, and read-only source inspection. It did not read production weights or publish any dataset or artifact. No files were staged, committed, pushed or merged.
