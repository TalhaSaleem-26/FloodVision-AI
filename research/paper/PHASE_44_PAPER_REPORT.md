# Phase 44.3 manuscript preparation report

Work was completed on `docs/phase-44`. The [manuscript](MANUSCRIPT_DRAFT.md) is an internal academic draft. It separates working expectations from observed single-seed results and distinguishes surface-water masks from claims about newly flooded extent.

## Evidence and documentation verification

- Checked the split counts, configuration values, loss comparison, architecture and parameter counts, independent and regional IoU, forward benchmark protocol and latency, pipeline timing conversions, and sparse and dry-scene claims against the original artifacts in the [evidence map](EVIDENCE_MAP.md).
- Recomputed pooled IoU from per-image confusion counts and the MobileNet macro mean from the defined tile-level values. All four pooled test IoUs match at the displayed precision. ResNet18 has a small unresolved full-precision discrepancy, documented without changing the archive.
- Matched all four shared result tables between Markdown, LaTeX and the source tables. Checked relative links and heading anchors, the three LaTeX graphics, seven cross-references and four citation keys. Reviewed the primary proceedings or author preprint for all four bibliography entries.
- Retained the best, median and worst archived cases from both test regions in the [figure plan](FIGURE_PLAN.md). The [table plan](TABLE_PLAN.md) specifies units, denominators, and source tables. The LaTeX draft uses a subset of those assets without making new copies. No figures or notebooks were modified.
- Searched the available environment for LaTeX executables. No compiler was available, so compilation and rendered layout were not verified. No PDF was generated. The [compilation guide](latex/README.md) documents the required commands.

## Functional verification

The existing suite ran once from `ml/` using its established virtual environment and a unique pytest temporary directory. On Windows with Python 3.12.10 and pytest 9.2.0, it reported **235 passed, 0 failures, 0 skips, and 0 expected failures** in **47.35 s**. The Mekong regression ran. The suite reported 2,263 existing warnings, including affine pending deprecations and an Albumentations version-check warning. This run did not regenerate coverage.

```powershell
$env:PYTHONDONTWRITEBYTECODE = '1'
$paperTemp = Join-Path ([IO.Path]::GetTempPath()) ([guid]::NewGuid().ToString())
.\.venv\Scripts\python.exe -m pytest -p no:cacheprovider --basetemp $paperTemp --tb=short
```

## File inventory

| Status | File |
| --- | --- |
| Created | [MANUSCRIPT_DRAFT.md](MANUSCRIPT_DRAFT.md) |
| Created | [EVIDENCE_MAP.md](EVIDENCE_MAP.md) |
| Created | [FIGURE_PLAN.md](FIGURE_PLAN.md) |
| Created | [TABLE_PLAN.md](TABLE_PLAN.md) |
| Created | [LITERATURE_REVIEW_PLAN.md](LITERATURE_REVIEW_PLAN.md) |
| Created | [REPRODUCIBILITY_CHECKLIST.md](REPRODUCIBILITY_CHECKLIST.md) |
| Created | `research/paper/PHASE_44_PAPER_REPORT.md` |
| Created | [latex/main.tex](latex/main.tex) |
| Created | [latex/tables.tex](latex/tables.tex) |
| Created | [latex/references.bib](latex/references.bib) |
| Created | [latex/README.md](latex/README.md) |
| Extended | [docs/README.md](../../docs/README.md), with two navigation links |

Git diff and path-scoped status showed no changes to protected ML source, configurations, data splits, notebooks, automated tests, production artifacts, results, original figures, app code or the root license. Existing Phase 44 documentation was preserved apart from the navigation additions. No experiments, training runs, or external submissions were performed. No changes were staged, committed, pushed or merged.

## Remaining academic work

Complete the literature review, resolve release and figure-reuse permissions, and confirm authorship and disclosures before circulation. Archive exact benchmark hardware and runtime details. Reconcile the small numerical discrepancy and add uncertainty estimates across seeds and independent events before making inferential claims. Compile and review the document in an existing LaTeX environment before any external submission. See the [literature plan](LITERATURE_REVIEW_PLAN.md) and [reproducibility checklist](REPRODUCIBILITY_CHECKLIST.md).
