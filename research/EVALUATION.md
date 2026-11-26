# Experimental results and interpretation

## Baseline loss ablation

| EXP | Loss | Best validation IoU |
| --- | --- | ---: |
| EXP003 | BCE plus Dice | 81.12% |
| EXP001 | Masked BCE | 79.58% |
| EXP004 | Weighted BCE plus Dice | 79.46% |
| EXP002 | Weighted BCE | 78.06% |

BCE plus Dice ranked first by validation IoU in this comparison. Weighted BCE had higher recall than BCE plus Dice and lower precision. This pattern is consistent with a recall and false-positive trade-off in this run. [Ablation table](experiment-results/baseline_loss_ablation.csv) · [Confusion matrices](figures/baseline_confusion_matrices.png)

## Validation and independent evaluation

| Model | Validation IoU | Validation Dice | Test IoU | Test Dice | Test precision | Test recall |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| MobileNetV3-Small U-Net | 83.46% | 90.98% | 51.76% | 68.21% | 56.62% | 85.78% |
| ResNet18 U-Net | 81.24% | 89.65% | 45.53% | 62.57% | 50.07% | 83.39% |
| Baseline CNN | 81.12% | 89.57% | 43.68% | 60.80% | 47.87% | 83.29% |
| U-Net | 82.03% | 90.13% | 38.02% | 55.09% | 40.26% | 87.20% |

IoU is the intersection divided by the union of predicted and labeled water pixels. Dice gives twice the true positives divided by twice the true positives plus false positives and false negatives. Precision measures correctness among predicted water pixels, and recall measures detection among labeled water pixels. The figures use valid-pixel confusion counts. Independent test values are lower than validation IoU for every architecture in this study. [Architecture metrics](experiment-results/architecture_comparison.csv) · [Independent test table](experiment-results/independent_test_comparison.csv) · [Metric code](../ml/src/floodvision/metrics/segmentation.py)

The selected MobileNet model reached 27.28% IoU on 28 Pakistan tiles and 69.76% on 30 Spain tiles. Pakistan has a lower valid-pixel water share and a higher invalid-pixel share in the reported test distribution. Those differences provide context and do not establish the cause of the score gap. [Regional model scores](experiment-results/regional_test_comparison.csv) · [Regional class distribution](experiment-results/test_regional_class_distribution.csv)

## Model latency and pipeline timing

| Model | CPU mean forward latency | GPU mean forward latency |
| --- | ---: | ---: |
| MobileNetV3-Small U-Net | 71.99 ms | 9.35 ms |
| Baseline CNN | 144.93 ms | 14.77 ms |
| U-Net | 209.14 ms | 18.49 ms |
| ResNet18 U-Net | 258.22 ms | 27.05 ms |

The recorded forward benchmark used batch size 1, 10 warmup iterations and 50 measured iterations on each reported device. Results describe the measured environment and model execution scope. MobileNet offers the best measured latency and highest validation and independent IoU among the four tested configurations. [Inference benchmark](experiment-results/inference_benchmark.csv) · [Model metadata](../ml/artifacts/production/metadata.json)

A separately recorded Mekong run measured 3.41 s for the in-memory full pipeline and 3.05 s for disk-backed full processing. Both produced 66,106 predicted water pixels. These are observed pipeline-mode timings for a reference scene, with tiling and enabled GIS operations, and include different work from the forward benchmark. The internal pipeline timer is captured before analysis report and manifest publication. The table does not establish that disk-backed processing is generally faster. [Pipeline modes](experiment-results/pipeline/pipeline_mode_comparison.csv) · [Timing implementation](../ml/src/floodvision/inference/pipeline.py)

## Failure analysis

The water-coverage sensitivity table and qualitative figures show why aggregate scores are insufficient for sparse water or water-free tiles. MobileNet's global false-positive rate on the seven tracked water-free test chips was 14.05%, and none of those predictions was completely clean. Treat those observations as properties of that subset. Review the example maps alongside the per-image scores to see where predictions miss small features or overpredict water. A predicted water polygon can represent permanent water or a false positive. Establishing newly flooded extent requires additional temporal or independent evidence. [Water-free comparison](experiment-results/water_free_architecture_comparison.csv) · [Coverage sensitivity](experiment-results/water_coverage_sensitivity.csv) · [Qualitative examples](figures/qualitative/) · [Research limitations](../docs/limitations.md)

## Visual evidence

![Architecture performance on validation. EXP003 and EXP005–EXP007 validation metrics at the selected checkpoints.](figures/architecture_performance_comparison.png)

*Figure E02. EXP003 and EXP005–EXP007 validation metrics at the selected checkpoints. Independent test results are reported separately.* [Source](experiment-results/architecture_comparison.csv) · [Original PDF](figures/architecture_performance_comparison.pdf)

![Regional generalization. Independent test metrics grouped by Pakistan and Spain.](figures/regional_generalization_comparison.png)

*Figure E03. Independent test metrics grouped by Pakistan and Spain. The regional gaps do not isolate a causal explanation.* [Source](experiment-results/regional_test_comparison.csv) · [Original PDF](figures/regional_generalization_comparison.pdf)

![CPU and GPU inference benchmark. Model-only latency, throughput and GPU memory measurements in the benchmark environment.](figures/inference_performance_comparison.png)

