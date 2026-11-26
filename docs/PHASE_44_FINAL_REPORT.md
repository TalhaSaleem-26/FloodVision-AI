# Phase 44 final closure audit

Audit date: 26 November 2026. Branch: `docs/phase-44`. Phase 43 baseline and current commit: `047358b`.

## Repository and build verification

- The only tracked worktree modification is the root README. The index is empty. The untracked Phase 44 files are accounted for by the staging list and the local-only inventory below.
- Git shows no changes from the Phase 43 baseline in production or application source, tests, configurations, tracked dataset splits, notebooks, manifests, original figures, or archived research results. The ignored production weight file matches its tracked manifest at 4,327,021 bytes and SHA-256 `7c1011c219ac750ed039ca2d886ef573480001bf8bb5470b3d131c1aa9defd95`. The dataset ZIP and raw and processed data remain ignored. Git can verify the tracked splits, while the ignored dataset payloads have no Git baseline for byte comparison. Some ignored historical pipeline output directories were inaccessible.
- The local `research/paper/latex/main.pdf` matches the verified temporary build byte for byte. It is a five-page US Letter PDF, 2,365,439 bytes, SHA-256 `8a8678ebbe28cf429f0aaa55ad99aa4280f8a4f38274721db1cec0ae0d8fd74e`. The final pdfLaTeX and BibTeX logs show no unresolved citations or references, bibliography warnings, or overfull or underfull boxes. MiKTeX issued an update-check advisory. The prior rendered review covered three figures and captions, four tables, four bibliography entries, seven cross-references, and page numbers 1 through 5. Figure 3 has small panel labels.
- Build intermediates and logs are outside the repository. A manuscript-local ignore file covers the PDF and common TeX intermediates for future runs. No tests or experiments were rerun for this audit.

## Asset disposition

The [figure index](FIGURE_INDEX.md) records the provenance and purpose of each panel. The staging list covers project-authored documentation and inline Mermaid diagrams A01–A11, the asset builder, text-only manuscript sources and bibliography, and five pairs of aggregate PNG/SVG charts. Those pairs are D02 and D03 (split size and class distribution), E05 (validation versus independent IoU), B02 (pipeline timings), and S01 (coverage progression). Their inputs are counts, aggregate metrics, timings, or coverage records.

Keep the following files local pending permission review.

| Files | Basis for holding |
| --- | --- |
| `docs/assets/dataset/sar-labels.png`, `docs/assets/preprocessing/normalization.png`, `docs/assets/preprocessing/augmentation.png` | D01, P01, P02 show dataset imagery or labels copied from notebook outputs. |
| `docs/assets/inference/reference-prediction.png`, `docs/assets/geospatial/mask-and-polygons.png`, `docs/assets/geospatial/geometry-comparison.png` | I01, G01, G02 show reference imagery, labels, model predictions, or derived geometries. |
| `docs/assets/inference/window-coverage.png`, `docs/assets/inference/hann-weights.png` | I02 and I03 are synthetic diagnostics. Hold them under the instruction covering all copied figures. |
| `research/paper/latex/main.pdf` | The compiled manuscript embeds D01, E05, and the archived Q03 Pakistan example. D01 and Q03 carry unresolved imagery or label permissions. |

The upstream Sen1Floods11 README identifies the v1.1 data and requests citation. The reviewed provider material did not establish redistribution terms for the exact chips, labels and derivatives used here. Existing archive references remain in the documentation. Review the already tracked qualitative panels Q01–Q06 and the large-raster demonstration I04 before any broader release of the repository or manuscript supplement, since they also display dataset-derived material. The root license is empty, and project code and weight release terms remain unresolved. [Upstream dataset repository](https://github.com/cloudtostreet/Sen1Floods11) · [Dataset attribution and licensing](dataset.md#attribution-and-licensing)

The documentation replaces all eight direct image references with labelled placeholders, and the figure index retains notebook and cell provenance. Relative Markdown links and heading anchors were checked against the tracked baseline plus the 44 paths in the staging command. The eight notebook panels and the original compiled PDF were preserved byte for byte.

The default LaTeX build includes the aggregate IoU chart and uses numbered placeholders for D01 and Q03. An explicit local build option restores both figures when the files are available. Tests with MiKTeX 25.12 produced a five-page public build with two placeholders and a five-page complete local build. A third build confirmed that all three captions and references resolve with descriptive placeholders when every figure file is absent. See the [build guide](../research/paper/latex/README.md).

## Evaluation record

Use the archived [independent test comparison](../research/experiment-results/independent_test_comparison.csv), field `test_iou`, as the authoritative source for reported independent results. Preserve the [per-image confusion counts](../research/experiment-results/per_image_test_metrics.csv) as the recomputation record. For EXP006 (ResNet18 U-Net), the archive reports **0.4552895558**. Pooling per-image TP, FP and FN gives **0.4552893807**. Both round to **45.53%**. The difference remains unresolved and is recorded in the [evidence map](../research/paper/EVIDENCE_MAP.md).

## Recommended staging commands

Run from the repository root in PowerShell. The 44 explicit paths retain the existing publication scope and include the updated documentation, manuscript, build guide, and manuscript-local ignore rules.

```powershell
git add -- `
  README.md `
  docs/FIGURE_INDEX.md `
  docs/PHASE_44_DOCUMENTATION_REPORT.md `
  docs/PHASE_44_FINAL_REPORT.md `
  docs/PHASE_44_VISUAL_REPORT.md `
  docs/README.md `
  docs/architecture.md `
  docs/assets/README.md `
  docs/assets/benchmarks/mekong-pipeline-modes.png `
  docs/assets/benchmarks/mekong-pipeline-modes.svg `
  docs/assets/dataset/geographical-splits.png `
  docs/assets/dataset/geographical-splits.svg `
  docs/assets/dataset/valid-class-distribution.png `
  docs/assets/dataset/valid-class-distribution.svg `
  docs/assets/evaluation/validation-vs-independent.png `
  docs/assets/evaluation/validation-vs-independent.svg `
  docs/assets/testing/coverage-progression.png `
  docs/assets/testing/coverage-progression.svg `
  docs/backend-integration.md `
  docs/build_visual_assets.py `
  docs/dataset.md `
  docs/developer.md `
  docs/geospatial.md `
  docs/inference.md `
  docs/limitations.md `
  docs/model-card.md `
  docs/models.md `
  docs/preprocessing.md `
  docs/testing.md `
  docs/training.md `
  research/EVALUATION.md `
  research/METHODOLOGY.md `
  research/paper/EVIDENCE_MAP.md `
  research/paper/FIGURE_PLAN.md `
  research/paper/LITERATURE_REVIEW_PLAN.md `
  research/paper/MANUSCRIPT_DRAFT.md `
  research/paper/PHASE_44_PAPER_REPORT.md `
  research/paper/REPRODUCIBILITY_CHECKLIST.md `
  research/paper/TABLE_PLAN.md `
  research/paper/latex/.gitignore `
  research/paper/latex/README.md `
  research/paper/latex/main.tex `
  research/paper/latex/references.bib `
  research/paper/latex/tables.tex

git diff --cached --name-status
git diff --cached --check
git status --short
```

## Readiness and remaining academic work

The Phase 44 documentation and manuscript sources are ready for the scoped staging review. The internal PDF build is verified. External manuscript or full-repository release remains pending permissions and licensing. Confirm authorship and disclosures, finish the literature review, document benchmark hardware and runtime, reconcile the ResNet18 precision discrepancy, and evaluate uncertainty across seeds and fresh held-out events. The current results describe surface water and provide no operational warning validation or temporal evidence of newly flooded extent.
