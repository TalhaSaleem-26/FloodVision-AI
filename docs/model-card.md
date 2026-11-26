# Production model card

FloodVision AI packages MobileNetV3-Small U-Net version **1.0.0**, from experiment **EXP007**, checkpoint epoch **18**. The selected model has **1,034,057 parameters**. The original training used a pretrained encoder. The production bundle contains the trained state dictionary and matching preprocessing configuration. [Bundle metadata](../ml/artifacts/production/metadata.json) · [Original model card](../ml/artifacts/production/MODEL_CARD.md)

| Contract | Value |
| --- | --- |
| Model input | Float32 NCHW, one tile, VV then VH, 512 × 512 |
| Model output | One channel of logits, converted to water probability with sigmoid |
| Decision | Probability greater than or equal to 0.5 |
| Mask labels | `1` water, `0` non-water, `-1` invalid |

Validation IoU and Dice were **83.46%** and **90.98%**. Independent test IoU and Dice were **51.76%** and **68.21%**, with **56.62%** precision and **85.78%** recall. The results apply to the recorded geographical protocol. [Evaluation and benchmarks](../research/EVALUATION.md)

Use the model for research-oriented surface-water segmentation and GIS review. Its output includes permanent water and can produce false positives on dry scenes. Performance declines on some held-out regions and sparse-water scenes. It is unsuitable for emergency warnings, evacuation decisions or identifying new flooding from a single image. [Limitations](limitations.md)

## Bundle layout and integrity

The default directory is `ml/artifacts/production/`. A complete bundle contains:

```text
floodvision_mobilenetv3_v1.pt
preprocessing.yaml
metadata.json
MODEL_CARD.md
manifest.json
```

The weight file is Git-ignored. Use a separately provisioned, authorized copy of the exact bundle. The repository does not document a public weight distribution channel or a model license. Preserve the manifest and member bytes together.

From `ml/` with the package installed, verify the four manifest entries before loading weights:

```text
python -c "from floodvision.inference.model_loader import ModelLoader; print(ModelLoader('artifacts/production').verify_integrity())"
```

The loader also checks model and inference configuration compatibility when loading. A checksum validates the file against the provided manifest. Bundle provenance still depends on the trusted source of the manifest and weights. [Manifest](../ml/artifacts/production/manifest.json) · [Loader](../ml/src/floodvision/inference/model_loader.py)
