# Automated testing

Phase 43 recorded **235 passed**, zero failures, skips or expected failures, **88.80% statement coverage**, and **70.08% branch coverage** in the validated Windows CPU environment. The reported coverage denominator is the `floodvision` package. CLI subprocess tests verify behavior separately. [Phase 43 report](../ml/PHASE_43_TESTING_REPORT.md) · [Terminal evidence](../research/experiment-results/testing/phase43-terminal.txt) · [Coverage JSON](../research/experiment-results/testing/phase43-final.json) · [Coverage XML](../research/experiment-results/testing/phase43-coverage.xml)

The suite covers synthetic dataset loading and training, model and inference components, integration and rollback, end-to-end CLI calls, and a Mekong reference regression. Tests that require the local model bundle use `requires_model`. The reference also uses `requires_data` and expects `ml/data/raw/Sen1Floods11/S1Hand/Mekong_1111068_S1Hand.tif`. Missing inputs skip the corresponding tests, so compare skip counts before treating a different run as equivalent. [Test tree](../ml/tests/) · [Fixtures](../ml/tests/conftest.py) · [Reference regression](../ml/tests/regression/test_reference_prediction.py)

From `ml/` in Windows PowerShell, use a fresh temporary base for synthetic test files. Run without coverage flags for a plain test run.

```powershell
$env:PYTHONDONTWRITEBYTECODE = '1'
$floodvisionTestBase = Join-Path ([IO.Path]::GetTempPath()) ([guid]::NewGuid().ToString())
$env:COVERAGE_FILE = "$floodvisionTestBase.cov"
.\.venv\Scripts\python.exe -m pytest -p no:cacheprovider --basetemp $floodvisionTestBase --cov=floodvision --cov-branch --cov-report=term-missing --cov-report="html:$floodvisionTestBase/html" --cov-report="xml:$floodvisionTestBase/coverage.xml" --cov-report="json:$floodvisionTestBase/coverage.json"
```

On Linux, invoke `./.venv/bin/python -m pytest` with equivalent flags and a fresh temporary path. Coverage can vary by platform and local artifact availability. See [limitations](limitations.md) for warning origins and remaining gaps.

## Visual evidence

![Statement and branch coverage progression. The original and final Phase 43 JSON reports give coverage over the floodvision package.](assets/testing/coverage-progression.png)

*Figure S01. The original and final Phase 43 JSON reports give coverage over the floodvision package. These are archived coverage runs.* [Source](../research/experiment-results/testing/) · [SVG](assets/testing/coverage-progression.svg)
