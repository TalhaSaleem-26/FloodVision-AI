# Evaluating Lightweight CNN Architectures for SAR-Based Water Segmentation Across Unseen Geographical Regions

## Abstract

We evaluated four convolutional architectures for binary surface-water segmentation using dual-polarization Sentinel-1 synthetic aperture radar (SAR) imagery from Sen1Floods11. The study used geographically separate training, validation, and independent test partitions. A Baseline CNN loss comparison selected unweighted binary cross-entropy plus Dice by validation IoU. Among the evaluated configurations, MobileNetV3-Small U-Net obtained the highest validation IoU (83.46%) and independent test IoU (51.76%), a decrease of 31.70 percentage points. Its pooled IoU differed substantially between Pakistan (27.28%) and Spain (69.76%). The model had the lowest measured batch-one forward latency among the four systems (71.99 ms on CPU and 9.35 ms on GPU), although the Baseline CNN and U-Net contained fewer parameters. Sparse-water and water-free cases exposed substantial failure modes, including false-positive water predictions. These single-seed observations support further evaluation of lightweight SAR segmentation under geographical shift. The accompanying tiled GIS pipeline is a research prototype for mapping predicted water. Its output alone cannot identify newly flooded areas.

**Keywords** · Sentinel-1, synthetic aperture radar, Sen1Floods11, surface water, semantic segmentation, geographical generalization, inference efficiency

## Introduction

A geographically transferable segmentation model would support analysis of water extent from SAR imagery when labeled scenes from the target event are unavailable. Its utility depends on performance outside the regions used to train and select the model. Validation performance, computational cost, and reliability on tiles where water occupies few pixels are separate concerns. This study compares the project’s configured CNNs under a common geographical protocol and examines how those concerns interact. The prediction target is water presence in a single acquisition. A persistent water body can satisfy that target, so identifying newly flooded extent requires additional evidence.

## Related work

Sen1Floods11 provides georeferenced examples for training and evaluating water and flood algorithms on Sentinel-1 SAR [1]. The compared architectures draw on the contracting and expanding paths of U-Net [2], residual feature extraction [3], and the resource-oriented MobileNetV3 family [4]. FloodVision uses project-specific SAR inputs and decoders. The architecture references establish design lineage. Their benchmark results use different tasks and cannot be compared directly with this study. The review of independent SAR segmentation studies, geographical domain shift, transfer learning, and imbalance-sensitive optimization remains open. The [literature review plan](LITERATURE_REVIEW_PLAN.md) defines the searches and eligibility criteria.

## Research questions and contributions

| Question | Working expectation | Evidence used |
| --- | --- | --- |
| How does the loss choice affect the Baseline CNN? | An overlap term may improve validation IoU. Positive weighting may shift the precision–recall balance. | Baseline loss comparison |
| How do complete CNN configurations compare? | Encoder and decoder choices may yield different accuracy and runtime profiles. | Validation-selected checkpoints and forward benchmarks |
| How much performance transfers geographically? | Shared evaluation conditions may still yield lower IoU on held-out regions. | Independent pooled and regional scores |
| How does water prevalence relate to errors? | Tiles with sparse water may be vulnerable to both missed features and false positives. | Coverage-group aggregates, water-free counts, and qualitative panels |
| What can run in a practical implementation? | Tiled inference and verified GIS artifacts can support repeatable local analysis. | Pipeline validation and timing reports |

The study contributes a documented comparison, a geographical error analysis, and a prototype demonstration. These are empirical and engineering contributions. The experiments do not identify a new architecture or isolate a causal mechanism for the regional score gap.

## Materials and methods

### Dataset and geographical splits

The study used the Sen1Floods11 v1.1 hand-labeled subset. Each 512 × 512 SAR tile contains VV and VH channels, in that order. The target uses 1 for water, 0 for non-water, and −1 for invalid locations. The project groups tiles by event region, rather than randomly mixing tiles within those regions.

| Partition | Tiles | Regions |
| --- | ---: | --- |
| Training | 340 | USA, India, Paraguay, Ghana, Sri Lanka, Somalia, Bolivia |
| Validation | 48 | Mekong, Nigeria |
| Independent test | 58 | Pakistan (28) and Spain (30) |

