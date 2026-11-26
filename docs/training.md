# Training and reproducibility

Training starts from an experiment YAML. Keep the model, loss, data paths, seed, optimizer and checkpoint selection settings with each run. The trainer uses AdamW and can schedule learning rate with ReduceLROnPlateau. For the selected EXP007 configuration, BCE and Dice each have weight 0.5, the initial learning rate is 0.001, the configured batch size is 4, and early stopping patience is 7. The training script supports a shorter smoke-test mode that still runs training. [EXP007 configuration](../ml/configs/mobilenet_unet.yaml) · [Training script](../ml/scripts/train.py)

Masked BCE and Dice exclude invalid targets. BCE supports positive-class weighting, and the project evaluated weighted and unweighted variants before choosing BCE plus Dice. The engine skips fully invalid batches, rejects nonfinite losses and aggregates epoch loss by valid pixel count. Validation runs in evaluation mode without gradient updates. IoU, Dice, precision, recall, accuracy and specificity derive from the valid-pixel confusion counts. [Loss factory](../ml/src/floodvision/losses/factory.py) · [Training engine](../ml/src/floodvision/training/engine.py) · [Metrics](../ml/src/floodvision/metrics/segmentation.py)

The trainer records epoch metrics to CSV and writes `best.pt` on improvement and `last.pt` after each completed epoch. Checkpoints contain model and optimizer state, optional scheduler state, epoch, best score and configuration. Experiment names select output directories beneath `ml/experiments/`. Choose a distinct experiment name in a separate experiment configuration when reproducing results so existing history and checkpoints stay intact. [Trainer](../ml/src/floodvision/training/trainer.py) · [Checkpoint format](../ml/src/floodvision/training/checkpoint.py)

The training entry point resolves the configuration relative to `ml/` and also accepts an absolute path. After preparing the dataset and making a separate experiment configuration with a unique name, use the following from `ml/`. These are reproduction commands and were reviewed without launching training during documentation validation.

```text
python scripts/train.py --config configs/reproduction.yaml
python scripts/train.py --config configs/reproduction.yaml --smoke-test
```

The example assumes you have created `configs/reproduction.yaml` from the tracked model configuration. Preserve the geographical splits and training-only preprocessing values. Capture the code revision, data version, environment and checkpoint selection. Seeding covers Python, NumPy and PyTorch. Accelerator and dependency differences can still affect results. [Seed utility](../ml/src/floodvision/utils/seed.py) · [Research methodology](../research/METHODOLOGY.md)

## Visual evidence

![Baseline loss comparison. EXP001–EXP004 validation scores compare losses on the same Baseline CNN.](../research/figures/baseline_performance_comparison.png)

*Figure T01. EXP001–EXP004 validation scores compare losses on the same Baseline CNN. These are validation results from the recorded runs.* [Source](../research/experiment-results/baseline_loss_ablation.csv) · [Original PDF](../research/figures/baseline_performance_comparison.pdf)

![Architecture learning curves. Archived curves for EXP003 and EXP005–EXP007 show training and validation trajectories.](../research/figures/architecture_learning_curves.png)

*Figure T02. Archived curves for EXP003 and EXP005–EXP007 show training and validation trajectories. They do not measure variability across seeds.* [Source](../research/experiment-results/architecture_comparison.csv) · [Original PDF](../research/figures/architecture_learning_curves.pdf)
