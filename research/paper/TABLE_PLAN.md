# Manuscript table plan

The [draft](MANUSCRIPT_DRAFT.md) contains the main tables. The [evidence map](EVIDENCE_MAP.md) gives source columns and exceptions. Use the original values for calculations and round at display.

| Proposed table | Columns and presentation | Source and denominator |
| --- | --- | --- |
| 1. Dataset partitions | Role, tiles, region names, and valid water prevalence where recorded | [Geographical split CSVs](../../ml/data/splits/geographical/) and [split distribution](../experiment-results/split_class_distribution.csv). Water share excludes invalid pixels. |
| 2. Baseline loss comparison | Experiment ID, loss, selected epoch, validation IoU, precision and recall | [Loss ablation](../experiment-results/baseline_loss_ablation.csv). Pool valid validation pixels before computing ratios. |
| 3. Architecture comparison | Parameters, selected epoch, validation IoU and Dice, independent IoU, Dice, precision, recall and validation-to-test gap in percentage points | [Architecture comparison](../experiment-results/architecture_comparison.csv) and [independent results](../experiment-results/independent_test_comparison.csv). Report both partitions explicitly. |
| 4. Regional generalization | Region, tile count, model, pooled IoU and optional precision and recall | [Regional evaluation](../experiment-results/regional_test_comparison.csv). Ratios come from valid pixels pooled within each region. |
| 5. Computational performance | Model, device, batch size, warmups, measured iterations, mean and p95 forward latency in milliseconds; GPU memory in MiB where recorded | [Forward benchmark](../experiment-results/inference_benchmark.csv). Do not combine CPU and GPU peak-memory fields or compare forward timings with pipeline times. |
| 6. Coverage-stratified and dry-scene errors | Water-coverage group, total and defined tile counts, mean tile IoU, pooled IoU; separate water-free rows for pixel false-positive rates and clean tiles | [Coverage sensitivity](../experiment-results/water_coverage_sensitivity.csv) and [water-free comparison](../experiment-results/water_free_architecture_comparison.csv). The macro mean weights defined tiles equally; pooled IoU weights by the union denominator. |
| 7. Pipeline validation | Mode, storage, recorded processing seconds, predicted water pixels, area and artifact count where applicable | [Mekong mode comparison](../experiment-results/pipeline/pipeline_mode_comparison.csv). Treat blank area fields as unavailable in that mode and retain timing scope. |
| Supplement. Qualitative case selection | Region, rank, sample ID, MobileNet IoU and labeled water pixels | [Qualitative selection](../experiment-results/qualitative_sample_selection.csv). Preserve best, median and worst for both regions. |

For the final manuscript, report unmeasured quantities as unavailable. The archived tables do not establish uncertainty across seeds or benchmark hosts.