Water occupied 8.56% of valid labeled training pixels and 23.92% of valid labeled validation pixels in the archived class distribution. These denominators exclude invalid labels. The test partition was reserved for evaluation of validation-selected checkpoints. Region separation reduces direct regional leakage but does not establish independence between neighboring pixels or tiles within an event. See [Figures 1–2](FIGURE_PLAN.md) and [evidence E01–E02](EVIDENCE_MAP.md).

### SAR preprocessing

The archived normalization configuration records 1st and 99th percentile clipping fitted on the geographical training split, using sampling seed 42 and at most 5,000 samples per image. For each channel, valid values are clipped to the fitted bounds, centered by the fitted mean, and divided by the greater of the fitted standard deviation and epsilon. A pixel is invalid if either SAR band is invalid or nonfinite. Invalid normalized values are filled with zero and corresponding labels are ignored. Training applies synchronized flips and right-angle rotations to image and target. Validation and packaged inference use the fitted statistics without random augmentation. See [E03](EVIDENCE_MAP.md).

### CNN architectures

The Baseline CNN uses a pooled encoder and transposed-convolution decoder without encoder-to-decoder skip concatenation. U-Net adds corresponding-scale skips with a convolutional encoder trained from scratch. ResNet18 U-Net uses an adapted residual backbone and multiscale decoder skips. MobileNetV3-Small U-Net uses an adapted MobileNet encoder, lightweight depthwise-separable decoder blocks and bilinear resizing to input resolution. The two pretrained encoders adapt their first convolution to the two SAR channels. Each system emits one raw water logit per pixel. The comparisons change several design choices together, including initialization, width and decoder design. See [Figure 3](FIGURE_PLAN.md) and [E04](EVIDENCE_MAP.md).

### Experimental setup

EXP001–EXP004 compare masked BCE, weighted BCE, BCE plus Dice, and weighted BCE plus Dice on the Baseline CNN. EXP003, EXP005, EXP006, and EXP007 compare the four complete architecture configurations with unweighted BCE plus Dice. The archived configurations use seed 42, AdamW, and validation IoU for checkpoint selection. The MobileNet run specifies an initial learning rate of 0.001, batch size 4, a ReduceLROnPlateau scheduler, and early-stopping patience of 7 epochs. The resulting checkpoints were evaluated with a water probability threshold of 0.5. Invalid targets were excluded from loss and metric calculations. See [E05–E06](EVIDENCE_MAP.md) and the [reproducibility checklist](REPRODUCIBILITY_CHECKLIST.md).

### Evaluation metrics

Let TP, FP, FN, and TN denote confusion counts on valid pixels. Water IoU is TP/(TP+FP+FN), Dice is 2TP/(2TP+FP+FN), precision is TP/(TP+FP), and recall is TP/(TP+FN). For the main validation, independent test, and regional metrics, counts are pooled over pixels before the ratio is computed. This weights tiles by their contributions to the metric denominator. A macro mean instead computes each tile’s metric and averages the defined values, giving tiles equal weight. The coverage-group table records both mean tile IoU and pooled IoU. A pixel false-positive rate on water-free data uses FP/(FP+TN), distinct from the fraction of tiles with any false positives. See [E07](EVIDENCE_MAP.md).

## Experimental results

### Loss-function comparison

| Experiment | Loss | Best validation IoU | Validation precision | Validation recall |
| --- | --- | ---: | ---: | ---: |
| EXP001 | Masked BCE | 79.58% | 87.92% | 89.35% |
| EXP002 | Weighted BCE | 78.06% | 82.08% | 94.09% |
| EXP003 | BCE plus Dice | 81.12% | 91.96% | 87.31% |
| EXP004 | Weighted BCE plus Dice | 79.46% | 84.54% | 92.96% |

BCE plus Dice ranked highest by validation IoU in the Baseline comparison. Weighted BCE achieved greater recall and lower precision than that setting. This observed trade-off is specific to the compared configurations and seed. See [E06](EVIDENCE_MAP.md).

### Architecture and independent geographical evaluation

