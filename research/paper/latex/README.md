# LaTeX manuscript foundation

[main.tex](main.tex) is a neutral article draft. It condenses the [Markdown manuscript](../MANUSCRIPT_DRAFT.md) and shares its reported results. It uses standard LaTeX packages and links to existing repository graphics through relative paths. [tables.tex](tables.tex) contains the embedded tables and [references.bib](references.bib) contains the four verified literature records. The full set of candidate figures is in the [figure plan](../FIGURE_PLAN.md).

Run the public-source build from the manuscript directory or from its equivalent in a temporary copy that preserves the relative figure paths. The build includes the aggregate IoU chart when available. It reserves numbered, descriptive placeholders for the SAR and label panel D01 and the qualitative panel Q03 while redistribution clearance is pending.

```text
pdflatex -interaction=nonstopmode -halt-on-error -jobname=main-public main.tex
bibtex main-public
pdflatex -interaction=nonstopmode -halt-on-error -jobname=main-public main.tex
pdflatex -interaction=nonstopmode -halt-on-error -jobname=main-public main.tex
```

For the complete internal build in PowerShell, enable local figures explicitly. This writes to a separate output path and preserves the existing internal PDF.

```powershell
$localManuscript = '\def\FloodVisionLocalFigures{}\input{main.tex}'
pdflatex -interaction=nonstopmode -halt-on-error -jobname=main-local $localManuscript
bibtex main-local
pdflatex -interaction=nonstopmode -halt-on-error -jobname=main-local $localManuscript
pdflatex -interaction=nonstopmode -halt-on-error -jobname=main-local $localManuscript
```

The local build uses `docs/assets/dataset/sar-labels.png` and `research/figures/qualitative/pakistan_worst_Pakistan_366265.pdf`, relative to the repository root. If a graphic file is missing, the build uses its placeholder and retains its caption and cross-reference. See the [closure report](../../../docs/PHASE_44_FINAL_REPORT.md#asset-disposition) for the local-only inventory and licensing limits. Keep generated PDFs and build intermediates out of the scoped publication.
