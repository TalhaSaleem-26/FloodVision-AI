# Research methodology

## Research question and hypothesis

Can a compact CNN segment surface water in dual-polarization Sentinel-1 SAR while retaining useful accuracy across unseen event regions? The working hypothesis was that overlap-aware loss and efficient encoder-decoder designs could improve the measured quality and latency trade-off. Regional differences in water prevalence, invalid coverage, event conditions and image appearance may limit geographical transfer.

## Experimental sequence

1. Use hand-labeled VV/VH chips and hold out entire regions for validation and independent testing. Fit normalization and calculate positive-class weights using the training partition. Exclude invalid pixels from targets, losses and metrics. [Dataset and geographical splits](../docs/dataset.md) · [Preprocessing](../docs/preprocessing.md)
2. Compare masked BCE, weighted BCE, BCE plus Dice and weighted BCE plus Dice on the Baseline CNN. The loss runs keep the same architecture and geographical data protocol. They use the checked-in training configurations and validation IoU for checkpoint selection. Compare the reported best validation checkpoints and read precision and recall alongside IoU. [Baseline ablation](experiment-results/baseline_loss_ablation.csv) · [Experiment notebook](../ml/notebooks/07_baseline_gpu_experiments.ipynb)
3. Compare Baseline CNN, U-Net, ResNet18 U-Net and MobileNetV3-Small U-Net using BCE plus Dice. The encoder, model size and use of pretrained initialization differ across variants. These are comparisons of configured systems. [Architecture comparison](experiment-results/architecture_comparison.csv) · [Model designs](../docs/models.md)
4. Evaluate the validation-selected checkpoints on Pakistan and Spain, then assess aggregate, regional, per-chip and water-free behavior. Treat the independent test as evidence for the tested split and document any later experiments that reuse it. [Independent results](experiment-results/independent_test_comparison.csv) · [Per-image metrics](experiment-results/per_image_test_metrics.csv)
5. Measure model-forward execution separately from tiled inference and application-facing pipeline work. Preserve device, batch size, warmup, measured iteration count and benchmark scope with comparisons. Use model accuracy, size and measured latency together for bundle selection. [Model benchmark](experiment-results/inference_benchmark.csv) · [Tiled benchmark](experiment-results/tiled_inference_benchmark_summary.csv) · [Pipeline benchmark](experiment-results/pipeline/pipeline_mode_comparison.csv)

## Reproduce the workflow

Use the original geographical split files, training-only statistics, model configuration, and an environment within the declared Python range. Read the experiment output tables before running new jobs. To reproduce training separately, provision the hand-labeled dataset, assign a fresh experiment name, follow the [training guide](../docs/training.md), and retain the environment and checkpoints alongside the metrics. To verify packaged inference, use the [manifest check](../docs/model-card.md#bundle-layout-and-integrity) and the [Mekong regression](../ml/tests/regression/test_reference_prediction.py). The Mekong regression checks prediction consistency on a validation-region scene. It does not provide a new estimate of independent generalization.

## Threats to validity and future work

The archived experiment suite uses a single seed. Event-level holdout reduces leakage across partitions but still samples only a limited geography. Region, label composition, water prevalence and acquisition conditions can move together. A stronger follow-up would repeat multiple seeds across more independent event splits, quantify event-level uncertainty, and isolate pretrained initialization from architecture changes. Dry and sparse-water false positives warrant targeted error analysis. A new-flood workflow would require independent temporal evidence and dedicated ground truth. FloodVision AI remains a research prototype.