| Model | Parameters | Validation IoU | Test IoU | Test Dice | Test precision | Test recall | IoU decrease (pp) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Baseline CNN | 434,209 | 81.12% | 43.68% | 60.80% | 47.87% | 83.29% | 37.44 |
| U-Net | 482,593 | 82.03% | 38.02% | 55.09% | 40.26% | 87.20% | 44.02 |
| ResNet18 U-Net | 14,238,145 | 81.24% | 45.53% | 62.57% | 50.07% | 83.39% | 35.72 |
| MobileNetV3-Small U-Net | 1,034,057 | 83.46% | 51.76% | 68.21% | 56.62% | 85.78% | 31.70 |

All models attained lower independent test IoU than validation IoU. MobileNetV3-Small U-Net yielded the highest IoU on both partitions, while U-Net ranked second on validation and fourth on independent test. MobileNet’s pooled independent IoU was 51.76%, while the descriptive macro mean across its 58 defined per-tile IoUs was 35.20%. The aggregates answer different questions about performance.

| Model | Pakistan pooled IoU | Spain pooled IoU |
| --- | ---: | ---: |
| Baseline CNN | 20.52% | 62.74% |
| U-Net | 17.33% | 57.31% |
| ResNet18 U-Net | 21.65% | 64.02% |
| MobileNetV3-Small U-Net | 27.28% | 69.76% |

All four models scored lower in Pakistan. The observed difference for MobileNet was 42.49 percentage points, calculated before rounding. Pakistan had a lower water share among valid pixels and a higher invalid share of total pixels than Spain. These differences are compatible with a distribution shift and do not identify which factors caused the score gap. See [Figures 6–7](FIGURE_PLAN.md) and [E07–E09](EVIDENCE_MAP.md).

## Computational efficiency

| Model | CPU mean forward latency (ms) | GPU mean forward latency (ms) |
| --- | ---: | ---: |
| Baseline CNN | 144.93 | 14.77 |
| U-Net | 209.14 | 18.49 |
| ResNet18 U-Net | 258.22 | 27.05 |
| MobileNetV3-Small U-Net | 71.99 | 9.35 |

The archived benchmark used batch size 1, 10 warmup iterations and 50 measured iterations per reported device. Its device fields identify CPU and `cuda:0`. The exact benchmark host specifications have not been independently tied to those rows. MobileNet ranked first by mean latency on those devices and by independent IoU among the tested systems. Parameter count alone did not predict measured latency. The archived full in-memory and disk-backed pipeline runs recorded 3.41 s and 3.05 s, respectively, on the Mekong reference scene, using the pipeline’s internal timer before report and manifest publication. These observations include tiled processing and enabled GIS operations and do not establish a general advantage for either storage mode. See [E10–E11](EVIDENCE_MAP.md).

## Qualitative analysis

The archive selects the best, median, and worst cases within Pakistan and Spain using MobileNet per-image IoU. The six panels show normalized VV/VH, the ground-truth mask, MobileNet probability, masks from all four systems, and false-positive and false-negative overlays. Pakistan_35915 and Spain_5923267 show successful delineations under the selection rule. Pakistan_664885 and Spain_2594119 show intermediate agreement. Pakistan_366265 and Spain_2472849 depict poor overlap in scenes with very little labeled water. The selections provide comparisons on shared scenes across models. They are neither random draws nor representative samples for estimating aggregate error. See [Figure 9](FIGURE_PLAN.md) and [E12](EVIDENCE_MAP.md).

## Failure analysis

For MobileNet, the very sparse group contained 10 tiles and had mean tile IoU of 9.21% and pooled IoU of 2.89%. The high-coverage group contained 11 tiles and reached 71.10% mean tile IoU and 71.62% pooled IoU. On seven water-free test tiles, MobileNet produced 202,493 false-positive pixels and a pooled false-positive rate of 14.05%. None of these seven predictions was false-positive-free. The archived examples show both disagreement along water boundaries and extensive predictions in areas labeled non-water. The strata differ in size and scene composition, so these observations do not isolate the effect of water coverage. See [Figure 10](FIGURE_PLAN.md) and [E13](EVIDENCE_MAP.md).

## Discussion

