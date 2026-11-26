# Phase 44 documentation validation report

Phase 44 was completed on `docs/phase-44`. The documentation presents FloodVision AI as a research prototype for surface-water segmentation. It separates archived evaluation from implementation contracts and proposed service integration.

## Validation results

| Check | Result |
| --- | --- |
| Relative links and anchors | Checked against workspace paths and heading slugs across the Phase 44 Markdown files |
| Research values | Recomputed displayed rounding for architecture, ablation, independent evaluation, regional performance, CPU/GPU forward latency, pipeline timing, and water-free results from tracked CSVs. Cross-checked model metadata, split counts, and coverage totals |
| Diagrams | Checked four Mermaid flowcharts for valid declaration and edge structure, node references, and agreement with the traced source flow. A renderer was unavailable in the existing environment, so rendered layout was not verified |
| CLI and Python examples | Confirmed CLI flags using `--help` for prediction and training. Ran both inference examples with the local Mekong input and isolated output paths. Both returned 66,106 predicted water pixels. Also executed the backend Python example with equivalent temporary paths and checked its mask and result |
| Bundle | The documented verification command checked the size and SHA-256 of all four manifest entries, including the local model weights |
| Setup and training commands | Reviewed against package metadata and argument parsing. Used the established Windows virtual environment. Fresh installation, Linux execution and training runs were outside runtime verification |
| Full existing suite | **235 passed, 0 failed, 0 skipped, 0 expected failures**, including the Mekong regression. Windows, Python 3.12.10, pytest 9.2.0, 50.56 seconds, with 2,263 warnings |

The suite ran from `ml/` with the existing virtual environment and a fresh system temporary directory. Pytest caching and Python bytecode writes were disabled for the verification. The warning summary contained the existing affine pending deprecation in the area and geospatial analyzers and an Albumentations version-check network warning. The published 88.80% statement and 70.08% branch figures are the archived Phase 43 results. Phase 44 reran the suite without regenerating coverage. [Testing guide](testing.md) · [Archived Phase 43 coverage](../research/experiment-results/testing/phase43-final.json)

```powershell
$env:PYTHONDONTWRITEBYTECODE = '1'
$floodvisionTestBase = Join-Path ([IO.Path]::GetTempPath()) ([guid]::NewGuid().ToString())
.\.venv\Scripts\python.exe -m pytest -p no:cacheprovider --basetemp $floodvisionTestBase --tb=short
```

## Known limitations and outstanding decisions

- The protected [Phase 43 report](../ml/PHASE_43_TESTING_REPORT.md) still points to generated coverage files next to itself. A fresh checkout contains the tracked terminal, XML and JSON reports under `research/experiment-results/testing/`. The HTML report can be regenerated locally using the [testing guide](testing.md). The original report and [bundle model card](../ml/artifacts/production/MODEL_CARD.md) were preserved.
- The root [LICENSE](../LICENSE) is empty. Code and production model licensing remain unresolved. Upstream Sen1Floods11 documentation establishes attribution and access, while release-specific dataset reuse terms remain unverified. Production weights were used locally for verification and were not distributed. [Dataset attribution and licensing](dataset.md#attribution-and-licensing)
- Historical benchmarks and evaluation apply to their recorded environments and event splits. No new research experiment or accelerator benchmark was run. [Evaluation](../research/EVALUATION.md) · [Technical limitations](limitations.md)

## Created and modified files

| Status | File |
| --- | --- |
| Modified | [README.md](../README.md) |
| Created | [docs/README.md](README.md) |
| Created | [docs/architecture.md](architecture.md) |
| Created | [docs/backend-integration.md](backend-integration.md) |
| Created | [docs/dataset.md](dataset.md) |
| Created | [docs/developer.md](developer.md) |
| Created | [docs/geospatial.md](geospatial.md) |
| Created | [docs/inference.md](inference.md) |
| Created | [docs/limitations.md](limitations.md) |
| Created | [docs/model-card.md](model-card.md) |
| Created | [docs/models.md](models.md) |
| Created | [docs/preprocessing.md](preprocessing.md) |
| Created | [docs/testing.md](testing.md) |
| Created | [docs/training.md](training.md) |
| Created | `docs/PHASE_44_DOCUMENTATION_REPORT.md` |
| Created | [research/EVALUATION.md](../research/EVALUATION.md) |
| Created | [research/METHODOLOGY.md](../research/METHODOLOGY.md) |

## Protected-path verification

Git diff and workspace status showed only the documentation files listed above. The protected-path diff was empty for `ml/`, `research/experiment-results/`, `research/figures/`, `backend/`, `frontend/`, infrastructure, GitHub configuration, the root license, and Git ignore rules. The production bundle verification separately checked the ignored weight file against its manifest. Inference examples and test fixtures wrote to isolated temporary locations. No changes were staged, committed, pushed or merged.