*Figure B01. Model-only latency, throughput and GPU memory measurements in the benchmark environment. They exclude end-to-end pipeline work.* [Source](experiment-results/inference_benchmark.csv) · [Original PDF](figures/inference_performance_comparison.pdf)

![Performance by water-coverage group. Performance varies across the archived water-coverage bins.](figures/water_coverage_sensitivity.png)

*Figure F01. Performance varies across the archived water-coverage bins. Group sizes differ, and the grouping uses ground truth.* [Source](experiment-results/water_coverage_sensitivity.csv) · [Original PDF](figures/water_coverage_sensitivity.pdf)

![False positives on water-free tiles. Archived false-positive analysis on the seven water-free test tiles.](figures/water_free_failure_analysis.png)

*Figure F02. Archived false-positive analysis on the seven water-free test tiles. The subset does not estimate regional false-positive rates.* [Source](experiment-results/water_free_architecture_comparison.csv) · [Original PDF](figures/water_free_failure_analysis.pdf)

![Validation versus independent test IoU. Paired water IoU values at the selected checkpoints.](../docs/assets/evaluation/validation-vs-independent.png)

*Figure E05. Paired water IoU values at the selected checkpoints. The partitions contain distinct event regions.* [Source](experiment-results/independent_test_comparison.csv) · [SVG](../docs/assets/evaluation/validation-vs-independent.svg)

### Archived qualitative examples

The original selection contains the best, median and worst MobileNetV3-Small IoU samples within each test region. The panels compare normalized VV/VH, ground truth, water probability, four model masks and pixel-error maps. Red denotes false positives and yellow denotes false negatives. Open the image or PDF to inspect the dense panels at full size.

<details>
<summary>Figure Q01. Pakistan best archived example</summary>

![Pakistan best archived example. Pakistan_35915 is the best case under the archived within-region MobileNet IoU selection.](figures/qualitative/pakistan_best_Pakistan_35915.png)

*Figure Q01. Pakistan_35915 is the best case under the archived within-region MobileNet IoU selection. Inspect the SAR, ground-truth, prediction and error panels alongside the cohort-level results.* [Source](experiment-results/qualitative_sample_selection.csv) · [Original PDF](figures/qualitative/pakistan_best_Pakistan_35915.pdf)

</details>

<details>
<summary>Figure Q02. Pakistan median archived example</summary>

![Pakistan median archived example. Pakistan_664885 is the median case under the archived within-region MobileNet IoU selection.](figures/qualitative/pakistan_median_Pakistan_664885.png)

*Figure Q02. Pakistan_664885 is the median case under the archived within-region MobileNet IoU selection. Inspect the SAR, ground-truth, prediction and error panels alongside the cohort-level results.* [Source](experiment-results/qualitative_sample_selection.csv) · [Original PDF](figures/qualitative/pakistan_median_Pakistan_664885.pdf)

</details>

<details>
<summary>Figure Q03. Pakistan worst archived example</summary>

![Pakistan worst archived example. Pakistan_366265 is the worst case under the archived within-region MobileNet IoU selection.](figures/qualitative/pakistan_worst_Pakistan_366265.png)

*Figure Q03. Pakistan_366265 is the worst case under the archived within-region MobileNet IoU selection. Inspect the SAR, ground-truth, prediction and error panels alongside the cohort-level results.* [Source](experiment-results/qualitative_sample_selection.csv) · [Original PDF](figures/qualitative/pakistan_worst_Pakistan_366265.pdf)

</details>

<details>
<summary>Figure Q04. Spain best archived example</summary>

![Spain best archived example. Spain_5923267 is the best case under the archived within-region MobileNet IoU selection.](figures/qualitative/spain_best_Spain_5923267.png)

*Figure Q04. Spain_5923267 is the best case under the archived within-region MobileNet IoU selection. Inspect the SAR, ground-truth, prediction and error panels alongside the cohort-level results.* [Source](experiment-results/qualitative_sample_selection.csv) · [Original PDF](figures/qualitative/spain_best_Spain_5923267.pdf)

</details>

<details>
<summary>Figure Q05. Spain median archived example</summary>

![Spain median archived example. Spain_2594119 is the median case under the archived within-region MobileNet IoU selection.](figures/qualitative/spain_median_Spain_2594119.png)

*Figure Q05. Spain_2594119 is the median case under the archived within-region MobileNet IoU selection. Inspect the SAR, ground-truth, prediction and error panels alongside the cohort-level results.* [Source](experiment-results/qualitative_sample_selection.csv) · [Original PDF](figures/qualitative/spain_median_Spain_2594119.pdf)

</details>

<details>
<summary>Figure Q06. Spain worst archived example</summary>

![Spain worst archived example. Spain_2472849 is the worst case under the archived within-region MobileNet IoU selection.](figures/qualitative/spain_worst_Spain_2472849.png)

*Figure Q06. Spain_2472849 is the worst case under the archived within-region MobileNet IoU selection. Inspect the SAR, ground-truth, prediction and error panels alongside the cohort-level results.* [Source](experiment-results/qualitative_sample_selection.csv) · [Original PDF](figures/qualitative/spain_worst_Spain_2472849.pdf)

</details>
