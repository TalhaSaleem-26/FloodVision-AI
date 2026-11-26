# Research reproducibility checklist

## Recorded inputs and settings

- [x] Dataset configuration declares Sen1Floods11 v1.1, paired `S1Hand` and `LabelHand` GeoTIFFs, VV/VH order and label codes. Obtain permitted access separately. [Dataset configuration](../../ml/configs/dataset.yaml) · [Dataset setup](../../docs/dataset.md)
- [x] Geographical train, validation and test CSVs are tracked. Preserve the event assignments and use the independent partition only for evaluation of selected checkpoints. [Split files](../../ml/data/splits/geographical/) · [Split policy](../../ml/configs/split.yaml)
- [x] Normalizer uses frozen training-only statistics and validity masks. Training data transformations are synchronized with masks. [Configuration](../../ml/configs/preprocessing.yaml) · [Preprocessing guide](../../docs/preprocessing.md)
- [x] Experiment configurations record model and optimizer parameters, loss, threshold and seed 42. Choose a fresh name and retain separate output paths for any later reproduction. [Configurations](../../ml/configs/) · [Training guide](../../docs/training.md)
- [x] Pooled validation IoU selects checkpoints. Independent evaluation uses valid-pixel confusion counts. Check per-tile denominators separately for macro summaries. [Evaluation](../EVALUATION.md) · [Evidence map](EVIDENCE_MAP.md)
- [x] Model-forward measurements record batch size 1, 10 warmups, 50 measured iterations, and CPU or `cuda:0`. Report pipeline timings separately. [Forward benchmark](../experiment-results/inference_benchmark.csv) · [Pipeline modes](../experiment-results/pipeline/pipeline_mode_comparison.csv)
- [x] Package declares Python 3.11–3.12. The archived production bundle metadata separately records its artifact-generation runtime. A saved baseline training notebook shows a Tesla T4 in that session. That record does not identify the host for all model-forward benchmark rows. [Package](../../ml/pyproject.toml) · [Training notebook](../../ml/notebooks/07_baseline_gpu_experiments.ipynb) · [Artifact metadata](../../ml/artifacts/production/metadata.json)
- [x] Use a separately provisioned complete production bundle. Verify the original manifest, weights and matching preprocessing YAML before using the packaged model. The reference regression also requires the local Mekong input. [Bundle](../../docs/model-card.md#bundle-layout-and-integrity) · [Reference test](../../ml/tests/regression/test_reference_prediction.py)
- [x] External Python dependencies and installation steps are documented. Training with pretrained initialization also requires authorized access to the appropriate upstream weights or a valid local cache. [Developer setup](../../docs/developer.md)

## Open reproducibility requirements

- [ ] Archive exact dependency versions for each training and evaluation run, including accelerator drivers and host configuration for the forward benchmark. Capture CPU model, thread policy, GPU model and CUDA settings.
- [ ] Reconcile the small, below-rounding ResNet18 pooled IoU discrepancy recorded in the [evidence map](EVIDENCE_MAP.md#archive-consistency-note).
- [ ] Add multi-seed and event-level uncertainty analyses on a predeclared protocol. Reserve fresh events for future tuned models.
- [ ] Confirm dataset release terms, project code license and model redistribution rights before external archival. No private storage path or production weight file is part of the paper package. [Licensing status](../../docs/dataset.md#attribution-and-licensing)
- [ ] Document confirmed author roles and disclosures before submitting to a venue. This repository draft provides no affiliation, funding or acknowledgment claims.