The reported accuracy–latency comparison supports choosing MobileNetV3-Small U-Net for the tested prototype. Its independent precision and recall leave substantial room for reducing false positives. The validation-to-test decrease across every configuration suggests that checkpoint selection within the validation geography is insufficient to predict geographical portability. Sparse-water behavior and the difference between pooled and per-tile scores further show how a single aggregate can obscure the errors encountered by individual scenes.

## Practical system implementation

The prototype uses a manifest-verified MobileNetV3-Small U-Net model bundle. The library validates the SAR bands and georeferencing, normalizes and processes overlapping tiles, blends valid probabilities, applies the fixed threshold, and preserves the invalid mask. Configurable memory and disk-backed accumulation support larger raster processing. Optional GIS stages compute geodesic water area, export rasters and polygons, and assess simplified geometry by raster reconstruction. Local outputs are staged and verified before publication. The Mekong regression checks prediction consistency on a validation-region image. The synthetic larger-raster demonstration checks pipeline execution and cannot quantify natural large-scene accuracy. See [E11 and E14](EVIDENCE_MAP.md).

## Threats to validity

The archived runs use one seed and a limited set of regions. There are no repeated-run confidence intervals or formal tests of differences. Spatial dependence makes pixels unsuitable as independent replicates for uncertainty estimation. Differences in backbone pretraining, decoder design, and parameter count confound causal architecture comparisons. Retrospective inspection of the test split can influence later choices, so a follow-up should retain a new untouched event set. The qualitative selection is outcome-dependent, and instrumentation and hardware constrain efficiency comparisons.

## Limitations

Binary labels and single-date SAR imagery do not identify whether a mapped water body is newly flooded. Limited held-out regions, differing water prevalence and invalid coverage, and dry-tile false positives restrict use. The pipeline requires compatible raster metadata and has memory, disk, and geometry limits. The prototype has not been validated as an emergency warning or evacuation system. Artifact and dataset redistribution rights remain unresolved.

## Future work

Repeat training across seeds and more held-out events, then report uncertainty at the event level. Separate the contribution of pretraining, encoder choice and decoder capacity in controlled comparisons. Evaluate calibration, precision–recall trade-offs and sparse-water false positives on a fresh split. A separate flood-change task should incorporate temporal reference imagery and independent newly flooded labels. Report benchmark host details and measure reproducible end-to-end latency, scratch disk use, and concurrent performance before assessing service readiness.

## Conclusion

The compact MobileNetV3-Small U-Net configuration achieved the highest IoU and lowest measured forward latency among the compared models. Independent evaluation revealed substantial regional degradation and a pronounced failure mode on very sparse and water-free tiles. The evidence supports using the prototype for reproducible surface-water analysis with explicit uncertainty about transfer and errors. It does not establish operational flood-detection readiness.

## References

1. Bonafilia, D., Tellman, B., Anderson, T., and Issenberg, E. (2020). *Sen1Floods11: A Georeferenced Dataset to Train and Test Deep Learning Flood Algorithms for Sentinel-1*. CVPR Workshops. [Proceedings entry](https://openaccess.thecvf.com/CVPR2020_workshops/CVPR2020_w11).
2. Ronneberger, O., Fischer, P., and Brox, T. (2015). *U-Net: Convolutional Networks for Biomedical Image Segmentation*. [arXiv:1505.04597](https://arxiv.org/abs/1505.04597).
3. He, K., Zhang, X., Ren, S., and Sun, J. (2016). *Deep Residual Learning for Image Recognition*. CVPR. [Proceedings entry](https://openaccess.thecvf.com/content_cvpr_2016/html/He_Deep_Residual_Learning_CVPR_2016_paper.html).
4. Howard, A., Sandler, M., Chu, G., et al. (2019). *Searching for MobileNetV3*. ICCV. [Proceedings paper](https://openaccess.thecvf.com/content_ICCV_2019/papers/Howard_Searching_for_MobileNetV3_ICCV_2019_paper.pdf).

See the [evidence map](EVIDENCE_MAP.md), [table plan](TABLE_PLAN.md), and [LaTeX foundation](latex/README.md). This is an internal manuscript draft.
