# Phase 45.6I research intelligence

## Evidence checkpoint

The Research Intelligence Center is an authenticated lazy route backed by a versioned extract of the repository research tables and locally archived training logs. The extract records each source path, original field names and SHA-256 with line endings normalized to LF. The application builds from the extract. Regenerating or checking it requires the full experiment logs in the ignored `ml/experiments/` directory. This is read-only research content and requires no API or database migration.

| Display | Source |
| --- | --- |
| Loss ablation and validation leaderboard | `research/experiment-results/baseline_loss_ablation.csv` and `architecture_comparison.csv` |
| Independent and regional threshold-based metrics | `research/experiment-results/independent_test_comparison.csv` and `regional_test_comparison.csv` |
| Per-epoch training and validation curves | Full-run `ml/experiments/*/metrics.csv` records keyed by experiment |
| Split sizes and class distribution | `split_class_distribution.csv`, `test_regional_class_distribution.csv` and `ml/configs/split.yaml` |
| Forward latency, benchmark scope and GPU memory | `research/experiment-results/inference_benchmark.csv` |
| Validation scene pipeline timings | `research/experiment-results/pipeline/pipeline_mode_comparison.csv` |
| Water-free and coverage-stratified performance | `water_free_architecture_comparison.csv` and `water_coverage_sensitivity.csv` |
| Model card and methodology | `ml/artifacts/production/MODEL_CARD.md`, `research/METHODOLOGY.md`, `docs/models.md`, and `ml/configs/preprocessing.yaml` |

Dataset imagery and manuscript contents are excluded from the extract. The archive reports a small unresolved pooled ResNet18 IoU discrepancy between the summary and recomputed per-image data. Both values round to 45.53%. The interface uses the archived summary and discloses the discrepancy.

## Local acceptance

The evidence regeneration check, TypeScript, ESLint, and production build passed. The isolated authenticated Chromium test passed in 17.12 seconds with one inherited Starlette warning. It verified route-level evidence loading, experiment filtering and sort order, missing independent results, keyboard epoch selection, the Pakistan and Spain figures, GPU benchmark switching, the model card download and provenance disclosure. Axe reported no violations in the scanned research view. The desktop, tablet and mobile screenshots were captured and visually reviewed. [Research screenshots](screenshots/phase-45-6i/)

The first browser run identified an ambiguous accessible label for the main experiment selector. The final implementation gives it an explicit accessible name. The checked-in extract loads without the optional raw training archive. Local source verification requires that archive. The manuscript stays in the repository. Firefox and WebKit were unavailable in the established local browser environment.

Phase 45.6I passed local acceptance.
