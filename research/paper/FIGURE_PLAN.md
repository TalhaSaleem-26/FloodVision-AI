# Manuscript figure plan

The proposed sequence uses existing figures without altering their content. The [figure index](../../docs/FIGURE_INDEX.md) records original notebook cells, source tables, resolution, provenance and publication limits. Prefer archived PDF masters or editable SVGs for print after confirming permission.

| Figure | Archived evidence | Proposed caption |
| --- | --- | --- |
| 1 | D01 · [SAR and label placeholder](../../docs/dataset.md) | Sentinel-1 VV and VH intensity panels and the corresponding hand-labeled water mask for one dataset tile. The panel illustrates model inputs and target semantics. |
| 2 | D02–D03 · [Split sizes](../../docs/assets/dataset/geographical-splits.svg) and [valid class distribution](../../docs/assets/dataset/valid-class-distribution.svg) | Tile counts for the three geographical partitions and valid-pixel class shares for training and validation. The class-share denominator excludes invalid labels. |
| 3 | A05–A08 · [Model diagrams](../../docs/models.md#architecture-schematics) | Model-specific encoder, decoder and recovery paths. U-Net variants use encoder skips. The Baseline CNN decodes the bottleneck directly. |
| 4 | T01 · [Loss comparison](../figures/baseline_performance_comparison.pdf) | Validation performance at selected checkpoints for the four Baseline CNN loss configurations. |
| 5 | T02 and E02 · [Learning curves](../figures/architecture_learning_curves.pdf) and [architecture comparison](../figures/architecture_performance_comparison.pdf) | Training and validation trajectories and selected-checkpoint validation metrics for the architecture comparison. The traces are single runs. |
| 6 | E05 and E01 · [Validation versus test IoU](../../docs/assets/evaluation/validation-vs-independent.svg) and [test metrics](../figures/independent_test_performance.pdf) | Pooled IoU is lower on held-out test events than on validation events for the four configured systems. |
| 7 | E03 · [Regional metrics](../figures/regional_generalization_comparison.pdf) | Independent test performance reported separately for Pakistan and Spain. Scores describe the recorded events and do not explain the gap. |
| 8 | E04, B01 and B02 · [Parameter counts](../figures/architecture_efficiency_comparison.pdf), [forward benchmark](../figures/inference_performance_comparison.pdf), and [pipeline modes](../../docs/assets/benchmarks/mekong-pipeline-modes.svg) | Parameter counts and device-specific forward measurements characterize model efficiency. A separate panel reports the recorded Mekong pipeline times in seconds. |
| 9 | Q01–Q06 · [Original regional panels](../figures/qualitative/) and [selection table](../experiment-results/qualitative_sample_selection.csv) | Best, median and worst within-region MobileNet IoU cases in Pakistan and Spain. Each panel shows input channels, labels, probability, four predicted masks and error maps. The rank-based cases illustrate behavior on a common set of inputs. |
| 10 | F01–F02 · [Coverage sensitivity](../figures/water_coverage_sensitivity.pdf) and [water-free errors](../figures/water_free_failure_analysis.pdf) | Prediction performance by labeled water-coverage group and false positives on water-free test tiles. Caption each panel with its aggregation method. |
| 11 | G01–G02 · [Raster, polygon and simplification placeholders](../../docs/geospatial.md) | Geospatial output from the reference pipeline. Areas represent predicted water, and visual similarity should be assessed alongside raster reconstruction fidelity. |

## Qualitative supplement

Retain the original labels, scale, and legends for each case. The archived sequence is [Pakistan best](../figures/qualitative/pakistan_best_Pakistan_35915.pdf), [median](../figures/qualitative/pakistan_median_Pakistan_664885.pdf), [worst](../figures/qualitative/pakistan_worst_Pakistan_366265.pdf), [Spain best](../figures/qualitative/spain_best_Spain_5923267.pdf), [median](../figures/qualitative/spain_median_Spain_2594119.pdf), and [worst](../figures/qualitative/spain_worst_Spain_2472849.pdf). Keep all six in the manuscript or supplement. These rank-selected scenes are descriptive examples.

The [large-raster panel](../experiment-results/pipeline/large_raster_validation.png) is a supplementary execution demonstration using repeated input. It does not provide independent large-scene ground truth. The LaTeX foundation embeds selected figures and links the rest through this plan.
