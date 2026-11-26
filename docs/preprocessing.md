# SAR preprocessing

Both training and production inference use the same normalization implementation. It clips valid values by polarization to the fitted lower and upper bounds, subtracts the fitted channel mean, and divides by the greater of the channel standard deviation and epsilon. Invalid locations are filled with zero and tracked separately. Zero can also be a valid normalized value, so use the validity mask to distinguish them. The shipped configuration records training-only fitting, 1st and 99th percentile clipping, seed 42, and at most 5,000 sampled pixels per image. Use the bundle's YAML for production inference. [Training statistics](../ml/configs/preprocessing.yaml) · [Bundle statistics](../ml/artifacts/production/preprocessing.yaml) · [Normalization implementation](../ml/src/floodvision/preprocessing/normalization.py) · [Fitting analysis](../ml/notebooks/02_preprocessing_analysis.ipynb)

In training, raster band masks and finite-value checks determine input validity. The dataset applies `-1` to affected labels, switches the image to HWC for synchronized flips and right-angle rotations, and converts image and mask back to channel-first tensors. Validation uses the same fitted statistics and skips random augmentations. PyTorch DataLoaders batch the samples, shuffling training examples and preserving validation order. [Dataset](../ml/src/floodvision/datasets/flood_dataset.py) · [Transforms](../ml/src/floodvision/preprocessing/transforms.py) · [Training entry point](../ml/scripts/train.py)

Inference validates SAR metadata and uses the same channel normalization without augmentation. Edge padding is marked invalid. The model receives a float32 NCHW tensor. Postprocessing restores invalid output pixels to mask value `-1` and undefined probability values. [Inference preprocessor](../ml/src/floodvision/inference/preprocessor.py) · [Tile reader](../ml/src/floodvision/inference/tile_reader.py)

## Visual evidence

> **Figure P01 placeholder — redistribution clearance pending.** Before and after normalization. Saved output, cell index 12.

*Figure P01. Saved output, cell index 12. Raw and normalized VV and VH panels illustrate intensity scaling on one example.* [Source](../ml/notebooks/02_preprocessing_analysis.ipynb)

> **Figure P02 placeholder — redistribution clearance pending.** Augmentation alignment. Saved output, cell index 3.

*Figure P02. Saved output, cell index 3. Augmented SAR channels and the transformed mask share the same spatial transform.* [Source](../ml/notebooks/03_dataset_validation.ipynb)
