# Phase 45.6J reports and exports

## Architecture checkpoint

A private report record binds one completed analysis and one template revision to a deterministic report ID. Additive revision `0007_analysis_reports` adds report state to a new table and leaves canonical analysis rows and artifacts intact. The API will use a short admission transaction to lease one generation attempt. An expired lease can be recovered on a subsequent authorized request. Report storage uses a deterministic private key and verifies size and SHA-256 before publication. No storage grant is returned to public endpoints.

The proposed API reads report metadata, generates a report, and retrieves the verified PDF under `/api/v1/analyses/{analysis_id}/report`. Owners and editors can generate or retry. Current workspace members can read completed reports. Data-plane reads will check membership again after remote I/O. A bounded private renderer will create the PDF with ReportLab, using the canonical mask where it exists. It will verify the source artifact hash and use nearest-neighbor downsampling for the visualization. A separate report-rendering slot limits interference with GIS requests.

Generation is initially synchronous outside the database transaction. The request has a bounded renderer response, image size, storage duration and concurrency budget. The phase will measure the real synthetic workload and track any need for asynchronous generation. JSON summaries and CSV exports will use authoritative workspace-scoped records. Canonical downloads will use the existing artifact API.

The renderer dependency is restricted to the raster runtime. [ReportLab package metadata](https://pypi.org/project/reportlab/5.1.2/)

## Implemented endpoints

| Contract | Handling |
| --- | --- |
| `GET/POST /api/v1/analyses/{id}/report` | Report identity, state, bounded generation and retry |
| `GET /api/v1/analyses/{id}/report/pdf` | Hash-verified PDF bytes through the authenticated API |
| `GET /api/v1/analyses/{id}/exports/summary.json` | Authoritative analysis record |
| `GET /api/v1/analyses/{id}/exports/mask-preview.png` | Bounded visualization PNG from the verified canonical mask |
| `GET /api/v1/workspaces/{id}/exports/analytics.csv` | Scoped filtered CSV capped at 5,000 rows, with an explicit oversize response |
| `GET /api/v1/workspaces/{id}/batches/{id}/summary.csv` | Current ordered child state and analysis IDs |

The workspace reuses the existing authorized delivery routes for the canonical mask, probability and vector files and the artifact manifest. PDF generation has a two-request database admission bound, a single renderer slot per process, a three-attempt limit, and a 45-second lease. Missing artifacts are represented in the report. Standard-font filenames outside the PDF font encoding appear as Unicode escapes.

## Verification checkpoint

The focused report, analytics and orchestration suite passed 10 tests with one inherited warning in 45.70 seconds. It exercised PostGIS migrations, isolated S3 storage, actual renderer unavailability and recovery, duplicate submission, viewer restrictions and revocation, missing outputs, exact canonical hash preservation, and generated PDF/PNG/JSON/CSV downloads. The synthetic mask PDF generation measured 0.844 seconds on one local attempt. This is a fixture measurement, and background generation remains a deployment sizing question.

The generated PDF was extracted and rendered with local Poppler tools. Both pages were visually inspected. Chromium generation and downloads passed. Native PDF preview clipped on the narrow initial capture and still produced tiny pages with a fit-width setting. A lazy PDF.js preview now renders one responsive page at a time and exposes extracted text. The final isolated browser test passed in 33.53 seconds with one inherited Starlette warning. Desktop, tablet and mobile captures were inspected, and the representative axe scan passed. The preview and worker are loaded only when requested. The Vite production build measured the public entry at 68.91 kB gzip and the lazy preview module at 136.49 kB gzip. [PDF and screenshot evidence](screenshots/phase-45-6j/) [PDF.js release](https://github.com/mozilla/pdf.js/releases/tag/v6.5.438)

The focused command is `python -m pytest -q tests/test_reports.py tests/test_analysis_summary.py tests/test_orchestration.py` from `backend/`. It uses the standard `PHASE453_TEST_*` and `PHASE454_TEST_*` variables, `PHASE456J_REPORTS=1`, and the raster runtime on the Python import path. Set `PHASE456J_BROWSER=1` to exercise the production build, capture UI and PDF pages, and include Poppler extraction and rendering. The API and renderer use isolated loopback ports 58906 and 58905.

Phase 45.6J passed local acceptance.
